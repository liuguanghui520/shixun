'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const D=require('../dispatch'),Patrol=require('../fleet');
const site=(()=>{
  global.window={};
  try{
    require('../scene/site-data');
    return window.CSP_SITE;
  }finally{delete global.window;}
})();

function setup(available=true){
  const window=Object.assign(new EventTarget(),{isSecureContext:true,CSP_SITE:site});
  const context=vm.createContext({window,navigator:{gpu:{requestAdapter(){}}},location:{origin:'http://127.0.0.1:8080'},
    AbortController,clearTimeout,setTimeout,fetch:async (url,opts)=>{
      if(url==='./tuanjie/available')return {ok:true,json:async()=>available};
      assert.equal(url,'./tuanjie/flow-f/webgpu.loader.js');
      assert.equal(opts.method,'HEAD');
      return {ok:available};
    }});
  for(const file of ['vue.global.prod.js','renderer.js'])
    vm.runInContext(fs.readFileSync(require.resolve('../'+file),'utf8'),context);
  return context;
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));

test('no export, WebGPU unavailable or explicit Three.js keeps the interactive scene',async()=>{
  for(const reason of ['missing','unsupported','three']){
    const ctx=setup(reason!=='missing');
    if(reason==='unsupported')delete ctx.navigator.gpu;
    const r=ctx.stationRenderer(reason==='three'?'three':null);
    await settle();
    assert.equal(r.checking.value,false);
    assert.equal(r.engine.value,false);
    assert.equal(r.showShot('all'),false);
  }
});

test('camera selection, GPU loss and recovery reuse the dashboard and latest camera request',async t=>{
  const ctx=setup(),r=ctx.stationRenderer();
  await settle();
  assert.equal(r.engine.value,true);
  assert.equal(r.gpu.value,null);
  const calls=[];
  const player={stationCamera:name=>calls.push(name),stationPaused:value=>calls.push(value)};
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,source=player){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value:'device lost'}}));
  }
  signal('ready');
  await settle();
  assert.match(r.gpu.value,/WebGPU/);
  assert.equal(r.showShot('follow'),false);
  r.interactive(api=>api.camera('map'));
  r.interactive(api=>api.camera('follow'));
  await settle();
  assert.equal(calls.at(-1),true);
  const api={camera:name=>calls.push(name)};
  r.scene.value={contentWindow:{CSPBusiness:api}};
  r.ready('GPU')(r.bridge());
  assert.equal(calls.at(-1),'follow');
  assert.equal(r.showShot('all'),true);
  await settle();
  assert.deepEqual(calls.slice(-2),['site',false]);
  signal('fallback',{});
  assert.equal(r.engine.value,true);
  r.scene.value=null;
  signal('fallback');
  assert.equal(r.engine.value,false);
  assert.equal(r.reason.value,'device lost');
  r.ready('GPU')(api);
  assert.equal(calls.at(-1),'all');
  assert.equal(r.showShot('tower'),false);
});

test('Flow F exports only recent render diagnostics from its own iframe',async t=>{
  const ctx=setup(),r=ctx.stationRenderer('flow-f');
  const player={stationCamera(){},stationPaused(){}};
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,value,source=player){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value}}));
  }
  signal('ready');
  const value={camera:'dashboard-follow',phase:'repair',fps:46.228,p95Ms:26.1,maxMs:91,width:1600,height:900,
    scale:.875,slowBridge:{method:'ApplyState',ms:32.9},unrelated:'discard'};
  signal('performance',value,{});
  assert.equal(r.renderSample.value,null);
  signal('performance',value);
  assert.equal(r.renderSample.value.fps,46.23);
  assert.equal(r.renderSample.value.maxMs,91);
  r.performanceEvent('simulation',{ms:21.5,speed:20});
  signal('fallback','device lost');
  assert.equal(r.engine.value,false);
  assert.equal(r.renderSample.value.camera,'dashboard-follow');
  signal('performance',{...value,fps:120});
  assert.equal(r.renderSample.value.fps,46.23);
  let blob,clicked=false;
  ctx.Blob=Blob;
  ctx.URL={createObjectURL(value){blob=value;return 'blob:local-tool';},revokeObjectURL(){}};
  ctx.document={createElement:()=>({click(){clicked=true;}})};
  r.downloadRenderPerformance();
  const report=JSON.parse(await blob.text());
  assert.equal(clicked,true);
  assert.equal(report.samples.length,1);
  assert.equal(report.samples[0].unrelated,undefined);
  assert.deepEqual(report.samples[0].slowBridge,{method:'ApplyState',ms:32.9});
  assert.ok(report.events.some(e=>e.type==='simulation'&&e.speed===20));
  assert.ok(report.events.some(e=>e.type==='fallback'));
});

