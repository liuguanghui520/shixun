import { onBeforeUnmount, ref, watch } from 'vue'
import { duration, repairCameras } from './repair.js'

// The first close view of the raised arm, still inside the 4.66–7.27 s
// automatic bed shot. It precedes the scanner, contact, latch and lamp cues.
const bed = 6.65
export function useRepairWarmup(station, repair, state, api, quality, presentation) {
  const query = new URLSearchParams(location.search)
  const optedOut = query.get('repairWarm') === '0'
  // The film already shows the distant site. Only a cold repair deep link
  // needs the separate wide lens. It uses the parked root and a paused
  // pre-latch pose, never the late reset/green/complete part of the action.
  let direct = (query.get('view') || query.get('stationView')) === 'repair' &&
    query.get('tour') !== '1' && !['studio','autumn'].includes(query.get('scene'))
  watch(station.view, id => { if (id !== 'repair') direct = false }, {flush:'sync'})
  const active = ref(false), phase = ref('off'), result = ref('')
  const began = ref(null), visible = ref(null)
  const now = () => window.performance.now()
  let used = false, candidate = false, serial = 0, controller, timer, limit, raf
  let latest, base, matches, last, steady, rendered, target, camera, resume
  const valid = () => station.repairing.value && repair.available.value &&
    state.value.vehicleId === 'CAR_002' && state.value.online && state.value.source === 'sim' &&
    state.value.speed === 0 && state.value.engine && !state.value.leftDoor && !state.value.rightDoor &&
    api.value === 'WebGPU' && quality.settings.value.tier === 3 && !document.hidden
  function stage(value) {
    phase.value = value
    window.performance.mark?.('repair-' + value)
  }
  function clear() {
    serial++
    candidate = false
    controller?.abort()
    controller = null
    if (raf != null) window.cancelAnimationFrame(raf)
    raf = null
    clearTimeout(timer)
    clearTimeout(limit)
    window.removeEventListener('pagehide', abort)
    document.removeEventListener?.('visibilitychange', hidden)
    active.value = false
  }
  function abort() {
    if (!active.value) return
    clear()
    if (station.repairing.value) station.follow()
  }
  function hidden() { if (document.hidden) abort() }
  function reveal(selected) {
    clear()
    visible.value = Math.round(now())
    stage(selected ? 'positioned' : 'showing')
  }
  function reset() {
    if (active.value) clear()
    candidate = false
    phase.value = 'off'
    result.value = ''
    began.value = visible.value = null
  }
  function retire() {
    reset()
    latest = undefined
    used = false
  }
  watch(station.repairing, entered => {
    reset()
    if (!entered || used || optedOut || !window.performance?.now ||
        !window.requestAnimationFrame || !window.cancelAnimationFrame) return
    used = true
    candidate = true
  }, {flush:'sync'})
  watch(valid, ok => { if (!ok && active.value) abort() }, {flush:'sync'})
  onBeforeUnmount(retire)

  // SetRepair reports at the next player tick, not inside SendMessage.
  // Keep the matte up until an actual returned pose has passed two more
  // compositor opportunities. Never send play after a newer manual action.
  function position(reason, seconds = 0, play = true, select) {
    if (!valid()) return abort()
    ++serial
    clearTimeout(timer)
    controller?.abort()
    target = seconds
    resume = play
    result.value = reason
    matches = 0
    const phaseWasWide = phase.value === 'wide'
    stage('return')
    if (!select && phaseWasWide) select = 'auto'
    if (select && camera !== select) {
      camera = select
      repair.control('camera', select)
    }
    repair.control('seek', seconds)
  }
  function settle() {
    const token = serial
    stage('settle')
    raf = window.requestAnimationFrame(() => {
      if (token !== serial) return
      raf = window.requestAnimationFrame(() => {
        if (token !== serial) return
        if (!valid()) return abort()
        if (!resume) return reveal(true)
        stage('play')
        repair.control('play')
      })
    })
  }
  const probing = () => phase.value === 'bed' || phase.value === 'wide'
  function probe(wide) {
    ++serial
    clearTimeout(timer)
    clearTimeout(limit)
    base = latest
    steady = matches = 0
    rendered = false
    camera = wide ? 'wide' : 'auto'
    stage(wide ? 'wide' : 'bed')
    // Each optional view has a bounded recovery. Reaching either deadline
    // returns to the start without probing any remaining view.
    timer = setTimeout(() => position('limit'), wide ? 3600 : 6200)
    limit = setTimeout(abort, wide ? 5400 : 8000)
    if (wide) repair.control('camera', 'wide')
    else repair.control('seek', bed)
  }
  function ready() {
    if (!rendered || steady < 4 || !probing()) return
    const token = serial
    queueMicrotask(() => {
      if (!active.value || serial !== token || !valid()) return
      if (phase.value === 'bed' && direct && latest) probe(true)
      else position('prepared')
    })
  }
  function start() {
    const f = repair.frame.value
    if (!candidate || !f) return
    if (!f.playing || f.time > .5 || f.stage !== 0 || f.camera !== 'auto' ||
        f.engaged || f.reset || presentation.saving.value) {
      candidate = false
      return
    }
    // Direct entry may tick before the first WebGPU confirmation. A zero
    // resolve counter belongs to engine startup, not to this preparation.
    if (!valid() || !latest?.passes) return
    candidate = false
    active.value = true
    began.value = Math.round(now())
    stage('checking')
    camera = 'auto'
    const token = ++serial
    controller = new AbortController()
    window.addEventListener('pagehide', abort)
    document.addEventListener?.('visibilitychange', hidden)
    // If eligibility cannot be verified promptly, leave the native preview
    // alone. No seek is allowed on an unconfirmed source.
    const bypass = () => {
      if (token !== serial) return
      result.value = 'bypassed'
      reveal(false)
    }
    timer = setTimeout(bypass, 1200)
    station.simulator(controller.signal).then(ok => {
      if (token !== serial) return
      if (!valid()) return abort()
      if (!ok || !latest || repair.frame.value?.time > 1.5) return bypass()
      // The opaque layer is mounted on the real canvas before moving the arm.
      raf = window.requestAnimationFrame(() => {
        if (token !== serial) return
        if (!valid()) return abort()
        if (!latest) return bypass()
        probe(false)
      })
    }, bypass)
  }
  function render(s) {
    if (s?.tier !== 3 || s.resolve !== true || !Number.isSafeInteger(s.frameCount) ||
        !Number.isSafeInteger(s.passes) || s.passes < 0) { latest = null; return }
    if (latest && s.frameCount <= latest.frameCount) return
    latest = s
    if (candidate) return start()
    if (!active.value || !probing() || matches < 2) return
    rendered = s.frameCount > base.frameCount && s.passes > base.passes
    ready()
  }
  watch(repair.frame, f => {
    if (candidate) return start()
    if (!active.value || !f || f.camera !== camera) return
    if (probing()) {
      if (f.playing || f.stage !== 1 || f.engaged || f.reset || Math.abs(f.time - bed) > .001) return
      const t = now(), gap = t - last
      steady = matches && gap >= 45 && gap <= 165 ? steady + 1 : 0
      matches++
      last = t
      ready()
    } else if (phase.value === 'return') {
      if (f.playing || Math.abs(f.time - target) > .001) return
      const t = now()
      if (!matches++) last = t
      else if (t - last >= 50) settle()
    } else if (phase.value === 'play' && f.playing && f.time < .2 && !f.stage && !f.engaged && !f.reset) {
      reveal(false)
    }
  }, {flush:'sync'})

  function event(f) {
    // A superseded return or bed report must not leak onto a manual frame.
    if (active.value && (phase.value === 'return' || phase.value === 'settle') &&
        (f?.camera !== camera || f?.playing || Math.abs(f?.time-target) > .001)) return
    repair.event(f)
  }
  function handoff(op, value) {
    candidate = false
    if (!active.value || phase.value === 'checking') {
      if (active.value) { result.value = 'bypassed'; reveal(false) }
      if (op !== 'skip' && op !== 'orbit') repair.control(op, value)
      return
    }
    if (op === 'seek' && Number.isFinite(value))
      position('manual', Math.max(0, Math.min(duration, value)), false)
    else if (op === 'camera' && Object.hasOwn(repairCameras, value))
      position('manual', probing() ? 0 : target, probing() || resume, value)
    else if (op === 'pause') position('manual', probing() ? 0 : target, false)
    else if (op === 'replay' || op === 'play') position('manual')
    else if ((op === 'skip' || op === 'orbit') && probing())
      position(op === 'skip' ? 'skipped' : 'manual')
  }
  return { active, phase, result, began, visible, cue:bed, event, render, retire, handoff }
}
