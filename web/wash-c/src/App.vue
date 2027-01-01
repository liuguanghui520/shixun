<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import {
  Activity, BatteryMedium, Thermometer, ChevronDown, Check, Sun, Moon, Power, Orbit,
  Maximize, Minimize, Layers, Move3d, CarFront, Car, RefreshCw, Radio,
  Gauge, X, CircleAlert, SlidersHorizontal, CloudOff, Box, ScanLine, Download, LoaderCircle,
  Warehouse, Route, Map, Navigation, Play, Leaf, PanelsTopLeft, Scan, Mountain, Grid2x2,
  PanelTop, Columns3, Droplets, LocateFixed, UtilityPole, TowerControl, Database,
  Building2, Truck, Wrench, Sunset, Clapperboard
} from 'lucide-vue-next'
import { initialVehicle, shotGroups } from './station.js'
import { cars, views, useVehicle } from './vehicle.js'
import { useScene } from './useScene.js'
import { names } from './renderers.js'
import { useQuality, tiers } from './quality.js'
import { cameras, fullReach } from './rs.js'
import QualityPanel from './QualityPanel.vue'
import Opening from './Opening.vue'
import RepairStrip from './RepairStrip.vue'
import FilmStrip from './FilmStrip.vue'
import FilmPreparation from './FilmPreparation.vue'
import GlintMotion from './GlintMotion.vue'
import DriveStrip from './DriveStrip.vue'
import DriveMap from './DriveMap.vue'
import FlowFOverlay from './FlowFOverlay.vue'
import { taskLabels } from './driveD.js'
import { useGlintHUD } from './glint.js'
import { autoplay, saveAutoplay } from './intro.js'
import { useDirector } from './director.js'
const params = new URLSearchParams(window.location.search)
const { selected, car, state: s, link, pending, notice, command:vehicleCommand, notify } = useVehicle(initialVehicle(params))
const host = ref()
const quality = useQuality()
const { pixels, settings } = quality
const intro = useDirector(s, pending, notify)
const { waiting, playing, elapsed, cinema, canStart, simulator } = intro
const autoNext = ref(autoplay('?scene=autumn&tour=1'))
function changeAuto(enabled) {
  autoNext.value = enabled
  if (!saveAutoplay(undefined,enabled)) notify('浏览器无法保存自动播放偏好')
}
const { mode, target, forced, buildId, reason, progress, fps, api, start, presentation, field, rs, station, helios, repair, film, glint, still, opening, wash, drive } = useScene(host, s, quality, notify, intro, {link, pending, selected})
const { enabled:driving, frame:driveFrame, job:driveJob, patrol, car:driveCar } = drive
const { flow } = drive
const { active:showingFlow, sample:flowFrame } = flow
const selectionLocked = computed(() => showingFlow.value || washing.value || !drive.canSwitch.value)
const browseLocked = computed(() => showingFlow.value || washing.value || !drive.canBrowse.value)
function startFlow() {
  if (!flow.canStart.value || presenting.value || cinema.value) return
  menu.value = ''
  inspecting.value = tuning.value = dockMap.value = false
  flow.start()
}
const browseHint = computed(() => !driving.value ? '' : driveJob.value ? '请先按 X 退出作业并等待收妥' :
  browseLocked.value ? '先停车并结束巡线，再切换场景' : '将退出驾驶并停止所有车辆的巡线')
const dockMap = ref(false)
watch(driving, on => { if (!on) dockMap.value = false })
const currentCamera = computed(() => drive.stale.value ? '待同步' : driveJob.value ? '作业运镜' : drive.camera.value || '待同步')
const driveName = computed(() => selected.value === 'CAR_001' ? '西镜清洗' : selected.value === 'CAR_002' ? '东镜检修' : '无人巡检')
const driveGear = computed(() => !driveFrame.value ? '—' : driveFrame.value.speed < -.02 ? 'R' : driveFrame.value.speed > .02 ? 'D' : 'P')
function selectCar(id) {
  if (selectionLocked.value) return
  menu.value = ''
  selected.value = id
}
intro.bind(opening)
const { sample: washFrame, locked: washing, allowed: washAllowed, ready: washReady } = wash
const inBay = computed(() => station.view.value === 'work' && car.value.kind === 'cleaner')
const { view: stationView, shownGuide, enabled: atStation, busy: stationBusy, canWork } = station
const { repairing, waitingRepair, reserved, filming, waitingFilm, filmAllowed } = station
const { frame: filmFrame, ready: filmReady } = film
const { active: preparing, phase: prepPhase, began: prepStart, visible: prepVisible, result: prepResult } = film.warmup
const { frame: glintFrame, active: glintView, available: glintAllowed, ready: glintReady, adapter: glintAdapter } = glint
const { pure: glintPure, visible: glintVisible, hud: glintHUD } = useGlintHUD(glintView, presentation.presenting)
const { current: light, locked: lightLocked, live: liveLight, power: beam, facilities: plant } = helios
const lighting = [
  {id:'day', name:'日光', icon:Sun},
  {id:'gold', name:'金辉', icon:Sunset},
  {id:'night', name:'夜景', icon:Moon}
]
const night = computed(() => atStation.value ? light.value === 'night' : s.value.night)
const glintHint = computed(() => {
  if (night.value) return '夜间定日镜已停放'
  const q = settings.value
  if (q.tier !== 3 || !q.reflections || q.reflectionStrength <= 0)
    return '切至电影画质并开启环境反射，可查看塔身细节'
  return ''
})
const lockReason = computed(() => liveLight.value ? '昼夜跟随外部数据' : '已启用车辆夜景，关闭后可选光照')
function toggleNight() {
  if (disabled.value) return
  if (!atStation.value) return command('night', !s.value.night)
  if (stationBusy.value || liveLight.value) return
  // A previously commanded night scene can only be cleared explicitly via
  // this original control. The light selector itself never sends a command.
  if (s.value.night) {
    helios.restoreDaylight()
    return command('night', false)
  }
  helios.toggle()
}
const { available: repairReady } = repair
const { active:repairPreparing, phase:repairPhase, began:repairBegan,
  visible:repairVisible, result:repairResult, handoff:repairControl } = repair.warmup
const repairFrame = computed(() => repairPreparing.value ? null : repair.frame.value)
function command(key, value) {
  if (showingFlow.value) return
  if (driving.value && (key==='speed' || key==='view' || driveJob.value || !drive.ready.value)) return
  if (!reserved.value && !washing.value) return vehicleCommand(key, value)
}
const shotNotes = {
  site:'沿环形镜场俯瞰光热电站', fleet:'跟拍三车编队，保留当前巡航状态', normal:'跟随当前主车',
  block:'200 米镜场样板区', detail:'单面定日镜正面', back:'镜背骨架与驱动机构',
  tower:'吸热塔整体', receiver:'塔顶吸热器', island:'熔盐储热岛', yard:'升压站', office:'运维中心',
  work:'退出本页巡航并切换到清洗车，停车后可操作清洗装置'
}
const shotIcons = { yard:UtilityPole, tower:TowerControl, receiver:Sun, island:Database,
  office:Building2, fleet:Truck, site:Mountain, block:Grid2x2, detail:PanelTop,
  back:Columns3, work:Droplets, normal:LocateFixed }
