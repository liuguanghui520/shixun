import { computed, ref, shallowRef } from 'vue'

import { vehicleFor } from './vehicle.js'

const studio = () => ({ field:false, tour:false, aerial:false })

// This is a page-local display mode. Never write a synthetic speed or sequence
// back into the state from the vehicle API.
export function useField(state, search, notify, simulator = null, canDrive = () => true) {
  const params = new URLSearchParams(search)
  const initial = params.get('scene') !== 'studio'
  const autumn = params.get('scene') === 'autumn'
  const settings = shallowRef(studio())
  const enabled = ref(false)
  const canTour = computed(() => {
    const v = state.value
    return canDrive() && !!vehicleFor(v.vehicleId) && v.engine && !v.leftDoor && !v.rightDoor &&
      v.speed === 0 && (v.source === 'local' || (v.source === 'sim' && v.online)) &&
      (!autumn || !simulator || simulator.value === true)
  })
  // On a bend or during acceleration, the simulator
  // can be travelling below the cruise target. Keep server telemetry intact.
  const courseSpeed = ref(null)
  function speedSample(detail) {
    if (settings.value.tour && !autumn && detail.field && detail.tour && Number.isFinite(detail.speed))
      courseSpeed.value = Math.min(120,Math.max(0,detail.speed))
  }
  const displaySpeed = computed(() => settings.value.tour
    ? courseSpeed.value ?? vehicleFor(state.value.vehicleId)?.tourSpeed ?? 0 : state.value.speed)
  let send, first = true

  function apply(next) {
    if (!send) return
    courseSpeed.value = null
    const field = !!next.field
    const value = { field, tour:field && !!next.tour && canTour.value, aerial:field && !!next.aerial }
    try {
      send(JSON.stringify(autumn ? {...value, autumn:true} : value))
      settings.value = value
    } catch {
      detach()
      notify('场景暂不可用，请检查 WebGPU 构建')
    }
  }
  function attach(callback) {
    send = callback
    enabled.value = true
    const tour = autumn ? params.get('tour') !== '0' : params.get('tour') === '1'
    apply({ field:first && initial, tour:first && tour, aerial:false })
    first = false
  }
  function detach() {
    send = undefined
    enabled.value = false
    settings.value = studio()
  }
  function select(field) {
    if (settings.value.field !== field) apply({ field })
  }
  function setAerial(aerial) {
    if (settings.value.field && settings.value.aerial !== aerial)
      apply({ ...settings.value, aerial })
  }
  function toggleTour() {
    if (settings.value.field && (canTour.value || settings.value.tour))
      apply({ ...settings.value, tour:!settings.value.tour })
  }
  function stopTour() {
    if (settings.value.tour) apply({ ...settings.value, tour:false })
  }
  function onState(value, before, switched) {
    // Reassert the previous tour only once the new vehicle is known to be
    // stationary. A manual stop stays stopped across both SSE and switches.
    if (switched || (settings.value.tour && before.source === 'local' && value.source !== 'local')) {
      apply(settings.value)
    } else if (!canTour.value || value.speed !== before.speed) stopTour()
  }
  return { speedSample, autumn, enabled, settings, displaySpeed, canTour, attach, detach, select, setAerial, toggleTour, stopTour, onState }
}
