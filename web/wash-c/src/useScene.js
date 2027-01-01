import { computed, ref, onMounted, onBeforeUnmount, watch } from 'vue'
import { observeBuffer, qualityMessage } from './quality.js'
import { usePresentation } from './presentation.js'
import { useField } from './field.js'
import { useStation } from './station.js'
import { useHelios } from './helios.js'
import { useRepair } from './repair.js'
import { useRepairWarmup } from './repairWarmup.js'
import { useFilm } from './film.js'
import { useFilmWarmup } from './filmWarmup.js'
import { useGlint } from './glint.js'
import { useRS } from './rs.js'
import { useWashC } from './washC.js'
import { useDriveD } from './driveD.js'
import { names, initialRenderer, fallback, acceptsEvent, resolveBuild, loadFactory, apiName, engineFailure, drain } from './renderers.js'

let canvasSerial = 0

export function useScene(host, state, quality, notify, intro = null, transport = {}) {
  const presentation = usePresentation(state, notify)
  const connecting = computed(() => transport.link?.value === 'connecting')
  const busy = computed(() => connecting.value || !!transport.pending?.value)
  const field = useField(state, location.search, notify, intro?.simulator, () => !rs.obstructed.value && !station.reserved.value && !wash.locked.value && !drive.enabled.value)
  const rs = useRS(field, notify, state, busy, () => station.canWork.value, () => station.reserved.value || wash.locked.value || drive.enabled.value)
  const station = useStation(field, rs, state, transport, notify, presentation.presenting)
  const helios = useHelios(state, location.search, notify)
  const forced = new URLSearchParams(location.search).get('renderer') === 'webgpu'
  const target = ref(initialRenderer(location.search))
  const mode = ref('loading'), reason = ref(''), progress = ref(0), buildId = ref('')
  const fps = ref(null), api = ref('')
  function still(shot,u,sweep) {
    active?.cinema?.('SetAwakeFrame',JSON.stringify({shot,u,sweep}))
  }
  function opening(action) {
    if (!active?.cinema) return false
    active.cinema('Awakening',action)
    return true
  }
  let active, generation = 0, retiring = Promise.resolve()
  const wash = useWashC(station, field, rs, state, transport, json => active?.cinema?.('SetWashC',json), notify)
  const drive = useDriveD(station, field, rs, state, transport, notify, json => {
    if (!active?.cinema) throw new Error('Missing driving bridge')
    active.cinema('SetDriveD',json)
  }, wash)
  const repair = useRepair(station, json => active?.cinema?.('SetRepair', json), notify)
  repair.warmup = useRepairWarmup(station, repair, state, api, quality, presentation)
  const cinemaCommand = json => active?.cinema?.('SetCinema', json)
  const film = useFilm(station, cinemaCommand, notify)
  film.warmup = useFilmWarmup(station, film, presentation, state, quality, api)
  const glint = useGlint(station, state, field, quality, helios, transport, cinemaCommand, notify)
  // Local review tool. It has no network or control path.
  const inspect = (metres, view, study=0) => {
    if (!active?.cinema || !Number.isFinite(metres)) return false
    active.cinema('InspectGrove', JSON.stringify({metres,view,study}))
    return true
  }
  onMounted(() => { window.groveInspect = inspect })
  onBeforeUnmount(() => { if(window.groveInspect === inspect) delete window.groveInspect })
  function stop() {
    drive.detach()
    const old = active
    active = null
    if (old) retiring = old.release()
  }

  async function start(kind = initialRenderer(location.search), failures = []) {
    if (forced && kind && kind !== 'webgpu') return
    stop()
    // A cold drive deep link can still be waiting for its very first select.
    // Neither fallback renderer has a driving bridge to settle that request.
    if (!forced && kind !== 'webgpu' && drive.enabled.value) drive.leave()
    const token = ++generation
    target.value = kind
    mode.value = 'loading'
    reason.value = failures.join('；')
    progress.value = 0
    fps.value = null
    api.value = buildId.value = ''
    quality.pixels.value = null
    quality.status.value = ''
    await retiring
    if (token !== generation || !host.value) return
    if (!kind) {
      mode.value = 'error'
      return
    }
    const gpu = kind === 'webgpu'
    const canvas = document.createElement('canvas')
    canvas.id = 'car-canvas-' + (++canvasSerial)
    canvas.dataset.renderer = kind
    canvas.setAttribute('aria-label', '车辆三维预览')
    host.value.replaceChildren(canvas)
    const controller = new AbortController()
    const { signal } = controller
    const alive = () => generation === token && !signal.aborted && canvas.isConnected
    let instance, creating, scene, timer, ready = false, connected = false, latest, buffer
    const session = {
      update: null, settings: null,
      async release() {
        intro?.reset()
        controller.abort()
        clearTimeout(timer)
        repair.warmup.retire()
        film.warmup.retire()
        wash.detach()
        station.detach()
        helios.detach()
        rs.detach()
        field.detach()
        presentation.detach()
        buffer?.dispose()
        try {
          // A lost context may already have freed the driver resources.
          if (scene) await drain(Promise.resolve().then(() => scene.dispose()))
          // If a switch happened mid-launch, quit the retiring instance as
          // soon as its promise resolves, including after the bounded wait.
          if (creating) await drain(creating.then(player => player?.Quit?.()))
        } finally { canvas.remove() }
      }
    }
    active = session
    function fail(message) {
      if (!alive()) return
      const next = fallback(kind, forced)
      start(next, [...failures, names[kind] + ' · ' + message])
    }
    function listen(name, fn) {
      window.addEventListener(name, e => {
        if (alive() && creating && acceptsEvent(kind, canvas.id, e.detail)) fn(e.detail)
      }, { signal })
    }
    function metrics(detail) {
      if (!alive() || !detail) return
      const actual = apiName(detail.api)
      if (actual && kind !== 'three' && actual !== names[kind])
        return fail('引擎实际报告 ' + actual)
      if (actual) {
        api.value = actual
        if (connected) clearTimeout(timer)
        if (gpu && connected) { rs.confirm(); rs.mark(detail.frameCount) }
      }
      if (Number.isFinite(detail.fps)) fps.value = Math.round(detail.fps)
      buffer?.read(detail)
    }
    canvas.addEventListener('webglcontextlost', e => {
      e.preventDefault()
      fail('图形上下文丢失')
    }, { signal, once:true })
    timer = setTimeout(() => fail(instance ? '未收到引擎就绪事件' : '启动超时'), gpu ? 90000 : 20000)

    if (kind === 'three') {
      try {
        const { createStudio } = await import('./studio.js')
        if (!alive()) return
        scene = createStudio(canvas, state.value, metrics)
        session.update = scene.apply
        mode.value = 'three'
        clearTimeout(timer)
      } catch { fail('无法启动三维预览，请检查硬件加速') }
      return
    }

    buffer = observeBuffer(canvas, quality, () => {
      // Keep a single budget from the first curtain through all three owners.
      if (drive.flow.active.value) return 'drive'
      if (!drive.enabled.value) return 'default'
      return drive.moving.value ? 'drive' : 'inspect'
    }, () => presentation.presenting.value || !!intro?.cinema?.value)
    function sendQuality(settings) {
      latest = qualityMessage(settings, gpu)
      quality.status.value = 'sent'
      try { instance.SendMessage('CarBridge','ApplyQuality',JSON.stringify(latest)) }
      catch { quality.status.value = 'unsupported' }
    }
    session.settings = (value, before) => {
      if (!alive()) return
      if (value.tier !== before.tier || (value.scale === null && before.scale !== null)) buffer.resize()
      else if (value.scale !== before.scale) buffer.schedule()
      if (connected) sendQuality(value)
    }
    function connect() {
      if (!alive() || !ready || !instance || connected) return
      clearTimeout(timer)
      buffer.connect(instance.Module)
      if (!alive()) return
      connected = true
      if (gpu) session.cinema = (name,data) => {
        if (alive() && connected) instance.SendMessage('CarBridge',name,data)
      }
      mode.value = 'unity'
      if (gpu && !api.value) timer = setTimeout(() => fail('未收到图形 API 确认'), 45000)
      sendQuality(quality.settings.value)
      if (!alive()) return
      let previous, switching = false
      function sendField(json) {
        if (intro?.waiting.value) {
          const request = JSON.parse(json)
          if (request.tour && intro.canStart.value) json = JSON.stringify({...request,intro:true})
          else intro.reset()
        }
        const next = JSON.parse(json)
        if (station.reserved.value && (!next.field || next.tour || next.aerial)) station.follow()
        // SetField(false) destroys access to Site. Leave the bay first so
        // the player's own work-exit path stows the brush in the studio too.
        if (station.view.value === 'work' && (!next.field || next.autumn)) station.follow()
        instance.SendMessage('CarBridge','SetField',json)
        if (alive()) station.onField(next, data => instance.SendMessage('CarBridge','SetStation',data))
        if (alive()) helios.onField(next, data => instance.SendMessage('CarBridge','SetHelios',data))
      }
      let deferred = false
      session.update = data => {
        deferred = gpu && !drive.beforeState(data)
        if (deferred) return
        // Do not replay a local placeholder as the new car while its GET is
        // pending. The first accepted state owns the whole switch transaction.
        if (gpu && connecting.value) {
          if (station.repairing.value || station.filming.value || station.waitingFilm.value) station.follow()
          switching = true
          return
        }
        const switched = switching || previous?.vehicleId !== data.vehicleId
        if (gpu) station.beforeState(data)
        if (gpu && !switched && data.speed > 0) rs.stow()
        try { instance.SendMessage('CarBridge','ApplyState',JSON.stringify(data)) }
        catch { return fail('车辆通信失败') }
        if (!gpu || !alive()) return
        if (!previous) {
          if (drive.enabled.value) field.attach(sendField)
          rs.attach(json => instance.SendMessage('CarBridge','SetRS',json))
          if (api.value === 'WebGPU') rs.confirm()
          if (alive() && !drive.enabled.value) field.attach(sendField)
        } else {
          if (switched && !drive.enabled.value) rs.resetVehicle()
          if (alive()) field.onState(data, previous, switched)
          if (alive() && switched && drive.enabled.value) rs.resetVehicle()
          if (alive() && !switched) station.onState(previous)
          if (alive()) helios.sync()
        }
        if (alive()) drive.afterState(data)
        previous = data
        switching = false
      }
      session.resume = () => { if (deferred && alive()) session.update(state.value) }
      session.update(state.value)
      if (alive()) presentation.attach(instance, canvas, buffer, kind)
    }
    listen('car-ready', () => { ready = true; connect() })
    listen('car-metrics', metrics)
    if (gpu) listen('car-field', station.progress)
    if (gpu) listen('car-pv', rs.vehicleFrame)
    if (gpu) listen('car-drive-d', drive.event)
    if (gpu) listen('car-washc', wash.event)
    if (gpu) listen('car-repair', sample => {
      if (drive.enabled.value) drive.repairEvent(sample)
      else repair.warmup.event(sample)
    })
    if (gpu) listen('car-cinema', film.warmup.event)
    if (gpu) listen('car-cinema-render', sample => {
      rs.mark(sample?.frameCount)
      film.warmup.render(sample)
      repair.warmup.render(sample)
    })
    if (gpu) listen('car-glint', glint.event)
    if (gpu && intro) listen('car-awake', intro.event)
    if (gpu) listen('car-device-lost', () => fail('图形设备已断开'))
    listen('car-quality', detail => {
      if (!latest || !detail) return
      if (Object.entries(latest).every(([key, expected]) =>
        typeof expected === 'number' ? Number.isFinite(detail[key]) && Math.abs(detail[key]-expected)<.001
          : detail[key] === expected)) quality.status.value = 'confirmed'
    })
    let phase = '无法读取构建清单'
    try {
      const {loaderUrl, buildId:id, ...urls} = await resolveBuild(kind, signal)
      if (!alive()) return
      buildId.value = id || ''
      phase = '加载器不可用'
      const create = await loadFactory(loaderUrl, signal)
      if (!alive()) return
      phase = '引擎启动失败'
      creating = Promise.resolve().then(() => {
        signal.throwIfAborted()
        return create(canvas, {
          ...urls,
          companyName:'CarTwin', productName:'Car', productVersion:'1.0',
          matchWebGLToCanvasSize:false,
          showBanner: (message, type) => { if (type === 'error') fail(engineFailure(message)) }
        }, p => { if (alive()) progress.value = Math.round(p*100) })
      })
      instance = await creating
      if (typeof instance?.SendMessage !== 'function') return fail('引擎实例缺少通信入口')
      connect()
    } catch (error) {
      fail(creating ? engineFailure(error) : error instanceof TypeError ? phase : error?.message || phase)
    }
  }

  watch([state, connecting], ([value]) => active?.update?.(value))
  watch(drive.closing, closing => { if (!closing) active?.resume?.() })
  watch(quality.settings, (value, before) => active?.settings?.(value,before))
  onMounted(() => start())
  onBeforeUnmount(() => { stop(); generation++ })
  return { mode, target, forced, buildId, reason, progress, fps, api, start, presentation, field, rs, station, helios, repair, film, glint, still, opening, wash, drive }
}
