<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { Play, X } from 'lucide-vue-next'
import { filmCuts } from './film.js'

defineProps({ phase:String })
const emit = defineEmits(['skip','seek','exit'])
const skip = ref(null)
const labels = { arming:'正在准备放映', tower:'准备镜头 01 · 光塔初见', mirrors:'准备镜头 02 · 掠过镜海' }
function shortcut(e) {
  if (e.defaultPrevented || e.altKey || e.ctrlKey || e.metaKey || e.isComposing || e.repeat) return
  if (/^[1-6]$/.test(e.key)) emit('seek', filmCuts[Number(e.key) - 1].time)
  else if (/^[rR]$/.test(e.key) || (e.key === ' ' && e.target?.tagName !== 'BUTTON')) emit('skip')
  else if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') emit('seek', e.key === 'ArrowLeft' ? 0 : 1)
  else return // Escape belongs to the existing film exit handler.
  e.preventDefault()
  e.stopImmediatePropagation()
}
onMounted(() => {
  window.addEventListener('keydown', shortcut, true)
  skip.value?.focus({preventScroll:true})
})
onBeforeUnmount(() => window.removeEventListener('keydown', shortcut, true))
</script>

<template>
  <section id="film-prep" role="dialog" aria-modal="true" aria-labelledby="prep-title">
    <button id="film-prep-exit" @click="emit('exit')"><X/>返回控制台</button>
    <div class="prep-centre">
      <svg class="heliostat" viewBox="0 0 320 116" aria-hidden="true">
        <defs>
          <radialGradient id="prep-light">
            <stop stop-color="#fff8cf"/><stop offset=".09" stop-color="#ffca7c" stop-opacity=".68"/>
            <stop offset="1" stop-color="#ea9748" stop-opacity="0"/>
          </radialGradient>
        </defs>
        <g fill="none" stroke="#90b0b5" stroke-width=".85">
          <path d="M0 93l48-11 19 3 24-7 32 10 37-3 36 3 40-12 22 6 24-1 38 11" opacity=".46"/>
          <ellipse v-for="r in [41,66,93,123,153]" :key="r" cx="160" cy="98" :rx="r" :ry="r*.095"
            :opacity="1-r/240" stroke-dasharray="3 3"/>
        </g>
        <path d="M154 98l3-61h6l3 61" fill="#172e38" stroke="#ffe0ae"/>
        <g stroke="#ffcf84" fill="none">
          <path d="M56 96l104-69 104 69 M99 101l61-74 61 74 M34 105l126-78 126 78" stroke-width=".8" opacity=".5"/>
          <path d="M155 36h10m-8-15h6v12h-6z"/>
        </g>
        <circle cx="160" cy="27" r="28" fill="url(#prep-light)"/>
        <circle cx="160" cy="27" r="3.7" fill="#fff5bd"/>
      </svg>
      <h2 id="prep-title">塔式熔盐光热电站</h2>
      <div class="prep-now" role="status">{{ labels[phase] || '正在切入画面' }}</div>
      <button id="film-prep-skip" ref="skip" @click="emit('skip')"><Play/>跳过准备</button>
      <nav aria-label="直接定位并暂停">
        <button v-for="(cut,i) in filmCuts" :key="cut.time" :id="'film-prep-shot-'+(i+1)"
          @click="emit('seek',cut.time)"><span>0{{ i+1 }}</span>{{ cut.label }}</button>
      </nav>
    </div>
  </section>
</template>

<style scoped>
#film-prep {
  position:fixed;inset:0;z-index:1200;overflow:auto;overscroll-behavior:contain;
  background:radial-gradient(ellipse at 50% 32%,#1f3942,#0e232e 43%,#08151e 95%);
  color:#eff8f8;--blue:#ffe5ae;display:grid;grid-template-columns:minmax(0,1fr);
  padding-block:max(68px,env(safe-area-inset-top)) max(28px,env(safe-area-inset-bottom));
  padding-inline:max(14px,env(safe-area-inset-right),env(safe-area-inset-left));
}
.prep-centre {
  width:min(100%,740px);margin:auto;text-align:center;
  display:grid;grid-template-columns:minmax(0,1fr);justify-items:center;container:prep / inline-size
}
#film-prep .heliostat { width:min(76vw,340px);max-width:100%;height:auto;stroke:none;fill:none }
/* style.css turns all h2 elements into left-aligned flex rows. */
#prep-title {
  display:block;width:100%;text-align:center;white-space:nowrap;
  font-size:clamp(23px,4vw,42px);font-size:min(clamp(23px,4vw,42px),10cqi);
  margin:clamp(16px,3vh,36px) 0 10px;font-weight:550;letter-spacing:.09em;text-indent:.09em
}
.prep-now { font-size:14px;font-size:min(14px,7cqi);color:#bfd1d3;letter-spacing:.12em;text-indent:.12em;line-height:24px }
#film-prep-skip {
  background:#ffd294;color:#342008;padding:0 24px;height:44px;margin-block:clamp(18px,4vh,36px);
  font-weight:650;box-shadow:inset 0 0 0 1px #fff4,0 3px 16px #09172038
}
#film-prep-skip:hover { background:#ffe1ae }
#film-prep-skip svg { width:15px;height:15px;fill:currentColor }
#film-prep-exit { color:#ccdcde;position:absolute;top:max(10px,env(safe-area-inset-top));
  right:max(14px,env(safe-area-inset-right));height:44px;padding:0 12px;font-size:13px }
#film-prep-exit:hover, nav button:hover { background:#ffffff12;color:#ffe0aa }
#film-prep button:focus-visible { outline:2px solid #ffe2ac;outline-offset:3px }
#film-prep #film-prep-skip:focus-visible { outline:1px solid #a6cbd1;outline-offset:4px }
@media(forced-colors:active) {
  #film-prep #film-prep-skip:focus-visible { outline:2px solid Highlight }
}
nav { display:grid;width:100%;grid-template-columns:repeat(6,minmax(0,1fr));border-top:1px solid #a7c6c82e;padding-top:12px;gap:6px }
nav button { color:#c3d4d6;min-height:46px;gap:7px;font-size:13px;white-space:nowrap }
nav span { font-size:11px;color:#edbd80;letter-spacing:.06em }
@media(max-width:640px){ nav{ grid-template-columns:repeat(3,minmax(0,1fr)) } }
@media(max-width:335px){ nav{ grid-template-columns:repeat(2,minmax(0,1fr)) } }
@container prep (max-width:550px){ nav{ grid-template-columns:repeat(3,minmax(0,1fr)) } }
@container prep (max-width:307px){ nav{ grid-template-columns:repeat(2,minmax(0,1fr)) } }
@media(max-height:530px){
  #film-prep{padding-top:max(60px,calc(env(safe-area-inset-top) + 50px));padding-bottom:max(10px,env(safe-area-inset-bottom))}
  #film-prep .heliostat{display:none}
  #prep-title{margin-block:0 6px;font-size:24px;font-size:min(24px,10cqi)}
  #film-prep-skip{margin:14px 0}
  nav{padding-top:6px}
}
</style>