test('Flow F follows the selected dashboard vehicle once the player announces pose support',async t=>{
  const ctx=setup(),r=ctx.stationRenderer('flow-f');
  await settle();
  assert.equal(r.initialShot,'all');
  assert.match(r.cinemaUrl,/\?build=flow-f$/);
  const calls=[];
  const player={stationCamera:(name,id)=>calls.push([name,id]),stationPaused(){},stationFollow:(id,pose,job)=>calls.push([id,pose,job])};
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,source=player){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value:'device lost'}}));
  }
  signal('ready');
  assert.deepEqual(calls.at(-1),['site',null]);
  signal('dashboard-ready',{});
  assert.equal(r.showShot('follow','V02'),false);
  signal('dashboard-ready');
  assert.equal(r.showShot('follow','V03'),false);
  assert.equal(r.showShot('follow','V02'),true);
  const pose={x:-8,y:-23,deg:240};
  r.followPose('V02',pose);
  assert.deepEqual(calls.slice(-2),[['dashboard-follow','V02'],['V02',pose,undefined]]);
  assert.equal(r.showShot('follow','V07'),true);
  const scan={mirror:2994,phase:'scan',progress:.5};
  r.followPose('V07',pose,scan);
  assert.deepEqual(calls.slice(-2),[['dashboard-follow','V07'],['V07',pose,scan]]);
  assert.equal(r.showShot('follow','V10'),true);
  r.followPose('V07',{...pose,x:18},scan);
  assert.deepEqual(calls.at(-1),['dashboard-follow','V10']);
  const wash={mirror:2323,phase:'wash',progress:.5};
  r.followPose('V10',pose,wash);
  assert.deepEqual(calls.at(-1),['V10',pose,wash]);
  signal('fallback');
  r.followPose('V10',{...pose,x:34},wash);
  assert.deepEqual(calls.at(-1),['normal',undefined]);
  const api={camera:name=>calls.push(name)};
  r.ready('GPU')(api);
  assert.equal(calls.at(-1),'follow');
});

test('Flow F switches from the target mirror to its route and the current vehicle pose',async t=>{
  const ctx=setup(),r=ctx.stationRenderer('flow-f');
  const calls=[];
  const player={
    stationCamera:(...args)=>calls.push(args),
    stationFollow:(...args)=>calls.push(args),
    stationMirrorFrame:(...args)=>calls.push(args),
    stationRouteFrame:(...args)=>calls.push(args),
    stationRoute:(...args)=>calls.push(args),
    stationPaused:value=>calls.push(['paused',value])
  };
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,value,source=player){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value}}));
  }
  signal('ready');
  signal('dashboard-ready',{});
  const frame={x:.36,y:.52,width:.72,height:.8};
  assert.equal(r.showShot('object','H00000',frame),false);
  signal('dashboard-ready',{mirrorFocus:true},{});
  assert.equal(r.showShot('object','H00000',frame),false);
  signal('dashboard-ready',{mirrorFocus:true});
  assert.equal(r.showShot('route','V10',frame),false);
  signal('dashboard-ready',{mirrorFocus:true,routeView:true});
  assert.equal(r.showShot('object','G01',frame),false);
  assert.equal(r.showShot('object','H00000',frame),true);
  assert.equal(r.mirrorFocus.value,'H00000');
  assert.deepEqual(calls.at(-1),['dashboard-mirror','H00000',frame]);
  const nextFrame={...frame,x:.4};
  r.frameMirror(nextFrame);
  assert.deepEqual(calls.at(-1),['H00000',nextFrame]);
  assert.equal(r.showShot('object','H02323',frame),true);
  signal('mirror-exit','H00000');
  assert.equal(r.mirrorFocus.value,'H02323');
  assert.deepEqual(calls.at(-1),['dashboard-mirror','H02323',frame]);
  const pose={x:12,y:20,deg:5},wash={mirror:2323,phase:'wash',progress:.6};
  const path=[{x:1,y:2},{x:12,y:20}];
  assert.equal(r.showShot('route','V03',frame),false);
  assert.equal(r.showShot('route','V10',frame),true);
  assert.equal(r.mirrorFocus.value,null);
  assert.equal(r.routeFocus.value,'V10');
  assert.deepEqual(calls.at(-1),['dashboard-route','V10',frame,'V10']);
  r.frameRoute(nextFrame);
  assert.deepEqual(calls.at(-1),['V10',nextFrame]);
  r.routePose('V02',pose,wash,path,1,true);
  r.followPose('V10',pose,wash);
  assert.deepEqual(calls.at(-1),['V10',nextFrame]);
  r.routePose('V10',pose,wash,path,2,true);
  assert.deepEqual(calls.at(-1),['V10',pose,wash,path,2,true]);
  assert.equal(r.showShot('follow','V10'),true);
  assert.equal(r.mirrorFocus.value,null);
  assert.equal(r.routeFocus.value,null);
  r.followPose('V10',pose,wash);
  assert.deepEqual(calls.slice(-2),[['dashboard-follow','V10',undefined,'V10'],['V10',pose,wash]]);
  await settle();
  assert.equal(calls.some(call=>call[0]==='paused'&&call[1]),false);
  assert.equal(r.showShot('object','H02323',frame),true);
  signal('mirror-exit','H02323');
  assert.equal(r.mirrorFocus.value,null);
  assert.equal(r.showShot('object','H02323',frame),true);
  signal('fallback','device lost');
  assert.equal(r.mirrorFocus.value,null);
  r.ready('GPU')({camera:(...args)=>calls.push(args)});
  assert.deepEqual(calls.at(-1),['object','H02323']);
});

