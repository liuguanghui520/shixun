'use strict';

const stationShots={panorama:'tower',all:'site',tower:'tower'};
const dashboardCars=new Set(['V02','V07','V10']);
function dashboardJob(car,order){
  const model=car.model??car.id;
  if(!dashboardCars.has(model)||(dashboardCars.has(car.id)&&car.id!==model)||car.manual||car.fault||car.external||car.telemetry||
    !/^H\d{5}$/.test(car.target)||!Number.isFinite(car.ratio))return;
  const mirror=Number(car.target.slice(1)),progress=Math.max(0,Math.min(1,car.ratio));
  if(model==='V07')return car.phase==='scan'?{mirror,phase:'scan',progress}:undefined;
  if(car.phase!=='repair'||!order||order.id!==car.active||order.status!=='active'||
    order.vehicle!==car.id||order.device!==car.target)return;
  if(model==='V10')return order.type==='dust'?{mirror,phase:'wash',progress}:undefined;
  const height={angle:2.48,heat:1.62,part:({1:1.46,2:1.92,3:2.36})[order.part]}[order.type]??1.55;
  return {mirror,phase:'repair',progress,height};
}
async function playerAvailable(preference){
  if(preference==='three'||!window.isSecureContext||!navigator.gpu?.requestAdapter)return false;
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),3000);
  try{
    if(preference==='flow-f'){
      const response=await fetch('./tuanjie/flow-f/webgpu.loader.js',{method:'HEAD',signal:controller.signal});
      return response.ok;
    }
    const response=await fetch('./tuanjie/available',{cache:'no-store',signal:controller.signal});
    if(response.ok)return await response.json()===true;
    // A static deployment may only provide the exported files.
    if(response.status===404){
      const loader=await fetch('./tuanjie/0a907e23a13d93d4/webgpu.loader.js',{method:'HEAD',signal:controller.signal});
      return loader.ok;
    }
  }catch{
    // The built-in scene is usable even if discovery failed.
  }finally{clearTimeout(timeout)}
  return false;
}

