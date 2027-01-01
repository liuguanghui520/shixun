import { computed, ref, shallowRef, watch } from 'vue'

export const washViews = Object.freeze({
  auto:'自动运镜', wide:'全景', rotate:'刷头转位', contact:'贴镜特写',
  follow:'沿刷跟随', top:'顶部俯看', reflect:'洗后反射', manual:'自由视角'
})
export const phaseNames = Object.freeze({
  idle:'准备清洗', dock:'车辆就位', extendL:'左列展臂', rotateL:'左列转位',
  lowerL:'左下对齐', seatL:'左列贴镜', up:'左列上洗', unseatL:'左列离镜',
  stowL:'收臂换列', shift:'横移换列', extendR:'右列展臂', rotateR:'右列转位',
  raiseR:'右上对齐', seatR:'右列贴镜', down:'右列下洗', unseatR:'右列离镜',
  stowR:'右列收臂', home:'车辆归位', done:'清洗结束', abort:'停止收纳中'
})
const unit = x => Number.isFinite(x) && x >= 0 && x <= 1
// Same effective glass denominator as WashCEffectsMask. Six interior cuts
// (8 mm), 0.8 mm bevel per pane edge and 3 segments per rounded corner.
const glassArea = (6-.024-.0064)*(5-.024-.0064) - 64*.25*.0037**2
const validRate = x => Number.isFinite(x) && x >= .5 && x <= 2
const valid = v => v && v.vehicleId === 'CAR_001' && Number.isSafeInteger(v.frameCount) &&
  v.frameCount >= 0 && Object.hasOwn(phaseNames,v.phase) && Object.hasOwn(washViews,v.camera) &&
  ['active','paused','loop','spray','brush'].every(k => typeof v[k] === 'boolean') &&
  unit(v.phaseT) && unit(v.armActual) && unit(v.progress) && validRate(v.rate)

// The canvas registry checks identity. Only physical engine snapshots release
// the UI lock. No command here writes telemetry or constructs a vehicle state.
export function useWashC(station, field, rs, state, transport, send, notify) {
  const sample = shallowRef(null), verified = ref(false), rejected = ref(false), starting = ref(false)
  const scope = computed(() => {
    const v=state.value, selected=transport.selected?.value
    if (!station.enabled.value || station.view.value !== 'work' ||
        v.vehicleId !== 'CAR_001' || (selected && selected !== v.vehicleId)) return ''
    if (v.source === 'local' && (!transport.link || transport.link.value === 'local')) return 'local'
    return v.source === 'sim' && v.online === true && transport.link?.value !== 'local' ? 'sim' : ''
  })
  const locked = computed(() => !!sample.value?.active || starting.value)
  const allowed = computed(() => !!scope.value && verified.value && !!sample.value && !station.busy.value)
  const hint = computed(() => {
    const v=state.value, take=sample.value
    if (!scope.value) return '仅供本地或在线模拟使用'
    if (rejected.value) return '未确认独立模拟环境，请重新进入清洗机位'
    if (!verified.value) return '正在核验模拟环境'
    if (!take || station.busy.value) return '等待清洗车状态'
    if (locked.value) return take?.phase === 'abort' ? '正在收纳，等待作业臂回到零位' : '清洗中锁定行驶和手动控制，停止后自动收纳'
    if (!v.engine) return '请开启动力系统'
    if (v.leftDoor || v.rightDoor) return '请关闭两侧前门'
    if (v.speed !== 0 || field.settings.value.tour || field.settings.value.aerial)
      return '请退出巡航和俯瞰，停车后再开始'
    if (take.armActual !== 0 || take.brush || rs.obstructed.value || rs.armActual.value > 0)
      return '请先停刷并收妥手动作业臂'
    if (take.manualReady !== true) return '请等车辆停稳、前门闭合和机具归位'
    return ''
  })
  const ready = computed(() => allowed.value && !locked.value && !hint.value)
  const label = computed(() => {
    const take = sample.value
    if (!take) return '等待回执'
    return (take.paused?'暂停 · ':'') + phaseNames[take.phase]
  })
  const percent = computed(() => {
    const p=sample.value?.progress
    return !unit(p)?'—':(p===1?'100':(Math.floor(p*1000)/10).toFixed(1))+'%'
  })
  const area = computed(() => unit(sample.value?.progress) ? (sample.value.progress*glassArea).toFixed(2) : '—')
  const reach = computed(() => unit(sample.value?.armActual) ?
    (sample.value.armActual===1?'100':(Math.floor(1000*sample.value.armActual)/10).toFixed(1))+'%' : '—')
  const rpm = computed(() => {
    const value=sample.value?.rpm
    if (!Number.isFinite(value) || value<0 || (!locked.value && rs.model.value.brush)) return '—'
    return Math.round(value).toString()
  })
  function detach() {
    starting.value = verified.value = rejected.value = false
    sample.value = null
  }
  watch(scope, async (source, _, clean) => {
    detach()
    if (!source) return
    const guard=new AbortController()
    clean(() => guard.abort())
    const ok=await station.simulator(guard.signal,true)
    if (!guard.signal.aborted && source === scope.value) {
      verified.value=!!ok
      rejected.value=!ok
      if (!ok) notify('未确认独立模拟源，整镜清洗已锁定，请重新进入清洗机位')
    }
  },{immediate:true,flush:'sync'})
  function event(v) {
    if (!scope.value || !valid(v) || v.frameCount < (sample.value?.frameCount ?? -1)) return
    // Stop acknowledgements precede full retraction. An inconsistent packet
    // must never permit driving or a second run during recovery.
    if (locked.value && !v.active && (v.armActual !== 0 || v.brush)) return
    sample.value = {...v}
    starting.value = false
    if (v.reason==='blocked') notify('未满足机具安全条件，请检查车速、车门与收纳状态')
    if (v.reason==='invalid') notify('清洗指令未被接收，请核对前端与引擎版本')
  }
  function issue(op, patch) {
    const take=sample.value
    if (!allowed.value) return false
    const packet = {op}
    switch (op) {
      case 'start':
      case 'reset':
        if (!ready.value) return false
        if (op === 'start') starting.value = true
        break
      case 'stop':
        if (!locked.value || take.phase === 'abort') return false
        break
      case 'pause':
      case 'resume':
        if (!take.active || take.phase==='abort' || (op==='resume') !== take.paused) return false
        break
      case 'camera':
        if (!Object.hasOwn(washViews,patch)) return false
        packet.camera=patch
        break
      case 'settings': {
        if (!patch || take.phase==='abort') return false
        const {loop,spray,rate}={...take,...patch}
        if (typeof loop!=='boolean' || typeof spray!=='boolean' || !validRate(rate)) return false
        Object.assign(packet,{loop,spray,rate})
        break
      }
      default: return false
    }
    try { send(JSON.stringify(packet)); return true }
    catch {
      starting.value=false
      notify('清洗控制通信失败，请检查当前引擎版本')
      return false
    }
  }
  return { locked, sample, allowed, ready, hint, label, percent, area, reach, rpm, views:washViews, issue, event, detach }
}
