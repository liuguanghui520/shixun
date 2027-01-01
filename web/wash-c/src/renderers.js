export const names = {webgpu:'WebGPU', webgl:'WebGL 2', three:'Three.js'}
export function initialRenderer(search) {
  const requested = new URLSearchParams(search).get('renderer')
  return Object.hasOwn(names, requested) ? requested : 'webgpu'
}
export function fallback(target, forced) {
  if (target === 'webgpu') return forced ? null : 'webgl'
  return target === 'webgl' ? 'three' : null
}

export function acceptsEvent(kind, canvasId, detail) {
  // WebGL builds predate canvasId. Never allow a tagged event for another
  // canvas through the compatibility path, including during teardown.
  if (kind === 'webgpu') return detail?.canvasId === canvasId
  return detail?.canvasId == null || detail.canvasId === canvasId
}

const gl = {
  loaderUrl:'/unity/Build/webgl.loader.js',
  dataUrl:'/unity/Build/webgl.data',
  frameworkUrl:'/unity/Build/webgl.framework.js',
  codeUrl:'/unity/Build/webgl.wasm',
  streamingAssetsUrl:'/unity/StreamingAssets'
}
export function parseManifest(input, origin) {
  if (input?.api !== 'WebGPU' || !String(input?.buildId ?? '').trim())
    throw new Error('构建清单缺少版本或 API 信息')
  const manifest = { buildId:String(input.buildId) }
  for (const key of Object.keys(gl)) {
    const path = input[key]
    if (typeof path !== 'string' || !path.trim()) throw new Error('构建清单缺少 '+key)
    const url = new URL(path, origin)
    if (url.origin !== origin || !['http:', 'https:'].includes(url.protocol))
      throw new Error('构建资源应来自同一站点')
    manifest[key] = path
  }
  return manifest
}
export async function resolveBuild(kind, signal) {
  if (kind === 'webgl') return gl
  if (window.isSecureContext === false) throw new Error('当前页面不是安全上下文，WebGPU 需通过 http://127.0.0.1 / localhost 本机回环或 HTTPS 访问')
  if (!navigator.gpu?.requestAdapter) throw new Error('浏览器未提供 WebGPU')
  // Some browsers expose the API even when GPU policy denies all adapters.
  // Avoid downloading a whole player and waiting for its startup timeout.
  let timer
  try {
    const adapter = await Promise.race([
      navigator.gpu.requestAdapter(),
      new Promise(resolve => { timer = setTimeout(() => resolve(null), 5000) })
    ])
    if (!adapter) throw new Error('no adapter')
  } catch {
    throw new Error('未能获取 WebGPU 适配器')
  } finally {
    clearTimeout(timer)
  }
  signal.throwIfAborted()
  const response = await fetch('/pv/manifest.json',{signal, cache:'no-store'})
  if (!response.ok) throw new Error('构建清单不可用（HTTP '+response.status+'）')
  let value
  try { value = await response.json() } catch { throw new Error('构建清单格式无效') }
  return parseManifest(value, window.location.origin)
}

// The two exports may use identically named globals. Always load the requested
// script and capture its own factory in its load callback. Never reuse a global
// left behind by an older build, including when switching back after a failure.
export function loadFactory(url, signal) {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted()
    const keys = ['createTuanjieInstance', 'createUnityInstance']
    const prior = keys.map(key => window[key])
    const script = document.createElement('script')
    const finish = (factory, error) => {
      script.onload = script.onerror = null
      signal.removeEventListener('abort', abort)
      script.remove()
      if (factory) resolve(factory)
      else reject(error)
    }
    const abort = () => finish(null, signal.reason)
    script.src = url
    script.async = false
    script.onload = () => {
      const key = keys.find((k,i) => typeof window[k] === 'function' && window[k] !== prior[i])
      finish(key && window[key], new Error('加载器没有导出新的引擎入口'))
    }
    script.onerror = () => finish(null, new Error('加载器不可用'))
    signal.addEventListener('abort', abort, {once:true})
    document.head.appendChild(script)
  })
}

export function apiName(raw) {
  if (typeof raw !== 'string') return ''
  if (/^webgpu$/i.test(raw.trim())) return 'WebGPU'
  if (/^webgl\s*2\b/i.test(raw.trim()) || /^OpenGLES3$/i.test(raw.trim())) return 'WebGL 2'
  return ''
}

// Provide actionable local diagnostics without echoing URLs or driver logs.
export function engineFailure(error) {
  const message = String(error?.message ?? error ?? '')
  if (/device (?:was )?lost|devicelost/i.test(message)) return '图形设备已断开'
  if (/adapter|no supported gpu/i.test(message)) return '找不到可用的图形适配器'
  if (/out of memory|memory allocation/i.test(message)) return '图形内存不足'
  if (/failed to fetch|networkerror|404|unable to load/i.test(message)) return '构建资源加载失败'
  if (/webassembly|wasm/i.test(message)) return 'WebAssembly 初始化失败'
  return '引擎启动失败'
}

export async function drain(promise, limit = 5000) {
  let timer
  try {
    await Promise.race([promise, new Promise(resolve => { timer = setTimeout(resolve, limit) })])
  } catch { /* A lost GPU can reject Quit(). Continue only on a new canvas. */ }
  finally { clearTimeout(timer) }
}
