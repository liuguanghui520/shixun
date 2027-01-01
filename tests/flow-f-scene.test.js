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

test('Flow F switches live poses, routes and fleet markers without pausing the visible canvas',async()=>{
  const canvas=Object.assign(new EventTarget(),{id:'station-gpu',dataset:{},clientWidth:800,clientHeight:600,
    setAttribute(){},getBoundingClientRect:()=>({left:10,top:20,width:800,height:600})});
  const element=()=>({
    hidden:false,children:[],dataset:{},attributes:{},
    style:{getPropertyValue(key){return this[key]},setProperty(key,value){this[key]=value}},
    append(...children){this.children.push(...children)},
    setAttribute(key,value){this.attributes[key]=value}
  });
  const tags=Object.assign(element(),{clientWidth:800,clientHeight:600,hidden:true});
  const nodes=new Map([[canvas.id,canvas],['tier',{value:'3'}],['fleet-tags',tags]]);
  const document=Object.assign(new EventTarget(),{
    hidden:false, querySelectorAll:()=>[], createElement:element, head:{append:script=>script.onload()},
    getElementById(id){if(!nodes.has(id))nodes.set(id,{value:0});return nodes.get(id);}
  });
  const window=Object.assign(new EventTarget(),{isSecureContext:true});
  const calls=[],messages=[],resizes=[];
  const player={
    SendMessage(_,method,payload){calls.push([method,JSON.parse(payload)]);},
    Module:{pauseMainLoop:()=>calls.push('pause'),resumeMainLoop:()=>calls.push('resume'),
      setCanvasSize:(width,height)=>resizes.push([width,height])}
  };
  window.createTuanjieInstance=async()=>player;
  const pending=new Map();
  let now=0, nextId=1;
  function advance(ms){
    now+=ms;
    for(const [id,{at,fn}] of pending)if(at<=now){pending.delete(id);fn();}
  }
  const context=vm.createContext({window, document, parent:{postMessage:data=>messages.push(data)},
    navigator:{gpu:{requestAdapter:async()=>({})}}, location:{search:'?build=flow-f',origin:'http://localhost'},
    performance:{now:()=>now}, URLSearchParams, ResizeObserver:class {observe(){}},
    addEventListener:window.addEventListener.bind(window),
    setTimeout(fn,ms){const id=nextId++;pending.set(id,{at:now+ms,fn});return id;},
    clearTimeout:id=>pending.delete(id)
  });
  vm.runInContext(read('frame-budget.js'),context);
  vm.runInContext(read('fleet-overlay.js'),context);
  vm.runInContext(read('scene.js'),context);
  await new Promise(resolve=>setImmediate(resolve));
  function signal(name,detail={}){
    window.dispatchEvent(Object.assign(new Event(name),{detail:{...detail,canvasId:canvas.id}}));
  }
  signal('car-ready',{api:'WebGPU'});
  signal('car-helios',{phase:1});
  const marks=[{id:'H00000',color:'#e94e45'},{id:'H25593',color:'#0aafb7'},{id:'V02',color:'#ffffff'}];
  window.stationMirrorMarkers(marks);
  assert.equal(calls.some(call=>call[0]==='SetDashboardMirrorMarkers'),false);
  signal('car-dashboard-ready',{mirrorFocus:true,routeView:true,fleetView:true,mirrorInteraction:true});
  assert.deepEqual(calls.at(-1),['SetDashboardMirrorMarkers',{items:[{mirror:0,rgb:0xe94e45},{mirror:25593,rgb:0x0aafb7}]}]);
  const markerCalls=calls.length;
  window.stationMirrorMarkers(marks.slice());
  assert.equal(calls.length,markerCalls);
  window.stationMirrorMarkers([]);
  assert.deepEqual(calls.at(-1),['SetDashboardMirrorMarkers',{items:[]}]);
  function pointer(type,x=210,y=470,extra={}){
    canvas.dispatchEvent(Object.assign(new Event(type),{pointerId:1,button:0,isPrimary:true,clientX:x,clientY:y,...extra}));
  }
  pointer('pointerdown');pointer('pointerup');
  assert.deepEqual(calls.at(-1),['PickDashboardMirror',{x:.25,y:.75}]);
  signal('car-dashboard-mirror-picked',{mirror:0});
  assert.deepEqual({...messages.at(-1)},{type:'station',event:'mirror-picked',value:'H00000'});
  const picks=calls.length;
  pointer('pointerdown');pointer('pointermove',250);pointer('pointerup');
  pointer('pointerdown');pointer('pointercancel');pointer('pointerup');
  pointer('pointerdown',210,470,{button:2});pointer('pointerup');
  assert.equal(calls.length,picks);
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
  window.stationCamera('dashboard-fleet',null,frame);
  assert.deepEqual(calls.at(-1),['SetDashboardFleet',{enabled:true,frame}]);
  const units=Array.from({length:64},(_,i)=>({id:'V'+String(i+1).padStart(2,'0'),pose:{x:100,y:0,deg:90},state:'work'}));
  const fleetUpdate=items=>window.stationFleet(items,car=>car,car=>car.state);
  fleetUpdate(units);
  assert.equal(tags.children.length,0);
  signal('car-dashboard-fleet',{x:.5,y:.5,east:.00025,north:.0004});
  assert.equal(tags.children.filter(b=>!b.hidden).length,64);
  const rover=tags.children.find(b=>b.children.includes('V03'));
  assert.equal(rover.style.transform,'translate3d(420px,300px,0) translate(-50%,-50%)');
  assert.equal(rover.dataset.state,'work');
  units[2].pose.x=200;
  units[2].state='fault';
  fleetUpdate([units[2]]);
  advance(80);
  assert.equal(rover.style.transform,'translate3d(440px,300px,0) translate(-50%,-50%)');
  assert.equal(rover.dataset.state,'fault');
  assert.equal(tags.children.filter(b=>!b.hidden).length,1);
  rover.onclick();
  assert.deepEqual({...messages.at(-1)},{type:'station',event:'selected',value:'V03'});
  window.stationCamera('dashboard-follow','V03',undefined,'V07');
  assert.ok(calls.some(call=>call[0]==='SetDashboardFleet'&&!call[1].enabled));
  assert.equal(tags.hidden,true);
  const count=messages.length;
  rover.onclick();
  assert.equal(messages.length,count);
  window.stationFollow('V07',spot);
  assert.deepEqual(poses().at(-1),{enabled:false});
  window.stationFollow('V03',spot);
  assert.deepEqual(poses().at(-1),{enabled:true,vehicleId:'CAR_003',x:6,z:0,yaw:90});
  signal('car-dashboard-ready',{mirrorFocus:true,routeView:true,fleetView:true,mirrorInteraction:true,facilityInteraction:true});
  pointer('pointerdown');pointer('pointerup');
  assert.deepEqual(calls.at(-1),['PickDashboardObject',{x:.25,y:.75}]);
  signal('car-dashboard-facility-picked',{id:'M02'});
  assert.deepEqual({...messages.at(-1)},{type:'station',event:'facility-picked',value:'M02'});
  window.stationCamera('dashboard-facility','M02',frame);
  assert.deepEqual(poses().at(-1),{enabled:false});
  assert.deepEqual(calls.at(-1),['SetDashboardFacility',{enabled:true,id:'M02',frame}]);
  window.stationFacilityFrame('M01',{...frame,x:.42});
  assert.deepEqual(calls.at(-1),['SetDashboardFacility',{enabled:true,id:'M02',frame}]);
  window.stationFacilityFrame('M02',{...frame,x:.42});
  assert.deepEqual(calls.at(-1),['SetDashboardFacility',{enabled:true,id:'M02',frame:{...frame,x:.42}}]);
  window.stationCamera('dashboard-mirror','H00000',frame);
  assert.deepEqual(calls.filter(call=>call[0]==='SetDashboardFacility').at(-1),['SetDashboardFacility',{enabled:false}]);
  assert.deepEqual(mirrorCalls().at(-1),{enabled:true,mirror:0,...frame});
  signal('car-dashboard-ready',{mirrorFocus:true,routeView:true,fleetView:true,worldFleet:true,mirrorInteraction:true,facilityInteraction:true});
  const all=units.map((car,i)=>({...car,pose:{...car.pose},model:['V07','V02','V10'][i%3]}));
  const snapshots=()=>calls.filter(call=>call[0]==='SetDashboardFleetSnapshot').map(call=>call[1].poses);
  window.stationFleet(all,car=>car,car=>car.state);
  assert.equal(snapshots().at(-1).length,64);
  assert.equal(snapshots().at(-1)[0].model,3);
  window.stationCamera('dashboard-top',null,frame);
  assert.deepEqual(calls.at(-1),['SetDashboardFleet',{enabled:true,showMarkers:true,frame}]);
  assert.equal(tags.hidden,true);
  const before=snapshots().length;
  all[63].pose.x=84;
  window.stationFleet(all,car=>car,car=>car.state);
  all[63].pose.x=86;
  window.stationFleet(all,car=>car,car=>car.state);
  assert.equal(snapshots().length,before);
  advance(100);
  assert.deepEqual(snapshots().at(-1).at(-1),{unit:64,model:3,x:86,z:0,yaw:90});
  window.stationCamera('dashboard-fleet',null,frame);
  assert.deepEqual(calls.at(-1),['SetDashboardFleet',{enabled:true,frame}]);
  assert.equal(tags.hidden,false);
  window.stationFleet(all,car=>car,car=>car.state,all.slice(0,1));
  signal('car-dashboard-fleet',{x:.5,y:.5,east:.00025,north:.0004});
  assert.equal(tags.children.filter(b=>!b.hidden).length,1);
  window.stationCamera('dashboard-follow','V03',undefined,'V07');
  window.stationFollow('V03',spot);
  assert.equal(poses().at(-1).unit,3);
  const fieldCalls=calls.filter(call=>call[0]==='SetField');
  assert.equal(fieldCalls.length,1);
  const initialSize=resizes.at(-1);
  for(let i=0;i<8;i++)signal('car-metrics',{fps:22,bufferWidth:canvas.width,bufferHeight:canvas.height,frameTimesMs:[45,46]});
  advance(100);
  assert.ok(resizes.at(-1)[0]<initialSize[0]);
  const resizeCount=resizes.length;
  window.stationCamera('site');
  window.stationCamera('dashboard-follow','V03',undefined,'V07');
  advance(100);
  assert.equal(resizes.length,resizeCount);
  window.stationFollow('V03',spot);
  window.stationPaused(true);
  const poseCount=poses().length, sampleCount=messages.filter(m=>m.event==='performance').length;
  window.stationFollow('V03',{...spot,x:spot.x+3});
  advance(80);
  assert.equal(poses().length,poseCount);
  signal('car-metrics',{fps:2,frameTimesMs:[500]});
  window.stationPaused(false);
  assert.equal(poses().at(-1).x,spot.x+3);
  signal('car-metrics',{fps:2,frameTimesMs:[500]});
  assert.equal(messages.filter(m=>m.event==='performance').length,sampleCount);
  signal('car-metrics',{fps:60,frameTimesMs:[16,17,31],frameP95:17,bufferWidth:canvas.width,bufferHeight:canvas.height});
  const perf=messages.at(-1);
  assert.equal(perf.event,'performance');
  assert.equal(perf.value.maxMs,31);
  assert.equal(perf.value.width,canvas.width);
  document.hidden=true;
  document.dispatchEvent(new Event('visibilitychange'));
  document.hidden=false;
  document.dispatchEvent(new Event('visibilitychange'));
  assert.deepEqual(calls.filter(call=>typeof call==='string'),['pause','resume','pause','resume']);
});
