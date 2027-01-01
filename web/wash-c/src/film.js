import { computed, shallowRef, watch } from 'vue'

export const filmCuts = Object.freeze([
  { time:0, label:'光塔初见' },
  { time:7, label:'掠过镜海' },
  { time:13, label:'储热双罐' },
  { time:20, label:'环路运维' },
  { time:26, label:'聚光之心' },
  { time:33, label:'全站环阵' }
])
export const filmDuration = 40

export function landingTime(search) {
  const raw = new URLSearchParams(search).get('filmTime')?.trim()
  if (!raw || !/^(?:\d+(?:\.\d*)?|\.\d+)$/.test(raw)) return null
  const t = Number(raw)
  return Number.isFinite(t) && t <= filmDuration ? t : null
}

// A car-cinema event is the only clock, even while scrubbing. SetStation can
// synchronously emit the first sample before it returns to the JS caller.
export function useFilm(station, send, notify) {
  const frame = shallowRef(null)
  const ready = computed(() => station.filming.value && !!frame.value && !station.busy.value && station.filmAllowed.value)
  let session = 0, cue = null, firstTimer
  watch(station.filming, (active, _, clean) => {
    session++
    frame.value = null
    if (!active) return
    cue = station.landingFilm.value ? landingTime(location.search) : null
    firstTimer = setTimeout(() => {
      if (!frame.value && station.filming.value) {
        station.follow()
        notify('引擎未返回电影画面，已恢复控制台')
      }
    }, 8500)
    clean(() => { clearTimeout(firstTimer); session++ })
  }, { flush:'sync' })

  function control(op, value) {
    if (!ready.value) return
    const message = { op }
    if (op === 'seek') {
      if (!Number.isFinite(value)) return
      message.time = Math.max(0, Math.min(filmDuration, value))
    } else if (!['play', 'pause', 'restart'].includes(op)) return
    try { send(JSON.stringify(message)) }
    catch {
      station.follow()
      notify('电影播放控制未响应，已恢复控制台')
    }
  }
  function event(sample) {
    if (!station.filming.value || !station.filmAllowed.value || !sample) return
    const { time, duration, shot, playing } = sample
    if (duration !== filmDuration || !Number.isFinite(time) || time < 0 || time > duration ||
        !Number.isInteger(shot) || shot < 1 || shot > filmCuts.length || typeof playing !== 'boolean') return
    clearTimeout(firstTimer)
    frame.value = { time, duration, shot, playing }
    if (cue !== null) {
      const time = cue, entry = session
      cue = null
      // Avoid re-entering the player from its own frame callback.
      queueMicrotask(() => { if (entry === session) control('seek', time) })
    }
  }
  return { frame, ready, control, event }
}
