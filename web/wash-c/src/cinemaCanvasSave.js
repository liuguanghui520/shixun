// Tuanjie 2022.3.62t20, webgpu.framework.js. Browser.mainLoop.runIter
// reads Module.postMainLoop immediately after returning from the player.
// Only the copy must happen there. Never acquire a context on the source.
function hasContent(ctx, width, height) {
  // Allow even one code of variation on a very dark night. Check the middle
  // first, then the rest if it happens to be completely featureless.
  const y = Math.floor(height / 2)
  const row = ctx.getImageData(0, y, width, 1).data
  const differs = bytes => {
    for (let i = 0; i < bytes.length; i += 4) {
      if (bytes[i] !== row[0] || bytes[i+1] !== row[1] || bytes[i+2] !== row[2]) return true
    }
    return false
  }
  if (differs(row)) return true
  for (let top = 0; top < height; top += 256) {
    if (differs(ctx.getImageData(0, top, width, Math.min(256, height-top)).data)) return true
  }
  return false
}

// null means unsupported. Once installed this is a one-shot lease. The caller
// owns request identity, cancellation and the engine fallback.
export function nextCinemaFrame(request, current, result) {
  const { engine, width, height, module: runtime, input } = request
  const { canvas } = engine
  const stage = canvas.closest?.('.stage')?.dataset
  if (engine.kind !== 'webgpu' || stage?.api !== 'WebGPU' || stage.status !== 'unity' ||
      !runtime || runtime.canvas !== canvas || !input || typeof input.live !== 'function' ||
      width < 1 || height < 1 || width * height > 8294400) return null

  const key = 'postMainLoop'
  const descriptor = Object.getOwnPropertyDescriptor(runtime, key)
  if (descriptor && !descriptor.writable) return null
  const previous = runtime[key]
  if (previous != null && typeof previous !== 'function') return null
  let done = false, copied = false, output, timer
  function restore() {
    if (runtime[key] !== afterFrame) return
    if (descriptor) Object.defineProperty(runtime, key, descriptor)
    else delete runtime[key]
  }
  function cancel() {
    if (done) return
    done = true
    clearTimeout(timer)
    restore()
    if (output) {
      output.width = output.height = 0
      output = null
    }
  }
  function settle(blob, timedOut = false) {
    if (done) return
    cancel()
    result(blob, timedOut)
  }
  function encode(ctx) {
    if (done) return
    try {
      if (!ctx || !current() || !hasContent(ctx, width, height)) return settle(null)
      // Browser encoding cannot be cancelled. Never race it against a second
      // encoder in RequestCapture if the browser hasn't called back yet.
      timer = setTimeout(() => settle(null, true), 20000)
      output.toBlob(blob => settle(blob), 'image/png')
    } catch { settle(null) }
  }
  function afterFrame(...args) {
    // Restore before entering any external callback. Keep its exact this,
    // arguments, return value and exception behaviour, even if it re-enters.
    if (copied || done) return previous?.apply(this, args)
    copied = true
    clearTimeout(timer)
    restore()
    let value
    try { value = previous?.apply(this, args) }
    catch (error) {
      queueMicrotask(() => settle(null))
      throw error
    }
    if (done) return value
    let ctx
    try {
      if (current()) {
        output = document.createElement('canvas')
        output.width = width
        output.height = height
        ctx = output.getContext('2d', { alpha:false, colorSpace:'srgb', willReadFrequently:true })
        if (ctx) ctx.drawImage(canvas, 0, 0)
      }
    } catch { ctx = null }
    // Leave the engine call stack before any fallback SendMessage.
    queueMicrotask(() => encode(ctx))
    return value
  }
  Object.defineProperty(runtime, key, descriptor ? { ...descriptor, value:afterFrame } :
    { value:afterFrame, configurable:true, writable:true })
  timer = setTimeout(() => settle(null), 4000)
  return cancel
}