function camera(id) {
  station.follow()
  rs.camera(id)
}
function aerial(on) {
  station.follow()
  rs.aerial(on)
}
const { enabled: fieldEnabled, settings: track, canTour } = field
const displaySpeed = computed(() => driving.value ? Math.abs(driveFrame.value?.speed ?? 0) : field.displaySpeed.value)
const stationEntryBlocked = computed(() => !atStation.value && car.value.kind==='cleaner' &&
  (rs.obstructed.value || rs.armActual.value > 0))
function openRoute(autumn) {
  if (driving.value) {
    if (autumn && !browseLocked.value) drive.leave(() => openRoute(true))
    return
  }
  if (!autumn && stationEntryBlocked.value) return
  if (field.autumn === autumn) return field.select(true)
  const url = new URL(window.location.href)
  url.searchParams.set('scene',autumn?'autumn':'field')
  url.searchParams.set('renderer','webgpu')
  url.searchParams.set('vehicleId', selected.value)
  url.searchParams.set('tour',track.value.tour || !track.value.field?'1':'0')
  url.searchParams.delete('present')
  url.searchParams.delete('view')
  url.searchParams.delete('stationView')
  url.searchParams.delete('route')
  url.searchParams.delete('arm')
  url.searchParams.delete('brush')
  window.location.assign(url.href)
}
function openStudio() {
  if (browseLocked.value) return
  if (driving.value) drive.leave(() => field.select(false))
  else field.select(false)
}
const { enabled: rsEnabled, open: inspecting, model, obstructed, parked, moving, returning, armActual } = rs
const isObserver = computed(() => car.value.kind === 'observer')
const blocked = computed(() => !!(s.value.leftDoor || s.value.rightDoor || obstructed.value))
const tourHint = computed(() => {
  if (washing.value) return '整镜清洗收妥后可巡航'
  if (filming.value || waitingFilm.value) return '退出电影后可巡航'
  if (reserved.value) return '退出检修后可巡航'
  if (link.value === 'connecting') return '正在同步车辆'
  if (returning.value) return '作业臂收回后可巡航'
  if (blocked.value) return obstructed.value ? '请先关闭车门或收起装置' : '请先关闭车门'
  if (!s.value.engine) return '请先开启动力'
  if (s.value.speed > 0) return '请先将车速归零'
  return canTour.value ? '仅本页 · '+car.value.tourSpeed+' km/h' : '需本地模拟状态'
})
const equipmentTitle = computed(() => ({pickup:'后排与货斗', cleaner:'清洗装置', observer:'巡检云台'})[car.value.kind])
const equipmentHint = computed(() => {
  if (washing.value) return '自动清洗中，手动操作暂时锁定'
  if (filming.value || waitingFilm.value) return '电影期间车辆控制已锁定。切换电站机位即可退出。'
  if (reserved.value) return '检修期间车辆控制已锁定。切换电站机位即可退出。'
  if (returning.value) return '刷辊已停，作业臂正在收回。完全收起后可行驶。'
  if (rs.manual.value) return '旧版未回传臂位，请停刷并手动确认收臂。'
  if (stationEntryBlocked.value) return '先在当前场景停刷并收起作业臂，再进入电站。'
  if (isObserver.value) return '行驶中可调节，切换至相机查看云台画面'
  if (moving.value) return track.value.tour ? '请先退出巡航，再操作车门或设备' : '请先将目标车速调至 0 km/h'
  if (car.value.kind === 'cleaner' && !canWork.value)
    return model.value.arm ? '当前仅可停刷或收臂，返回清洗机位后可继续作业' : '先切换到清洗机位，再展开作业臂'
  if (car.value.kind === 'cleaner' && !fullReach(model.value.arm))
    return model.value.arm ? '完全展开后可启动刷辊，行驶前请收起作业臂' : '请先完全展开作业臂，再启动刷辊'
  if (blocked.value) return car.value.kind === 'pickup' ? '行驶前请关闭全部车门和尾门' : '行驶前请关门并收起作业臂'
  return '停车可开合，行驶前请关闭全部车门'
})
const rear = [['rearLeft', '左后门'], ['rearRight', '右后门'], ['tail', '尾门']]
const axes = [['pan','水平',-180,180], ['tilt','俯仰',-45,60]]
const engines = forced ? {webgpu:names.webgpu} : names
const steeringLabel = computed(() => model.value.steer === 0
  ? (track.value.field ? '随路线' : '0°')
  : (model.value.steer < 0 ? '左 ' : '右 ') + Math.abs(model.value.steer) + '°')
function chooseView(id) {
  if (reserved.value || washing.value) return
  const restoring = model.value.camera !== 'normal' || stationView.value !== 'normal'
  station.follow()
  rs.camera('normal')
  if (!restoring || id !== s.value.view) command('view', id)
}
const { presenting, confirmed, saving, feedback, enter, exit, saveFrame } = presentation
// Reveal a deep link or restored shot on phones. Scroll only the affected
// camera row, never the page or the adjacent group.
watch([stationView, atStation, presenting], ([id, enabled, hidden]) => {
  if (!enabled || hidden || id === 'repair' || id === 'film') return
  const button = document.getElementById('station-' + id)
  const row = button?.parentElement
  if (!row || row.scrollWidth <= row.clientWidth) return
  const x = button.offsetLeft - row.scrollLeft
  if (x < 0 || x + button.offsetWidth > row.clientWidth)
    row.scrollLeft += x - (row.clientWidth - button.offsetWidth) / 2
}, { flush:'post' })
const frameId = Number(params.get('still'))
const replayable = computed(() => canStart.value && mode.value==='unity' && api.value==='WebGPU' &&
  track.value.field && track.value.tour && !track.value.aerial && model.value.camera==='normal' && !presenting.value)
