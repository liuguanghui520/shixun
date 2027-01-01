import { computed, nextTick, ref, shallowRef, watch } from 'vue'

// This is a single eight-second move, independent of the six-shot film.
// The current WebGPU session filters the canvas ID before invoking event().
export function useGlint(station, state, field, quality, helios, transport, send, notify) {
  const frame = shallowRef(null), adapter = ref(null)
  const active = computed(() => station.enabled.value && station.view.value === 'glint' &&
    !station.reserved.value)
  const candidate = computed(() => {
    const q = quality.settings.value, scene = field.settings.value
    // Start the online read only after this player's first WebGPU metrics.
    return active.value && station.playerReady.value && q.tier === 3 && q.reflections && q.reflectionStrength > 0 &&
      helios.current.value !== 'night' && !scene.aerial && !scene.tour &&
      station.filmAllowed.value && transport.link?.value !== 'connecting' &&
      (!transport.selected || transport.selected.value === state.value.vehicleId)
  })
  const available = computed(() => candidate.value && adapter.value === true)
  const ready = computed(() => available.value && !station.busy.value)
  let listening = false, waiting = false
  function clear() {
    listening = waiting = false
    frame.value = null
  }
  // Adapter approval is scoped to this mount, vehicle and source. A pending
  // response from a previous selection cannot enable a new shot.
  watch([candidate, () => state.value.vehicleId, () => state.value.source],
    async ([wanted], _, clean) => {
      clear()
      adapter.value = null
      if (!wanted) return
      const controller = new AbortController()
      clean(() => controller.abort())
      // Let synchronous handovers settle before starting an online read
      // (e.g. a film request clearing its pending flag and setting its view).
      await Promise.resolve()
      if (controller.signal.aborted) return
      const ok = await station.simulator(controller.signal)
      if (!controller.signal.aborted) adapter.value = ok
    }, { immediate:true, flush:'sync' })
  watch([helios.current, () => quality.settings.value.lightAngle], clear, { flush:'sync' })

  function event(detail) {
    if (!listening || !available.value || !detail) return
    const {time, duration, playing} = detail
    if (!Number.isFinite(time) || time < 0 || time > 8 ||
        duration !== 8 || typeof playing !== 'boolean') return
    // A paused or completed move can still receive an explicit cancellation
    // when the viewer grabs the camera. Do not revive it with old ticks.
    if (!waiting && !frame.value?.playing && (time !== 0 || playing)) return
    frame.value = {time, duration, playing}
    waiting = false
    if (!playing && time === 0) listening = false
  }
  function control(op, time) {
    if (!ready.value) return
    const command = {op}
    if (op === 'glintSeek') {
      if (!Number.isFinite(time)) return
      command.time = Math.min(8, Math.max(0, time))
    }
    // The send may synchronously dispatch the first frame.
    listening = waiting = true
    try { send(JSON.stringify(command)) }
    catch { clear(); notify('镜前运镜未响应，请检查 WebGPU 构建') }
  }
  const toggle = () => control(frame.value?.playing ? 'glintPause' : 'glintPlay')
  const seek = time => control('glintSeek', time)
  return { active, available, ready, adapter, frame, toggle, seek, event }
}

export function useGlintHUD(active, presenting) {
  const pure = computed(() => active.value && presenting.value)
  const visible = ref(true), hud = ref()
  watch(pure, (enabled, _, clean) => {
    visible.value = true
    if (!enabled) return
    let timer
    function hide() {
      const el = hud.value
      if (el?.querySelector?.('button:active,input:active')) return wake()
      if (el?.contains?.(document.activeElement)) document.activeElement.blur()
      visible.value = false
    }
    function wake(e) {
      if (e?.key === 'Escape') return
      const focusFirst = !visible.value && e?.key === 'Tab'
      visible.value = true
      if (focusFirst) {
        e.preventDefault()
        nextTick(() => hud.value?.querySelector?.('button:enabled')?.focus({preventScroll:true}))
      }
      clearTimeout(timer)
      timer = setTimeout(hide, 2200)
    }
    const events = ['pointermove','pointerdown','pointerup','pointercancel','wheel','keydown','focusin']
    for (const name of events) window.addEventListener(name, wake, true)
    wake()
    clean(() => {
      clearTimeout(timer)
      for (const name of events) window.removeEventListener(name, wake, true)
    })
  }, {flush:'sync'})
  return { pure, visible, hud }
}
