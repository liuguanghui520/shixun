import assert from 'node:assert/strict'
import test from 'node:test'
import { registerHooks } from 'node:module'
import { setImmediate as wait } from 'node:timers/promises'
import { createRenderer, h, nextTick, ref } from 'vue'
import { useScene } from '../src/useScene.js'
import { useQuality } from '../src/quality.js'
import { preview } from '../src/vehicle.js'

registerHooks({
  resolve(specifier, context, next) {
    if (specifier==='./studio.js' && context.parentURL.endsWith('/src/useScene.js'))
      return { shortCircuit:true, url:new URL('./studio.stub.js',import.meta.url).href }
    return next(specifier,context)
  }
})

const urls = { loaderUrl:'/G/rev.loader.js?v=seven', codeUrl:'/G/custom.wasm',
  frameworkUrl:'/G/framework.js', dataUrl:'/G/content.data', streamingAssetsUrl:'/G/streaming' }

const playerRenderer=createRenderer({
  createElement:()=>({}), insert(){}, remove(){}, patchProp(){}, setElementText(){},
  parentNode:()=>null, nextSibling:()=>null
})
async function flush() {
  await nextTick()
  await wait()
  await nextTick()
}

function setup(t, search='', options={}) {
  const host={value:{replaceChildren(canvas){canvas.isConnected=true; canvas.parentElement=this; this.canvas=canvas}}}
  const state=ref({...preview('CAR_002'),seq:19,speed:0})
  const events=new EventTarget()
  const trace=[], launches=[], downloads=[], requests=[], streams=[]
  const dispatch=(name,detail)=>events.dispatchEvent(new CustomEvent(name,{detail}))
  events.location={origin:'http://127.0.0.1:5204',search}
  if (options.prep) Object.assign(events, options.prep.clock)
  events.isSecureContext=true
  events.devicePixelRatio=1
  events.matchMedia=()=>({matches:false})
  events.scrollTo=()=>{}
  if (options.adapter || options.adapterRead) events.fetch=async (path,init)=>{
    assert.equal(path,'/api/adapter')
    if (options.adapterRead) return options.adapterRead(init)
    if (options.adapterGate) await options.adapterGate
    if (options.adapterError) throw new Error('Adapter unavailable')
    return {ok:true,status:200,json:async()=>({mode:options.adapter,
      replay:options.adapter==='replay' ? {active:true} : null,
      ingestAuth:options.adapter==='ingest' ? 'loopback-token' : 'disabled'})}
  }
  events.three={started:0,disposed:0,fail:options.failThree}
  if(options.sse) events.EventSource=class {
    constructor(url) { this.url=url; streams.push(this) }
    close() { this.closed=true }
    push(data) { this.onmessage({data:JSON.stringify(data)}) }
  }
  events.createTuanjieInstance=()=>assert.fail('reused stale global')
  const stubDocument={
    getElementById:()=>null,
    body:{appendChild(){}},
    createElement(type) {
      const el=Object.assign(new EventTarget(),{
        clientWidth:820,clientHeight:580,dataset:{},setAttribute(){},
        remove(){this.isConnected=false},
        getContext(){throw new Error('Must not probe the main canvas')},
        click(){downloads.push(this.download)}
      })
      if (type==='canvas')trace.push('canvas')
      return el
    },
    head:{appendChild(script){
      const gpu=script.src===urls.loaderUrl
      const kind=gpu?'webgpu':'webgl'
      trace.push('loader:'+kind)
      queueMicrotask(()=>{
        if (options.failScript===kind) return script.onerror?.()
        if (options.noFactory===kind) return script.onload?.()
        const factory=async(canvas,config,progress)=>{
          trace.push('create:'+kind)
          const calls=[], sizes=[]
          const emit=(name,detail={})=>dispatch(name,gpu?{...detail,canvasId:canvas.id}:detail)
          const player={
            Module:{setCanvasSize(w,h){sizes.push([w,h]);canvas.width=w;canvas.height=h}},
            SendMessage(object,method,payload) {
              calls.push([object,method,payload])
              if (method==='SetStation' && JSON.parse(payload).view==='film' && options.firstFilm)
                emit('car-cinema', options.firstFilm)
              if(method==='SetPresentation' && !options.silent)
                emit('car-presentation',{active:payload==='1'})
            },
            async Quit() {
              trace.push('quit:'+kind)
              if(options.quitGate)await options.quitGate.promise
              trace.push('stopped:'+kind)
            }
          }
          launches.push({canvas,kind,config,calls,emit,sizes,player})
          progress(.65)
          if(options.failCreate===kind) throw new Error('unavailable')
          if(!options.delayReady)emit('car-ready')
          if(options.startGate)await options.startGate.promise
          return player
        }
        events[options.unityGlobal===kind?'createUnityInstance':'createTuanjieInstance']=factory
        script.onload?.()
      })
    }}
  }
  if (options.prep) {
    for (const k of ['addEventListener','removeEventListener','dispatchEvent'])
      stubDocument[k]=options.prep.doc[k].bind(options.prep.doc)
  }
  const globals={
    window:events,document:stubDocument,location:events.location,
    ...(options.sse ? {EventSource:events.EventSource} : {}),
    navigator:{gpu:options.noGPU?undefined:{requestAdapter:async()=>({})},hardwareConcurrency:12},
    ResizeObserver:class{ observe(){} disconnect(){} },
    fetch:async (path,init)=>{
      if(options.ui && path.startsWith('/api/')){
        trace.push((init?.method||'GET')+' '+path)
        if (options.offline || options.disconnect?.value) throw new Error('Local preview')
        if (options.sse) {
          if (init?.body) {
            const payload=JSON.parse(init.body)
            requests.push(payload)
            state.value={...state.value,[payload.field]:payload.value,seq:state.value.seq+1}
          } else {
            const id=new URL(path,events.location.origin).searchParams.get('vehicleId')
            if (options.defer?.[id]) await options.defer[id]
            state.value={...preview(id),seq:1,...options.vehicles?.[id]}
          }
        }
        return {ok:true,json:async()=>({...state.value,source:options.source || 'sim',online:true})}
      }
      assert.equal(path,options.manifest || '/pv/manifest.json')
      trace.push('manifest')
      return { ok:!options.missing,status:options.missing?404:200,
        json:async()=>({buildId:'seven',api:'WebGPU',...urls}) }
    }
  }
  const old={}
  for(const [key,value] of Object.entries(globals)){
    old[key]=Object.getOwnPropertyDescriptor(globalThis,key)
    Object.defineProperty(globalThis,key,{value,configurable:true})
  }
  let scene,quality
  const app=options.ui?.app || playerRenderer.createApp({
    setup(){
      quality=useQuality()
      scene=useScene(host,state,quality,()=>{})
      return ()=>h('div')
    }
  })
  app.mount(options.ui?.root || {})
  t.after(async()=>{
    app.unmount()
    await flush()
    for(const [key,descriptor] of Object.entries(old)){
      if(descriptor)Object.defineProperty(globalThis,key,descriptor)
      else delete globalThis[key]
    }
  })
  return {scene,quality,state,host,trace,launches,dispatch,events,downloads,requests,streams}
}

test('G loader honours URLs and gates startup on instance + tagged ready; apply quality before latest car',async t=>{
  const {scene,launches,quality,state,dispatch}=setup(t,'',{delayReady:true})
  await flush()
  const {config,canvas,calls,emit,sizes}=launches[0]
  assert.equal(config.matchWebGLToCanvasSize,false)
  for (const [key,val] of Object.entries(urls))if(key!=='loaderUrl')assert.equal(config[key],val)
  assert.equal(scene.buildId.value,'seven')
  dispatch('car-ready')
  dispatch('car-ready',{canvasId:'past'})
  assert.equal(scene.mode.value,'loading')
  state.value={...state.value,speed:64,seq:20}
  await flush()
  assert.equal(calls.length,0)
  emit('car-ready')
  assert.equal(scene.mode.value,'unity')
  assert.equal(scene.api.value,'')
  assert.deepEqual(calls.map(c=>c.slice(0,2)),[['CarBridge','ApplyQuality'],['CarBridge','ApplyState'],['CarBridge','SetRS'],['CarBridge','SetField'],['CarBridge','SetStation'],['CarBridge','SetHelios']])
  assert.equal(JSON.parse(calls[1][2]).speed,64)
  assert.deepEqual(JSON.parse(calls[3][2]),{field:true,tour:false,aerial:false})
  assert.deepEqual(sizes.at(-1),[1230,870])
  emit('car-ready')
  assert.equal(calls.length,6)
  dispatch('car-metrics',{api:'WebGL 2',fps:9})
  assert.equal(scene.api.value,'')
  emit('car-metrics',{api:'WebGPU',fps:57.2,width:1230,height:870,bufferWidth:1228,bufferHeight:868})
  assert.equal(scene.api.value,'WebGPU')
  assert.deepEqual(JSON.parse(calls[2][2]),review())
  assert.equal(scene.fps.value,57)
  assert.equal(quality.pixels.value.width,1228)
  assert.equal(quality.pixels.value.screenSize,'1230 × 870')
  quality.preset(2)
  await flush()
  assert.deepEqual([canvas.width,canvas.height],[1640,1160])
  assert.equal(calls.at(-1)[1],'ApplyQuality')
  const applied=JSON.parse(calls.at(-1)[2])
  dispatch('car-quality',{...applied,canvasId:'old'})
  assert.equal(quality.status.value,'sent')
  emit('car-quality',applied)
  assert.equal(quality.status.value,'confirmed')
  assert.equal(calls.length,7)
})

test('force GPU mode never silently downgrades when the browser or device fails',async t=>{
  const options={noGPU:true}
  const {scene,trace,events,launches}=setup(t,'?renderer=webgpu',options)
  await flush()
  assert.equal(scene.mode.value,'error')
  assert.match(scene.reason.value,/浏览器未提供 WebGPU/)
  assert(!trace.includes('loader:webgl'))
  navigator.gpu={requestAdapter:async()=>({})}
  await scene.start()
  await flush()
  launches[0].emit('car-metrics',{api:'WebGL 2'})
  await flush()
  assert.equal(scene.mode.value,'error')
  assert.match(scene.reason.value,/实际报告 WebGL 2/)
  assert.equal(events.three.started,0)
  await scene.start()
  await flush()
  launches[1].emit('car-device-lost')
  await flush()
  assert.equal(scene.mode.value,'error')
  assert.equal(launches.length,2)
  assert(!trace.includes('loader:webgl'))
})

test('lost GPU waits for Quit before a fresh legacy loader; stale events cannot touch new canvas',async t=>{
  const quitGate=Promise.withResolvers()
  const {scene,trace,launches,dispatch,host}=setup(t,'',{quitGate,unityGlobal:'webgl'})
  await flush()
  const first=launches[0]
  first.emit('car-metrics',{api:'WebGPU',fps:56})
  dispatch('car-device-lost',{canvasId:'another-canvas'})
  assert.equal(scene.target.value,'webgpu')
  first.emit('car-device-lost')
  await flush()
  assert(trace.includes('quit:webgpu'))
  assert(!trace.includes('loader:webgl'))
  quitGate.resolve()
  await flush()
  const old=launches[1]
  assert.equal(old.kind,'webgl')
  assert.notEqual(old.canvas.id,first.canvas.id)
  assert.equal(host.value.canvas,old.canvas)
  assert.equal(first.canvas.isConnected,false)
  assert.equal(old.config.codeUrl,'/unity/Build/webgl.wasm')
  assert(trace.indexOf('stopped:webgpu')<trace.indexOf('loader:webgl'))
  assert.equal(scene.api.value,'')
  first.emit('car-metrics',{api:'WebGPU',fps:999})
  first.emit('car-device-lost')
  assert.equal(scene.mode.value,'unity')
  assert.equal(scene.fps.value,null)
  old.emit('car-metrics',{api:'WebGL 2',fps:45})
  assert.equal(scene.api.value,'WebGL 2')
  assert.match(scene.reason.value,/图形设备已断开/)
  await scene.start('webgpu')
  await flush()
  assert.deepEqual(launches.map(l=>l.kind),['webgpu','webgl','webgpu'])
  assert.equal(scene.reason.value,'')
})

test('superseded pending startup retires before the last selection wins',async t=>{
  const startGate=Promise.withResolvers()
  const {scene,trace,launches,events}=setup(t,'',{startGate})
  await flush()
  const first=scene.start('webgl')
  const second=scene.start('three')
  await flush()
  assert.equal(events.three.started,0)
  startGate.resolve()
  await Promise.all([first,second])
  assert.equal(scene.mode.value,'three')
  assert.equal(events.three.started,1)
  assert(!trace.includes('loader:webgl'))
  assert(trace.includes('stopped:webgpu'))
  assert.equal(launches[0].calls.length,0)
})

test('manifest and loader failure fall through to Three.js; loss still leaves telemetry independent', async t=>{
  const {scene,trace,state,events,host}=setup(t,'',{missing:true,failScript:'webgl'})
  await flush()
  assert.equal(scene.mode.value,'three')
  assert(trace.includes('manifest'))
  assert(!trace.includes('loader:webgpu'))
  assert.match(scene.reason.value,/404/)
  assert.match(scene.reason.value,/WebGL 2/)
  state.value={...state.value,speed:72}
  await nextTick()
  assert.equal(events.three.state.speed,72)
  host.value.canvas.dispatchEvent(new Event('webglcontextlost',{cancelable:true}))
  await flush()
  assert.equal(scene.mode.value,'error')
  assert.equal(events.three.disposed,1)
  assert.equal(scene.api.value,'')
  assert.equal(state.value.speed,72)
})

test('legacy URL ignores missing GPU, refuses a stale factory and reports terminal Three.js failures',async t=>{
  const {scene,trace,events}=setup(t,'?renderer=webgl',{noFactory:'webgl',failThree:true})
  await flush()
  assert(!trace.includes('manifest'))
  assert.match(scene.reason.value,/没有导出新的引擎入口/)
  assert.equal(events.three.started,1)
  assert.equal(scene.mode.value,'error')
  assert.match(scene.reason.value,/Three.js/)
})

test('direct Three.js skips loaders and manifest',async t=>{
  const {scene,trace}=setup(t,'?renderer=three')
  await flush()
  assert.equal(scene.mode.value,'three')
  assert.deepEqual(trace,['canvas'])
})

const review = (vehicleId='CAR_002', overrides={}) => ({
  vehicleId, wing:false, steer:0, camera:'normal', rearLeft:false, rearRight:false,
  tail:false, brush:false, arm:0, pan:0, tilt:0, ...overrides
})
const lastField = player => JSON.parse(player.calls.filter(c=>c[1]==='SetField').at(-1)[2])
const lastRS = player => JSON.parse(player.calls.filter(c=>c[1]==='SetRS').at(-1)[2])

test('PV console starts on pickup in field tour; review controls are local and independent',async t=>{
  const {createConsole}=await import('./vue-host.js')
  const ui=await createConsole()
  const {byId,find,text}=ui
  const {trace,launches}=setup(t,'?tour=1',{ui})
  const click=async id=>{byId(id).props.onClick({});await flush()}
  const steer=async value=>{byId('rs-steer').props.onInput({target:{value}});await flush()}
  await flush()
  const p=launches[0]
  assert.equal(text(find(el=>el.tag==='h1')),'塔式熔盐光热电站')
  assert.equal(text(find(el=>el.props.class==='paint')),'02 · 双排皮卡')
  assert.equal(JSON.parse(p.calls[1][2]).vehicleId,'CAR_002')
  assert.deepEqual(lastField(p),{field:true,tour:true,aerial:false})
  assert.equal(text(byId('display-speed')),'36')
  assert(!byId('rs-toggle'))
  p.emit('car-metrics',{api:'WebGPU',fps:51})
  await flush()
  assert(!byId('rs-panel'))
  await click('rs-toggle')
  assert(!byId('rs-wing'))
  await steer('-15')
  await click('rs-cockpit')
  assert.deepEqual(lastRS(p),review('CAR_002',{steer:-15,camera:'cockpit'}))
  assert.equal(byId('view-orbit').props['aria-pressed'],false)
  await steer('29')
  assert.deepEqual(lastRS(p),review('CAR_002',{steer:22,camera:'cockpit'}))
  await click('rs-rear3')
  await click('rs-toggle')
  assert(!byId('rs-steer'))
  assert.deepEqual(lastRS(p),review('CAR_002',{steer:22,camera:'rear3'}))
  await click('view-orbit')
  assert.deepEqual(lastRS(p),review('CAR_002',{steer:22,camera:'normal'}))
  await click('rs-toggle')
  await click('rs-top')
  assert.equal(lastRS(p).camera,'top')
  await click('field-aerial')
  assert.equal(lastRS(p).camera,'normal')
  assert.equal(lastField(p).aerial,true)
  await click('rs-cockpit')
  assert.deepEqual(lastField(p),{field:true,tour:true,aerial:false})
  await click('rs-center')
  assert.equal(text(byId('rs-angle')),'随路线')
  assert.deepEqual(lastRS(p),review('CAR_002',{steer:0,camera:'cockpit'}))
  await click('rs-normal')
  assert.deepEqual(lastRS(p),review('CAR_002',{steer:0,camera:'normal'}))
  assert.equal(byId('view-orbit').props['aria-pressed'],true)
  assert.deepEqual(trace.filter(m=>m.includes('/api/')),['GET /api/state?vehicleId=CAR_002'])
  p.emit('car-device-lost')
  await flush()
  assert(!byId('rs-toggle'))
  assert(!byId('rs-panel'))
  assert(!launches[1].calls.some(c=>c[1]==='SetRS'))
})

test('all four ordinary views restore normal; model switches renew SSE and reject old events',async t=>{
  const {createConsole}=await import('./vue-host.js')
  const ui=await createConsole()
  const {byId,find,text}=ui
  const {launches,requests,streams}=setup(t,'?scene=studio',{ui,sse:true})
  await flush()
  const p=launches[0]
  p.emit('car-metrics',{api:'WebGPU'})
  await flush()
  const click=async id=>{ byId(id).props.onClick({});await flush() }
  assert.equal(lastField(p).field,false)
  await click('rs-toggle')
  byId('rs-steer').props.onInput({target:{value:'11'}})
  await flush()
  for (const [i,id] of ['rear','side','front','orbit'].entries()) {
    await click('rs-top')
    await click('view-'+id)
    assert.equal(requests.length,i+1)
    assert.deepEqual(requests.at(-1),{vehicleId:'CAR_002',field:'view',value:id})
    assert.deepEqual(lastRS(p),review('CAR_002',{steer:11,camera:'normal'}))
    assert.equal(byId('view-'+id).props['aria-pressed'],true)
  }
  assert.equal(streams[0].url,'/api/events?vehicleId=CAR_002')
  for(const [id,paint] of [['CAR_001','10 · 镜面清洗车'],['CAR_003','07 · 无人巡检车'],['CAR_002','02 · 双排皮卡']]){
    const old=streams.at(-1)
    find(el=>el.props['aria-label']==='选择车辆').props.onClick({})
    await flush()
    find(el=>el.props['data-vehicle']===id).props.onClick({})
    await flush()
    assert(old.closed)
    assert.equal(streams.at(-1).url,'/api/events?vehicleId='+id)
    assert.equal(text(find(el=>el.props.class==='paint')),paint)
    streams.at(-1).push({...preview(id),online:true,source:'sim',seq:2,speed:42})
    old.push({...preview(id),online:true,source:'sim',seq:44,speed:88})
    await flush()
    assert.equal(text(byId('display-speed')),'42')
  }
  assert.equal(requests.length,4)
})

// Use the compiled PV template, a simulated player and explicit API stubs. No
// browser, network or GPU is required. Invoke disabled handlers too, to verify
// that the bridge, not just the markup, enforces the parked interlocks.
const entry = '?renderer=webgpu&scene=field&tour=1&quality=cinema'
const legacyWashPV = (values={}) => ({
  vehicleId:'CAR_001',model:'Cleaner10',rearLeft:false,rearRight:false,tail:false,brush:false,
  speed:0,arm:0,pan:0,tilt:0,wheelAngle:0,doorAngle:0,tailAngle:0,brushAngle:0,brushX:.5379983,
  panAngle:0,tiltAngle:0,...values
})
const washPV = (frameCount,armActual=0,values={}) => legacyWashPV({frameCount,armActual,...values})
async function fleet(t, search=entry, options={}) {
  const {createConsole}=await import('./vue-host.js')
  const ui=await createConsole()
  const ctx=setup(t,search,{ui,sse:true,...options})
  await flush()
  const player=ctx.launches[0]
  player?.emit('car-metrics',{api:'WebGPU',fps:53})
  if (options.prep?.baseline) player.emit('car-cinema-render',options.prep.baseline)
  await flush()
  const click=async id=>{ ui.byId(id).props.onClick({}); await flush() }
  const input=async (id,value,event='onInput')=>{
    await ui.byId(id).props[event]({target:{value:String(value)}})
    await flush()
  }
  const flip=id=>click('vehicle-'+id)
  return {...ctx, ...ui, player, click, input, flip}
}

