import test from 'node:test'
import assert from 'node:assert/strict'
import { nextTick } from 'vue'
import { qualityMessage, bufferSize, effects, storageKey, useQuality, adaptiveBudget, observeBuffer } from '../src/quality.js'

test('cinema adds no bridge fields and clamps to the mobile and UHD limits',()=>{
  const q=qualityMessage({tier:3},true)
  assert.equal(q.tier,3)
  assert.equal(q.aa,true)
  assert.equal(Object.keys(q).length,14)
  assert.equal(qualityMessage({tier:3},false).tier,2)
  const pixels=bufferSize(1920,1080,q)
  assert.equal(pixels.width,3840)
  assert.equal(pixels.height,2160)
  const mobile=bufferSize(1920,1080,q,{mobile:true})
  assert(mobile.width*mobile.height<=2880000)
})

test('adaptive scale waits for sustained slow frames, never changes tiers and recovers gradually',()=>{
  const budget=adaptiveBudget()
  for (let k=0;k<4;k++) assert.equal(budget.update(12),false)
  assert.equal(budget.update(33),false)
  assert.equal(budget.update(39),false)
  assert.equal(budget.update(39),true)
  assert.equal(budget.factor,.875)
  for (let k=0;k<40;k++) budget.update(35)
  assert.equal(budget.factor,.625)
  for (let k=0;k<60;k++) budget.update(85)
  assert.equal(budget.factor,1)
  assert.equal(budget.update(NaN),false)
})