function stationRenderer(preference){
  const {ref,computed,watch}=Vue;
  const scene=ref(null),cinema=ref(null),checking=ref(true),available=ref(false);
  const engine=ref(false),playerReady=ref(false),reason=ref(''),threeGpu=ref(null);
  const worldFleetAvailable=ref(false);
  const mirrorFocus=ref(null),facilityFocus=ref(null),routeFocus=ref(null),fleetFocus=ref(false),topFocus=ref(false);
  const flowF=preference==='flow-f';
  const renderSample=ref(null);
  const samples=[],performanceEvents=[];
  function remember(list,entry,limit){
    const at=Date.now();
    while(list.length&&(list.length>=limit||list[0].at<at-120000))list.shift();
    list.push({at,...entry});
  }
  function performanceEvent(type,detail){
    if(flowF&&engine.value&&playerReady.value)remember(performanceEvents,{type,...detail},120);
  }
  function readRenderSample(value){
    if(!engine.value||!playerReady.value||!value||typeof value.camera!=='string'||!Number.isFinite(value.fps)||value.fps<=0)return;
    const sample={camera:value.camera,phase:value.phase||''};
    for(const key of ['fps','p95Ms','maxMs','slowFrames','width','height','scale','drawCalls'])
      if(Number.isFinite(value[key]))sample[key]=Math.round(value[key]*100)/100;
    const command=value.slowBridge;
    if(typeof command?.method==='string'&&Number.isFinite(command.ms))
      sample.slowBridge={method:command.method,ms:Math.round(command.ms*10)/10};
    renderSample.value=sample;
    remember(samples,sample,120);
  }
  function downloadRenderPerformance(){
    const since=Date.now()-120000;
    const report={renderer:'Flow F WebGPU',samples:samples.filter(item=>item.at>=since),events:performanceEvents.filter(item=>item.at>=since)};
    const blob=new Blob([JSON.stringify(report,null,2)],{type:'application/json'});
    const url=URL.createObjectURL(blob);
    const link=document.createElement('a');
    link.href=url;
    link.download='flow-f-render-performance.json';
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  const cinemaUrl='./tuanjie/index.html'+(flowF?'?build=flow-f':'');
  const initialShot=flowF?'all':'panorama';
  const gpu=computed(()=>engine.value?(playerReady.value?(flowF?'团结引擎 · Flow F WebGPU':'团结引擎 · WebGPU'):null):threeGpu.value);
  const activeFrame=computed(()=>engine.value?cinema.value:scene.value);
  const bridge=()=>!engine.value&&threeGpu.value!==null?scene.value?.contentWindow?.CSPBusiness:null;
  let shot=initialShot,followCar=null,shotModel=null,shotFrame,pending=null;
  let canFollow=false,canLocate=false,canRoute=false,canFleet=false,canLocateFacility=false;
  playerAvailable(preference).then(found=>{
    available.value=found;
    engine.value=found&&checking.value;
    checking.value=false;
    if(!found&&(preference==='tuanjie'||flowF))reason.value='未检测到团结构建或 WebGPU 不可用';
  });
  function showShot(name,target,frame,model=target){
    const car=dashboardCars.has(model)&&(target===model||
      canFleet&&!dashboardCars.has(target)&&/^V(?:0[1-9]|[1-5]\d|6[0-4])$/.test(target));
    const follow=name==='follow'&&car&&canFollow;
    const route=name==='route'&&car&&canRoute;
    const fleet=name==='fleet'&&canFleet;
    const top=name==='top'&&worldFleetAvailable.value;
    const locate=name==='object'&&canLocate&&/^H\d{5}$/.test(target);
    const facility=name==='object'&&canLocateFacility&&window.CSP_SITE?.items.some(o=>o.kind==='facility'&&o.id===target);
    if(!available.value||(!follow&&!route&&!fleet&&!top&&!locate&&!facility&&!Object.hasOwn(stationShots,name)))return false;
    pending=null;
    shot=name;
    followCar=follow||route?target:null;
    shotModel=followCar?model:null;
    mirrorFocus.value=locate?target:null;
    facilityFocus.value=facility?target:null;
    routeFocus.value=route?target:null;
    fleetFocus.value=fleet;
    topFocus.value=top;
    shotFrame=locate||facility||route||fleet||top?frame:null;
    engine.value=true;
    if(playerReady.value){
      performanceEvent('camera',{shot:name,target:target??null});
      const player=cinema.value.contentWindow;
      if(locate)player.stationCamera('dashboard-mirror',target,frame);
      else if(facility)player.stationCamera('dashboard-facility',target,frame);
      else if(fleet)player.stationCamera('dashboard-fleet',null,frame);
      else if(top)player.stationCamera('dashboard-top',null,frame);
      else if(route)player.stationCamera('dashboard-route',target,frame,model);
      else if(follow)player.stationCamera('dashboard-follow',target,undefined,model);
      else player.stationCamera(stationShots[name],null);
    }
    return true;
  }
  function frameMirror(frame){
    if(!mirrorFocus.value)return;
    shotFrame=frame;
    if(engine.value&&playerReady.value)cinema.value.contentWindow.stationMirrorFrame(mirrorFocus.value,frame);
  }
  function frameFacility(frame){
    if(!facilityFocus.value)return;
    shotFrame=frame;
    if(engine.value&&playerReady.value)cinema.value.contentWindow.stationFacilityFrame(facilityFocus.value,frame);
  }
  function followPose(id,pose,job){
    if(engine.value&&followCar===id&&canFollow&&!routeFocus.value)cinema.value?.contentWindow.stationFollow(id,pose,job);
  }
  function frameRoute(frame){
    if(!routeFocus.value)return;
    shotFrame=frame;
    if(engine.value&&playerReady.value)cinema.value.contentWindow.stationRouteFrame(routeFocus.value,frame);
  }
  function routePose(id,pose,job,points,index,visible){
    if(engine.value&&routeFocus.value===id&&canRoute)
      cinema.value?.contentWindow.stationRoute(id,pose,job,points,index,visible);
  }
  function frameFleet(frame){
    if(!fleetFocus.value&&!topFocus.value)return;
    shotFrame=frame;
    if(engine.value&&playerReady.value)cinema.value.contentWindow.stationFleetFrame(frame);
  }
  function fleetPoses(units,displayed,groupOf,visible=units){
    if(engine.value&&playerReady.value&&canFleet&&(fleetFocus.value||worldFleetAvailable.value))
      cinema.value?.contentWindow.stationFleet(units,displayed,groupOf,visible);
  }
  function mirrorMarkers(markers){
    if(flowF&&engine.value&&playerReady.value)cinema.value?.contentWindow.stationMirrorMarkers?.(markers);
  }
  // Keep only the latest camera request while the interactive scene starts.
  function interactive(action){
    checking.value=false;
    if((followCar||mirrorFocus.value||facilityFocus.value||fleetFocus.value||topFocus.value)&&playerReady.value)cinema.value?.contentWindow.stationCamera('normal');
    followCar=null;
    mirrorFocus.value=null;
    facilityFocus.value=null;
    routeFocus.value=null;
    fleetFocus.value=false;
    topFocus.value=false;
    engine.value=false;
    const api=bridge();
    if(api)action?.(api);
    else if(action)pending=action;
  }
  function ready(value){
    threeGpu.value=value;
    const action=pending;
    pending=null;
    return action;
  }
  watch([engine,playerReady],([active,ready])=>{
    if(ready)cinema.value?.contentWindow.stationPaused(!active);
  },{flush:'post'});
  watch(scene,()=>{threeGpu.value=null},{flush:'sync'});
  function fallback(message){
    performanceEvent('fallback',{reason:message});
    reason.value=message;
    available.value=false;
    const target=mirrorFocus.value??facilityFocus.value??followCar;
    if(engine.value)interactive(api=>api.camera(shot,target));
  }
  watch(cinema,(frame,_,cleanup)=>{
    playerReady.value=false;
    canFollow=canLocate=canRoute=canFleet=canLocateFacility=false;
    worldFleetAvailable.value=false;
    if(!frame)return;
    const timer=setTimeout(()=>fallback('团结引擎启动超时'),95000);
    function receive(e){
      if(e.origin!==location.origin||e.source!==frame.contentWindow||e.data?.type!=='tuanjie')return;
      if(e.data.event==='performance'&&flowF)readRenderSample(e.data.value);
      if(e.data.event==='fallback')fallback(e.data.value);
      if(e.data.event==='dashboard-ready'&&flowF){
        canFollow=true;
        canLocate=e.data.value?.mirrorFocus===true;
        canRoute=e.data.value?.routeView===true;
        canFleet=e.data.value?.fleetView===true;
        canLocateFacility=e.data.value?.facilityInteraction===true;
        worldFleetAvailable.value=canFleet&&e.data.value?.worldFleet===true;
      }
      if(e.data.event==='mirror-exit'&&mirrorFocus.value&&e.data.value===mirrorFocus.value){
        mirrorFocus.value=null;
        shotFrame=null;
        shot=initialShot;
      }
      if(e.data.event==='facility-exit'&&facilityFocus.value&&e.data.value===facilityFocus.value){
        facilityFocus.value=null;
        shotFrame=null;
        shot=initialShot;
      }
      if(e.data.event==='route-exit'&&routeFocus.value&&e.data.value===routeFocus.value){
        followCar=routeFocus.value=null;
        shotFrame=null;
        shot=initialShot;
      }
      if(e.data.event==='fleet-exit'&&(fleetFocus.value||topFocus.value)){
        fleetFocus.value=topFocus.value=false;
        shotFrame=null;
        shot=initialShot;
      }
      if(e.data.event==='ready'){
        clearTimeout(timer);
        playerReady.value=true;
        if(engine.value)showShot(shot,mirrorFocus.value??facilityFocus.value??followCar,shotFrame,shotModel);
      }
    }
    window.addEventListener('message',receive);
    cleanup(()=>{clearTimeout(timer);window.removeEventListener('message',receive)});
  });
  return {scene,cinema,cinemaUrl,initialShot,checking,available,engine,activeFrame,gpu,reason,bridge,ready,worldFleetAvailable,
    renderSample,downloadRenderPerformance,performanceEvent,
    showShot,followPose,mirrorFocus,frameMirror,mirrorMarkers,facilityFocus,frameFacility,routeFocus,frameRoute,routePose,fleetFocus,topFocus,frameFleet,fleetPoses,interactive};
}
