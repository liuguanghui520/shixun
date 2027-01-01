'use strict';
function workspace({renderer,live,cars,select,auth,onShadow,poll}){
  const {ref,computed,reactive,watch}=Vue;
  const D=Dispatch,site=window.CSP_SITE, mirrors=site.mirrors;

  const ids=mirrors.map((_,i)=>D.idOf(i));
  const local=!live;
  const {scene,cinema,engine,activeFrame,bridge,gpu,interactive,mirrorFocus,facilityFocus,routeFocus,fleetFocus,topFocus}=renderer;
  const roster=Patrol.roster(site);
  const assets=[...site.items.filter(o=>o.kind==='facility'),...roster];
  const key='helios-patrol-'+site.version;
  const sim=reactive(Patrol.initial(site)),storageError=ref(false);
  if(local)try{
    const saved=JSON.parse(sessionStorage.getItem(key));
    if(saved?.units?.length===roster.length&&Array.isArray(saved.orders))Object.assign(sim,saved);
  }catch{storageError.value=true}
  let scheduled=false;
  function save(){
    if(!local)return;
    try{sessionStorage.setItem(key,JSON.stringify(Vue.toRaw(sim)));storageError.value=false}catch{storageError.value=true}
  }
  function persist(){
    if(scheduled)return;
    scheduled=true;queueMicrotask(()=>{scheduled=false;save()});
  }
  window.addEventListener('pagehide',save);
  function bindPhysical(){
    if(live)for(const c of sim.units)if(Object.hasOwn(fleet,c.id))c.telemetry=true;
  }
  bindPhysical();
  const runner=Patrol.machine(sim,site,D,persist,Vue.toRaw);
  const display=live?Tablet.presentation():null,showing=ref(null);
  const focusId=ref(sim.units?.find(c=>c.manual)?.id||'V02');
  const unit=computed(()=>runner.car(focusId.value));
  const displayed=car=>showing.value?display.draw(Vue.toRaw(car)):car;
  const activeRoute=computed(()=>displayed(unit.value).route);
  if(live)watch(()=>unit.value.model,select,{immediate:true});
  const defaults=Object.keys(fleet);
  function adjacent(step){
    const index=defaults.indexOf(unit.value.model);
    return defaults[(index+step+defaults.length)%defaults.length];
  }
  const turn=ref(0);
  function switchVehicle(step){
    pick(adjacent(step));
    turn.value=step;
  }
  const manual=computed(()=>sim.units?.find(c=>c.manual));
  const keyboard=ref('');
  const gateway=bindGateway(manual,runner,auth,keyboard,onShadow);
  const outputs=reactive(new Map());
  const readers=new Map(defaults.map(id=>[id,motionReader(id)])),cloudMotion=reactive(new Map());
  function followReports(data){
    cloudMotion.clear();outputs.clear();
    if(!live||!data?.readOnly||data.control)return;
    for(const [id,read] of readers){
      const result=read(data);
      if(result.motion)cloudMotion.set(id,result.motion);
      if(result.output)outputs.set(id,result.output);
    }
  }
  const driver=computed(()=>unit.value?.manual&&!unit.value.fault&&!sim.paused&&!gateway.emergency?unit.value:null);
  let driveKeys;
  watch([activeFrame,driver],([frame,c],_,cleanup)=>{
    if(!frame||!c)return;
    driveKeys=bindDriveKeys(frame,keyboard,(move,turn,dt)=>runner.drive(c,move,turn,dt));
    cleanup(()=>{driveKeys.dispose();driveKeys=null});
  });
  const current=computed(()=>runner.current(unit.value)),queue=computed(runner.queue);
  const openOrders=computed(()=>sim.orders.filter(o=>['active','pending','help'].includes(o.status)));
  function vehicleStatus(c){
    if(showing.value?.car===c.id&&!c.manual&&!c.fault){
      if(showing.value.preview)return '路线预演 · '+Math.floor(showing.value.progress*100)+'%';
      return cloudMotion.get(c.id)?.label||'等待驱动';
    }
    if(c.manual){
      if(keyboard.value)return '键盘 · '+keyboard.value;
      if(c.fault)return '故障停车';
      if(gateway.emergency)return '急停';
      if(gateway.motion)return gateway.blocked?'接管 · 受阻':'接管 · 云端同步';
    }
    if(!c.fault&&outputs.has(c.id))return outputs.get(c.id);
    return Patrol.status(c);
  }
  const stage=computed(()=>sim.paused?'已暂停':unit.value?vehicleStatus(unit.value):'');
  const fleetQuery=ref(''),group=ref('');
  const fleetMode=computed(()=>panel.value==='fleet');
  const groups={patrol:'巡检',work:'作业',idle:'值守',yield:'避让',fault:'待援',manual:'接管'};
  const groupOf=Patrol.groupOf;
  const totals=computed(()=>{
    const values=Object.fromEntries(Object.keys(groups).map(k=>[k,0]));
    for(const c of sim.units)values[groupOf(c)]++;
    return values;
  });
  function fleetView(){
    group.value='';fleetQuery.value='';
    open('fleet');layers.car=true;layers.pin=true;
    Vue.nextTick(()=>camera('fleet'));
  }
  const matches=computed(()=>{
    let q=fleetQuery.value.trim().toUpperCase();
    if(/^V?\d{1,2}$/.test(q))q='V'+q.replace('V','').padStart(2,'0');
    const state=fleetMode.value&&group.value;
    if(!q&&!state)return sim.units;
    return sim.units.filter(c=>(!state||groupOf(c)===state)&&(!q||
      (c.id+c.name+Patrol.status(c)+c.fault+(c.manual?'手动':'')).includes(q)));
  });
  const helper=computed(()=>unit.value?.helper&&runner.car(unit.value.helper));
  const running=computed(()=>sim.units.filter(c=>!c.manual&&!c.fault&&c.phase!=='idle').length);
  const duration=seconds=>[Math.floor(seconds/3600),Math.floor(seconds/60)%60,Math.floor(seconds%60)].map(v=>String(v).padStart(2,'0')).join(':');
  function takeover(){
    const c=unit.value;
    runner.takeover(c);
    message(c.id+(c.manual?' 已接管':' 已交回自动调度'));
    sync();
  }
  function monitor(o){
    if(live&&o.vehicle)return pick(o.vehicle);
    if(o.vehicle)selected.value=focusId.value=o.vehicle;
    open('monitor');sync();camera('follow');
  }
  const panel=ref(''),view=ref(renderer.initialShot),angle=ref(''),selected=ref(''),search=ref(''),filter=ref(''),page=ref(0);
  const mirrorStates={...D.names,normal:'正常',help:'待处理'};
  const legend=ref(innerHeight>=680&&innerWidth>=760),overview=ref(innerWidth>=760),autoFocus=ref(false),showPath=ref(true);
  const motion=ref(true),motionKey='helios-switch-motion';
  try{motion.value=localStorage.getItem(motionKey)!=='off'}catch{}
  watch(motion,on=>{
    try{localStorage.setItem(motionKey,on?'on':'off')}catch{message('动效设置仅本次生效')}
    sync();
  });
  const toast=ref(''),detailId=ref(null),resetDialog=ref(null);
  const layerNames={mirror:'定日镜',facility:'厂区与设备',car:'车辆',road:'道路',pin:'名称标注'};
  const layers=reactive(Object.fromEntries(Object.keys(layerNames).map(k=>[k,true])));
  const tools={device:'设备管理',fault:'故障设置',orders:'工单中心',vehicle:'车辆管理',environment:'场区环境',monitor:'数据监控',lab:'仿真实验',diagnostics:'通信诊断',settings:'系统设置'};
  const visibleTools=computed(()=>Object.keys(tools).filter(k=>local||k!=='lab'));
  const views={panorama:'全景',all:'全站',top:'俯视',tower:'吸热塔',fleet:'车队',follow:'跟随小车',arm:'机械臂',map:'二维图'};
  const dock=ref(null),toolset=ref(null),pan=ref(false),planView=ref(false);
  const mirrorOrderId=ref(null),viewFrame=ref({x:.5,y:.5,width:1,height:1});
  watch(pan,value=>{if(value)interactive();bridge()?.panMode(value)});
  function alignDock(){
    const bar=dock.value,button=bar?.querySelector('.active');
    if(!bar)return;
    bar.classList.toggle('tracking',!!button);
    if(!button)return;
    bar.style.setProperty('--x',button.offsetLeft+'px');
    bar.style.setProperty('--width',button.offsetWidth+'px');
    if(button.offsetLeft<bar.scrollLeft||button.offsetLeft+button.offsetWidth>bar.scrollLeft+bar.clientWidth)
      button.scrollIntoView({block:'nearest',inline:'nearest'});
  }
  const observer=new ResizeObserver(alignDock);
  watch(dock,bar=>{observer.disconnect();if(bar)observer.observe(bar)});
  watch([view,()=>unit.value?.phase],alignDock,{flush:'post'});
  // Keep the scene full bleed, with the camera aimed at the unobstructed area.
  function frameScene(){
    const overlay=toolset.value;
    if(mirrorFocus.value||facilityFocus.value||routeFocus.value||fleetFocus.value||topFocus.value){
      const below=fleetFocus.value&&overlay&&getComputedStyle(overlay).getPropertyValue('--overlay').trim()==='bottom';
      const box=overlay?.getBoundingClientRect();
      const right=Math.max(innerWidth*.34,(below?innerWidth:box?.left??innerWidth)-8);
      const header=document.querySelector('header');
      const top=Math.min(innerHeight*.3,header?.getBoundingClientRect().bottom??0);
      const bottomLimit=below?box.top-8:dock.value?.getBoundingClientRect().top??innerHeight;
      const bottom=Math.max(top+innerHeight*.25,bottomLimit);
      const frame={x:right/innerWidth/2,y:(top+bottom)/innerHeight/2,
        width:right/innerWidth,height:(bottom-top)/innerHeight};
      viewFrame.value=frame;
      if(mirrorFocus.value)renderer.frameMirror(frame);
      else if(facilityFocus.value)renderer.frameFacility(frame);
      else if(routeFocus.value)renderer.frameRoute(frame);
      else renderer.frameFleet(frame);
      return;
    }
    const api=bridge();
    if(!api?.setFrame||!overlay)return;
    const side=getComputedStyle(overlay).getPropertyValue('--overlay').trim();
    if(!side)return api.setFrame(null);
    const {left,top}=overlay.getBoundingClientRect();
    const header=document.querySelector('header').offsetHeight;
    api.setFrame(side==='right'
      ? {width:left,height:innerHeight,top:0}
      : {width:innerWidth,height:Math.max(1,top-header),top:header});
  }
  watch([panel,gpu,mirrorFocus,facilityFocus,routeFocus,fleetFocus,topFocus],frameScene,{flush:'post'});
  const toolsSize=new ResizeObserver(()=>{
    if(mirrorFocus.value||facilityFocus.value||routeFocus.value||fleetFocus.value||topFocus.value)frameScene();
  });
  watch(toolset,el=>{toolsSize.disconnect();if(el)toolsSize.observe(el)});
  window.addEventListener('resize',frameScene);
  let timer;
  // Vue keeps outgoing nodes mounted during leave. Exclude them from input and validation.
  function retire(el){
    el.inert=true;
    if(el.tagName==='FIELDSET')el.disabled=true;
  }
  function message(text){toast.value=text;clearTimeout(timer);timer=setTimeout(()=>toast.value='',3000)}
  function open(name){
    if(name==='vehicle'&&panel.value!=='vehicle')fleetQuery.value='';
    if(fleetMode.value&&name!=='fleet'&&view.value==='fleet'&&!fleetFocus.value)view.value='top';
    panel.value=name;
    if(name==='fault'&&!selected.value.startsWith('H'))selected.value='H00000';
    if(name==='device'&&selected.value)search.value='';
    if(name&&innerWidth<900)legend.value=false;
  }
  function camera(name,id,orderId=null){
    if(name==='fleet'&&!fleetMode.value)return fleetView();
    if(fleetMode.value&&name!=='fleet'&&name!=='map')open('');
    const kind=objectOf(id)?.kind;
    if(name==='route'&&kind==='car'){
      focusId.value=id;
      sync();
    }
    const target=name==='object'?id:id||focusId.value;
    const model=name==='follow'||name==='route'?runner.car(target)?.model:undefined;
    if(!pan.value&&Object.values(layers).every(Boolean)&&renderer.showShot(name,target,viewFrame.value,model)){
      view.value=name;planView.value=false;angle.value='';
      sync();
      if(name==='object'){
        selected.value=id;
        mirrorOrderId.value=orderId;
        if(innerWidth<900)open('');
        frameScene();
      }
      return;
    }
    if(gpu.value===''&&name!=='object'&&name!=='map'&&name!=='fleet'&&name!=='all'&&name!=='route'&&name!=='follow'){message('三维渲染不可用，当前使用二维图');return}
    if(name==='arm'&&unit.value.model==='V07'){focusId.value='V02';selected.value='V02';sync()}
    if(name==='fleet'&&gpu.value==='')name='map';
    if(kind)layers[kind]=true;
    if(name==='follow'||name==='route'){layers.car=true;layers.road=true}
    if(name==='arm')layers.car=true;
    interactive(api=>api.camera(name,id));
    if(innerWidth<900&&!['vehicle','fleet'].includes(panel.value))open('');
  }
  function objectOf(id){
    if(!id)return;
    if(!/^H\d{5}$/.test(id)){
      const asset=assets.find(x=>x.id===id);
      return asset?.kind==='car'?{...asset,...runner.car(id).pose}:asset;
    }
    const data=mirrors[+id.slice(1)];
    if(data){
      const [x,y,ring,sector]=data;
      return {id,x,y,ring,sector,kind:'mirror',name:ring?'定日镜':'试验镜位'};
    }
  }
  function pick(id,move=true){
    turn.value=0;
    const obj=objectOf(id);
    if(!obj)return;
    selected.value=id;
    if(obj.kind==='car'){
      focusId.value=id;
      fleetQuery.value='';
      sync();
      camera('follow',id);
      Vue.nextTick(()=>{const body=document.querySelector('.drawer .body:not([inert])');if(body)body.scrollTop=0});
      open('vehicle');
    }else {
      open('device');
      if(move)camera('object',id);
    }
  }
  const device=computed(()=>objectOf(selected.value));
  const records=computed(()=>sim.orders.filter(o=>o.device===selected.value).reverse());
  const byDevice=computed(()=>{
    const map=new Map();
    for(const o of sim.orders){
      if(o.status==='skipped')continue;
      const status=o.status==='active'&&runner.car(o.vehicle)?.phase!=='travel'?'repair':o.status==='done'?'done':o.status==='help'?'help':o.type;
      const priority={repair:5,help:4,done:1}[status]|| (o.status==='active'?3:2);
      if(!map.has(o.device)||map.get(o.device).priority<=priority)map.set(o.device,{status,priority,order:o});
    }
    return map;
  });
  const counts=computed(()=>{
    const totals={all:ids.length,normal:ids.length-byDevice.value.size};
    for(const {status} of byDevice.value.values())totals[status]=(totals[status]||0)+1;
    totals.fault=byDevice.value.size-(totals.done||0);
    return totals;
  });
  const results=computed(()=>{
    let q=search.value.trim().toUpperCase();
    if(/^H?\d{1,5}$/.test(q))q=D.idOf(+q.replace('H',''));
    const match=ids.filter(id=>(!filter.value||(byDevice.value.get(id)?.status||'normal')===filter.value)&&(!q||id.includes(q)||q==='定日镜'||(id==='H00000'&&'试验镜位'.includes(q))));
    if(q&&!filter.value)for(const o of assets)if([o.name,o.id,o.asset,fleet[o.id],site.vehicleIds[o.id]].some(n=>n?.toUpperCase().includes(q)))match.unshift(o.id);
    return match;
  });
  watch([search,filter],()=>page.value=0);
  const pages=computed(()=>Math.max(1,Math.ceil(results.value.length/12)));
  watch(pages,n=>page.value=Math.min(page.value,n-1));
  function byStatus(k,keepSearch=false){
    filter.value=k;
    if(!keepSearch)search.value='';
    page.value=0;
    selected.value='';
    open('device');
  }
  const fault=reactive({types:['heat'],priority:4,temperature:65,threshold:60,target:35,offset:8,parts:[],note:'',fail:false});
  const orderFilter=reactive({query:'',status:'',type:'',priority:''});
  const orders=computed(()=>{
    const f=orderFilter;
    return [...sim.orders].reverse().filter(o=>(!f.status||f.status===o.status)&&(!f.type||o.type===f.type)&&(!f.priority||+f.priority===o.priority)&&
      (o.device+' #'+o.id).includes(f.query.trim().toUpperCase()));
  });
  const detail=computed(()=>sim.orders.find(o=>o.id===detailId.value));
  function order(id){
    Object.assign(orderFilter,{query:'',status:'',type:'',priority:''});
    detailId.value=id;open('orders');
  }
  function submitFault(){
    const id=selected.value;
    if(device.value?.kind!=='mirror')return;
    if(fault.types.includes('heat')&&!(fault.temperature>fault.threshold&&fault.threshold>fault.target))return message('当前温度应高于阈值，目标温度应低于阈值');
    if(fault.types.includes('angle')&&Math.abs(fault.offset)<.5)return message('角度偏差的绝对值至少为 0.5°');
    if(fault.types.includes('part')&&!fault.parts.length)return message('请选择损坏的零件');
    let n=0;
    for(const type of fault.types)for(const part of type==='part'?fault.parts:[null]){
      const {priority,temperature,threshold,target,offset,note,fail}=fault;
      if(runner.add(id,{type,part,priority,temperature,threshold,target,offset,note,fail}))n++;
    }
    if(!n)return message('相同故障已有未结工单');
    runner.dispatch();order(sim.next-n);message('已生成 '+n+' 张本地工单');
  }
  const lab=reactive({count:6,manual:1,seed:''});
  function generate(){
    if(!local)return;
    const available=ids.filter(id=>!byDevice.value.has(id));
    if(available.length<lab.count)return message('可用镜位不足');
    let seed=Number(lab.seed===''?Date.now():lab.seed)>>>0;
    const random=()=>((seed=(1664525*seed+1013904223)>>>0)/4294967296);
    for(let i=0;i<lab.count;i++){
      const type=['heat','part','angle','part','other','part'][i%6];
      const id=available.splice(Math.floor(random()*available.length),1)[0];
      runner.add(id,{type,part:type==='part'?(i%6+1)/2:null,priority:1+Math.floor(random()*4),temperature:70,threshold:60,target:35,offset:8,note:'通信间歇中断',fail:i<lab.manual});
    }
    runner.dispatch();filter.value='';order(null);camera('all');message('已生成 '+lab.count+' 张实验工单');
  }
  const environment=reactive({...sim.env});
  function applyEnv(){Object.assign(sim.env,environment);runner.log('更新环境参数');message('已应用仿真环境')}
  function reset(){
    if(!local)return;
    Object.assign(sim,Patrol.initial(site));bindPhysical();runner.boot();focusId.value='V02';fleetQuery.value='';sync();Object.assign(environment,sim.env);
    filter.value='';selected.value='';detailId.value=null;open('');save();camera('panorama');resetDialog.value.close();message('本地仿真已复位');
  }
  // Derive live overlays only from validated, fresh, explicitly mapped readings.
  const liveRows=computed(()=>cars.value.flatMap(c=>fields(c).filter(r=>r.value!=null).map(r=>({...r,car:c.id,preview:c.preview}))));
  const weather=live?StationWeather.connect():null;
  const envReadings=computed(()=>StationWeather.readings(liveRows.value,weather?.sample));
  const envValues=computed(()=>local?[sim.env.temperature,sim.env.humidity,sim.env.light]:envReadings.value.map(r=>r.value));
  const estimated=computed(()=>live&&envReadings.value.some(r=>r.estimated));
  function boundMirror(group,raw){
    if(typeof raw!=='string'&&!Number.isSafeInteger(raw))return;
    const map=mirrorBindings[group];
    const id=Object.hasOwn(map,raw)?map[raw]:raw;
    if(typeof id==='string'&&/^H\d{5}$/.test(id)&&objectOf(id))return id;
  }
  const canFault=computed(()=>{
    const rows=liveRows.value.filter(r=>r.car==='V02'&&r.service==='RepairCar');
    const read=k=>rows.find(r=>r.key===k)?.value;
    if(read('CAN故障有效')!==1)return;
    const raw=read('CAN故障设备编号');
    return {raw,device:boundMirror('fault',raw),type:read('CAN故障类型'),priority:read('CAN故障优先级'),part:read('CAN故障部件编号')};
  });
  const inspection=computed(()=>boundMirror('inspection',liveRows.value.find(r=>r.car==='V07'&&r.key==='巡检镜位')?.value));
  const mirrorInfo=computed(()=>{
    const id=mirrorFocus.value;
    if(!id)return null;
    const record=byDevice.value.get(id);
    const order=sim.orders.find(o=>o.id===mirrorOrderId.value&&o.device===id)??record?.order;
    const text=order?[D.issue(order),D.statuses[order.status]].filter(Boolean).join(' · '):
      canFault.value?.device===id?'CAN 故障':inspection.value===id?'上报巡检镜位':'正常';
    const car=order?.vehicle&&runner.car(order.vehicle);
    return {id,text,vehicle:car?.id,hasRoute:car&&displayed(car).route.length>=2};
  });
  const mapped=computed(()=>[...new Set([canFault.value?.device,inspection.value].filter(Boolean))]);
  const markers=computed(()=>{
    const cloud=mapped.value.map(id=>({id,color:id===canFault.value?.device?'#e94e45':'#0aafb7'}));
    return cloud.concat([...byDevice.value].filter(([id,v])=>!mapped.value.includes(id)&&(filter.value?filter.value===v.status:v.status!=='done'))
      .map(([id,v])=>({id,color:D.colors[v.status]})));
  });
  const angleOrders=computed(()=>openOrders.value.filter(o=>o.type==='angle'));
  const visibleIds=computed(()=>new Set(matches.value.map(c=>c.id)));
  function sync(){
    const b=bridge();
    if(!b){
      if(engine.value)renderer.fleetPoses(sim.units,displayed,groupOf,fleetMode.value?matches.value:sim.units);
      if(engine.value&&(view.value==='follow'||view.value==='route')){
        const car=unit.value;
        const shown=displayed(car),job=local?dashboardJob(car,current.value):undefined;
        if(view.value==='route')renderer.routePose(car.id,shown.pose,job,Vue.toRaw(shown.route),shown.index,showPath.value);
        else renderer.followPose(car.id,shown.pose,job);
      }
      return;
    }
    const raw=Vue.toRaw(sim.units),units=showing.value?raw.map(car=>display.draw(car)):raw;
    const c=units.find(car=>car.id===focusId.value);
    b.update({selectedCar:panel.value==='vehicle'||panel.value==='monitor',fleetMode:fleetMode.value,visibleIds:fleetMode.value?visibleIds.value:null,units,orders:Vue.toRaw(sim.orders),focusId:focusId.value,
      tracking:!!c?.route.length,motion:motion.value,
      path:c?Vue.toRaw(c.route):[],progress:c?.index,showPath:showPath.value,
      angles:new Map(angleOrders.value.map(a=>[+a.device.slice(1),a.offset*(1-D.progress(sim,a)*(a.fail ? .4 : 1))])),
      markers:markers.value,light:!live?sim.env.light:envValues.value[2]==='—'?680:Math.min(1500,Math.max(0,+envValues.value[2]))});
  }
  const readMonitor=()=>Tablet.monitor(cars.value,liveRows.value,envReadings.value,
    weather?.selected?.name||'自定义气象点',canFault.value,inspection.value,weather?.sample);
  function onDisplay(data,changed){
    const was=showing.value;
    showing.value=data||null;
    if(changed&&!runner.car(data.car).manual&&!runner.car(data.car).fault){
      focusId.value=data.car;
      showPath.value=true;
      sync();camera('route');
      message(data.car+(data.preview?' · 路线预演':' · 实车联动'));
    }else if(was||data)sync();
  }
  Vue.onMounted(()=>Tablet.publish(site,sim,runner,sync,backgroundStep,live?readMonitor:null,display,onDisplay));
  watch([panel,group,fleetQuery,fleetMode,gpu,renderer.worldFleetAvailable],sync);
  watch([markers,showPath,()=>envValues.value[2],angleOrders,focusId],sync);
  watch([markers,gpu],([items])=>renderer.mirrorMarkers(items));
  function syncLayers(){for(const [k,v] of Object.entries(layers))bridge()?.layer(k,v)}
  watch(layers,()=>{interactive();syncLayers()});
  watch(()=>sim.speed,persist);
  window.addEventListener('message',e=>{
    if(e.origin!==location.origin||e.source!==activeFrame.value?.contentWindow||e.data?.type!=='station')return;
    const {event,value}=e.data;
    if(event==='escape')return open('');
    if(engine.value){
      const kind=event==='mirror-picked'?'mirror':event==='facility-picked'?'facility':null;
      if(kind&&typeof value==='string'&&layers[kind]&&objectOf(value)?.kind===kind)pick(value,false);
      if(fleetFocus.value&&event==='selected'&&typeof value==='string'&&
        (fleetMode.value?visibleIds.value.has(value):roster.some(c=>c.id===value)))pick(value);
      return;
    }
    if(event==='ready'){
      const pending=renderer.ready(value);
      bridge().panMode(pan.value);syncLayers();sync();frameScene();
      pending?.(bridge());
    }
    if(event==='plan')planView.value=value;
    if(event==='angle')angle.value=value;
    if(event==='selected'){
      if(value)pick(value,false);
      else{
        selected.value='';
        if(panel.value==='fault')open('');
      }
    }
    if(event==='view')view.value=value;
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!resetDialog.value?.open)open('')});
  let last=0,frameId;
  const advancing=computed(()=>!sim.paused&&(!!keyboard.value||!!gateway.motion||cloudMotion.size>0||sim.working||sim.units.some(c=>c.phase!=='idle')));
  function advance(now,background){
    const dt=Math.max(0,Math.min(background?1.2:.25,(now-last)/1000));
    last=now;
    if(activeFrame.value&&advancing.value&&dt>0){
      const before=unit.value.phase;
      if(!background){
        driveKeys?.step();
        gateway.step(dt);
      }
      for(const [id,m] of cloudMotion){
        const c=runner.car(id);
        if(Date.now()>=m.until)cloudMotion.delete(id);
        else if(!c.manual)runner.follow(c,m.speed,m.turn,Math.min(.25,dt),display?.pathFor(c));
      }
      const began=!background&&engine.value?performance.now():null;
      runner.tick(dt);
      if(began!==null){
        const ms=performance.now()-began;
        if(ms>=16)renderer.performanceEvent('simulation',{ms:Math.round(ms*10)/10,speed:sim.speed});
      }
      if(background)return;
      sync();
      if(!fleetMode.value&&before==='travel'&&unit.value.phase==='repair'&&autoFocus.value&&
        view.value!=='map'&&view.value!=='arm'&&!mirrorFocus.value&&!facilityFocus.value&&!routeFocus.value&&!fleetFocus.value&&!topFocus.value)camera('follow');
    }
  }
  let nextRead=0;
  function backgroundStep(){
    if(!document.hidden)return;
    const now=performance.now();
    if(live&&now>=nextRead){nextRead=now+500;poll()}
    advance(now,true);
  }
  function frame(now){
    if(document.hidden)return;
    advance(now,false);
    if(advancing.value)frameId=requestAnimationFrame(frame);
  }
  function schedule(){
    cancelAnimationFrame(frameId);
    last=performance.now();
    if(!document.hidden&&advancing.value)frameId=requestAnimationFrame(frame);
  }
  // Both paths share one clock. The timer also covers standalone mode without a LAN listener.
  setInterval(()=>{if(document.hidden&&performance.now()-last>=450)backgroundStep()},500);
  document.addEventListener('visibilitychange',()=>{
    renderer.performanceEvent(document.hidden?'hidden':'visible');
    schedule();
    if(!document.hidden)sync();
  });
  watch(advancing,on=>{
    schedule();
    if(!on)sync();
  },{immediate:true});
  watch([()=>gateway?.last,keyboard],sync);
  const modeUrl=computed(()=>{const url=new URL(location.href);if(local)url.searchParams.set('live','1');else url.searchParams.delete('live');return url.href});
  return {followReports,motion,retire,adjacent,turn,switchVehicle,detailId,weather,envReadings,estimated,mirrorStates,vehicleStatus,
    toolset,mirrorInfo,viewFrame,routeFocus,activeRoute,fleetFocus,renderSample:renderer.renderSample,downloadRenderPerformance:renderer.downloadRenderPerformance,
    fleetMode,fleetView,group,groups,groupOf,totals,helper,pan,planView,Patrol,gateway,manual,unit,focusId,fleetQuery,matches,running,duration,takeover,monitor,dock,local,engine,scene,cinema,cinemaUrl:renderer.cinemaUrl,checking:renderer.checking,available:renderer.available,renderReason:renderer.reason,interactive,D,fleet,assets,mirrors,sim,storageError,runner,current,queue,openOrders,stage,panel,view,angle,gpu,selected,search,filter,page,pages,legend,overview,autoFocus,showPath,toast,resetDialog,layerNames,layers,tools,visibleTools,views,bridge,open,camera,pick,objectOf,device,records,byDevice,counts,results,byStatus,fault,orderFilter,orders,detail,order,submitFault,lab,generate,environment,applyEnv,reset,envValues,canFault,inspection,mapped,modeUrl};
}
