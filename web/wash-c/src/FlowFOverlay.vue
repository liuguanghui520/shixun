<script setup>
import {computed} from 'vue'
import {Check, CircleAlert, Droplets, LoaderCircle, Pause, Play, RotateCcw, ScanLine, Wrench, X} from 'lucide-vue-next'
import {flowPin} from './flowF.js'
import {phaseNames} from './washC.js'

const props = defineProps({flow:{type:Object,required:true}, stale:Boolean})
const {sample:f, curtain, leaving, waiting, canPause, canReplay} = props.flow
const vehicles = {
  CAR_003:['07','无人巡检车','巡检车从基地出发',ScanLine],
  CAR_002:['02','双排皮卡','派出六轴维修车',Wrench],
  CAR_001:['10','镜面清洗车','派出镜面清洗车',Droplets]
}
const steps = {
  intro:'基地整备', patrol:'沿线巡检', inspect_east:'检查东镜', to_west:'前往西镜',
  inspect_west:'检查西镜', clear:'巡检车驶离工位', repair_trip:'维修车前往东镜',
  repair_align:'东镜对位', repair:'六轴检修', wash_trip:'清洗车前往西镜',
  wash_align:'西镜对位', wash:'双道清洗', finish:'核对两项工单', done:'全流程结束',
  error:'展示已中断', exit:'正在安全退出'
}
const errors = {
  power:'车辆动力未开启', doors:'车门或设备尚未收妥', blocked:'前方路线受阻',
  occupied:'车道被占用', approach:'车辆无法对位', scan:'巡检未确认',
  repair:'检修未通过复核', wash:'整镜覆盖未通过复核', switch:'车辆切换失败',
  timeout:'等待车辆超时', interrupted:'作业中断'
}
const step = computed(() => f.value?.flowStep)
const vehicle = computed(() => vehicles[curtain.value || f.value?.vehicleId] || vehicles.CAR_003)
const status = computed(() => {
  if (props.stale) return '等待引擎回执'
  if (leaving.value) return '收妥后退出'
  if (step.value === 'error') return errors[f.value.flowError] || '展示中断，请检查车辆'
  if (step.value === 'wash' && Object.hasOwn(phaseNames,f.value.phase)) return phaseNames[f.value.phase]
  if (step.value === 'done' && f.value.washTask === 'done' && f.value.repairTask === 'done') return '两项工单已完成'
  return steps[step.value] || '准备展示'
})
const terminal = computed(() => ['done','error'].includes(step.value))
const percent = computed(() => Math.floor((f.value?.flowProgress ?? 0) * 100))
const tasks = computed(() => [
  {key:'east', side:'东镜', type:'故障', action:'检修中', result:'已修复',
    state:f.value?.repairTask, point:f.value?.flowEast, icon:Wrench},
  {key:'west', side:'西镜', type:'脏污', action:'清洗中', result:'已清洗',
    state:f.value?.washTask, point:f.value?.flowWest, icon:Droplets}
].map(t => ({...t, label:({unknown:'待巡检',pending:t.type,active:t.action,done:t.result})[t.state]})))
const pins = computed(() => {
  // Let the lens own the mechanical close-ups. Keep both orders in the
  // corner even when their world points are occluded or outside the frustum.
  if (props.stale || leaving.value || curtain.value || !f.value ||
      ['repair','wash','error'].includes(step.value)) return []
  const visible = tasks.value.filter(t => t.state && t.state !== 'unknown' && flowPin(t.point))
    .sort((a,b)=>a.point.x-b.point.x)
  const stacked = visible.length === 2 && Math.abs(visible[0].point.y-visible[1].point.y) < .22 &&
    (visible[1].point.x < .35 || visible[0].point.x > .65)
  return visible.map((t,i) => ({...t, style:flowPin(t.point), below:stacked ? i === 1 : t.point.y < .32,
    right:t.point.x < .35 || (t.point.x < .65 && i === 1)}))
})
</script>

