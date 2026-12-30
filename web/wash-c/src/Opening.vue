<script setup>
import { computed, ref, watch } from 'vue'
import { Clapperboard } from 'lucide-vue-next'

const props = defineProps({
  active: Boolean, pending: Boolean, allowed: Boolean,
  time: { type: Number, default: 0 }, autoplay: Boolean, compact: Boolean
})
const emit = defineEmits(['skip', 'play', 'autoplay'])

// Match AwakeDirector.Duration, including the transition from studio to track.
const duration = 11.2
const progress = computed(() => Number.isFinite(props.time)
  ? Math.min(1, Math.max(0, props.time / duration)) : 0)
const idle = ref(false)
watch(() => props.active && !props.pending, (playing, previous, cleanup) => {
  idle.value = false
  if (!playing || typeof window === 'undefined') return

  let timer
  function reveal() {
    idle.value = false
    clearTimeout(timer)
    timer = setTimeout(() => { idle.value = true }, 1400)
  }
  const events = ['pointermove', 'pointerdown', 'touchstart']
  const options = { capture: true, passive: true }
  for (const event of events) window.addEventListener(event, reveal, options)
  reveal()
  cleanup(() => {
    clearTimeout(timer)
    for (const event of events) window.removeEventListener(event, reveal, options)
  })
}, { immediate: true })
</script>

<template>
  <!-- The normal controls may live in a sidebar hidden by the cinematic layout. -->
  <Teleport v-if="active || pending" to="body">
    <button id="intro-skip" type="button" aria-label="跳过开场" aria-keyshortcuts="Escape"
      title="跳过开场（Esc）" :class="{ idle, pending }" @click.stop="emit('skip')">
      <svg viewBox="0 0 20 20" aria-hidden="true">
        <circle cx="10" cy="10" r="8" opacity=".25"/>
        <circle class="arc" cx="10" cy="10" r="8" pathLength="100"
          :stroke-dasharray="pending ? '26 74' : '100 100'"
          :stroke-dashoffset="pending ? 0 : 100 * (1 - progress)"/>
      </svg>
      跳过 <kbd>Esc</kbd>
    </button>
  </Teleport>
  <div v-else class="intro-controls" :class="{ compact }" role="group" aria-label="启动动画">
    <button type="button" id="intro-replay" :disabled="!allowed" @click.stop="emit('play')">
      <Clapperboard aria-hidden="true"/>重播启动 CG
    </button>
    <button type="button" id="intro-auto" role="switch" :aria-checked="autoplay"
      @click.stop="emit('autoplay', !autoplay)">
      下次自动播放<span class="intro-toggle" aria-hidden="true"></span>
    </button>
  </div>
</template>

<style scoped>
#intro-skip {
  position: fixed;
  z-index: 200;
  right: max(env(safe-area-inset-right, 0px), clamp(14px, 2.2vw, 36px));
  bottom: max(env(safe-area-inset-bottom, 0px), clamp(14px, 3vh, 32px));
  display: inline-flex;
  align-items: center;
  gap: 8px;
  min-height: 40px;
  padding: 0 11px 0 13px;
  border: 1px solid rgb(255 255 255 / 16%);
  border-radius: 24px;
  background: rgb(13 16 20 / 62%);
  color: #f2f4f6;
  font-size: 13px;
  line-height: 1;
  letter-spacing: .04em;
  cursor: pointer;
  touch-action: manipulation;
  transition: opacity .22s ease, background-color .18s ease;
}
#intro-skip:hover, #intro-skip:focus-visible {
  color: white;
  background: rgb(13 16 20 / 84%);
}
#intro-skip:focus-visible { outline: 2px solid white; outline-offset: 3px }
#intro-skip.idle:not(:focus-visible) { opacity: 0; pointer-events: none }
#intro-skip kbd {
  padding: 3px 5px;
  border-radius: 5px;
  border: 1px solid rgb(255 255 255 / 25%);
  color: #dce0e6;
  font: 11px/1 "Segoe UI", sans-serif;
  letter-spacing: .02em;
}
#intro-skip svg {
  width: 17px;
  height: 17px;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linecap: round;
  fill: none;
  transform: rotate(-90deg);
}
#intro-skip.pending svg { animation: intro-wait 1.1s linear infinite }
@keyframes intro-wait { to { transform: rotate(270deg) } }

.intro-controls {
  min-width: 0;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 2px 12px;
  color: var(--text);
  font-size: 13px;
}
.intro-controls button { white-space: nowrap; min-height: 38px; gap: 7px }
#intro-replay { color: var(--blue); font-weight: 600 }
#intro-replay svg { width: 16px; height: 16px }
#intro-auto { font-size: 12px }
.intro-toggle {
  display: inline-flex;
  padding: 3px;
  width: 34px;
  height: 20px;
  background: var(--btn);
  border-radius: 20px;
  transition: background-color .18s;
}
.intro-toggle::after {
  content: "";
  width: 14px;
  height: 14px;
  border-radius: 50%;
  background: white;
  box-shadow: 0 1px 2px #18263c29;
  transition: transform .18s;
}
#intro-auto[aria-checked="true"] .intro-toggle { background: #2264f4 }
#intro-auto[aria-checked="true"] .intro-toggle::after { transform: translateX(14px) }
.intro-controls.compact { column-gap: 8px; font-size: 12px }
.intro-controls.compact button { gap: 5px; min-height: 34px }
.intro-controls.compact #intro-replay svg { display: none }

@media (pointer: coarse) {
  #intro-skip, .intro-controls button, .intro-controls.compact button { min-height: 44px }
}
@media (prefers-reduced-motion: reduce) {
  #intro-skip, .intro-toggle, .intro-toggle::after { transition: none }
  #intro-skip.pending svg { animation: none }
}
</style>
