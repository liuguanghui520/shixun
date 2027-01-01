<script setup>
import { computed } from 'vue'
import { vehicleFor } from './vehicle.js'

const props = defineProps({drive:{type:Object,required:true}, compact:Boolean})
const {frame, car, patrol, stale, navigation, outbound} = props.drive
const circuit = computed(() => patrol.value || outbound.value)
const fleet = computed(() => frame.value?.cars || [])
const live = computed(() => !!car.value && !stale.value)
const key = id => id === 'CAR_001' ? 'west' : id === 'CAR_002' ? 'east' : 'rover'
const target = computed(() => car.value && key(car.value.vehicleId))
const places = [
  {id:'west', x:16, y:340.65, entryX:12.898512, entryY:349.279575, label:'西洗'},
  {id:'east', x:28, y:340.65, entryX:34.98, entryY:342.55, label:'东修'}
]
// North is up in both views. The second projection resolves the clustered
// vehicles at the gate without shifting markers off their actual positions.
const views = computed(() => {
  const list = fleet.value
  const radius = Math.max(314, ...list.map(p => Math.max(Math.abs(p.x),Math.abs(-p.z-80)) + 45))
  const overall = {x:0, y:80, scale:68/radius, label:circuit.value ? '巡线 · 内环' : '南门 · 双镜'}
  const p = car.value
  let detail = {x:p?.x ?? 0, y:-(p?.z ?? -27), scale:1.55, label:'本车附近'}
  if (!p || (Math.abs(p.x) < 12 && Math.abs(p.z+27) < 11))
    detail = {x:0,y:27,scale:5.25,label:'CSP 01 南门',gate:true}
  else if (Math.abs(p.x-15) < 32 && Math.abs(p.z+347) < 29)
    detail = {x:15,y:347,scale:1.97,label:'第二环路口',bay:true}
  return [overall,detail]
})
const sx = (v,x) => 74 + (x-v.x)*v.scale
const sy = (v,y) => 70 + (y-v.y)*v.scale
const markers = computed(() => live.value ? [...fleet.value.filter(p => p !== car.value),car.value] : [])
const goal = computed(() => {
  const nav = navigation.value, p = car.value
  if (!live.value || !nav?.metres) return null
  return {x:p.x+nav.dx,y:-p.z-nav.dz}
})
function heading(p) { return ((Math.round(p.yaw)%360)+360)%360 }
</script>

<template>
  <section id="drive-map" :class="{compact}" aria-label="站内小地图，北向上，箭头表示车头">
    <div class="drive-atlas">
      <svg v-for="(v,i) in views" :key="i" viewBox="0 0 148 140" role="img" :aria-label="v.label">
        <g :transform="'translate(74 70) scale('+v.scale+') translate('+(-v.x)+' '+(-v.y)+')'">
          <g class="map-road" :stroke-width="Math.max(10,3/v.scale)">
            <circle r="350"/>
            <circle r="180"/>
            <path d="M0 23V365 M-32 350H38 M13 350V342H38"/>
          </g>
          <path v-if="v.gate" class="map-yard" d="M-10 22H10V33H-10Z"/>
          <g class="map-route" :class="{patrolling:circuit}" :stroke-width="1.35/v.scale">
            <circle r="180"/>
            <path d="M0 27V180"/>
            <path v-if="outbound" d="M0 180V349"/>
          </g>
          <path v-if="!circuit" class="map-approach" d="M0 180V349"
            :stroke-width="1.6/v.scale" :stroke-dasharray="4/v.scale+' '+3/v.scale"/>
          <g v-if="!i && circuit" class="map-flow">
            <path d="M-180 -19l13 30h-26Z M19 -180l-30 13v-26Z M180 19l-13 -30h26Z"/>
            <path v-if="outbound" d="M0 247l13 30h-26Z"/>
          </g>
          <path v-else-if="!i && !circuit" class="map-go" d="M0 277l-13 -30h26Z"/>
          <g class="map-zone" :stroke-width="1/v.scale" v-if="!i || v.bay">
            <rect x="-5" y="342" width="10" height="13"/>
            <template v-for="place in places" :key="place.id">
              <circle v-if="place.id===target && !circuit" :cx="place.entryX" :cy="place.entryY" r="4" class="destination"/>
            </template>
          </g>
          <circle v-if="goal" :cx="goal.x" :cy="goal.y" :r="4/v.scale" class="map-target" :stroke-width="1.4/v.scale"/>
        </g>
        <g v-if="!i || v.bay">
          <g v-for="place in places" :key="place.id" :transform="'translate('+sx(v,place.x)+' '+sy(v,place.y)+')'">
            <rect class="map-place" :class="{selected:target===place.id}" :width="i?12:3" :height="i?9:3"
              :x="i?-6:-1.5" :y="i?-4.5:-1.5" rx="1"/>
            <text v-if="i" y="-10" text-anchor="middle">{{ place.label }}</text>
          </g>
        </g>
        <g v-if="!i" class="map-caption">
          <text x="84" :y="sy(v,27)-3">南门</text>
          <text :x="sx(v,-180)-4" :y="sy(v,0)+3" text-anchor="end">内环</text>
          <text x="87" :y="sy(v,350)+2">双镜</text>
          <text x="9" y="14">北 ↑</text>
        </g>
        <text v-if="v.gate" x="74" y="30" text-anchor="middle">CSP 01</text>
        <text v-if="v.bay" x="8" y="97">路口</text>
        <g v-for="p in markers" :key="p.vehicleId" :class="['map-car',key(p.vehicleId)]"
          :transform="'translate('+sx(v,p.x)+' '+sy(v,-p.z)+') rotate('+p.yaw+')'">
          <title>{{ vehicleFor(p.vehicleId).name }} · 车头 {{ heading(p) }}°</title>
          <circle v-if="p===car" r="7" class="map-focus"/>
          <path :transform="i ? '' : 'scale(.84)'" d="M0 -6.6L4.6 4.8 0 3 -4.6 4.8Z"/>
        </g>
        <text v-if="i" x="74" y="132" text-anchor="middle">{{ v.label }}</text>
      </svg>
    </div>
    <div class="map-key">
      <template v-if="live">
        <span v-for="p in fleet" :key="p.vehicleId" :class="[key(p.vehicleId),{current:p===car}]"
          :title="p.vehicleId+' · '+p.x.toFixed(1)+', '+p.z.toFixed(1)+' m · 车头 '+heading(p)+'°'">
          <svg viewBox="-8 -8 16 16" aria-hidden="true">
            <path :transform="'rotate('+p.yaw+')'" d="M0 -7L5 6 0 4 -5 6Z"/>
          </svg>
          {{ vehicleFor(p.vehicleId).number }} {{ key(p.vehicleId)==='west' ? '清洗' : key(p.vehicleId)==='east' ? '皮卡' : '巡检' }}<b v-if="p.patrol">巡</b>
        </span>
      </template>
      <small v-else>等待三车位置</small>
    </div>
  </section>
</template>