test('PV production link selects cinema and switches cars with authentic snapshots, clean SetRS and model-specific tour speed',async t=>{
  const {player:p,byId,text,click,flip,input,requests,streams}=await fleet(t)
  assert.equal(JSON.parse(p.calls[0][2]).tier,3)
  assert.equal(text(byId('display-speed')),'36')
  assert.equal(byId('vehicle-CAR_002').props['aria-pressed'],true)
  await click('rs-toggle')
  await input('rs-steer',19)
  await click('rs-rear3')
  for (const [id,speed] of [['CAR_001',8],['CAR_003',6],['CAR_002',36]]) {
    const old=streams.at(-1)
    const count=p.calls.length
    await flip(id)
    assert.equal(old.closed,true)
    assert.equal(streams.at(-1).url,'/api/events?vehicleId='+id)
    assert.deepEqual(p.calls.slice(count).map(c=>c[1]),['ApplyState','SetRS','SetField','SetStation','SetHelios'])
    const snapshot=JSON.parse(p.calls[count][2])
    assert.equal(snapshot.vehicleId,id)
    assert.equal(snapshot.source,'sim')
    assert.equal(snapshot.online,true)
    assert.equal(snapshot.speed,0)
    for (const k of ['tour','wing','steer','camera','pan','tilt','brush','arm','rearLeft','rearRight','tail'])
      assert(!(k in snapshot))
    assert.deepEqual(lastRS(p),review(id))
    assert.deepEqual(lastField(p),{field:true,tour:true,aerial:false})
    assert.equal(text(byId('display-speed')),String(speed))
    assert.equal(byId('vehicle-'+id).props['aria-pressed'],true)
    if (id==='CAR_001') {
      await input('rs-steer',50)
      assert.equal(lastRS(p).steer,18)
    }
    if (id==='CAR_003') {
      await click('camera')
      await input('pan',61)
    }
  }
  assert.deepEqual(requests,[])
})

test('pickup keeps rear doors and tail local, locks movement while open, and only front doors issue HTTP',async t=>{
  const {player:p,byId,click,input,requests,flip}=await fleet(t)
  for (const key of ['leftDoor','rightDoor','rearLeft','rearRight','tail']) {
    assert(byId(key).props.disabled)
    await click(key)
  }
  assert.deepEqual(lastRS(p),review())
  assert.deepEqual(requests,[])
  await click('halt')
  for (const key of ['rearLeft','rearRight','tail']) await click(key)
  assert.deepEqual(lastRS(p),review('CAR_002',{rearLeft:true,rearRight:true,tail:true}))
  assert(byId('speed').props.disabled)
  assert(byId('field-tour').props.disabled)
  await click('field-tour')
  await input('speed',55,'onChange')
  assert.equal(lastField(p).tour,false)
  assert.deepEqual(requests,[])
  await click('stow')
  assert.deepEqual(lastRS(p),review())
  for (const key of ['leftDoor','rightDoor']) {
    await click(key)
    assert(byId('field-tour').props.disabled)
    assert(byId('speed').props.disabled)
    await click(key)
  }
  assert.deepEqual(requests,['leftDoor','rightDoor'].flatMap(field=>
    [true,false].map(value=>({vehicleId:'CAR_002',field,value}))))
  await click('rearLeft')
  await flip('CAR_001')
  await flip('CAR_002')
  assert.deepEqual(lastRS(p),review())
  assert(!lastField(p).tour)
})

test('cleaner interlocks enforce full deployment, clear brush below .99 and stow on positive SSE speed',async t=>{
  const {player:p,byId,text,input,click,requests,streams}=await fleet(t,entry+'&vehicleId=CAR_001')
  p.emit('car-pv',legacyWashPV())
  assert.equal(text(byId('display-speed')),'8')
  assert(!byId('tail') && !byId('rearLeft') && !byId('pan'))
  assert(byId('leftDoor') && byId('rightDoor'))
  assert(byId('arm').props.disabled && byId('brush').props.disabled)
  await click('arm-toggle')
  await input('arm',.45)
  assert.deepEqual(lastRS(p),review('CAR_001'))
  await click('field-tour')
  await click('station-work')
  await input('arm',.43)
  assert.equal(lastRS(p).arm,.43)
  assert(byId('speed').props.disabled && byId('field-tour').props.disabled)
  assert(byId('brush').props.disabled)
  assert.match(text(byId('equipment')),/完全展开/)
  await click('brush')
  assert(!lastRS(p).brush)
  await click('arm-full')
  assert.equal(lastRS(p).arm,1)
  await click('brush')
  assert(lastRS(p).brush)
  await input('arm',.99)
  assert(lastRS(p).brush)
  await input('arm',.98)
  assert(!lastRS(p).brush)
  assert(byId('brush').props.disabled)
  await input('arm',.99)
  assert(!lastRS(p).brush)
  assert(!byId('brush').props.disabled)
  await click('brush')
  await click('arm-toggle')
  assert.deepEqual(lastRS(p),review('CAR_001'))
  assert(!byId('speed').props.disabled && !byId('field-tour').props.disabled)
  await click('arm-toggle')
  await click('brush')
  assert.deepEqual(lastRS(p),review('CAR_001',{arm:1,brush:true}))
  streams[0].push({...preview('CAR_001'),source:'sim',online:true,seq:5,speed:9})
  await flush()
  assert.deepEqual(p.calls.slice(-3).map(c=>c[1]),['SetRS','ApplyState','SetStation'])
  assert.equal(stationCalls(p).at(-1).view,'normal')
  assert.deepEqual(lastRS(p),review('CAR_001'))
  assert.equal(text(byId('display-speed')),'9')
  assert(byId('arm-toggle').props.disabled && byId('brush').props.disabled)
  assert.deepEqual(requests,[])
})

test('observer hides steering and all doors, operates the clamped gimbal in motion and restores follow view',async t=>{
  const {player:p,byId,text,input,click,requests,streams}=await fleet(t,entry+'&vehicleId=CAR_003')
  await click('rs-toggle')
  for (const id of ['rs-steer','rs-center','leftDoor','rightDoor','tail','rearLeft','rearRight','arm','brush'])
    assert(!byId(id))
  assert.equal(text(byId('rs-cockpit')),'相机')
  await click('field-aerial')
  await click('camera')
  assert(!lastField(p).aerial)
  assert(lastField(p).tour)
  await input('pan',-215)
  await input('tilt',95)
  assert.deepEqual(lastRS(p),review('CAR_003',{camera:'cockpit',pan:-180,tilt:60}))
  streams[0].push({...preview('CAR_003'),seq:8,online:true,source:'sim',speed:4})
  await flush()
  assert(!lastField(p).tour)
  await input('pan',243)
  await input('tilt',-85)
  assert.deepEqual(lastRS(p),review('CAR_003',{camera:'cockpit',pan:180,tilt:-45}))
  await click('gimbal-reset')
  assert.deepEqual(lastRS(p),review('CAR_003',{camera:'cockpit'}))
  await click('field-follow')
  assert.deepEqual(lastRS(p),review('CAR_003'))
  assert.deepEqual(requests,[])
})

test('speed is explicit, an ineligible new car cancels a previous tour, and simulation controls still work',async t=>{
  const {player:p,byId,input,click,requests,flip}=await fleet(t,entry,{vehicles:{CAR_001:{leftDoor:true}}})
  await flip('CAR_001')
  assert.equal(lastField(p).tour,false)
  assert(byId('field-tour').props.disabled)
  await click('leftDoor')
  assert(!lastField(p).tour)
  await click('field-tour')
  assert(lastField(p).tour)
  await input('speed',13)
  assert(!lastField(p).tour)
  assert.equal(requests.length,1)
  await input('speed',13,'onChange')
  assert(byId('arm').props.disabled)
  assert(byId('leftDoor').props.disabled)
  await click('headlight')
  await click('halt')
  assert(byId('arm').props.disabled)
  await click('station-work')
  assert(!byId('arm').props.disabled)
  await click('engine')
  assert(byId('speed').props.disabled)
  assert(byId('field-tour').props.disabled)
  assert.deepEqual(requests.map(r=>[r.vehicleId,r.field,r.value]),[
    ['CAR_001','leftDoor',false],['CAR_001','speed',13],['CAR_001','headlight',false],
    ['CAR_001','speed',0],['CAR_001','engine',false]
  ])
})

test('a superseded slow GET never publishes a temporary vehicle or reactivates old local state',async t=>{
  const gate=Promise.withResolvers()
  const {player:p,flip,streams,requests}=await fleet(t,entry,{defer:{CAR_001:gate.promise}})
  const count=p.calls.length
  await flip('CAR_001')
  assert.equal(p.calls.length,count)
  await flip('CAR_003')
  gate.resolve()
  await flush()
  assert.deepEqual(p.calls.slice(count).map(c=>c[1]),['ApplyState','SetRS','SetField','SetStation','SetHelios'])
  assert.deepEqual(lastRS(p),review('CAR_003'))
  assert(lastField(p).tour)
  assert.equal(streams.length,2)
  assert.deepEqual(requests,[])
})

test('forced entry reports manifest failure without fake car, instrument controls stay available',async t=>{
  const {byId,text,root,trace,events,requests,click}=await fleet(t,entry,{missing:true})
  assert.match(text(root),/WebGPU 强制测试失败/)
  assert.match(text(root),/404/)
  assert(!byId('rs-toggle') && !byId('equipment'))
  assert(!trace.some(m=>m.startsWith('loader:')))
  assert.equal(events.three.started,0)
  await click('headlight')
  assert.deepEqual(requests,[{vehicleId:'CAR_002',field:'headlight',value:false}])
})

for (const id of ['CAR_002','CAR_001','CAR_003']) {
  test('autumn CG replay from the quality panel stays local for '+id,async t=>{
    const {player,requests,byId,find,streams}=await fleet(t,
      '?renderer=webgpu&scene=autumn&tour=1&intro=0&vehicleId='+id,{adapter:'sim'})
    assert.deepEqual(lastField(player),{field:true,tour:true,aerial:false,autumn:true})
    const quality=()=>find(el=>el.props['aria-label']==='画质')
    quality().props.onClick()
    await flush()
    assert.equal(byId('intro-replay').props.disabled,false)
    byId('intro-replay').props.onClick({stopPropagation(){}})
    await flush()
    assert.deepEqual(player.calls.at(-1),['CarBridge','Awakening','play'])
    player.emit('car-awake',{active:false,time:11.2})
    await flush()
    quality().props.onClick()
    streams[0].push({...preview(id),source:'sim',online:true,seq:2,speed:9})
    await flush()
    assert.equal(byId('intro-replay').props.disabled,true)
    assert.deepEqual(requests,[])
  })
}

test('external adapter cannot run an autumn tour or opening',async t=>{
  const {player,byId,find,requests}=await fleet(t,
    '?renderer=webgpu&scene=autumn&tour=1&intro=1&vehicleId=CAR_001',{adapter:'device'})
  assert.equal(lastField(player).tour,false)
  assert(!lastField(player).intro)
  find(el=>el.props['aria-label']==='画质').props.onClick()
  await flush()
  assert.equal(byId('intro-replay').props.disabled,true)
  assert.deepEqual(requests,[])
})

test('early GPU metrics wait for ready, invalid RS data and stale instances are ignored',async t=>{
  const {scene,launches}=setup(t,'?tour=0',{delayReady:true})
  await flush()
  const p=launches[0]
  p.emit('car-metrics',{api:'WebGPU'})
  assert(!scene.rs.enabled.value)
  p.emit('car-ready')
  p.emit('car-metrics',{api:'WebGPU'})
  assert.deepEqual(p.calls.map(c=>c[1]),['ApplyQuality','ApplyState','SetRS','SetField','SetStation','SetHelios'])
  assert.deepEqual(lastField(p),{field:true,tour:false,aerial:false})
  scene.rs.steer(NaN)
  scene.rs.camera('constructor')
  assert.equal(p.calls.length,6)
  scene.rs.steer(-25)
  assert.equal(lastRS(p).steer,-22)
  await scene.start('three')
  p.emit('car-metrics',{api:'WebGPU'})
  scene.rs.toggleDoor('tail')
  assert.equal(p.calls.length,7)
  assert(!scene.rs.enabled.value)
  assert.deepEqual(scene.rs.settings.value,review('CAR_002',{steer:0,camera:'normal'}))
})

test('a late first snapshot keeps initial tour but a live speed change stops it',async t=>{
  const {scene,launches,state}=setup(t,'?renderer=webgpu&tour=1',{delayReady:true})
  state.value=preview('CAR_002')
  await flush()
  const p=launches[0]
  p.emit('car-ready')
  state.value={...state.value,source:'sim',speed:0,seq:1,online:true}
  await flush()
  assert.deepEqual(p.calls.slice(-2).map(c=>c[1]),['ApplyState','SetField'])
  assert.equal(lastField(p).tour,true)
  state.value={...state.value,speed:60,seq:2}
  await flush()
  assert.equal(scene.field.displaySpeed.value,60)
  assert.equal(lastField(p).tour,false)
})

test('moving, offline or externally sourced autumn telemetry always takes priority over the local tour',async t=>{
  const {scene,launches,state,requests}=setup(t,'?scene=autumn&tour=1&renderer=webgpu',{delayReady:true})
  state.value={...preview('CAR_002'),source:'sim',seq:1,online:true}
  await flush()
  const p=launches[0]
  p.emit('car-ready')
  await flush()
  assert.equal(lastField(p).tour,true)
  for (const patch of [{speed:45},{online:false},{source:'replay'},{source:'device'}]) {
    state.value={...state.value,seq:state.value.seq+1,...patch}
    await flush()
    assert.equal(scene.field.canTour.value,false)
    scene.field.toggleTour()
    assert.equal(lastField(p).tour,false)
    assert.equal(scene.field.displaySpeed.value,state.value.speed)
    state.value={...state.value,source:'sim',speed:0,online:true,seq:state.value.seq+1}
    await flush()
    scene.field.toggleTour()
    assert.equal(lastField(p).tour,true)
  }
  assert.equal(requests.length,0)
})

test('autumn loads its own player and preserves the local scene across camera and studio changes',async t=>{
  const {scene,launches,requests}=setup(t,'?scene=autumn&tour=1&renderer=webgpu',
      {manifest:'/pv/manifest.json'})
  await flush()
  const p=launches[0], f=scene.field
  assert.deepEqual(lastField(p),{field:true,tour:true,aerial:false,autumn:true})
  f.setAerial(true)
  assert.deepEqual(lastField(p),{field:true,tour:true,aerial:true,autumn:true})
  f.select(false)
  assert.deepEqual(lastField(p),{field:false,tour:false,aerial:false,autumn:true})
  f.select(true)
  assert.deepEqual(lastField(p),{field:true,tour:false,aerial:false,autumn:true})
  assert.equal(requests.length,0)
})

test('direct field tour keeps ApplyState authentic, shows 36 locally, and never commands the car',async t=>{
  const {scene,launches,state,trace}=setup(t,'?scene=field&tour=1&renderer=webgpu')
  await flush()
  const p=launches[0], f=scene.field
  assert.deepEqual(p.calls.map(c=>c[1]),['ApplyQuality','ApplyState','SetRS','SetField','SetStation','SetHelios'])
  assert.equal(JSON.parse(p.calls[1][2]).speed,0)
  assert.deepEqual(lastField(p),{field:true,tour:true,aerial:false})
  assert.equal(f.displaySpeed.value,36)
  const previous={...state.value}
  f.setAerial(true)
  assert.deepEqual(lastField(p),{field:true,tour:true,aerial:true})
  f.toggleTour()
  assert.equal(f.displaySpeed.value,0)
  f.setAerial(false)
  assert.deepEqual(lastField(p),{field:true,tour:false,aerial:false})
  f.toggleTour()
  f.select(false)
  assert.deepEqual(lastField(p),{field:false,tour:false,aerial:false})
  assert.equal(f.displaySpeed.value,0)
  assert.deepEqual(state.value,previous)
  assert(p.calls.slice(3).every(([object,method])=>object==='CarBridge' && ['SetField','SetStation','SetHelios'].includes(method)))
  assert.equal(trace.filter(s=>s==='manifest').length,1)
})

test('speed, doors and power interrupt tour after ApplyState; unrelated events keep the tour',async t=>{
  const {scene,launches,state}=setup(t,'?scene=field&tour=0')
  await flush()
  const p=launches[0], f=scene.field
  const update=async patch=>{
    state.value={...state.value,...patch,seq:state.value.seq+1}
    await flush()
  }
  assert.deepEqual(lastField(p),{field:true,tour:false,aerial:false})
  f.setAerial(true)
  f.toggleTour()
  await update({battery:78,night:true,headlight:false,view:'rear'})
  assert.equal(f.displaySpeed.value,36)
  assert.deepEqual(p.calls.slice(-2).map(c=>c[1]),['ApplyState','SetHelios'])
  for(const patch of [{speed:27},{leftDoor:true},{rightDoor:true},{engine:false}]){
    if(!f.settings.value.tour) f.toggleTour()
    assert(f.settings.value.tour)
    await update(patch)
    assert.deepEqual(p.calls.slice(-2).map(c=>c[1]),['ApplyState','SetField'])
    assert.deepEqual(lastField(p),{field:true,tour:false,aerial:true})
    assert.equal(f.displaySpeed.value,state.value.speed)
    if(!f.canTour.value){
      f.toggleTour()
      assert.equal(f.settings.value.tour,false)
      await update({leftDoor:false,rightDoor:false,engine:true,speed:0})
      assert.equal(f.settings.value.tour,false)
    }
  }
})

test('tour is WebGPU only and is cleared on fallback, with no replay on returning',async t=>{
  const {scene,launches}=setup(t,'?scene=field&tour=1')
  await flush()
  const f=scene.field
  assert(f.settings.value.tour)
  launches[0].emit('car-device-lost')
  await flush()
  assert.equal(launches[1].kind,'webgl')
  assert(!f.enabled.value)
  f.select(true)
  f.toggleTour()
  assert(!f.settings.value.field)
  assert(!launches[1].calls.some(c=>c[1]==='SetField'))
  await scene.start('three')
  assert(!f.enabled.value)
  await scene.start('webgpu')
  assert.deepEqual(lastField(launches[2]),{field:false,tour:false,aerial:false})
})

test('studio wins over tour=1 and invalid startup states block touring',async t=>{
  const {scene,launches,state}=setup(t,'?scene=studio&tour=1',{delayReady:true})
  await flush()
  state.value={...state.value,leftDoor:true}
  await flush()
  launches[0].emit('car-ready')
  const f=scene.field
  assert.deepEqual(lastField(launches[0]),{field:false,tour:false,aerial:false})
  f.select(true)
  f.toggleTour()
  assert.deepEqual(lastField(launches[0]),{field:true,tour:false,aerial:false})
})

test('Vue panel reflects the local demo, restores normal controls and makes zero API commands',async t=>{
  const {createConsole}=await import('./vue-host.js')
  const ui=await createConsole()
  const {byId,text,find}=ui
  const {trace,launches}=setup(t,'?scene=field&tour=1&renderer=webgpu',{ui})
  await flush()
  const p=launches[0]
  const click=async id=>{ byId(id).props.onClick({});await flush() }
  const hasClass=name=>find(el=>el.props.class?.split(' ').includes(name))
  assert.equal(text(byId('display-speed')),'36')
  assert.match(text(byId('live-speed')),/实际 0 km\/h/)
  assert.equal(byId('speed').props.value,0)
  assert.equal(byId('field-tour').props['aria-checked'],true)
  await click('field-aerial')
  assert.equal(hasClass('views').style.display,'none')
  assert.equal(lastField(p).aerial,true)
  await click('field-follow')
  assert.notEqual(hasClass('views').style.display,'none')
  assert.equal(lastField(p).aerial,false)
  hasClass('quality-open').props.onClick()
  await flush()
  assert.match(text(hasClass('q-stats')),/演示 36 km\/h/)
  await click('presentation-enter')
  assert(!hasClass('field-bar'))
  await click('presentation-exit')
  hasClass('q-close').props.onClick()
  await flush()
  assert.equal(byId('field-tour').props['aria-checked'],true)
  await click('field-tour')
  assert.equal(text(byId('display-speed')),'0')
  assert(!byId('live-speed'))
  await click('field-tour')
  byId('speed').props.onInput({target:{value:'64'}})
  await flush()
  assert.equal(lastField(p).tour,false)
  assert.equal(text(byId('display-speed')),'0')
  await click('scene-studio')
  assert.equal(byId('scene-studio').props['aria-pressed'],true)
  assert(!byId('field-tour'))
  await click('scene-field')
  assert.equal(byId('field-tour').props['aria-checked'],false)
  assert.deepEqual(trace.filter(m=>m.includes('/api/')),['GET /api/state?vehicleId=CAR_002'])
  p.emit('car-device-lost')
  await flush()
  assert.equal(byId('scene-field').props.disabled,true)
  assert(!byId('field-tour'))
})

