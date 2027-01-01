<script setup>
import { computed } from 'vue'
import { driveCameras, driveReasons, taskLabels } from './driveD.js'
import { phaseNames } from './washC.js'
import { ArrowUp, CirclePause, CirclePlay, CornerUpLeft, Route, Check, Navigation, Map as MapIcon } from 'lucide-vue-next'

const props = defineProps({drive:{type:Object,required:true}, vehicle:{type:String,required:true}, mapOpen:Boolean})
defineEmits(['map'])
const { frame,held,car,navigation,job,canUse,canMove,canPause,canExit,patrol,pending,
  closing,stale,automatic,outbound,waitingForMerge,canDepart,canRejoin,canScan,tool,ready } = props.drive
const observer = computed(() => props.vehicle === 'CAR_003')
const wash = computed(() => props.vehicle === 'CAR_001')
const target = computed(() => observer.value ? '无人巡检' : wash.value ? '西镜清洗' : '东镜检修')
const cameraNotes = {follow:'恢复跟车视角',orbit:'环绕检视 · 拖动旋转',aerial:'单车俯瞰',
  cockpit:'驾驶舱',front:'从车头向前看',rear:'从车尾向后看 · 无镜像',roof:'车顶前视',fleet:'三车同框',site:'全站鸟瞰'}
const repairPhases = {arrival:'检修进场',bed:'展开机械臂',reach:'工具定位',insert:'对准接合',
  turn:'旋拧复位',withdraw:'撤回复核',stow:'收纳机械臂',done:'检修收尾',abort:'正在收妥设备'}
const routes = {join:'汇入巡线',outbound:'驶向内环',ring:'内环巡线',inbound:'返回门前',turn:'门前掉头'}
const radarLimit = 40
const entrySpeed = 5/3.6
// Planning cues only. The engine alone decides where entry is allowed.
// Deceleration in m/s² follows DriveDPath.Chassis. Include response time
// and a short rolling approach. Don't prompt a stop outside the actual area.
const braking = computed(() => {
  const v = frame.value
  if (!v || stale.value) return {}
  const mps = Math.abs(v.speed)/3.6
  const decel = wash.value ? 4.6 : observer.value ? 3.2 : 5.8
  const coast = wash.value ? 1 : observer.value ? 1.58 : 1.25
  const response = .75*mps
  const stop = mps*mps/(2*decel) + response
  const ease = Math.max(0,mps*mps-entrySpeed*entrySpeed)/(2*coast) + response
  const radar = v.radar >= 0 ? v.radar : null
  const hit = radar !== null && radar < radarLimit
  const close = hit && radar <= stop + (observer.value ? .65 : 1.5)
  const nav = navigation.value
  const toward = nav && (v.speed < 0 ? Math.abs(nav.turn) > 100 : Math.abs(nav.turn) < 80)
  const near = (hit && radar <= ease) || (toward && nav.metres <= Math.max(ease,stop+2*mps))
  const brake = toward && nav.metres <= stop + 1
  return {radar, hit, close, near, brake}
})
const radarLabel = computed(() => {
  const v = frame.value, r = braking.value.radar
  if (r == null) return '余距未测'
  const direction = v.speed < 0 ? '后方' : '前方'
  return direction+' '+(r >= radarLimit ? '≥'+radarLimit : (Math.floor(r*10)/10).toFixed(1))+' m'
})
const retracting = computed(() => pending.value === 'exit' || frame.value?.phase === 'abort' ||
  frame.value?.reason === 'returning' || tool.value?.reversing)
