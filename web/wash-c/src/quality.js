import { ref, watch } from 'vue'

export const tiers = ['性能', '平衡', '极致', '电影']
export const storageKey = 'car.cinema.quality.v1'
export const effects = {
  reflections: '环境反射',
  shadows: '实时阴影',
  coating: '车漆涂层',
  bloom: '泛光',
  aa: '抗锯齿',
  hdrEnv: '高动态光影',
  ao: '环境遮蔽',
  microDetail: '微表面细节',
  contactBlur: '接触柔化倒影',
  dynamics: '车身动态'
}

const limit = (n, min, max, fallback) =>
  Number.isFinite(n) ? Math.max(min, Math.min(max, n)) : fallback

// Keep the JS-only render scale out of the engine and vehicle protocols.
// Only send the extended anti-aliasing flag to WebGPU engines that support it.
export function qualityMessage(value, extended = false) {
  const q = value || {}
  const tier = q.tier===3 ? (extended ? 3 : 2) : [0,1,2].includes(q.tier) ? q.tier : 1
  const flag = (name, fallback) => typeof q[name] === 'boolean' ? q[name] : fallback
  const message = {
    tier,
    reflections: flag('reflections', true),
    shadows: flag('shadows', tier !== 0),
    coating: flag('coating', true),
    bloom: flag('bloom', tier !== 0),
    exposure: limit(q.exposure, -1, 1, 0),
    reflectionStrength: limit(q.reflectionStrength, 0, 2, 1),
    lightAngle: limit(q.lightAngle, -180, 180, 0)
  }
  if (extended) {
    message.aa = flag('aa', true)
    message.hdrEnv = flag('hdrEnv', true)
    message.ao = flag('ao', true)
    message.microDetail = flag('microDetail', tier !== 0)
    message.contactBlur = flag('contactBlur', true)
    message.dynamics = flag('dynamics', true)
  }
  return message
}

function normalize(value) {
  return { ...qualityMessage(value, true), scale: limit(value?.scale, .75, 2.5, null) }
}
export function useQuality() {
  let cached
  try { cached = JSON.parse(localStorage.getItem(storageKey)) } catch { /* Storage is optional. */ }
  const route = new URLSearchParams(globalThis.location?.search)
  if (route.get('quality') === 'cinema')
    cached = { ...cached, tier:3, aa:cached?.tier === 3 ? cached.aa : true }
  else if (!cached && route.get('scene')==='autumn' && !globalThis.window?.matchMedia?.('(pointer: coarse)').matches)
    cached = { tier:2, aa:true }
  const settings = ref(normalize(cached))
  const pixels = ref(null)
  const saved = ref(true)
  const status = ref('')
  watch(settings, value => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(value))
      saved.value = true
    } catch { saved.value = false }
  })
  function set(change) { settings.value = normalize({ ...settings.value, ...change }) }
  function preset(tier) {
    // Keep art direction constant while comparing quality levels.
    const { exposure, reflectionStrength, lightAngle, scale } = settings.value
    settings.value = normalize({ tier, exposure, reflectionStrength, lightAngle, scale })
  }
  function reset() { settings.value = normalize() }
  return { settings, pixels, saved, status, set, preset, reset }
}

// Multipliers are absolute CSS-to-buffer ratios. A high-density phone must not
// multiply its devicePixelRatio by another full supersampling factor.
export function bufferSize(width, height, settings, device = {}) {
  if (!(width > 0 && height > 0)) return null
  const dpr = limit(device.dpr, .5, 4, 1)
  const ratio = limit(settings.scale, .75, 2.5,
    [1, limit(dpr, 1.5, 1.75, 1.5), limit(dpr, 2, 2.25, 2), 2.25][settings.tier])
  const low = (device.memory > 0 && device.memory <= 4) || (device.cores > 0 && device.cores <= 4)
  const ceiling = low ? 1920000 : device.mobile ? 2880000 : settings.tier===3 ? 8294400 : 4608000
  // Retain a meaningful quality step on large displays even when all three
  // presets would otherwise be clamped to the same maximum buffer.
  const budget = ceiling * (settings.scale == null ? [.48, .76, 1, 1][settings.tier] : 1)
  const factor = Math.min(ratio, Math.sqrt(budget/(width*height)), 4096/width, 4096/height)
  return {
    width: Math.max(1, Math.floor(width*factor)),
    height: Math.max(1, Math.floor(height*factor)),
    ratio, limited: factor < ratio - .001
  }
}

