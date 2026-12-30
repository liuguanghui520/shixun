// Patches apply only to the two in-memory D test modules. Every production module is loaded unchanged.
import {registerHooks} from 'node:module'
import {readFileSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
function once(src,from,to) {
  assert.equal(src.split(from).length,2,'fixture drift: '+from)
  return src.replace(from,to)
}
const here=pathToFileURL(resolve('tests')+'/').href
registerHooks({
  load(url,context,next){
    if (url===here+'scene.test.js') {
      let src=readFileSync(new URL(url),'utf8').replaceAll('\r\n','\n')
      // Only the stage matcher exists in D. Fold in the second real ancestor test E uses.
      src=once(src,"source.closest=selector=>{\n    assert.equal(selector,'.stage')",
        "source.closest=selector=>{\n    if(selector==='.presenting')return ui.find(el=>String(el.props.class||'').split(/\\s+/).includes('presenting')) || null\n    assert.equal(selector,'.stage')")
      return {shortCircuit:true,format:'module',source:src}
    }
    if (url!==here+'driveD.fixture.js')return next(url,context)
    let src=readFileSync(new URL(url),'utf8').replaceAll('\r\n','\n')
    // Previous frame is still patrol. An empty heartbeat cannot transfer it to A;
    // a genuine manual switch is independently required to STOP before ApplyState below.
    src=once(src,"assert.deepEqual(JSON.parse(switched[0][2]),msg('stop',B))\n    assert.equal(switched[1][1],'ApplyState')",
      "assert.equal(switched[0][1],'ApplyState')\n    assert.equal(JSON.parse(switched[0][2]).vehicleId,A)\n    assert.deepEqual(switched.filter(c=>c[1]==='SetDriveD').map(c=>JSON.parse(c[2])),[msg('select',A)])")
    src=once(src,"assert.equal(stage()['data-drive-frame'],4)",
      "assert.equal(stage()['data-drive-frame'],undefined)\n    assert.equal(stage()['data-drive-ready'],false)\n    assert.deepEqual(messages(),[msg('select'),msg('off')])\n    assert.equal(key('KeyW'),false)")
    src=once(src,"assert(player.calls.findLastIndex(c=>c[1]==='SetDriveD') < player.calls.findLastIndex(c=>c[1]==='SetField'))",
      "const fields=()=>player.calls.filter(c=>c[1]==='SetField').length\n    const n=fields()\n    assert.equal(n,1)\n    await emit(A,4,{mode:'off',active:false});await emit(B,0,{mode:'off',active:false})\n    await emit(B,3,{mode:'off',active:false,cars:[]})\n    assert.equal(fields(),n)\n    await emit(B,4,{mode:'off',active:false})\n    assert.equal(fields(),n+1)\n    assert(player.calls.findLastIndex(c=>c[1]==='SetDriveD') < player.calls.findLastIndex(c=>c[1]==='SetField'))")
    src=src.trimEnd()
    assert(src.endsWith('}'))
    return {shortCircuit:true,format:'module',source:src.slice(0,-1)+'\n;('+extra.toString()+')()\n}\n'}
  }
})

function extra(){
  const delta={camera:'follow',radar:40,taskProgress:0,washTask:'unknown',repairTask:'unknown',
    canDepart:false,canRejoin:false,canScan:false,departing:false,scanning:false}
  const ending={...delta,active:false,mode:'off'}
  const show=(ui,id)=>ui.text(ui.byId(id))
  const sim=()=>({ok:true,status:200,json:async()=>({mode:'sim',replay:null,ingestAuth:'disabled'})})
  for(const owner of [A,B,C]){
    test('Drive E '+owner+' checks nine camera requests, selection only on receipt and no writes',async t=>{
      const ui=await start(t,link+'&vehicleId='+owner)
      let n=1
      await ui.emit(owner,n,delta)
      for(const camera of ['orbit','aerial','cockpit','front','rear','roof','fleet','site','follow']){
        const id='drive-cam-'+camera
        assert.equal(ui.byId(id).props['aria-pressed'],false)
        await ui.click(id)
        assert.deepEqual(ui.messages().at(-1),msg('cam_'+camera,owner))
        assert.equal(ui.byId(id).props['aria-pressed'],false)
        await ui.emit(owner,++n,{...delta,camera})
        assert.equal(ui.byId(id).props['aria-pressed'],true)
        if(camera==='cockpit')assert.equal(show(ui,id),owner===C?'车载':'座舱')
      }
      assert.deepEqual(ui.requests,[])
    })
  }
  for(const [name,bad] of Object.entries({partial:{camera:'rear'},negative:{...delta,radar:-2},
    incompatible:{...delta,mode:'wash'},invalidOrder:{...delta,washTask:'allgood'},wrongScanner:{...delta,canScan:true},
    invalidRows:{...delta,cars:[]},overrun:{...delta,taskProgress:1.01}})){
    test('Drive E malformed '+name+' closes the active driver and ignores all further keys',async t=>{
      const ui=await start(t)
      await ui.emit(B,1,delta)
      assert(ui.key('KeyW'))
      await ui.emit(B,2,bad)
      assert.deepEqual(ui.messages().at(-1),msg('off'))
      await ui.emit(B,3,delta)
      assert(!ui.key('KeyS'))
      assert.equal(show(ui,'drive-status'),'正在退出驾驶')
      await ui.emit(B,4,ending)
      assert(!ui.byId('drive-console'));assert.deepEqual(ui.requests,[])
    })
  }
  test('Drive E manual switch stops old owner before ApplyState, withholds held keys from replacement',async t=>{
    const ui=await start(t)
    await ui.emit(B,1,delta)
    assert(ui.key('KeyW'))
    const n=ui.player.calls.length
    await ui.flip(A)
    const batch=ui.player.calls.slice(n)
    assert.deepEqual(JSON.parse(batch[0][2]),msg('stop',B))
    assert.equal(batch[1][1],'ApplyState')
    assert.deepEqual(ui.messages().at(-1),msg('select',A))
    await ui.emit(B,6,delta)
    assert(!ui.key('KeyD'))
    await ui.emit(A,7,delta)
    ui.key('KeyW',false,{repeat:true})
    assert.deepEqual(ui.messages().at(-1),msg('select',A))
    ui.key('KeyW',true);ui.key('KeyS')
    assert.deepEqual(ui.messages().at(-1),combo(A,{s:true}))
    assert.deepEqual(ui.requests,[])
  })
  for(const after of [false,true])test('Drive E exit while '+(after?'adapter check':'new GET')+' pending targets the actual engine state',async t=>{
    let i=0
    const gate=Promise.withResolvers()
    const ui=await start(t,link,after?{adapterRead:async()=>++i===1?sim():gate.promise}:{defer:{[A]:gate.promise}})
    await ui.emit(B,4,delta)
    await ui.flip(A)
    const id=after?A:B
    assert.equal(JSON.parse(ui.player.calls.findLast(c=>c[1]==='ApplyState')[2]).vehicleId,id)
    await ui.click('drive-toggle')
    assert.deepEqual(ui.messages().at(-1),msg('off',id))
    gate.resolve(sim());await flush()
    await ui.emit(after?B:A,5,ending)
    assert(ui.byId('drive-console'))
    assert(!ui.key('KeyW'))
    await ui.emit(id,5,ending)
    assert(!ui.byId('drive-console'))
    assert.deepEqual(ui.messages().at(-1),msg('off',id))
    assert.deepEqual(ui.requests,[])
  })
  test('Drive E held W survives headlight, pagehide stops and external source closes',async t=>{
    const ui=await start(t)
    await ui.emit(B,1,delta)
    assert(ui.key('KeyW'))
    await ui.click('headlight')
    assert.deepEqual(ui.messages().at(-1),combo(B,{w:true}))
    assert(ui.key('KeyD'))
    assert.deepEqual(ui.messages().at(-1),combo(B,{w:true,d:true}))
    ui.events.dispatchEvent(new Event('pagehide'))
    assert.deepEqual(ui.messages().at(-1),msg('stop'))
    assert(ui.key('KeyS'))
    ui.streams.at(-1).push({vehicleId:B,source:'replay',speed:0,battery:40,temperature:20,seq:88,
      engine:true,online:true,leftDoor:false,rightDoor:false,headlight:true,night:false,view:'orbit'})
    await flush()
    assert.deepEqual(ui.messages().at(-1),msg('off'))
    assert(!ui.key('KeyW'))
    assert.deepEqual(ui.requests,[{vehicleId:B,field:'headlight',value:false}])
  })
  test('Drive E scan uses 003 at 5, not F; orders only from real task fields',async t=>{
    const ui=await start(t,link+'&vehicleId='+C)
    await ui.emit(C,1,{...delta,canScan:true,speed:5.1})
    await ui.click('drive-scan');assert.deepEqual(ui.messages(),[msg('select',C)])
    await ui.emit(C,2,{...delta,canScan:true,speed:5})
    assert(!ui.key('KeyF'))
    await ui.click('drive-scan')
    assert.deepEqual(ui.messages().at(-1),msg('scan',C))
    await ui.emit(C,3,{...delta,scanning:true,taskProgress:.52,phase:'scan'})
    assert.match(show(ui,'drive-nav'),/52%/)
    assert.equal(ui.byId('vehicle-CAR_002').props.disabled,true)
    await ui.click('drive-stop')
    assert.deepEqual(ui.messages().slice(-2),[combo(C,{brake:true}),combo(C,{})])
    await ui.emit(C,4,{...delta,washTask:'pending',repairTask:'pending'})
    for(const job of ['wash','repair'])assert.equal(ui.byId('drive-'+job+'-order').props['data-order'],'pending')
    assert.deepEqual(ui.requests,[])
  })
  test('Drive E radar reverse, unknown, capped and 54 km/h braking threshold',async t=>{
    const ui=await start(t)
    for(const [i,[speed,radar,label]] of [[-6,4.79,'后方 4.7 m'],[0,40,'前方 ≥40 m'],[6,-1,'余距未测'],[54,32,'前方 32.0 m'],[54,32.3,'前方 32.3 m']].entries()){
      await ui.emit(B,i+1,{...delta,radar,speed})
      assert.match(show(ui,'drive-radar'),new RegExp(label))
      if(speed===54)assert.equal(show(ui,'drive-status')==='余距短，请制动',radar===32)
    }
  })
  test('Drive E no false repair completion, seven steps, X and cancellation',async t=>{
    const ui=await start(t)
    let n=1
    await ui.emit(B,n,{...delta,distance:0,canInteract:true})
    ui.key('KeyF');ui.key('KeyF',true)
    assert.deepEqual(ui.messages().at(-1),msg('interact'))
    for(const [time,label] of [[14,'套筒接合'],[14.5,'松开防脱'],[14.9,'套筒退开'],[15.5,'一字刀头'],[16.2,'再次接合'],[16.4,'回紧防脱'],[16.6,'退套撤出']]){
      await ui.emit(B,++n,{...delta,mode:'repair',phase:'turn',progress:time/24,repairTask:'active'})
      ui.player.emit('car-repair',{time,duration:24,vehicleId:B,engaged:true,reset:time>=16.1,angle:time>=16.1?90:0,playing:true})
      await flush()
      assert.match(show(ui,'drive-status'),new RegExp(label))
      assert.equal(ui.byId('drive-repair-order').props['data-order'],'active')
      assert(ui.byId('drive-cam-front').props.disabled)
    }
    ui.key('KeyX')
    assert.deepEqual(ui.messages().at(-1),msg('exit'))
    await ui.emit(B,++n,{...delta,mode:'repair',phase:'abort',progress:1,repairTask:'active'})
    assert.match(show(ui,'drive-status'),/收妥/)
    await ui.emit(B,++n,{...delta,repairTask:'pending'})
    assert.equal(ui.byId('drive-repair-order').props['data-order'],'pending')
    assert.deepEqual(ui.requests,[])
  })
  test('Drive E handback enables departure and rejoin only with authority',async t=>{
    const ui=await start(t)
    await ui.emit(B,1,{...delta,repairTask:'done'})
    assert(!ui.byId('drive-depart') && !ui.byId('drive-rejoin'))
    await ui.emit(B,2,{...delta,canDepart:true,canRejoin:true,repairTask:'done'})
    await ui.click('drive-depart')
    assert.deepEqual(ui.messages().at(-1),msg('depart'))
    await ui.emit(B,3,{...delta,departing:true,taskProgress:.5,phase:'depart'})
    assert.match(show(ui,'drive-status'),/自动离场/)
    await ui.emit(B,4,{...delta,canRejoin:true})
    await ui.click('drive-rejoin')
    assert.deepEqual(ui.messages().at(-1),msg('rejoin'))
    await ui.emit(B,5,{...delta,departing:true,phase:'rejoin'})
    assert.match(show(ui,'drive-status'),/接入巡线/)
    ui.key('KeyW')
    assert.deepEqual(ui.messages().at(-1),combo(B,{w:true}))
    assert.deepEqual(ui.requests,[])
  })
  test('Drive E inspect and drive budgets diverge at 40 fps, recover at 60 fps',async()=>{
    const {adaptiveBudget}=await import('../src/quality.js')
    for(const [profile,factor] of [['inspect',1],['drive',.625]]){
      const pacing=adaptiveBudget()
      for(let k=0;k<48;k++)pacing.update(40,profile)
      assert.equal(pacing.factor,factor)
      for(let k=0;k<65;k++)pacing.update(60,profile)
      assert.equal(pacing.factor,1)
    }
  })
}