const mechanism = computed(() => {
  const v = frame.value, data = tool.value
  if (!data || stale.value || v?.mode !== 'repair' || retracting.value ||
      Math.abs(v.progress*24-data.time) > .5) return null
  return data
})
// Use only the 24 s mechanism clock. Pauses hold the last sample; a skipped
// interval is never played back in the UI or inferred from wall time.
const toolStep = computed(() => {
  const t = mechanism.value?.time
  if (t >= 13.86 && t <= 14.39) return '六角套筒接合'
  if (t >= 14.42 && t <= 14.76) return '松开防脱螺栓'
  if (t >= 14.78 && t <= 14.99) return '套筒退开'
  if (t >= 15 && t < 16.10) return '一字刀头转向 90°'
  if (t >= 16.10 && t <= 16.23) return '套筒再次接合'
  if (t >= 16.24 && t <= 16.48) return '回紧防脱螺栓'
  if (t >= 16.50 && t < 18) return '退套撤出与复核'
  if (t >= 13.86 && t < 16.50) return '工具换位'
  return ''
})
const toolNote = computed(() => {
  const data = mechanism.value
  if (!data) return ''
  const status = data.reset && Math.abs(data.angle-90)<.5 ? '锁芯复位' : data.engaged ? '已咬合' : '锁芯角'
  return status+' '+Math.round(data.angle)+'°'
})
const stage = computed(() => {
  const v = frame.value
  if (closing.value) return stale.value ? '退出尚未确认' : '正在退出驾驶'
  if (stale.value) return '等待驾驶回执'
  if (!v) return '正在同步驾驶状态'
  if (retracting.value) return '正在收妥设备'
  if (waitingForMerge.value) return '等后车通过再汇入'
  if (Object.hasOwn(driveReasons,v.reason)) return driveReasons[v.reason]
  if (v.mode === 'align' || pending.value === 'interact') return '自动对位'
  if (toolStep.value) return (v.paused || !mechanism.value.playing ? '暂停 · ' : '') + toolStep.value
  if (v.paused) return '作业已暂停'
  if (v.mode === 'wash') return v.phase==='done' ? '清洗收尾' : phaseNames[v.phase] || '整镜清洗'
  if (v.mode === 'repair') return repairPhases[v.phase] || '六轴检修'
  if (v.departing) return v.phase==='rejoin' ? '接入巡线中' : '自动离场中'
  if (v.scanning) return '仿真扫描中'
  if (patrol.value) return routes[v.phase] || '循环巡线'
  if (!canMove.value) return '等待车辆就绪'
  if (braking.value.close && Math.abs(v.speed) > .2) return '余距短，请制动'
  if (canScan.value) return '可仿真扫描'
  if (canDepart.value) return '可申请离位'
  if (canRejoin.value && outbound.value) return '可返回巡线'
  if (canUse.value) return '可以对位'
  if (!observer.value && v.distance === 0)
    return Math.abs(v.speed) > 5 ? '区内减速至 5 km/h' : '区内等待就绪'
  if (Math.abs(v.speed) > 5 && braking.value.brake) return '请制动减速'
  if (Math.abs(v.speed) > 5 && braking.value.near) return '松开油门减速'
  if (observer.value) return navigation.value?.metres < 18 ? '双镜附近减速停车' : '驶向双镜路口'
  if (v.distance >= 0 && v.distance < 16) return '低速驶入触发区'
  return '南侧第二环'
})
const progress = computed(() => Math.floor((automatic.value ? frame.value.taskProgress : frame.value?.progress ?? 0)*100))
const order = computed(() => wash.value ? frame.value?.washTask : frame.value?.repairTask)
const showDepart = computed(() => !automatic.value && !patrol.value && !!frame.value?.canDepart)
const showRejoin = computed(() => !automatic.value && !patrol.value && !!frame.value?.canRejoin)
const cue = computed(() => {
  const f = frame.value
  if (closing.value) return '正在等待车辆确认'
  if (stale.value || !f) return '驾驶输入已锁定'
  if (waitingForMerge.value) return '车道空出后再点「返回巡线」'
  if (job.value) return (toolNote.value || target.value)+' · '+progress.value+'%'
  if (automatic.value) return progress.value+'% · WASD 可接管'
  if (patrol.value) return f.laps+' 圈 · '+Math.round(car.value.metres)+' m'
  if (f.reason==='occupied') return target.value+' · 请先让出车道'
  if (observer.value && (canScan.value || showDepart.value))
    return '西洗'+taskLabels[f.washTask]+' · 东修'+taskLabels[f.repairTask]
  if (showDepart.value || outbound.value)
    return observer.value ? '巡检车 · 选择路线' : target.value+' · '+taskLabels[order.value]
  if (canUse.value) return target.value+' · 按 F 开始'
  if (!observer.value && f.distance === 0) return target.value+' · 等待对位'
  const nav = navigation.value
  if (!nav) return target.value
  const distance = nav.metres < 10 ? Math.ceil(nav.metres*10)/10 : Math.ceil(nav.metres)
  return nav.label+' · '+distance+' m'+(observer.value && f.distance < 0 ? ' 至路口' : '')
})
const keys = [
  ['KeyW','W','前进'],['KeyA','A','左转'],['KeyS','S','制动后倒车'],['KeyD','D','右转'],['Space','空格','制动']
]
function press(e,code) {
  if (e.button !== 0) return
  e.preventDefault()
  e.currentTarget.setPointerCapture(e.pointerId)
  props.drive.keys.press(e.pointerId,code)
}
function lift(e) { props.drive.keys.release(e.pointerId) }
</script>

