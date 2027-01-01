<script setup>
import { computed, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { Play, Pause, RotateCcw, X, Aperture, PanelsTopLeft, LoaderCircle, Maximize } from 'lucide-vue-next'
import { filmCuts, filmDuration } from './film.js'

const props = defineProps({
  frame:Object, ready:Boolean, pure:Boolean, confirmed:Boolean, saving:Boolean, feedback:String
})
const emit = defineEmits(['control','save','exit','console','present'])
const visible = ref(true)
const drag = ref(null)
const position = computed(() => drag.value ?? props.frame?.time ?? 0)
const number = x => String(x).padStart(2, '0')
const cut = computed(() => props.frame && filmCuts[props.frame.shot - 1])
const clock = computed(() => {
  if (!props.frame) return '—'
  const tenths = Math.floor(props.frame.time * 10 + 1e-5)
  return '00:' + number(Math.floor(tenths / 10)) + '.' + tenths % 10
})

// No native title or lingering tooltip over the exposed image. Hovering a
// stationary control should never prevent a clean frame on the next cut.
let idleTimer, deadline, active = false
function hideWhenIdle() {
  idleTimer = undefined
  if (!props.pure || drag.value !== null || !active) return
  const left = deadline - performance.now()
  if (left > 0) idleTimer = setTimeout(hideWhenIdle, Math.ceil(left))
  else visible.value = false
}
function wake() {
  visible.value = true
  if (!props.pure) return
  deadline = performance.now() + 2200
  if (!idleTimer) idleTimer = setTimeout(hideWhenIdle, 2200)
}
function control(op, time) {
  wake()
  if (props.ready) emit('control', op, time)
}
function play() { control(props.frame?.playing ? 'pause' : 'play') }
let sent = false
function begin() { sent = false; drag.value = position.value }
function scrub(e) {
  const t = Number(e.target.value)
  if (!Number.isFinite(t)) return
  if (drag.value !== null) drag.value = t
  sent = true
  control('seek', t)
}
function release() { drag.value = null; wake() }
function commit(e) { if (!sent) scrub(e); sent = false; release() }
function cancel() { sent = false; release() }

function shortcut(e) {
  if (!props.pure || e.altKey || e.ctrlKey || e.metaKey || e.isComposing) return
  wake()
  if (!props.ready || e.defaultPrevented) return
  const target = e.target?.tagName
  if (target === 'INPUT' && ['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) return
  // Native controls own Enter / Space while focused.
  if (e.key === ' ' && target === 'BUTTON') return
  if (/^[1-6]$/.test(e.key)) control('seek', filmCuts[Number(e.key) - 1].time)
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight')
    control('seek', props.frame.time + (e.key === 'ArrowRight' ? 1 : -1))
  else if (e.key === 'r' || e.key === 'R') control('restart')
  else if (e.key === ' ') { if (!e.repeat) play() }
  else return
  e.preventDefault()
  e.stopImmediatePropagation()
}
const pointerEvents = ['pointermove', 'pointerdown']
onMounted(() => {
  active = true
  for (const name of pointerEvents) window.addEventListener(name, wake, {capture:true, passive:true})
  window.addEventListener('keydown', shortcut, true)
  wake()
})
watch(() => props.pure, wake)
onBeforeUnmount(() => {
  active = false
  clearTimeout(idleTimer)
  for (const name of pointerEvents) window.removeEventListener(name, wake, true)
  window.removeEventListener('keydown', shortcut, true)
})
</script>

<template>
  <section id="film-hud" :data-visible="visible" :data-pure="pure"
           aria-label="电影摄影" @focusin="wake" @click="wake">
    <div v-if="feedback && pure" class="film-feedback" role="status">{{ feedback }}</div>
    <div class="film-deck">
      <div class="film-line">
        <button id="film-play" :disabled="!ready" :aria-label="!frame?'等待播放信息':frame.playing?'暂停':'播放'"
          aria-keyshortcuts="Space" @click="play">
          <LoaderCircle v-if="!frame" class="capture-busy"/><Pause v-else-if="frame.playing"/><Play v-else/>
        </button>
        <button id="film-restart" :disabled="!ready" aria-label="从头重播" aria-keyshortcuts="R"
          @click="control('restart')"><RotateCcw/></button>
        <span id="film-clock">{{ clock }}<span class="film-total"> / 00:40</span></span>
        <strong id="film-title">
          <span v-if="frame">{{ number(frame.shot) }}</span>{{ cut?.label ?? '等待播放信息' }}
        </strong>
        <div class="film-actions">
          <template v-if="pure">
            <button id="presentation-save" :disabled="!confirmed || saving || !ready"
                    aria-label="保存原分辨率 PNG" @click="emit('save', $event)">
              <LoaderCircle v-if="saving" class="capture-busy"/><Aperture v-else/>
              <span>{{ saving ? '保存中' : '保存画面' }}</span>
            </button>
            <button id="presentation-exit" aria-label="显示控制台" @click="emit('console')">
              <PanelsTopLeft/><span>控制台</span>
            </button>
          </template>
          <button v-else id="film-full" aria-label="纯净展示" @click="emit('present')">
            <Maximize/><span>纯净展示</span>
          </button>
          <button id="film-exit" aria-label="退出电影" aria-keyshortcuts="Escape" @click="emit('exit')">
            <X/><span>退出</span>
          </button>
        </div>
      </div>
      <div class="film-track">
        <input type="range" id="film-time" min="0" :max="filmDuration" step="0.05" :value="position"
          :disabled="!ready" :style="{ '--film-progress': position / filmDuration * 100 + '%' }"
          aria-label="电影进度，定位后暂停" :aria-valuetext="frame ? frame.time.toFixed(2) + ' 秒，共 40 秒' : '等待播放信息'"
          @pointerdown="begin" @pointerup="release" @pointercancel="cancel" @blur="cancel"
          @input="scrub" @change="commit">
        <i v-for="part in filmCuts.slice(1)" :key="part.time" aria-hidden="true" :style="{ left:part.time / filmDuration * 100 + '%' }"></i>
      </div>
      <nav id="film-shots" aria-label="定位镜头">
        <button v-for="(item, i) in filmCuts" :id="'film-shot-'+(i+1)" :key="item.time"
          :aria-current="frame?.shot === i+1 ? 'step' : null" :aria-keyshortcuts="String(i+1)"
          :aria-label="item.label + '，第 ' + item.time + ' 秒'" :disabled="!ready" @click="control('seek',item.time)">
          <b>{{ number(i+1) }}</b><span>{{ item.label }}</span>
        </button>
      </nav>
    </div>
  </section>
</template>