test('rejected G factory loads a fresh WebGL factory and retains current state',async t=>{
  const {scene,launches,state}=setup(t,'',{failCreate:'webgpu'})
  await flush()
  assert.deepEqual(launches.map(l=>l.kind),['webgpu','webgl'])
  assert.equal(scene.mode.value,'unity')
  assert.equal(scene.api.value,'')
  assert.equal(launches[0].calls.length,0)
  assert.deepEqual(JSON.parse(launches[1].calls[1][2]),state.value)
})

test('G ready without any API confirmation times out instead of claiming WebGPU',async t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const {scene,launches}=setup(t,'?renderer=webgpu')
  await flush()
  launches[0].emit('car-metrics',{fps:52,api:'Unknown'})
  assert.equal(scene.api.value,'')
  t.mock.timers.tick(45001)
  await flush()
  assert.equal(scene.mode.value,'error')
  assert.match(scene.reason.value,/未收到图形 API 确认/)
  assert.equal(launches.length,1)
})

test('start and quit timeouts do not block the rest of the fallback ladder',async t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const options={delayReady:true,quitGate:Promise.withResolvers()}
  const {scene,trace,launches}=setup(t,'',options)
  await flush()
  t.mock.timers.tick(90001)
  await flush()
  assert(trace.includes('quit:webgpu'))
  assert(!trace.includes('loader:webgl'))
  options.delayReady=false
  t.mock.timers.tick(5001)
  await flush()
  assert.equal(launches[1].kind,'webgl')
  assert.equal(scene.mode.value,'unity')
  assert.equal(launches[0].canvas.isConnected,false)
  options.quitGate.resolve()
  await flush()
  assert.equal(scene.target.value,'webgl')
})

test('G captures only accept the exact outstanding request and canvas; WebGL retains the literal 1',async t=>{
  const {scene,launches,dispatch,downloads}=setup(t,'',{silent:true})
  await flush()
  const {presentation:p}=scene
  const gpu=launches[0]
  await p.enter()
  dispatch('car-presentation',{active:true})
  assert.equal(p.confirmed.value,false)
  gpu.emit('car-presentation',{active:true})
  assert(p.confirmed.value)
  const bytes=Buffer.alloc(40)
  bytes.write('89504e470d0a1a0a0000000d49484452','hex')
  bytes.writeUInt32BE(gpu.canvas.width,16)
  bytes.writeUInt32BE(gpu.canvas.height,20)
  const frame={blob:new Blob([bytes],{type:'image/png'}),width:gpu.canvas.width,height:gpu.canvas.height}
  for (const id of [1,2]) {
    p.saveFrame({isTrusted:true})
    assert.deepEqual(gpu.calls.at(-1),['CarBridge','RequestCapture',String(id)])
    dispatch('car-capture',{...frame,requestId:id,canvasId:'old'})
    gpu.emit('car-capture',{...frame,requestId:id-1})
    gpu.emit('car-capture',{...frame,requestId:String(id)})
    gpu.emit('car-capture',frame)
    await flush()
    assert(p.saving.value)
    assert.equal(downloads.length,id-1)
    gpu.emit('car-capture',{...frame,requestId:id})
    gpu.emit('car-capture',{...frame,requestId:id})
    await flush()
    assert.equal(downloads.length,id)
    assert(!p.saving.value)
  }
  await scene.start('webgl')
  assert(!p.presenting.value)
  const legacy=launches[1]
  await p.enter()
  legacy.emit('car-presentation',{active:true})
  for (const id of [3,4]){
    p.saveFrame({isTrusted:true})
    assert.equal(legacy.calls.at(-1)[2],'1')
    gpu.emit('car-capture',{...frame,requestId:id})
    assert(p.saving.value)
    legacy.emit('car-capture',frame)
    await flush()
    assert.equal(downloads.length,id)
  }
})

test('webgpu sends and confirms 14-field quality including stage 2/3 flags while webgl uses legacy 8 fields',async t=>{
  const {scene,launches,quality}=setup(t,'')
  await flush()
  const gpu=launches[0]
  const firstQuality=JSON.parse(gpu.calls.find(c=>c[1]==='ApplyQuality')[2])
  assert.equal(Object.keys(firstQuality).length,14)
  assert.equal(firstQuality.aa,true)
  assert.equal(firstQuality.hdrEnv,true)
  assert.equal(firstQuality.ao,true)
  assert.equal(firstQuality.microDetail,true)
  assert.equal(firstQuality.contactBlur,true)
  assert.equal(firstQuality.dynamics,true)
  const legacyEight={...firstQuality}
  for(const key of ['aa','hdrEnv','ao','microDetail','contactBlur','dynamics']) delete legacyEight[key]
  gpu.emit('car-quality',legacyEight)
  assert.equal(quality.status.value,'sent')
  gpu.emit('car-quality',{...firstQuality,dynamics:false})
  assert.equal(quality.status.value,'sent')
  gpu.emit('car-quality',firstQuality)
  assert.equal(quality.status.value,'confirmed')
  quality.set({aa:false,hdrEnv:false,ao:false,microDetail:false,contactBlur:false,dynamics:false})
  await flush()
  const toggled=JSON.parse(gpu.calls.filter(c=>c[1]==='ApplyQuality').at(-1)[2])
  assert.equal(toggled.aa,false)
  assert.equal(toggled.hdrEnv,false)
  assert.equal(toggled.ao,false)
  assert.equal(toggled.microDetail,false)
  assert.equal(toggled.contactBlur,false)
  assert.equal(toggled.dynamics,false)
  gpu.emit('car-quality',toggled)
  assert.equal(quality.status.value,'confirmed')
  quality.preset(2)
  await flush()
  const ultra=JSON.parse(gpu.calls.filter(c=>c[1]==='ApplyQuality').at(-1)[2])
  assert.equal(ultra.tier,2)
  assert.equal(ultra.aa,true)
  assert.equal(ultra.hdrEnv,true)
  assert.equal(ultra.ao,true)
  assert.equal(ultra.microDetail,true)
  assert.equal(ultra.contactBlur,true)
  assert.equal(ultra.dynamics,true)
  gpu.emit('car-quality',ultra)
  assert.equal(quality.status.value,'confirmed')
  quality.set({aa:false})
  await flush()
  const ultraAA=JSON.parse(gpu.calls.filter(c=>c[1]==='ApplyQuality').at(-1)[2])
  assert.equal(ultraAA.tier,2)
  assert.equal(ultraAA.aa,false)
  gpu.emit('car-quality',ultraAA)
  assert.equal(quality.status.value,'confirmed')
  await scene.start('webgl')
  await flush()
  const legacy=launches[1]
  const webglQuality=JSON.parse(legacy.calls.find(c=>c[1]==='ApplyQuality')[2])
  assert.equal(Object.keys(webglQuality).length,8)
  for(const key of ['aa','hdrEnv','ao','microDetail','contactBlur','dynamics'])
    assert.equal(key in webglQuality,false)
  legacy.emit('car-quality',webglQuality)
  assert.equal(quality.status.value,'confirmed')
})


const stationCalls = p => p.calls.filter(c => c[1] === 'SetStation').map(c => JSON.parse(c[2]))
const facilities = {
  tower:'吸热塔', receiver:'塔顶', island:'储热岛', yard:'升压站', office:'运维中心', work:'清洗机位'
}
const originalShots = ['site','fleet','normal','block','detail','back']
test('station boots at the site overview; both banks select shots locally without redundant sends',async t => {
  const {player,click,requests,byId,text,streams,find,flip}=await fleet(t,'')
  assert.equal(text(find(el=>el.tag==='h1')),'塔式熔盐光热电站')
  assert.deepEqual(lastField(player),{field:true,aerial:false,tour:false})
  assert.equal(text(byId('display-speed')),'0')
  assert.deepEqual(stationCalls(player),[{view:'site',guide:true}])
  const stage = find(el=>el.props['data-station-view'])
  assert.equal(stage.props['data-station-view'],'site')
  assert.equal(byId('station-site').props['aria-pressed'],true)
  assert.equal(byId('view-orbit').props['aria-pressed'],false)
  assert.equal(byId('station-guide').props['aria-checked'],true)
  for (const [id,name] of Object.entries(facilities)) {
    const b = byId('station-'+id)
    assert.equal(b.parent.parent.props['aria-label'],'设施巡检')
    assert.equal(text(b),name)
    assert(!b.props.disabled)
  }
  for (const id of originalShots)
    assert.equal(byId('station-'+id).parent.parent.props['aria-label'],'镜场浏览')
  for (const view of ['block','site','detail','back','fleet',...Object.keys(facilities).filter(id=>id!=='work'),'normal']) {
    const count=stationCalls(player).length
    await click('station-'+view)
    await click('station-'+view)
    streams.at(-1).push({...preview('CAR_002'),online:true,source:'sim',seq:count+10})
    await flush()
    assert.equal(stationCalls(player).length,count+1)
    assert.equal(stage.props['data-station-view'],view)
    assert.equal(byId('station-'+view).props['aria-pressed'],true)
    assert.deepEqual(stationCalls(player).at(-1),{view,guide:true})
  }
  await click('station-guide')
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  await click('station-back')
  await flip('CAR_003')
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  await click('station-block')
  await click('camera')
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  assert.equal(lastRS(player).camera,'cockpit')
  await click('station-detail')
  assert.equal(lastRS(player).camera,'normal')
  await click('field-aerial')
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  await click('station-site')
  assert(!lastField(player).aerial)
  await click('field-tour')
  assert(lastField(player).tour)
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  await click('station-fleet')
  assert(lastField(player).tour)
  await click('scene-studio')
  assert(!byId('station-fleet'))
  await click('scene-field')
  assert.deepEqual(stationCalls(player).at(-1),{view:'site',guide:false})
  assert.deepEqual(requests,[])
})
for (const view of [...Object.keys(facilities),...originalShots]) {
  test('direct station link ?view='+view, async t=>{
    const {player,requests,byId}=await fleet(t,'?view='+view)
    assert.deepEqual(stationCalls(player),[{view,guide:true}])
    assert.equal(byId('station-'+view).props['aria-pressed'],true)
    assert.equal(lastRS(player).vehicleId,view==='work'?'CAR_001':'CAR_002')
    assert.deepEqual(requests,[])
  })
}
test('a narrow rail brings the active camera into view without scrolling the whole page', async t=>{
  const {click,byId,events,requests}=await fleet(t,'?view=yard')
  const row={scrollLeft:0,clientWidth:214,scrollWidth:479}
  const btn=byId('station-receiver')
  Object.assign(btn,{offsetLeft:342,offsetWidth:66,parentElement:row})
  document.getElementById=byId
  events.scrollTo=()=>assert.fail('page must keep its scroll position')
  await click('station-receiver')
  assert(row.scrollLeft<=btn.offsetLeft && row.scrollLeft+row.clientWidth>=btn.offsetLeft+btn.offsetWidth)
  assert.deepEqual(requests,[])
})
test('a valid view supersedes the old stationView alias and Escape restores the same inspection shot',async t=>{
  const {player,byId,find,click,events,requests}=await fleet(t,'?view=receiver&stationView=work')
  assert.equal(lastRS(player).vehicleId,'CAR_002')
  assert.equal(byId('station-receiver').props['aria-pressed'],true)
  find(el=>el.props.class?.split(' ').includes('quality-open')).props.onClick()
  await flush()
  await click('presentation-enter')
  assert(!byId('station-tower') && !byId('station-fleet') && !byId('station-guide'))
  events.dispatchEvent(Object.assign(new Event('keydown'),{key:'Escape'}))
  await flush()
  assert.equal(byId('station-receiver').props['aria-pressed'],true)
  assert.deepEqual(stationCalls(player),[{view:'receiver',guide:true}])
  assert.deepEqual(requests,[])
})
test('invalid shot falls back to site; external camera, motion and source changes restore follow',async t=>{
  const {player,requests,click,streams}=await fleet(t,'?view=constructor')
  const state={...preview('CAR_002'),seq:1,source:'sim',online:true}
  async function receive(changes) {
    Object.assign(state,changes)
    state.seq++
    streams[0].push(state)
    await flush()
  }
  await receive({temperature:33})
  assert.deepEqual(stationCalls(player),[{view:'site',guide:true}])
  await receive({view:'side'})
  await click('station-office')
  await receive({speed:18})
  await receive({speed:0})
  await click('station-island')
  await receive({source:'device'})
  assert.deepEqual(stationCalls(player).map(s=>s.view),['site','normal','office','normal','island','normal'])
  assert.deepEqual(requests,[])
})
for (const [name,options] of [['live motion',{vehicles:{CAR_002:{speed:18}}}],['remote source',{source:'device'}]]) {
  test(name+' starts in follow mode even with a requested facility shot',async t=>{
    const {player,requests}=await fleet(t,'?view=tower',options)
    assert.deepEqual(stationCalls(player),[{view:'normal',guide:true}])
    assert.deepEqual(requests,[])
  })
}
test('work queues only for the cleaner, stops tour, waits for current state and keeps the arm stowed',async t => {
  const gate=Promise.withResolvers()
  const {player:p,click,requests,byId}=await fleet(t,'?scene=station&tour=1',{defer:{CAR_001:gate.promise}})
  assert.deepEqual(stationCalls(p),[{view:'normal',guide:true}])
  assert(lastField(p).tour)
  await click('station-work')
  assert.equal(lastField(p).tour,false)
  assert.equal(byId('station-work').props.disabled,true)
  assert.equal(stationCalls(p).length,1)
  gate.resolve()
  await flush()
  assert.deepEqual(p.calls.slice(-5).map(c=>c[1]),['ApplyState','SetRS','SetField','SetStation','SetHelios'])
  assert.deepEqual(stationCalls(p).at(-1),{view:'work',guide:true})
  assert.equal(lastRS(p).vehicleId,'CAR_001')
  assert.equal(lastRS(p).arm,0)
  p.emit('car-pv',legacyWashPV())
  assert.equal(byId('arm-toggle').props.disabled,false)
  await click('arm-toggle')
  assert.equal(lastRS(p).arm,1)
  await click('brush')
  assert.equal(lastRS(p).brush,true)
  assert.equal(byId('field-tour').props.disabled,true)
  await click('arm-toggle')
  await click('field-tour')
  assert(lastField(p).tour)
  assert.deepEqual(stationCalls(p).at(-1),{view:'normal',guide:true})
  assert.deepEqual(requests,[])
})
test('work rejects a moving vehicle and never posts a real halt',async t => {
  const {player,requests,click,byId}=await fleet(t,'?scene=station&stationView=work',{vehicles:{CAR_001:{speed:5}}})
  assert.equal(lastRS(player).vehicleId,'CAR_001')
  await click('station-work')
  assert.deepEqual(stationCalls(player),[{view:'normal',guide:true}])
  assert(byId('arm-toggle').props.disabled)
  assert.deepEqual(requests,[])
})
test('a superseded work request cancels on a new selection without late docking',async t => {
  const gate=Promise.withResolvers()
  const {player,requests,click,flip}=await fleet(t,'?scene=station&stationView=back',{defer:{CAR_001:gate.promise}})
  await click('station-work')
  await flip('CAR_003')
  gate.resolve()
  await flush()
  await flip('CAR_001')
  assert.deepEqual(stationCalls(player).map(x=>x.view),['back','normal','normal'])
  assert.deepEqual(requests,[])
})
test('station commands are isolated from image studio, autumn and the fallback viewer',async t => {
  const {player,byId,launches}=await fleet(t,'?scene=autumn&tour=0')
  assert.equal(stationCalls(player).length,0)
  assert(!byId('station-guide'))
  player.emit('car-device-lost')
  await flush()
  assert.equal(stationCalls(launches[1]).length,0)
  assert(!byId('station-site'))
})

test('legacy work camera still allows manual stopping and retraction, without publishing a previous goal',async t => {
  const {player,click,input,byId,text,requests}=await fleet(t,'?scene=station&vehicleId=CAR_001')
  player.emit('car-pv',legacyWashPV())
  assert.equal(text(byId('arm-toggle')),'前往清洗机位')
  assert(byId('arm').props.disabled)
  await input('arm',1)
  assert.equal(lastRS(player).arm,0)
  await click('arm-toggle')
  assert.equal(lastRS(player).arm,0)
  assert.equal(stationCalls(player).at(-1).view,'work')
  assert.equal(text(byId('arm-toggle')),'展开作业臂')
  await click('arm-toggle')
  await click('brush')
  assert(lastRS(player).brush)
  await click('station-site')
  assert(!byId('brush').props.disabled)
  await click('brush')
  assert(!lastRS(player).brush)
  assert(byId('brush').props.disabled)
  await click('brush')
  assert(!lastRS(player).brush)
  await input('arm',.4)
  await click('arm-full')
  await input('arm',.9)
  assert.equal(+byId('arm').props.value,.4)
  assert.equal(lastRS(player).arm,0)
  await click('arm-toggle')
  assert.equal(lastRS(player).arm,0)
  await click('scene-studio')
  await click('arm-toggle')
  await click('brush')
  assert(lastRS(player).brush)
  assert.deepEqual(requests,[])
})

const saltEntry = '?scene=field&renderer=webgpu&tour=1&view=site&quality=cinema'
test('single-tower landing keeps the aerial shot during cruise; fleet camera never parks or sends a device command',async t=>{
  const {player,click,requests,byId,flip,text}=await fleet(t,saltEntry)
  assert.equal(lastRS(player).vehicleId,'CAR_002')
  assert.equal(text(byId('display-speed')),'36')
  assert.deepEqual(stationCalls(player),[{view:'site',guide:true}])
  assert.equal(byId('station-site').props['aria-pressed'],true)
  assert.equal(byId('field-tour').props['aria-checked'],true)
  assert(!byId('station-network'))
  for (const id of ['tower','receiver','island','fleet']) {
    await click('station-'+id)
    assert.deepEqual(stationCalls(player).at(-1),{view:id,guide:true})
    assert(lastField(player).tour)
  }
  await click('station-guide')
  assert.deepEqual(stationCalls(player).at(-1),{view:'fleet',guide:false})
  await click('field-tour')
  assert(!lastField(player).tour)
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  await click('station-block')
  await click('field-tour')
  assert(lastField(player).tour)
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  for (const [id,speed] of [['CAR_001','8'],['CAR_003','6'],['CAR_002','36']]) {
    await click('station-fleet')
    await flip(id)
    assert(lastField(player).tour)
    assert.equal(text(byId('display-speed')),speed)
    assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  }
  assert.deepEqual(requests,[])
})
test('only view and guide are sent even if a stale route query is present',async t=>{
  const {player,click,requests,byId,text,dispatch}=await fleet(t,saltEntry.replace('view=site','view=fleet&route=12,0;0,12'))
  assert.deepEqual(stationCalls(player),[{view:'fleet',guide:true}])
  await click('station-normal')
  await click('station-guide')
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:false})
  const count=player.calls.length
  const driving={field:true,tour:true,speed:26}
  player.emit('car-field',driving)
  player.emit('car-field',{...driving,tour:false,speed:0})
  player.emit('car-field',{...driving,field:false,speed:0})
  dispatch('car-field',{...driving,speed:0,canvasId:'stale'})
  await flush()
  assert.equal(text(byId('display-speed')),'26')
  assert.equal(byId('field-tour').props['aria-checked'],true)
  assert.equal(player.calls.length,count)
  assert.deepEqual(requests,[])
})
test('tour refuses an incompatible parked work link and never selects the cleaner automatically',async t=>{
  const {player,requests}=await fleet(t,saltEntry.replace('view=site','view=work'))
  assert.equal(lastRS(player).vehicleId,'CAR_002')
  assert.deepEqual(stationCalls(player),[{view:'normal',guide:true}])
  assert(lastField(player).tour)
  assert.deepEqual(requests,[])
})
test('pure mode shortcut and Escape preserve the aerial shot and the active tour',async t=>{
  const {player,requests,click,byId,events}=await fleet(t,saltEntry)
  await click('station-pure')
  assert(byId('presentation-save'))
  assert(!byId('station-guide'))
  assert(!byId('station-site'))
  events.dispatchEvent(Object.assign(new Event('keydown'),{key:'Escape'}))
  await flush()
  assert.equal(byId('station-site').props['aria-pressed'],true)
  assert.equal(byId('field-tour').props['aria-checked'],true)
  assert.deepEqual(stationCalls(player),[{view:'site',guide:true}])
  assert.deepEqual(requests,[])
})