<template>
  <section id="flow-show" aria-label="电站全流程展示" :data-curtain="curtain || undefined">
    <div class="flow-top">
      <span class="flow-vehicle"><b>{{ vehicle[0] }}</b>{{ vehicle[1] }}</span>
      <div v-if="f && !curtain" class="flow-orders" aria-label="工单">
        <span v-for="t in tasks" :key="t.key" :class="[t.key,t.state]" :data-order="t.state">
          <component :is="t.state==='done' ? Check : t.icon"/>{{ t.side }}<b>{{ t.label }}</b>
        </span>
      </div>
    </div>
    <div v-for="t in pins" :key="t.key" class="flow-pin" :id="'flow-'+t.key"
      :class="[t.key,t.state,{below:t.below,right:t.right}]" :style="t.style" aria-hidden="true">
      <i></i><span><component :is="t.state==='done' ? Check : CircleAlert"/>{{ t.side }} · {{ t.label }}</span>
    </div>
    <div class="flow-curtain" :class="{covered:curtain}" role="status">
      <template v-if="curtain">
        <component :is="vehicle[3]"/><strong>{{ leaving ? '准备退出' : vehicle[2] }}</strong>
        <span>全流程展示 · {{ vehicle[0] }} {{ vehicle[1] }}</span>
      </template>
    </div>
    <div class="flow-bar" role="group" aria-label="展示控制">
      <div class="flow-status">
        <strong role="status"><span v-if="f?.flowPaused && !leaving && !terminal">暂停 · </span>{{ status }}</strong>
        <span v-if="!terminal && !leaving && !curtain && !stale" class="flow-percent">{{ percent }}%</span>
        <div v-if="!terminal && !leaving && !curtain && !stale" class="flow-track" role="progressbar"
          :aria-label="status" :aria-valuenow="percent" aria-valuemin="0" aria-valuemax="100">
          <i :key="step" :style="{transform:'scaleX('+f?.flowProgress+')'}"></i>
        </div>
      </div>
      <button v-if="terminal && !curtain && !leaving" id="flow-replay" :disabled="!canReplay" @click="flow.start">
        <RotateCcw/>{{ step === 'error' ? '重新演示' : '重播' }}
      </button>
      <button v-else-if="!curtain && !leaving" id="flow-pause" :disabled="!canPause"
        :aria-pressed="!!f?.flowPaused" @click="flow.pause">
        <LoaderCircle v-if="waiting" class="capture-busy"/><Play v-else-if="f?.flowPaused"/><Pause v-else/>
        {{ f?.flowPaused ? '继续' : '暂停' }}
      </button>
      <button id="flow-exit" :disabled="leaving && !stale" title="退出展示 (Esc)" @click="flow.exit">
        <X/>{{ terminal ? '返回' : '退出' }}
      </button>
    </div>
  </section>
</template>