async function playIntro() {
  if (!replayable.value || cinema.value) return
  tuning.value = inspecting.value = false
  if (params.get('film')==='1') await enter()
  intro.play(opening)
}
function skipIntro() { intro.skip(opening) }
watch([mode, target], () => {
  if (target.value !== 'webgpu' || mode.value==='error') intro.reset()
})
watch([simulator,track], () => {
  if (field.autumn && simulator.value===false && track.value.tour) field.stopTour()
})
if (params.get('scene') === 'studio' && [1,2,3].includes(frameId)) {
  const stop = watch([mode, api], async () => {
    if (mode.value !== 'unity' || api.value !== 'WebGPU') return
    stop()
    await enter()
    const frame = (shot) => still(shot, [0,.55,.60,.75][shot], shot === 3 ? .48 : -1)
    frame(frameId)
    const handler = e => {
      if (presenting.value && /^[123]$/.test(e.key)) frame(Number(e.key))
    }
    window.addEventListener('keydown',handler)
    const off = watch(presenting,on => {
      if (!on) { window.removeEventListener('keydown',handler); frame(0); off() }
    })
  },{flush:'post'})
}
if (params.get('present') === '1' && !station.linkFilm) {
  const stop = watch([mode,api,track], () => {
    if (mode.value !== 'unity' || api.value !== 'WebGPU' || !track.value.field) return
    stop()
    enter()
  }, {flush:'post'})
}
function requestFilm() {
  if (showingFlow.value) return
  if (driving.value) {
    if (!browseLocked.value) drive.leave(requestFilm)
    return
  }
  if (waitingFilm.value) return station.follow()
  if (filming.value) return enter()
  station.select('film')
}
function leaveFilm() {
  if (filming.value || waitingFilm.value) station.follow()
}
watch(filming, active => {
  if (!active) {
    if (presenting.value) exit()
    return
  }
  menu.value = ''
  tuning.value = inspecting.value = false
  if (!station.landingFilm.value || params.get('present') === '1') enter()
}, {flush:'post'})
const tuning = ref(false), qualityButton = ref()
function toggleQuality() {
  menu.value = ''
  tuning.value = !tuning.value
  if (!tuning.value) qualityButton.value?.focus({ preventScroll: true })
}
const menu = ref(''), expanded = ref(false), draft = ref(null)
const toggle = name => { menu.value = menu.value === name ? '' : name }
watch([menu,tuning,inspecting,presenting], values => {
  drive.blocked.value = values.some(Boolean)
}, {flush:'sync'})
const disabled = computed(() => showingFlow.value || washing.value || reserved.value || (driving.value && (!drive.ready.value || driveJob.value)) || !!pending.value || link.value === 'connecting' || liveLight.value ||
  (link.value !== 'local' && !s.value.online))
const status = computed(() => link.value === 'connecting' ? '连接中'
  : liveLight.value ? (link.value === 'local' ? '信号中断 · 只读' : s.value.source === 'replay' ? '回放 · 只读' : '外部数据 · 只读')
  : link.value === 'local' ? '服务离线 · 本地预览' : !s.value.online ? '模拟车辆离线' : '模拟在线')
const time = ref(new Date())
const renderName = computed(() => names[target.value] || '仅仪表')
const features = computed(() => {
  const list = [['engine', '动力系统'], ['headlight', '前照灯']]
  if (!isObserver.value) list.push(['leftDoor', '左前门'], ['rightDoor', '右前门'])
  return list
})
function featureDisabled(name) {
  if (driving.value && drive.moving.value && name !== 'headlight') return true
  return disabled.value || ((name === 'leftDoor' || name === 'rightDoor') && !s.value[name] && moving.value)
}
const speed = computed(() => draft.value ?? Math.round(s.value.speed))
const viewIcons = { orbit: Orbit, front: CarFront, side: Car, rear: CarFront }
let clock
function key(e) {
  if (e.key !== 'Escape') return
  if (showingFlow.value) {
    e.preventDefault()
    e.stopImmediatePropagation()
    if (!e.repeat) flow.exit()
    return
  }
  if (cinema.value) {
    e.preventDefault()
    e.stopImmediatePropagation()
    skipIntro()
    return
  }
  if (repairPreparing.value) {
    e.preventDefault()
    station.follow()
    return
  }
  if (filming.value || waitingFilm.value) {
    e.preventDefault()
    leaveFilm()
  } else if (presenting.value) {
    e.preventDefault()
    exit()
  }
  else if (menu.value) menu.value = ''
  else if (tuning.value) toggleQuality()
  else if (inspecting.value) inspecting.value = false
  else expanded.value = false
}
onMounted(() => {
  clock = setInterval(() => time.value = new Date(), 1000)
  window.addEventListener('keydown', key, true)
})
onBeforeUnmount(() => { clearInterval(clock); window.removeEventListener('keydown', key, true) })
watch([selected, blocked, reserved, () => s.value.engine], () => { draft.value = null })
function beginSpeed(e) {
  if (disabled.value || !s.value.engine || (blocked.value && +e.target.value > 0)) return
  field.stopTour()
  draft.value = +e.target.value
}
function halt() {
  if (driving.value) return drive.halt()
  if (reserved.value || washing.value) return
  field.stopTour()
  draft.value = null
  if (s.value.speed > 0) command('speed', 0)
}
async function setSpeed(e) {
  if (disabled.value || !s.value.engine || (blocked.value && +e.target.value > 0)) {
    draft.value = null
    return
  }
  field.stopTour()
  await command('speed', +e.target.value)
  draft.value = null
}
function armToggle() {
  if (!parked.value || returning.value) return
  if (!model.value.arm && !canWork.value) return station.select('work')
  rs.setArm(model.value.arm ? 0 : 1)
}
function toggleFeature(name) {
  if (featureDisabled(name)) return
  if (name === 'leftDoor' || name === 'rightDoor' || name === 'engine') field.stopTour()
  command(name, !s.value[name])
}
function chooseEngine(name) {
  menu.value = ''
  if (name !== target.value) start(name)
}
</script>