const repairEntry = '?renderer=webgpu&scene=station&tour=0&view=repair&quality=cinema'
const repairCalls = player => player.calls.filter(([,method])=>method==='SetRepair').map(([, ,msg])=>JSON.parse(msg))
const sample = (fields={}) => ({
  time:14.7, duration:24, playing:true, engaged:true, reset:false, stage:4, camera:'tool', angle:31.6, ...fields
})
const simulator = (seq,values={}) => ({...preview('CAR_002'), source:'sim',online:true,seq,...values})

test('repair deep link selects the white pickup and only tagged frames from the current player own the timeline',async t=>{
  const {player:p,byId,find,text,click,input,requests,dispatch,streams} = await fleet(t,repairEntry+'&vehicleId=CAR_001')
  assert.equal(lastRS(p).vehicleId,'CAR_002')
  assert.equal(JSON.parse(p.calls[0][2]).tier,3)
  assert.deepEqual(lastField(p),{field:true,tour:false,aerial:false})
  assert.deepEqual(stationCalls(p),[{view:'repair',guide:true}])
  assert.deepEqual(repairCalls(p),[])
  assert.equal(byId('station-repair').props['aria-pressed'],true)
  assert.equal(text(byId('station-repair')),'六轴检修')
  assert(text(byId('repair-panel')).includes('H00000'))
  assert.equal(byId('repair-time').props.value,0)
  assert.equal(byId('repair-time').props.max,24)
  dispatch('car-repair',sample())
  dispatch('car-repair',sample({canvasId:'retired'}))
  for (const bad of [{time:25},{duration:40},{stage:8},{playing:'yes'},{camera:'rear3'},{angle:NaN},{reset:1},{engaged:null}])
    p.emit('car-repair',sample(bad))
  await flush()
  assert.equal(byId('repair-time').props.value,0)
  assert.equal(text(byId('repair-status')),'等待同步')
  p.emit('car-repair',sample())
  await flush()
  assert.equal(byId('repair-time').props.value,14.7)
  assert.equal(byId('repair-tool').props['aria-pressed'],true)
  assert.equal(text(byId('repair-angle')),'31.6°')
  assert.equal(text(byId('repair-status')),'已咬合')
  assert.equal(text(find(el=>el.props['aria-current']==='step')),'复位')
  await click('station-repair')
  streams[0].push(simulator(5,{battery:72}))
  await flush()
  assert.equal(stationCalls(p).length,1)
  await click('station-guide')
  assert.deepEqual(stationCalls(p).at(-1),{view:'repair',guide:false})
  assert.equal(byId('repair-time').props.value,14.7)
  await click('repair-play')
  p.emit('car-repair',sample({playing:false,angle:90,reset:true,stage:5,engaged:false,time:18}))
  await flush()
  assert.equal(text(byId('repair-status')),'已复位')
  assert.equal(byId('repair-play').props['aria-label'],'播放')
  await click('repair-play')
  await input('repair-time',8.3)
  await input('repair-time',8.3,'onChange')
  await input('repair-time',44)
  await input('repair-time',-2)
  await input('repair-time','x')
  for(const id of ['wide','tool','bed','auto']) await click('repair-'+id)
  await click('repair-replay')
  assert.deepEqual(repairCalls(p),[
    {op:'pause'},{op:'play'},{op:'seek',time:8.3},{op:'seek',time:24},{op:'seek',time:0},
    {op:'camera',camera:'wide'},{op:'camera',camera:'tool'},{op:'camera',camera:'bed'},{op:'camera',camera:'auto'},
    {op:'replay'}
  ])
  assert(p.calls.every(([object])=>object==='CarBridge'))
  assert.equal(stationCalls(p).length,2)
  assert.deepEqual(requests,[])
})

test('repair waits for the actual pickup, stows old equipment, stops the tour and never requests a remote brake',async t=>{
  const gate=Promise.withResolvers()
  const {player:p,byId,click,streams,requests}=await fleet(t,'?view=work',{
    defer:{CAR_002:gate.promise},vehicles:{CAR_002:{speed:4}}
  })
  await click('arm-toggle')
  await click('brush')
  assert(lastRS(p).brush)
  await click('station-repair')
  assert.equal(lastRS(p).arm,0)
  assert.equal(lastRS(p).brush,false)
  assert.equal(byId('station-repair').props.disabled,true)
  assert(!byId('repair-panel'))
  gate.resolve()
  await flush()
  assert.deepEqual(p.calls.slice(-5).map(c=>c[1]),['ApplyState','SetRS','SetField','SetStation','SetHelios'])
  assert.equal(lastRS(p).vehicleId,'CAR_002')
  assert.equal(stationCalls(p).at(-1).view,'normal')
  assert(byId('repair-cancel'))
  await click('halt')
  streams.at(-1).push(simulator(2,{speed:2}))
  await flush()
  assert(!byId('repair-panel'))
  streams.at(-1).push(simulator(3))
  await flush()
  assert(byId('repair-panel'))
  assert.deepEqual(stationCalls(p).at(-1),{view:'repair',guide:true})
  assert.deepEqual(requests,[])
})

test('repair is page local even when invoking disabled controls; exit restores the other views and equipment',async t=>{
  const {player:p,byId,click,input,requests,find}=await fleet(t,saltEntry)
  await click('station-repair')
  assert(!lastField(p).tour)
  assert.deepEqual(stationCalls(p).at(-1),{view:'repair',guide:true})
  const count=p.calls.length
  for(const id of ['field-tour','rearLeft','rearRight','tail','engine','headlight','leftDoor','rightDoor']){
    assert(byId(id).props.disabled,id)
    await click(id)
  }
  assert(byId('speed').props.disabled)
  await input('speed',35,'onChange')
  const theme=find(el=>el.props.title==='切换夜间场景')
  assert(theme.props.disabled)
  theme.props.onClick()
  await click('rs-toggle')
  await input('rs-steer',10)
  assert.equal(p.calls.length,count)
  await click('repair-exit')
  assert.equal(stationCalls(p).at(-1).view,'normal')
  assert(!byId('repair-panel'))
  assert.equal(byId('speed').props.disabled,false)
  await click('tail')
  await click('rearRight')
  assert(lastRS(p).tail && lastRS(p).rearRight)
  await click('station-repair')
  assert.equal(lastRS(p).tail,false)
  assert.equal(lastRS(p).rearRight,false)
  assert.equal(stationCalls(p).at(-1).view,'repair')
  await click('station-fleet')
  assert.equal(stationCalls(p).at(-1).view,'fleet')
  assert.deepEqual(requests,[])
})

for (const [label,invalid] of Object.entries({
  'remote telemetry':{source:'device'}, 'offline simulation':{online:false},
  'front left open':{leftDoor:true}, 'front right open':{rightDoor:true}, 'engine off':{engine:false}, 'moving':{speed:1.25}
})) {
  test('repair exits before forwarding an incompatible state: '+label,async t=>{
    const {player,streams,byId,requests,click}=await fleet(t,repairEntry)
    player.emit('car-repair',sample())
    await flush()
    const count=player.calls.length
    streams[0].push(simulator(7,invalid))
    await flush()
    assert(!byId('repair-panel'))
    assert.deepEqual(player.calls.slice(count).map(c=>c[1]), invalid.source
      ? ['SetStation','ApplyState','SetHelios'] : ['SetStation','ApplyState'])
    assert.equal(stationCalls(player).at(-1).view,'normal')
    player.emit('car-repair',sample({time:22,stage:6}))
    await click('station-repair')
    assert(!byId('repair-panel'))
    assert.equal(stationCalls(player).at(-1).view,'normal')
    if (invalid.speed) await click('repair-cancel')
    streams[0].push(simulator(8))
    await flush()
    assert(!byId('repair-panel'))
    assert.deepEqual(requests,[])
  })
}

test('switching away and back while the pickup is loading cancels only the pending docking',async t=>{
  const gate=Promise.withResolvers()
  const {player,click,byId,flip,requests}=await fleet(t,'?vehicleId=CAR_003&view=site',{defer:{CAR_002:gate.promise}})
  await click('station-repair')
  assert(byId('repair-cancel'))
  await flip('CAR_003')
  assert(!byId('repair-cancel'))
  assert(!byId('repair-panel'))
  assert(!byId('speed').props.disabled)
  gate.resolve()
  await flush()
  await flip('CAR_002')
  assert.equal(stationCalls(player).at(-1).view,'normal')
  assert.deepEqual(requests,[])
})

test('the late initial GET gates repair and a device cannot activate it',async t=>{
  const gate=Promise.withResolvers()
  const {player,click,byId,requests}=await fleet(t,repairEntry,{defer:{CAR_002:gate.promise},source:'device'})
  assert.deepEqual(stationCalls(player),[])
  gate.resolve()
  await flush()
  assert.deepEqual(stationCalls(player),[{view:'normal',guide:true}])
  await click('station-repair')
  assert(!byId('repair-panel'))
  assert.deepEqual(requests,[])
})

test('offline local preview, aerial and manual camera choices return to the correct mode',async t=>{
  const {player,click,byId,requests,flip}=await fleet(t,'?stationView=repair',{source:'local'})
  assert(byId('repair-panel'))
  await click('field-aerial')
  assert(lastField(player).aerial)
  assert.equal(stationCalls(player).at(-1).view,'normal')
  await click('station-repair')
  assert(!lastField(player).aerial)
  assert(byId('repair-panel'))
  await click('rs-toggle')
  await click('rs-cockpit')
  assert.equal(lastRS(player).camera,'cockpit')
  assert(!byId('repair-panel'))
  await click('station-repair')
  assert.equal(lastRS(player).camera,'normal')
  await click('station-work')
  assert.equal(lastRS(player).vehicleId,'CAR_001')
  assert.equal(stationCalls(player).at(-1).view,'work')
  await flip('CAR_002')
  assert.equal(stationCalls(player).at(-1).view,'normal')
  await click('station-repair')
  await click('scene-studio')
  assert(!byId('repair-panel'))
  assert.equal(stationCalls(player).at(-1).view,'normal')
  await click('scene-field')
  assert.equal(stationCalls(player).at(-1).view,'normal')
  assert.deepEqual(requests,[])
})

test('pure capture and Escape preserve playback and samples; only the engine loops after completion',async t=>{
  const {player,byId,click,events,requests,downloads}=await fleet(t,repairEntry)
  player.emit('car-repair',sample({stage:7,playing:false,reset:true,time:24,angle:90}))
  await flush()
  await click('station-pure')
  assert(!byId('repair-panel') && !byId('station-repair'))
  assert(byId('presentation-save'))
  byId('presentation-save').props.onClick({isTrusted:true})
  await flush()
  assert.equal(player.calls.at(-1)[1],'RequestCapture')
  const {width,height}=player.canvas
  const bytes=Buffer.alloc(40)
  bytes.write('89504e470d0a1a0a0000000d49484452','hex')
  bytes.writeUInt32BE(width,16)
  bytes.writeUInt32BE(height,20)
  const requestId=Number(player.calls.at(-1)[2])
  player.emit('car-capture',{width,height,requestId,blob:new Blob([bytes],{type:'image/png'})})
  await flush()
  assert.equal(downloads.length,1)
  player.emit('car-repair',sample({stage:0,playing:true,time:.5,angle:0,engaged:false}))
  events.dispatchEvent(Object.assign(new Event('keydown'),{key:'Escape'}))
  await flush()
  assert.equal(byId('repair-time').props.value,.5)
  assert.equal(stationCalls(player).length,1)
  assert.deepEqual(repairCalls(player),[])
  await click('station-office')
  player.emit('car-repair',sample())
  await flush()
  await click('station-repair')
  assert.equal(byId('repair-time').props.value,0)
  assert.deepEqual(requests,[])
})

test('drag owns the slider until release, and change never echoes a delayed sample',async t=>{
  const {player,byId,input,requests}=await fleet(t,repairEntry)
  const slider=()=>byId('repair-time').props
  slider().onPointerdown()
  await input('repair-time',14.8)
  player.emit('car-repair',sample({time:10,stage:2}))
  await flush()
  assert.equal(slider().value,14.8)
  slider().onPointerup()
  await flush()
  await input('repair-time',10,'onChange')
  assert.deepEqual(repairCalls(player),[{op:'seek',time:14.8}])
  player.emit('car-repair',sample({time:14.8,stage:4,playing:false}))
  await flush()
  assert.equal(slider().value,14.8)
  await input('repair-time',7,'onChange')
  assert.deepEqual(repairCalls(player).at(-1),{op:'seek',time:7})
  assert.deepEqual(requests,[])
})

test('a studio URL does not arm a later repair when entering the station manually',async t=>{
  const {player,byId,requests,click}=await fleet(t,'?scene=studio&view=repair&tour=0')
  assert(!lastField(player).field)
  assert(!byId('station-repair'))
  await click('scene-field')
  assert(lastField(player).field)
  assert(!byId('repair-panel'))
  assert.equal(stationCalls(player).at(-1).view,'normal')
  assert.deepEqual(requests,[])
})

test('explicit cruise supersedes a conflicting repair link without substituting the selected vehicle',async t=>{
  const {player,byId,requests}=await fleet(t,'?tour=1&view=repair&vehicleId=CAR_003')
  assert.equal(lastRS(player).vehicleId,'CAR_003')
  assert.deepEqual(stationCalls(player),[{view:'normal',guide:true}])
  assert(lastField(player).tour)
  assert(!byId('repair-panel'))
  assert.deepEqual(requests,[])
})

const lightCalls = player => player.calls.filter(c=>c[1]==='SetHelios').map(c=>JSON.parse(c[2]))
const heliosEntry='?renderer=webgpu&scene=station&view=tower&tour=0&quality=cinema&light=gold'

test('Helios opens the requested shot, keeps light and camera independent, and never posts a light',async t=>{
  const {player,click,byId,find,requests,streams,flip}=await fleet(t,heliosEntry)
  const stage=find(el=>el.props['data-station-view'])
  assert.equal(stage.props['data-light'],'gold')
  assert.equal(stage.props['data-station-view'],'tower')
  assert.equal(JSON.parse(player.calls[0][2]).tier,3)
  assert.deepEqual(lightCalls(player),[{phase:1}])
  const start=player.calls.length
  for (const [id,expected] of [['light-day','day'],['light-day','day'],['scene-night','night'],
    ['scene-night','day'],['light-gold','gold'],['light-night','night']]) {
    await click(id)
    assert.equal(stage.props['data-light'],expected)
    assert.equal(byId('light-'+expected).props['aria-pressed'],true)
    assert.equal(byId('scene-night').props['aria-pressed'],expected==='night')
  }
  assert(player.calls.slice(start).every(c=>c[1]==='SetHelios'))
  assert.deepEqual(lightCalls(player).map(c=>c.phase),[1,0,2,0,1,2])
  streams[0].push(simulator(9,{temperature:41}))
  await flush()
  assert.equal(JSON.parse(player.calls.at(-1)[2]).night,false)
  assert.equal(stage.props['data-light'],'night')
  assert.deepEqual(stationCalls(player),[{view:'tower',guide:true}])
  await flip('CAR_003')
  assert.equal(lightCalls(player).length,7)
  assert.deepEqual(lightCalls(player).at(-1),{phase:2})
  await click('scene-studio')
  assert(!byId('light-night'))
  assert.equal(byId('scene-night').props['aria-pressed'],false)
  await click('scene-field')
  assert.equal(lightCalls(player).length,8)
  assert.equal(stage.props['data-light'],'night')
  assert.deepEqual(requests,[])
})

test('Helios lighting does not disturb the repair interlocks or playback',async t=>{
  const {player,click,byId,requests}=await fleet(t,'?scene=station&view=repair&light=day&tour=0')
  assert(byId('repair-panel'))
  assert(byId('scene-night').props.disabled)
  assert(!byId('light-gold').props.disabled)
  const start=player.calls.length
  await click('light-gold')
  await click('light-night')
  assert.deepEqual(lightCalls(player),[{phase:0},{phase:1},{phase:2}])
  assert(player.calls.slice(start).every(c=>c[1]==='SetHelios'))
  assert(byId('repair-panel'))
  assert.deepEqual(requests,[])
})

test('Helios honors night and external telemetry before page selections',async t=>{
  const {player,requests,click,streams,byId}=await fleet(t,heliosEntry,{vehicles:{CAR_002:{night:true}}})
  assert(byId('light-day').props.disabled)
  await click('light-day')
  assert.deepEqual(lightCalls(player),[{phase:2}])
  for(const [seq,source,night,light] of [[2,'device',false,'day'],[3,'replay',true,'night'],[4,'sim',false,'gold']]) {
    streams[0].push(simulator(seq,{source,night}))
    await flush()
    assert(byId('light-'+light).props['aria-pressed'])
    if(source!=='sim') {
      await click('light-gold')
      await click('scene-night')
      assert(byId('scene-night').props.disabled)
    }
  }
  assert.deepEqual(lightCalls(player),[{phase:2},{phase:0},{phase:2},{phase:1}])
  assert.deepEqual(requests,[])
})

for(const [token,phase] of [['night',2],['day',0],['gold',1],['invalid',1],['',1]]) {
  test('Helios direct link '+(token || 'default')+' preserves island camera',async t=>{
    const {player}=await fleet(t,'?view=island&light='+token)
    assert.deepEqual(lightCalls(player),[{phase}])
    assert.deepEqual(stationCalls(player),[{view:'island',guide:true}])
  })
}

for(const [light,phase] of [['day',0],['gold',1],['night',2]]) {
  test('Glint deep link keeps the actual '+light+' light, guide, and adjacent station cameras',async t=>{
    const {player,click,byId,find,text,requests}=await fleet(t,heliosEntry.replace('tower','glint').replace('gold',light))
    const stage=find(el=>el.props['data-station-view'])
    assert.equal(stage.props['data-station-view'],'glint')
    assert.deepEqual(stationCalls(player),[{view:'glint',guide:true}])
    assert.deepEqual(lightCalls(player),[{phase}])
    const button=byId('station-glint')
    assert.equal(text(button),'镜中光塔')
    assert.equal(button.props['aria-pressed'],true)
    assert.equal(button.parent,byId('station-focus').parent)
    if (light==='night') {
      assert.match(text(byId('glint-hint')),/停放/)
      assert.equal(button.props['aria-describedby'],'glint-hint')
    } else assert(!byId('glint-hint'))
    await click('station-guide')
    for (const view of ['detail','back','focus','glint']) {
      await click('station-'+view)
      assert.deepEqual(stationCalls(player).at(-1),{view,guide:false})
      assert.equal(stage.props['data-station-view'],view)
    }
    assert.deepEqual(lightCalls(player),[{phase}])
    assert.deepEqual(requests,[])
  })
}
test('Glint retains a running tour and warns about lower quality without upgrading it',async t=>{
  const {player,click,byId,text,requests}=await fleet(t,'?renderer=webgpu&scene=station&view=glint&tour=1&light=day')
  assert.equal(stationCalls(player).at(-1).view,'glint')
  assert(lastField(player).tour)
  assert.match(text(byId('glint-hint')),/环境反射/)
  const qualityCalls=()=>player.calls.filter(c=>c[1]==='ApplyQuality').length
  const before=qualityCalls()
  await click('light-night')
  assert.match(text(byId('glint-hint')),/已停放/)
  await click('station-focus')
  assert(!byId('glint-hint'))
  await click('station-glint')
  assert(lastField(player).tour)
  assert.equal(qualityCalls(),before)
  assert.deepEqual(requests,[])
})
for(const adapter of ['ingest','replay']) {
  test('Glint only moves the camera with '+adapter+' telemetry',async t=>{
    const source=adapter==='ingest'?'device':'replay'
    const {player,byId,click,requests}=await fleet(t,heliosEntry,{adapter,source})
    const lighting=lightCalls(player)
    await click('station-glint')
    assert.equal(stationCalls(player).at(-1).view,'glint')
    assert.deepEqual(lightCalls(player),lighting)
    assert(byId('light-gold').props.disabled)
    assert(byId('speed').props.disabled)
    assert(byId('station-film').props.disabled)
    assert(!byId('repair-panel'))
    assert.deepEqual(requests,[])
  })
}
test('Glint leaves a stationary repair and does not send a repair operation',async t=>{
  const {player,click,byId,requests}=await fleet(t,heliosEntry.replace('tower','repair'))
  assert(byId('repair-panel'))
  const index=player.calls.length
  await click('station-glint')
  assert(!byId('repair-panel'))
  assert.deepEqual(stationCalls(player).at(-1),{view:'glint',guide:true})
  assert(!player.calls.slice(index).some(c=>c[1]==='SetRepair'))
  assert.deepEqual(requests,[])
})
test('Solstice focus uses page-local shafts and never writes a vehicle state',async t=>{
  const {player,click,byId,requests}=await fleet(t,heliosEntry+'&beam=0')
  assert.deepEqual(lightCalls(player),[{phase:1,power:0}])
  await click('station-focus')
  assert.equal(stationCalls(player).at(-1).view,'focus')
  const range=byId('beam-power')
  range.props.onInput({target:{value:'2.15'}})
  await flush()
  assert.deepEqual(lightCalls(player).at(-1),{phase:1,power:2.15})
  await click('station-plant')
  assert.deepEqual(lightCalls(player).at(-1),{phase:1,power:2.15,facilities:false})
  await click('light-night')
  assert.equal(!!byId('beam-power').props.disabled,true)
  await click('light-day')
  await click('station-plant')
  assert.deepEqual(lightCalls(player).at(-1),{phase:0,power:2.15})
  assert.equal(requests.filter(x=>x.method==='POST').length,0)
})
test('Solstice clamps invalid strength and permits direct links to the convergence',async t=>{
  const {player}=await fleet(t,heliosEntry.replace('tower','focus')+'&beam=7')
  assert.deepEqual(lightCalls(player),[{phase:1,power:3}])
  assert.equal(stationCalls(player)[0].view,'focus')
})

