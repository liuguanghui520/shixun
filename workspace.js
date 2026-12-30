'use strict';
function workspace({scene,live,engine,cars,select,active}){
  const {ref,computed,reactive,watch}=Vue;
  const D=Dispatch,site=window.CSP_SITE, mirrors=site.mirrors;
  const assets=site.items.filter(o=>['car','facility'].includes(o.kind));
  const ids=mirrors.map((_,i)=>D.idOf(i));
  const local=!live&&!engine;
  const key='helios-'+site.version;
  const sim=reactive(D.initial()),storageError=ref(false);
  if(local)try{
    const saved=JSON.parse(sessionStorage.getItem(key));
    if(saved&&Array.isArray(saved.orders))Object.assign(sim,saved);
  }catch{storageError.value=true}
  let scheduled=false;
  function save(){
    if(!local)return;
    try{sessionStorage.setItem(key,JSON.stringify(sim));storageError.value=false}catch{storageError.value=true}
  }
  function persist(){
    if(scheduled)return;
    scheduled=true;queueMicrotask(()=>{scheduled=false;save()});
  }
  window.addEventListener('pagehide',save);
  const runner=D.machine(sim,site,persist),current=computed(runner.current),queue=computed(runner.queue);
  const openOrders=computed(()=>sim.orders.filter(o=>['active','pending','help'].includes(o.status)));
  const stage=computed(()=>sim.paused?'已暂停':sim.phase==='idle'&&sim.working?'等待新工单':D.stages[sim.phase]);
  const panel=ref(''),view=ref('panorama'),angle=ref(''),gpu=ref(null),selected=ref(''),search=ref(''),filter=ref(''),page=ref(0);
  const legend=ref(innerHeight>=680&&innerWidth>=760),overview=ref(innerWidth>=760),autoFocus=ref(true),showPath=ref(true);
  const toast=ref(''),detailId=ref(null),resetDialog=ref(null);
  const layerNames={mirror:'定日镜',facility:'厂区与设备',car:'车辆',road:'道路',pin:'名称标注'};
  const layers=reactive(Object.fromEntries(Object.keys(layerNames).map(k=>[k,true])));
  const tools={device:'设备管理',fault:'故障设置',orders:'工单中心',vehicle:'车辆管理',environment:'场区环境',monitor:'数据监控',lab:'仿真实验',diagnostics:'通信诊断',settings:'系统设置'};
  const visibleTools=computed(()=>Object.keys(tools).filter(k=>local||['device','vehicle','diagnostics','settings'].includes(k)||live&&['environment','monitor'].includes(k)));
  const views={panorama:'全景',all:'全站',top:'俯视',tower:'吸热塔',fleet:'车队',follow:'跟随小车',arm:'机械臂',map:'二维图'};
  const dock=ref(null);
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
  watch([view,()=>sim.phase],alignDock,{flush:'post'});
  const bridge=()=>scene.value?.contentWindow?.CSPBusiness;
  let timer;
  function message(text){toast.value=text;clearTimeout(timer);timer=setTimeout(()=>toast.value='',3000)}
  function open(name){
    panel.value=name;
    if(name==='fault'&&!selected.value.startsWith('H'))selected.value='H00000';
    if(name==='device'&&selected.value)search.value='';
    if(name&&innerWidth<900)legend.value=false;
  }
  function camera(name,id){
    if(engine)return;
    if(gpu.value===''&&name!=='object'&&name!=='map'&&name!=='all'&&name!=='route'&&name!=='follow'){message('三维渲染不可用，当前使用二维图');return}
    if(!bridge())return message('正在装配场景，请稍后再试');
    if(id){const kind=objectOf(id)?.kind;if(kind)layers[kind]=true}
    if(name==='follow'||name==='route'){layers.car=true;layers.road=true}
    if(name==='arm')layers.car=true;
    bridge().camera(name,id);
    if(innerWidth<900)open('');
  }
  function objectOf(id){
    if(!id)return;
    if(!/^H\d{5}$/.test(id))return assets.find(x=>x.id===id);
    const data=mirrors[+id.slice(1)];
    if(data){
      const [x,y,ring,sector]=data;
      return {id,x,y,ring,sector,kind:'mirror',name:ring?'定日镜':'试验镜位'};
    }
  }
  function pick(id,move=true){
    const obj=objectOf(id);
    if(!obj)return;
    selected.value=id;
    if(obj.kind==='car'){
      select(id,move);
      open('vehicle');
    }else {
      open('device');
      if(move)camera('object',id);
    }
  }
  const device=computed(()=>objectOf(selected.value));
  const vehicle=computed(()=>objectOf(active.value.id));
  const records=computed(()=>sim.orders.filter(o=>o.device===selected.value).reverse());
  const byDevice=computed(()=>{
    const map=new Map();
    for(const o of sim.orders){
      if(o.status==='skipped')continue;
      const status=o.status==='active'&&sim.phase!=='travel'?'repair':o.status==='done'?'done':o.status==='help'?'help':o.type;
      const priority={repair:5,help:4,done:1}[status]|| (o.status==='active'?3:2);
      if(!map.has(o.device)||map.get(o.device).priority<=priority)map.set(o.device,{status,priority});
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
  function byStatus(k){filter.value=k;search.value='';selected.value='';open('device')}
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
    if(!local||device.value?.kind!=='mirror')return;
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
    Object.assign(sim,D.initial());Object.assign(environment,sim.env);
    filter.value='';selected.value='';detailId.value=null;open('');save();camera('panorama');resetDialog.value.close();message('本地仿真已复位');
  }
  // Derive live overlays only from validated, fresh, explicitly mapped readings.
  const liveRows=computed(()=>cars.value.flatMap(c=>fields(c).filter(r=>r.value!=null).map(r=>({...r,car:c.id}))));
  const envValues=computed(()=>local?[sim.env.temperature,sim.env.humidity,sim.env.light]:
    [['环境温度 ℃'],['环境湿度','湿度 %'],['辐照度 W/m²','光照辐照度 W/m²']].map(keys=>liveRows.value.find(r=>keys.includes(r.key)&&r.number)?.value??'—'));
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
  const mapped=computed(()=>[...new Set([canFault.value?.device,inspection.value].filter(Boolean))]);
  const markers=computed(()=>local?[...byDevice.value].filter(([,v])=>!filter.value||filter.value===v.status)
    .map(([id,v])=>({id,color:D.colors[v.status]})):mapped.value.map(id=>({id,color:id===canFault.value?.device?'#e94e45':'#0aafb7'})));
  const angleOrders=computed(()=>openOrders.value.filter(o=>o.type==='angle'));
  function sync(){
    const b=bridge();if(!b)return;
    const o=current.value;
    b.update({pose:local?{...sim.pose}:null,tracking:local&&sim.phase!=='idle',target:o?.device,
      arm:sim.phase==='repair'?sim.ratio:0,path:sim.route,progress:sim.index,showPath:showPath.value,
      angles:new Map(angleOrders.value.map(a=>[+a.device.slice(1),a.offset*(1-D.progress(sim,a)*(a.fail ? .4 : 1))])),
      markers:markers.value,light:local?sim.env.light:envValues.value[2]==='—'?680:Math.min(1500,Math.max(0,+envValues.value[2]))});
  }
  watch([markers,showPath,()=>sim.env.light,()=>sim.phase,angleOrders],sync);
  function syncLayers(){for(const [k,v] of Object.entries(layers))bridge()?.layer(k,v)}
  watch(layers,syncLayers);
  watch(()=>sim.speed,persist);
  window.addEventListener('message',e=>{
    if(e.origin!==location.origin||e.source!==scene.value?.contentWindow||e.data?.type!=='station')return;
    const {event,value}=e.data;
    if(event==='ready'){gpu.value=value;syncLayers();sync()}
    if(event==='angle')angle.value=value;
    if(event==='selected'){
      if(value)pick(value,false);
      else{selected.value='';if(['device','fault'].includes(panel.value))open('')}
    }
    if(event==='escape')open('');
    if(event==='view')view.value=value;
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!resetDialog.value?.open)open('')});
  let last=0,frameId;
  function frame(now){
    const dt=Math.min(.2,(now-last)/1000);
    last=now;
    if(gpu.value!==null&&!sim.paused&&sim.phase!=='idle'){
      const before=sim.phase;runner.tick(dt);sync();
      if(before==='travel'&&sim.phase==='repair'&&autoFocus.value&&view.value!=='map'&&view.value!=='arm')camera('follow');
    }
    if(sim.phase!=='idle'&&!sim.paused)frameId=requestAnimationFrame(frame);
  }
  watch(()=>local&&!sim.paused&&sim.phase!=='idle',on=>{
    cancelAnimationFrame(frameId);
    if(on){last=performance.now();frameId=requestAnimationFrame(frame)}
  },{immediate:true});
  const modeUrl=computed(()=>{const url=new URL(location.href);url.searchParams.delete('engine');if(local)url.searchParams.set('live','1');else url.searchParams.delete('live');return url.href});
  return {dock,local,engine,D,fleet,assets,mirrors,sim,storageError,runner,current,queue,openOrders,stage,panel,view,angle,gpu,selected,search,filter,page,pages,legend,overview,autoFocus,showPath,toast,resetDialog,layerNames,layers,tools,visibleTools,views,bridge,open,camera,pick,objectOf,device,vehicle,records,byDevice,counts,results,byStatus,fault,orderFilter,orders,detail,order,submitFault,lab,generate,environment,applyEnv,reset,envValues,canFault,inspection,mapped,modeUrl};
}
