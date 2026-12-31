'use strict';
// A shadow describes sustained motion. Re-reading it never extends its lifetime.
function shadowMotion(model,car,svc,now){
  const f=svc.fields;
  const pwm=n=>Number.isFinite(n)&&Math.abs(n)<=100;
  let speed,turn=0,label,at=svc.at;
  if(model==='V10'){
    const cabin=car.services.find(s=>s?.id==='SmartCockpit');
    const kmh=cabin?.fields?.['车速 km/h'];
    if(cabin?.stale||!Number.isSafeInteger(cabin?.at)||cabin.at>now||
      !Number.isFinite(kmh)||kmh<=0||kmh>300)return;
    at=Math.min(at,cabin.at);
    speed=kmh/3.6;
    label=kmh+' km/h';
  }else{
    if(f['急停标志']!==0||f['运动标志']!==1)return;
    // PWM is not a tachometer. Scale to the same limits as keyboard driving.
    if(model==='V07'){
      const duty=f['驱动占空比 %'];
      if(svc.id!=='PatrolVehicle'||!pwm(duty)||duty<=0)return;
      speed=8*duty/100;
      label='估算 '+(+speed.toFixed(2))+' m/s';
    }else if(model==='V02'){
      const left=f['左轮PWM'],right=f['右轮PWM'];
      if(f['行驶授权状态']!==1||!pwm(left)||!pwm(right)||(!left&&!right))return;
      speed=8*(left+right)/200;
      turn=90*(left-right)/200;
      label='PWM '+left+'/'+right+'% · 估算';
    }else return;
  }
  // Device timestamps have one-second resolution. During takeover the backend
  // polls faster. Stop integrating old PWM before the generic telemetry TTL.
  return {speed,turn,until:at+(model==='V10'?6000:2500),label};
}