const filmEntry='?renderer=webgpu&scene=station&tour=0&view=film&quality=cinema&light=gold&present=1'
const filmFrame=(time=0, playing=true, shot=1)=>({time, duration:40, shot, playing})
const filmCalls=p=>p.calls.filter(([,method])=>method==='SetCinema').map(([, ,data])=>JSON.parse(data))
const inFilm={view:'film',guide:false}
const filmKey=(events,key)=>events.dispatchEvent(Object.assign(new Event('keydown',{cancelable:true}),{key}))

test('Glint restores guide after film and ignores late cinema clocks',async t=>{
  const {player,click,byId,requests,find}=await fleet(t,filmEntry,{adapter:'sim'})
  player.emit('car-cinema',filmFrame(9,true,2))
  await flush()
  assert(byId('film-hud'))
  await click('presentation-exit')
  await click('station-glint')
  player.emit('car-cinema',filmFrame(19,true,3))
  await flush()
  assert(!byId('film-hud'))
  assert.equal(find(el=>el.props['data-station-view']).props['data-station-view'],'glint')
  assert.deepEqual(stationCalls(player).at(-1),{view:'glint',guide:true})
  assert.deepEqual(requests,[])
})

test('Film waits for the actual WebGPU sample; only current valid samples drive the HUD and no controls post',async t=>{
  const {player,click,input,requests,byId,find,text,dispatch,events}=await fleet(t,filmEntry,{adapter:'sim'})
  assert.deepEqual(stationCalls(player),[inFilm])
  assert.deepEqual(lightCalls(player),[{phase:1}])
  const stage=find(el=>el.props['data-station-view']==='film')
  assert.equal(stage.props['data-guide'],false)
  assert.equal(byId('film-hud').props['data-pure'],true)
  assert.equal(byId('film-play').props.disabled,true)
  assert.equal(text(byId('film-clock')),'— / 00:40')
  dispatch('car-cinema',filmFrame())
  dispatch('car-cinema',{...filmFrame(),canvasId:'retired'})
  for (const mal of [{time:Infinity},{time:-1},{duration:24},{shot:0},{shot:7},{shot:1.5},{playing:1}])
    player.emit('car-cinema',{...filmFrame(),...mal})
  await click('film-play')
  assert.deepEqual(filmCalls(player),[])
  assert.equal(stage.props['data-film-time'],undefined)
  player.emit('car-cinema',filmFrame(7.25,true,2))
  await flush()
  assert.deepEqual([stage.props['data-film-time'],stage.props['data-film-duration'],stage.props['data-film-shot'],stage.props['data-film-playing']],[7.25,40,2,true])
  assert.equal(byId('film-play').props['aria-label'],'暂停')
  assert.equal(byId('film-shot-2').props['aria-current'],'step')
  assert(text(byId('film-title')).includes('掠过镜海'))
  await click('film-play')
  assert.equal(stage.props['data-film-playing'],true)
  player.emit('car-cinema',filmFrame(7.3,false,2))
  await flush()
  await click('film-play')
  await click('film-restart')
  for(let i=1;i<=6;i++) await click('film-shot-'+i)
  assert.deepEqual(filmCalls(player),[{op:'pause'},{op:'play'},{op:'restart'},...[0,7,13,20,26,33].map(time=>({op:'seek',time}))])
  const slider=()=>byId('film-time').props
  slider().onPointerdown()
  await input('film-time',16.25)
  player.emit('car-cinema',filmFrame(8,true,2))
  await flush()
  assert.equal(slider().value,16.25)
  assert.equal(stage.props['data-film-time'],8)
  slider().onPointerup()
  await input('film-time',8,'onChange')
  assert.deepEqual(filmCalls(player).at(-1),{op:'seek',time:16.25})
  await input('film-time','NaN')
  await input('film-time',-7)
  await input('film-time',99)
  assert.deepEqual(filmCalls(player).slice(9),[{op:'seek',time:16.25},{op:'seek',time:0},{op:'seek',time:40}])
  for(const key of ['6','ArrowLeft','ArrowRight','r',' '])filmKey(events,key)
  assert.deepEqual(filmCalls(player).slice(-5),[{op:'seek',time:33},{op:'seek',time:7},{op:'seek',time:9},{op:'restart'},{op:'pause'}])
  await click('engine')
  await input('speed',39,'onChange')
  filmKey(events,'Escape')
  await flush()
  assert.deepEqual(stationCalls(player).at(-1),{view:'normal',guide:true})
  assert(!byId('film-hud'))
  assert(!byId('presentation-save'))
  assert(byId('station-film'))
  player.emit('car-cinema',filmFrame(30,false,5))
  await flush()
  assert.equal(stage.props['data-film-shot'],undefined)
  assert.deepEqual(requests,[])
})
test('Film deep link cues once after synchronous entry, generic presentation and console preserve a true paused frame',async t=>{
  const {player,click,byId,requests,downloads}=await fleet(t,filmEntry+'&filmTime=26.125',{adapter:'sim',firstFilm:filmFrame()})
  assert.deepEqual(filmCalls(player),[{op:'seek',time:26.125}])
  assert.equal(byId('film-time').props.value,0)
  player.emit('car-cinema',filmFrame(26.125,false,5))
  await flush()
  assert.equal(byId('film-play').props['aria-label'],'播放')
  byId('presentation-save').props.onClick({isTrusted:false})
  assert(!player.calls.some(([,m])=>m==='RequestCapture'))
  byId('presentation-save').props.onClick({isTrusted:true})
  assert.equal(player.calls.at(-1)[1],'RequestCapture')
  const {width,height}=player.canvas
  const bytes=Buffer.alloc(40)
  bytes.write('89504e470d0a1a0a0000000d49484452','hex')
  bytes.writeUInt32BE(width,16); bytes.writeUInt32BE(height,20)
  player.emit('car-capture',{width,height,requestId:Number(player.calls.at(-1)[2]),blob:new Blob([bytes],{type:'image/png'})})
  await flush()
  assert.equal(downloads.length,1)
  await click('presentation-exit')
  assert.equal(byId('film-hud').props['data-pure'],false)
  assert.equal(byId('film-time').props.value,26.125)
  assert(byId('station-repair'))
  await click('film-full')
  assert.equal(byId('film-hud').props['data-pure'],true)
  await click('film-exit')
  await click('station-film')
  assert.deepEqual(filmCalls(player),[{op:'seek',time:26.125}])
  assert.deepEqual(requests,[])
})
test('Film pauses a local tour, respects guide preference, exits on switching, and excludes work and repair',async t=>{
  const {player,byId,click,flip,requests}=await fleet(t,saltEntry,{adapter:'sim',firstFilm:filmFrame()})
  await click('station-guide')
  await click('station-film')
  assert(!lastField(player).tour)
  assert.deepEqual(stationCalls(player).at(-1),inFilm)
  assert(!byId('station-repair'))
  await click('presentation-exit')
  assert(byId('station-guide').props.disabled)
  await click('station-repair')
  assert(!byId('film-hud'))
  assert(byId('repair-panel'))
  assert.deepEqual(stationCalls(player).at(-1),{view:'repair',guide:false})
  await click('station-film')
  assert.deepEqual(stationCalls(player).slice(-2),[{view:'normal',guide:false},inFilm])
  await click('presentation-exit')
  await click('station-work')
  assert.equal(stationCalls(player).at(-1).view,'work')
  await click('station-film')
  assert.deepEqual(stationCalls(player).slice(-2),[{view:'normal',guide:false},inFilm])
  await flip('CAR_003')
  assert(!byId('film-hud'))
  assert(!byId('presentation-save'))
  assert.equal(stationCalls(player).at(-1).view,'normal')
  await click('station-film')
  await click('presentation-exit')
  await click('station-office')
  assert(!byId('film-hud'))
  assert.equal(stationCalls(player).at(-1).view,'office')
  assert.deepEqual(requests,[])
})
for (const [why,options] of Object.entries({
  replay:{adapter:'replay'}, ingest:{adapter:'ingest'}, external:{adapter:'sim',source:'device'},
  recorded:{adapter:'sim',source:'replay'}, unknown:{adapter:'sim',adapterError:true},
  unavailable:{}, moving:{adapter:'sim',vehicles:{CAR_002:{speed:10}}}
})) test('Film deep link refuses '+why+' without sending a vehicle request',async t=>{
  const {player,byId,requests}=await fleet(t,filmEntry,options)
  assert(!stationCalls(player).some(v=>v.view==='film'))
  assert(!byId('film-hud'))
  assert(!byId('presentation-save'))
  assert.deepEqual(requests,[])
})
test('An interrupted telemetry feed cannot be reclassified as a film preview or written to on a second car',async t=>{
  const disconnect={value:false}
  const {player,byId,requests,click,streams,flip}=await fleet(t,filmEntry,{adapter:'ingest',source:'device',disconnect})
  assert(!byId('film-hud'))
  assert(byId('station-film').props.disabled)
  disconnect.value=true
  streams[0].onerror()
  await new Promise(resolve=>setTimeout(resolve,310))
  await flush()
  assert(byId('station-film').props.disabled)
  assert(byId('engine').props.disabled)
  await click('station-film')
  await click('engine')
  await flip('CAR_001')
  assert(byId('station-film').props.disabled)
  assert(byId('engine').props.disabled)
  assert(!stationCalls(player).some(v=>v.view==='film'))
  assert.deepEqual(requests,[])
})
test('Film offline preview never depends on a remote adapter or commands',async t=>{
  const {player,byId,requests,click,trace}=await fleet(t,filmEntry,{offline:true,firstFilm:filmFrame()})
  assert.deepEqual(stationCalls(player),[inFilm])
  assert(byId('film-hud'))
  await click('film-play')
  await click('film-exit')
  assert.equal(trace.filter(s=>s.startsWith('POST')).length,0)
  assert.deepEqual(requests,[])
})
test('Film entry loses an adapter race to a new shot and cannot reappear after a studio round trip',async t=>{
  const gate=Promise.withResolvers()
  const {player,byId,requests,click}=await fleet(t,filmEntry,{adapter:'sim',adapterGate:gate.promise})
  assert(byId('station-film').props['aria-busy'])
  assert(!byId('film-hud'))
  await click('station-tower')
  gate.resolve()
  await flush()
  assert.equal(stationCalls(player).at(-1).view,'tower')
  await click('scene-studio')
  await click('scene-field')
  assert(!stationCalls(player).some(v=>v.view==='film'))
  assert(!byId('film-hud'))
  assert.deepEqual(requests,[])
})
test('Film exits on telemetry takeover before ApplyState and rejects stale samples after a device loss',async t=>{
  const {player,byId,requests,click,streams}=await fleet(t,filmEntry,{adapter:'sim',firstFilm:filmFrame()})
  streams[0].push(simulator(4,{source:'device'}))
  await flush()
  assert(!byId('film-hud'))
  assert(byId('station-film').props.disabled)
  const leaves=player.calls.findIndex(([,m,data])=>m==='SetStation' && JSON.parse(data).view==='normal')
  const changed=player.calls.findIndex(([,m,data])=>m==='ApplyState' && JSON.parse(data).source==='device')
  assert(leaves>=0 && leaves<changed)
  await click('engine')
  await click('station-film')
  assert(!byId('film-hud'))
  streams[0].push(simulator(5))
  await flush()
  await click('station-film')
  assert(byId('film-hud'))
  player.emit('car-device-lost')
  player.emit('car-cinema',filmFrame(35,true,6))
  await flush()
  assert(!byId('film-hud'))
  assert(!byId('presentation-save'))
  assert.deepEqual(requests,[])
})
test('Film HUD fades without a permanent hover and touch or movement wakes the same controls',async t=>{
  const {byId,events,player}=await fleet(t,filmEntry,{adapter:'sim',firstFilm:filmFrame()})
  assert(byId('film-hud').props['data-visible'])
  await new Promise(resolve=>setTimeout(resolve,2300))
  player.emit('car-cinema',filmFrame(10,true,2))
  await flush()
  assert.equal(byId('film-hud').props['data-visible'],false)
  events.dispatchEvent(Object.assign(new Event('pointerdown'),{pointerType:'touch'}))
  await flush()
  assert(byId('film-hud').props['data-visible'])
})

const glintEntry=heliosEntry.replace('tower','glint')
const glintFrame=(time=0, playing=true)=>({time,duration:8,playing})
test('Glint binds each command to one WebGPU canvas, resets on angle and rejects unsupported reflection settings',async t=>{
  const {scene,launches,quality,requests}=setup(t,glintEntry)
  await flush()
  const a=launches[0]
  a.emit('car-metrics',{api:'WebGPU',fps:60})
  await flush()
  const g=scene.glint
  assert(g.ready.value)
  g.toggle()
  a.emit('car-glint',glintFrame(1.25))
  assert.equal(g.frame.value.time,1.25)
  quality.set({lightAngle:4})
  a.emit('car-glint',glintFrame(1.5))
  assert.equal(g.frame.value,null)
  for(const bad of [{reflectionStrength:0},{reflections:false},{tier:2}]) {
    quality.set(bad)
    await flush()
    g.toggle()
    g.seek(4)
    assert.equal(filmCalls(a).length,1)
    assert(!g.ready.value)
    quality.set({tier:3,reflections:true,reflectionStrength:1})
    await flush()
    assert(g.ready.value)
  }
  await scene.start('webgpu')
  await flush()
  const b=launches[1]
  b.emit('car-metrics',{api:'WebGPU',fps:60})
  await flush()
  assert.notEqual(a.canvas.id,b.canvas.id)
  assert.equal(a.canvas.isConnected,false)
  assert(!g.ready.value)
  scene.field.select(true)
  scene.station.select('glint')
  await flush()
  assert(g.ready.value)
  g.toggle()
  a.emit('car-glint',glintFrame(7))
  assert.equal(g.frame.value,null)
  b.emit('car-glint',glintFrame(2.5))
  assert.equal(g.frame.value.time,2.5)
  a.emit('car-glint',glintFrame(0,false))
  assert.equal(g.frame.value.time,2.5)
  assert.deepEqual(filmCalls(b),[{op:'glintPlay'}])
  assert.deepEqual(requests,[])
})
test('Glint pure suppresses the first and every successive guide draw without changing the console preference',async t=>{
  const {player,byId,click,find,requests,events}=await fleet(t,glintEntry+'&present=1&glintPlay=1',{adapter:'sim'})
  const stage=find(el=>el.props['data-station-view']==='glint')
  const clean={view:'glint',guide:false}, marked={view:'glint',guide:true}
  assert.deepEqual(stationCalls(player),[clean])
  assert.equal(stage.props['data-guide'],false)
  assert(!byId('station-guide'))
  assert.equal(stage.props['data-glint-ready'],true)
  assert.equal(byId('glint-play').parent.parent,byId('glint-hud'))
  assert.equal(byId('presentation-save').props.disabled,false)
  assert.deepEqual(filmCalls(player),[])
  await click('presentation-exit')
  assert.deepEqual(stationCalls(player),[clean,marked])
  assert.equal(stage.props['data-guide'],true)
  assert(!byId('glint-hud'))
  assert.equal(byId('glint-play').parent.parent,byId('station-glint').parent.parent)
  await click('station-pure')
  assert.deepEqual(stationCalls(player),[clean,marked,clean])
  filmKey(events,'Escape')
  await flush()
  assert.deepEqual(stationCalls(player).at(-1),marked)
  await click('station-guide')
  const count=stationCalls(player).length
  await click('station-pure')
  await click('presentation-exit')
  assert.equal(stationCalls(player).length,count)
  assert.equal(stage.props['data-guide'],false)
  assert.equal(byId('station-guide').props['aria-checked'],false)
  assert.deepEqual(requests,[])
})
test('Glint has no autoplay, acknowledges only current valid eight-second events, scrubs and explicitly replays',async t=>{
  const {player,byId,click,input,requests,find,text,dispatch}=await fleet(t,glintEntry,{adapter:'sim'})
  const stage=find(el=>el.props['data-station-view']==='glint')
  const button=()=>text(byId('glint-play')).trim()
  assert.equal(button(),'镜前运镜')
  assert.deepEqual(filmCalls(player),[])
  player.emit('car-glint',glintFrame(4))
  await click('glint-play')
  assert.deepEqual(filmCalls(player),[{op:'glintPlay'}])
  dispatch('car-glint',glintFrame(4))
  dispatch('car-glint',{...glintFrame(4),canvasId:'old'})
  for (const invalid of [{time:NaN},{time:-1},{time:8.01},{time:'2'},{playing:1},{duration:40}])
    player.emit('car-glint',{...glintFrame(),...invalid})
  player.emit('car-cinema',filmFrame(6))
  await flush()
  assert.equal(button(),'镜前运镜')
  assert.equal(stage.props['data-glint-time'],undefined)
  player.emit('car-glint',glintFrame(1.125))
  await flush()
  assert.equal(button(),'暂停')
  assert.equal(stage.props['data-glint-playing'],true)
  assert.equal(stage.props['data-glint-time'],1.125)
  assert.equal(stage.props['data-glint-duration'],8)
  await click('glint-play')
  assert.deepEqual(filmCalls(player).at(-1),{op:'glintPause'})
  assert.equal(button(),'暂停')
  player.emit('car-glint',glintFrame(1.25,false))
  player.emit('car-glint',glintFrame(1.125,true))
  await flush()
  assert.equal(button(),'重播')
  assert.equal(stage.props['data-glint-time'],1.25)
  await input('glint-time',6.5)
  assert.equal(filmCalls(player).length,2)
  await input('glint-time',6.5,'onChange')
  assert.deepEqual(filmCalls(player).at(-1),{op:'glintSeek',time:6.5})
  player.emit('car-glint',glintFrame(6.5,false))
  await flush()
  assert.equal(byId('glint-time').props.value,6.5)
  await click('glint-play')
  assert.deepEqual(filmCalls(player).at(-1),{op:'glintPlay'})
  player.emit('car-glint',glintFrame(0,true))
  player.emit('car-glint',glintFrame(8,false))
  await flush()
  assert.equal(button(),'重播')
  assert.equal(stage.props['data-glint-time'],8)
  player.emit('car-glint',glintFrame(0,false))
  player.emit('car-glint',glintFrame(6,true))
  await flush()
  assert.equal(button(),'镜前运镜')
  assert.equal(stage.props['data-glint-time'],0)
  assert.deepEqual(requests,[])
})
for(const [mode,options] of Object.entries({
  ingest:{adapter:'ingest'}, replay:{adapter:'replay'}, unknown:{adapter:'sim',adapterError:true},
  offlineGuard:{adapter:'sim',source:'device'}, unavailable:{}
})) test('Glint rejects motion for '+mode+' without blocking the static view',async t=>{
  const {player,byId,click,requests}=await fleet(t,glintEntry,options)
  await click('station-glint')
  assert.equal(stationCalls(player).at(-1).view,'glint')
  assert(!byId('glint-play'))
  assert(byId('glint-motion-hint'))
  assert.deepEqual(filmCalls(player),[])
  assert.deepEqual(requests,[])
})
test('Glint rejects a superseded approval, skips the night park and never replays across a vehicle or source change',async t=>{
  const gate=Promise.withResolvers()
  const {player,byId,click,flip,streams,requests,text}=await fleet(t,glintEntry,{adapter:'sim',adapterGate:gate.promise})
  assert(!byId('glint-play'))
  await click('station-detail')
  gate.resolve()
  await flush()
  assert(!byId('glint-play'))
  await click('station-glint')
  await click('glint-play')
  player.emit('car-glint',glintFrame(2.2))
  await click('light-night')
  assert(!byId('glint-play'))
  await click('light-day')
  player.emit('car-glint',glintFrame(2.5))
  await flush()
  assert.equal(text(byId('glint-play')).trim(),'镜前运镜')
  await click('glint-play')
  player.emit('car-glint',glintFrame(2.65))
  await flip('CAR_003')
  assert(!byId('glint-play'))
  await flip('CAR_002')
  await click('station-glint')
  player.emit('car-glint',glintFrame(3))
  await flush()
  assert.equal(text(byId('glint-play')).trim(),'镜前运镜')
  streams.at(-1).push(simulator(12,{source:'device'}))
  await flush()
  assert(!byId('glint-play'))
  assert.deepEqual(requests,[])
})
test('Glint prevents tour motion even with cinema-grade reflections',async t=>{
  const {player,byId,requests,click}=await fleet(t,glintEntry.replace('tour=0','tour=1'),{adapter:'sim'})
  assert(lastField(player).tour)
  assert(!byId('glint-play'))
  await click('field-tour')
  await click('station-glint')
  assert(byId('glint-play'))
  assert.deepEqual(filmCalls(player),[])
  assert.deepEqual(requests,[])
})
test('Glint local-only pure mode fades and disables hit testing until keyboard or touch, keeps the real motion running',async t=>{
  const {player,byId,requests,click,events,text}=await fleet(t,glintEntry+'&present=1',{offline:true})
  const hud=byId('glint-hud')
  assert(hud.props['data-visible'])
  await click('glint-play')
  player.emit('car-glint',glintFrame(1))
  await new Promise(resolve=>setTimeout(resolve,2300))
  player.emit('car-glint',glintFrame(3.3))
  await flush()
  assert.equal(hud.props['data-visible'],false)
  assert.equal(hud.props.inert,true)
  assert.equal(hud.props['aria-hidden'],true)
  filmKey(events,'Tab')
  await flush()
  assert.equal(hud.props.inert,false)
  assert.equal(hud.props['data-visible'],true)
  assert.equal(text(byId('glint-play')).trim(),'暂停')
  await new Promise(resolve=>setTimeout(resolve,2300))
  assert.equal(hud.props['data-visible'],false)
  events.dispatchEvent(Object.assign(new Event('pointerdown'),{pointerType:'touch'}))
  await flush()
  assert.equal(hud.props['data-visible'],true)
  await click('presentation-exit')
  assert.equal(text(byId('glint-play')).trim(),'暂停')
  player.emit('car-device-lost')
  player.emit('car-glint',glintFrame(6))
  await flush()
  assert(!byId('glint-play'))
  assert.deepEqual(filmCalls(player),[{op:'glintPlay'}])
  assert.deepEqual(requests,[])
})

