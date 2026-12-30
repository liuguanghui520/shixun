import { computed, ref, watch } from 'vue'
import { confirmSimulator } from './adapter.js'

const overview = Object.freeze({
  site: '全站航拍', fleet: '车队跟拍', normal: '随车', block: '200m 样板', detail: '定日镜', back: '镜背支架'
})
const facilities = Object.freeze({
  tower: '吸热塔', receiver: '塔顶', island: '储热岛', yard: '升压站', office: '运维中心', work: '清洗机位'
})
export const shotGroups = Object.freeze([
  { title:'镜场浏览', items:overview },
  { title:'设施巡检', items:facilities }
])
export const shots = Object.freeze({ ...overview, ...facilities, focus:'聚光特写', glint:'镜中光塔', repair:'六轴检修', film:'电影摄影' })

// Both bay views require an explicit parking request, never a tour deep link.
function initialShot(params) {
  const touring = params.get('tour') === '1'
  for (const key of ['view', 'stationView']) {
    const id = params.get(key)
    if (id === 'drive') return 'normal'
    if ((id === 'repair' || id === 'film') && ['studio','autumn'].includes(params.get('scene'))) return 'normal'
    if (Object.hasOwn(shots, id)) return touring && ['work','repair','film'].includes(id) ? 'normal' : id
  }
  return touring ? 'normal' : 'site'
}

const external = car => car.source !== 'local' && car.source !== 'sim'

const cleaner = 'CAR_001', pickup = 'CAR_002'
const simulated = car => car.source === 'local' || (car.source === 'sim' && car.online)
export function initialVehicle(params) {
  const station = !['studio','autumn'].includes(params.get('scene'))
  const first = station && initialShot(params)
  if (first === 'repair') return pickup
  return first === 'work' ? cleaner : params.get('vehicleId')
}

