<script setup>
import { computed, ref } from 'vue'
import { Play, Pause, RotateCcw } from 'lucide-vue-next'

const props = defineProps({ motion: {type:Object, required:true} })
const { ready, frame, toggle, seek } = props.motion
const preview = ref(null)
const time = computed(() => preview.value ?? frame.value?.time ?? 0)
const title = computed(() => frame.value?.playing ? '暂停' : frame.value?.time ? '重播' : '镜前运镜')
function position(event) {
  preview.value = null
  seek(Number(event.target.value))
}
</script>

<template>
  <div class="glint-motion" role="group" aria-label="镜前运镜">
    <button id="glint-play" :disabled="!ready" @click="toggle"
      :title="frame?.playing ? '停在当前位置' : '从头播放 8 秒镜前运镜'">
      <Pause v-if="frame?.playing"/><RotateCcw v-else-if="frame?.time"/><Play v-else/>
      {{ title }}
    </button>
    <input id="glint-time" type="range" min="0" max="8" step=".01" aria-label="镜前运镜定位"
      :aria-valuetext="time.toFixed(2)+' 秒，共 8 秒'" :disabled="!ready" :value="time"
      @input="preview=Number($event.target.value)" @change="position" @pointercancel="preview=null" @blur="preview=null">
    <span id="glint-clock">{{ frame || preview!==null ? time.toFixed(1) : '—' }} / 8 s</span>
  </div>
</template>