test('Flow F uses each facility ID and carries it into the lightweight scene after GPU loss',async t=>{
  const ctx=setup(),r=ctx.stationRenderer('flow-f'),calls=[];
  const player={stationCamera:(...args)=>calls.push(args),stationFacilityFrame:(...args)=>calls.push(args),stationPaused(){}};
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,value){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source:player,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value}}));
  }
  signal('ready');
  const frame={x:.35,y:.52,width:.7,height:.8};
  assert.equal(r.showShot('object','M02',frame),false);
  signal('dashboard-ready',{facilityInteraction:true,mirrorFocus:true});
  assert.equal(r.showShot('object','M99',frame),false);
  assert.equal(r.showShot('object','R01',frame),false);
  assert.equal(r.showShot('object','M01',frame),true);
  assert.deepEqual(calls.at(-1),['dashboard-facility','M01',frame]);
  assert.equal(r.showShot('object','M02',frame),true);
  signal('facility-exit','M01');
  assert.equal(r.facilityFocus.value,'M02');
  r.frameFacility({...frame,x:.42});
  assert.deepEqual(calls.at(-1),['M02',{...frame,x:.42}]);
  assert.equal(r.showShot('object','H00000',frame),true);
  assert.equal(r.facilityFocus.value,null);
  assert.equal(r.mirrorFocus.value,'H00000');
  assert.equal(r.showShot('object','B04',frame),true);
  signal('fallback','device lost');
  assert.equal(r.facilityFocus.value,null);
  r.ready('GPU')({camera:(...args)=>calls.push(args)});
  assert.deepEqual(calls.at(-1),['object','B04']);
});

