import { nextTick, ref, watch } from 'vue'
import { nextCinemaFrame } from './cinemaCanvasSave.js'
import { acceptsEvent } from './renderers.js'

let captureSerial = 0

// Inspect the PNG signature and IHDR without allocating another full image or
// recompressing the engine's frame. Reject a stale/resized or CSS-sized frame.
export async function verifyCapture(detail, expected) {
  const { blob, width, height } = detail || {}
  if (!(blob instanceof Blob) || blob.type !== 'image/png' || blob.size < 33)
    throw new Error('未收到有效的 PNG 画面')
  const header = new DataView(await blob.slice(0, 24).arrayBuffer())
  if (header.getUint32(0) !== 0x89504e47 || header.getUint32(4) !== 0x0d0a1a0a ||
      header.getUint32(8) !== 13 || header.getUint32(12) !== 0x49484452)
    throw new Error('画面格式无效')
  if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height) || width < 1 || height < 1 ||
      width !== expected.width || height !== expected.height ||
      header.getUint32(16) !== width || header.getUint32(20) !== height)
    throw new Error('画面尺寸已变化，请重新保存')
  return blob
}

export function captureName(vehicleId, { width, height }, now = new Date()) {
  const pad = (n, len = 2) => String(n).padStart(len, '0')
  const day = now.getFullYear() + pad(now.getMonth() + 1) + pad(now.getDate())
  const time = pad(now.getHours()) + pad(now.getMinutes()) + pad(now.getSeconds()) + pad(now.getMilliseconds(), 3)
  const car = /^CAR_00[123]$/.test(vehicleId) ? vehicleId : 'Car'
  return car + '_' + day + '_' + time + '_' + width + 'x' + height + '.png'
}

// The existing engine plug-in handles wheel and single-pointer input. Reuse
// its wheel path for touch pinch and avoid rotating mid-pinch.
function pinchZoom(canvas) {
  const touches = new Map()
  let distance = 0, pinching = false
  function span() {
    const [a, b] = touches.values()
    return Math.hypot(a.clientX - b.clientX, a.clientY - b.clientY)
  }
  function down(e) {
    if (e.pointerType !== 'touch') return
    touches.set(e.pointerId, e)
    if (touches.size === 2) {
      distance = span()
      pinching = true
    }
  }
  function move(e) {
    if (!touches.has(e.pointerId)) return
    touches.set(e.pointerId, e)
    if (!pinching) return
    e.stopImmediatePropagation()
    if (touches.size !== 2) return
    const next = span()
    if (next > 0 && distance > 0) {
      const deltaY = Math.max(-200, Math.min(200, Math.log(distance / next) * 800))
      canvas.dispatchEvent(new WheelEvent('wheel', {deltaY, cancelable:true}))
    }
    distance = next
  }
  function up(e) {
    touches.delete(e.pointerId)
    if (touches.size === 0) pinching = false
    if (touches.size === 2) distance = span()
  }
  const events = {pointerdown:down, pointermove:move, pointerup:up, pointercancel:up, lostpointercapture:up}
  for (const [name, fn] of Object.entries(events)) canvas.addEventListener(name, fn, true)
  return () => {
    for (const [name, fn] of Object.entries(events)) canvas.removeEventListener(name, fn, true)
    touches.clear()
  }
}

