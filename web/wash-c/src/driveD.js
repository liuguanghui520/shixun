import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { createDriveKeys, driveAxes } from './driveKeys.js'
import { useFlowF, validFlow } from './flowF.js'

const fleet = ['CAR_001','CAR_002','CAR_003']
const assignments = {CAR_001:'wash', CAR_002:'repair'}
const jobs = ['align','wash','repair']
const modes = ['manual','patrol',...jobs,'off']
export const driveCameras = Object.freeze({
  follow:'跟车', orbit:'环绕', aerial:'俯瞰', cockpit:'座舱', front:'前视',
  rear:'后视', roof:'车顶', fleet:'车队', site:'全站'
})
export const taskLabels = Object.freeze({unknown:'待确认', pending:'待处理', active:'作业中', done:'已完成'})
const capabilities = ['canDepart','canRejoin','canScan','departing','scanning']
const extensions = ['camera','radar','taskProgress','washTask','repairTask',...capabilities]
export const driveReasons = Object.freeze({
  yield:'正在让行，前车通过后自动起步', occupied:'车道被占，请移开停放车辆',
  approach:'请调整车位再对位', route:'请靠近巡线路径',
  power:'请开启动力', doors:'请关闭车门并收妥设备', source:'模拟源已断开',
  scene:'已离开驾驶场景', busy:'请等待当前操作完成', blocked:'车辆尚未就绪',
  range:'进入作业区并减速停车', returning:'正在收妥设备',
  scan:'请在双镜附近减速停车', depart:'当前无法安全离位', rejoin:'暂时无法接回巡线'
})
const count = n => Number.isSafeInteger(n) && n >= 0
const flags = (v,fields) => fields.every(k => typeof v[k] === 'boolean')
const finite = (v,fields) => fields.every(k => Number.isFinite(v[k]))

export function driveLink(params) {
  return (params.get('view') || params.get('stationView')) === 'drive' &&
    !['autumn','studio'].includes(params.get('scene')) && params.get('tour') !== '1'
}

export function validDriveFrame(v,id) {
  if (!v || !fleet.includes(id) || v.vehicleId !== id || !modes.includes(v.mode) ||
      !count(v.frameCount) || !count(v.laps) || !flags(v,['active','patrol','paused','canInteract']) ||
      typeof v.phase !== 'string' || typeof v.reason !== 'string' ||
      !finite(v,['speed','distance','progress','dx','dz']) || v.progress < 0 || v.progress > 1 ||
      !Array.isArray(v.cars) || v.cars.length !== fleet.length) return false
  const task = assignments[id]
  // Accept an intact D report without inventing E capabilities. Never combine
  // a partial E update with a previous car's camera or work order.
  if (extensions.some(k => Object.hasOwn(v,k)) &&
      (!flags(v,capabilities) || typeof v.camera !== 'string' ||
       (v.active && !Object.hasOwn(driveCameras,v.camera)) ||
       !finite(v,['radar','taskProgress']) || (v.radar < 0 && v.radar !== -1) ||
       v.taskProgress < 0 || v.taskProgress > 1 ||
       ![v.washTask,v.repairTask].every(k => typeof k === 'string' && Object.hasOwn(taskLabels,k)) ||
       ((v.scanning || v.canScan) && id !== 'CAR_003') ||
       (v.scanning && v.departing))) return false
  if (v.active !== (v.mode !== 'off') || !validFlow(v)) return false
  if (typeof v.prompt !== 'string' || (v.prompt !== '' && v.prompt !== task) || (v.canInteract && !task) ||
      (jobs.includes(v.mode) && (!task || (v.mode !== 'align' && v.mode !== task)))) return false
  return v.cars.every((car,i) => car?.vehicleId === fleet[i] &&
    finite(car,['x','z','yaw','speed','steer','metres','wheelDegrees']) &&
    typeof car.patrol === 'boolean' && count(car.laps) && typeof car.phase === 'string')
}

// Aim at the shared approach on the road, never through the mirror field toward the tool socket.
export function approach(car,frame) {
  const reported = frame && frame.distance >= 0 && finite(frame,['dx','dz'])
  // The survey vehicle reports distance=-1. Give a bearing to the shared
  // road rectangle for orientation only. It never grants permission to scan.
  const dx = reported ? frame.dx : Math.max(-5,Math.min(5,car.x))-car.x
  const dz = reported ? frame.dz : Math.max(-355,Math.min(-342,car.z))-car.z
  const metres = reported ? frame.distance : Math.hypot(dx,dz)
  const angle = Math.atan2(dx,dz)*180/Math.PI - car.yaw
  const turn = ((angle + 180) % 360 + 360) % 360 - 180
  const degrees = Math.abs(turn)
  const label = metres === 0 ? '已入区' : degrees < 10 ? '直行' :
    degrees > 155 ? '掉头' : (turn > 0 ? '向右' : '向左') + Math.round(degrees) + '°'
  return {metres, turn:metres === 0 ? 0 : turn, label, dx, dz}
}