test('Flow F top view and normal cameras receive the full fleet without the fleet panel',async t=>{
  const ctx=setup(),r=ctx.stationRenderer('flow-f'),calls=[];
  const player={stationCamera:(...args)=>calls.push(args),stationFleetFrame:frame=>calls.push(['frame',frame]),
    stationFleet:(all,_,group,visible)=>calls.push(['poses',all.length,group(all[0]),visible.length]),stationPaused(){}};
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,value){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source:player,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value}}));
  }
  signal('ready');
  signal('dashboard-ready',{fleetView:true});
  const frame={x:.4,y:.5,width:.8,height:.9},units=Patrol.initial(site).units;
  assert.equal(r.showShot('top',null,frame),false);
  signal('dashboard-ready',{fleetView:true,worldFleet:true,mirrorFocus:true,facilityInteraction:true});
  for(const [shot,id] of [['top',null],['all',null],['panorama',null],['tower',null],['object','H00000'],['object','T01']]){
    assert.equal(r.showShot(shot,id,frame),true);
    assert.equal(r.topFocus.value,shot==='top');
    assert.equal(r.fleetFocus.value,false);
    assert.equal(r.engine.value,true);
    if(shot==='top'){
      assert.deepEqual(calls.at(-1),['dashboard-top',null,frame]);
      r.frameFleet(frame);
      assert.deepEqual(calls.at(-1),['frame',frame]);
    }
    r.fleetPoses(units,car=>car,Patrol.groupOf);
    assert.deepEqual(calls.at(-1),['poses',64,'idle',64]);
  }
  assert.equal(r.showShot('fleet',null,frame),true);
  r.fleetPoses(units,car=>car,Patrol.groupOf,units.slice(0,2));
  assert.deepEqual(calls.at(-1),['poses',64,'idle',2]);
  assert.equal(r.showShot('top',null,frame),true);
  signal('fallback','device lost');
  assert.equal(r.topFocus.value,false);
  r.ready('GPU')({camera:(...args)=>calls.push(args)});
  assert.deepEqual(calls.at(-1),['top',null]);
});

test('the Flow F fleet uses the roster model for an individual vehicle and keeps updating its own pose',async t=>{
  const ctx=setup(),r=ctx.stationRenderer('flow-f');
  const calls=[];
  const player={
    stationCamera:(...args)=>calls.push(args),
    stationFollow:(...args)=>calls.push(args),
    stationFleetFrame:frame=>calls.push(['frame',frame]),
    stationFleet:(units,draw,group)=>calls.push(['fleet',units.map(c=>[c.id,draw(c).pose,group(c)])]),
    stationPaused:value=>calls.push(['paused',value])
  };
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,value){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source:player,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value}}));
  }
  signal('ready');
  signal('dashboard-ready',{routeView:true});
  assert.equal(r.showShot('fleet'),false);
  assert.equal(r.showShot('follow','V03',undefined,'V07'),false);
  signal('dashboard-ready',{routeView:true,fleetView:true});
  const frame={x:.36,y:.52,width:.72,height:.8};
  assert.equal(r.showShot('fleet',null,frame),true);
  assert.equal(r.fleetFocus.value,true);
  assert.deepEqual(calls.at(-1),['dashboard-fleet',null,frame]);
  r.frameFleet(frame);
  assert.deepEqual(calls.at(-1),['frame',frame]);
  const units=Patrol.initial(site).units;
  r.fleetPoses(units,c=>c,Patrol.groupOf);
  assert.equal(calls.at(-1)[1].length,64);
  const car=units.find(c=>c.id==='V03');
  assert.equal(car.model,'V07');
  assert.equal(r.showShot('follow',car.id,undefined,car.model),true);
  assert.equal(r.fleetFocus.value,false);
  assert.deepEqual(calls.at(-1),['dashboard-follow','V03',undefined,'V07']);
  r.followPose('V07',car.pose);
  assert.deepEqual(calls.at(-1),['dashboard-follow','V03',undefined,'V07']);
  r.followPose(car.id,car.pose);
  assert.deepEqual(calls.at(-1),['V03',car.pose,undefined]);
  assert.equal(r.showShot('route',car.id,frame,car.model),true);
  assert.deepEqual(calls.at(-1),['dashboard-route','V03',frame,'V07']);
  assert.equal(r.showShot('follow','V02',undefined,'V07'),false);
  assert.equal(r.showShot('follow','V65',undefined,'V07'),false);
  await settle();
  assert.equal(calls.some(call=>call[0]==='paused'&&call[1]),false);
});

test('a dashboard order animates the V02 arm only between arrival and inspection',()=>{
  const ctx=setup();
  const sim=Patrol.initial(site),runner=Patrol.machine(sim,site,D);
  const car=runner.car('V02'),order=runner.current(car);
  const animation=()=>ctx.dashboardJob(car,order);
  assert.equal(order.device,'H00000');
  assert.equal(car.phase,'travel');
  assert.equal(animation(),undefined);
  for(let i=0;i<200&&car.phase==='travel';i++)runner.tick(.1);
  assert.equal(car.phase,'repair');
  assert.equal(animation().mirror,0);
  assert.equal(animation().height,2.48);
  const [east,north]=site.mirrors[0];
  assert.ok(Math.hypot(east-car.pose.x,north-car.pose.y)<8);
  runner.tick(5);
  const progress=animation().progress;
  assert.ok(progress>0&&progress<1);
  runner.pause();
  runner.tick(4);
  assert.equal(animation().progress,progress);
  runner.pause();
  assert.equal(ctx.dashboardJob({...car,fault:'故障'},order),undefined);
  assert.equal(ctx.dashboardJob({...car,manual:true},order),undefined);
  assert.equal(ctx.dashboardJob(car,{...order,vehicle:'V45'}),undefined);
  for(let i=0;i<200&&car.phase==='repair';i++)runner.tick(.1);
  assert.equal(car.phase,'verify');
  assert.equal(animation(),undefined);
  runner.tick(5);
  assert.equal(order.status,'done');
  assert.equal(animation(),undefined);
});