<template>
  <div class="drive-viewbar">
    <nav id="drive-cameras" aria-label="驾驶视角">
      <button v-for="(label,id) of driveCameras" :key="id" :id="'drive-cam-'+id"
        :title="job ? '作业运镜期间暂不可切换' : id==='cockpit' && observer ? '车载光学视点' : cameraNotes[id]"
        :aria-pressed="!job && !stale && frame?.camera===id" :disabled="job || !ready || !frame?.camera"
        @click="drive.setCamera(id)">{{ id==='cockpit' && observer ? '车载' : label }}</button>
      <button id="drive-map-toggle" :aria-pressed="mapOpen" aria-controls="drive-map" title="在画面下方展开或收起小地图"
        @click="$emit('map')"><MapIcon/>地图</button>
    </nav>
    <div id="drive-radar" :class="{warn:braking.close}" :aria-label="'行驶方向模拟余距，'+radarLabel">
      <span class="drive-bars" aria-hidden="true">
        <i v-for="limit of [radarLimit,20,8,2]" :key="limit" :class="{lit:braking.hit && braking.radar <= limit}"></i>
      </span>{{ radarLabel }}
    </div>
  </div>
  <section id="drive-console" :class="{ 'at-job': job, 'has-options':showDepart || showRejoin }" aria-label="本地模拟驾驶">
    <div class="drive-route">
      <div class="drive-bearing" :class="{ 'arrived':canUse || canScan, caution:braking.close }">
        <Check v-if="canUse || canScan"/><Route v-else-if="patrol || automatic || outbound || showDepart"/>
        <ArrowUp v-else-if="navigation && !job" :style="{transform:'rotate('+navigation.turn+'deg)'}"/>
        <Navigation v-else/>
      </div>
      <div>
        <strong id="drive-status" role="status">{{ stage }}</strong>
        <small id="drive-nav">{{ cue }}</small>
      </div>
    </div>
    <template v-if="job">
      <progress id="drive-progress" aria-label="当前阶段进度" max="1" :value="frame?.progress ?? 0"></progress>
      <div class="drive-task">
        <button id="drive-pause" :disabled="!canPause" @click="drive.pause">
          <CirclePlay v-if="frame?.paused"/><CirclePause v-else/>{{ frame?.paused?'继续':'暂停' }}
        </button>
        <button id="drive-exit" :disabled="!canExit" title="收妥后恢复手动驾驶" @click="drive.exit">
          <kbd>X</kbd>退出作业
        </button>
      </div>
    </template>
    <template v-else>
      <div class="drive-pad" role="group" aria-label="键盘或长按驾驶">
        <button v-for="[code,label,hint] in keys" :key="code" :id="'drive-'+(code==='Space'?'brake':code.slice(-1).toLowerCase())"
          :title="label+' · '+hint" :aria-label="hint" :disabled="!canMove" :aria-pressed="held.has(code)"
          @pointerdown="press($event,code)" @pointerup="lift" @pointercancel="lift" @lostpointercapture="lift"
          @contextmenu.prevent><kbd>{{ label }}</kbd><span v-if="code==='Space'">制动</span></button>
      </div>
      <button v-if="automatic" id="drive-stop" :disabled="!canMove" @click="drive.halt">接管停车</button>
      <button v-else-if="!observer" id="drive-interact" :disabled="!canUse" @click="drive.interact">
        <kbd>F</kbd>{{ target }}
      </button>
      <button v-else id="drive-scan" :disabled="!canScan" title="双镜附近低速仿真扫描，可选生成工单"
        @click="drive.scan">仿真扫描</button>
      <div v-if="showDepart || showRejoin" class="drive-options">
        <button v-if="showDepart" id="drive-depart" :disabled="!canDepart" @click="drive.depart">安全离位</button>
        <button v-if="showRejoin" id="drive-rejoin" :disabled="!canRejoin" @click="drive.rejoin">返回巡线</button>
      </div>
    </template>
    <button id="drive-toggle" :disabled="(job || closing) && !stale"
      :title="job ? '等待机具收妥后退出驾驶' : '退出驾驶并停止各车巡线，返回场站浏览'" @click="drive.leave()">
      <CornerUpLeft/>{{ closing && stale ? '重试退出' : job && stale ? '请求收妥退出' : '退出驾驶' }}
    </button>
  </section>
</template>