// Frame-time targets, not claims about the display refresh rate. All three
// recovery thresholds are reachable on a 60 Hz presentation clock.
const budgets = {default:20, drive:18.5, inspect:27.5}
export function adaptiveBudget() {
  let factor=1, slow=0, fast=0, delay=4, average=0, profile='default'
  let probation=0, resistance=0
  function settle() {
    slow=fast=average=0
    delay=4
  }
  return {
    get factor() { return factor },
    settle,
    reset() { factor=1; probation=resistance=0; settle() },
    update(fps, mode='default') {
      if (profile!==mode) {
        profile=mode
        probation=resistance=0
        settle()
      }
      if (!Number.isFinite(fps) || fps<=0) { slow=fast=average=0; return false }
      if (delay>0) { delay--; return false }
      const budget=budgets[profile]
      const ms=Math.min(100,1000/fps)
      average=average ? average+.36*(ms-average) : ms
      // A single shader stall, an invalid report or a cut cannot force a step.
      slow=ms>budget*1.18 && average>budget*1.18 ? slow+1 : 0
      fast=ms<budget*.96 && average<budget*.96 ? fast+1 : 0
      if (probation>0) probation--
      if (slow>=3 && factor>.625) {
        factor-=.125
        // A failed upward probe lengthens the next recovery window.
        if (probation>0) resistance=Math.min(30,resistance+10)
        probation=0
      } else if (fast>=10+resistance && factor<1) {
        factor+=.125
        if (!probation) resistance=Math.max(0,resistance-5)
        probation=14
      } else return false
      settle()
      return true
    }
  }
}

export function observeBuffer(canvas, quality, intent = () => 'default', capture = () => !!canvas.closest?.('.presenting')) {
  let runtime, timer, requested, reported, screenSize
  const pacing=adaptiveBudget()
  let lastTier, lastMode
  function policy() {
    const mode=intent()
    const {tier,scale}=quality.settings.value
    // The live fleet tour shares the full-window layout, not capture settings.
    const auto=scale==null && (tier>=2 || mode!=='default') && !capture()
    return {mode,auto}
  }
  function read(metrics) {
    if (!requested) return
    const {mode,auto}=policy()
    const valid = n => Number.isSafeInteger(n) && n > 0
    if (metrics) {
      const w = metrics.bufferWidth, h = metrics.bufferHeight
      reported = valid(w) && valid(h) ? { width:w, height:h } : null
      screenSize = valid(metrics.width) && valid(metrics.height) ? metrics.width + ' × ' + metrics.height : ''
      if (!auto || document.hidden) pacing.settle()
      if (auto && !document.hidden && pacing.update(metrics.fps,mode)) {
        // car-metrics is emitted synchronously inside the engine's Update.
        // The swap texture for this frame still has the previous extent.
        // Coalesce with presentation / observer changes after submission.
        schedule()
        return
      }
      if (lastMode!==mode && !auto && requested.adaptive) schedule()
    }
    lastMode=mode
    const { width, height } = reported || canvas
    quality.pixels.value = {
      width, height, screenSize, ratio: requested.ratio,
      effective: width / Math.max(1, canvas.clientWidth), adaptive: auto && requested.adaptive,
      budgetMs:auto ? budgets[mode] : null, budgetMode:mode,
      limited: requested.limited || width < requested.width || height < requested.height
    }
    return { width, height }
  }
  function resize(force = false) {
    clearTimeout(timer)
    const target = bufferSize(canvas.clientWidth, canvas.clientHeight, quality.settings.value, {
      dpr: window.devicePixelRatio, memory: navigator.deviceMemory, cores: navigator.hardwareConcurrency,
      mobile: window.matchMedia('(pointer: coarse)').matches
    })
    if (!target) return
    const {tier,scale}=quality.settings.value
    const {mode,auto}=policy()
    if (lastTier!==tier || scale!=null || (!auto && mode==='default' && tier<2)) pacing.reset()
    lastTier=tier
    target.adaptive=auto && pacing.factor<1
    if (target.adaptive) {
      target.width=Math.max(1,Math.floor(target.width*pacing.factor))
      target.height=Math.max(1,Math.floor(target.height*pacing.factor))
    }
    requested = target
    const { width, height } = target
    if (force || canvas.width !== width || canvas.height !== height) {
      reported = null
      screenSize = ''
      try {
        runtime?.setCanvasSize?.(width, height, false)
      } catch { /* Some engine builds only expose the HTML canvas. */ }
      if (canvas.width !== width) canvas.width = width
      if (canvas.height !== height) canvas.height = height
    }
    read()
  }
  const schedule = () => {
    clearTimeout(timer)
    timer = setTimeout(resize, 90)
  }
  const observer = new ResizeObserver(schedule)
  observer.observe(canvas.parentElement)
  window.addEventListener('resize', schedule)
  resize()
  return {
    read, resize, schedule,
    connect(module) { runtime = module; resize(true) },
    dispose() {
      clearTimeout(timer)
      observer.disconnect()
      window.removeEventListener('resize', schedule)
    }
  }
}
