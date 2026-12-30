<script setup>
import { computed, ref } from 'vue'
import { Play, Pause, RotateCcw, X, LockKeyhole } from 'lucide-vue-next'
import { duration, repairCameras, stages } from './repair.js'

const props = defineProps({ frame: Object, ready: Boolean })
const emit = defineEmits(['control', 'exit'])
const playLabel = computed(() => props.frame?.playing === false ? '播放' : '暂停')
const contact = computed(() => !props.frame ? '等待同步' : props.frame.reset ? '已复位'
  : props.frame.engaged ? '已咬合' : '待复位')
const drag = ref(null)
const position = computed(() => drag.value ?? props.frame?.time ?? 0)
let sentInput = false
function beginScrub() {
  sentInput = false
  drag.value = position.value
}
function scrub(e) {
  const t = Number(e.target.value)
  if (!Number.isFinite(t)) return
  if (drag.value !== null) drag.value = t
  sentInput = true
  emit('control','seek',t)
}
function commit(e) {
  // Some controls emit only change. After input the thumb may already be
  // showing an engine sample by pointerup, so do not send that value back.
  if (!sentInput) scrub(e)
  endScrub()
}
function endScrub() {
  sentInput = false
  drag.value = null
}
</script>

<template>
  <section id="repair-panel" aria-label="六轴检修演示" :data-stage="frame?.stage"
    :data-engaged="frame?.engaged" :data-reset="frame?.reset" :data-playing="frame?.playing">
    <div class="repair-layout">
      <div class="repair-target">
        <strong><LockKeyhole aria-hidden="true"/>H00000 <span>右上锁扣</span></strong>
        <div class="repair-signal">
          <span id="repair-status" role="status"><i></i>{{ contact }}</span>
          <span>复位角 <b id="repair-angle">{{ frame ? frame.angle.toFixed(1) + '°' : '—' }}</b></span>
        </div>
      </div>
      <div class="repair-transport" role="group" aria-label="演示播放">
        <button id="repair-play" :title="playLabel" :aria-label="playLabel" :disabled="!ready"
          @click="emit('control',frame?.playing === false ? 'play' : 'pause')">
          <Play v-if="frame?.playing === false"/><Pause v-else/>
        </button>
        <button id="repair-replay" title="从头重播" aria-label="从头重播" :disabled="!ready"
          @click="emit('control','replay')"><RotateCcw/></button>
      </div>
      <div class="repair-sequence">
        <div class="repair-scrub">
          <input id="repair-time" type="range" min="0" :max="duration" step="0.1" :disabled="!ready"
            :value="position" :style="{ '--elapsed': (position / duration * 100) + '%' }"
            aria-label="检修进度，定位后暂停" :aria-valuetext="position.toFixed(1) + ' 秒，共 24 秒'"
            @pointerdown="beginScrub" @input="scrub" @change="commit"
            @pointerup="drag=null" @pointercancel="endScrub" @blur="endScrub">
          <span id="repair-clock">{{ position.toFixed(1) }} <small>/ 24 s</small></span>
        </div>
        <ol aria-label="检修阶段" id="repair-stages">
          <li v-for="(name,i) in stages" :key="name" :aria-current="frame?.stage===i ? 'step' : null"
            :class="{ done:frame && frame.stage>i }">{{ name }}</li>
        </ol>
      </div>
      <div class="repair-cameras" role="group" aria-label="检修机位">
        <button v-for="(label,id) in repairCameras" :id="'repair-'+id" :key="id"
          :aria-pressed="(frame?.camera ?? 'auto')===id" :disabled="!ready" @click="emit('control','camera',id)">
          {{ label }}
        </button>
      </div>
      <button id="repair-exit" title="退出检修，返回随车" aria-label="退出检修" @click="emit('exit')"><X/></button>
    </div>
  </section>
</template>
