import assert from 'node:assert/strict'
import test from 'node:test'
import {flowPin, validFlow} from '../src/flowF.js'

const wash='CAR_001', repair='CAR_002', scout='CAR_003'
const order = [wash,repair,scout]
const flow = (flowStep, extra={}) => ({
  flow:!!flowStep, flowStep, flowNext:'', flowError:'', flowPaused:false, flowProgress:.25,
  flowEast:{x:.7,y:.55,z:1}, flowWest:{x:.3,y:.55,z:1}, ...extra
})
const snapshot = (vehicleId,frameCount,step='',extra={}) => ({
  vehicleId,frameCount,active:true,mode:'manual',patrol:false,paused:false,laps:0,phase:'',
  reason:'',prompt:'',canInteract:false,speed:0,distance:vehicleId===scout?-1:317,dx:0,dz:-317,progress:0,
  camera:'follow',radar:40,taskProgress:0,washTask:'unknown',repairTask:'unknown',
  canDepart:false,canRejoin:false,canScan:false,departing:false,scanning:false,
  cars:order.map((id,i)=>({vehicleId:id,x:i*3,z:-25,yaw:180,speed:0,steer:0,
    metres:10+i,wheelDegrees:0,patrol:false,laps:0,phase:''})),
  ...flow(step,extra)
})

