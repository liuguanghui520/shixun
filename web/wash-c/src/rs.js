import { computed, ref, shallowRef } from 'vue'
import { vehicleFor } from './vehicle.js'

export const cameras = { normal:'常规', rear3:'左后', top:'车顶', cockpit:'座舱' }
const stowed = { rearLeft:false, rearRight:false, tail:false, brush:false, arm:0 }
const initial = vehicleId => ({
  vehicleId, wing:false, steer:0, camera:'normal', ...stowed, pan:0, tilt:0
})
const clamp = (x, lo, hi) => Math.max(lo, Math.min(hi, x))
const level = n => Number.isFinite(n) && n >= 0 && n <= 1
const simulated = car => car.source === 'local' || (car.source === 'sim' && car.online === true)
const olderPlayer = v => !('frameCount' in v || 'armActual' in v) && typeof v.model === 'string' && !!v.model.trim() &&
  ['rearLeft','rearRight','tail'].every(k=>typeof v[k] === 'boolean') &&
  ['speed','pan','tilt','wheelAngle','doorAngle','tailAngle','brushAngle','brushX','panAngle','tiltAngle']
    .every(k=>Number.isFinite(v[k]))
// The PVVehicle rig allows a 1% tolerance at the full deployment stop.
export const fullReach = arm => arm >= .99

