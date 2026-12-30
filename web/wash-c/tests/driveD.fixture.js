// Use the same real Vue app and in-memory player as the other vehicle scenarios.
import test from 'node:test'
import assert from 'node:assert/strict'
import { approach, validDriveFrame } from '../src/driveD.js'

const link = '?renderer=webgpu&scene=station&tour=0&view=drive&quality=cinema&light=gold'
const A='CAR_001', B='CAR_002', C='CAR_003'
const receipt = (vehicleId,frameCount,patch={}) => ({
  vehicleId,frameCount,active:true,mode:'manual',patrol:false,paused:false,laps:0,phase:'',
  reason:'',prompt:'',canInteract:false,speed:0,distance:vehicleId===C?-1:317,dx:0,dz:-317,progress:0,
  cars:[A,B,C].map((id,i)=>({vehicleId:id,x:i*3,z:-25,yaw:180,speed:0,steer:0,
    metres:10+i,wheelDegrees:0,patrol:false,laps:0,phase:''})), ...patch
})
function setupInput(events) {
  return (code,release=false,extra={})=>{
    const e=Object.assign(new Event(release?'keyup':'keydown',{cancelable:true}),{code,...extra})
    events.dispatchEvent(e)
    return e.defaultPrevented
  }
}
const msg=(op,vehicleId=B,patch={})=>({op,vehicleId,...patch})
const combo=(vehicleId,patch)=>msg('keys',vehicleId,{w:false,a:false,s:false,d:false,brake:false,...patch})

