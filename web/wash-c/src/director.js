import { ref, computed, onScopeDispose } from 'vue'
import { autoplay } from './intro.js'
import { confirmSimulator } from './adapter.js'

export function useDirector(state,pending,notify) {
  const waiting = ref(autoplay(location.search)), playing = ref(false), elapsed = ref(0)
  const cinema = computed(() => waiting.value || playing.value)
  const simulator = ref(null)
  const canStart = computed(() => {
    const v = state.value
    return simulator.value===true && !pending.value && v.source==='sim' && v.online && v.engine &&
       !v.leftDoor && !v.rightDoor && !v.speed && v.view==='orbit'
  })
  const query = new URLSearchParams(location.search)
  if (query.get('scene')==='autumn' && typeof window.fetch==='function') {
    const controller = new AbortController()
    onScopeDispose(() => controller.abort())
    confirmSimulator(controller.signal).then(ok => {
      if (!controller.signal.aborted) simulator.value=ok
    })
  }
  let timer
  function reset() {
    clearTimeout(timer)
    playing.value = waiting.value = false
  }
  function arm(ms) {
    clearTimeout(timer)
    timer = setTimeout(() => {
      try { if (cinema.value) send?.('skip') }
      finally { reset(); notify('开场未响应，已恢复控制台') }
    },ms)
  }
  let send
  function play(action) {
    send = action
    elapsed.value=0
    waiting.value=true
    arm(12000)
    try { if (!action('play')) reset() }
    catch { reset() }
  }
  function event(d) {
    if (typeof d.active!=='boolean' || !Number.isFinite(d.time)) return
    elapsed.value = d.time
    if (!d.active) return reset()
    waiting.value=false
    playing.value=true
    arm(6500)
  }
  function skip(action) {
    try { if (cinema.value) action('skip') }
    finally { reset() }
  }
  function bind(action) { send=action }
  if (waiting.value) arm(50000)
  onScopeDispose(reset)
  return { waiting,playing,elapsed,cinema,canStart,simulator,event,reset,play,skip,bind }
}
