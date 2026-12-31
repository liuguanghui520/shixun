'use strict';
const fleet = { V02: '维修车', V07: '巡检车', V10: '清洗车' };
const preferred = {
  V02: ['设备温度 ℃', '环境温度 ℃', '环境湿度', '风扇输出', '角度 °', 'CAN 在线', '运动标志'],
  V07: ['风速 m/s', '镜面温度 ℃', '电量 %', '车速 km/h', '温度 ℃', '驱动占空比 %'],
  V10: ['座舱温度 ℃', '水位 %', '设备进度 %', '水压 MPa', '清洁剂 %']
};
const labels = { fresh: '近期上报', stale: '上报超时', offline: '设备离线', waiting: '等待中', error: '连接异常', unconfigured: '未绑定' };
const parts = stamp => new Date(stamp + 28800000).toISOString();
const format = (stamp, full=false) => !stamp ? '—' : parts(stamp).slice(full?5:11,19).replace('T',' ');
const numericValue = value => (typeof value === 'number' || typeof value === 'string' && /^[-+]?\d+(\.\d+)?$/.test(value)) && Number.isFinite(+value);
const keyOf = (cid, service, key) => JSON.stringify([cid,service,key]);
// A board report may contain a simulated control input alongside live ambient readings.
// Apply the same availability rules to detail cells, vehicle cards, and every graph sample.
function boardTemperature(f) {
  if (f['温度来源码']===1) return '模拟源';
  if (f['温度来源码']===2) return '外部 CAN';
  if (f['温度来源码']!==0 || f['温度有效标志']==null || f['环境有效标志']==null) return '有效性未知';
  if (f['温度有效标志']!==1 || f['环境有效标志']!==1 || !numericValue(f['设备温度 ℃'])) return '无有效读数';
  return '';
}
function unavailable(key,f) {
  if (key==='模拟温度') return '未实测';
  if (key==='模拟输入温度 ℃' && f['模拟温度有效']!==1) return '无有效输入';
  if (key==='CAN 输入温度 ℃' && f['CAN温度有效']!==1) return '无有效输入';
  if (['设备温度 ℃','风扇输出','冷却状态'].includes(key) && boardTemperature(f)) return '未实测';
  if (['环境温度 ℃','环境湿度','湿度 %'].includes(key) && f['环境有效标志']!==1) return '未实测';
  if (key==='CAN温度') return f['CAN温度有效']===1?'外部输入':'未实测';
  if (['CAN温度设备编号','CAN温度序号'].includes(key) && f['CAN温度有效']!==1) return '无有效输入';
  if (['CAN故障设备编号','CAN故障类型','CAN故障优先级','CAN故障部件编号'].includes(key) && f['CAN故障有效']!==1) return '无有效输入';
  if (['角度 °','调整方向'].includes(key) && ![1,2].includes(f['角度状态码'])) return '未实测';
  return '';
}
const fields = car => car.services.flatMap(s => Object.entries(s.fields).map(([key,raw]) => {
  const [label,unit=''] = key.split(/ (?=(?:m\/s|km\/h|℃|°|%|‰|lx|W\/m²|MPa|rpm|nit|面|L)$)/);
  const repair=car.id==='V02' && s.id==='RepairCar' && !car.preview;
  const demoFlag=car.preview && {'设备温度 ℃':'温度有效标志','环境温度 ℃':'环境有效标志','环境湿度':'环境有效标志','CAN温度':'CAN温度有效','模拟温度':'模拟温度有效'}[key];
  const hidden=s.stale || (car.viewStatus || car.status)!=='fresh' ? '—'
    : repair ? unavailable(key,s.fields) : demoFlag && s.fields[demoFlag]===0 ? '无效' : '';
  const value=hidden?null:raw;
  const status=repair && ['温度来源码','温度有效标志','模拟温度有效','环境有效标志','CAN温度有效'].includes(key);
  let display=hidden || (value==='' || value==null?'—':value);
  if (!hidden && status && key==='温度来源码') display=({0:'实板',1:'模拟',2:'外部 CAN'})[value] || '未知';
  if (!hidden && status && key!=='温度来源码') display=({0:'无效',1:'有效'})[value] || '未知';
  return {key, label, unit:hidden?'':unit || (['风扇输出','环境湿度','左轮PWM','右轮PWM'].includes(key)?'%':''), token:keyOf(car.id,s.id,key), service:s.id, at:s.at,
    display, value, stale:s.stale, number:!status && numericValue(value)};
}));
function vehicleReadings(id,rows,following=false) {
  const get = key => rows.find(r=>r.key===key && r.value!=null && r.value!=='');
  const flag = (key,label,off,on) => {
    const row=get(key);
    if(row && [0,1].includes(+row.value)) return {label,display:+row.value?on:off};
  };
  let items;
  if(id==='V02') {
    const rx=get('CAN 有效接收')?.value;
    const inactive=get('CAN 已初始化')?.value===0?'未初始化':rx===0?'未收帧':rx>0?'已超时':'未确认';
    const source=get('温度来源码');
    const input=source?.value===2?get('CAN 输入温度 ℃'):source?.value===1?get('模拟输入温度 ℃'):null;
    items=[get('设备温度 ℃') || input || get('环境温度 ℃') || {label:'设备温度',display:'未实测'},
      flag('CAN 在线','CAN 接收',inactive,'在线'),get('环境湿度') || get('风扇输出'),
      source && {label:'温度来源',display:source.display},get('剩余任务'),flag('车辆已启用','车辆状态','未启用','已启用')];
  } else if(id==='V07') {
    items=following?[flag('运动标志','运动状态','静止','行驶中'),get('驱动占空比 %'),get('控制模式')]:
      [get('巡检状态'),get('风速 m/s') || get('控制模式'),flag('巡检灯','巡检灯','关','开'),
      get('驱动占空比 %'),get('巡检圈次')];
  } else {
    items=[get('座舱温度 ℃'),get('座舱湿度 %'),get('水位 %'),get('清洁剂 %'),get('水压 MPa')];
  }
  return items.filter(Boolean).slice(0,3);
}
function prepareCars(data,preview){
  return data.cars.filter(c=>c&&Object.hasOwn(fleet,c.id)).map(c=>{
    const services=(Array.isArray(c.services)?c.services:[]).filter(s=>s&&Number.isFinite(s.at)&&s.at>0&&s.at<=data.now&&s.fields)
      .map(s=>({...s,stale:s.stale || data.now-s.at>6000}));
    const car={...c,services,preview};
    if(car.status==='error' && car.cloudError?.body?.error_code==='IOTDA.000004'){
      car.message='访问令牌无效';
    }
    if(car.id!=='V02' || preview || car.status!=='fresh') return car;
    const repair=services.find(s=>s.id==='RepairCar');
    if(!repair) return car;
    const link=data.source==='can'?data.canLink:null;
    if(link && link.receiver!=='fresh') {
      car.status=link.receiver==='error'?'error':'stale';
      car.message=link.receiver==='error'?'CAN 接收异常':'CAN 反馈已过期';
      return car;
    }
    const state=link ? (link.online?'CAN 双向在线':link.sent?'等待主板回应':'检查待命状态')
      : data.source==='can'?'本地 CAN 只听':'云端影子 · '+Object.keys(repair.fields).length+' 项';
    const reason=boardTemperature(repair.fields);
    car.message=state+' · '+(reason?'设备温度未实测（'+reason+'）':'实板测温有效');
    return car;
  });
}
const commandLabels = {
  sending:'正在下发', accepted:'主板已受理', confirmed:'新影子已核对',
  rejected:'指令被拒绝', unknown:'结果未知', unverified:'未核实回报'
};
function commandReceipt(latest,now,offline) {
  if(!latest) return {phase:'idle', status:offline?'更新中断':'等待指令', label:'', note:'', time:''};
  const phase=Object.hasOwn(commandLabels,latest.phase)?latest.phase:'unknown';
  const at=latest.at, updated=latest.updatedAt ?? at;
  const valid=Number.isSafeInteger(at) && at>0 && Number.isSafeInteger(updated)
    && updated>=at && updated<=now+2000 && updated<8640000000000000-28800000;
  const elapsed=valid ? now-updated : Infinity;
  // Keep the last receipt visible during a disconnect without claiming current delivery.
  const historical=offline || !valid || elapsed>=60000;
  const pending=(phase==='sending' || phase==='accepted') && (offline || elapsed>=30000);
  const label=typeof latest.label==='string' && latest.label.trim() ? latest.label : latest.name==='SetTempSource'?'切到实板测温':'指令详情未知';
  const note=typeof latest.message==='string'?latest.message:'';
  return {
    phase:offline || !valid?'idle':pending?'unknown':phase,
    status:offline?'更新中断':!valid?'时间异常':pending?'待核实':commandLabels[phase],
    label, note:offline || pending ? '上次状态 · '+commandLabels[phase] : note,
    time:valid ? format(updated,parts(now).slice(0,10)!==parts(updated).slice(0,10)) : '—',
    title:valid ? '发起 '+format(at,true)+' · 更新 '+format(updated,true)+'（北京时间）' : '',
    historical
  };
}
function contextOf(id,rows,preview) {
  if(preview) return '模拟数据';
  const value = key => rows.find(r=>r.key===key)?.value;
  if (+value('急停标志')===1) return '急停触发';
  if (id==='V02' && rows.some(r=>r.service==='RepairCar')) {
    const reading=rows.find(r=>r.key==='设备温度 ℃');
    if (reading?.number && value('温度来源码')===0) return '实板测温';
    if (!reading?.number) return '设备温度未实测';
  }
  if (id==='V07' && value('巡检镜位')) return '镜位 · '+value('巡检镜位');
  if (id==='V10' && value('水泵')!=null) return '水泵 · '+value('水泵');
  if (value('运动标志')!=null) return +value('运动标志')?'行驶中':'静止';
  return rows.length ? rows.length+' 项字段' : '—';
}
function graph(data,now) {
  const pts=data.filter(p=>p.at>=now-120000 && p.at<=now);
  const end=Math.max(now,pts[pts.length-1]?.at||0),start=end-120000;
  const low=pts.length?Math.min(...pts.map(p=>p.value)):0,high=pts.length?Math.max(...pts.map(p=>p.value)):0;
  const mid=(low+high)/2, swing=Math.max((high-low)*.6, .5);
  const points=pts.map((p,i)=>({...p,x:5+510*(p.at-start)/120000,y:74-(p.value-mid)*68/swing,last:i===pts.length-1}));
  const segments=[];
  for(let i=0;i<points.length;i++) {
    const p=points[i];
    if(!i || p.at-points[i-1].at>6000) segments.push({at:p.at,first:p.x,line:'M'+p.x+' '+p.y});
    else segments[segments.length-1].line+=' L'+p.x+' '+p.y;
    const s=segments[segments.length-1];
    s.fill=s.line+' L'+p.x+' 142 L'+s.first+' 142 Z';
  }
  const compact = n => pts.length?+n.toFixed(4):'—';
  return {start,end,low:compact(low),high:compact(high),top:compact(mid+swing),mid:compact(mid),bottom:compact(mid-swing),points,segments};
}
const {createApp,ref,computed}=Vue;
createApp({
  setup() {
    const options = new URLSearchParams(location.search);
    const live = options.get('live') === '1';
    const engine=options.get('engine')==='tuanjie';
    // Only the separate engine view uses fixed vehicle positions.
    const sceneUrl = engine ? './tuanjie/index.html' : './scene/index.html?dashboard=1&fleet=1&v=motion1';
    const scene=ref(null);
    function focusScene(id) {
      if(engine)scene.value?.contentWindow?.postMessage({type:'focusVehicle',id},location.origin);
      else screen.camera('object',id);
    }
    function onSceneLoad() { if(engine&&chosen.value) focusScene(chosen.value) }
    const testDevice=ref(false),source=ref(''),ready=ref(false),state=ref([]),error=ref(''),needCode=ref(false),code=ref(''),paired=ref(false),busy=ref(false);
    const tick=ref(Date.now()),query=ref(''),chosen=ref(''),choice=ref(''),history=ref(new Map());
    const control=ref(null);
    const jog=ref(null), trail=ref([]);
    let jogFastUntil=0, jogSequence=null, previewing=false;
    function haltPreview(){
      if(previewing)scene.value?.contentWindow?.postMessage({type:'jog02',speed:0},location.origin);
      previewing=false;
    }
    function resetJog(){
      haltPreview();jog.value=null;trail.value=[];jogSequence=null;jogFastUntil=0;
    }
    function updateJog(data) {
      const ctrl=control.value, m=ctrl?.motion;
      const car=data.cars.find(c=>c.id==='V02'),svc=car?.services?.find(s=>s.id==='RepairCar'),f=svc?.fields||{};
      if(!m||data.testDevice!==false||!Number.isSafeInteger(m.seq)||m.seq<0||
        ![m.x,m.y,m.heading,m.at].every(Number.isFinite)||Math.abs(m.x)>5000||Math.abs(m.y)>5000||
        !['','前进','后退','左转','右转'].includes(m.direction)) {resetJog();return}
      if(car.status!=='fresh'||svc?.stale!==false||!Number.isFinite(svc.at)||data.now-svc.at>6000||data.now<svc.at){
        haltPreview();jog.value=null;return;
      }
      if(ctrl.busy||f['行驶授权状态']===1)jogFastUntil=Date.now()+2400;
      if(jogSequence!==null&&m.seq<jogSequence)resetJog();
      const changed=jogSequence!==null&&m.seq>jogSequence;
      const moving=!!(m.seq&&data.now>=m.at&&data.now-m.at<500&&f['运动标志']===1&&f['行驶授权状态']===1&&
        f['左轮PWM']===m.left&&f['右轮PWM']===m.right&&f['急停标志']===0);
      if(jogSequence!==m.seq){
        trail.value=[...trail.value.slice(-18),{x:m.x,y:m.y}];
        jogSequence=m.seq;
      }
      if(engine&&changed&&moving&&m.left===16&&m.right===16&&(chosen.value||'V02')==='V02'){
        scene.value?.contentWindow?.postMessage({type:'jog02',speed:9,ms:Math.min(420,500-(data.now-m.at))},location.origin);
        previewing=true;
      }
      if(!moving)haltPreview();
      const points=trail.value;
      const minX=Math.min(...points.map(p=>p.x)),maxX=Math.max(...points.map(p=>p.x));
      const minY=Math.min(...points.map(p=>p.y)),maxY=Math.max(...points.map(p=>p.y));
      const scale=Math.min(15,128/Math.max(1,maxX-minX),62/Math.max(1,maxY-minY));
      const xy=p=>[84+(p.x-(maxX+minX)/2)*scale,46-(p.y-(maxY+minY)/2)*scale];
      const [u,v]=xy(m);
      jog.value={...m,u,v,moving,path:points.map(p=>xy(p).join(',')).join(' '),px:+m.x.toFixed(2),py:+m.y.toFixed(2)};
    }
    const receipt=computed(()=>control.value && commandReceipt(control.value.latest,tick.value,!!error.value||cars.value[0].viewStatus!=='fresh'));
    let offset=0,secret='',epoch=0,abort,boardSession=false;
    const sourceText=computed(()=>source.value==='can'?(testDevice.value?'本地 CAN · 测试设备':'本地 CAN · 未接云'):source.value==='demo'?'模拟数据':source.value==='cloud'?(testDevice.value?'华为云 · 测试设备模拟数据':'华为云 IoTDA'):live?'等待数据':'静态浏览');
    const clockText=computed(()=>format(tick.value)),dateText=computed(()=>parts(tick.value).slice(0,10));
    const cars=computed(()=>Object.entries(fleet).map(([id,name])=>{
      const obj=state.value.find(c=>c.id===id) || {services:[],status:'waiting'};
      const services=obj.services.map(s=>({...s, stale:s.stale||tick.value<s.at||tick.value-s.at>6000}));
      const hasCleaning=id==='V10' && services.some(s=>s.id==='CleanVehicle');
      const out={...obj,id,name,services};
      let status=obj.status;
      if (error.value) status='error';
      else if (status==='fresh' && !services.length) status='waiting';
      else if (status==='fresh' && services.some(s=>s.stale && !(hasCleaning && s.id==='SmartCockpit'))) status='stale';
      const connection=source.value==='cloud' && !obj.preview && obj.deviceStatus;
      if(status==='stale' && connection==='OFFLINE') status='offline';
      out.viewStatus=status;
      out.message=error.value || obj.message || labels[status];
      if(status==='offline') out.message='华为云显示设备离线，请检查车端网关供电和网络连接';
      if(status==='stale') out.message=connection==='ONLINE'?'设备在线，超过 6 秒未收到新上报':'上报超时，等待新数据';
      out.at=Math.max(0,...services.map(s=>s.at));
      const rows=fields(out);
      out.main=preferred[id].map(k=>rows.find(r=>r.key===k && r.number)).find(Boolean)||rows.find(r=>r.number);
      out.context=status==='fresh'?contextOf(id,rows,obj.preview):labels[status];
      return out;
    }));
    const fresh=computed(()=>cars.value.filter(c=>c.viewStatus==='fresh').length);
    const configured=computed(()=>cars.value.filter(c=>c.status!=='unconfigured'));
    const connectionText=computed(()=>{
      if(error.value || !ready.value) return error.value || '连接中';
      const bound=configured.value;
      if(source.value==='cloud' && bound.length){
        if(bound.every(c=>c.status==='waiting')) return '正在读取云端数据';
        if(bound.some(c=>c.viewStatus==='error')) return bound.find(c=>c.viewStatus==='error').message;
        if(bound.every(c=>c.viewStatus==='offline')) return '全部设备离线';
        if(bound.every(c=>['stale','offline'].includes(c.viewStatus))) return '上报超时';
      }
      return '网关已连接';
    });
    const active=computed(()=>cars.value.find(c=>c.id===chosen.value)||cars.value.find(c=>c.viewStatus==='fresh')||cars.value[0]);
    const entries=computed(()=>fields(active.value));
    const readings=computed(()=>active.value.viewStatus==='fresh'?vehicleReadings(active.value.id,entries.value,
      screen.gateway?.sharing&&screen.unit.value?.manual):[]);
    const numeric=computed(()=>entries.value.filter(r=>r.number).map(r=>({...r,duplicate:entries.value.filter(e=>e.key===r.key).length>1})));
    const metric=computed(()=>numeric.value.find(r=>r.token===choice.value)||numeric.value.find(r=>r.token===active.value.main?.token)||numeric.value[0]);
    const chart=computed(()=>graph(history.value.get(metric.value?.token)||[],tick.value));
    const filtered=computed(()=>entries.value.filter(r=>(r.key+' '+r.service).toLowerCase().includes(query.value.toLowerCase())));
    const blocks=computed(()=>active.value.services.map(s=>({...s,items:filtered.value.filter(e=>e.service===s.id)})).filter(s=>s.items.length));
    Vue.watch(()=>cars.value[0].viewStatus,status=>{if(status!=='fresh')resetJog()});
    function select(id,move=true){chosen.value=id;choice.value='';query.value='';if(move)focusScene(id)}
    function clear(){resetJog();control.value=null;state.value=[];history.value.clear();source.value='';ready.value=false;offset=0;tick.value=Date.now()}
    function receive(data) {
      if(!['demo','cloud','can'].includes(data.source)||!Number.isFinite(data.now)||!Array.isArray(data.cars)) throw Error();
      // Offline launchers remain usable in a new page, but never replace an active board session.
      const preview=data.source==='demo' || !!data.testDevice;
      if(boardSession && preview){
        clear();error.value='实板连接中断，已忽略模拟数据';return;
      }
      if(!preview) boardSession=true;
      if(data.source!==source.value || testDevice.value!==!!data.testDevice) clear();
      // A cached snapshot must age out even if the server keeps returning HTTP 200.
      const now=ready.value?Math.max(data.now,Date.now()+offset):data.now;
      offset=now-Date.now();tick.value=now;
      source.value=data.source;testDevice.value=!!data.testDevice;
      const incoming=prepareCars(data,preview);
      for(const car of incoming)for(const service of car.services){
        if(now-service.at>6000)service.stale=true;
      }
      const current=new Set();
      for (const car of incoming) for (const row of fields(car)) {
        if(!row.number) continue;
        current.add(row.token);
        const series=history.value.get(row.token)||[];
        if(series.length&&series[series.length-1].at>=row.at) continue;
        history.value.set(row.token,[...series.filter(p=>p.at>=data.now-120000),{at:row.at,value:+row.value}].slice(-120));
      }
      // Remove stale or unavailable series even when the field vanished from the new response.
      for (const token of history.value.keys()) if(!current.has(token)) history.value.delete(token);
      control.value=data.source==='cloud' && !data.testDevice && data.control?.vehicle==='V02' ? data.control : null;
      updateJog({...data,now,cars:incoming});
      state.value=incoming;
      ready.value=true;paired.value=!!secret;error.value='';needCode.value=false;
    }
    async function poll(){
      // During read-only takeover the faster gateway poll updates both views.
      if(!live||screen.gateway?.sharing) return;
      if(busy.value || needCode.value && !secret) return;
      busy.value=true;
      const request=epoch;
      abort=new AbortController();
      const timeout=setTimeout(()=>abort.abort(),4300);
      try{
        const response=await fetch('/api/state',{headers:secret?{Authorization:'Bearer '+secret}:{},signal:abort.signal,cache:'no-store',redirect:'error',credentials:'omit'});
        if(request!==epoch||screen.gateway?.sharing)return;
        if([401,403].includes(response.status)) {
          error.value=secret?'配对码无效，请重试。':'';
          secret='';paired.value=false;clear();needCode.value=true;return;
        }
        if(!response.ok)throw Error();
        const body=await response.json();
        if(request===epoch&&!screen.gateway?.sharing) receive(body);
      }catch(e){
        if(request===epoch&&!screen.gateway?.sharing){resetJog();error.value='网关连接异常';state.value=[];history.value.clear()}
      }finally{clearTimeout(timeout);busy.value=false}
    }
    function pair(){secret=code.value.trim();code.value='';poll()}
    function forget(){epoch++;abort?.abort();secret='';paired.value=false;clear();error.value='';needCode.value=true}
    function toggleFullscreen(){
      const task=document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
      task?.catch(()=>{});
    }
    setInterval(()=>{tick.value=Date.now()+offset},1000);
    setInterval(poll,2000);
    setInterval(()=>{if(!document.hidden && jog.value && (Date.now()<jogFastUntil || jog.value.seq===0&&control.value?.busy))poll()},160);
    setInterval(()=>{if(!document.hidden && jog.value && Date.now()>=jogFastUntil)poll()},650);
    document.addEventListener('visibilitychange',()=>{if(!document.hidden){tick.value=Date.now()+offset;poll()}});
    const screen=workspace({scene,live,engine,cars,select,active,onShadow:live?receive:null,auth:{get:()=>secret,set:value=>{secret=value}}});
    poll();
    return {...screen,live,sceneUrl,scene,jog,receipt,onSceneLoad,source,sourceText,labels,ready,error,needCode,code,busy,pair,paired,forget,poll,clockText,dateText,cars,chosen,select,fresh,active,format,
      configured,connectionText,metric,chart,numeric,choice:computed({get:()=>metric.value?.token||"",set:v=>choice.value=v}),query,filtered,entries,blocks,readings,fullscreenAvailable:document.fullscreenEnabled,toggleFullscreen};
  }
}).component('glyph',{props:['name'],template:'<svg viewBox="0 0 24 24" class="glyph" aria-hidden="true" v-html="paths[name]"></svg>',setup:()=>({paths:icons})}).mount('#app');