<template>
  <div class="shell" :inert="preparing || undefined" :class="{ dark: night, expanded, tuning, presenting: presenting || cinema || showingFlow, cinema, returning: playing && elapsed>10.8 }" @click="menu = ''">
    <div v-if="waiting" class="intro-wait" role="status"><span>光热巡检 · {{ car.name }}</span><progress max="100" :value="progress" aria-label="正在准备开场"/></div>
    <Opening v-if="cinema" :pending="waiting" :active="playing" :time="elapsed" @skip="skipIntro"/>
    <header :inert="showingFlow">
      <img src="/mark.svg" alt="" width="38" height="38">
      <h1>塔式熔盐光热电站</h1><span class="division"></span><span class="caption">环形镜场巡检</span>
      <div class="spacer"></div>
      <nav class="fleet" aria-label="切换车型">
        <button v-for="item in cars" :key="item.id" :id="'vehicle-'+item.id"
           :disabled="selectionLocked" :aria-pressed="selected === item.id" @click="selectCar(item.id)">
          <b>{{ item.number }}</b>{{ item.name }}
        </button>
      </nav>
      <div class="spacer"></div>
      <span class="link" :class="{ offline: !s.online }" role="status">
        <i></i>{{ status }}
      </span>
      <span class="division"></span>
      <time>{{ time.toLocaleTimeString('zh-CN', {hour12:false}) }}</time>
      <button id="scene-night" class="square theme" :aria-pressed="night" aria-label="夜景"
        :title="atStation && liveLight ? lockReason : night ? '切换日间场景' : '切换夜间场景'"
        :disabled="disabled || (atStation && (stationBusy || liveLight))" @click="toggleNight">
        <Sun v-if="night"/><Moon v-else/>
      </button>
    </header>
    <main>
      <section class="stage" :aria-label="atStation ? '三维电站巡检' : '三维车辆展示'" :data-renderer="target || 'none'"
        :data-flow="showingFlow || undefined" :data-flow-step="flowFrame?.flowStep"
        :data-flow-progress="flowFrame?.flowProgress" :data-flow-paused="flowFrame?.flowPaused"
        :data-flow-next="flowFrame?.flowNext" :data-flow-error="flowFrame?.flowError"
        :data-drive="driving && atStation ? 'on' : null" :data-drive-mode="driveFrame?.mode"
        :data-drive-speed="driveFrame?.speed" :data-drive-patrol="driveFrame?.patrol"
        :data-drive-ready="driving ? drive.ready.value : null" :data-drive-vehicle="driveFrame?.vehicleId"
        :data-drive-interact="driveFrame?.canInteract" :data-drive-distance="driveFrame?.distance"
        :data-drive-progress="driveFrame?.progress" :data-drive-phase="driveFrame?.phase"
        :data-drive-paused="driveFrame?.paused" :data-drive-frame="driveFrame?.frameCount"
        :data-drive-camera="driveFrame?.camera" :data-drive-radar="driveFrame?.radar"
        :data-drive-closing="driving ? drive.closing.value : null" :data-drive-stale="driving ? drive.stale.value : null"
        :data-drive-scan="driveFrame?.scanning" :data-drive-depart="driveFrame?.departing"
        :data-drive-can-scan="driveFrame?.canScan" :data-drive-can-depart="driveFrame?.canDepart"
        :data-drive-can-rejoin="driveFrame?.canRejoin" :data-drive-task-progress="driveFrame?.taskProgress"
        :data-drive-wash-task="driveFrame?.washTask" :data-drive-repair-task="driveFrame?.repairTask"
        :data-drive-tool-time="drive.tool.value?.time" :data-drive-tool-angle="drive.tool.value?.angle"
        :data-drive-tool-engaged="drive.tool.value?.engaged" :data-drive-tool-reset="drive.tool.value?.reset"
         :data-wash-active="inBay ? washing : null" :data-wash-phase="washFrame?.phase"
        :data-wash-paused="washFrame?.paused" :data-wash-camera="washFrame?.camera"
        :data-wash-progress="washFrame?.progress" :data-wash-ready="inBay ? washReady : null"
        :data-wash-contact="washFrame?.contact" :data-wash-spraying="washFrame?.sprayActual"
        :data-wash-rpm="washFrame?.rpm" :data-wash-frame="washFrame?.frameCount"
        :data-wash-glint="washFrame?.glintAfter" :data-wash-mode="washFrame?.trialMode"
        :data-station-view="atStation ? stationView : null" :data-guide="atStation ? shownGuide : null"
        :data-glint-ready="glintView ? glintReady : null" :data-glint-time="glintFrame?.time"
        :data-glint-playing="glintFrame?.playing" :data-glint-duration="glintFrame?.duration"
        :data-film-preparing="filming ? preparing : null" :data-film-phase="filming ? prepPhase : null"
        :data-film-prepare-ms="filming ? prepStart : null" :data-film-start-ms="filming ? prepVisible : null"
        :data-film-prep-result="filming ? prepResult || null : null"
        :data-film-shot="filmFrame?.shot" :data-film-time="filmFrame?.time"
        :data-film-duration="filmFrame?.duration" :data-film-playing="filmFrame?.playing"
        :data-light="atStation ? light : null"
        :data-beam="atStation ? (liveLight ? 1 : beam) : null"
        :data-repair-preparing="repairing ? repairPreparing : null" :data-repair-phase="repairing ? repairPhase : null"
        :data-repair-prepare-ms="repairing ? repairBegan : null" :data-repair-start-ms="repairing ? repairVisible : null"
        :data-repair-prep-result="repairing ? repairResult || null : null" :data-repair-cue="repairing && repairBegan != null ? repair.warmup.cue : null"
        :data-repair-stage="repairFrame?.stage" :data-repair-camera="repairFrame?.camera"
        :data-repair-playing="repairFrame?.playing" :data-repair-reset="repairFrame?.reset"
        :data-rs-camera="model.camera" :data-vehicle-id="selected" :data-arm="model.arm"
        :data-arm-returning="car.kind==='cleaner' ? returning : null" :data-arm-actual="armActual"
        :data-pan="model.pan" :data-tilt="model.tilt" :data-brush="model.brush" :data-rs-steer="model.steer"
        :class="{ inspecting: inspecting && !presenting }"
        :data-scene="track.field ? 'field' : 'studio'" :data-autumn="field.autumn && track.field" :data-tour="track.tour" :data-aerial="track.aerial"
        :data-screen="pixels?.screenSize" :data-buffer="pixels ? pixels.width+' × '+pixels.height : null"
        :data-api="api" :data-build-id="buildId" :data-status="mode">
        <div class="stage-screen">
        <div class="viewport" ref="host" :inert="showingFlow" @pointerdown.capture="repairing && repairControl('orbit')"
          @wheel.capture.passive="repairing && repairControl('orbit')"></div>
        <FlowFOverlay v-if="showingFlow" :flow="flow" :stale="drive.stale.value" />
        <div v-if="repairPreparing" id="repair-prep" role="group" aria-label="准备检修演示">
          <div class="repair-prep-body">
            <Wrench aria-hidden="true"/>
            <strong role="status">{{ repairPhase==='checking' ? '确认模拟状态' : repairPhase==='bed' ? '准备检修镜头' : repairPhase==='wide' ? '准备检修全景' : '正在切入画面' }}</strong>
            <div>
              <button id="repair-prep-skip" @click="repairControl('skip')">跳过准备</button>
              <button v-if="presenting" id="repair-prep-exit" @click="station.follow">退出检修</button>
            </div>
          </div>
        </div>
        <FilmStrip v-if="filming && !preparing" :frame="filmFrame" :ready="filmReady" :pure="presenting"
          :confirmed="confirmed" :saving="saving" :feedback="feedback" @control="film.control"
          @exit="leaveFilm" @console="exit" @present="enter" @save="saveFrame"/>
        <div v-else-if="presenting && !filming" class="presentation-actions" role="group" aria-label="纯净展示操作"
          ref="glintHUD" :id="glintPure ? 'glint-hud' : undefined"
          :data-visible="glintPure ? glintVisible : undefined"
          :inert="glintPure && !glintVisible" :aria-hidden="glintPure && !glintVisible">
          <GlintMotion v-if="glintPure && glintAllowed" :motion="glint"/>
          <button id="presentation-save" aria-label="保存画面" :disabled="!confirmed || saving || repairPreparing"
            :title="'保存原分辨率 PNG · '+pixels?.width+' × '+pixels?.height" @click="!repairPreparing && saveFrame($event)">
            <LoaderCircle v-if="saving || !confirmed" class="capture-busy"/><Download v-else/>
            {{ saving ? '保存中' : confirmed ? '保存画面' : '准备中' }}
          </button>
          <button id="presentation-exit" aria-label="退出展示" title="退出展示 (Esc)" @click="exit">
            <X/>退出
          </button>
          <div class="capture-status" role="status" v-if="feedback">{{ feedback }}</div>
        </div>
        <div class="toolbar" :inert="showingFlow">
          <div class="vehicle picker" @click.stop>
            <button class="select" aria-label="选择车辆" :disabled="selectionLocked" :aria-expanded="menu==='car'" @click="toggle('car')">
              {{ car.id }}<ChevronDown/>
            </button>
            <div class="paint">{{ car.number }} · {{ car.name }}</div>
            <div class="popover" v-if="menu === 'car'">
              <button v-for="item in cars" :key="item.id" :data-vehicle="item.id" :disabled="selectionLocked" @click="selectCar(item.id)">
                <b>{{ item.number }}</b>{{ item.name }} <small>{{ item.id }}</small>
                <Check v-if="item.id === selected"/>
              </button>
            </div>
          </div>
          <div class="spacer"></div>
          <button v-if="atStation && rsEnabled && !reserved && flow.supported.value && !showingFlow"
            id="station-flow" class="glass" aria-label="全流程展示"
            :title="flow.canStart.value ? '重置本地三车位置和两项工单，从基地依次巡检、检修和清洗' : '请在在线模拟下停车、打开动力、关门并收妥设备'"
            :disabled="!flow.canStart.value" @click="startFlow"><Route aria-hidden="true"/>全流程展示</button>
          <button v-if="atStation && rsEnabled && !filming" id="station-film" class="glass"
            :aria-label="waitingFilm ? '取消电影摄影' : '电影摄影'" :aria-busy="waitingFilm"
            :title="browseHint || '电影摄影'" :disabled="browseLocked || stationBusy || !filmAllowed" @click="requestFilm">
            <X v-if="waitingFilm" aria-hidden="true"/><Clapperboard v-else aria-hidden="true"/>
            <span>{{ waitingFilm ? '取消' : '电影摄影' }}</span>
          </button>
          <button v-if="atStation && rsEnabled" id="station-pure" class="glass" title="纯净展示与保存画面" @click="enter()">
            <Scan/>纯净
          </button>
          <button ref="qualityButton" class="glass quality-open" aria-label="画质" title="画质设置"
            :aria-expanded="tuning" aria-controls="quality-panel" @click="toggleQuality">
            <ScanLine/>画质<span v-if="mode==='unity'">{{ tiers[settings.tier] }}</span>
          </button>
          <div class="picker renderer" @click.stop>
            <button class="glass" :disabled="selectionLocked || driving" :aria-expanded="menu==='render'"
              :title="driving ? '退出驾驶后可更换引擎' : '选择渲染引擎'" @click="toggle('render')">
              <Layers/> {{ renderName }} <ChevronDown/>
            </button>
            <div class="popover" v-if="menu === 'render'">
              <small v-if="reason">{{ reason }}</small>
              <button v-for="(label, id) of engines" :key="id" :data-renderer="id"
                @click="chooseEngine(id)"><Layers v-if="id==='three'"/><Box v-else/>{{ label }}
                <Check v-if="target===id"/></button>
              <button @click="start();menu=''"><RefreshCw/>重试团结引擎</button>
            </div>
          </div>
          <button class="glass square" :title="expanded?'退出大图':'放大画面'" @click="expanded=!expanded">
            <Minimize v-if="expanded"/><Maximize v-else/>
          </button>
        </div>
        <div v-if="mode==='error'" class="waiting render-failure" role="alert">
          <CircleAlert/>
          <strong>{{ forced ? 'WebGPU 强制测试失败，未自动回退' : '三维画面不可用，已切换为仅仪表' }}</strong>
          <span>{{ reason }}</span>
          <button class="glass" @click="start()"><RefreshCw/>重新尝试</button>
        </div>
        <div v-else-if="mode==='loading'" class="waiting" role="status">
          <div class="spinner"></div>
          <span>正在启动 {{ renderName }}<template v-if="target!=='three'"> · {{ progress }}%</template></span>
          <button v-if="!forced && target!=='three'" class="glass" @click="start('three')">切换 Three.js</button>
        </div>
        <div v-else-if="link==='connecting'" class="waiting changing" role="status">正在同步{{ car.name }}</div>
        <div v-if="(reason || target!=='webgpu') && mode!=='error'" class="render-note" role="status" :title="reason">
          <CircleAlert/>{{ target!=='webgpu' ? '通用预览 · 不含巡检车型和专属设备' : reason }}
        </div>
        <div v-if="atStation && stationView === 'site' && !presenting" class="views site-scale" aria-label="模型尺度">
          <span>塔高 <b>约 247 m</b></span>
          <span>内环半径 <b>180 m</b></span>
          <span>单镜 <b>30 m²</b></span>
        </div>
        <nav v-show="!driving && !track.aerial && (!atStation || stationView === 'normal')" class="views" aria-label="观察视角">
          <button v-for="(label,id) in views" :key="id" :id="'view-'+id"
            :aria-pressed="stationView==='normal' && model.camera==='normal' && s.view===id" :disabled="disabled"
            @click="chooseView(id)">
            <svg v-if="id==='rear'" viewBox="0 0 24 24"><path d="M3 17V9l3-4h12l3 4v8H3ZM3 10h18M3 13h4m10 0h4M5 17v2m14-2v2M10 14h4"/></svg>
            <component v-else :is="viewIcons[id]"/>{{ label }}
          </button>
        </nav>
        <div v-if="!filming" class="stage-foot">
          <span v-if="mode!=='error'"><Activity/>{{ fps ?? '–' }} FPS <em v-if="driving" class="drive-api">· {{ api || '等待 API 确认' }}</em>
            <template v-else><b>·</b> {{ api || '等待 API 确认' }}</template>
            <template v-if="mode==='unity' && pixels"><b>·</b> {{ pixels.width }} × {{ pixels.height }}</template>
          </span>
          <span v-if="driving && !presenting" id="drive-hud">
            <strong id="drive-camera">{{ currentCamera }}</strong>
            <template v-if="driveFrame && !drive.stale.value"><b>{{ driveGear }}</b>{{ displaySpeed.toFixed(1) }} km/h</template>
          </span>
          <button v-else-if="rsEnabled && !presenting" id="rs-toggle" class="glass"
            :aria-expanded="inspecting" aria-controls="rs-panel" title="展开或收起审模工具"
            @click="inspecting=!inspecting">
            <Box/>审模<b v-if="model.steer || model.camera!=='normal'"></b><ChevronDown/>
          </button>
          <span v-else-if="mode==='three' && s.view==='orbit'"><Move3d/>拖动旋转 · 滚轮缩放</span>
          <span v-else-if="mode==='unity'">URP</span>
        </div>
        </div>
        <RepairStrip v-if="repairing && !presenting" :frame="repairFrame" :ready="repairReady"
          @control="repairControl" @exit="station.follow"/>
        <div v-if="waitingRepair && !presenting" class="repair-wait" role="status">
          <Wrench/>{{ link === 'connecting' ? '正在同步模拟皮卡' : '等待模拟皮卡停稳' }}
          <button id="repair-cancel" @click="station.follow">取消检修</button>
        </div>
        <template v-if="driving && atStation && !presenting && !showingFlow">
          <DriveMap v-if="dockMap" :drive="drive" compact/>
          <DriveStrip :drive="drive" :vehicle="selected" :map-open="dockMap" @map="dockMap=!dockMap"/>
        </template>
        <nav v-else-if="atStation && !presenting && !showingFlow" class="station-bar" aria-label="电站机位">
          <div v-for="group of shotGroups" :key="group.title" class="station-row"
            role="group" :aria-label="group.title">
            <span class="station-label">{{ group.title }}</span>
            <div class="station-shots">
              <button v-for="(title,id) of group.items" :key="id" :id="'station-'+id"
                :aria-pressed="stationView===id && model.camera==='normal' && !track.aerial"
                :title="shotNotes[id]" :disabled="washing || stationBusy" @click="station.select(id)">
                <component :is="shotIcons[id]" aria-hidden="true"/>{{ title }}
              </button>
            </div>
          </div>
          <button id="station-repair" :aria-pressed="repairing" :disabled="washing || stationBusy"
            title="切换至 02 皮卡，停稳后演示复位 H00000 右上锁扣" @click="station.select('repair')">
            <Wrench aria-hidden="true"/>六轴检修</button>
          <button id="station-guide" role="switch" aria-label="巡检光带" :aria-checked="shownGuide"
            :disabled="stationBusy || filming || waitingFilm" @click="station.toggleGuide">
            <Route/>巡检光带<span class="switch"></span>
          </button>
        </nav>
        <nav v-if="!presenting && !showingFlow" class="field-bar" aria-label="场景与巡航">
          <div class="field-segment" role="group" aria-label="场景">
            <button id="scene-studio" :aria-pressed="!track.field" :disabled="browseLocked || !fieldEnabled"
              :title="browseHint || '影棚'" @click="openStudio"><Warehouse/>影棚</button>
            <button id="scene-field" :aria-pressed="track.field && !field.autumn" :disabled="washing || !fieldEnabled || stationEntryBlocked"
              :title="stationEntryBlocked ? '请在当前场景先收回作业臂' : undefined"
              @click="openRoute(false)"><PanelsTopLeft/>光热电站</button>
            <button id="scene-autumn" :aria-pressed="track.field && field.autumn" :disabled="browseLocked || !fieldEnabled" :title="browseHint || '鎏金之秋'"
              @click="openRoute(true)"><Leaf/>鎏金之秋</button>
          </div>
          <template v-if="track.field">
            <div v-if="!driving" class="field-segment" role="group" aria-label="车辆机位">
              <button id="field-follow" :disabled="washing" :aria-pressed="stationView==='normal' && !track.aerial && model.camera==='normal'" @click="aerial(false)"><Navigation/>跟车</button>
              <button id="field-aerial" :disabled="washing" :aria-pressed="track.aerial" @click="aerial(true)"><Map/>俯瞰</button>
            </div>
            <div v-if="atStation" class="field-segment light-strip" role="group" aria-label="场景光照"
              :title="lightLocked ? lockReason : '仅调整本页电站光照'">
              <button v-for="item of lighting" :key="item.id" :id="'light-'+item.id"
                :aria-pressed="light===item.id" :disabled="stationBusy || lightLocked"
                @click="leaveFilm(); helios.select(item.id)">
                <component :is="item.icon" aria-hidden="true"/>{{ item.name }}
              </button>
            </div>
            <button v-if="driving" id="drive-patrol" role="switch" aria-label="本车循环巡线" :aria-checked="patrol"
              :disabled="driveJob || drive.automatic.value || drive.canDepart.value || drive.outbound.value || (!drive.canMove.value && !(patrol && drive.ready.value))" @click="drive.togglePatrol">
              <Route/><span class="tour-text">循环巡线<small v-if="drive.canDepart.value || drive.outbound.value">请用「返回巡线」</small><small v-else>仅当前车 · {{ driveFrame?.laps ?? 0 }} 圈</small></span>
              <span class="switch"></span>
            </button>
            <button v-else id="field-tour" role="switch" aria-label="巡航演示" :aria-checked="track.tour" :disabled="!!pending || link==='connecting' || (!track.tour && !canTour)"
              :title="tourHint" @click="field.toggleTour">
              <span class="tour-text">巡航演示<small>{{ tourHint }}</small></span>
              <span class="switch"></span>
            </button>
          </template>
          <small v-else class="field-hint">{{ fieldEnabled ? '选择场景后可开启巡航' : '电站仅支持 WebGPU' }}</small>
        </nav>
        <section v-if="rsEnabled && !presenting && !driving && inspecting" id="rs-panel" :class="{observer:isObserver}" aria-label="本地审模">
          <div class="rs-cameras">
            <div class="field-segment" role="group" aria-label="审模机位">
              <button v-for="(label,id) in cameras" :disabled="washing" :id="'rs-'+id" :key="id"
                :aria-pressed="stationView==='normal' && !track.aerial && model.camera===id" @click="camera(id)">{{ id==='cockpit' && isObserver ? '相机' : label }}</button>
            </div>
          </div>
          <div v-if="!isObserver" class="rs-steering">
            <label for="rs-steer">前轮<output for="rs-steer" id="rs-angle">{{ steeringLabel }}</output></label>
            <input id="rs-steer" type="range" :min="-car.steering" :max="car.steering" step="1" :value="model.steer" :disabled="reserved || washing"
              :aria-valuetext="steeringLabel" aria-describedby="rs-hint" @input="rs.steer(+$event.target.value)"
              @dblclick="rs.steer(0)">
            <button id="rs-center" :disabled="reserved || washing" @click="rs.steer(0)">回正</button>
          </div>
          <small v-if="!isObserver" id="rs-hint">{{ track.field ? '回正后随路线转向，手动偏角仅用于本页审模。' : '仅在本页预览，不改变车辆状态。' }}</small>
        </section>
      </section>

      <aside :inert="showingFlow">
        <QualityPanel v-if="tuning" :quality="quality" :mode="mode" :vehicle="s" :tour="track.tour"
          :camera="driving ? currentCamera : ''"
          :display-speed="displaySpeed" @close="toggleQuality" @present="enter">
          <div v-if="field.autumn" class="intro-options">
            <Opening compact :allowed="replayable" :autoplay="autoNext" @play="playIntro" @autoplay="changeAuto"/>
            <small v-if="!replayable">请在模拟模式下停车、关门并收起设备，开启动力和秋林巡航后，切到环绕机位重播。</small>
          </div>
        </QualityPanel>
        <section class="panel instruments" :class="{'drive-instruments':driving}" :inert="tuning">
          <h2 v-if="track.tour" class="demo-heading"><Play/>巡航演示<span class="spacer"></span>
            <small class="source" id="live-speed">实际 {{ Math.round(s.speed) }} km/h</small>
          </h2>
          <h2 v-else><Gauge/>实时仪表 <span class="spacer"></span><small class="source"><Radio v-if="s.online"/><CloudOff v-else/>{{ link==='local'?'本地模拟':link==='sse'?'实时推送':link==='poll'?'定时同步':'连接中' }}</small></h2>
          <DriveMap v-if="driving && !dockMap && !presenting" :drive="drive"/>
          <div v-if="driving" class="drive-reading">
            <strong id="display-speed">{{ driveFrame && !drive.stale.value ? Math.round(displaySpeed) : '—' }}</strong> km/h
          </div>
          <div v-else class="dial">
            <svg viewBox="0 0 300 164" aria-hidden="true">
              <defs><linearGradient id="g"><stop stop-color="#19b4a8"/><stop offset="1" stop-color="#efab3f"/></linearGradient></defs>
              <path class="track" d="M29 143a121 121 0 0 1 242 0"/>
              <path pathLength="120" class="reading" d="M29 143a121 121 0 0 1 242 0" :stroke-dasharray="Math.min(displaySpeed,120)+' 120'"/>
              <g v-for="i in 61" :key="i" :transform="'rotate('+((i-1)*3-90)+' 150 143)'">
                <path class="tick" :class="{long:(i-1)%10===0}" :d="(i-1)%10===0?'M150 35v10':'M150 35v5'"/>
              </g>
              <text v-for="n in [0,20,40,60,80,100,120]" :key="n" :x="150-84*Math.cos(n*Math.PI/120)" :y="147-84*Math.sin(n*Math.PI/120)">{{n}}</text>
            </svg>
            <strong id="display-speed">{{ Math.round(displaySpeed) }}</strong><span>km/h</span>
          </div>
          <div class="readings">
            <div><span><BatteryMedium/>剩余电量</span><strong>{{ Math.round(s.battery) }}<em>%</em></strong></div>
            <div><span><Thermometer/>温度</span><strong>{{ s.temperature }}<em>°C</em></strong></div>
          </div>
          <div v-if="atStation" class="sun-bank">
            <div class="solar-actions">
              <button id="station-focus" :disabled="washing || driving || stationBusy" :aria-pressed="stationView==='focus'"
                :title="driving ? '退出驾驶后可查看聚光特写' : '仰望吸热塔，查看定日镜反射光在空气中的散射'" @click="station.select('focus')">
                <Sun/>聚光特写</button>
              <button id="station-glint" :disabled="washing || driving || stationBusy" :aria-pressed="stationView==='glint'"
                :aria-describedby="stationView==='glint' && glintHint ? 'glint-hint' : undefined"
                :title="driving ? '退出驾驶后可查看镜中光塔' : glintHint || '从定日镜前观察吸热塔的倒影'" @click="station.select('glint')">
                <PanelsTopLeft/>镜中光塔</button>
              <button id="station-plant" role="switch" :disabled="liveLight || stationBusy"
                :aria-checked="liveLight || plant" title="切换新增设施与场站灯光" @click="leaveFilm(); helios.toggleFacilities()">
                场站设施<span class="switch"/></button>
            </div>
            <small v-if="stationView==='glint' && glintHint" id="glint-hint" role="status">{{ glintHint }}</small>
            <template v-else-if="glintView && !presenting">
              <GlintMotion v-if="glintAllowed" :motion="glint"/>
              <small v-else-if="track.tour || !filmAllowed || glintAdapter===false" id="glint-motion-hint">
                {{ track.tour ? '退出巡航后可使用镜前运镜' : '镜前运镜仅支持本地预览或在线模拟' }}
              </small>
            </template>
            <label for="beam-power">体积光
              <input id="beam-power" type="range" min="0" max="3" step=".05" :disabled="night || lightLocked || stationBusy"
                :value="night ? 0 : liveLight ? 1 : beam" @input="leaveFilm(); helios.strength($event.target.value)"/>
              <output>{{ night ? '夜间关闭' : Math.round((liveLight ? 1 : beam)*100)+'%' }}</output>
            </label>
          </div>
        </section>
        <section class="panel controls" :class="{'wash-controls':inBay}" :inert="tuning">
          <h2><SlidersHorizontal/>车辆控制<span class="spacer"></span>
            <button v-if="atStation && !driving" id="drive-open" :disabled="!drive.canEnter.value || washing"
              title="以当前车辆进入本地模拟驾驶" @click="drive.enter"><Navigation/>自由驾驶</button>
            <button id="halt" v-if="driving ? drive.moving.value && !driveJob : moving"
              :disabled="driving ? !drive.ready.value : reserved || !!pending || link==='connecting' || (!track.tour && disabled)" @click="halt">
              {{ track.tour ? '退出巡航' : '停车' }}
            </button>
          </h2>
          <section id="wash-console" v-if="inBay" aria-label="整镜清洗">
            <div class="wash-meter">
              <strong>H00000</strong><span id="wash-status" role="status">{{ wash.label.value }}</span>
              <output for="wash-progress">{{ wash.percent.value }}</output>
            </div>
            <progress id="wash-progress" max="1" :value="washFrame?.progress ?? 0" aria-label="已清洗玻璃面积占比"></progress>
            <div class="wash-sensors">
              <div>已清面积<output id="wash-area">{{ wash.area.value }} <small>m²</small></output></div>
              <div>展臂率<output id="wash-reach">{{ wash.reach.value }}</output></div>
              <div>作业转速<output id="wash-rpm">{{ wash.rpm.value }} <small>rpm</small></output></div>
            </div>
            <div class="wash-actions">
              <button id="wash-start" v-if="!washing" :disabled="!washReady" @click="wash.issue('start')">
                <Droplets/>开始整镜清洗
              </button>
              <template v-else>
                <button id="wash-pause" :disabled="!washAllowed || !washFrame?.active || washFrame.phase==='abort'"
                  @click="wash.issue(washFrame.paused?'resume':'pause')">{{ washFrame?.paused ? '继续' : '暂停' }}</button>
                <button id="wash-stop" :disabled="!washAllowed || washFrame?.phase==='abort'"
                  @click="wash.issue('stop')">停止收纳</button>
              </template>
              <button id="wash-reset" :disabled="!washReady || !washFrame?.progress" title="在停止状态下恢复初始积灰"
                @click="wash.issue('reset')">重置积灰</button>
            </div>
            <div class="wash-settings">
              <button id="wash-loop" role="switch" :aria-checked="!!washFrame?.loop"
                :disabled="!washAllowed || washFrame.phase==='abort'" @click="wash.issue('settings',{loop:!washFrame.loop})">
                循环<span class="switch"></span>
              </button>
              <button id="wash-spray" role="switch" :aria-checked="!!washFrame?.spray"
                :disabled="!washAllowed || washFrame.phase==='abort'" @click="wash.issue('settings',{spray:!washFrame.spray})">
                喷雾<span class="switch"></span>
              </button>
              <select id="wash-rate" aria-label="清洗速度" :disabled="!washAllowed || washFrame.phase==='abort'"
                :value="washFrame?.rate ?? 1" @change="wash.issue('settings',{rate:+$event.target.value})">
                <option v-for="r in [.5,.75,1,1.25,1.5,2]" :value="r" :key="r">{{ r }}×</option>
              </select>
            </div>
            <div class="wash-lens">
              <label for="wash-camera">镜头</label>
              <select id="wash-camera" :value="washFrame?.camera ?? 'auto'" :disabled="!washAllowed"
                @change="wash.issue('camera',$event.target.value)">
                <option v-for="(name,id) in wash.views" :value="id" :key="id">{{ name }}</option>
              </select>
            </div>
            <small class="equip-note">{{ wash.hint.value || '按有效镜面计进度 · 换列重叠区只计一次' }}</small>
          </section>
          <div class="features">
            <button v-for="[field,label] of features" :key="field" :id="field" role="switch" :aria-checked="s[field]" :disabled="featureDisabled(field)"
              @click="toggleFeature(field)">
              <Power v-if="field==='engine'"/>
              <svg v-else-if="field==='headlight'" viewBox="0 0 24 24">
                <path d="M12 4q10 0 10 8t-10 8q-4-8 0-16ZM2 7h5M1 12h5M2 17h5"/>
              </svg>
              <svg v-else viewBox="0 0 24 24" :class="{flip:field==='rightDoor'}">
                <path d="M3 20V10l6-6h11v16zM3 11h17M14 14h3"/>
              </svg>
              {{ label }} <span class="spacer"></span><span class="switch"></span>
            </button>
          </div>
          <section v-if="driving" id="drive-info" aria-label="本车行程">
            <div><strong>{{ driveName }}</strong><span>{{ driveCar ? Math.round(driveCar.metres)+' m' : '—' }} · {{ currentCamera }}</span></div>
            <div class="drive-orders" aria-label="仿真工单">
              <span id="drive-wash-order" :data-order="driveFrame?.washTask">西镜清洗 <b>{{ taskLabels[driveFrame?.washTask] || '—' }}</b></span>
              <span id="drive-repair-order" :data-order="driveFrame?.repairTask">东镜检修 <b>{{ taskLabels[driveFrame?.repairTask] || '—' }}</b></span>
            </div>
            <small v-if="drive.stale.value || drive.closing.value">等待引擎确认，暂停驾驶输入。</small>
            <small v-else-if="driveJob">按 X 请求退出作业。机具收妥后恢复驾驶。</small>
            <small v-else-if="!s.engine || s.leftDoor || s.rightDoor">请先开启动力并关闭车门。</small>
            <small v-else-if="drive.automatic.value">按 WASD 或空格接管。请留意车道及前后余距。</small>
            <small v-else-if="patrol">从门前出发，沿内环一圈后返回。按 WASD 或空格接管本车。</small>
            <small v-else-if="isObserver">在双镜附近停车，可选仿真扫描生成工单。巡检车不执行镜面作业。</small>
            <small v-else>W 前进，S 制动后倒车，A / D 转向。第二环路口减速至 5 km/h 以内，按 F 对位，无需先扫描。</small>
            <small>停车后可切场景或进入电影。退出驾驶后可审模、检视设施和独立演示。</small>
          </section>
          <section v-if="rsEnabled && !driving" id="equipment" v-show="!washing" :aria-label="equipmentTitle" :key="selected">
            <div class="equip-heading">
              <strong>{{ inBay ? '手动作业' : equipmentTitle }}</strong><small>本页演示</small><span class="spacer"></span>
              <template v-if="isObserver">
                <button id="camera" :aria-pressed="model.camera==='cockpit'" @click="camera(model.camera==='cockpit'?'normal':'cockpit')">相机</button>
                <button id="gimbal-reset" :disabled="reserved || washing" @click="rs.resetGimbal">复位</button>
              </template>
              <button v-else-if="car.kind==='pickup' && obstructed" id="stow" :disabled="reserved || washing" @click="rs.stow">关闭后门与尾门</button>
              <button v-else-if="car.kind==='cleaner' && model.arm && !fullReach(model.arm)"
                id="arm-full" :disabled="!parked || !canWork || rs.manual.value" @click="rs.setArm(1)">完全展开</button>
            </div>
            <div v-if="car.kind==='pickup'" class="cargo">
              <button v-for="[key,name] in rear" :key="key" :id="key" role="switch"
                :aria-checked="model[key]" :disabled="!parked" @click="rs.toggleDoor(key)">
                <span></span>{{ name }}
              </button>
            </div>
            <template v-else-if="car.kind==='cleaner'">
              <div class="equipment-range">
                <label for="arm">作业臂</label>
                <input id="arm" type="range" min="0" max="1" step="0.01" :value="returning ? armActual ?? 0 : model.arm"
                  :disabled="!parked || !canWork || returning" @input="rs.setArm(+$event.target.value)">
                <output for="arm">{{ returning ? armActual==null ? '—' : Math.max(1, Math.round(armActual*100))+'%' : Math.round(model.arm*100)+'%' }}</output>
              </div>
              <div class="brush-controls">
                <button id="arm-toggle" :disabled="!parked || returning" :aria-pressed="!!model.arm"
                  @click="armToggle">{{ returning ? '收回中' : model.arm ? '收起作业臂' : canWork ? '展开作业臂' : '前往清洗机位' }}</button>
                <button id="brush" role="switch" :disabled="!parked || !fullReach(model.arm) || (!canWork && !model.brush)"
                  :title="model.brush ? '停止刷辊' : !canWork ? '请先前往清洗机位' : fullReach(model.arm) ? '刷辊旋转' : '作业臂完全展开后可启动刷辊'"
                  :aria-checked="model.brush" @click="rs.toggleBrush">{{ inBay ? '定点自转' : '刷辊' }}<span class="switch"></span></button>
              </div>
            </template>
            <template v-else>
              <div v-for="[key,label,lo,hi] of axes" :key="key" class="equipment-range">
                <label :for="key">{{ label }}</label>
                <input :id="key" type="range" :min="lo" :max="hi" step="1" :value="model[key]" :disabled="reserved || washing"
                  @input="rs.gimbal(key, +$event.target.value)" @dblclick="rs.gimbal(key,0)">
                <output :for="key">{{ model[key] }}°</output>
              </div>
            </template>
            <small class="equip-note" :class="{blocked}">{{ equipmentHint }}</small>
          </section>
          <div v-if="!driving" class="slider">
            <label for="speed">{{ track.tour?'目标车速 · 调节即退出巡航':'目标车速' }}</label><div class="spacer"></div><strong>{{ speed }} <small>km/h</small></strong>
            <input id="speed" type="range" min="0" max="120" step="1" :value="speed" :style="{'--fill':speed/1.2+'%'}"
              :disabled="disabled || !s.engine || blocked" @input="beginSpeed" @change="setSpeed" @pointercancel="draft=null">
            <small>0</small><div class="spacer"></div><small>120</small>
          </div>
        </section>
      </aside>
    </main>
    <div v-if="notice && !presenting" role="alert" class="notice"><CircleAlert/>{{ notice }}<button title="关闭通知" @click="notice=''"><X/></button></div>
  </div>
  <FilmPreparation v-if="preparing" :phase="prepPhase" @exit="film.warmup.leave"
    @skip="film.warmup.skip" @seek="film.warmup.seek"/>
</template>
