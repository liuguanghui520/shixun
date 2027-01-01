'use strict';

const test=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

const read=name=>fs.readFileSync(require.resolve('../tuanjie/'+name),'utf8');

test('a single slow frame leaves quality stable and sustained load can recover',()=>{
  const context=vm.createContext({});
  vm.runInContext(read('frame-budget.js'),context);
  const budget=context.flowFrameBudget();
  const report=(fps,count)=>{for(let i=0;i<count;i++)budget.update(fps,'drive');};
  report(60,6);
  report(5,1);
  report(60,12);
  assert.equal(budget.scale,1);
  report(26,3);
  assert.equal(budget.scale,.875);
  report(60,15);
  assert.equal(budget.scale,1);
});

test('Flow F preserves the final pose across throttling and pauses only when hidden',async()=>{
  const canvas=Object.assign(new EventTarget(),{id:'station-gpu',dataset:{},clientWidth:800,clientHeight:600});
  const nodes=new Map([[canvas.id,canvas],['tier',{value:'3'}]]);
  const document=Object.assign(new EventTarget(),{
    hidden:false, querySelectorAll:()=>[], createElement:()=>({}), head:{append:script=>script.onload()},
    getElementById(id){if(!nodes.has(id))nodes.set(id,{value:0});return nodes.get(id);}
  });
  const window=Object.assign(new EventTarget(),{isSecureContext:true});
  const calls=[];
  const player={
    SendMessage(_,method,payload){calls.push([method,JSON.parse(payload)]);},
    Module:{pauseMainLoop:()=>calls.push('pause'),resumeMainLoop:()=>calls.push('resume')}
  };
  window.createTuanjieInstance=async()=>player;
  const pending=new Map();
  let now=0, nextId=1;
  function advance(ms){
    now+=ms;
    for(const [id,{at,fn}] of pending)if(at<=now){pending.delete(id);fn();}
  }
  const context=vm.createContext({window, document, parent:{postMessage(){}},
    navigator:{gpu:{requestAdapter:async()=>({})}}, location:{search:'?build=flow-f',origin:'http://localhost'},
    performance:{now:()=>now}, URLSearchParams, ResizeObserver:class {observe(){}},
    addEventListener:window.addEventListener.bind(window),
    setTimeout(fn,ms){const id=nextId++;pending.set(id,{at:now+ms,fn});return id;},
    clearTimeout:id=>pending.delete(id)
  });
  vm.runInContext(read('frame-budget.js'),context);
  vm.runInContext(read('scene.js'),context);
  await new Promise(resolve=>setImmediate(resolve));
  function signal(name,detail={}){
    window.dispatchEvent(Object.assign(new Event(name),{detail:{...detail,canvasId:canvas.id}}));
  }
  signal('car-ready',{api:'WebGPU'});
  signal('car-helios',{phase:1});
  signal('car-dashboard-ready',{mirrorFocus:true,routeView:true});
  window.stationCamera('dashboard-follow','V02');
  window.stationFollow('V02',{x:10,y:20,deg:361});
  window.dispatchEvent(new Event('blur'));
  window.stationFollow('V02',{x:11,y:20,deg:364});
  window.stationFollow('V02',{x:12,y:20,deg:725});
  const poses=()=>calls.filter(call=>Array.isArray(call)&&call[0]==='SetDashboardPose').map(call=>call[1]);
  assert.deepEqual(poses(),[{enabled:true,vehicleId:'CAR_002',x:10,z:20,yaw:1}]);
  advance(40);
  assert.deepEqual(poses().at(-1),{enabled:true,vehicleId:'CAR_002',x:12,z:20,yaw:5});
  const pose={x:12,y:20,deg:725};
  const job={mirror:0,phase:'repair',progress:.4,height:2.48};
  window.stationFollow('V02',pose,job);
  advance(40);
  assert.deepEqual(poses().at(-1),{enabled:true,vehicleId:'CAR_002',x:12,z:20,yaw:5,job});
  window.stationFollow('V02',pose,{...job,progress:.7});
  advance(40);
  assert.equal(poses().at(-1).job.progress,.7);
  window.stationFollow('V02',pose,{...job,progress:.9});
  window.stationFollow('V02',pose);
  assert.deepEqual(poses().at(-1),{enabled:true,vehicleId:'CAR_002',x:12,z:20,yaw:5});
  assert.equal(calls.includes('pause'),false);
  window.stationFollow('V02',{x:13,y:20,deg:726},job);
  window.stationCamera('dashboard-follow','V10');
  window.stationFollow('V02',pose,job);
  advance(40);
  assert.deepEqual(poses().at(-1),{enabled:false});
  const wash={mirror:2323,phase:'wash',progress:.4};
  window.stationFollow('V10',pose,wash);
  assert.deepEqual(poses().at(-1),{enabled:true,vehicleId:'CAR_001',x:12,z:20,yaw:5,job:wash});
  window.stationFollow('V10',pose,{...wash,progress:.6});
  const mirrorCalls=()=>calls.filter(call=>Array.isArray(call)&&call[0]==='SetDashboardMirror').map(call=>call[1]);
  const frame={x:.36,y:.52,width:.72,height:.8};
  window.stationCamera('dashboard-mirror','H02323',frame);
  assert.deepEqual(poses().at(-1),{enabled:false});
  assert.deepEqual(mirrorCalls().at(-1),{enabled:true,mirror:2323,...frame});
  window.stationFollow('V10',pose,{...wash,progress:.7});
  advance(40);
  assert.deepEqual(poses().at(-1),{enabled:false});
  window.stationCamera('dashboard-mirror','H00000',frame);
  assert.deepEqual(mirrorCalls().at(-1),{enabled:true,mirror:0,...frame});
  window.stationMirrorFrame('H02323',{...frame,x:.41});
  assert.equal(mirrorCalls().length,2);
  window.stationMirrorFrame('H00000',{...frame,x:.41});
  assert.deepEqual(mirrorCalls().at(-1),{enabled:true,mirror:0,...frame,x:.41});
  window.stationCamera('dashboard-route','V10',frame);
  assert.deepEqual(mirrorCalls().at(-1),{enabled:false});
  const routes=()=>calls.filter(call=>Array.isArray(call)&&call[0]==='SetDashboardRoute').map(call=>call[1]);
  const route=[{x:0,y:0},{x:10,y:0},{x:0,y:0},{x:10,y:0}];
  const spot={x:6,y:0,deg:90};
  window.stationRoute('V10',spot,undefined,route,1,true);
  assert.deepEqual(routes().at(-1),{enabled:true,vehicleId:'CAR_001',points:route,frame});
  assert.equal(poses().at(-1).routeProgress,6);
  // The same coordinates may be on a later leg after turning back.
  window.stationRoute('V10',spot,undefined,route,3,true);
  advance(40);
  assert.equal(poses().at(-1).routeProgress,26);
  assert.equal(routes().length,2);
  window.stationRoute('V10',{...spot,x:10},wash,route,4,true);
  advance(40);
  assert.equal(poses().at(-1).routeProgress,30);
  assert.equal(poses().at(-1).showRoute,true);
  const replanned=[{x:6,y:0},{x:6,y:10}];
  window.stationRoute('V10',{...spot,y:2},undefined,replanned,1,false);
  assert.deepEqual(routes().at(-1).points,replanned);
  assert.equal(poses().at(-1).routeProgress,2);
  assert.equal(poses().at(-1).showRoute,false);
  window.stationRoute('V10',spot,undefined,[],1,true);
  assert.deepEqual(routes().at(-1).points,[]);
  assert.equal(poses().at(-1).routeProgress,0);
  window.stationCamera('dashboard-follow','V10');
  assert.deepEqual(routes().at(-1),{enabled:false});
  window.stationFollow('V10',pose,{...wash,progress:.8});
  advance(40);
  assert.deepEqual(poses().at(-1),{enabled:true,vehicleId:'CAR_001',x:12,z:20,yaw:5,job:{...wash,progress:.8}});
  window.stationCamera('dashboard-follow','V07');
  assert.deepEqual(poses().at(-1),{enabled:false});
  const scan={mirror:2994,phase:'scan',progress:.35};
  window.stationFollow('V07',pose,scan);
  assert.deepEqual(poses().at(-1),{enabled:true,vehicleId:'CAR_003',x:12,z:20,yaw:5,job:scan});
  window.stationFollow('V07',pose);
  assert.deepEqual(poses().at(-1),{enabled:true,vehicleId:'CAR_003',x:12,z:20,yaw:5});
  window.stationCamera('site');
  advance(40);
  assert.deepEqual(poses().at(-1),{enabled:false});
  window.stationPaused(true);
  window.stationPaused(false);
  document.hidden=true;
  document.dispatchEvent(new Event('visibilitychange'));
  document.hidden=false;
  document.dispatchEvent(new Event('visibilitychange'));
  assert.deepEqual(calls.filter(call=>typeof call==='string'),['pause','resume','pause','resume']);
});