const activeAdapter = Object.freeze({mode:'sim',ingestAuth:'disabled',replay:null})
const adapterOK = (body=activeAdapter) => ({ok:true,status:200,json:async()=>body})

for (const shot of ['film','glint']) {
  test(shot+' cold link waits for first metrics and recovers after a 200 with an interrupted body',async t=>{
    const {createConsole}=await import('./vue-host.js')
    const ui=await createConsole()
    let reads=0
    const {launches,requests}=setup(t,shot==='film'?filmEntry:glintEntry+'&present=1',{
      ui,sse:true,adapterRead:({cache,mode,redirect,signal})=>{
        reads++
        assert.deepEqual([cache,mode,redirect,signal.aborted],['no-store','same-origin','error',false])
        if(reads===1) return {...adapterOK(),json:async()=>{throw new DOMException('Cold frame','AbortError')}}
        return adapterOK()
      }
    })
    await flush()
    const player=launches[0]
    assert.equal(reads,0)
    assert(!ui.byId('glint-play') && !ui.byId('film-hud'))
    player.emit('car-metrics',{api:'WebGPU',fps:1})
    await flush()
    assert.equal(reads,2)
    assert(ui.byId(shot==='film'?'film-hud':'glint-play'))
    assert.deepEqual(stationCalls(player),[{view:shot,guide:false}])
    assert.deepEqual(requests,[])
  })
  test(shot+' adapter retry cannot authorise a late reply after cancellation',async t=>{
    let reads=0, waiting
    const gate=Promise.withResolvers()
    const {player,byId,click,requests}=await fleet(t,shot==='film'?filmEntry:glintEntry,{
      adapterRead:({signal})=>{
        if(++reads===1) throw new DOMException('Timed out','TimeoutError')
        waiting=signal
        return gate.promise
      }
    })
    assert.equal(reads,2)
    assert.equal(waiting.aborted,false)
    await click('station-focus')
    assert.equal(waiting.aborted,true)
    gate.resolve(adapterOK())
    await flush()
    assert.equal(stationCalls(player).at(-1).view,'focus')
    assert(!byId('glint-play') && !byId('film-hud'))
    assert.deepEqual(requests,[])
  })
  test(shot+' adapter read stops at two network failures and never assumes approval',async t=>{
    let reads=0
    const {byId,requests}=await fleet(t,shot==='film'?filmEntry:glintEntry,{
      adapterRead:()=>{reads++;throw new TypeError('Network failed')}
    })
    assert.equal(reads,2)
    assert(!byId('glint-play') && !byId('film-hud'))
    assert.deepEqual(requests,[])
  })
  for (const [reason,res] of Object.entries({
    ingest:adapterOK({...activeAdapter,ingestAuth:'loopback-token'}),
    replay:adapterOK({...activeAdapter,replay:{active:true}}),
    invalid:{...adapterOK(),json:async()=>{throw new SyntaxError('invalid JSON')}},
    status:{ok:false,status:403}
  })) test(shot+' adapter rejects '+reason+' immediately, with no retry',async t=>{
    let reads=0
    const {byId,requests}=await fleet(t,shot==='film'?filmEntry:glintEntry,{
      adapterRead:()=>++reads===1?res:adapterOK()
    })
    assert.equal(reads,1)
    assert(!byId('glint-play') && !byId('film-hud'))
    assert.deepEqual(requests,[])
  })
  test(shot+' late car GET must precede adapter approval and an external takeover cancels the read',async t=>{
    const initial=Promise.withResolvers(),gate=Promise.withResolvers()
    let reads=0, pending
    const {player,byId,streams,requests}=await fleet(t,shot==='film'?filmEntry:glintEntry,{
      defer:{CAR_002:initial.promise},
      adapterRead:({signal})=>{reads++;pending=signal;return gate.promise}
    })
    assert.equal(reads,0)
    assert.deepEqual(stationCalls(player),[])
    initial.resolve()
    await flush()
    assert.equal(reads,1)
    streams.at(-1).push(simulator(14,{source:'device'}))
    await flush()
    assert(pending.aborted)
    gate.resolve(adapterOK())
    await flush()
    assert.equal(reads,1)
    assert(!byId('glint-play') && !byId('film-hud'))
    assert.deepEqual(requests,[])
  })
}
test('Only one new approval on a manual switch from glint to film',async t=>{
  let reads=0
  const {byId,click,requests}=await fleet(t,glintEntry,{
    adapterRead:()=>{reads++;return adapterOK()}
  })
  assert(byId('glint-play'))
  assert.equal(reads,1)
  await click('station-film')
  assert(byId('film-hud'))
  assert.equal(reads,2)
  assert.deepEqual(requests,[])
})
test('Repair keeps the independent parked pickup gate and never falls back to simulator control on a late replay',async t=>{
  let reads=0
  const initial=Promise.withResolvers()
  const {player,byId,click,requests}=await fleet(t,repairEntry,{
    source:'replay',defer:{CAR_002:initial.promise},adapterRead:()=>{reads++;return adapterOK()}
  })
  assert.deepEqual(stationCalls(player),[])
  initial.resolve()
  await flush()
  await click('station-repair')
  assert(!byId('repair-panel'))
  assert.equal(reads,0)
  assert.deepEqual(requests,[])
})
test('Autumn adapter requires a real response and an unknown endpoint cannot arm the tour',async t=>{
  let reads=0
  const {player,requests}=await fleet(t,'?renderer=webgpu&scene=autumn&tour=1&intro=1',{
    adapterRead:()=>{reads++;return {ok:false,status:404}}
  })
  assert.equal(reads,1)
  assert.equal(lastField(player).tour,false)
  assert(!lastField(player).intro)
  assert.deepEqual(requests,[])
})

// Real Vue render + the production bridge, with a controllable main thread,
// independent rendering signal and explicit player acknowledgements.
const seekTo = time=>({op:'seek',time})
const rendered = n=>({tier:3,resolve:true,frameCount:n,passes:n-2})
async function opening(t, search=filmEntry, opts={}) {
  const marks=[], pending=new Map()
  let time=15826, id=0
  const prep={baseline:rendered(3),doc:new EventTarget(),clock:{
    performance:{now:()=>time,mark:n=>marks.push([n,time])},
    requestAnimationFrame:fn=>{pending.set(++id,fn);return id},
    cancelAnimationFrame:n=>pending.delete(n)
  }}
  const ui=await fleet(t,search,{adapter:'sim',firstFilm:filmFrame(),...opts,prep:{...prep,...opts.prep}})
  const {emit}=ui.player
  const stage=()=>ui.find(el=>el.props['data-station-view']==='film')?.props
  const pulse=async (cue=0,ms=128,playing=false,shot=1+[7,13,20,26,33].filter(v=>cue>=v).length)=>{
    time+=ms
    emit('car-cinema',filmFrame(cue,playing,shot))
    await flush()
  }
  const raf=async ()=>{
    time+=16
    const next=[...pending.values()]
    pending.clear()
    for (const cb of next)cb(time)
    await flush()
  }
  async function held(cue, count=3, ms=128) {
    for(let i=0;i<count;i++) await pulse(cue,ms)
  }
  async function settle(cue=0) {
    await pulse(cue,1)
    await pulse(cue)
    await raf()
    assert(ui.byId('film-prep'))
    await raf()
  }
  async function second() {
    await pulse(0,0)
    emit('car-cinema-render',rendered(13))
    await held(0)
    assert.equal(stage()['data-film-phase'],'mirrors')
    await pulse(7.05,0)
  }
  return {...ui,pulse,held,stage,marks,raf,second,settle,latest:()=>time,commands:()=>filmCalls(ui.player)}
}
test('First viewing gates both paused shots on real Resolve progression and uninterrupted player reports', async t=>{
  const {commands,stage,player,dispatch,pulse,held,settle,latest,byId,marks,requests}=await opening(t)
  assert.deepEqual(commands(),[seekTo(0)])
  assert(byId('film-prep') && !byId('film-hud') && !byId('presentation-save'))
  assert.equal(stage()['data-film-prepare-ms'],15826)
  assert.equal(stage()['data-film-preparing'],true)
  assert.equal(stage()['data-film-start-ms'],null)
  await pulse(0,1)
  await pulse(0,1064)
  await pulse(0,229)
  await held(0,4)
  dispatch('car-cinema-render',{...rendered(1000),canvasId:'retired'})
  player.emit('car-cinema-render',{...rendered(14),passes:1})
  await held(0,2)
  assert.deepEqual(commands(),[seekTo(0)])
  player.emit('car-cinema-render',rendered(15))
  await flush()
  assert.deepEqual(commands(),[seekTo(0),seekTo(7.05)])
  await pulse(7.05,1)
  await pulse(7.05,2204)
  player.emit('car-cinema-render',rendered(23))
  await pulse(7.05,221)
  await held(7.05,4)
  assert.equal(commands().length,2)
  await pulse(7.05)
  assert.equal(stage()['data-film-phase'],'return')
  assert.deepEqual(commands(),[seekTo(0),seekTo(7.05),seekTo(0)])
  await pulse(7.05) // delayed second-shot heartbeat
  assert(byId('film-prep') && !byId('film-hud'))
  await settle()
  assert.deepEqual(commands().at(-1),{op:'play'})
  assert(byId('film-prep') && !byId('film-hud'))
  await pulse(0,1,true)
  assert(!byId('film-prep') && byId('film-hud').props['data-visible'])
  assert.equal(stage()['data-film-playing'],true)
  assert.equal(stage()['data-film-start-ms'],latest())
  assert.equal(stage()['data-film-phase'],'showing')
  assert.equal(stage()['data-film-prep-result'],'prepared')
  assert.deepEqual(marks.map(([n])=>n),['cinema-preparing','cinema-tower','cinema-mirrors','cinema-return','cinema-showing'])
  assert.deepEqual(requests,[])
})
test('First viewing skip never exposes second shot or plays without a first-frame acknowledgement',async t=>{
  const {second,click,commands,pulse,settle,stage,byId,requests}=await opening(t)
  await second()
  await click('film-prep-skip')
  assert.deepEqual(commands().at(-1),seekTo(0))
  await pulse(7.05)
  assert(byId('film-prep'))
  await settle()
  assert.deepEqual(commands().at(-1),{op:'play'})
  await pulse(7.05,1,true)
  assert(byId('film-prep'))
  await pulse(0,1,true)
  assert.equal(stage()['data-film-prep-result'],'skipped')
  assert.equal(stage()['data-film-time'],0)
  assert.deepEqual(requests,[])
})
test('First viewing manual seek supersedes a pending release; delayed warm samples must not leak into the HUD',async t=>{
  const {second,click,pulse,raf,commands,stage,byId,events}=await opening(t)
  await second()
  await click('film-prep-skip')
  await pulse(0)
  await pulse(0)
  await raf()
  filmKey(events,'5')
  await raf()
  assert.deepEqual(commands().at(-1),seekTo(26))
  await pulse(26)
  await pulse(26)
  await pulse(7.05)
  await raf()
  await raf()
  assert.equal(stage()['data-film-phase'],'positioned')
  assert.equal(stage()['data-film-time'],26)
  assert.equal(stage()['data-film-playing'],false)
  assert(byId('film-hud'))
  assert(!commands().some(x=>x.op==='play'))
  await click('film-play')
  assert.deepEqual(commands().at(-1),{op:'play'})
})
test('First viewing clean manual cut works on screen and cannot be overridden by a stale queued mirror cue',async t=>{
  const {player,byId,pulse,held,settle,commands,stage}=await opening(t)
  await pulse(0)
  await held(0)
  player.emit('car-cinema-render',rendered(10))
  byId('film-prep-shot-3').props.onClick()
  await flush()
  assert.deepEqual(commands(),[seekTo(0),seekTo(13)])
  await settle(13)
  assert.equal(stage()['data-film-phase'],'positioned')
  assert.equal(stage()['data-film-time'],13)
})
test('First viewing timeout returns to the first shot under cover; only a real sample starts the film',async t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const {second,settle,pulse,commands,stage,byId}=await opening(t)
  await second()
  t.mock.timers.tick(7000)
  await flush()
  assert.deepEqual(commands().at(-1),seekTo(0))
  assert(byId('film-prep'))
  await settle()
  assert.equal(stage()['data-film-start-ms'],null)
  await pulse(0,1,true)
  assert.equal(stage()['data-film-prep-result'],'limit')
  t.mock.timers.tick(9000)
  assert(!byId('film-prep') && byId('film-hud'))
})
test('First viewing no reply can never leave a modal or start a wrong shot after the hard cap',async t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const {second,commands,player,pulse,byId,requests}=await opening(t)
  await second()
  t.mock.timers.tick(7000)
  await flush()
  t.mock.timers.tick(1501)
  await pulse(0)
  assert.equal(stationCalls(player).at(-1).view,'normal')
  assert(!byId('film-prep') && !byId('film-hud'))
  assert(!commands().some(x=>x.op==='play'))
  assert.deepEqual(requests,[])
})
for(const mode of ['exit','escape','pagehide','visibility','telemetry','replay','device','switch']) {
  test('First viewing aborts before an in-flight release on '+mode,async t=>{
    const {events,player,commands,streams,flip,raf,pulse,second,click,byId,requests,stage}=await opening(t)
    await second()
    await click('film-prep-skip')
    await pulse(0)
    await pulse(0)
    await raf()
    if (mode==='exit') await click('film-prep-exit')
    if (mode==='escape') filmKey(events,'Escape')
    if (mode==='pagehide') events.dispatchEvent(new Event('pagehide'))
    if (mode==='visibility') {document.hidden=true; document.dispatchEvent(new Event('visibilitychange'))}
    if (mode==='telemetry' || mode==='replay') streams[0].push(simulator(9,{source:mode==='telemetry'?'device':'replay'}))
    if (mode==='device') player.emit('car-device-lost')
    if (mode==='switch') await flip('CAR_003')
    await raf()
    await pulse(7.05)
    await pulse(0,1,true)
    assert(!byId('film-prep') && !byId('film-hud'))
    assert(!commands().some(x=>x.op==='play'))
    assert.deepEqual(requests,[])
    if (mode==='exit' || mode==='escape') {
      await click('station-film')
      assert(byId('film-hud') && !byId('film-prep'))
      assert.equal(stage()['data-film-start-ms'],null)
      assert.equal(stage()['data-film-phase'],'off')
    }
  })
}
for(const [scenario,search,opts,expected] of [
  ['explicit cue',filmEntry+'&filmTime=7.05',{},[seekTo(7.05)]],
  ['explicit zero',filmEntry+'&filmTime=0',{},[seekTo(0)]],
  ['malformed cue',filmEntry+'&filmTime=',{},[]],
  ['opt out',filmEntry+'&filmWarm=0',{},[]],
  ['console',filmEntry.replace('present=1','present=0'),{},[]],
  ['glint',filmEntry.replace('view=film','view=glint'),{},[]],
  ['outside cinema',filmEntry.replace('quality=cinema','quality=ultra'),{},[]],
  ['offline',filmEntry,{offline:true},[]],
  ['real source',filmEntry,{source:'device'},[]],
  ['replay',filmEntry,{adapter:'replay'},[]],
  ['no Resolve',filmEntry,{prep:{baseline:{...rendered(3),resolve:false}}},[]]
]) test('First viewing bypass leaves '+scenario+' unchanged',async t=>{
  const {byId,requests,commands}=await opening(t,search,opts)
  assert(!byId('film-prep'))
  assert.deepEqual(commands(),expected)
  assert.deepEqual(requests,[])
})

// Cover the actual HUD and presentation event paths after warmup and manual entry.
// A simulated second canvas and PNG header exercise routing, not pixel quality.
function qaCanvas(ui,{empty=false}={}) {
  const {events,player,byId}=ui
  const source=player.canvas
  const runtime=player.player.Module
  const reports=[]
  const original=document.createElement
  const previous=()=>431
  source.closest=selector=>{
    assert.equal(selector,'.stage')
    const props=ui.find(el=>el.props['data-status']==='unity').props
    return {dataset:{api:props['data-api'],status:props['data-status']}}
  }
  let drawn=0
  runtime.canvas=source
  runtime.carTwinInput={live:()=>true,presenting:true}
  runtime.postMainLoop=previous
  const png=()=>{
    const h=Buffer.alloc(40)
    h.write('89504e470d0a1a0a0000000d49484452','hex')
    h.writeUInt32BE(source.width,16); h.writeUInt32BE(source.height,20)
    return new Blob([h],{type:'image/png'})
  }
  document.createElement=type=>{
    if(type!=='canvas')return original(type)
    const copy=original(type)
    copy.getContext=kind=>{
      assert.equal(kind,'2d')
      return {
        drawImage(canvas,x,y){
          assert.equal(canvas,source)
          assert.deepEqual([x,y,copy.width,copy.height],[0,0,source.width,source.height])
          drawn++
        },
        getImageData:()=>({data:new Uint8ClampedArray([87,19,4,255,87,19,empty?4:5,255])})
      }
    }
    copy.toBlob=(cb,type)=>{assert.equal(type,'image/png');cb(png())}
    return copy
  }
  events.addEventListener('car-cinema-save',e=>reports.push(e.detail))
  function click() {
    assert.equal(byId('presentation-save').props.disabled,false)
    byId('presentation-save').props.onClick({isTrusted:false})
    assert.equal(runtime.postMainLoop,previous)
    byId('presentation-save').props.onClick({isTrusted:true})
    assert.notEqual(runtime.postMainLoop,previous)
  }
  async function copy() {
    assert.equal(runtime.postMainLoop(),431)
    assert.equal(runtime.postMainLoop,previous)
    await flush()
  }
  function verify(kind) {
    assert.equal(drawn,1)
    assert.equal(ui.downloads.length,1)
    assert.equal(reports.length,1)
    const r=reports[0]
    assert(r.ok && r.requestId>=1)
    assert.deepEqual([r.source,r.canvasId,r.width,r.height],[kind,source.id,source.width,source.height])
    assert.deepEqual(ui.requests,[])
    if(kind==='canvas')assert(!player.calls.some(([,m])=>m==='RequestCapture'))
  }
  return {reports,click,copy,verify,png,restored:()=>runtime.postMainLoop===previous}
}
for(const mode of ['prewarmed','skipped','manual','fixed S05','pure glint']) {
  test('Merged preview capture after '+mode,async t=>{
    const search=mode==='fixed S05'?filmEntry+'&filmTime=26.125':mode==='pure glint'?glintEntry+'&present=1':filmEntry
    const ui=await opening(t,search)
    const {byId,commands,stage,pulse,second,player}=ui
    const capture=qaCanvas(ui)
    if (mode==='fixed S05') {
      assert.deepEqual(commands(),[seekTo(26.125)])
      await pulse(26.125)
      assert.equal(stage()['data-film-playing'],false)
    } else if (mode==='pure glint') {
      assert(!byId('film-prep') && byId('glint-play'))
      assert.deepEqual(commands(),[])
    } else {
      assert(!byId('presentation-save'))
      await second()
      if (mode==='prewarmed') {
        player.emit('car-cinema-render',rendered(22))
        await ui.held(7.05)
      } else if (mode==='skipped') await ui.click('film-prep-skip')
      else await ui.click('film-prep-shot-5')
      await ui.settle(mode==='manual'?26:0)
      if(mode!=='manual')await pulse(0,1,true)
      assert.equal(stage()['data-film-phase'],mode==='manual'?'positioned':'showing')
    }
    const seq=commands()
    capture.click()
    await capture.copy()
    capture.verify('canvas')
    assert.deepEqual(commands(),seq)
  })
}
test('Merged preview blank frame falls back once to native capture after a fixed S05 cue',async t=>{
  const ui=await opening(t,filmEntry+'&filmTime=26.125')
  await ui.pulse(26.125)
  const c=qaCanvas(ui,{empty:true})
  c.click()
  await c.copy()
  const fallback=ui.player.calls.filter(([,m])=>m==='RequestCapture')
  assert.equal(fallback.length,1)
  const {width,height}=ui.player.canvas
  ui.player.emit('car-capture',{width,height,requestId:+fallback[0][2],blob:c.png()})
  await flush()
  c.verify('engine')
})
test('Merged preview user exit cancels and restores the pending copy after manual positioning', async t=>{
  const ui=await opening(t)
  await ui.second()
  await ui.click('film-prep-shot-5')
  await ui.settle(26)
  const c=qaCanvas(ui)
  c.click()
  await ui.click('film-exit')
  assert(c.restored())
  assert.equal(c.reports.length,1)
  assert.equal(c.reports[0].ok,false)
  assert.deepEqual(ui.downloads,[])
  assert.deepEqual(ui.requests,[])
})

