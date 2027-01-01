import { ref, watch, onBeforeUnmount } from 'vue'
import { filmCuts } from './film.js'

// SetStation and SetCinema acknowledge before the matching camera renders.
// Work on the actual, visible-sized WebGPU player. Its clock and Resolve
// counters are evidence of work submitted, not a GPU completion fence.
export function useFilmWarmup(station, film, presentation, state, quality, api) {
  const params = new URLSearchParams(location.search)
  const landing = params.get('view') === 'film' && params.get('present') === '1' &&
    !params.has('filmTime') && params.get('filmWarm') !== '0'
  const active = ref(false), phase = ref('off'), result = ref(''), began = ref(null), visible = ref(null)
  const now = () => window.performance.now()
  const mark = name => window.performance.mark?.('cinema-' + name)
  let used = false, serial = 0, latest, base, soft, hard, raf
  let target, shot, last, streak, stalled, drawn, sent, intent

  const safe = () => station.filming.value && station.filmAllowed.value && !station.busy.value &&
    state.value.source === 'sim' && state.value.online && api.value === 'WebGPU' &&
    quality.settings.value.tier === 3 && !document.hidden

  function clear() {
    ++serial
    clearTimeout(soft)
    clearTimeout(hard)
    if (raf != null) window.cancelAnimationFrame(raf)
    raf = null
    window.removeEventListener('pagehide', leave)
    document.removeEventListener?.('visibilitychange', visibility)
    active.value = false
  }
  function leave() {
    if (!active.value) return
    clear()
    phase.value = 'cancelled'
    if (station.filming.value) station.follow()
  }
  function visibility() { if (document.hidden) leave() }
  function reveal() {
    clear()
    visible.value = Math.round(now())
    phase.value = intent?.manual ? 'positioned' : 'showing'
    mark(phase.value)
  }

  // Never nest a SendMessage inside an engine callback. A user command, exit,
  // source change, lost device or replaced canvas invalidates queued commands.
  function command(op) {
    const token = ++serial
    sent = false
    queueMicrotask(() => {
      if (!active.value || token !== serial) return
      if (!safe() || !presentation.confirmed.value || !film.ready.value) return leave()
      sent = true
      film.control(op, target)
    })
  }
  function cue(stage, time) {
    phase.value = stage
    mark(stage)
    target = time
    shot = filmCuts.filter(c => c.time <= time).length
    base = latest
    last = null
    streak = 0
    stalled = drawn = false
    command('seek')
  }
  function start() {
    if (active.value && phase.value === 'arming' && film.ready.value && presentation.confirmed.value) {
      if (intent) cue('return', intent.time)
      else cue('tower', 0)
    }
  }
  function finish(reason, time = 0) {
    if (!active.value) return
    if (reason === 'limit' && intent) return
    clearTimeout(soft)
    result.value = reason
    intent = { time, manual:reason === 'manual' }
    if (phase.value === 'arming') start()
    else cue('return', time)
  }
  function ready() {
    if (drawn && streak >= (stalled ? 5 : 3)) {
      if (phase.value === 'tower') cue('mirrors', 7.05)
      else if (phase.value === 'mirrors') finish('prepared')
    }
  }
  // This listener shares useScene's generation + canvasId checks.
  function render(sample) {
    if (sample?.tier !== 3 || sample.resolve !== true || !Number.isSafeInteger(sample.frameCount) ||
        !Number.isSafeInteger(sample.passes) || sample.frameCount < 1 || sample.passes < 0) {
      latest = null
      if (active.value && !intent) finish('unsupported')
      return
    }
    if (latest && sample.frameCount <= latest.frameCount) return
    latest = sample
    if (!active.value || !sent || last === null || !base || intent) return
    if (sample.frameCount > base.frameCount && sample.passes > base.passes) drawn = true
    ready()
  }
  // Do not allow a stale sample from a previous cue to change the visible HUD
  // while a later seek is settling. Ordinary playback uses the original path.
  function event(frame) {
    if (active.value && phase.value !== 'arming') {
      if (!sent || !frame || frame.shot !== shot) return
      if (phase.value === 'play') {
        if (!frame.playing || frame.time >= .25) return
      } else if (frame.playing || Math.abs(frame.time - target) > .001) return
    }
    film.event(frame)
  }
  watch(film.frame, frame => {
    if (!active.value || !frame) return
    if (phase.value === 'arming') return start()
    if (!sent) return
    if (phase.value === 'play') return reveal()
    const at = now(), gap = last === null ? null : at - last
    last = at
    if (gap === null) return // immediate seek acknowledgement
    if (phase.value === 'return') {
      if (gap < 65) return
      // A later paused report puts the returned camera on the engine's tick.
      // Two compositor turns keep the temporary second shot under the matte.
      phase.value = 'settle'
      const token = serial
      raf = window.requestAnimationFrame(() => {
        if (token !== serial) return
        raf = window.requestAnimationFrame(() => {
          if (token !== serial) return
          if (!safe() || !presentation.confirmed.value) return leave()
          if (intent.manual) return reveal()
          phase.value = 'play'
          command('play')
        })
      })
      return
    }
    if (phase.value === 'settle') return
    if (gap > 500) stalled = true
    streak = gap >= 65 && gap <= 190 ? streak + 1 : 0
    ready()
  }, { flush:'sync' })
  watch(presentation.confirmed, ok => {
    if (ok) start()
    else if (active.value) leave()
  }, { flush:'sync' })
  watch(presentation.presenting, open => { if (!open && active.value) leave() }, { flush:'sync' })
  watch(station.filming, entered => {
    if (!entered) {
      if (active.value) leave()
      phase.value = 'off'
      began.value = visible.value = null
      result.value = ''
      return
    }
    if (used) return
    used = true
    if (!landing || !station.landingFilm.value || !safe() || !latest ||
        !window.performance?.now || !window.requestAnimationFrame || !window.cancelAnimationFrame) return
    began.value = Math.round(now())
    active.value = true
    phase.value = 'arming'
    mark('preparing')
    // These are ceilings only. No timer is allowed to start playback.
    soft = setTimeout(() => finish('limit'), 7000)
    hard = setTimeout(leave, 8500)
    document.addEventListener?.('visibilitychange', visibility)
    window.addEventListener('pagehide', leave)
    start()
  }, { flush:'sync' })
  watch(safe, ok => { if (!ok && active.value) leave() }, { flush:'sync' })
  function retire() {
    latest = null
    if (active.value) clear()
    phase.value = 'off'
    began.value = visible.value = null
    result.value = ''
  }
  onBeforeUnmount(retire)
  return { active, phase, began, visible, result, event, render, retire, leave,
    skip:() => finish('skipped'), seek:time => finish('manual', time) }
}
