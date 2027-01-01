import {computed, nextTick, ref, shallowRef} from 'vue'

const cars = ['CAR_003','CAR_002','CAR_001']
const phases = [
  'intro','patrol','inspect_east','to_west','inspect_west','clear',
  'repair_trip','repair_align','repair','wash_trip','wash_align','wash','finish','done','exit','error'
]
const fields = ['flow','flowPaused','flowNext','flowStep','flowProgress','flowError','flowEast','flowWest']
const unit = n => Number.isFinite(n) && n >= 0 && n <= 1

// D and E players omit the entire extension. Reject mixed or out-of-contract
// control data. A bad projection only suppresses its marker, never the exit.
export function validFlow(v) {
  if (!fields.some(k => Object.hasOwn(v,k))) return true
  return typeof v.flow === 'boolean' && typeof v.flowPaused === 'boolean' &&
    typeof v.flowError === 'string' && unit(v.flowProgress) &&
    (v.flow ? phases.includes(v.flowStep) : v.flowStep === '') &&
    (v.flowNext === '' || (v.flow && cars.includes(v.flowNext)))
}

export function flowPin(point) {
  return point?.z === 1 && unit(point.x) && unit(point.y)
    ? {left:point.x * 100 + '%', top:point.y * 100 + '%'} : null
}