const repairSample=(time,playing=false,camera='auto')=>sample({
  time,playing,camera,stage:[5,9,13,14.4,16.1,18,23.4].filter(t=>time>=t).length,
  angle:time>=16.1?90:0,engaged:time>=14.4&&time<=16.35,reset:time>=16.1
})
async function repairClient(t,search=repairEntry,opts={}) {
  const marks=[],pending=new Map()
  let time=59336,id=0,reads=0
  const prep={baseline:rendered(4250),doc:new EventTarget(),clock:{
    performance:{now:()=>time,mark:name=>marks.push(name)},
    requestAnimationFrame:fn=>{pending.set(++id,fn);return id},
    cancelAnimationFrame:n=>pending.delete(n)
  }}
  const ui=await fleet(t,search,{adapterRead:()=>{reads++;return adapterOK()},...opts,prep:{...prep,...opts.prep}})
  const {emit}=ui.player
  async function raf(){
    time+=16
    const run=[...pending.values()]
    pending.clear()
    for (const cb of run)cb(time)
    await flush()
  }
  async function tick(at,delay=94,playing=false,camera='auto'){
    time+=delay
    emit('car-repair',repairSample(at,playing,camera))
    await flush()
  }
  async function render(n){emit('car-cinema-render',rendered(n));await flush()}
  async function begin(){
    await tick(.029,0,true)
    assert(ui.byId('repair-prep'))
    assert.deepEqual(repairCalls(ui.player),[])
    await raf()
    assert.deepEqual(repairCalls(ui.player),[seekTo(6.65)])
  }
  async function settle(at=0,camera='auto'){
    await tick(at,16,false,camera)
    await tick(at,94,false,camera)
    await raf()
    assert(ui.byId('repair-prep'))
    await raf()
  }
  return {...ui,raf,tick,render,begin,settle,marks,reads:()=>reads,now:()=>time,
    stage:()=>ui.find(e=>e.props['data-station-view']==='repair')?.props,commands:()=>repairCalls(ui.player)}
}
test('Bed prep single hidden pose survives two stalls, waits for tagged Resolve progress and genuine returned playback',async t=>{
  const {stage,begin,tick,render,settle,commands,marks,reads,now,click,byId,requests,dispatch,text}=await repairClient(t,repairEntry.replace('view=repair','view=site'))
  await click('station-repair')
  await begin()
  assert.equal(stage()['data-repair-prepare-ms'],59336)
  assert.equal(stage()['data-repair-cue'],6.65)
  assert.equal(stage()['data-repair-phase'],'bed')
  assert.equal(stage()['data-repair-preparing'],true)
  assert.equal(stage()['data-repair-start-ms'],null)
  assert.equal(reads(),1)
  await tick(6.65,22)
  await render(4251) // same tick, no evidence of the bed being drawn yet
  await tick(6.65,3064.6)
  await tick(6.65)
  await tick(6.65,523.8)
  await tick(6.65)
  await tick(6.65)
  await tick(6.65)
  await tick(6.65)
  dispatch('car-cinema-render',{...rendered(5500),canvasId:'retired'})
  await tick(16.3) // an unrelated stale green pilot must not enter the UI
  assert.equal(stage()['data-repair-stage'],undefined)
  assert.equal(stage()['data-repair-reset'],undefined)
  assert(!text(byId('repair-status')).includes('已复位'))
  assert.deepEqual(commands(),[seekTo(6.65)])
  await render(4773)
  assert.deepEqual(commands(),[seekTo(6.65),seekTo(0)])
  await tick(6.65)
  await settle()
  assert.deepEqual(commands().at(-1),{op:'play'})
  assert(byId('repair-prep'))
  await tick(.023,21,true)
  assert(!byId('repair-prep'))
  assert.equal(stage()['data-repair-start-ms'],Math.round(now()))
  assert.equal(stage()['data-repair-phase'],'showing')
  assert.equal(stage()['data-repair-prep-result'],'prepared')
  assert.equal(stage()['data-repair-reset'],false)
  assert.equal(stage()['data-repair-stage'],0)
  assert.deepEqual(marks,['repair-checking','repair-bed','repair-return','repair-settle','repair-play','repair-showing'])
  await tick(16.2,20,true)
  assert.equal(stage()['data-repair-reset'],true)
  await tick(24,16,true)
  await tick(.02,2100,true)
  await click('repair-replay')
  assert.deepEqual(commands().at(-1),{op:'replay'})
  await click('repair-exit')
  await click('station-repair')
  await tick(.03,19,true)
  assert(!byId('repair-prep'))
  assert.equal(reads(),1)
  assert.deepEqual(requests,[])
})
test('Bed prep direct entry only after rendering the first real WebGPU frame',async t=>{
  const {stage,tick,render,raf,reads,commands}=await repairClient(t,repairEntry,{prep:{baseline:rendered(2)}})
  await tick(.1,0,true)
  await tick(.2,8850,true)
  assert.equal(reads(),0)
  assert.equal(stage()['data-repair-phase'],'off')
  await render(3)
  await raf()
  assert.equal(reads(),1)
  assert.deepEqual(commands(),[seekTo(6.65)])
})
test('Bed prep film-to-repair uses no extra simulation read before the first repair demand',async t=>{
  const ui=await repairClient(t,filmEntry,{firstFilm:filmFrame()})
  assert.equal(ui.reads(),1)
  await ui.click('film-prep-exit')
  await ui.click('station-repair')
  await ui.begin()
  assert.equal(ui.reads(),2)
  for(let i=0;i<5;i++) await ui.tick(6.65)
  await ui.render(4877)
  assert.deepEqual(ui.commands(),[seekTo(6.65),seekTo(0)])
  assert(!ui.marks.includes('repair-wide'))
  assert.deepEqual(ui.requests,[])
})

for(const action of ['skip','orbit','wheel','camera','pause','replay','seek','camera-after-seek']){
  test('Bed prep manual '+action+' cancels the probe and cannot be overwritten by delayed samples',async t=>{
    const {begin,tick,commands,click,input,byId,find,stage,settle,requests}=await repairClient(t)
    await begin()
    await tick(6.65)
    if(action==='skip')await click('repair-prep-skip')
    if(action==='orbit'||action==='wheel'){
      const viewport=find(el=>el.props.class==='viewport')
      viewport.props[action==='orbit'?'onPointerdownCapture':'onWheelCapturePassive']({})
    }
    if(action==='pause')await click('repair-play')
    if(action==='replay')await click('repair-replay')
    const cue=action.includes('seek')?16.2:0
    const camera=action.startsWith('camera')?'tool':'auto'
    if(cue)await input('repair-time',cue)
    if(camera==='tool')await click('repair-tool')
    assert.deepEqual(commands().at(-1),seekTo(cue))
    await tick(6.65)
    assert(byId('repair-prep'))
    await settle(cue,camera)
    if(cue || action==='pause'){
      assert.equal(stage()['data-repair-playing'],false)
      assert.equal(stage()['data-repair-reset'],cue>16)
      assert(!commands().some(x=>x.op==='play'))
    }else{
      assert.deepEqual(commands().at(-1),{op:'play'})
      await tick(.05,25,true,camera)
    }
    assert.equal(stage()['data-repair-camera'],camera)
    assert.equal(stage()['data-repair-prep-result'],action==='skip'?'skipped':'manual')
    assert(!byId('repair-prep'))
    assert.deepEqual(requests,[])
  })
}
for(const action of ['exit','escape','loss','telemetry','replay','vehicle','scene','pagehide','hidden']){
  test('Bed prep abort on '+action+' invalidates queued release and does not write telemetry',async t=>{
    const {begin,player,tick,commands,click,byId,streams,events,flip,requests,raf}=await repairClient(t)
    await begin()
    await click('repair-prep-skip')
    await tick(0)
    await tick(0)
    await raf()
    if(action==='exit')await click('repair-exit')
    if(action==='escape')filmKey(events,'Escape')
    if(action==='loss')player.emit('car-device-lost')
    if(action==='telemetry'||action==='replay'){
      streams[0].push(simulator(0,{source:'device'}))
      await flush()
      assert(byId('repair-prep'))
      streams[0].push(simulator(4,{source:action==='telemetry'?'device':'replay'}))
    }
    if(action==='vehicle')await flip('CAR_003')
    if(action==='scene')await click('scene-studio')
    if(action==='pagehide')events.dispatchEvent(new Event('pagehide'))
    if(action==='hidden'){document.hidden=true;document.dispatchEvent(new Event('visibilitychange'))}
    await raf()
    await tick(6.65)
    assert(!byId('repair-prep'))
    assert(!byId('repair-panel'))
    assert(!commands().some(x=>x.op==='play'))
    assert.deepEqual(requests,[])
    if(action==='telemetry'||action==='replay'){
      const normal=player.calls.findIndex(([,m,s])=>m==='SetStation'&&JSON.parse(s).view==='normal')
      const live=player.calls.findIndex(([,m,s])=>m==='ApplyState'&&JSON.parse(s).seq===4)
      assert(normal>=0 && live>normal)
    }
  })
}
test('Bed prep in pure mode cannot save a hidden pose, and genuine save returns after release',async t=>{
  const ui=await repairClient(t,repairEntry+'&present=1')
  const {begin,byId,click,player,settle,tick,requests}=ui
  await begin()
  assert(byId('repair-prep-exit'))
  assert.equal(byId('presentation-save').props.disabled,true)
  byId('presentation-save').props.onClick({isTrusted:true})
  assert(!player.calls.some(([,m])=>m==='RequestCapture'))
  await click('repair-prep-skip')
  await settle()
  await tick(.033,30,true)
  const c=qaCanvas(ui)
  c.click()
  await c.copy()
  c.verify('canvas')
  assert.deepEqual(requests,[])
})
test('Bed prep upper bounds give a recovery seek and then force exit without an acknowledgement',async t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const {begin,commands,byId,player,stage}=await repairClient(t)
  await begin()
  t.mock.timers.tick(6201)
  await flush()
  assert.equal(stage()['data-repair-prep-result'],'limit')
  assert.deepEqual(commands(),[seekTo(6.65),seekTo(0)])
  t.mock.timers.tick(1800)
  await flush()
  assert(!byId('repair-prep') && !byId('repair-panel'))
  assert.equal(stationCalls(player).at(-1).view,'normal')
})
for(const [mode,url,options] of [
  ['explicit bypass',repairEntry+'&repairWarm=0',{}],
  ['unsupported renderer report',repairEntry,{prep:{baseline:{...rendered(10),resolve:false}}}],
  ['non-cinema',repairEntry.replace('cinema','ultra'),{}],
  ['real source',repairEntry,{source:'device'}],
  ['offline preview',repairEntry,{offline:true}],
  ['rejected adapter',repairEntry,{adapterRead:()=>({ok:true,json:async()=>({mode:'replay'})})}],
  ['external input',repairEntry,{adapterRead:()=>({ok:true,json:async()=>({mode:'sim',ingestAuth:'loopback-token'})})}],
  ['late first sample',repairEntry,{}]
]) test('Bed prep bypass without seek for '+mode,async t=>{
  const {commands,byId,requests,tick,raf,reads}=await repairClient(t,url,options)
  await tick(mode==='late first sample'?1.5:.029,0,true)
  await raf()
  assert(!byId('repair-prep'))
  assert.deepEqual(commands(),[])
  assert.equal(reads(),0)
  assert.deepEqual(requests,[])
})
test('Bed prep user seek wins over a late adapter, even before the first control command',async t=>{
  const gate=Promise.withResolvers()
  const {tick,raf,input,commands,byId}=await repairClient(t,repairEntry,{adapterRead:()=>gate.promise})
  await tick(.04,1,true)
  await input('repair-time',14.8)
  gate.resolve(adapterOK())
  await flush()
  await raf()
  assert.deepEqual(commands(),[seekTo(14.8)])
  assert(!byId('repair-prep'))
})

const selectLens=camera=>({op:'camera',camera})
const coldCues=[seekTo(6.65),selectLens('wide')]
async function directWide(t,search=repairEntry) {
  const ui=await repairClient(t,search)
  await ui.begin()
  for(let i=0;i<5;i++)await ui.tick(6.65)
  await ui.render(4600)
  assert.deepEqual(ui.commands(),coldCues)
  assert.equal(ui.stage()['data-repair-phase'],'wide')
  assert.equal(ui.stage()['data-repair-preparing'],true)
  assert.equal(ui.stage()['data-repair-camera'],undefined)
  assert.equal(ui.stage()['data-repair-reset'],undefined)
  assert(ui.byId('repair-prep'))
  return ui
}
test('Wide prep cold direct reuses a pre-latch time, correct lens and Resolve before visible returned playback',async t=>{
  const {stage,tick,render,settle,commands,marks,reads,byId,requests,dispatch,text}=await directWide(t)
  await tick(6.65,16,false,'wide')
  await tick(6.65,1674.8,false,'wide')
  await render(4600)
  for(let i=0;i<6;i++)await tick(6.65,94,false,'auto')
  await tick(23.1,94,false,'wide')
  dispatch('car-cinema-render',{...rendered(4900),canvasId:'retired'})
  assert.equal(stage()['data-repair-reset'],undefined)
  assert(!text(byId('repair-status')).includes('已复位'))
  await render(4800)
  assert.deepEqual(commands(),coldCues)
  for(let i=0;i<5;i++)await tick(6.65,94,false,'wide')
  assert.deepEqual(commands(),[...coldCues,selectLens('auto'),seekTo(0)])
  await tick(0,20,false,'wide')
  await tick(6.65,94,false,'wide')
  assert.equal(stage()['data-repair-phase'],'return')
  await settle()
  assert.deepEqual(commands().at(-1),{op:'play'})
  await tick(.035,27,true,'wide')
  assert(byId('repair-prep'))
  await tick(.065,30,true)
  assert(!byId('repair-prep'))
  assert.equal(stage()['data-repair-camera'],'auto')
  assert.equal(stage()['data-repair-reset'],false)
  assert.equal(stage()['data-repair-stage'],0)
  assert.equal(stage()['data-repair-prep-result'],'prepared')
  assert.deepEqual(marks,['repair-checking','repair-bed','repair-wide','repair-return','repair-settle','repair-play','repair-showing'])
  assert.equal(reads(),1)
  assert.deepEqual(requests,[])
})
for(const action of ['skip','orbit','wheel','pause','replay','tool','wide','auto','bed','seek','seek-then-camera']){
  test('Wide prep Acknowledges '+action+' with no stale pose or camera overrides',async t=>{
    const {tick,click,commands,stage,byId,input,find,settle,requests}=await directWide(t)
    await tick(6.65,90,false,'wide')
    const cue=action.startsWith('seek')?14.9:0
    const pick=['auto','wide','bed','tool'].includes(action)
    let camera=pick?action:'auto'
    if(action==='skip')await click('repair-prep-skip')
    if(action==='pause')await click('repair-play')
    if(action==='replay')await click('repair-replay')
    if(action==='orbit'||action==='wheel'){
      const host=find(el=>el.props.class==='viewport')
      host.props[action==='orbit'?'onPointerdownCapture':'onWheelCapturePassive']({})
    }
    if(cue)await input('repair-time',cue)
    if(pick)await click('repair-'+action)
    if(action==='seek-then-camera'){camera='tool';await click('repair-tool')}
    assert.deepEqual(commands().at(-1),seekTo(cue))
    assert.deepEqual(commands().filter(c=>c.op==='camera').at(-1),selectLens(camera))
    await tick(6.65,93,false,'wide')
    await settle(cue,camera)
    if(!cue && action!=='pause'){
      assert.deepEqual(commands().at(-1),{op:'play'})
      await tick(.022,20,true,camera)
    } else assert(!commands().some(c=>c.op==='play'))
    assert(!byId('repair-prep'))
    assert.equal(stage()['data-repair-camera'],camera)
    assert.equal(stage()['data-repair-reset'],false)
    assert.equal(stage()['data-repair-prep-result'],action==='skip'?'skipped':'manual')
    assert.deepEqual(requests,[])
  })
}
for(const action of ['device','replay','another vehicle','exit','pagehide','canvas lost']){
  test('Wide prep cancels on '+action+' without camera restore or seek after invalidation',async t=>{
    const {tick,raf,click,streams,events,player,commands,byId,requests,flip}=await directWide(t)
    await tick(6.65,19,false,'wide')
    if(action==='exit')await click('repair-exit')
    if(action==='another vehicle')await flip('CAR_003')
    if(action==='device'||action==='replay')streams[0].push(simulator(7,{source:action}))
    if(action==='pagehide')events.dispatchEvent(new Event('pagehide'))
    if(action==='canvas lost')player.emit('car-device-lost')
    await raf()
    await tick(6.65,111,false,'wide')
    assert.deepEqual(commands(),coldCues)
    assert(!byId('repair-prep') && !byId('repair-panel'))
    assert.deepEqual(requests,[])
  })
}
test('Wide prep pure mode still forbids capture until the actual restored pose',async t=>{
  const ui=await directWide(t,repairEntry+'&present=1')
  const {byId,click,player,settle,tick,requests}=ui
  assert.equal(byId('presentation-save').props.disabled,true)
  byId('presentation-save').props.onClick({isTrusted:true})
  assert(!player.calls.some(([,m])=>m==='RequestCapture'))
  await click('repair-prep-skip')
  await settle()
  await tick(.033,30,true)
  const c=qaCanvas(ui)
  c.click()
  await c.copy()
  c.verify('canvas')
  assert.deepEqual(requests,[])
})
test('Wide prep adds a bounded recovery window only after a successful bed probe',async t=>{
  t.mock.timers.enable({apis:['setTimeout']})
  const {begin,tick,render,commands,byId,stage}=await repairClient(t)
  await begin()
  t.mock.timers.tick(5120)
  for(let i=0;i<5;i++)await tick(6.65)
  await render(4650)
  t.mock.timers.tick(3599)
  await flush()
  assert.deepEqual(commands(),coldCues)
  t.mock.timers.tick(2)
  await flush()
  assert.deepEqual(commands(),[...coldCues,selectLens('auto'),seekTo(0)])
  assert.equal(stage()['data-repair-prep-result'],'limit')
  t.mock.timers.tick(1800)
  await flush()
  assert(!byId('repair-prep') && !byId('repair-panel'))
})