// This model never enters a vehicle snapshot. Every message is scoped to the
// car whose ApplyState has already reached the player.
export function useRS(field, notify, state, busy, canWork = () => true, reserved = () => false) {
  const settings = shallowRef(initial(state.value.vehicleId))
  const enabled = ref(false), open = ref(false)
  const car = computed(() => vehicleFor(state.value.vehicleId))
  // The bridge retracts on leaving work. Keep the outbound goal separate
  // from its real travel and from the legacy player's manual controls.
  const returning = ref(false), armActual = ref(null), legacy = ref(false)
  let working = false, enhanced = false, lastPV = -1, rendered = -1, since = -1
  const held = shallowRef(null)
  const manual = computed(() => legacy.value && !!held.value)
  const model = computed(() => manual.value ? {...settings.value,...held.value} : settings.value)
  const obstructed = computed(() => {
    const m = settings.value
    return m.vehicleId === state.value.vehicleId &&
      !!(m.rearLeft || m.rearRight || m.tail || m.arm || m.brush || returning.value || manual.value)
  })
  const moving = computed(() => state.value.speed > 0 || field.settings.value.tour)
  const ready = computed(() => enabled.value && settings.value.vehicleId === state.value.vehicleId)
  const parked = computed(() => ready.value && !busy.value && !moving.value && !reserved())
  let send

  function clearWash() {
    working = returning.value = false
    armActual.value = held.value = null
  }
  function mark(frame) {
    if (Number.isSafeInteger(frame) && frame >= 0) rendered = Math.max(rendered, frame)
  }
  function awaitStow(previous) {
    armActual.value = null
    // Metrics, cinema-render and PV use Time.frameCount on this one canvas.
    // SetField can synchronously report a pose already sampled this frame.
    since = Math.max(lastPV, rendered)
    held.value = enhanced ? null : previous
    returning.value = !legacy.value
  }
  function work(active) {
    const leaving = working && !active
    working = active
    const m = settings.value
    if (!leaving || m.vehicleId !== 'CAR_001' || m.vehicleId !== state.value.vehicleId) return
    if (!m.arm && !m.brush) return
    if (simulated(state.value)) awaitStow({arm:m.arm,brush:m.brush})
    // SetStation already called StowEquipment. No extra SetRS or POST.
    settings.value = {...m,arm:0,brush:false}
  }
  function vehicleFrame(v) {
    const s = state.value
    if (!ready.value || !v || v.vehicleId !== s.vehicleId || !simulated(s) ||
        !level(v.arm) || typeof v.brush !== 'boolean') return
    if (!enhanced && olderPlayer(v)) {
      legacy.value = true
      returning.value = false
      return
    }
    const f = v.frameCount
    if (!Number.isSafeInteger(f) || f < 0 || f <= lastPV || !level(v.armActual)) return
    lastPV = f
    enhanced = true
    legacy.value = false
    if (s.vehicleId !== 'CAR_001') return
    if (held.value) returning.value = true
    held.value = null
    if (returning.value && (f <= since || v.arm !== 0 || v.brush)) return
    armActual.value = v.armActual
    if (v.armActual === 0) returning.value = false
  }
  function releaseControl() {
    if (state.value.vehicleId !== 'CAR_001' || settings.value.vehicleId !== 'CAR_001') return
    clearWash()
    if (settings.value.arm || settings.value.brush) settings.value = {...settings.value, arm:0, brush:false}
  }
  function detach() {
    clearWash()
    legacy.value = enhanced = false
    lastPV = rendered = since = -1
    send = null
    open.value = enabled.value = false
    settings.value = initial(state.value.vehicleId)
  }
  function update(patch) {
    if (!send) return
    const next = { ...settings.value, ...patch }
    if (next.vehicleId !== state.value.vehicleId) return
    try {
      send(JSON.stringify(next))
      if (send) settings.value = next
    } catch {
      detach()
      notify('本地设备控制不可用，请检查车队构建')
    }
  }
  function resetVehicle() {
    clearWash()
    update(initial(state.value.vehicleId))
  }
  function attach(callback) {
    send = callback
    resetVehicle()
  }
  function confirm() { enabled.value = !!send }
  function steer(degrees) {
    const limit = car.value?.steering
    if (reserved() || !ready.value || !limit || !Number.isFinite(degrees)) return
    const angle = clamp(Math.round(degrees), -limit, limit)
    if (angle !== settings.value.steer) update({ steer:angle })
  }
  function camera(id) {
    if (!ready.value || !Object.hasOwn(cameras, id)) return
    if (field.settings.value.aerial) field.setAerial(false)
    if (settings.value.camera !== id) update({ camera:id })
  }
  function aerial(active) {
    if (settings.value.camera !== 'normal') update({ camera:'normal' })
    field.setAerial(active)
  }
  function stow() {
    const m = settings.value
    if (m.rearLeft || m.rearRight || m.tail || m.arm || m.brush) update(stowed)
  }
  function toggleDoor(key) {
    if (parked.value && car.value.kind === 'pickup' && ['rearLeft', 'rearRight', 'tail'].includes(key))
      update({ [key]:!settings.value[key] })
  }
  function setArm(value) {
    if (!parked.value || returning.value || car.value.kind !== 'cleaner' || !Number.isFinite(value)) return
    const arm = clamp(Math.round(value * 100) / 100, 0, 1)
    // Legacy controls may stop/reduce an old indication, but the bridge
    // must never receive that stale target on a steering or camera change.
    if (manual.value) {
      if (arm >= held.value.arm) return
      held.value = arm ? {arm,brush:fullReach(arm) && held.value.brush} : null
      return update({arm:0,brush:false})
    }
    if (!arm && settings.value.arm && simulated(state.value) &&
        (working || !field.settings.value.field || field.autumn)) awaitStow(null)
    // Outside the work bay, the only permitted arm motion is retraction.
    if (arm > settings.value.arm && !canWork()) return
    if (arm !== settings.value.arm) update({ arm, brush:fullReach(arm) && settings.value.brush })
  }
  function toggleBrush() {
    if (!parked.value || returning.value || car.value.kind !== 'cleaner') return
    if (manual.value && held.value.brush) {
      held.value = {...held.value,brush:false}
      return update({arm:0,brush:false})
    }
    if (!fullReach(settings.value.arm)) return
    if (settings.value.brush || canWork()) update({ brush:!settings.value.brush })
  }
  function gimbal(key, value) {
    if (reserved() || !ready.value || car.value.kind !== 'observer' || !Number.isFinite(value)) return
    const angle = Math.round(value)
    if (key === 'pan') update({ pan:clamp(angle, -180, 180) })
    if (key === 'tilt') update({ tilt:clamp(angle, -45, 60) })
  }
  function resetGimbal() {
    if (!reserved() && ready.value && car.value.kind === 'observer') update({ pan:0, tilt:0 })
  }
  return { enabled:ready, open, settings, model, returning, armActual, manual, work, vehicleFrame, mark, releaseControl, attach, confirm, resetVehicle, detach, steer, camera, aerial,
    obstructed, parked, moving, stow, toggleDoor, setArm, toggleBrush, gimbal, resetGimbal }
}
