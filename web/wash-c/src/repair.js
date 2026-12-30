import { computed, shallowRef, watch } from 'vue'

export const repairCameras = Object.freeze({ auto:'自动', wide:'全景', tool:'工具', bed:'货斗' })
export const stages = Object.freeze(['进场','展开','定位','咬合','复位','复核','收纳','完成'])
export const duration = 24

// Engine samples own the clock, tool contact, latch angle and reset signal.
// No timeline state is copied to a vehicle snapshot or a remote command.
export function useRepair(station, send, notify) {
  const frame = shallowRef(null)
  const available = computed(() => station.repairing.value && !station.busy.value)
  watch(station.repairing, () => { frame.value = null }, { flush:'sync' })

  function event(sample) {
    if (!station.repairing.value || !sample) return
    const { time, duration:span, stage, camera, playing, engaged, reset, angle } = sample
    if (span !== duration || !Number.isFinite(time) || time < 0 || time > span ||
        !Number.isInteger(stage) || stage < 0 || stage >= stages.length ||
        typeof camera !== 'string' || !Object.hasOwn(repairCameras, camera) ||
        typeof playing !== 'boolean' || typeof engaged !== 'boolean' ||
        typeof reset !== 'boolean' || !Number.isFinite(angle)) return
    frame.value = { time, stage, camera, playing, engaged, reset, angle }
  }

  function control(op, value) {
    if (!available.value) return
    const message = { op }
    if (op === 'seek') {
      if (!Number.isFinite(value)) return
      message.time = Math.min(duration, Math.max(0, value))
    } else if (op === 'camera') {
      if (typeof value !== 'string' || !Object.hasOwn(repairCameras, value)) return
      message.camera = value
    } else if (op !== 'play' && op !== 'pause' && op !== 'replay') return
    try { send(JSON.stringify(message)) }
    catch { notify('检修演示未响应，请检查 WebGPU 构建') }
  }
  return { frame, available, control, event }
}
