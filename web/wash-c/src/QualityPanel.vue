<script setup>
import { computed, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import { ScanLine, RotateCcw, X, Sun, Orbit, Blend, Gauge, BatteryMedium, Thermometer, Monitor, ArrowUpRight } from 'lucide-vue-next'
import { tiers, effects } from './quality.js'

const props = defineProps({ quality: Object, mode: String, vehicle: Object, tour: Boolean, displaySpeed: Number, camera:String })
defineEmits(['close', 'present'])
const { settings, pixels, preset, reset, set, saved, status } = props.quality
const closeButton = ref()
const frameP95 = ref(null)
const RING_SIZE = 90
const REPORT_INTERVAL_MS = 500
let rafId = null
let lastFrameAt = null
let lastPublishAt = 0
let sampleCursor = 0
let sampleCount = 0
const frameRing = new Float64Array(RING_SIZE)

function stopSampler() {
  if (rafId !== null && typeof cancelAnimationFrame === 'function') {
    cancelAnimationFrame(rafId)
  }
  rafId = null
  lastFrameAt = null
  lastPublishAt = 0
  sampleCursor = 0
  sampleCount = 0
  frameP95.value = null
}

function computeP95() {
  if (sampleCount === 0) return null
  const sorted = Array.from(frameRing.subarray(0, sampleCount)).sort((a, b) => a - b)
  if (sorted.length === 1) return Math.round(sorted[0] * 10) / 10
  const pos = (sorted.length - 1) * 0.95
  const lo = Math.floor(pos)
  const hi = Math.min(lo + 1, sorted.length - 1)
  const val = sorted[lo] + (sorted[hi] - sorted[lo]) * (pos - lo)
  return Math.round(val * 10) / 10
}

function tickFrame(now) {
  if (props.mode !== 'unity') {
    stopSampler()
    return
  }
  if (lastFrameAt !== null) {
    const dt = now - lastFrameAt
    if (Number.isFinite(dt) && dt >= 0 && dt < 2000) {
      frameRing[sampleCursor] = dt
      sampleCursor = (sampleCursor + 1) % RING_SIZE
      if (sampleCount < RING_SIZE) sampleCount++
    }
  }
  lastFrameAt = now
  if (sampleCount > 0 && now - lastPublishAt >= REPORT_INTERVAL_MS) {
    frameP95.value = computeP95()
    lastPublishAt = now
  }
  rafId = requestAnimationFrame(tickFrame)
}

function syncSampler() {
  const active = props.mode === 'unity'
    && typeof requestAnimationFrame === 'function'
    && typeof cancelAnimationFrame === 'function'
  if (!active) {
    stopSampler()
    return
  }
  if (rafId === null) {
    lastFrameAt = null
    lastPublishAt = 0
    rafId = requestAnimationFrame(tickFrame)
  }
}

onMounted(() => {
  closeButton.value.focus({ preventScroll: true })
  syncSampler()
})
watch(() => props.mode, syncSampler)
onBeforeUnmount(stopSampler)
const controls = [
  { key: 'exposure', name: '曝光', icon: Sun, min: -1, max: 1, step: .05, unit: ' EV' },
  { key: 'reflectionStrength', name: '反射强度', icon: Blend, min: 0, max: 2, step: .05, unit: '×' },
  { key: 'lightAngle', name: '灯光旋转', icon: Orbit, min: -180, max: 180, step: 1, unit: '°' }
]
const scale = computed(() => settings.value.scale ?? pixels.value?.ratio ?? [1, 1.5, 2, 2.25][settings.value.tier])
const message = computed(() => {
  if (!saved.value) return '浏览器未保存设置，本次会话仍有效'
  if (props.mode !== 'unity') return props.mode === 'loading' ? '引擎就绪后应用' : '仅对团结引擎生效'
  if (status.value === 'unsupported') return '引擎未接收效果设置'
  if (pixels.value?.adaptive) return '动态分辨率'
  if (pixels.value?.limited) return '已按设备像素上限调整'
  return status.value === 'confirmed' ? '引擎已确认' : '设置自动保存'
})
function format(c) {
  const value = settings.value[c.key]
  return (value > 0 && c.min < 0 ? '+' : '') + value.toFixed(c.step === 1 ? 0 : 2) + c.unit
}
</script>
<template>
  <section class="panel quality-panel" id="quality-panel" aria-labelledby="quality-title">
    <div class="q-head">
      <h2 id="quality-title"><ScanLine/>画质设置</h2>
      <div class="spacer"></div>
      <button class="q-reset" title="恢复高清默认设置" @click="reset"><RotateCcw/>重置</button>
      <button ref="closeButton" class="q-close" title="关闭画质设置" @click="$emit('close')"><X/></button>
    </div>
    <div class="q-body">
      <div class="q-readout">
        <div class="q-row">
          <span>渲染分辨率</span>
          <strong v-if="pixels && mode==='unity'" data-testid="buffer"
            :title="pixels.screenSize ? '引擎画面 '+pixels.screenSize+' 像素' : '画布像素'">{{ pixels.width }} × {{ pixels.height }}</strong>
          <strong v-else>{{ mode==='three' ? 'Three.js 预览' : '等待引擎' }}</strong>
        </div>
        <div class="q-row">
          <small>{{ message }}</small>
          <small v-if="pixels && mode==='unity'" class="q-perf">
            <template v-if="frameP95 !== null">P95 {{ frameP95.toFixed(1) }} ms · </template>实际 {{ pixels.effective.toFixed(2) }}×
          </small>
        </div>
        <div v-if="camera" class="q-row">
          <small>当前机位 · {{ camera }}</small>
          <small v-if="pixels?.budgetMs">{{ pixels.budgetMode==='drive'?'行驶':'检视' }}预算 {{ pixels.budgetMs }} ms</small>
          <small v-else-if="settings.scale!=null">手动倍率</small>
        </div>
        <button v-if="mode==='unity'" id="presentation-enter" aria-label="纯净展示"
          title="隐藏仪表和 LED，全窗展示并保存原分辨率 PNG" @click="$emit('present')">
          <Monitor/>纯净展示<span class="spacer"></span><ArrowUpRight/>
        </button>
      </div>
      <slot/>
      <div class="q-presets" role="group" aria-label="质量预设">
        <button v-for="(label, index) of tiers" :key="index" @click="preset(index)"
          :aria-pressed="settings.tier === index">{{ label }}</button>
      </div>
      <div class="q-param q-density">
        <div class="q-row">
          <label for="render-scale">渲染倍率</label>
          <button v-if="settings.scale !== null" id="scale-auto" @click="set({scale:null})">恢复自动</button>
          <output for="render-scale">{{ settings.scale === null ? '自动' : '自定义' }} {{ scale.toFixed(2) }}×</output>
        </div>
        <input id="render-scale" type="range" min="0.75" max="2.5" step="0.05" :value="scale"
          :style="{'--v':(scale-.75)/1.75*100+'%'}" @input="set({ scale:+$event.target.value })">
      </div>
      <div class="q-effects" role="group" aria-label="画面效果">
        <button v-for="(label,key) of effects" :key="key" role="switch" :aria-checked="settings[key]"
          @click="set({ [key]: !settings[key] })">
          {{ label }} <span class="switch"></span>
        </button>
      </div>
      <div class="q-param" v-for="c of controls" :key="c.key">
        <div class="q-row">
          <label :for="'q-'+c.key"><component :is="c.icon"/>{{ c.name }}</label>
          <output :for="'q-'+c.key">{{ format(c) }}</output>
        </div>
        <input :id="'q-'+c.key" type="range" :min="c.min" :max="c.max" :step="c.step"
          :value="settings[c.key]" @input="set({ [c.key]: +$event.target.value })"
          :style="{'--v':(settings[c.key]-c.min)/(c.max-c.min)*100+'%'}">
      </div>
    </div>
    <div class="q-stats" aria-label="车辆实时数据">
      <span :title="'实际车速 '+(displaySpeed ?? vehicle.speed)+' km/h'"><Gauge/>{{ tour ? '演示 ' : '' }}{{ Math.round(displaySpeed ?? vehicle.speed) }} km/h</span>
      <span title="电量"><BatteryMedium/>{{ Math.round(vehicle.battery) }}%</span>
      <span title="温度"><Thermometer/>{{ vehicle.temperature }} °C</span>
    </div>
  </section>
</template>