// Camera and route visibility are strictly page-local. A queued bay shot
// is consumed only after the matching vehicle GET + SetField.
export function useStation(field, rs, state, transport, notify, presenting = ref(false)) {
  const view = ref('normal'), guide = ref(true)
  const enabled = computed(() => field.settings.value.field && !field.autumn)
  const busy = computed(() => !rs.enabled.value || transport.link?.value === 'connecting' || !!transport.pending?.value)
  const query = new URLSearchParams(location.search)
  const firstView = initialShot(query)
  // The first SetStation precedes WebGPU confirmation and SetPresentation.
  // Do not draw the route on that frame or overwrite the visitor's preference.
  let cleanArrival = firstView === 'glint' && query.get('present') === '1'
  const drawGuide = id => id !== 'film' && guide.value &&
    !(id === 'glint' && (presenting.value || cleanArrival))
  const shownGuide = computed(() => drawGuide(view.value))
  watch(presenting, active => {
    if (active) cleanArrival = false
    if (view.value === 'glint') apply('glint')
  }, { flush:'sync' })
  function progress(detail) {
    if (state.value.vehicleId === lastCar) field.speedSample?.(detail)
  }
  const pendingShot = ref('')
  const repairing = computed(() => view.value === 'repair')
  const waitingRepair = computed(() => pendingShot.value === 'repair')
  const filming = computed(() => view.value === 'film')
  const waitingFilm = computed(() => pendingShot.value === 'film')
  const reserved = computed(() => repairing.value || waitingRepair.value || filming.value || waitingFilm.value)
  const linkFilm = (query.get('view') || query.get('stationView')) === 'film'
  const landingFilm = ref(false)
  const filmAllowed = computed(() => simulated(state.value))
  async function simulator(signal, strict = false) {
    if (state.value.source === 'local') return !transport.link || transport.link.value === 'local'
    if (!filmAllowed.value) return false
    return confirmSimulator(signal,strict)
  }
  let filmLinkUsed = false
  // A field attach can precede the first API confirmation. Re-check the
  // active player, request and vehicle after every async adapter read.
  watch([waitingFilm, enabled, busy], async ([wanted, active, blocked], _, clean) => {
    if (!wanted || !active || blocked) return
    const controller = new AbortController()
    clean(() => controller.abort())
    const id = state.value.vehicleId
    const allowed = await simulator(controller.signal)
    if (controller.signal.aborted || !waitingFilm.value || !enabled.value || busy.value ||
        state.value.vehicleId !== id || lastCar !== id) return
    pendingShot.value = ''
    if (!allowed || !filmAllowed.value || field.settings.value.tour || field.settings.value.aerial) {
      apply('normal')
      notify('电影摄影仅支持本地预览或在线模拟')
      return
    }
    apply('film')
  }, { flush:'post' })
  let send, lastCar, previousTour = false, lastPayload, repairLinkUsed = false
  // Selecting the original car again can skip a SetField change entirely.
  // Release the request synchronously, before the superseded GET settles.
  if (transport.selected) watch(transport.selected, id => {
    if (filming.value || waitingFilm.value) follow()
    if ((waitingRepair.value && id !== pickup) ||
        (pendingShot.value === 'work' && id !== cleaner)) pendingShot.value = ''
  }, { flush:'sync' })
  function detach() {
    send = lastCar = lastPayload = undefined
    previousTour = false
    pendingShot.value = ''
    view.value = 'normal'
  }
  function apply(id) {
    if (!send) return
    const json = JSON.stringify({ view:id, guide:drawGuide(id) })
    if (json === lastPayload) return
    try {
      // The bridge can synchronously report frame zero during SetStation.
      view.value = id
      send(json)
      rs.work(id === 'work')
      lastPayload = json
    } catch {
      detach()
      notify('电站视角未响应，请检查 WebGPU 构建')
    }
  }
  function availableWork() {
    const car = state.value
    return car.vehicleId === cleaner && !car.speed && simulated(car)
  }
  function eligible(car) {
    return car.vehicleId === pickup && simulated(car) && car.engine && !car.leftDoor && !car.rightDoor &&
      rs.settings.value.vehicleId === pickup && !rs.obstructed.value
  }
  function repairShot() {
    const car = state.value
    if (!eligible(car)) {
      pendingShot.value = ''
      notify(!simulated(car) ? '六轴检修仅限本地或在线模拟皮卡' : '请先开启皮卡动力、关闭全部车门和尾门')
      return 'normal'
    }
    // A moving snapshot is not a request to brake. Only a later stationary
    // sample of this pickup may consume the queued shot.
    pendingShot.value = car.speed === 0 ? '' : 'repair'
    return waitingRepair.value ? 'normal' : 'repair'
  }
  function beforeState(car) {
    if (car.vehicleId === lastCar && !simulated(car)) {
      if (view.value === 'work') follow()
      rs.releaseControl()
    }
    if ((filming.value || waitingFilm.value) && (!simulated(car) || car.vehicleId !== lastCar)) {
      follow()
      notify('数据源已变化，已退出电影摄影')
    }
    if (repairing.value && (!eligible(car) || car.speed !== 0)) {
      follow()
      notify('车辆状态已变化，已退出六轴检修')
    }
  }
  const canWork = computed(() => !enabled.value || (
    view.value === 'work' && rs.parked.value && availableWork()
  ))
  function onField(next, callback) {
    if (next.autumn || !next.field) return detach()
    send = callback
    const id = state.value.vehicleId
    const switching = id !== lastCar
    let shot = !lastCar ? (repairLinkUsed || filmLinkUsed ? 'normal' : firstView) : switching ? 'normal' : view.value
    const fromFilmLink = !lastCar && shot === 'film'
    if (fromFilmLink) filmLinkUsed = true
    if (switching) {
      lastPayload = undefined
      if (pendingShot.value === 'work' && id === cleaner) shot = 'work'
      if (waitingRepair.value && id === pickup) shot = 'repair'
      pendingShot.value = ''
    }
    if (shot === 'repair') {
      // Never re-enter from a stale URL when returning from the studio.
      repairLinkUsed = firstView === 'repair'
      shot = next.aerial || next.tour ? 'normal' : repairShot()
    }
    if (next.aerial || (lastCar && next.tour !== previousTour) ||
        (switching && (state.value.speed > 0 || external(state.value)))) shot = 'normal'
    if (shot === 'work' && !availableWork()) {
      shot = 'normal'
      notify('请先将模拟清洗车停稳，再选择清洗机位')
    }
    lastCar = id
    previousTour = next.tour
    if (fromFilmLink && shot === 'film') {
      landingFilm.value = true
      pendingShot.value = 'film'
      return
    }
    apply(shot)
  }
  function follow() {
    pendingShot.value = ''
    if (view.value !== 'normal') apply('normal')
  }
  function onState(previous) {
    const car = state.value
    if ((filming.value || waitingFilm.value) && car.source !== previous.source) follow()
    if (waitingRepair.value && car.vehicleId === pickup && !field.settings.value.tour && !field.settings.value.aerial) {
      apply(repairShot())
      return
    }
    // A live camera change or the start of a drive takes precedence over
    // parked review. Routine battery/temperature packets leave it alone.
    if ((!previous.speed && car.speed > 0) || previous.view !== car.view ||
        (!external(previous) && external(car))) follow()
  }
  function select(id) {
    if (!enabled.value || busy.value || !Object.hasOwn(shots,id)) return
    if (id === 'repair' && repairing.value) return
    if (id === 'film') {
      if (filming.value || waitingFilm.value) return
      if (!filmAllowed.value) return notify('电影摄影仅支持本地预览或在线模拟')
      if (waitingRepair.value || repairing.value || view.value === 'work') follow()
      field.stopTour()
      rs.camera('normal')
      rs.open.value = false
      if (!enabled.value || busy.value || field.settings.value.tour || field.settings.value.aerial) return
      landingFilm.value = false
      pendingShot.value = 'film'
      return
    }
    if (filming.value || waitingFilm.value) follow()
    pendingShot.value = ''
    if (id === 'repair') {
      if (!simulated(state.value)) return notify('六轴检修仅限本地或在线模拟皮卡')
      field.stopTour()
      rs.camera('normal')
      rs.stow()
      rs.steer(0)
      rs.open.value = false
      if (!enabled.value || busy.value || field.settings.value.tour || field.settings.value.aerial) return
      if (state.value.vehicleId !== pickup) {
        if (!transport.selected) return
        pendingShot.value = 'repair'
        transport.selected.value = pickup
      } else apply(repairShot())
      return
    }
    const isCleaner = state.value.vehicleId === cleaner
    if (id === 'work' && isCleaner && !availableWork())
      return notify('请先将模拟清洗车停稳，再选择清洗机位')
    if (id === 'work') field.stopTour()
    rs.camera('normal')
    if (id === 'work' && !isCleaner) {
      if (!transport.selected) return
      if (repairing.value) follow()
      pendingShot.value = 'work'
      transport.selected.value = cleaner
      return
    }
    apply(id)
  }
  function toggleGuide() {
    if (!enabled.value || busy.value || filming.value || waitingFilm.value) return
    guide.value = !guide.value
    apply(view.value)
  }
  return { enabled, playerReady:rs.enabled, busy, canWork, view, guide, shownGuide, simulator, repairing, waitingRepair, reserved, select, toggleGuide,
    filming, waitingFilm, filmAllowed, linkFilm, landingFilm,
    follow, beforeState, onState, onField, progress, detach }
}
