import './driveE.mjs'
import {registerHooks} from 'node:module'
import {readFileSync} from 'node:fs'
import {pathToFileURL} from 'node:url'
import {resolve} from 'node:path'
import assert from 'node:assert/strict'
const fixture=pathToFileURL(resolve('tests/driveD.fixture.js')).href
const grouped={}
for(const line of readFileSync(process.env.CAR_MERGE_TRAJECTORY,'utf8').trim().split(/\r?\n/).slice(1)){
  const [order,id,elapsed,frame,canRejoin,canDepart,...v]=line.split(',')
  assert.equal(v.length,30)
  const cars=[1,2,3].map(k=>{
    const [x,z,yaw,speed,steer,metres,wheelDegrees,patrol,laps,phase]=v.splice(0,10)
    return {vehicleId:'CAR_00'+k,x:+x,z:+z,yaw:+yaw,speed:+speed,steer:+steer,
       metres:+metres,wheelDegrees:+wheelDegrees,patrol:patrol==='True',laps:+laps,phase}
  })
  ;(grouped[order+'-'+id]??=[]).push({id:'CAR_00'+id,n:+frame,t:+elapsed,cars,
    canRejoin:canRejoin==='True',canDepart:canDepart==='True'})
}
assert.equal(Object.keys(grouped).length,18)
registerHooks({
  load(url,context,next){
    const mod=next(url,context)
    if(url!==fixture)return mod
    const src=mod.source.trimEnd()
    assert(src.endsWith('}'))
    return {...mod,source:src.slice(0,-1)+'\n;('+mergeCases.toString()+')('+JSON.stringify(grouped)+')\n}\n'}
  }
})
function mergeCases(grouped){
  const delta={camera:'follow',radar:40,taskProgress:0,washTask:'done',repairTask:'done',
    canDepart:false,canRejoin:true,canScan:false,departing:false,scanning:false}
  for(const [name,rows] of Object.entries(grouped)){
    test('Drive E merge replay '+name+' at '+rows.at(-1).t+'s',async t=>{
      const id=rows[0].id, ui=await start(t,link+'&vehicleId='+id)
      for(const [i,row] of rows.entries()){
        assert(row.canRejoin)
        await ui.emit(id,row.n,{...delta,cars:row.cars,canRejoin:row.canRejoin,canDepart:row.canDepart})
        const waiting=i+1<rows.length
        assert.equal(ui.byId('drive-rejoin').props.disabled,waiting,name+' frame '+row.n)
        assert.equal(ui.text(ui.byId('drive-status'))==='等后车通过再汇入',waiting)
        assert.equal(ui.byId('drive-w').props.disabled,false)
        if(waiting){
          assert.equal(ui.byId('drive-patrol').props.disabled,true)
          // Programmatic clicks exercise both dispatch guards even when disabled.
          await ui.click('drive-rejoin')
          await ui.click('drive-patrol')
          assert.deepEqual(ui.messages(),[msg('select',id)])
        }
      }
      await ui.click('drive-rejoin')
      assert.deepEqual(ui.messages(),[msg('select',id),msg('rejoin',id)])
      assert.deepEqual(ui.requests,[])
    })
  }
  test('Drive E merge remains manual, suppresses neither key takeover nor patrol stop',async t=>{
    const ui=await start(t,link+'&vehicleId='+C)
    const cars=grouped['132-3'][0].cars
    await ui.emit(C,1,{...delta,cars})
    assert(ui.key('KeyW'))
    assert.deepEqual(ui.messages().at(-1),combo(C,{w:true}))
    ui.key('KeyW',true)
    await ui.emit(C,2,{...delta,mode:'patrol',patrol:true,cars,canRejoin:false})
    assert(!ui.byId('drive-patrol').props.disabled)
    await ui.click('drive-patrol')
    assert.deepEqual(ui.messages().at(-1),msg('patrol',C,{active:false}))
    assert.deepEqual(ui.requests,[])
  })
  test('Drive E merge ignores other roads, other headings and non-patrol traffic',async t=>{
    const ui=await start(t,link+'&vehicleId='+C)
    let n=1
    const cars=grouped['132-3'][0].cars
    for(const change of [{x:6},{yaw:180},{patrol:false},{z:-370},{z:-244}]){
      const fleet=cars.map(car=>car.vehicleId===A?{...car,...change}:car)
      await ui.emit(C,n++,{...delta,cars:fleet})
      assert(!ui.byId('drive-rejoin').props.disabled)
    }
    await ui.emit(C,n++,{...delta,cars})
    assert(ui.byId('drive-rejoin').props.disabled)
    await ui.emit(C,n++,{...delta,cars:cars.map(c=>c.vehicleId===C?{...c,x:0}:c)})
    assert(!ui.byId('drive-rejoin').props.disabled)
    assert.deepEqual(ui.requests,[])
  })
}
