import assert from 'node:assert/strict'
import test from 'node:test'
import { setImmediate as flush } from 'node:timers/promises'
import { ref } from 'vue'
import { usePresentation } from '../src/presentation.js'

// This is an offline transport test. Simulate only the PNG header read by
// verifyCapture. Hardware QA decodes a genuine downloaded PNG separately.
function header(width, height) {
  const a = new DataView(new ArrayBuffer(33))
  for (const [i,n] of [0x89504e47,0x0d0a1a0a,13,0x49484452,width,height].entries())
    a.setUint32(i*4,n)
  return new Blob([a], {type:'image/png'})
}

export async function setup(t, opt={}) {
  const width=opt.width || 64, height=opt.height || 35
  const stage={dataset:{api:'WebGPU',status:'unity'}}
  const canvas=Object.assign(new EventTarget(),{
    width,height,isConnected:true,id:'preview-01',closest:()=>stage,
    getContext(){throw Error('source context must remain untouched')}
  })
  const runtime={canvas}
  const input=runtime.carTwinInput={presenting:false,live:()=>runtime.canvas===canvas && runtime.carTwinInput===input}
  const events=new EventTarget(), state=ref({source:'sim',vehicleId:'CAR_002'})
  const requests=[], hooks=[], copies=[], encoded=[], saved=[], downloads=[], urls=[], blobs=[], nativeEvents=[]
  const emit=(type,detail)=>events.dispatchEvent(new CustomEvent(type,{detail}))
  const timers=new Map()
  let observer=null, serial=0
  const clock=(ms)=>{
    const current=[...timers].find(([,v])=>v.ms===ms)
    assert(current,'missing timer '+ms)
    timers.delete(current[0])
    current[1].fn()
  }
  const instance={Module:runtime,SendMessage(obj,method,arg){
    assert.equal(obj,'CarBridge')
    if (method==='SetPresentation') {
      input.presenting=arg==='1'
      if (!opt.unconfirmed) emit('car-presentation',{canvasId:canvas.id,active:input.presenting})
    } else {
      assert.equal(method,'RequestCapture')
      requests.push(arg)
      if (opt.sendError) throw Error('driver closed')
    }
  }}
  const fire=(extra={})=>emit('car-capture',{canvasId:canvas.id,requestId:Number(requests.at(-1)),
    width,height,blob:header(width,height),...extra})
  const document={
    getElementById:()=>null,body:{appendChild(){}},
    createElement(name){
      if (name==='a')return {click(){downloads.push(this.download)},remove(){}}
      assert.equal(name,'canvas')
      const result={
        getContext(mode, options){
          if (opt.no2d) return null
          return {
            drawImage(...args){
              copies.push({args,width:result.width,height:result.height,mode,options})
              if(opt.reject)throw Error('readback blocked')
            },
            getImageData(x,y,w,h){
              const data=new Uint8ClampedArray(w*h*4)
              // A real dark image with one single blue code in its last row.
              if (!opt.blank && (!opt.lastRow || y+h===height)) data[data.length-2]=1
              return {data}
            }
          }
        },
        toBlob(done,type){
          if(opt.encodeError)throw Error('encoder unavailable')
          encoded.push({done,type})
        }
      }
      hooks.push(result)
      return result
    }
  }
  const globals={
    document,window:Object.assign(events,{scrollTo(){}}),
    MutationObserver:class{observe(){observer=this}disconnect(){observer=null}constructor(fn){this.fn=fn}},
    setTimeout(fn,ms){timers.set(++serial,{fn,ms});return serial},clearTimeout(id){timers.delete(id)}
  }
  const descriptors={}
  for(const [name,value] of Object.entries(globals)){
    descriptors[name]=Object.getOwnPropertyDescriptor(globalThis,name)
    Object.defineProperty(globalThis,name,{configurable:true,value})
  }
  t.mock.method(URL,'createObjectURL',blob=>{blobs.push(blob);return 'blob:preview-'+blobs.length})
  t.mock.method(URL,'revokeObjectURL',url=>urls.push(url))
  events.addEventListener('car-cinema-save',event=>saved.push(event.detail))
  events.addEventListener('car-capture',event=>nativeEvents.push(event.detail))
  const p=usePresentation(state,()=>{})
  const buffer={resize(){},read:()=>({width:canvas.width,height:canvas.height})}
  p.attach(instance,canvas,buffer,'webgpu')
  t.after(async()=>{
    p.detach()
    await flush()
    for(const [name,d] of Object.entries(descriptors)){
      if(d) Object.defineProperty(globalThis,name,d)
      else delete globalThis[name]
    }
    assert.equal(observer,null)
    assert.equal(timers.size,0)
  })
  await p.enter()
  return {p,stage,state,canvas,input,instance,runtime,requests,hooks,copies,encoded,saved,downloads,urls,blobs,nativeEvents,
    emit,clock,timers,fire,observe:()=>observer?.fn(),click:()=>p.saveFrame({isTrusted:true}),
    tick:()=>runtime.postMainLoop(),good:()=>header(width,height)}
}