test('quality bridge passes only eight supported values within their ranges',()=>{
  assert.deepEqual(qualityMessage(),{tier:1,reflections:true,shadows:true,coating:true,bloom:true,
    exposure:0,reflectionStrength:1,lightAngle:0})
  assert.deepEqual(qualityMessage({tier:0,shadows:'false',scale:2,vehicleId:'ignored',lightAngle:-250,
    exposure:3,reflectionStrength:-1}),{tier:0,reflections:true,shadows:false,coating:true,bloom:false,
    exposure:1,reflectionStrength:0,lightAngle:-180})
  assert.equal(qualityMessage({tier:99}).tier,1)
})
test('extended quality bridge appends stage 2/3 flags without altering legacy mode',()=>{
  assert.deepEqual(effects,{
    reflections:'环境反射',shadows:'实时阴影',coating:'车漆涂层',bloom:'泛光',aa:'抗锯齿',
    hdrEnv:'高动态光影',ao:'环境遮蔽',microDetail:'微表面细节',contactBlur:'接触柔化倒影',
    dynamics:'车身动态'
  })
  assert.deepEqual(qualityMessage(undefined,true),{
    tier:1,reflections:true,shadows:true,coating:true,bloom:true,
    exposure:0,reflectionStrength:1,lightAngle:0,
    aa:true,hdrEnv:true,ao:true,microDetail:true,contactBlur:true,dynamics:true
  })
  assert.deepEqual(qualityMessage({tier:0,aa:false,hdrEnv:false,ao:false,microDetail:true,contactBlur:false,
    dynamics:false,scale:1.5,vehicleId:'CAR_002'},true),{
    tier:0,reflections:true,shadows:false,coating:true,bloom:false,
    exposure:0,reflectionStrength:1,lightAngle:0,
    aa:false,hdrEnv:false,ao:false,microDetail:true,contactBlur:false,dynamics:false
  })
  assert.equal(qualityMessage({tier:0},true).aa,true)
  assert.equal(qualityMessage({tier:0},true).microDetail,false)
  assert.equal(qualityMessage({tier:0},true).dynamics,true)
  assert.equal(qualityMessage({tier:1},true).aa,true)
  assert.equal(qualityMessage({tier:1},true).microDetail,true)
  assert.equal(qualityMessage({tier:2},true).aa,true)
  assert.equal(qualityMessage({tier:2},true).microDetail,true)
  assert.equal(qualityMessage({tier:2},true).dynamics,true)
  assert.equal(qualityMessage({tier:2,aa:true,hdrEnv:'false',ao:0,contactBlur:'no',dynamics:0},true).aa,true)
  assert.equal(qualityMessage({tier:2,hdrEnv:'false',ao:0,contactBlur:'no',dynamics:0},true).hdrEnv,true)
  assert.equal(qualityMessage({tier:2,hdrEnv:'false',ao:0,contactBlur:'no',dynamics:0},true).ao,true)
  assert.equal(qualityMessage({tier:2,hdrEnv:'false',ao:0,contactBlur:'no',dynamics:0},true).contactBlur,true)
  assert.equal(qualityMessage({tier:2,hdrEnv:'false',ao:0,contactBlur:'no',dynamics:0},true).dynamics,true)
  assert.equal(qualityMessage({aa:'false'},true).aa,true)
  assert.equal(qualityMessage({tier:2,aa:'true'},true).aa,true)
  assert.equal(qualityMessage({tier:0,microDetail:'true'},true).microDetail,false)
  const legacy=qualityMessage({aa:false,hdrEnv:false,ao:false,microDetail:false,contactBlur:false,dynamics:false},false)
  assert.equal(Object.keys(legacy).length,8)
  for(const key of ['aa','hdrEnv','ao','microDetail','contactBlur','dynamics']){
    assert.equal(key in legacy,false)
    assert.equal(key in qualityMessage({[key]:false}),false)
  }
})
test('useQuality hydrates legacy cache with extended optical defaults and restores them on preset or reset',async t=>{
  const store=new Map([[storageKey,JSON.stringify({tier:0,reflections:true,shadows:false,coating:true,bloom:false,exposure:0.25,reflectionStrength:1.2,lightAngle:15,scale:1.25})]])
  const previous=Object.getOwnPropertyDescriptor(globalThis,'localStorage')
  Object.defineProperty(globalThis,'localStorage',{
    configurable:true,
    value:{
      getItem:k=>store.get(k) ?? null,
      setItem:(k,v)=>store.set(k,String(v))
    }
  })
  t.after(()=>{
    if(previous)Object.defineProperty(globalThis,'localStorage',previous)
    else delete globalThis.localStorage
  })
  const q=useQuality()
  assert.equal(q.settings.value.aa,true)
  assert.equal(q.settings.value.hdrEnv,true)
  assert.equal(q.settings.value.ao,true)
  assert.equal(q.settings.value.microDetail,false)
  assert.equal(q.settings.value.contactBlur,true)
  assert.equal(q.settings.value.dynamics,true)
  assert.equal(q.settings.value.scale,1.25)
  q.set({aa:false,hdrEnv:false,ao:false,microDetail:true,contactBlur:false,dynamics:false})
  assert.equal(q.settings.value.aa,false)
  assert.equal(q.settings.value.hdrEnv,false)
  assert.equal(q.settings.value.ao,false)
  assert.equal(q.settings.value.microDetail,true)
  assert.equal(q.settings.value.contactBlur,false)
  assert.equal(q.settings.value.dynamics,false)
  await nextTick()
  const persisted=JSON.parse(store.get(storageKey))
  assert.equal(persisted.aa,false)
  assert.equal(persisted.hdrEnv,false)
  assert.equal(persisted.ao,false)
  assert.equal(persisted.microDetail,true)
  assert.equal(persisted.contactBlur,false)
  assert.equal(persisted.dynamics,false)
  q.preset(2)
  assert.equal(q.settings.value.aa,true)
  assert.equal(q.settings.value.hdrEnv,true)
  assert.equal(q.settings.value.ao,true)
  assert.equal(q.settings.value.microDetail,true)
  assert.equal(q.settings.value.contactBlur,true)
  assert.equal(q.settings.value.dynamics,true)
  assert.equal(q.settings.value.exposure,0.25)
  q.set({aa:true,ao:false,contactBlur:false,dynamics:false})
  assert.equal(q.settings.value.aa,true)
  q.preset(0)
  assert.equal(q.settings.value.aa,true)
  assert.equal(q.settings.value.microDetail,false)
  assert.equal(q.settings.value.ao,true)
  assert.equal(q.settings.value.contactBlur,true)
  assert.equal(q.settings.value.dynamics,true)
  q.set({aa:false,hdrEnv:false,ao:false,microDetail:false,contactBlur:false,dynamics:false,exposure:-0.5})
  q.reset()
  assert.equal(q.settings.value.aa,true)
  assert.equal(q.settings.value.hdrEnv,true)
  assert.equal(q.settings.value.ao,true)
  assert.equal(q.settings.value.microDetail,true)
  assert.equal(q.settings.value.contactBlur,true)
  assert.equal(q.settings.value.dynamics,true)
  assert.equal(q.settings.value.tier,1)
})
test('buffer scale follows CSS size, independent of device DPR multiplication',()=>{
  for(const [tier,ratio] of [[0,1],[1,1.5],[2,2]]){
    const s=bufferSize(1024,720,{tier},{dpr:1})
    assert.deepEqual([s.width,s.height],[1024*ratio,720*ratio])
  }
  assert.equal(bufferSize(380,400,{tier:2},{dpr:3,mobile:true}).width,855)
  assert.equal(bufferSize(380,400,{tier:2,scale:1.1},{dpr:3}).width,418)
  assert.equal(bufferSize(0,120,{tier:1}),null)
})
test('max pixels and texture dimensions cap oversized or constrained displays',()=>{
  for(const [device, budget] of [[{},4608000],[{cores:4},1920000],[{mobile:true},2880000],[{memory:2},1920000]]){
    for(const [w,h] of [[3840,2160],[8000,500],[900,9600]]){
      const s=bufferSize(w,h,{tier:2,scale:2.5},device)
      assert(s.width*s.height<=budget)
      assert(s.width<=4096 && s.height<=4096 && s.limited)
      assert(Math.abs(s.width/w-s.height/h)<.005)
    }
  }
})