export function registerFlowF(fleet,flush) {
  async function setup(t,driving=true,options={}) {
    const ui=await fleet(t,'?renderer=webgpu&scene=station&tour=0&view='+(driving?'drive':'site')+
      '&vehicleId='+(options.initial || repair),
      {adapter:'sim',...options})
    const {player}=ui
    let index=0
    const emit=async(id,step='',extra={})=>{
      player.emit('car-drive-d',snapshot(id,++index,step,extra))
      await flush()
    }
    const messages=()=>player.calls.filter(c=>c[1]==='SetDriveD').map(c=>JSON.parse(c[2]))
    const last=()=>messages().at(-1)
    // Advance visual fades and the handoff deadline only. No job clock.
    const original=globalThis.setTimeout
    const timers=new Map()
    t.after(()=>{globalThis.setTimeout=original})
    globalThis.setTimeout=(fn,ms,...rest)=>{
      if (![140,380,16500].includes(ms)) return original(fn,ms,...rest)
      timers.set(ms,fn)
      return undefined
    }
    async function advance(ms) {
      const f=timers.get(ms)
      assert(f,'missing curtain callback '+ms)
      timers.delete(ms)
      f()
      await flush()
    }
    const readyToReveal=()=>timers.has(140)
    return {...ui,emit,messages,last,readyToReveal,expire:()=>advance(16500),cover:()=>advance(380),
      reveal:()=>advance(140),count:()=>index}
  }
  async function arriveRepair(ui) {
    const {click,emit,cover,reveal}=ui
    await emit(scout)
    await click('station-flow')
    await cover()
    await emit(scout,'intro')
    await emit(scout,'patrol')
    await reveal()
    await emit(scout,'clear',{flowNext:repair,repairTask:'pending',washTask:'pending'})
    await cover()
    await emit(repair,'repair_trip',{repairTask:'pending',washTask:'pending'})
    await emit(repair,'repair_trip',{repairTask:'pending',washTask:'pending'})
    await reveal()
    await emit(repair,'repair',{mode:'repair',repairTask:'active'})
    return ui
  }
  test('Flow F contract guards handoff, scalar progress and out-of-frustum pins',()=>{
    assert(validFlow({}))
    assert(!validFlow({flow:true}))
    for (const invalid of [{flowProgress:NaN},{flowPaused:0},{flowStep:'untrusted'},{flowNext:'CAR_004'}])
      assert(!validFlow(flow('intro',invalid)))
    for (const p of [null,{x:.1,y:.1,z:0},{x:-.05,y:.3,z:1},{x:.2,y:Infinity,z:1}])
      assert.equal(flowPin(p),null)
    assert.deepEqual(flowPin({x:.3,y:.55,z:1}),{left:'30%',top:.55*100+'%'})
  })
  test('Flow F station start, real selected and ApplyState handoffs, world pins, work orders, replay, return',async t=>{
    const {player,click,byId,emit,last,cover,reveal,requests,text,events,messages,readyToReveal}=await setup(t,false)
    assert.equal(byId('station-flow').props.disabled,false)
    await click('station-flow')
    assert.equal(messages().length,0)
    assert(byId('flow-show'))
    await cover()
    assert.deepEqual(last(),{op:'select',vehicleId:repair})
    await emit(repair)
    assert.deepEqual(last(),{op:'flow',vehicleId:repair})
    const next=async (outgoing,step,id,first,extra,initial=false)=>{
      const count=messages().length
      await emit(outgoing,step,{...extra,flowNext:id})
      assert.equal(byId('flow-show').props['data-curtain'],id)
      if (!initial) {
        await emit(outgoing,step,{...extra,flowNext:id})
        assert.equal(messages().length,count)
        await cover()
      } else {
        await new Promise(resolve=>setTimeout(resolve,2))
        await flush()
      }
      assert.deepEqual(last(),{op:'select',vehicleId:id})
      assert.equal(JSON.parse(player.calls.filter(c=>c[1]==='ApplyState').at(-1)[2]).vehicleId,id)
      await emit(outgoing,'done')
      assert.equal(byId('flow-show').props['data-curtain'],id)
      await emit(id,first,extra)
      assert.equal(readyToReveal(),false)
      await emit(id,first,extra)
      await reveal()
      assert.equal(byId('flow-show').props['data-curtain'],undefined)
    }
    await next(repair,'intro',scout,'intro',{},true)
    assert(!byId('drive-console') && !byId('flow-east') && !byId('flow-west'))
    assert(byId('vehicle-'+wash).props.disabled)
    await click('vehicle-'+wash)
    const count=messages().length
    for (const code of ['KeyW','KeyX','KeyF','Space'])
      events.dispatchEvent(Object.assign(new Event('keydown',{cancelable:true}),{code}))
    assert.equal(messages().length,count)
    await emit(scout,'patrol')
    await click('flow-pause')
    assert.deepEqual(last(),{op:'flow_pause',vehicleId:scout,active:true})
    await emit(scout,'patrol',{flowPaused:true})
    await click('flow-pause')
    assert.deepEqual(last(),{op:'flow_pause',vehicleId:scout,active:false})
    await emit(scout,'inspect_east',{scanning:true})
    assert(!byId('flow-east'))
    await emit(scout,'to_west',{repairTask:'pending'})
    assert.match(text(byId('flow-east')),/故障/)
    assert(!byId('flow-west'))
    await emit(scout,'inspect_west',{repairTask:'pending',scanning:true})
    const both={repairTask:'pending',washTask:'pending'}
    await emit(scout,'clear',both)
    assert.match(text(byId('flow-west')),/脏污/)
    await next(scout,'clear',repair,'repair_trip',both)
    await emit(repair,'repair_align',{...both,mode:'align'})
    await emit(repair,'repair',{...both,mode:'repair',repairTask:'active'})
    assert(!byId('flow-east')&&!byId('flow-west'))
    await next(repair,'repair',wash,'wash_trip',{...both,repairTask:'done'})
    await emit(wash,'wash',{mode:'wash',phase:'up',repairTask:'done',washTask:'active'})
    assert.match(text(byId('flow-show')),/左列上洗/)
    assert(!byId('flow-west')&&!byId('flow-replay'))
    await emit(wash,'done',{flowProgress:1,repairTask:'done',washTask:'done'})
    assert.match(text(byId('flow-show')),/两项工单已完成/)
    await click('flow-replay')
    await cover()
    assert.deepEqual(last(),{op:'flow',vehicleId:wash})
    await emit(wash,'error',{flowError:'blocked'})
    await reveal()
    assert.match(text(byId('flow-replay')),/重新演示/)
    await click('flow-exit')
    assert.deepEqual(last(),{op:'flow_exit',vehicleId:wash})
    await emit(wash)
    assert.deepEqual(last(),{op:'off',vehicleId:wash})
    await emit(wash,'',{active:false,mode:'off'})
    assert(!byId('flow-show') && byId('drive-open'))
    assert.deepEqual(requests,[])
  })
  test('Flow F driving exit waits for real stow, keeps driving and locks competing hotkeys',async t=>{
    const {emit,byId,last,events,requests}=await arriveRepair(await setup(t,true,{initial:scout}))
    events.dispatchEvent(new Event('blur'))
    assert.deepEqual(last(),{op:'flow_pause',vehicleId:repair,active:true})
    await emit(repair,'repair',{mode:'repair',flowPaused:true})
    events.dispatchEvent(Object.assign(new Event('keydown',{cancelable:true}),{key:'Escape'}))
    await flush()
    assert.deepEqual(last(),{op:'flow_exit',vehicleId:repair})
    await emit(repair,'exit',{mode:'repair',phase:'abort'})
    assert(byId('flow-exit').props.disabled && !byId('flow-pause'))
    await emit(repair)
    assert(byId('drive-console') && !byId('flow-show'))
    assert.deepEqual(requests,[])
  })
  test('Flow F ordinary station rejects old driver, confirms off, hides unsupported action',async t=>{
    const {click,cover,byId,player,last}=await setup(t,false)
    await click('station-flow')
    await cover()
    const legacy=snapshot(repair,1)
    for (const k of Object.keys(flow(''))) delete legacy[k]
    player.emit('car-drive-d',legacy)
    await flush()
    assert.deepEqual(last(),{op:'off',vehicleId:repair})
    player.emit('car-drive-d',{...legacy,active:false,mode:'off',frameCount:2})
    await flush()
    assert(!byId('station-flow')&&!byId('flow-show'))
  })
  test('Flow F strict simulator adapter refuses replay before select',async t=>{
    const {click,cover,byId,messages,requests}=await setup(t,false,{adapter:'replay'})
    await click('station-flow')
    await cover()
    assert(!byId('flow-show'))
    assert.deepEqual(messages(),[])
    assert.deepEqual(requests,[])
  })
  test('Flow F exit during a deferred handoff goes only to the confirmed new car',async t=>{
    let ready
    const defer={[scout]:new Promise(resolve=>{ready=resolve})}
    const {emit,click,cover,requests,last,messages,byId}=await setup(t,true,{defer})
    await emit(repair)
    await click('station-flow')
    await cover()
    await emit(repair,'intro',{flowNext:scout})
    await new Promise(resolve=>setTimeout(resolve,5))
    await flush()
    const count=messages().length
    await click('flow-exit')
    await emit(repair,'done')
    assert.equal(messages().length,count)
    assert(byId('flow-exit').props.disabled)
    ready()
    await flush()
    assert.deepEqual(last(),{op:'select',vehicleId:scout})
    await emit(scout,'intro')
    assert.deepEqual(last(),{op:'flow_exit',vehicleId:scout})
    await emit(scout)
    assert(!byId('flow-show'))
    assert.deepEqual(requests,[])
  })
  test('Flow F cancellation before the GET keeps the outgoing owner and sends no selector',async t=>{
    const {emit,click,cover,last,requests}=await arriveRepair(await setup(t,true,{initial:scout}))
    await emit(repair,'repair',{repairTask:'done',flowNext:wash})
    await click('flow-exit')
    await cover()
    assert.deepEqual(last(),{op:'flow_exit',vehicleId:repair})
    assert.deepEqual(requests,[])
  })
  test('Flow F switching rejects external telemetry and never simulates success',async t=>{
    const {last,requests,streams,byId}=await arriveRepair(await setup(t,true,{initial:scout}))
    streams.at(-1).push({vehicleId:repair,seq:2,speed:0,battery:91,temperature:22,online:true,
      source:'device',view:'orbit',engine:true,headlight:true,leftDoor:false,rightDoor:false,night:false})
    await flush()
    assert.deepEqual(last(),{op:'off',vehicleId:repair})
    assert(!byId('flow-show')&&!byId('flow-replay'))
    assert.deepEqual(requests,[])
  })
  test('Flow F first view and replay require a later frame from exactly the covered car',async t=>{
    const {click,emit,cover,reveal,byId,player,count,readyToReveal,last}=await setup(t,true,{initial:scout})
    await emit(scout)
    for (const button of ['station-flow','flow-replay']) {
      await click(button)
      await cover()
      assert.deepEqual(last(),{op:'flow',vehicleId:scout})
      await emit(scout,'intro')
      const bound=count()
      for (const [id,n] of [[scout,bound-1],[repair,bound+1],[scout,bound],[scout,bound]]) {
        player.emit('car-drive-d',snapshot(id,n,'intro'))
        await flush()
        assert.equal(readyToReveal(),false)
        assert.equal(byId('flow-show').props['data-curtain'],scout)
      }
      await emit(scout,'patrol')
      await reveal()
      assert.equal(byId('flow-show').props['data-curtain'],undefined)
      await emit(scout,'error',{flowError:'scan'})
    }
  })
  test('Flow F delayed new-car heartbeat holds the curtain through duplicates and defers blur pause',async t=>{
    const ui=await arriveRepair(await setup(t,true,{initial:scout}))
    const {emit,cover,reveal,byId,player,count,readyToReveal,events,last}=ui
    await emit(repair,'repair',{flowNext:wash,repairTask:'done',washTask:'pending'})
    await cover()
    await emit(wash,'wash_trip')
    events.dispatchEvent(new Event('blur'))
    player.emit('car-drive-d',snapshot(wash,count(),'wash_trip'))
    player.emit('car-drive-d',snapshot(repair,count()+1,'repair'))
    await new Promise(resolve=>setTimeout(resolve,210))
    assert.equal(readyToReveal(),false)
    assert.equal(byId('flow-show').props['data-curtain'],wash)
    assert.deepEqual(last(),{op:'select',vehicleId:wash})
    await emit(wash,'wash_trip')
    await reveal()
    assert.deepEqual(last(),{op:'flow_pause',vehicleId:wash,active:true})
  })
  test('Flow F exit during the camera fence cannot reveal a late view or redirect the request',async t=>{
    const {emit,click,cover,byId,last,readyToReveal}=await arriveRepair(await setup(t,true,{initial:scout}))
    await emit(repair,'repair',{flowNext:wash,repairTask:'done',washTask:'pending'})
    await cover()
    await emit(wash,'wash_trip')
    await click('flow-exit')
    assert.deepEqual(last(),{op:'flow_exit',vehicleId:wash})
    await emit(wash,'wash_trip')
    assert.equal(readyToReveal(),false)
    await emit(wash)
    assert(!byId('flow-show'))
  })
  test('Flow F missing heartbeat times out to off without ever releasing the stale camera as live',async t=>{
    const {emit,click,cover,expire,byId,last,readyToReveal}=await setup(t,true,{initial:scout})
    await emit(scout)
    await click('station-flow')
    await cover()
    await emit(scout,'intro')
    await expire()
    assert.deepEqual(last(),{op:'off',vehicleId:scout})
    await emit(scout,'patrol')
    assert.equal(readyToReveal(),false)
    assert(!byId('flow-show'))
    assert(byId('vehicle-'+repair).props.disabled)
  })
}