test('a single trusted click saves the full new frame, including row 2025, with no native capture',async t=>{
  const s=await setup(t,{width:3600,height:2025,lastRow:true})
  s.p.saveFrame({isTrusted:false})
  assert(!s.runtime.postMainLoop)
  s.click();s.click()
  assert.equal(s.copies.length,0)
  const oneShot=s.runtime.postMainLoop
  s.tick()
  assert(!Object.hasOwn(s.runtime,'postMainLoop'))
  oneShot()
  await flush()
  assert.deepEqual(s.copies,[{args:[s.canvas,0,0],width:3600,height:2025,mode:'2d',
    options:{alpha:false,colorSpace:'srgb',willReadFrequently:true}}])
  assert.deepEqual([...s.timers.values()].map(v=>v.ms),[20000])
  assert.equal(s.encoded.length,1)
  const blob=s.good()
  assert.equal(s.encoded[0].type,'image/png')
  s.encoded[0].done(blob);s.encoded[0].done(blob)
  await flush()
  assert.deepEqual(s.blobs,[blob])
  assert.equal(s.downloads.length,1)
  assert.match(s.downloads[0],/_3600x2025\.png$/)
  assert.deepEqual(s.saved,[{source:'canvas',canvasId:s.canvas.id,requestId:s.saved[0].requestId,
    width:3600,height:2025,ok:true}])
  assert.equal(s.hooks[0].width,0)
  assert(!s.p.saving.value)
  assert.deepEqual(s.requests,[])
  assert.deepEqual(s.nativeEvents,[])
  s.clock(15000)
  assert.equal(s.urls.length,1)
})

test('previous postMainLoop retains exact this, arguments, result and descriptor', async t=>{
  const s=await setup(t)
  const calls=[], receiver={}
  const prior=function(...args){calls.push([this,...args]);return 73}
  Object.defineProperty(s.runtime,'postMainLoop',{value:prior,writable:true,enumerable:true,configurable:false})
  const descriptor=Object.getOwnPropertyDescriptor(s.runtime,'postMainLoop')
  s.click()
  assert.equal(s.runtime.postMainLoop.call(receiver,9,2),73)
  assert.deepEqual(calls,[[receiver,9,2]])
  assert.deepEqual(Object.getOwnPropertyDescriptor(s.runtime,'postMainLoop'),descriptor)
  await flush()
  s.encoded[0].done(s.good());await flush()
  assert.equal(s.downloads.length,1)
})

test('old callback exception is preserved, hook restored and fallback outside the stack',async t=>{
  const s=await setup(t)
  const error=new Error('original')
  const old=s.runtime.postMainLoop=()=>{throw error}
  s.click()
  assert.throws(s.tick,e=>e===error)
  assert.equal(s.runtime.postMainLoop,old)
  assert.equal(s.requests.length,0)
  await flush()
  assert.equal(s.requests.length,1)
  s.fire();await flush()
  assert.equal(s.saved[0].source,'engine')
  assert.equal(s.downloads.length,1)
})

for(const flag of ['blank','reject','no2d','encodeError','badHeader','wrongHeight','nullBlob']){
  test('one matching native fallback, '+flag,async t=>{
    const s=await setup(t,{[flag]:true})
    s.click();s.tick();await flush()
    if (s.encoded.length) {
      const blob=flag==='nullBlob'?null:flag==='badHeader'?new Blob(['bad']):header(64,34)
      s.encoded[0].done(blob);s.encoded[0].done(s.good());await flush()
    }
    assert.equal(s.requests.length,1)
    assert.equal(s.hooks[0].width,0)
    s.fire({requestId:Number(s.requests[0])-1})
    s.fire({canvasId:'other'})
    assert(s.p.saving.value)
    s.fire();s.fire();await flush()
    assert.equal(s.downloads.length,1)
    assert.equal(s.saved.length,1)
    assert.equal(s.saved[0].source,'engine')
    assert.equal(s.saved[0].requestId,Number(s.requests[0]))
    assert(s.saved[0].ok)
  })
}