// Match DriveDPath.AtLayby. Before leaving the shoulder, let a northbound
// patrol clear the returning S-bend and both vehicles' overhangs (metres).
export function waitForMerge(frame,car) {
  if (!car || frame?.mode !== 'manual' || typeof frame.canRejoin !== 'boolean' ||
      frame.patrol || frame.departing || frame.scanning || car.patrol ||
      Math.abs(car.speed) > .01 || Math.abs(frame.speed) > .01 ||
      car.z < -315 || car.z > -250 || Math.abs(car.x-3.43) >= .25 ||
      Math.cos(car.yaw*Math.PI/180) <= .9998) return false
  const gap = car.vehicleId === 'CAR_001' ? 22 : car.vehicleId === 'CAR_002' ? 19 : 12
  return frame.cars.some(other => other.vehicleId !== car.vehicleId && other.patrol &&
    Math.abs(other.x) <= 5 && other.z >= -365 && other.z < car.z + gap &&
    Math.cos(other.yaw*Math.PI/180) > .96)
}

export function useDriveD(station,field,rs,state,transport,notify,send,wash) {
  const enabled = ref(driveLink(new URLSearchParams(location.search)))
  const applied = ref(''), owner = ref(''), frame = shallowRef(null)
  const closing = ref(false), tool = shallowRef(null)
  const blocked = ref(false), held = shallowRef(new Set()), pending = ref(''), stale = ref(false)
  const selected = computed(() => transport.selected?.value ?? state.value.vehicleId)
  const car = computed(() => frame.value?.cars.find(c => c.vehicleId === selected.value))
  const job = computed(() => jobs.includes(frame.value?.mode) || pending.value === 'interact')
  const patrol = computed(() => !!frame.value?.patrol)
  const automatic = computed(() => !!(frame.value?.departing || frame.value?.scanning))
  const waitingForMerge = computed(() => waitForMerge(frame.value,car.value))
  const outbound = computed(() => waitingForMerge.value || frame.value?.phase === 'rejoin' ||
    (frame.value?.canRejoin && car.value?.z < -190 && !frame.value.canScan && !frame.value.canInteract))
  const navigation = computed(() => car.value && !patrol.value && !job.value && !automatic.value &&
    !outbound.value && !stale.value ? approach(car.value,frame.value) : null)
  const camera = computed(() => {
    const key = frame.value?.camera
    return key === 'cockpit' && selected.value === 'CAR_003' ? '车载' :
      Object.hasOwn(driveCameras,key) ? driveCameras[key] : ''
  })
  const source = computed(() => {
    const v = state.value, link = transport.link?.value
    if (v.source === 'sim' && v.online === true && (link === 'sse' || link === 'poll')) return 'sim'
    return ''
  })
  const eligible = computed(() => {
    const id = selected.value, f = field.settings.value
    return enabled.value && !closing.value && id === applied.value && id === state.value.vehicleId && fleet.includes(id) &&
      station.enabled.value && station.view.value === 'normal' && !station.reserved.value &&
      !f.tour && !f.aerial && rs.enabled.value && rs.settings.value.vehicleId === id &&
      transport.link?.value !== 'connecting'
  })
  // The station locks its shot picker during any POST. Only an outstanding
  // headlight command is independent of steering and the keyboard heartbeat.
  const confirmed = computed(() => !!owner.value && owner.value === selected.value && !!source.value &&
    eligible.value && !!frame.value?.active && (!station.busy.value || transport.pending?.value === 'headlight') &&
    !pending.value && !stale.value)
  const ready = computed(() => confirmed.value && !flow.active.value)
  const moving = computed(() => !!(held.value.size || patrol.value || job.value || automatic.value ||
    Math.abs(frame.value?.speed || 0) > .02))
  const canSwitch = computed(() => !enabled.value || (ready.value && !job.value && !automatic.value))
  const canBrowse = computed(() => !enabled.value || (canSwitch.value && !moving.value))
  const canMove = computed(() => {
    const v = state.value
    return ready.value && !job.value && !blocked.value && v.engine && !v.leftDoor && !v.rightDoor &&
      !rs.obstructed.value && !(rs.armActual.value > 0)
  })
  const canUse = computed(() => canMove.value && !automatic.value && !!assignments[selected.value] &&
    frame.value?.canInteract === true && !patrol.value && frame.value.distance === 0 && Math.abs(frame.value.speed) <= 5)
  const available = computed(() => canMove.value && !patrol.value && !automatic.value)
  const canDepart = computed(() => available.value && frame.value.canDepart === true)
  const canRejoin = computed(() => available.value && frame.value.canRejoin === true && !waitingForMerge.value)
  const canScan = computed(() => available.value && selected.value === 'CAR_003' &&
    frame.value.canScan === true && Math.abs(frame.value.speed) <= 5)
  const returning = computed(() => frame.value?.phase === 'abort' || frame.value?.reason === 'returning' || tool.value?.reversing)
  const canExit = computed(() => ready.value && job.value && !returning.value)
  const canPause = computed(() => canExit.value && ['wash','repair'].includes(frame.value?.mode))
  const canEnter = computed(() => station.enabled.value && !station.busy.value && !!source.value &&
    !station.reserved.value && !wash.locked.value && !rs.obstructed.value && !(rs.armActual.value > 0) && !state.value.speed)
  let beat, watchdog, unbind, latest = 0, lastFrame = -1
  // ApplyState can rebind the fleet before select arms the keyboard. This
  // session still owns all three cars until the engine acknowledges off.
  let session = false, afterClose, closeTimer, retired = false
  const flow = useFlowF({station,transport,state,enabled,confirmed,canEnter,job,automatic,
    frame,stale,stop,enter,shutdown,transmit,notify})

  function watchInput() {
    if (!owner.value) return
    const remaining = 1500 - (Date.now() - latest)
    if (remaining > 0) {
      watchdog = setTimeout(watchInput,remaining)
      return
    }
    // Never let a stalled report stream replay keys once the player catches up.
    watchdog = undefined
    stale.value = true
    stop()
  }

  function transmit(op, extra, id = owner.value) {
    if (!id || id !== applied.value || !fleet.includes(id)) return false
    try {
      send(JSON.stringify({op,vehicleId:id,...extra}))
      return true
    } catch {
      if (op !== 'off') shutdown('驾驶接口未响应，正在退出')
      else {
        stale.value = true
        notify('退出未确认，请重试或重新载入')
      }
      return false
    }
  }
  function clear() {
    keys.clear()
    clearInterval(beat)
    beat = undefined
  }
  function stop() {
    const manual = !job.value && (held.value.size || (!patrol.value && !automatic.value))
    clear()
    if (manual && owner.value && !closing.value && !flow.active.value) transmit('stop')
  }
  function disarm() {
    clear()
    clearTimeout(watchdog)
    watchdog = undefined
    stale.value = false
    owner.value = pending.value = ''
    frame.value = tool.value = null
  }
  function finishClose() {
    flow.reset()
    const next = afterClose
    afterClose = null
    session = false
    clearTimeout(closeTimer)
    disarm()
    enabled.value = false
    closing.value = false
    // Never change the station or start another SendMessage inside its callback.
    if (next) nextTick(() => { if (!retired && !enabled.value) next() })
  }
  function shutdown(message, next) {
    flow.reset()
    if (message) notify(message)
    if (!closing.value) afterClose = next
    else if (!stale.value) return
    if (!session) return finishClose()
    closing.value = true
    disarm()
    clearTimeout(closeTimer)
    closeTimer = setTimeout(() => {
      stale.value = true
      notify('未收到退出确认，请重试退出')
    }, 1800)
    // Until ApplyState succeeds this is the previous car, even when both
    // vehicle pickers and the in-flight HTTP request already point elsewhere.
    transmit('off', undefined, applied.value)
  }
  function detach() {
    flow.reset()
    // Canvas destruction cannot await a receipt. Never transfer a pending
    // navigation callback, stale owner or held keys into a new player.
    afterClose = null
    if (session && !closing.value) shutdown()
    if (session || closing.value) finishClose()
    else disarm()
    applied.value = ''
    lastFrame = -1
  }
  function leave(next) {
    if (flow.active.value || !enabled.value || (job.value && !stale.value)) return
    shutdown('', typeof next === 'function' ? next : null)
  }
  function enter() {
    if (enabled.value || !canEnter.value) return
    station.follow()
    field.stopTour()
    rs.camera('normal')
    rs.steer(0)
    rs.open.value = false
    enabled.value = true
  }

  // Both selectors share the transport. Keep the actual ApplyState identity
  // while the next GET and the adapter check are pending.
  watch(selected, () => {
    if (!enabled.value || closing.value) return
    stop()
    if (!closing.value) disarm()
  }, {flush:'sync'})
  function beforeState(v) {
    if (enabled.value && !closing.value && transport.link?.value !== 'connecting' && !source.value)
      shutdown('未确认在线模拟源，驾驶已锁定')
    // Keep the recipient of an asynchronous off unchanged until its response.
    return !closing.value || v.vehicleId === applied.value
  }
  function afterState(v) { applied.value = v.vehicleId }
  watch([eligible, source, selected], async ([ok,kind,id], _, clean) => {
    if (!ok) {
      if (enabled.value && session && !closing.value && transport.link?.value !== 'connecting' &&
          applied.value === id) shutdown('驾驶场景或设备状态已变化')
      return
    }
    if (owner.value) return
    const guard = new AbortController()
    clean(() => guard.abort())
    let allowed = false
    try { allowed = kind && await station.simulator(guard.signal,true) }
    catch { /* No authority on an unreadable adapter. */ }
    if (guard.signal.aborted || !eligible.value || kind !== source.value || id !== selected.value) return
    if (!allowed) {
      shutdown('未确认独立模拟源，无法启用驾驶')
      return
    }
    session = true
    owner.value = id
    latest = Date.now()
    watchInput()
    transmit('select')
  }, {flush:'post'})

  function event(v) {
    if (!enabled.value || !session || !v || v.vehicleId !== applied.value || v.frameCount < lastFrame) return
    if (closing.value) {
      if (v.active === false && v.mode === 'off' && validDriveFrame(v,applied.value)) {
        lastFrame = v.frameCount
        finishClose()
      }
      return
    }
    if (!owner.value || owner.value !== selected.value || !eligible.value || !source.value) return
    if (!validDriveFrame(v,owner.value)) return shutdown('驾驶回执异常，正在退出')
    lastFrame = v.frameCount
    if (!v.active) {
      finishClose()
      notify(driveReasons[v.reason] || '驾驶已关闭，请检查车辆状态')
      return
    }
    latest = Date.now()
    stale.value = false
    if (!watchdog) watchInput()
    frame.value = {...v,cars:v.cars.map(c => ({...c}))}
    if (v.mode !== 'repair') tool.value = null
    pending.value = ''
    if (job.value && held.value.size) clear()
    flow.receipt(frame.value)
  }
  function repairEvent(sample) {
    if (!enabled.value || !source.value || !eligible.value || frame.value?.mode !== 'repair' ||
        owner.value !== 'CAR_002' || stale.value || !sample || sample.duration !== 24 ||
        !flags(sample,['engaged','reset','playing']) || !finite(sample,['time','angle']) ||
        sample.time < 0 || sample.time > 24 || (sample.vehicleId && sample.vehicleId !== owner.value)) return
    const reversing = !!tool.value && (tool.value.reversing || sample.time < tool.value.time)
    tool.value = {time:sample.time, angle:sample.angle, reset:sample.reset, engaged:sample.engaged,
      playing:sample.playing, reversing}
  }
  function input(values) {
    if (!canMove.value) return
    if (!transmit('keys',values)) return
    if (!held.value.size) {
      clearInterval(beat)
      beat = undefined
    } else if (!beat) {
      beat = setInterval(() => {
        if (!canMove.value || Date.now() - latest > 1500 || document.hidden) return stop()
        transmit('keys',driveAxes(held.value))
      },100)
    }
  }
  function action(op,extra) {
    clear()
    pending.value = op
    transmit(op,extra)
  }
  function interact() { if (canUse.value) action('interact') }
  function exit() { if (canExit.value) action('exit') }
  function pause() { if (canPause.value) action('pause',{active:!frame.value.paused}) }
  function setCamera(key) {
    if (ready.value && !job.value && frame.value?.camera && Object.hasOwn(driveCameras,key))
      transmit('cam_' + key)
  }
  function depart() { if (canDepart.value) action('depart') }
  function rejoin() { if (canRejoin.value) action('rejoin') }
  function scan() { if (canScan.value) action('scan') }
  function togglePatrol() {
    if (waitingForMerge.value) return
    if (!automatic.value && (canMove.value || (ready.value && patrol.value && !job.value)))
      action('patrol',{active:!patrol.value})
  }
  function halt() {
    if (patrol.value) togglePatrol()
    else if (automatic.value && canMove.value) {
      clear()
      if (transmit('keys',driveAxes(new Set(['Space'])))) transmit('keys',driveAxes(new Set()))
    }
    else stop()
  }
  const keys = createDriveKeys({
    canMove:() => canMove.value, canUse:() => canUse.value, canExit:() => canExit.value && !blocked.value,
    input, use:interact, exit, lost:() => { stop(); flow.blur() }, change:v => { held.value = v }
  })
  watch(canMove, ok => { if (!ok && held.value.size) stop() })
  onMounted(() => { unbind = keys.bind() })
  onBeforeUnmount(() => { retired = true; unbind?.(); detach() })

  return {enabled,frame,owner,held,car,navigation,ready,blocked,pending,job,patrol,moving,canMove,flow,
    canEnter,canUse,canExit,canPause,stale,keys,enter,leave,stop,halt,togglePatrol,interact,exit,pause,
    closing,canSwitch,canBrowse,camera,setCamera,tool,repairEvent,automatic,outbound,waitingForMerge,
    canDepart,canRejoin,canScan,depart,rejoin,scan,beforeState,afterState,detach,event}
}
