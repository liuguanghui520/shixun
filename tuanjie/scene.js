'use strict';
// The player represents local geometry only. Telemetry and command receipts stay in the outer Vue app.
(() => {
  if(window===parent){
    location.replace('../'+location.search);
    return;
  }
  const notify=(event,value)=>parent.postMessage({type:'tuanjie',event,value},location.origin);
  const $ = id => document.getElementById(id);
  const canvas = $('station-gpu');
  const fleet=fleetOverlay($('fleet-tags'),id=>parent.postMessage({type:'station',event:'selected',value:id},location.origin));
  const cars = Object.freeze({V02:'CAR_002', V07:'CAR_003', V10:'CAR_001'});
  const rosterId=/^V(?:0[1-9]|[1-5]\d|6[0-4])$/;
  const flowF = new URLSearchParams(location.search).get('build') === 'flow-f';
  const base = flowF ? './flow-f/' : './0a907e23a13d93d4/';
  const playerFile=name=>base+name+(flowF?'?v=flow-fleet-models1':'');
  const budget = flowF ? flowFrameBudget() : null;
  const times = [...document.querySelectorAll('[data-phase]')];
  let instance, ready = false, attached = false, closed = false, shown = false;
  let vehicle = 'V02', seq = 0, view = 'tower', phase = 1, activeVehicle = '';
  let observer, resizeTimer, startupTimer, controlFrame;
  let lastPose, pendingPose, poseTimer, nextPose = 0;
  let dashboardReady = false, dashboardFollowing = false, mirrorReady = false, mirrorId = null, mirrorFrame;
  let facilityInteraction=false, facilityId=null, facilityFrame;
  let routeReady = false, dashboardRouting = false, routeFrame, routePath, routeDistances;
  let fleetReady=false, dashboardFleet=false, fleetFrame, dashboardVehicle=null;
  let worldFleet=false,dashboardTop=false,fleetSnapshot,fleetTimer,fleetSample=0,lastFleetSnapshot;
  let mirrorInteraction=false, mirrorMarkers, sentMarkers, lastMarkerData, pickPointer;
  let tierFactor = 1, slow = 0;
  let frameHidden = false, paused = false;
  let cameraId='tower', lastLighting, skipMetricWindow=false, slowBridge;
  function progress(value, text) {
    if (closed || shown) return;
    const p = Math.max($('bar').value, Math.min(100,Math.floor(value)));
    $('bar').value = p;
    $('step').textContent = text;
    $('percent').textContent = p+'%';
  }
  function send(method, value) {
    if (closed || !attached) return;
    sendEncoded(method,JSON.stringify(value));
  }
  function sendEncoded(method, json){
    if(closed||!attached)return;
    const began=flowF&&performance.now();
    try { instance.SendMessage('CarBridge', method, json); }
    catch { lightweight('场景通信失败'); }
    if(flowF){
      const ms=performance.now()-began;
      if(ms>=16&&(!slowBridge||ms>slowBridge.ms))slowBridge={method,ms};
    }
  }
  function closePlayer() {
    if (closed) return;
    closed = true;
    fleet.hide();
    clearTimeout(startupTimer);
    clearTimeout(resizeTimer);
    clearTimeout(poseTimer);
    clearTimeout(fleetTimer);
    cancelAnimationFrame(controlFrame);
    observer?.disconnect();
    try { Promise.resolve(instance?.Quit?.()).catch(()=>{}); } catch {}
  }
  function lightweight(reason) {
    if (closed) return;
    closePlayer();
    notify('fallback',reason);
  }
  $('skip').onclick = $('lite').onclick = () => lightweight('已选择轻量场景');
  addEventListener('pagehide', closePlayer, {once:true});

  function size(force=false) {
    if (closed || !canvas.clientWidth || !canvas.clientHeight) return;
    const w=canvas.clientWidth, h=canvas.clientHeight, tier=+$('tier').value;
    // One pixel ceiling per tier prevents camera changes from reallocating the render targets.
    const limit=(flowF?[0,1800000,2400000,3300000]:[0,1800000,3300000,6200000])[tier];
    const ratio=(flowF?[0,1,1.15,1.35]:[0,1.15,1.6,2])[tier];
    const scale = (budget?.scale??tierFactor) * Math.min(ratio,Math.sqrt(limit/(w*h)),4096/w,4096/h);
    const width=Math.max(1,Math.round(w*scale)),height=Math.max(1,Math.round(h*scale));
    if (!force && width===canvas.width && height===canvas.height) return;
    instance?.Module?.setCanvasSize?.(width,height,false);
    if (canvas.width!==width) canvas.width=width;
    if (canvas.height!==height) canvas.height=height;
  }
  function scheduleSize() {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(()=>size(),100);
  }
  function resetResolution() {
    tierFactor=1;
    slow=0;
    budget?.reset();
    scheduleSize();
  }
  function lighting() {
    $('power').disabled = phase === 2;
    for (const btn of times) btn.setAttribute('aria-pressed',String(+btn.dataset.phase===phase));
    const value=JSON.stringify({phase,power:+$('power').value,facilities:$('facilities').checked});
    if(value===lastLighting)return;
    sendEncoded('SetHelios',value);
    if(attached&&!closed)lastLighting=value;
  }
  function quality() {
    const strength=+$('reflectionStrength').value;
    send('ApplyQuality',{
      tier:+$('tier').value,reflections:strength>0,reflectionStrength:strength,
      shadows:$('shadows').checked,bloom:$('bloom').checked,ao:$('ao').checked,
      exposure:+$('exposure').value,lightAngle:0,coating:true,aa:true,
      hdrEnv:true,microDetail:true,contactBlur:true,dynamics:true
    });
  }
  function updateCamera() {
    $('more').value=view;
    if (!attached || closed) return;
    if (activeVehicle!==vehicle) {
      const enterField=!activeVehicle||!flowF;
      // Exit a previous inspection bay before changing the rig.
      if (activeVehicle) send('SetStation',{view:'normal',guide:false});
      activeVehicle=vehicle;
      send('ApplyState',{vehicleId:cars[vehicle],seq:++seq,speed:0,battery:0,temperature:0,
        headlight:true,leftDoor:false,rightDoor:false,engine:true,view:'orbit',
        night:false,online:false,source:'local'});
      send('SetRS',{vehicleId:cars[vehicle],wing:false,steer:0,camera:'normal',rearLeft:false,
        rearRight:false,tail:false,brush:false,arm:0,pan:0,tilt:0});
      if(enterField)send('SetField',{field:true,tour:false,aerial:false,dashboardSurvey:flowF});
      lastLighting=null;
    }
    send('SetStation',{view,guide:false});
    // Display the six-axis rig at rest in a close-up, without simulating a real repair.
    if (view==='repair') {
      send('SetRepair',{op:'seek',time:6.3});
      send('SetRepair',{op:'camera',camera:'bed'});
    }
    lighting();
  }
  function setMirrorFrame(id,frame={x:.5,y:.5,width:1,height:1}) {
    if(!id||id!==mirrorId||closed)return;
    const {x,y,width,height}=frame;
    if(mirrorFrame?.x===x&&mirrorFrame.y===y&&mirrorFrame.width===width&&mirrorFrame.height===height)return;
    mirrorFrame={x,y,width,height};
    send('SetDashboardMirror',{enabled:true,mirror:Number(id.slice(1)),...mirrorFrame});
  }
  function setFacilityFrame(id,frame={x:.5,y:.5,width:1,height:1}){
    if(!id||id!==facilityId||closed)return;
    const {x,y,width,height}=frame;
    if(facilityFrame?.x===x&&facilityFrame.y===y&&facilityFrame.width===width&&facilityFrame.height===height)return;
    facilityFrame={x,y,width,height};
    send('SetDashboardFacility',{enabled:true,id,frame:facilityFrame});
  }
  function setRouteFrame(id,frame={x:.5,y:.5,width:1,height:1}) {
    if(!dashboardRouting||id!==dashboardVehicle||closed)return;
    const {x,y,width,height}=frame;
    if(routeFrame?.x===x&&routeFrame.y===y&&routeFrame.width===width&&routeFrame.height===height)return;
    routeFrame={x,y,width,height};
    send('SetDashboardRoute',{enabled:true,vehicleId:cars[vehicle],frame:routeFrame});
  }
  function setFleetFrame(frame={x:.5,y:.5,width:1,height:1}){
    if(!dashboardFleet||closed)return;
    const {x,y,width,height}=frame;
    if(fleetFrame?.x===x&&fleetFrame.y===y&&fleetFrame.width===width&&fleetFrame.height===height)return;
    fleetFrame={x,y,width,height};
    send('SetDashboardFleet',{enabled:true,frame:fleetFrame});
  }
  function select(id, target, frame, model=target) {
    const wasInteractive=!!(dashboardFollowing||mirrorId||facilityId||dashboardFleet);
    const car=Object.hasOwn(cars,model)&&(model===target||
      fleetReady&&!Object.hasOwn(cars,target)&&rosterId.test(target));
    const route=id==='dashboard-route'&&routeReady&&car;
    const follow=route||id==='dashboard-follow'&&dashboardReady&&car;
    const locate=id==='dashboard-mirror'&&mirrorReady&&/^H\d{5}$/.test(target);
    const facility=id==='dashboard-facility'&&facilityInteraction&&/^[A-Z]\d{2}$/.test(target);
    const top=id==='dashboard-top'&&worldFleet;
    const overview=top||id==='dashboard-fleet'&&fleetReady;
    cameraId=id;
    if(wasInteractive!==!!(follow||locate||facility||overview))budget?.settle();
    const changingCar=target!==dashboardVehicle||model!==vehicle;
    if(dashboardFleet&&!overview){
      dashboardFleet=false;
      dashboardTop=false;
      fleetFrame=null;
      fleet.hide();
      send('SetDashboardFleet',{enabled:false});
    }
    if(dashboardRouting&&(!route||changingCar)){
      dashboardRouting=false;
      routeFrame=routePath=routeDistances=null;
      send('SetDashboardRoute',{enabled:false});
    }
    if (dashboardFollowing&&(!follow||changingCar)) {
      send('SetDashboardPose',{enabled:false});
      dashboardFollowing=false;
      dashboardVehicle=null;
      clearTimeout(poseTimer);
      poseTimer=lastPose=pendingPose=null;
      delete canvas.dataset.followPosition;
    }
    if(mirrorId&&!locate){
      send('SetDashboardMirror',{enabled:false});
      mirrorId=mirrorFrame=null;
    }
    if(facilityId&&!facility){
      send('SetDashboardFacility',{enabled:false});
      facilityId=facilityFrame=null;
    }
    if(overview){
      view='normal';
      updateCamera();
      if(top!==dashboardTop)fleetFrame=null;
      dashboardFleet=true;
      dashboardTop=top;
      if(top)fleet.hide();
      else fleet.show();
      setFleetFrame(frame);
      return;
    }
    if(locate){
      if(mirrorId!==target)mirrorFrame=null;
      mirrorId=target;
      view='normal';
      updateCamera();
      setMirrorFrame(target,frame);
      return;
    }
    if(facility){
      if(facilityId!==target)facilityFrame=null;
      facilityId=target;
      view='normal';
      updateCamera();
      setFacilityFrame(target,frame);
      return;
    }
    if (follow) {
      dashboardVehicle=target;
      vehicle=model;
      view='normal';
      updateCamera();
      if(!dashboardFollowing){
        dashboardFollowing=true;
        nextPose=0;
      }
      if(route){
        dashboardRouting=true;
        setRouteFrame(target,frame);
      }
      return;
    }
    if (id==='repair') vehicle='V02';
    if (id==='work') vehicle='V10';
    view=id;
    updateCamera();
  }
  function panel(open) {
    $('panel').hidden=!open;
  }
  function updatePause() {
    const value=frameHidden||document.hidden;
    if(paused===value||!shown||closed)return;
    const runtime=instance.Module;
    if(!runtime?.pauseMainLoop||!runtime.resumeMainLoop)return;
    if(value)runtime.pauseMainLoop();
    else {
      skipMetricWindow=true;
      runtime.resumeMainLoop();
    }
    paused=value;
    budget?.settle();
  }
  window.stationPaused=value=>{
    frameHidden=value;
    if(value)pickPointer=null;
    updatePause();
    if(!value){queueFleetSnapshot();schedulePose();}
  };
  document.addEventListener('visibilitychange',()=>{pickPointer=null;updatePause();queueFleetSnapshot();schedulePose();});
  window.stationCamera=(id,target,frame,model)=>{pickPointer=null;panel(false);select(id,target,frame,model)};
  window.stationMirrorFrame=setMirrorFrame;
  window.stationFacilityFrame=setFacilityFrame;
  window.stationRouteFrame=setRouteFrame;
  window.stationFleetFrame=setFleetFrame;
  function sendFleetSnapshot(){
    fleetTimer=null;
    if(closed||frameHidden||document.hidden||!fleetSnapshot)return;
    const {units,displayed}=fleetSnapshot;
    fleetSnapshot=null;
    fleetSample=performance.now()+100;
    const poses=[];
    for(const car of units){
      const model=cars[car.model??car.id],pose=displayed(car)?.pose;
      if(!model||!rosterId.test(car.id)||!pose||![pose.x,pose.y,pose.deg].every(Number.isFinite))continue;
      poses.push({unit:Number(car.id.slice(1)),model:Number(model.slice(-1)),x:Math.round(pose.x*100)/100,
        z:Math.round(pose.y*100)/100,yaw:Math.round(pose.deg%360*10)/10});
    }
    const data=JSON.stringify({poses});
    if(data===lastFleetSnapshot)return;
    lastFleetSnapshot=data;
    sendEncoded('SetDashboardFleetSnapshot',data);
  }
  function queueFleetSnapshot(){
    if(!worldFleet||!attached||frameHidden||document.hidden||closed||!fleetSnapshot||fleetTimer)return;
    const delay=fleetSample-performance.now();
    if(delay>0)fleetTimer=setTimeout(sendFleetSnapshot,delay);
    else sendFleetSnapshot();
  }
  window.stationFleet=(units,displayed,groupOf,visible=units)=>{
    fleet.update(visible,displayed,groupOf);
    if(!worldFleet)return;
    fleetSnapshot={units,displayed};
    queueFleetSnapshot();
  };
  function sendMirrorMarkers(){
    if(!mirrorInteraction||!attached||closed||!mirrorMarkers||mirrorMarkers===sentMarkers)return;
    sentMarkers=mirrorMarkers;
    const items=mirrorMarkers.filter(({id,color})=>/^H\d{5}$/.test(id)&&/^#[0-9a-f]{6}$/i.test(color))
      .map(({id,color})=>({mirror:Number(id.slice(1)),rgb:parseInt(color.slice(1),16)}));
    const data=JSON.stringify({items});
    if(data===lastMarkerData)return;
    lastMarkerData=data;
    sendEncoded('SetDashboardMirrorMarkers',data);
  }
  window.stationMirrorMarkers=markers=>{
    mirrorMarkers=markers;
    sendMirrorMarkers();
  };
  function sendLatestPose() {
    poseTimer=null;
    if(!pendingPose||!dashboardFollowing||closed||frameHidden||document.hidden)return;
    lastPose=pendingPose;
    pendingPose=null;
    nextPose=performance.now()+40;
    send('SetDashboardPose',{enabled:true,...lastPose});
  }
  function schedulePose(immediate=false){
    if(!pendingPose||!dashboardFollowing||closed||frameHidden||document.hidden)return;
    if(immediate){clearTimeout(poseTimer);sendLatestPose();return;}
    if(poseTimer)return;
    const delay=nextPose-performance.now();
    if(delay>0)poseTimer=setTimeout(sendLatestPose,delay);
    else sendLatestPose();
  }
  function queuePose(id,pose,job,route,immediate=false){
    if(closed||!dashboardFollowing||id!==dashboardVehicle||!pose||!Number.isFinite(pose.x)||
      !Number.isFinite(pose.y)||!Number.isFinite(pose.deg))return;
    const yaw=pose.deg%360;
    const latest=pendingPose||lastPose;
    const previousJob=latest?.job;
    if(latest?.x===pose.x&&latest.z===pose.y&&latest.yaw===yaw&&previousJob?.mirror===job?.mirror&&
      previousJob?.phase===job?.phase&&previousJob?.height===job?.height&&previousJob?.progress===job?.progress&&
      latest.routeProgress===route?.routeProgress&&latest.showRoute===route?.showRoute)return;
    pendingPose={vehicleId:cars[vehicle],x:pose.x,z:pose.y,yaw,job,...route,...worldFleet&&{unit:Number(id.slice(1))}};
    // Drop a pending action immediately when the order leaves its service phase.
    schedulePose(immediate||previousJob&&!job);
  }
  window.stationFollow=(id,pose,job)=>{
    if(!dashboardRouting)queuePose(id,pose,job);
  };
  function travelled(pose,index){
    const count=routeDistances.length;
    if(!count||!Number.isInteger(index)||index<1)return 0;
    if(index>=count)return routeDistances[count-1];
    const a=routePath[index-1],b=routePath[index];
    const length=routeDistances[index]-routeDistances[index-1];
    // The simulation cursor identifies the active segment even on a crossing.
    const along=length>0?((pose.x-a.x)*(b.x-a.x)+(pose.y-a.y)*(b.y-a.y))/length:0;
    return routeDistances[index-1]+Math.max(0,Math.min(length,along));
  }
  window.stationRoute=(id,pose,job,points,index,visible)=>{
    if(closed||!dashboardRouting||id!==dashboardVehicle||!pose||!Number.isFinite(pose.x)||!Number.isFinite(pose.y)||
      !Array.isArray(points))return;
    const changed=points!==routePath;
    if(changed){
      routePath=points;
      routeDistances=new Float64Array(points.length);
      for(let i=1;i<points.length;i++)
        routeDistances[i]=routeDistances[i-1]+Math.hypot(points[i].x-points[i-1].x,points[i].y-points[i-1].y);
      send('SetDashboardRoute',{enabled:true,vehicleId:cars[vehicle],points:points.map(({x,y})=>({x,y})),frame:routeFrame});
    }
    queuePose(id,pose,job,{routeProgress:travelled(pose,index),showRoute:!!visible},changed);
  };
  window.stationLighting=()=>panel(true);
  $('close').onclick=()=>panel(false);
  addEventListener('keydown',e=>{
    if(e.key==='Escape'){
      if($('panel').hidden)parent.postMessage({type:'station',event:'escape'},location.origin);
      panel(false);
    }
  });
  function canPick(){return mirrorInteraction&&shown&&!closed&&!frameHidden&&!document.hidden;}
  function moved(e){return Math.hypot(e.clientX-pickPointer.x,e.clientY-pickPointer.y)>5;}
  canvas.addEventListener('pointerdown',e=>{
    panel(false);
    pickPointer=canPick()&&e.button===0&&e.isPrimary
      ? {id:e.pointerId,x:e.clientX,y:e.clientY} : null;
  });
  canvas.addEventListener('pointermove',e=>{
    if(pickPointer?.id===e.pointerId&&moved(e))pickPointer=null;
  });
  canvas.addEventListener('pointerup',e=>{
    if(pickPointer?.id!==e.pointerId)return;
    const pick=canPick()&&!moved(e);
    pickPointer=null;
    if(!pick)return;
    const rect=canvas.getBoundingClientRect();
    const x=(e.clientX-rect.left)/rect.width,y=(e.clientY-rect.top)/rect.height;
    if(x>=0&&x<=1&&y>=0&&y<=1)send(facilityInteraction?'PickDashboardObject':'PickDashboardMirror',{x,y});
  });
  for(const type of ['pointercancel','lostpointercapture','wheel'])
    canvas.addEventListener(type,()=>{pickPointer=null;});
  for(const btn of times) btn.onclick=()=>{phase=+btn.dataset.phase;lighting();};
  $('more').onchange=e=>{
    pickPointer=null;
    const previousMirror=mirrorId;
    const previousFacility=facilityId;
    const previousRoute=dashboardRouting?dashboardVehicle:null;
    const previousFleet=dashboardFleet;
    select(e.target.value);
    if(previousMirror)notify('mirror-exit',previousMirror);
    if(previousFacility)notify('facility-exit',previousFacility);
    if(previousRoute)notify('route-exit',previousRoute);
    if(previousFleet)notify('fleet-exit');
  };
  $('panel').oninput=e=>{
    if(e.target.id==='tier')resetResolution();
    cancelAnimationFrame(controlFrame);
    controlFrame=requestAnimationFrame(()=>{quality();lighting();});
  };
  $('reset').onclick=()=>{
    for(const el of $('panel').querySelectorAll('input')) {
      if(el.type==='checkbox') el.checked=el.defaultChecked;
      else el.value=el.defaultValue;
    }
    $('tier').value='3';resetResolution();quality();lighting();
  };

  function listen(type,receive) {
    window.addEventListener(type,e=>{
      if (!closed && e.detail?.canvasId===canvas.id) receive(e.detail);
    });
  }
  function reveal(optics) {
    if(!attached || shown || !optics || optics.phase!==phase || closed) return;
    progress(100,'就绪');shown=true;
    clearTimeout(startupTimer);
    $('loading').hidden=true;
    notify('ready');
    canvas.dataset.renderer='tuanjie-webgpu';
    updatePause();
  }
  function connect() {
    if(!ready || !instance || attached || closed) return;
    try {
      attached=true;size(true);quality();updateCamera();
      progress(98,'正在生成镜场光影');
    } catch { lightweight('场景通信失败'); }
  }
  listen('car-ready',d=>{
    if(String(d.api).toLowerCase()!=='webgpu') return lightweight('引擎未启用 WebGPU');
    ready=true;connect();
  });
  listen('car-device-lost',()=>lightweight('图形设备中断'));
  listen('car-dashboard-ready',detail=>{
    dashboardReady=true;
    mirrorReady=detail.mirrorFocus===true;
    routeReady=detail.routeView===true;
    fleetReady=detail.fleetView===true;
    worldFleet=flowF&&fleetReady&&detail.worldFleet===true;
    mirrorInteraction=flowF&&detail.mirrorInteraction===true;
    facilityInteraction=mirrorInteraction&&detail.facilityInteraction===true;
    if(mirrorInteraction)canvas.setAttribute('aria-label',facilityInteraction
      ? '团结引擎光热电站。单击查看定日镜或厂区设备，拖动旋转，滚轮缩放。'
      : '团结引擎光热电站。单击查看镜位，拖动旋转，滚轮缩放。');
    sendMirrorMarkers();
    notify('dashboard-ready',{mirrorFocus:mirrorReady,routeView:routeReady,fleetView:fleetReady,facilityInteraction,worldFleet});
  });
  listen('car-dashboard-mirror-picked',({mirror})=>{
    if(canPick()&&Number.isInteger(mirror)&&mirror>=0&&mirror<100000)
      parent.postMessage({type:'station',event:'mirror-picked',value:'H'+String(mirror).padStart(5,'0')},location.origin);
  });
  listen('car-dashboard-facility-picked',({id})=>{
    if(canPick()&&facilityInteraction&&typeof id==='string'&&/^[A-Z]\d{2}$/.test(id))
      parent.postMessage({type:'station',event:'facility-picked',value:id},location.origin);
  });
  listen('car-dashboard-fleet',detail=>fleet.project(detail));
  listen('car-helios',d=>{
    canvas.dataset.phase=String(d.phase);reveal(d);
  });
  listen('car-applied',d=>{canvas.dataset.vehicle=d.vehicleId;});
  listen('car-field',d=>{
    if(dashboardFollowing&&Number.isFinite(d.x)&&Number.isFinite(d.z))
      canvas.dataset.followPosition=`${d.x.toFixed(2)},${d.z.toFixed(2)}`;
  });
  listen('car-metrics',d=>{
    if(!shown||paused||frameHidden||document.hidden||!Number.isFinite(d.fps)||d.fps<=0)return;
    if(skipMetricWindow){skipMetricWindow=false;return;}
    if(budget){
      let maxMs=0;
      for(const ms of d.frameTimesMs||[])if(Number.isFinite(ms))maxMs=Math.max(maxMs,ms);
      notify('performance',{camera:cameraId,phase:lastPose?.job?.phase||'',fps:d.fps,
        p95Ms:d.frameP95,maxMs,slowFrames:d.slowFrames,width:d.bufferWidth,height:d.bufferHeight,
        scale:budget.scale,drawCalls:d.drawCalls,slowBridge});
      slowBridge=null;
      if(budget.update(d.fps,dashboardFollowing||mirrorId||facilityId||dashboardFleet?'drive':'overview'))scheduleSize();
      return;
    }
    slow=d.fps<22?slow+1:0;
    if(slow>=4&&tierFactor>.6){
      slow=0;tierFactor=Math.max(.6,tierFactor-.15);scheduleSize();
    }
  });
  async function boot() {
    if (!window.isSecureContext || !navigator.gpu?.requestAdapter)
      return lightweight('WebGPU 不可用');
    startupTimer=setTimeout(()=>lightweight('启动超时'),90000);
    try {
      const adapter=await navigator.gpu.requestAdapter();
      if (closed) return;
      if (!adapter) return lightweight('显卡不可用');
      progress(3,'正在加载团结引擎');
      await new Promise((resolve,reject)=>{
        const script=document.createElement('script');
        script.onload=resolve;script.onerror=reject;script.src=playerFile('webgpu.loader.js');
        document.head.append(script);
      });
      if (closed) return;
      size();
      observer=new ResizeObserver(scheduleSize);observer.observe(canvas);
      const player=await window.createTuanjieInstance(canvas,{
        dataUrl:playerFile('webgpu.data'),frameworkUrl:playerFile('webgpu.framework.js'),codeUrl:playerFile('webgpu.wasm'),
        streamingAssetsUrl:base+'StreamingAssets',companyName:'CarTwin',productName:'Car',productVersion:'1.0',
        matchWebGLToCanvasSize:false,
        showBanner(message,kind) {
          if(kind==='error') lightweight('引擎初始化失败');
        }
      },v=>progress(3+v*93,v>.88?'正在装配光热电站':'正在加载三维资源'));
      if(closed) { await player.Quit?.();return; }
      instance=player;connect();
    } catch {
      lightweight('团结引擎资源加载失败');
    }
  }
  boot();
})();