test('no callback in four seconds, late hook cannot start another transfer',async t=>{
  const s=await setup(t)
  s.click()
  const stale=s.runtime.postMainLoop
  s.clock(4000)
  assert(!Object.hasOwn(s.runtime,'postMainLoop'))
  stale();await flush()
  assert.equal(s.copies.length,0)
  assert.equal(s.requests.length,1)
  s.clock(10000)
  s.fire()
  await flush()
  assert.deepEqual(s.saved.map(v=>[v.source,v.ok]),[['engine',false]])
  assert.equal(s.downloads.length,0)
})

test('an outstanding browser encoder never races RequestCapture, ignores late results',async t=>{
  const s=await setup(t)
  s.click();s.tick();await flush()
  s.click()
  assert.deepEqual([...s.timers.values()].map(v=>v.ms),[20000])
  s.clock(20000)
  assert(!s.p.saving.value)
  assert.equal(s.hooks[0].width,0)
  assert.deepEqual(s.saved.map(v=>[v.source,v.ok]),[['canvas',false]])
  s.encoded[0].done(s.good())
  await flush()
  assert.equal(s.downloads.length,0)
  assert.equal(s.requests.length,0)
  s.click();s.tick();await flush()
  s.encoded[1].done(s.good());await flush()
  assert.deepEqual(s.saved.map(v=>v.ok),[false,true])
  assert.equal(s.downloads.length,1)
  assert.equal(s.saved[1].requestId,s.saved[0].requestId+1)
})

for (const reason of ['vehicle','source','size','transientSize','unplug','input','instance','exit','detach','pagehide']) {
  test('reject late PNG on '+reason,async t=>{
    const s=await setup(t)
    s.click();s.tick();await flush()
    switch(reason){
      case 'vehicle': s.state.value.vehicleId='CAR_003';s.state.value.vehicleId='CAR_002';break
      case 'source': s.state.value.source='other';break
      case 'size': s.canvas.height--;break
      case 'transientSize': s.observe();break
      case 'unplug': s.canvas.isConnected=false;break
      case 'input': s.runtime.carTwinInput={...s.input};break
      case 'instance': s.instance.Module={...s.runtime};break
      case 'exit': s.p.exit();break
      case 'detach': s.p.detach();break
      case 'pagehide': s.emit('pagehide');break
    }
    s.encoded[0].done(s.good());await flush()
    assert.deepEqual(s.saved.map(v=>v.ok),[false])
    assert.equal(s.downloads.length,0)
    assert.equal(s.requests.length,0)
    assert(!s.p.saving.value)
    assert.equal(s.hooks[0].width,0)
  })
}

test('cancel before the frame leaves any newer hook installed',async t=>{
  const s=await setup(t)
  s.click()
  const stale=s.runtime.postMainLoop
  const newer=s.runtime.postMainLoop=()=>55
  s.p.exit();stale();await flush()
  assert.equal(s.runtime.postMainLoop,newer)
  assert.equal(s.copies.length,0)
  assert.deepEqual(s.saved.map(v=>v.ok),[false])
})

test('unconfirmed presentation never takes ownership or triggers a diagnostic',async t=>{
  const s=await setup(t,{unconfirmed:true})
  s.click()
  assert(!s.runtime.postMainLoop)
  assert(!s.p.saving.value)
  assert.equal(s.saved.length+s.requests.length,0)
})

test('native failure is final and sealed modules stay untouched',async t=>{
  const s=await setup(t)
  Object.seal(s.runtime)
  s.click()
  assert.equal(s.requests.length,1)
  s.fire({blob:null});await flush()
  s.fire();await flush()
  assert.deepEqual(s.saved.map(v=>[v.source,v.ok]),[['engine',false]])
  assert.equal(s.downloads.length,0)
})

test('on an engine capture a changed vehicle makes even an exact late reply invalid',async t=>{
  const s=await setup(t)
  s.stage.dataset.api=''
  s.click()
  assert.equal(s.requests.length,1)
  s.state.value={...s.state.value,seq:7}
  assert(s.p.saving.value)
  s.state.value.vehicleId='CAR_001'
  s.fire()
  await flush()
  assert.equal(s.downloads.length,0)
  assert.equal(s.saved.length,1)
  assert(!s.saved[0].ok)
})
