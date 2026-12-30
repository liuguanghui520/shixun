import { computed, ref } from 'vue'

export const lights = Object.freeze(['day', 'gold', 'night'])

// A station look is local to the running player. Keep transport data, camera
// selection and the independent quality panel's light angle untouched.
export function useHelios(state, search, notify) {
  const query = new URLSearchParams(search).get('light')
  const preferred = ref(lights.includes(query) ? query : 'gold')
  let daylight = preferred.value === 'day' ? 'day' : 'gold'
  const live = computed(() => !['sim','local'].includes(state.value.source))
  const locked = computed(() => live.value || state.value.night)
  const current = computed(() => state.value.night ? 'night' : live.value ? 'day' : preferred.value)
  const params = new URLSearchParams(search)
  const clamp = x => Number.isFinite(+x) ? Math.round(Math.min(3,Math.max(0,+x))*100)/100 : 1
  const power = ref(clamp(params.get('beam') || '1'))
  const facilities = ref(params.get('facilities') !== '0')
  let send, previous
  function strength(value) {
    if (locked.value || current.value === 'night' || !send) return
    power.value = clamp(value)
    sync()
  }
  function toggleFacilities() {
    if (live.value || !send) return
    facilities.value = !facilities.value
    sync()
  }

  function sync() {
    if (!send) return
    const phase = lights.indexOf(current.value)
    const request = {phase}
    if (!live.value && power.value !== 1) request.power = power.value
    if (!live.value && !facilities.value) request.facilities = false
    const key = state.value.vehicleId + '/' + JSON.stringify(request)
    if (key === previous) return
    try {
      send(JSON.stringify(request))
      previous = key
    } catch {
      notify('光照切换未响应，请检查电站构建')
    }
  }
  function detach() { send = previous = undefined }
  function onField(next, callback) {
    if (next.autumn || !next.field) return detach()
    send = callback
    sync()
  }
  function select(light) {
    if (!send || locked.value || !lights.includes(light)) return
    if (light !== 'night') daylight = light
    preferred.value = light
    sync()
  }
  function toggle() { select(current.value === 'night' ? daylight : 'night') }
  function restoreDaylight() { preferred.value = daylight }
  return { current, locked, live, power, strength, facilities, toggleFacilities, onField, sync, select, toggle, restoreDaylight, detach }
}