export function usePresentation(state, notify) {
  const presenting = ref(false), confirmed = ref(false), saving = ref(false), feedback = ref('')
  const urls = new Map()
  let engine, pending, removePinch, restore, entryTimer, captureTimer, statusTimer
  const send = (method, arg) => engine.instance.SendMessage('CarBridge', method, arg)
  function release(url) {
    clearTimeout(urls.get(url))
    URL.revokeObjectURL(url)
    urls.delete(url)
  }
  function releaseAll() {
    for (const url of urls.keys()) release(url)
  }
  function download(blob, name) {
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = name
    link.hidden = true
    document.body.appendChild(link)
    try { link.click() }
    finally {
      link.remove()
      // Leave the browser time to consume the Blob before invalidating it.
      urls.set(url, setTimeout(() => release(url), 15000))
    }
  }
  function finish(request, message = '', ok = false) {
    if (pending !== request) return
    pending = null
    request.cancelFrame?.()
    request.stopWatch?.()
    request.observer?.disconnect()
    saving.value = false
    clearTimeout(captureTimer)
    clearTimeout(statusTimer)
    feedback.value = message
    if (message) statusTimer = setTimeout(() => { feedback.value = '' }, 3200)
    if (request.engine.kind === 'webgpu') {
      const { canvasId, requestId, source, width, height } = request
      window.dispatchEvent(new CustomEvent('car-cinema-save', {
        detail: { canvasId, requestId, source, width, height, ok }
      }))
    }
  }
  function current(request) {
    if (pending !== request || !presenting.value || !confirmed.value || !engine?.requested ||
        engine !== request.engine || state.value.vehicleId !== request.vehicleId ||
        state.value.source !== request.origin) return false
    const { canvas, instance } = engine
    const { width, height, module, input } = request
    if (!canvas.isConnected || canvas.id !== request.canvasId || canvas.width !== width ||
        canvas.height !== height || instance.Module !== module) return false
    if (engine.kind !== 'webgpu') return true
    if (module?.canvas && module.canvas !== canvas) return false
    if (input && (module.carTwinInput !== input || !input.presenting || !input.live?.())) return false
    return true
  }
  function check(request) {
    if (current(request)) return true
    finish(request, '画面已变化，请重新保存')
    return false
  }
  function nativeCapture(request) {
    if (!check(request) || request.source === 'engine') return
    request.source = 'engine'
    // Keep the old readback's full timeout budget even after a canvas miss.
    captureTimer = setTimeout(() => finish(request, '保存超时，请重试'), 10000)
    try { send('RequestCapture', String(request.requestId)) }
    catch { finish(request, '引擎暂时无法保存画面') }
  }
  async function accept(request, detail) {
    if (!check(request)) return
    let blob
    try { blob = await verifyCapture(detail, request) }
    catch (error) {
      if (request.source === 'canvas') nativeCapture(request)
      else finish(request, error.message || '保存失败，请重试')
      return
    }
    if (!check(request)) return
    try {
      const actual = engine.buffer.read()
      if (actual.width !== request.width || actual.height !== request.height)
        throw new Error('画面尺寸已变化，请重新保存')
      download(blob, captureName(request.vehicleId, request))
      finish(request, '已开始下载 · ' + request.width + ' × ' + request.height, true)
    } catch (error) { finish(request, error.message || '保存失败，请重试') }
  }
  function onCapture(event) {
    const request = pending
    if (request?.source !== 'engine' || request.claimed || !confirmed.value || !engine) return
    if (!acceptsEvent(engine.kind, engine.canvas.id, event.detail)) return
    if (engine.kind === 'webgpu' && event.detail?.requestId !== request.requestId) return
    request.claimed = true
    accept(request, event.detail)
  }
  function saveFrame(event) {
    if (!event?.isTrusted || !presenting.value || !confirmed.value || !engine?.requested ||
        pending || !engine.canvas.isConnected) return
    engine.buffer.resize()
    const { width, height } = engine.buffer.read()
    const requestId = engine.kind === 'webgpu' ? ++captureSerial : 1
    const module = engine.instance.Module
    const request = { engine, width, height, requestId, vehicleId:state.value.vehicleId, claimed:false,
      origin:state.value.source, canvasId:engine.canvas.id, module, input:module?.carTwinInput,
      source:'canvas' }
    pending = request
    saving.value = true
    feedback.value = ''
    if (!check(request)) return
    request.stopWatch = watch([() => state.value.vehicleId, () => state.value.source],
      () => finish(request, '车辆已切换，请重新保存'), {flush:'sync'})
    if (engine.kind === 'webgpu') {
      if (typeof MutationObserver !== 'undefined') {
        request.observer = new MutationObserver(() => finish(request, '画面尺寸已变化，请重新保存'))
        request.observer.observe(engine.canvas, { attributes:true, attributeFilter:['width','height','id'] })
      }
      try {
        request.cancelFrame = nextCinemaFrame(request, () => current(request), (blob, timedOut) => {
          if (!check(request)) return
          if (timedOut) return finish(request, '图片编码超时，请稍后重试')
          if (!blob) return nativeCapture(request)
          accept(request, { blob, width, height })
        })
      } catch { /* A sealed module can still handle RequestCapture. */ }
    }
    if (!request.cancelFrame) nativeCapture(request)
  }
  function leave(signal = true) {
    if (!presenting.value) return
    const current = engine
    presenting.value = confirmed.value = false
    clearTimeout(entryTimer)
    if (pending) finish(pending)
    clearTimeout(statusTimer)
    feedback.value = ''
    removePinch?.()
    removePinch = undefined
    if (signal && current?.requested) {
      try { send('SetPresentation', '0') } catch { /* The WebGL context may be gone. */ }
    }
    if (current) current.requested = false
    const previous = restore
    restore = null
    nextTick(() => {
      if (presenting.value || !previous) return
      if (engine === current && current?.canvas.isConnected) current.buffer.resize()
      window.scrollTo({left: previous.x, top: previous.y, behavior: 'instant'})
      previous.focus?.focus({ preventScroll:true })
    })
  }
  function onPresentation({detail}) {
    if (!engine?.requested || !presenting.value || typeof detail?.active !== 'boolean') return
    if (!acceptsEvent(engine.kind, engine.canvas.id, detail)) return
    clearTimeout(entryTimer)
    if (!detail.active) return leave(false)
    confirmed.value = true
  }
  async function enter() {
    if (!engine || presenting.value || !engine.canvas.isConnected) return
    const current = engine
    restore = { x:window.scrollX, y:window.scrollY, focus:document.getElementById('presentation-enter') || document.getElementById('station-pure') }
    presenting.value = true
    await nextTick()
    if (engine !== current || !presenting.value) return
    try {
      current.buffer.resize()
      removePinch = pinchZoom(current.canvas)
      current.requested = true
      entryTimer = setTimeout(() => {
        leave()
        notify('引擎未确认纯净展示，已返回控制台')
      }, 6000)
      send('SetPresentation', '1')
    } catch {
      leave()
      notify('无法进入纯净展示，请稍后重试')
    }
  }
  function pageHide() {
    leave()
    releaseAll()
  }
  function attach(instance, canvas, buffer, kind) {
    if (engine) detach()
    engine = { instance, canvas, buffer, kind, requested: false }
    window.addEventListener('car-presentation', onPresentation)
    window.addEventListener('car-capture', onCapture)
    window.addEventListener('pagehide', pageHide)
  }
  function detach() {
    pageHide()
    engine = null
    window.removeEventListener('car-presentation', onPresentation)
    window.removeEventListener('car-capture', onCapture)
    window.removeEventListener('pagehide', pageHide)
  }
  return { presenting, confirmed, saving, feedback, enter, exit: () => leave(), saveFrame, attach, detach }
}