test('the V07 gimbal follows only the local scan at the current mirror and parks for travel',()=>{
  const ctx=setup(),sim=Patrol.initial(site),runner=Patrol.machine(sim,site,D);
  const car=runner.car('V07'),animation=()=>ctx.dashboardJob(car,runner.current(car));
  assert.equal(car.phase,'patrol');
  assert.equal(animation(),undefined);
  for(let i=0;i<100&&car.phase==='patrol';i++)runner.tick(.1);
  assert.equal(car.phase,'scan');
  assert.equal(runner.current(car),undefined);
  assert.equal(car.target,'H02994');
  assert.equal(animation().mirror,2994);
  assert.equal(animation().phase,'scan');
  const start=animation().progress;
  runner.tick(.6);
  const progress=animation().progress;
  assert.ok(progress>start&&progress<1);
  runner.pause();
  runner.tick(1);
  assert.equal(animation().progress,progress);
  runner.pause();
  for(const change of [{manual:true},{fault:'offline'},{external:true},{telemetry:true},
    {target:'V10'},{ratio:NaN},{id:'V02'},{id:'V10'}])
    assert.equal(ctx.dashboardJob({...car,...change}),undefined);
  const scans=car.checks;
  for(let i=0;i<40&&car.phase==='scan';i++)runner.tick(.1);
  assert.equal(car.checks,scans+1);
  assert.equal(car.phase,'patrol');
  assert.equal(animation(),undefined);
});

test('the V10 dust order drives wash progress through arrival, pause and inspection',()=>{
  const ctx=setup();
  const sim=Patrol.initial(site),runner=Patrol.machine(sim,site,D);
  const car=runner.car('V10'),order=runner.current(car);
  const animation=()=>ctx.dashboardJob(car,order);
  assert.equal(order.device,'H02323');
  assert.equal(car.phase,'travel');
  assert.equal(animation(),undefined);
  for(let i=0;i<4000&&car.phase==='travel';i++)runner.tick(.1);
  assert.equal(car.phase,'repair');
  assert.equal(animation().phase,'wash');
  assert.equal(animation().mirror,2323);
  const cleaner={...car,id:'V12'};
  assert.equal(ctx.dashboardJob(cleaner,order),undefined);
  assert.equal(ctx.dashboardJob(cleaner,{...order,vehicle:'V12'}).phase,'wash');
  const [east,north]=site.mirrors[2323];
  assert.ok(Math.abs(Math.hypot(east-car.pose.x,north-car.pose.y)-4.85)<.01);
  for(let i=0;i<32;i++)runner.tick(.1);
  const progress=animation().progress;
  assert.ok(progress>0&&progress<1);
  runner.pause();
  runner.tick(.1);
  assert.equal(animation().progress,progress);
  runner.pause();
  for(const flag of ['manual','fault','external','telemetry'])
    assert.equal(ctx.dashboardJob({...car,[flag]:true},order),undefined);
  for(const change of [{status:'pending'},{id:99},{vehicle:'V02'},{device:'H00000'},{type:'part'}])
    assert.equal(ctx.dashboardJob(car,{...order,...change}),undefined);
  assert.equal(ctx.dashboardJob(runner.car('V02'),order),undefined);
  for(let i=0;i<100&&car.phase==='repair';i++)runner.tick(.1);
  assert.equal(car.phase,'verify');
  assert.equal(order.status,'active');
  assert.equal(animation(),undefined);
  for(let i=0;i<50&&car.phase==='verify';i++)runner.tick(.1);
  assert.equal(order.status,'done');
  assert.equal(animation(),undefined);
});