export function registerDriveD(fleet,flush) {
  async function start(t,search=link,options={}) {
    const ui=await fleet(t,search,{adapter:'sim',...options})
    const {player,events,find}=ui
    const messages=()=>player.calls.filter(c=>c[1]==='SetDriveD').map(c=>JSON.parse(c[2]))
    const emit=async (...args)=>{player.emit('car-drive-d',receipt(...args));await flush()}
    const stage=()=>find(e=>'data-drive-mode' in e.props).props
    return {...ui,messages,emit,stage,key:setupInput(events)}
  }
  test('Drive D initial selection follows confirmed state, station and RS, no invented speed',async t=>{
    const {emit,player,stage,key,messages,byId,text,requests,dispatch}=await start(t)
    const calls=player.calls.map(c=>c[1])
    const sequence=['ApplyState','SetField','SetStation','SetRS','SetDriveD']
    assert.deepEqual(calls.filter(c=>sequence.includes(c)),sequence)
    assert.deepEqual(JSON.parse(player.calls[calls.indexOf('SetField')][2]),{field:true,tour:false,aerial:false})
    assert.equal(stage()['data-station-view'],'normal')
    assert.deepEqual(messages(),[msg('select')])
    assert(!byId('field-tour')&&!byId('speed')&&!byId('equipment'))
    key('KeyW')
    assert.equal(messages().length,1)
    dispatch('car-drive-d',{...receipt(B,9),canvasId:'retired'})
    await emit(A,8)
    assert.equal(stage()['data-drive-ready'],false)
    await emit(B,10,{speed:-8.4})
    assert.equal(stage()['data-drive-ready'],true)
    assert.equal(text(byId('display-speed')),'8')
    assert.match(text(byId('drive-hud')),/R8\.4/)
    assert.match(text(byId('drive-nav')),/直行.*317/)
    await emit(B,9,{speed:15})
    assert.equal(stage()['data-drive-speed'],-8.4)
    assert.deepEqual(requests,[])
  })

  test('Drive D held keys heartbeat, combinations, focus stop, cancelled keys and no writes',async t=>{
    const {emit,key,events,messages,requests}=await start(t)
    await emit(B,1)
    let tick
    const original=globalThis.setInterval, clear=globalThis.clearInterval
    t.after(()=>{globalThis.setInterval=original;globalThis.clearInterval=clear})
    globalThis.setInterval=(callback,ms,...args)=>{
      if(ms!==100)return original(callback,ms,...args)
      tick=callback
      return 'drive-beat'
    }
    globalThis.clearInterval=timer=>{if(timer==='drive-beat')tick=null;else clear(timer)}
    assert(!key('KeyW',false,{ctrlKey:true}))
    assert(!key('KeyW',false,{isComposing:true}))
    assert(key('KeyW'))
    key('KeyW',false,{repeat:true})
    key('KeyA')
    tick()
    key('Space')
    key('KeyA',true)
    assert.deepEqual(messages().slice(1),[combo(B,{w:true}),combo(B,{w:true,a:true}),
      combo(B,{w:true,a:true}),combo(B,{w:true,a:true,brake:true}),combo(B,{w:true,brake:true})])
    events.dispatchEvent(new Event('blur'))
    assert.equal(tick,null)
    assert.deepEqual(messages().at(-1),msg('stop'))
    key('KeyW',false,{repeat:true})
    key('KeyW',true)
    key('Space',true)
    assert.equal(messages().length,7)
    key('KeyS');key('KeyD');key('KeyD',true);key('KeyS',true)
    assert.deepEqual(messages().at(-1),combo(B,{}))
    assert.equal(tick,null)
    assert.deepEqual(requests,[])
  })

  test('Drive D selectors stop old owner and do not transfer patrol or commands',async t=>{
    const {emit,key,player,messages,flip,click,find,byId,requests,stage}=await start(t)
    await emit(B,1)
    await click('drive-patrol')
    assert.deepEqual(messages().at(-1),msg('patrol',B,{active:true}))
    await emit(B,2,{mode:'patrol',patrol:true,laps:1})
    assert.equal(byId('drive-patrol').props['aria-checked'],true)
    key('Space')
    assert.deepEqual(messages().at(-1),combo(B,{brake:true}))
    key('Space',true)
    const before=player.calls.length
    await flip(A)
    const switched=player.calls.slice(before)
    assert.deepEqual(JSON.parse(switched[0][2]),msg('stop',B))
    assert.equal(switched[1][1],'ApplyState')
    assert.deepEqual(messages().at(-1),msg('select',A))
    await emit(B,3,{speed:21})
    assert.equal(stage()['data-drive-ready'],false)
    await emit(A,4)
    assert.equal(byId('drive-patrol').props['aria-checked'],false)
    find(e=>e.props['aria-label']==='选择车辆').props.onClick({})
    await flush()
    find(e=>e.props['data-vehicle']===C).props.onClick({})
    await flush()
    await emit(C,5)
    assert.deepEqual(messages().at(-1),msg('select',C))
    assert.equal(byId('vehicle-CAR_003').props['aria-pressed'],true)
    assert(!byId('drive-interact'))
    key('KeyF')
    assert.deepEqual(messages().at(-1),msg('select',C))
    key('KeyW')
    assert.deepEqual(messages().at(-1),combo(C,{w:true}))
    key('KeyW',true)
    await click('drive-patrol')
    assert.deepEqual(messages().at(-1),msg('patrol',C,{active:true}))
    assert.deepEqual(requests,[])
  })

  for(const [id,mode] of [[A,'wash'],[B,'repair']]) {
    test('Drive D '+mode+' enters on F edge, locks, pauses and safely returns on X',async t=>{
      const {emit,click,flip,key,byId,messages,player,stage,requests}=await start(t,link+'&vehicleId='+id)
      await emit(id,5,{speed:9,prompt:mode,distance:0})
      key('KeyF');key('KeyF',true)
      assert.deepEqual(messages(),[msg('select',id)])
      await emit(id,6,{speed:3,prompt:mode,distance:0,canInteract:true})
      assert.equal(byId('drive-interact').props.disabled,false)
      key('KeyF');key('KeyF',false,{repeat:true});key('KeyF',true)
      assert.deepEqual(messages(),[msg('select',id),msg('interact',id)])
      await emit(id,7,{mode:'align',progress:.34})
      assert.equal(byId('drive-progress').props.value,.34)
      assert.equal(byId('drive-patrol').props.disabled,true)
      assert.equal(byId('vehicle-CAR_003').props.disabled,true)
      await flip(C);await click('drive-patrol');await click('drive-toggle')
      key('KeyW');key('KeyF')
      assert.equal(messages().length,2)
      await emit(id,8,{mode,progress:.42})
      await click('drive-pause')
      assert.deepEqual(messages().at(-1),msg('pause',id,{active:true}))
      await emit(id,9,{mode,paused:true,progress:.42})
      await click('drive-pause')
      assert.deepEqual(messages().at(-1),msg('pause',id,{active:false}))
      await emit(id,10,{mode,progress:.43})
      key('KeyX');key('KeyX',true)
      assert.deepEqual(messages().at(-1),msg('exit',id))
      await emit(id,11,{mode,phase:'abort',progress:.5})
      assert.equal(byId('vehicle-CAR_003').props.disabled,true)
      await emit(id,12)
      assert.equal(stage()['data-drive-mode'],'manual')
      assert.equal(byId('vehicle-CAR_003').props.disabled,false)
      assert(!player.calls.some(c=>['SetWashC','SetRepair'].includes(c[1])))
      assert.deepEqual(requests,[])
    })
  }
  test('Drive D source changes, late or malformed packets and incompatible modes fail closed',async t=>{
    const {emit,key,messages,streams,stage,requests}=await start(t)
    await emit(B,4)
    await emit(B,5,{speed:Number.NaN})
    await emit(B,6,{mode:'wash',prompt:'wash'})
    await emit(B,7,{cars:[]})
    assert.equal(stage()['data-drive-frame'],4)
    key('KeyW')
    streams.at(-1).push({vehicleId:B,source:'replay',speed:0,battery:40,temperature:20,seq:88,
      engine:true,online:true,leftDoor:false,rightDoor:false,headlight:true,night:false,view:'orbit'})
    await flush()
    assert.equal(messages().at(-1).op,'off')
    assert(!key('KeyS'))
    assert.deepEqual(requests,[])
  })
  for(const adapter of ['replay','ingest','live']) test('Drive D refuses '+adapter,async t=>{
    const {messages,key,requests}=await start(t,link,{adapter})
    key('KeyW');key('KeyF')
    assert.deepEqual(messages(),[])
    assert.deepEqual(requests,[])
  })
  test('Drive D deactivates before studio and never starts on a review link',async t=>{
    const {click,emit,messages,player}=await start(t,link.replace('view=drive','view=normal'))
    assert.deepEqual(messages(),[])
    await click('drive-open')
    await emit(B,1)
    await click('scene-studio')
    assert.deepEqual(messages(),[msg('select'),msg('off')])
    assert(player.calls.findLastIndex(c=>c[1]==='SetDriveD') < player.calls.findLastIndex(c=>c[1]==='SetField'))
  })
  test('Drive D navigation follows Unity yaw and nearest actual entry, never permits a job for 003',()=>{
    assert.equal(approach({x:0,z:-25,yaw:180}).label,'直行')
    assert.equal(approach({x:0,z:-25,yaw:0}).label,'掉头')
    assert.equal(approach({yaw:0},{distance:8,dx:8,dz:0}).label,'向右90°')
    assert.equal(approach({yaw:90},{distance:6,dx:0,dz:6}).label,'向左90°')
    assert.equal(validDriveFrame(receipt(C,2,{canInteract:true}),C),false)
  })
  test('Drive D lost input heartbeat stops and requires a new key edge',async t=>{
    const {emit,key,messages,stage}=await start(t)
    await emit(B,1)
    key('KeyW')
    // Wait only for the component watchdog. No player, external clock or socket.
    await new Promise(resolve=>setTimeout(resolve,1620))
    assert.equal(stage()['data-drive-ready'],false)
    assert.deepEqual(messages().at(-1),msg('stop'))
    const n=messages().length
    await emit(B,2)
    key('KeyW',false,{repeat:true})
    key('KeyW',true)
    assert.equal(messages().length,n)
    key('KeyW')
    assert.deepEqual(messages().at(-1),combo(B,{w:true}))
    key('KeyW',true)
  })
  test('Drive D explains rejected commands and never treats a stale high-speed prompt as permission',async t=>{
    const {emit,key,byId,text,messages}=await start(t)
    const codes=['yield','occupied','approach','route','power','doors','source','scene','busy','blocked','range','returning']
    const seen=new Set()
    for(const [i,reason] of codes.entries()){
      await emit(B,i+1,{reason,speed:5.2,canInteract:true,prompt:'repair',distance:0})
      const status=text(byId('drive-status'))
      if(reason==='yield')assert.equal(status,'正在让行，前车通过后自动起步')
      if(reason==='occupied')assert.match(status,/移开停放车辆/)
      seen.add(status)
      key('KeyF');key('KeyF',true)
    }
    assert.equal(seen.size,codes.length)
    assert.deepEqual(messages(),[msg('select')])
  })
  test('Drive D refuses offline fallback, legacy links and incomplete adapter metadata',async t=>{
    const {messages,key,requests}=await start(t,link,{offline:true})
    key('KeyW')
    assert.deepEqual(messages(),[])
    assert.deepEqual(requests,[])
  })
  test('Drive D rejects a sim adapter without explicit replay and ingest fields',async t=>{
    const {messages,key}=await start(t,link,{adapterRead:async()=>({ok:true,json:async()=>({mode:'sim'})})})
    key('KeyW')
    assert.deepEqual(messages(),[])
  })
  for(const view of ['work','repair'])test('Drive D preserves standalone '+view+' viewing',async t=>{
    const {stage,messages,key}=await start(t,link.replace('view=drive','view='+view))
    assert.equal(stage()['data-station-view'],view)
    key('KeyW');key('KeyF')
    assert.deepEqual(messages(),[])
  })
}