// This controller owns only the curtain, handoffs and input locks. All clocks,
// work orders, actual car poses and task outcomes belong to the player.
export function useFlowF({station, transport, state, enabled, confirmed, canEnter, job,
  automatic, frame, stale, stop, enter, shutdown, transmit, notify}) {
  const active = ref(false), curtain = ref(''), sample = shallowRef(null)
  const unsupported = ref(false), leaving = ref(false), waiting = ref(false)
  const supported = computed(() => !unsupported.value && (!enabled.value || frame.value?.flow !== undefined))
  const safe = computed(() => state.value.engine && !state.value.leftDoor && !state.value.rightDoor &&
    !state.value.speed && !transport.pending?.value && canEnter.value)
  const canStart = computed(() => !active.value && supported.value && safe.value &&
    (!enabled.value || (confirmed.value && !job.value && !automatic.value)))
  const done = computed(() => ['done','error'].includes(sample.value?.flowStep))
  const canPause = computed(() => active.value && confirmed.value && !leaving.value && !curtain.value &&
    !waiting.value && !!sample.value && !['done','error','exit'].includes(sample.value.flowStep))
  const canReplay = computed(() => done.value && confirmed.value && !leaving.value && !curtain.value && safe.value)
  let fromStation = false, phase = '', destination = '', pauseOnArrival = false
  let curtainTimer, deadline, pausedTimer, auth, generation = 0, boundAt = -1

  function reset() {
    generation++
    auth?.abort()
    clearTimeout(deadline)
    clearTimeout(curtainTimer)
    clearTimeout(pausedTimer)
    destination = phase = curtain.value = ''
    boundAt = -1
    active.value = leaving.value = waiting.value = pauseOnArrival = false
    sample.value = null
  }
  function finish(message) {
    const closeDrive = fromStation && enabled.value
    reset()
    if (message) notify(message)
    if (closeDrive) nextTick(() => { if (!active.value && enabled.value) shutdown() })
  }
  function timeout() {
    if (!active.value) return
    reset()
    shutdown('全流程切换未获确认，正在退出驾驶')
  }
  function cover(id, then) {
    const token = ++generation
    const delay = curtain.value || window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 0 : 380
    clearTimeout(deadline)
    clearTimeout(curtainTimer)
    curtain.value = id
    boundAt = -1
    deadline = setTimeout(() => { if (generation === token) timeout() }, 16500)
    curtainTimer = setTimeout(() => {
      if (active.value && token === generation) then(token)
    }, delay)
  }
  function dispatch() {
    if (phase !== 'arming' || !confirmed.value) return
    if (!supported.value) {
      unsupported.value = true
      return finish('当前引擎未提供全流程展示，请更新电站版本')
    }
    if (!safe.value || job.value || automatic.value) return finish('请先停车、关门并收妥设备')
    phase = 'starting'
    transmit('flow')
  }
  function start() {
    const replay = canReplay.value
    if (!canStart.value && !replay) return
    if (!replay) {
      fromStation = !enabled.value
      if (enabled.value) stop()
    }
    active.value = true
    phase = 'auth'
    cover('CAR_003', async token => {
      auth = new AbortController()
      let allowed = false
      try { allowed = await station.simulator(auth.signal,true) } catch { /* unavailable */ }
      if (generation !== token || !active.value) return
      if (!allowed || !safe.value) return finish('请在在线模拟模式下停车并收妥设备')
      phase = replay ? 'replay' : 'arming'
      if (!enabled.value) enter()
      if (replay && confirmed.value) transmit('flow')
      else dispatch()
    })
  }
  function pause() {
    if (!canPause.value) return
    waiting.value = true
    const before = sample.value.flowPaused
    clearTimeout(pausedTimer)
    pausedTimer = setTimeout(() => { waiting.value = false }, 1800)
    transmit('flow_pause',{active:!before})
  }
  function exit() {
    if (!active.value) return
    // A request during a vehicle GET must not be sent to the outgoing car.
    // An in-progress repair/wash keeps the lock through its real stow receipt.
    if ((phase === 'auth' || phase === 'arming') && !sample.value) return finish()
    leaving.value = true
    pauseOnArrival = false
    // The old owner can still cancel during the fade, before the new GET.
    if ((phase === 'switching' && transport.selected.value === destination) ||
        phase === 'starting' || phase === 'replay') return
    if (!confirmed.value && !stale.value) return
    if (phase === 'exiting' && !stale.value) return
    phase = 'exiting'
    clearTimeout(curtainTimer)
    clearTimeout(deadline)
    auth?.abort()
    generation++
    curtain.value = destination = ''
    transmit('flow_exit')
  }
  function handoff(id) {
    phase = 'switching'
    destination = id
    cover(id, () => {
      if (phase !== 'switching' || destination !== id) return
      // Exactly the same ref as both vehicle pickers. Its GET / SSE result
      // must pass through ApplyState, RS, strict adapter and select as usual.
      transport.selected.value = id
    })
  }
  function reveal() {
    clearTimeout(deadline)
    clearTimeout(curtainTimer)
    const token = ++generation
    // The frame fence has already passed. This delay lets the browser
    // composite that view behind the curtain; it can't acknowledge a car.
    phase = 'running'
    destination = ''
    curtainTimer = setTimeout(() => {
      if (generation !== token) return
      curtain.value = ''
      if (pauseOnArrival && !sample.value?.flowPaused) pause()
      pauseOnArrival = false
    }, 140)
  }
  function receipt(v) {
    if (!active.value) {
      if (!v.flow) return
      fromStation = false
      active.value = true
      phase = 'running'
    }
    if (phase === 'auth') return
    if (phase === 'arming') return void nextTick(dispatch)
    if (phase === 'switching' && v.flowStep !== 'error' && (v.vehicleId !== destination || v.flowNext)) return
    if (phase === 'replay' && done.value && v.flowStep === sample.value.flowStep && !v.reason) return
    if (!v.flow) {
      if (phase === 'starting' && !v.reason) return
      return finish(leaving.value ? '' : '展示未能继续，请确认三车动力、车门和模拟状态')
    }
    if (v.flowPaused !== sample.value?.flowPaused) waiting.value = false
    sample.value = v
    if (phase === 'exiting' && v.flowStep === 'error') {
      phase = 'running'
      leaving.value = false
      return
    }
    if (phase === 'exiting' || v.flowStep === 'exit') {
      phase = 'exiting'
      leaving.value = true
      curtain.value = ''
      clearTimeout(deadline)
      return
    }
    if (leaving.value) {
      phase = 'running'
      return void nextTick(exit)
    }
    if (v.flowStep === 'error') {
      // A refusal has no incoming camera. Cancel any stale selector and let
      // the operator read the reason, retry or exit without another frame.
      if (phase !== 'running') reveal()
      return
    }
    if (v.flowNext && v.flowNext !== v.vehicleId) return handoff(v.flowNext)
    if (phase === 'running' || v.flowNext || v.vehicleId !== curtain.value) return
    // flow / select may synchronously confirm the new owner *before* the
    // engine positions the lens. A repeated receipt in that same frame is
    // not proof of a fresh camera. Keep the original handoff deadline armed.
    if (phase !== 'settling') {
      phase = 'settling'
      boundAt = v.frameCount
      return
    }
    if (v.frameCount > boundAt) reveal()
  }
  function blur() {
    if (!active.value || leaving.value) return
    if (curtain.value) pauseOnArrival = true
    else if (!sample.value?.flowPaused) pause()
  }
  return {active, supported, sample, curtain, done, leaving, waiting, canStart, canReplay, canPause,
    start, pause, exit, receipt, reset, blur}
}