// Only external command pulses require a sequence baseline after connecting.
function motionReader(model='V02'){
  let seq=null,latestAt=-Infinity,shadowAt=-Infinity;
  const service={V02:'RepairCar',V10:'CleanVehicle'}[model];
  return (data,now=Date.now())=>{
    const ctrl=data?.control,m=ctrl?.motion;
    const car=Array.isArray(data?.cars)&&data.cars.find(c=>c?.id===model);
    // External V07 gateways may use a different service for authorized motion.
    const svc=Array.isArray(car?.services)&&car.services.find(s=>service?s?.id===service:
      model==='V07'&&(s?.fields?.['行驶授权状态']!=null||data.readOnly&&s?.id==='PatrolVehicle'));
    const f=svc?.fields;
    const cloud=data?.source==='cloud'&&data.testDevice===false&&
      Number.isSafeInteger(data.now)&&Math.abs(now-data.now)<=6000;
    const valid=cloud&&car?.status==='fresh'&&f&&!svc.stale&&Number.isSafeInteger(svc.at)&&data.now>=svc.at&&data.now-svc.at<=6000;
    const shadow=valid&&data.readOnly===true&&!ctrl;
    if(valid&&f['急停标志']===1){
      seq=null;
      if(shadow)shadowAt=Math.max(shadowAt,svc.at);
      return {status:model+' 急停 · 保持停车',emergency:true};
    }
    if(shadow){
      seq=null;
      if(svc.at<shadowAt||svc.at>now||now-svc.at>=6000)return {status:'等待 '+model+' 最新上报'};
      shadowAt=svc.at;
      const motion=shadowMotion(model,car,svc,Math.min(now,data.now));
      if(motion&&motion.until>Math.max(now,data.now))
        return {status:model+' 运动 · '+motion.label,readOnly:true,motion};
      if(f['运动标志']===1)return {status:model+' 已报运动 · 缺少有效驱动反馈',readOnly:true,slow:true};
    }
    if(!valid||ctrl?.vehicle!==model||!Number.isSafeInteger(m?.seq)||m.seq<0||!Number.isSafeInteger(m.at)){
      seq=null;
      if(cloud&&car?.status==='unconfigured')return {status:model+' 未绑定',slow:true};
      if(valid&&(!ctrl||ctrl.vehicle!==model))return {status:model+' 已上报 · 只读',slow:true,readOnly:true};
      return {status:'等待 '+model+' 有效云端上报',slow:!!data?.readOnly};
    }
    // Ignore old snapshots, even if they arrive just after a sequence reset.
    if(m.at<latestAt)return {status:'等待 '+model+' 最新上报'};
    const fresh=seq!==null&&m.seq>seq&&m.at>latestAt;
    latestAt=m.at;
    seq=m.seq;
    if(!fresh||data.now<m.at||now<m.at||data.now-m.at>=500||now-m.at>=500||
      !['前进','后退','左转','右转'].includes(m.direction)||
      f['急停标志']!==0||f['行驶授权状态']!==1||f['运动标志']!==1||
      ![m.left,m.right].every(Number.isFinite)||f['左轮PWM']!==m.left||f['右轮PWM']!==m.right)
      return {status:'网关已连接 · 等待新指令'};
    return {status:'网关已连接',direction:m.direction,seq};
  };
}
function bindGateway(manual,runner,auth={},keyboard,onShadow){
  const {ref,watch}=Vue;
  const status=ref(''),last=ref(''),code=ref(''),locked=ref(false),emergency=ref(false),readOnly=ref(false);
  const motion=ref(null),blocked=ref(false),sharing=ref(false);
  function clearMotion(){
    motion.value=null;
    blocked.value=false;
  }
  function step(dt){
    const m=motion.value,c=manual.value;
    if(!m)return;
    if(Date.now()>=m.until){
      clearMotion();
      status.value='上报超时 · 同步停止';
      return;
    }
    if(!c||keyboard?.value||document.hidden||c.fault)return;
    blocked.value=!runner.follow(c,m.speed,m.turn,dt);
  }
  let token='',generation=0,timer,request;
  const readToken=()=>typeof auth.get==='function'?auth.get():token;
  const writeToken=value=>{if(typeof auth.set==='function')auth.set(value);else token=value};
  function connect(){
    const id=++generation,c=manual.value;
    clearTimeout(timer);
    request?.abort();
    clearMotion();
    sharing.value=false;
    locked.value=false;last.value='';code.value='';emergency.value=false;readOnly.value=false;
    if(!c){if(typeof auth.get!=='function')writeToken('');return}
    const read=motionReader(c.model);
    status.value='正在连接只读网关';
    async function poll(){
      let delay=180;
      const controller=request=new AbortController();
      const timeout=setTimeout(()=>controller.abort(),3500);
      try{
        const currentToken=readToken();
        const headers=currentToken?{Authorization:'Bearer '+currentToken}:{};
        if(onShadow&&!document.hidden)headers['X-Follow-Model']=c.model;
        const res=await fetch('/api/state',{headers,
          signal:controller.signal,cache:'no-store',redirect:'error',credentials:'omit'});
        if(id!==generation)return;
        if([401,403].includes(res.status)){
          clearMotion();
          sharing.value=false;
          locked.value=true;readOnly.value=false;
          status.value=currentToken?'配对码无效，请重试':'网关需要配对';
          writeToken('');return;
        }
        if(!res.ok)throw Error();
        const data=await res.json();
        if(id!==generation||manual.value!==c)return;
        const result=read(data);
        sharing.value=!!onShadow&&data.readOnly===true&&data.source==='cloud'&&data.testDevice===false&&!data.control;
        if(sharing.value){
          onShadow(data);
          delay=document.hidden?2000:300;
        }else if(result.slow)delay=2000;
        if(sharing.value&&result.motion)motion.value=result.motion;
        else clearMotion();
        emergency.value=!!result.emergency;
        readOnly.value=!!result.readOnly;
        status.value=!onShadow&&result.motion?c.model+' 已上报 · 只读':result.status;
        if(result.direction){
          // Consume the sequence even while the keyboard has control.
          const moved=!keyboard?.value&&!document.hidden&&runner.command(c,result.direction);
          last.value='#'+result.seq+' · '+result.direction+(moved?'':' · 已拦截');
        }
      }catch{
        if(id!==generation)return;
        read(null);
        clearMotion();
        sharing.value=false;
        readOnly.value=false;
        status.value=emergency.value?'网关未连接 · 急停':'网关未连接';
        delay=3000;
      }finally{
        clearTimeout(timeout);
        if(id===generation&&!locked.value)timer=setTimeout(poll,delay);
      }
    }
    poll();
  }
  watch(manual,connect,{immediate:true});
  return Vue.reactive({status,last,code,locked,emergency,readOnly,motion,blocked,sharing,step,pair(){writeToken(code.value.trim());connect()}});
}
if(typeof module!=='undefined')module.exports=motionReader;