<style>
#station-flow {
  width:auto;flex:none;white-space:nowrap;padding:0 14px;gap:7px;font-weight:650;
  background:#09615c;color:#effff9;box-shadow:0 2px 7px #11232630,inset 0 0 0 1px #fff3
}
#station-flow:not(:disabled):hover {background:#107e75;color:white}
#station-flow svg {width:17px;height:17px}
@container (max-width:770px) {
  #station-flow {position:absolute;right:0;top:46px;height:34px;padding:0 10px}
}
@media(max-width:800px) {
  #station-flow {position:absolute;right:0;top:44px;height:34px;padding:0 10px}
}
#flow-show {
  --edge:clamp(14px,2.5vw,38px);--ink:#09272ce8;--aqua:#7df1d4;--line:#ffffff30;
  position:absolute;inset:0;z-index:6;color:#fff;overflow:hidden;font-size:14px;
  background:linear-gradient(0deg,#0310144d,transparent 19%,transparent 87%,#03101445)
}
#flow-show :is(.flow-top,.flow-vehicle,.flow-orders,.flow-orders span,.flow-pin span,.flow-bar) {
  display:flex;align-items:center
}
#flow-show :is(.flow-vehicle,.flow-orders,.flow-bar) {
  background:var(--ink);border:1px solid #ffffff26;box-shadow:0 5px 22px #06182026;border-radius:13px
}
#flow-show svg {width:17px;height:17px}
.flow-top {position:absolute;left:var(--edge);right:var(--edge);top:max(var(--edge),env(safe-area-inset-top));justify-content:space-between}
.flow-vehicle,.flow-orders {height:42px;padding-inline:14px;gap:10px}
.flow-vehicle b {font:700 15px ui-monospace,Consolas,monospace;color:var(--aqua)}
.flow-orders span {gap:7px;font-size:13px}
.flow-orders span+span {border-left:1px solid var(--line);padding-left:11px}
.flow-orders b {color:var(--accent,#b8cccb)}
#flow-show .pending.east {--accent:#ff957b}
#flow-show .pending.west {--accent:#ffd389}
#flow-show :is(.done,.active) {--accent:var(--aqua)}
.flow-pin {position:absolute;width:0;height:0;transition:left .10s linear,top .10s linear}
.flow-pin i {
  display:block;margin:-7px;width:14px;height:14px;border-radius:50%;border:2px solid #12343b;
  background:var(--accent);box-shadow:0 0 0 3px #fff8,0 0 0 8px #05171c33
}
.flow-pin span {
  position:absolute;bottom:38px;right:0;gap:6px;padding:8px 10px;border-radius:9px;
  font-weight:650;color:var(--accent);border:1px solid currentColor;background:#07222bf5;
  box-shadow:0 4px 16px #081a2270;white-space:nowrap
}
.flow-pin.right span {left:0;right:auto}
.flow-pin.below span {bottom:auto;top:38px}
.flow-pin:before {content:"";position:absolute;bottom:7px;width:2px;height:32px;background:var(--accent)}
.flow-pin.below:before {bottom:auto;top:7px}
.flow-curtain {
  position:absolute;inset:0;opacity:0;pointer-events:none;display:grid;place-content:center;
  justify-items:center;gap:14px;background:radial-gradient(ellipse at 50% 36%,#18454a,#071b23 78%);
  transition:opacity .45s ease-in-out
}
.flow-curtain.covered {opacity:1;transition-duration:.34s}
@starting-style { .flow-curtain.covered {opacity:0} }
#flow-show .flow-curtain svg {color:var(--aqua);width:38px;height:38px}
.flow-curtain strong {font-size:clamp(19px,2.1vw,36px);letter-spacing:.04em}
.flow-curtain span {font-size:14px;color:#b8cfce}
.flow-bar {
  gap:7px;position:absolute;left:50%;bottom:max(var(--edge),env(safe-area-inset-bottom));
  width:min(calc(100% - 2 * var(--edge)),530px);transform:translateX(-50%);padding:9px
}
.flow-status {display:flex;min-width:0;flex:1;flex-wrap:wrap;gap:7px;align-items:center;margin-inline:10px}
.flow-percent {margin-left:auto;color:var(--aqua);font-size:13px}
.flow-track {flex-basis:100%;height:3px;background:var(--line);overflow:hidden;border-radius:5px}
.flow-track i {display:block;height:100%;background:var(--aqua);transform-origin:left;transition:transform .1s linear}
#flow-show button {height:40px;white-space:nowrap;background:#ffffff18;padding-inline:14px;gap:6px}
#flow-show button:not(:disabled):hover {background:#ffffff34;color:white}
#flow-show #flow-replay {background:var(--aqua);color:#07222b}
#flow-show[data-curtain] .flow-status {visibility:hidden}
@media(max-width:520px) {
  #flow-show {--edge:10px;font-size:13px}
  .flow-top {align-items:flex-start!important;gap:6px;flex-wrap:wrap}
  .flow-orders,.flow-vehicle {height:35px;gap:5px;padding-inline:9px}
  .flow-orders span {font-size:12px;gap:4px}
  .flow-orders span+span {padding-left:6px}
  #flow-show .flow-orders svg {display:none}
  .flow-bar {gap:4px;padding:6px}
  .flow-status {gap:4px;margin-inline:4px}
  .flow-percent {font-size:11px}
  #flow-show button {padding-inline:9px;gap:3px}
  .flow-pin span {font-size:12px;padding:5px 7px}
}
@media(max-width:360px) {
  .flow-percent,#flow-show button svg {display:none}
}
@media(max-height:425px) {
  .flow-bar {padding:4px}
  .flow-vehicle,.flow-orders,#flow-show button {height:32px}
  .flow-curtain {gap:7px}
}
@media(prefers-reduced-motion: reduce) {
  #flow-show * {transition:none}
}
</style>
