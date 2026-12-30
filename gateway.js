'use strict';
// Interpret a fresh gateway snapshot as a single bounded demonstration pulse.
// The first sample after binding, a sequence reset or a disconnect is a baseline.
function motionReader(model='V02'){
  let seq=null,latestAt=-Infinity;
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
    if(valid&&f['急停标志']===1){
      seq=null;
      return {status:model+' 急停 · 保持停车',emergency:true};
    }
    if(!valid||ctrl?.vehicle!==model||!Number.isSafeInteger(m?.seq)||m.seq<0||!Number.isSafeInteger(m.at)){
      seq=null;
      if(cloud&&car?.status==='unconfigured')return {status:model+' 未绑定',slow:true};
      if(valid&&(!ctrl||ctrl.vehicle!==model))return {status:model+' 已上报 · 只读',slow:true};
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
function bindGateway(manual,runner,auth={},keyboard){
  const {ref,watch}=Vue;
  const status=ref(''),last=ref(''),code=ref(''),locked=ref(false),emergency=ref(false);
  let token='',generation=0,timer,request;
  const readToken=()=>typeof auth.get==='function'?auth.get():token;
  const writeToken=value=>{if(typeof auth.set==='function')auth.set(value);else token=value};
  function connect(){
    const id=++generation,c=manual.value;
    clearTimeout(timer);
    request?.abort();
    locked.value=false;last.value='';code.value='';emergency.value=false;
    if(!c){if(typeof auth.get!=='function')writeToken('');return}
    const read=motionReader(c.model);
    status.value='正在连接只读网关';
    async function poll(){
      let delay=180;
      const controller=request=new AbortController();
      const timeout=setTimeout(()=>controller.abort(),3500);
      try{
        const currentToken=readToken();
        const res=await fetch('/api/state',{headers:currentToken?{Authorization:'Bearer '+currentToken}:{},
          signal:controller.signal,cache:'no-store',redirect:'error',credentials:'omit'});
        if(id!==generation)return;
        if([401,403].includes(res.status)){
          locked.value=true;
          status.value=currentToken?'配对码无效，请重试':'网关需要配对';
          writeToken('');return;
        }
        if(!res.ok)throw Error();
        const data=await res.json();
        if(id!==generation||manual.value!==c)return;
        const result=read(data);
        if(result.slow)delay=2000;
        emergency.value=!!result.emergency;
        status.value=result.status;
        if(result.direction){
          // Consume the sequence even while the keyboard has control.
          const moved=!keyboard?.value&&!document.hidden&&runner.command(c,result.direction);
          last.value='#'+result.seq+' · '+result.direction+(moved?'':' · 已拦截');
        }
      }catch{
        if(id!==generation)return;
        read(null);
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
  return Vue.reactive({status,last,code,locked,emergency,pair(){writeToken(code.value.trim());connect()}});
}
if(typeof module!=='undefined')module.exports=motionReader;