test('cinema launcher keeps its own AA preference across reloads and starts with AA enabled',async t=>{
  const store=new Map()
  const saved={location:{search:'?quality=cinema'},localStorage:{
    getItem:key=>store.get(key) ?? null,
    setItem:(key,value)=>store.set(key,value)
  }}
  for(const [key,value] of Object.entries(saved)){
    const previous=Object.getOwnPropertyDescriptor(globalThis,key)
    Object.defineProperty(globalThis,key,{configurable:true,value})
    t.after(()=>{
      if(previous) Object.defineProperty(globalThis,key,previous)
      else delete globalThis[key]
    })
  }
  assert.equal(storageKey,'car.cinema.quality.v1')
  const q=useQuality()
  assert.equal(q.settings.value.tier,3)
  assert.equal(q.settings.value.aa,true)
  q.set({aa:false})
  await nextTick()
  assert.equal(useQuality().settings.value.aa,false)
  q.preset(2)
  assert.equal(q.settings.value.aa,true)
  q.preset(3)
  await nextTick()
  assert.equal(useQuality().settings.value.aa,true)
  assert.deepEqual([...store.keys()],[storageKey])
})

test('WebGPU budget changes never resize a swapchain inside the current frame',async t=>{
  let budget
  t.after(()=>budget?.dispose())
  const install=(name,val)=>{
    const prev=Object.getOwnPropertyDescriptor(globalThis,name)
    Object.defineProperty(globalThis,name,{value:val,configurable:true})
    t.after(()=>prev ? Object.defineProperty(globalThis,name,prev) : delete globalThis[name])
  }
  install('ResizeObserver',class {observe(){} disconnect(){}})
  install('window',{devicePixelRatio:1, matchMedia:()=>({matches:false}), addEventListener(){}, removeEventListener(){}})
  install('navigator',{hardwareConcurrency:12,deviceMemory:8})
  install('document',{hidden:false})
  const canvas={parentElement:{},width:0,height:0,clientWidth:1168,clientHeight:656,closest:()=>null}
  budget=observeBuffer(canvas,{settings:{value:{tier:3,scale:null}},pixels:{}})

  const sizes=[]
  budget.connect({setCanvasSize:(w,h)=>sizes.push([w,h])})
  for(let i=0;i<7;i++) budget.read({bufferWidth:2628,bufferHeight:1476,width:2628,height:1476,fps:30})
  assert.deepEqual(sizes,[[2628,1476]])
  assert.equal(canvas.width,2628)
  await new Promise(resolve=>setTimeout(resolve,140))
  assert.deepEqual(sizes,[[2628,1476],[2299,1291]])
  assert.equal(canvas.height,1291)
})