const washLink='?scene=station&renderer=webgpu&tour=0&view=work&quality=cinema'
const washSample=(seq, values={})=>({...preview('CAR_001'),online:true,source:'sim',seq,...values})
async function washClient(t,link=washLink,opts={}) {
  const ui=await fleet(t,link,opts)
  const {player:p,byId,find,text,input,click}=ui
  const stage=()=>find(e=>e.props['data-vehicle-id']==='CAR_001'&&'data-arm-returning' in e.props)?.props
  const frame=async (n,v=0,rest={})=>{ p.emit('car-pv',washPV(n,v,rest));await flush() }
  const legacy=async (rest={})=>{p.emit('car-pv',legacyWashPV(rest));await flush()}
  const count=()=>p.calls.filter(([,m])=>m==='SetRS').length
  async function deploy(at=1) {
    await input('arm',at)
    if(at>=.99)await click('brush')
    assert.equal(lastRS(p).arm,at)
    assert.equal(lastRS(p).brush,at>=.99)
  }
  function checkWaiting(){
    assert.equal(stage()['data-arm'],0)
    assert.equal(stage()['data-brush'],false)
    assert.equal(stage()['data-arm-returning'],true)
    assert.equal(byId('brush').props['aria-checked'],false)
    for(const id of ['brush','arm','arm-toggle','speed']) assert(byId(id).props.disabled,id)
    if(byId('field-tour'))assert(byId('field-tour').props.disabled)
    assert.equal(text(byId('arm-toggle')),'收回中')
  }
  return {...ui,stage,frame,legacy,count,deploy,checkWaiting}
}

for(const local of [false,true]){
  test('Wash return '+(local?'local':'online')+' clears work goals on successful exit and never sends them with steering or a future camera',async t=>{
    const {frame,deploy,click,stage,byId,text,requests,player:p,count,checkWaiting,input}=await washClient(t,washLink,{offline:local})
    await frame(0)
    await deploy()
    await frame(92,1,{arm:1,brush:true,brushX:5.343})
    const before=count(),calls=p.calls.length
    await click('station-back')
    assert.deepEqual(p.calls.slice(calls).map(c=>c[1]),['SetStation'])
    checkWaiting()
    await frame(105,.96,{brushX:5.338})
    checkWaiting()
    await click('field-tour')
    await input('speed',60,'onChange')
    await click('arm-toggle')
    await click('brush')
    await input('arm',.62)
    assert.equal(count(),before)
    assert(!lastField(p).tour)
    await frame(345,.03,{brushX:.5462})
    assert.equal(stage()['data-arm-actual'],.03)
    checkWaiting()
    await click('station-work')
    checkWaiting()
    await frame(412,0,{brushX:.5379983})
    assert.equal(stage()['data-arm-returning'],false)
    assert.equal(stage()['data-arm-actual'],0)
    assert.equal(text(byId('arm-toggle')),'展开作业臂')
    for(const id of ['field-tour','speed','arm','arm-toggle'])assert(!byId(id).props.disabled,id)
    assert.equal(count(),before)
    await click('rs-toggle')
    await input('rs-steer',7)
    assert.deepEqual(lastRS(p),review('CAR_001',{steer:7}))
    await click('rs-top')
    assert.equal(lastRS(p).arm,0)
    assert.equal(lastRS(p).brush,false)
    await click('station-work')
    assert.equal(stage()['data-arm'],0)
    await deploy()
    assert.deepEqual(requests,[])
  })
}
test('Wash return before the first PV acknowledgment fences renderer frames and keeps all controls locked',async t=>{
  const {frame,deploy,click,checkWaiting,player:p,stage,requests}=await washClient(t)
  p.emit('car-metrics',{api:'WebGPU',frameCount:30})
  p.emit('car-cinema-render',rendered(40))
  await deploy(.23)
  await click('station-site')
  checkWaiting()
  await frame(15)
  await frame(40)
  checkWaiting()
  await frame(41,.14)
  checkWaiting()
  await frame(43)
  assert.equal(stage()['data-arm-returning'],false)
  assert.deepEqual(requests,[])
})
test('Wash return cannot unlock from wrong source, old or duplicate frames, missing fields, a parked X, or a malformed receipt',async t=>{
  const {frame,legacy,deploy,click,stage,checkWaiting,dispatch,player:p,requests}=await washClient(t)
  await frame(100)
  await deploy()
  await click('station-back')
  await frame(122,.5,{brushX:.5379983})
  checkWaiting()
  await legacy()
  dispatch('car-pv',{...washPV(143),canvasId:'another'})
  dispatch('car-pv',washPV(144))
  for(const row of [
    washPV(121),washPV(122),washPV(-1),washPV(123.1),washPV(Number.MAX_SAFE_INTEGER+1),
    washPV(141,0,{vehicleId:'CAR_003'}),washPV(142,0,{vehicleId:'CAR_002'}),
    washPV(130,false),washPV(130,'0'),washPV(130,-.001),washPV(130,1.01),washPV(130,NaN),
    washPV(130,0,{armActual:undefined}),washPV(130,0,{frameCount:undefined}),washPV(130,0,{arm:'0'}),
    washPV(130,0,{brush:0}),washPV(130,0,{arm:.01}),washPV(131,0,{brush:true}),washPV(131)
  ]){
    p.emit('car-pv',row)
    await flush()
    checkWaiting()
  }
  await frame(132,1e-7)
  checkWaiting()
  await frame(133,0,{brushX:1.44})
  assert.equal(stage()['data-arm-returning'],false)
  assert.deepEqual(requests,[])
})

for(const exit of ['station-back','station-site','station-glint','station-tower','field-aerial','rs-top']){
  test('Wash return on '+exit+' rejects late deployment and holds through idle simulation and lighting',async t=>{
    const {player:p,click,frame,stage,deploy,checkWaiting,requests,streams}=await washClient(t)
    await frame(1)
    await deploy(.65)
    await click('station-guide')
    await click('light-night')
    assert.equal(stage()['data-arm'],.65)
    if(exit==='rs-top')await click('rs-toggle')
    await click(exit)
    checkWaiting()
    streams[0].push(washSample(4,{battery:53}))
    await flush()
    await frame(2,1,{arm:1,brush:true})
    await click('light-day')
    checkWaiting()
    await frame(3,0)
    assert.equal(stage()['data-arm-returning'],false)
    assert.equal(stage()['data-arm'],0)
    assert.equal(stage()['data-brush'],false)
    assert(!p.calls.slice(-3).some(([,m,payload])=>m==='SetRS'&&JSON.parse(payload).arm))
    assert.deepEqual(requests,[])
  })
}
test('Wash return through SetField to studio stows before changing the scene and locks reverse entry until actual zero',async t=>{
  const {frame,deploy,player:p,click,byId,checkWaiting,requests,count,input}=await washClient(t)
  await frame(1)
  await deploy()
  const order=p.calls.length,n=count()
  await click('scene-studio')
  assert.deepEqual(p.calls.slice(order).map(c=>c[1]),['SetStation','SetField'])
  assert.equal(stationCalls(p).at(-1).view,'normal')
  assert(!lastField(p).field)
  await frame(11,.52)
  checkWaiting()
  assert(byId('scene-field').props.disabled)
  await click('scene-field')
  await click('arm-toggle')
  await input('arm',1)
  assert(!lastField(p).field)
  assert.equal(count(),n)
  await frame(13,0)
  assert(!byId('scene-field').props.disabled)
  assert(!byId('arm').props.disabled)
  await click('scene-field')
  assert(lastField(p).field)
  // The explicit work deep link keeps its view, with a clean arm target.
  assert.equal(stationCalls(p).at(-1).view,'work')
  assert.equal(byId('brush').props['aria-checked'],false)
  assert.equal(+byId('arm').props.value,0)
  await click('station-work')
  assert.equal(count(),n)
  assert.deepEqual(requests,[])
})
for (const scene of ['studio','autumn']){
  test('Wash return stationary '+scene+' cannot enter station expanded, coasting or awaiting an actual stow',async t=>{
    const {player:p,frame,deploy,click,byId,checkWaiting,events,requests}=await washClient(t,'?scene='+scene+'&vehicleId=CAR_001&tour=0')
    let entered
    events.location.href=events.location.origin+'/pv/index.html'+events.location.search+'&arm=1&brush=true'
    events.location.assign=url=>{entered=new URL(url)}
    await frame(0)
    await deploy()
    assert(byId('scene-field').props.disabled)
    await click('scene-field')
    assert.equal(entered,undefined)
    await frame(32,.95,{arm:1,brush:true})
    await click('arm-toggle')
    checkWaiting()
    assert.equal(lastRS(p).arm,0)
    await frame(33,.00001)
    await click('scene-field')
    assert.equal(entered,undefined)
    await frame(36,0)
    assert(!byId('scene-field').props.disabled)
    await click('scene-field')
    if(scene==='studio')assert(lastField(p).field)
    else{
      assert.equal(entered.searchParams.get('scene'),'field')
      assert(!entered.searchParams.has('arm') && !entered.searchParams.has('brush'))
    }
    assert.deepEqual(requests,[])
  })
}
for(const source of ['device','replay','unknown']){
  test('Wash return '+source+' ownership ends work without issuing a stow command or accepting foreign goals',async t=>{
    const {click,deploy,frame,count,streams,stage,requests,player:p}=await washClient(t)
    await frame(10)
    await deploy()
    const n=count()
    streams[0].push(washSample(6,{source}))
    await flush()
    assert.equal(stationCalls(p).at(-1).view,'normal')
    await frame(30,1,{arm:1,brush:true})
    assert.equal(stage()['data-arm'],0)
    assert.equal(stage()['data-brush'],false)
    assert.equal(stage()['data-arm-returning'],false)
    assert.equal(stage()['data-arm-actual'],null)
    await click('station-work')
    assert.equal(stationCalls(p).at(-1).view,'normal')
    assert.equal(count(),n)
    assert.deepEqual(requests,[])
  })
}
test('Wash return does not leak a previous vehicle pose into a new rig and cannot downgrade within a canvas',async t=>{
  const {click,flip,frame,deploy,legacy,stage,checkWaiting,player:p,requests}=await washClient(t)
  await frame(80)
  await deploy()
  await click('station-back')
  await flip('CAR_003')
  await frame(90,1,{arm:1,brush:true})
  assert.deepEqual(lastRS(p),review('CAR_003'))
  await flip('CAR_001')
  assert.equal(stage()['data-arm-returning'],false)
  assert.equal(stage()['data-arm'],0)
  await click('station-work')
  await deploy()
  await click('station-block')
  await legacy()
  await frame(80)
  checkWaiting()
  await frame(99)
  assert.equal(stage()['data-arm-returning'],false)
  assert.deepEqual(requests,[])
})
test('Wash return older protocol arriving after exit preserves a manual stop and stow without re-sending a stale target',async t=>{
  const {click,deploy,legacy,checkWaiting,byId,input,player:p,stage,requests}=await washClient(t)
  await deploy()
  await click('station-back')
  checkWaiting()
  await legacy()
  assert.equal(stage()['data-arm-returning'],false)
  assert.equal(byId('speed').props.disabled,true)
  await click('rs-toggle')
  await input('rs-steer',5)
  assert.deepEqual(lastRS(p),review('CAR_001',{steer:5}))
  await click('brush')
  assert.equal(lastRS(p).brush,false)
  await click('arm-toggle')
  assert.equal(lastRS(p).arm,0)
  assert(!byId('speed').props.disabled)
  assert.deepEqual(requests,[])
})
test('Wash return power-off and door states remain independent after verified stow',async t=>{
  const {click,frame,deploy,byId,streams,requests,checkWaiting}=await washClient(t)
  await frame(77)
  await deploy()
  await click('station-back')
  streams[0].push(washSample(8,{engine:false}))
  await flush()
  checkWaiting()
  await frame(83,0)
  assert(byId('speed').props.disabled && byId('field-tour').props.disabled)
  streams[0].push(washSample(9,{leftDoor:true}))
  await flush()
  assert(byId('speed').props.disabled && byId('field-tour').props.disabled)
  streams[0].push(washSample(10))
  await flush()
  assert(!byId('speed').props.disabled && !byId('field-tour').props.disabled)
  assert.deepEqual(requests,[])
})

test('Wash return resets capability, physical state and both frame counters on a genuinely new canvas',async t=>{
  const {scene,state,launches,requests}=setup(t,washLink)
  state.value=washSample(5)
  await flush()
  const first=launches[0]
  first.emit('car-metrics',{api:'WebGPU',frameCount:908})
  first.emit('car-pv',washPV(909))
  scene.rs.setArm(1)
  scene.rs.toggleBrush()
  scene.station.select('back')
  assert(scene.rs.returning.value)
  await scene.start('webgpu')
  await flush()
  const p=launches.at(-1)
  assert.notEqual(first.canvas.id,p.canvas.id)
  p.emit('car-metrics',{api:'WebGPU',frameCount:0})
  p.emit('car-pv',washPV(0))
  assert.equal(scene.rs.armActual.value,0)
  assert.equal(scene.rs.returning.value,false)
  assert.deepEqual(lastRS(p),review('CAR_001'))
  scene.field.select(true)
  scene.station.select('work')
  assert.equal(scene.station.view.value,'work')
  scene.rs.setArm(1)
  scene.station.select('back')
  first.emit('car-pv',washPV(991))
  assert(scene.rs.returning.value)
  p.emit('car-pv',washPV(0))
  assert(scene.rs.returning.value)
  p.emit('car-pv',washPV(1))
  assert.equal(scene.rs.returning.value,false)
  assert.deepEqual(requests,[])
})
test('Wash return arms before any receipt, cannot be fooled by an untyped legacy-looking object',async t=>{
  const {frame,click,deploy,checkWaiting,player:p,stage}=await washClient(t)
  await deploy(.42)
  await click('station-site')
  checkWaiting()
  p.emit('car-pv',{vehicleId:'CAR_001',arm:0,brush:false,brushX:.5379983})
  await flush()
  checkWaiting()
  await frame(0,0)
  assert.equal(stage()['data-arm-returning'],false)
})
test('Wash return manual retract in work cannot be restarted while the arm is still moving',async t=>{
  const {player:p,frame,click,deploy,input,count,byId,checkWaiting,stage,requests}=await washClient(t)
  await frame(3)
  await deploy()
  await frame(6,1,{arm:1,brush:true})
  await click('brush')
  assert.deepEqual(lastRS(p),review('CAR_001',{arm:1}))
  await input('arm',.4)
  assert.equal(stage()['data-arm-returning'],false)
  await input('arm',0)
  checkWaiting()
  assert.deepEqual(lastRS(p),review('CAR_001'))
  const n=count()
  await frame(7,.09)
  await click('arm-toggle')
  await input('arm',1)
  await click('brush')
  await click('station-back')
  await click('station-work')
  assert.equal(count(),n)
  checkWaiting()
  await frame(8,0)
  assert(!byId('arm').props.disabled)
  assert(!byId('field-tour').props.disabled)
  assert.deepEqual(requests,[])
})
test('Wash return movement telemetry drops a stale goal and forced source changes cannot resume it',async t=>{
  const {player:p,click,deploy,frame,count,streams,stage,requests}=await washClient(t)
  await frame(9)
  await deploy()
  await click('station-back')
  const n=count()
  streams[0].push(washSample(5,{speed:8}))
  await flush()
  assert.equal(count(),n)
  streams[0].push(washSample(7,{source:'device',speed:2}))
  await flush()
  assert.equal(stage()['data-arm-returning'],false)
  await frame(10,1,{arm:1,brush:true})
  streams[0].push(washSample(8))
  await flush()
  assert.equal(stage()['data-brush'],false)
  assert.equal(stage()['data-arm'],0)
  assert.equal(count(),n)
  assert.deepEqual(requests,[])
})
test('Wash return never imports equipment commands from a URL, or a passive vehicle snapshot',async t=>{
  const {player:p,frame,stage,click,count,requests}=await washClient(t,washLink+'&arm=1&brush=1')
  assert.deepEqual(lastRS(p),review('CAR_001'))
  const n=count()
  await frame(1,0,{arm:1,brush:true})
  await click('station-site')
  assert.equal(stage()['data-arm-returning'],false)
  assert.equal(stage()['data-arm'],0)
  assert.equal(stage()['data-brush'],false)
  assert.equal(count(),n)
  assert.deepEqual(requests,[])
})

const washReceipt = (frameCount=1,extra={})=>({
  frameCount,vehicleId:'CAR_001',active:false,phase:'idle',phaseT:0,paused:false,armActual:0,
  brush:false,loop:false,spray:true,rate:1,camera:'auto',progress:0,manualReady:true,...extra
})
const commandsC = p=>p.calls.filter(c=>c[1]==='SetWashC').map(c=>JSON.parse(c[2]))
for(const offline of [false,true]) test('Wash C local='+offline+' one-click cycle is canvas-local and retains the lock until physical recovery',async t=>{
  const {player:p,stage,frame,click,byId,text,input,requests,dispatch}=await washClient(t,washLink+'&op=start&loop=1',{offline,adapter:'sim'})
  const report=async (n,v={})=>{p.emit('car-washc',washReceipt(n,v));await flush()}
  assert.equal(stationCalls(p).at(-1).view,'work')
  assert.equal(stage()['data-wash-ready'],false)
  await frame(1)
  dispatch('car-washc',{...washReceipt(),canvasId:'old'})
  await flush()
  assert.equal(stage()['data-wash-ready'],false)
  await report(2,{manualReady:false})
  await click('wash-start')
  assert.deepEqual(commandsC(p),[])
  await report(3)
  assert.equal(stage()['data-wash-ready'],true)
  await click('wash-start')
  assert.deepEqual(commandsC(p),[{op:'start'}])
  assert.equal(stage()['data-wash-active'],true)
  const wiping={active:true,manualReady:false,phase:'up',armActual:1,brush:true,progress:.525,
    rpm:100,sprayActual:true,contact:true}
  await report(4,wiping)
  for(const id of ['speed','field-tour','vehicle-CAR_002','field-aerial','station-repair','station-office','engine',
    'leftDoor','rightDoor','brush','arm','arm-toggle','wash-reset'])assert(byId(id).props.disabled,id)
  assert.equal(byId('wash-progress').props.value,.525)
  assert.equal(stage()['data-wash-contact'],true)
  assert.equal(stage()['data-wash-rpm'],100)
  assert.equal(text(byId('wash-rpm')).trim(),'100 rpm')
  assert.equal(text(byId('wash-reach')),'100%')
  assert.equal(text(byId('wash-area')).trim(),'15.57 m²')
  await input('speed',50,'onChange')
  await input('arm',1)
  await click('wash-reset')
  await click('wash-pause')
  assert.deepEqual(commandsC(p),[{op:'start'},{op:'pause'}])
  await report(5,{...wiping,paused:true})
  await report(4,{progress:.01})
  await report(8,{vehicleId:'CAR_003'})
  await report(8,{progress:1.01})
  assert.equal(text(byId('wash-pause')),'继续')
  assert.equal(stage()['data-wash-progress'],.525)
  await click('wash-pause')
  await report(6,wiping)
  await click('wash-stop')
  assert.deepEqual(commandsC(p).slice(-2),[{op:'resume'},{op:'stop'}])
  await report(7,{...wiping,phase:'abort',brush:false})
  assert(byId('wash-pause').props.disabled)
  await report(8,{armActual:.2})
  assert(byId('speed').props.disabled)
  await report(9,{progress:.525})
  assert(!byId('speed').props.disabled)
  await click('wash-reset')
  assert.deepEqual(commandsC(p).at(-1),{op:'reset'})
  assert.deepEqual(requests,[])
})
test('Wash C settings, lens and completed area only follow authoritative snapshots',async t=>{
  const {player:p,click,input,frame,stage,byId,requests}=await washClient(t,washLink,{adapter:'sim'})
  await frame(1)
  p.emit('car-washc',washReceipt(1))
  await flush()
  for(const val of ['fake', 'auto','manual','wide','rotate','contact','follow','top','reflect'])
    await input('wash-camera',val,'onChange')
  assert.deepEqual(commandsC(p).map(v=>v.camera),['auto','manual','wide','rotate','contact','follow','top','reflect'])
  await input('wash-rate',2.5,'onChange')
  await input('wash-rate',.75,'onChange')
  await click('wash-loop')
  await click('wash-spray')
  assert.deepEqual(commandsC(p).slice(8),[
    {op:'settings',loop:false,spray:true,rate:.75},
    {op:'settings',loop:true,spray:true,rate:1},
    {op:'settings',loop:false,spray:false,rate:1}
  ])
  p.emit('car-washc',washReceipt(10,{phase:'done',phaseT:1,progress:1,glintAfter:true,trialMode:'glint'}))
  await flush()
  assert.equal(stage()['data-wash-glint'],true)
  assert.equal(byId('wash-progress').props.value,1)
  assert.deepEqual(requests,[])
})
for(const adapter of ['replay','ingest','live'])
  test('Wash C rejects '+adapter+' despite a plausible work receipt',async t=>{
    const {player:p,click,stage,requests}=await washClient(t,washLink,{adapter})
    p.emit('car-washc',washReceipt())
    await flush()
    assert.equal(stage()['data-wash-ready'],false)
    await click('wash-start')
    assert.deepEqual(commandsC(p),[])
    assert.deepEqual(requests,[])
  })

import { registerDriveD } from './driveD.fixture.js'
registerDriveD(fleet,flush)
import { registerFlowF } from './flowF.fixture.js'
registerFlowF(fleet,flush)
