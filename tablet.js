'use strict';
// Exchange the same 64 poses that workspace.sync sends to both map renderers.
const Tablet = (() => {
  const ids = ['V02','V07','V10'];
  const keys={
    V02:['设备温度 ℃','风扇输出','剩余任务'],
    V07:['巡检圈次','驱动占空比 %','风速 m/s'],
    V10:['水位 %','水压 MPa','清洁剂 %']
  };
  function monitor(cars,rows,readings,point,fault,inspection,sample){
    const devices=ids.map(id=>{
      const car=cars.find(c=>c.id===id&&!c.preview);
      const status=car?.viewStatus||'waiting';
      const values=keys[id].map(key=>{
        const row=rows.find(r=>r.car===id&&r.key===key&&!r.preview&&r.number);
        return status==='fresh'&&row?+row.value:null;
      });
      return {id,status,at:car?.services.find(s=>s.id!=='SmartCockpit')?.at||0,values};
    });
    // Older weather.js versions omitted timestamps on the display rows.
    // Only recover one from the same model sample, never from the fleet clock.
    const environment=readings.map((r,i)=>{
      if(r.source==='网关模拟'||r.value==null||r.value===''||!Number.isFinite(+r.value))return null;
      const at=r.at??(r.estimated&&sample?.values[i]===r.value?sample.at:null);
      const source=r.estimated?'weather':r.car;
      return Number.isSafeInteger(at)&&at>0&&source?{value:+r.value,at,source}:null;
    });
    return {devices,environment,point,fault:fault?.device,inspection};
  }
  // Publish only fields used by the read-only list. Never forward logs or free-form notes.
  function orderList(sim){
    return sim.orders.map(o=>({
      id:o.id,device:o.device,type:o.type,part:o.part||null,priority:o.priority,
      status:o.status,vehicle:o.vehicle||null,pin:!!o.pin,created:o.created,
      updated:o.events?.at(-1)?.at||o.created
    }));
  }
  // Draw a copy. The route cannot move a simulation participant, dispatch work or issue commands.
  function presentation(){
    let active;
    function value(now){
      if(!active)return 0;
      return active.from+(active.to-active.from)*Math.min(1,Math.max(0,(now-active.at)/400));
    }
    function receive(data,now=performance.now()){
      if(!data){active=null;return false}
      const changed=data.session!==active?.session;
      if(changed){
        let length=0;
        const route=data.path.map(([x,y],i,list)=>{
          if(i)length+=Math.hypot(x-list[i-1][0],y-list[i-1][1]);
          return {x,y,length};
        });
        active={session:data.session,route,length,car:data.car,preview:data.preview,index:1};
      }
      active.from=changed?data.progress:value(now);
      active.at=now;active.to=data.progress;
      return changed;
    }
    function visible(c,now){
      return active&&now-active.at<2000&&active.car===c.id&&!c.manual&&!c.fault&&c.telemetry;
    }
    // A live overlay supplies geometry only. The gateway supplies all movement.
    function pathFor(c,now=performance.now()){
      if(visible(c,now)&&!active.preview)return active;
    }
    function draw(c,now=performance.now()){
      if(!visible(c,now))return c;
      if(!active.preview)return {...c,route:active.route,index:active.index};
      const ratio=value(now),meters=ratio*active.length,route=active.route;
      let i=1;
      while(i<route.length-1&&route[i].length<=meters)i++;
      const a=route[i-1],b=route[i],t=(meters-a.length)/(b.length-a.length||1);
      return {...c,route,index:i,ratio,phase:'travel',pose:{x:a.x+(b.x-a.x)*t,y:a.y+(b.y-a.y)*t,
        deg:Math.atan2(b.x-a.x,b.y-a.y)*180/Math.PI}};
    }
    return {receive,draw,pathFor};
  }
  function frame(site,sim,client,display){
    return {client,mapVersion:site.version,cars:sim.units.map(c=>display?display.draw(c):c).map(c=>({
      id:c.id,model:c.model,x:c.pose.x,y:c.pose.y,deg:c.pose.deg%360,manual:c.manual,
      phase:c.phase,target:c.target||'',unavailable:!!(c.fault||c.rescue||sim.paused)
    }))};
  }
  function sample(c,old){
    const route=c.route.map(([x,y])=>({x,y}));
    let index=1,best=Infinity;
    for(let i=1;i<route.length;i++){
      const a=route[i-1],b=route[i],dx=b.x-a.x,dy=b.y-a.y;
      const t=Math.min(1,Math.max(0,((c.x-a.x)*dx+(c.y-a.y)*dy)/(dx*dx+dy*dy||1)));
      const gap=Math.hypot(c.x-a.x-dx*t,c.y-a.y-dy*t);
      if(gap<best){best=gap;index=i}
    }
    const from=route[index]?route[index-1]:old.pose,to=route[index]||c;
    const deg=to.x!==from.x||to.y!==from.y?Math.atan2(to.x-from.x,to.y-from.y)*180/Math.PI:old.pose.deg;
    const phase=({'待命':'idle','等单中':'idle','返回起点':'back','作业中':'repair','前往目标':'travel','巡检打卡':'scan'})[c.phase]||'patrol';
    return {pose:{x:c.x,y:c.y,deg},route,index,phase,target:c.target||'',ratio:Math.max(0,Math.min(1,c.progress/100))};
  }
  function apply(data,site,runner){
    if(data.mapVersion!==site.version||!Array.isArray(data.cars)||data.cars.length>3)throw Error('地图版本或车队不匹配');
    const updates=new Map();
    for(const c of data.cars){
      if(!ids.includes(c.id)||updates.has(c.id)||![c.x,c.y,c.progress].every(Number.isFinite)
        ||!Array.isArray(c.route)||!c.route.every(p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite)))throw Error('车辆坐标无效');
      updates.set(c.id,sample(c,runner.car(c.id)));
    }
    for(const id of ids)runner.external(runner.car(id),updates.get(id));
  }
  async function publish(site,sim,runner,sync,backgroundStep,readMonitor,display,onDisplay){
    const url='/station/link',opts={cache:'no-store',redirect:'error',credentials:'omit'};
    try{
      const res=await fetch(url,opts);
      if(!res.ok||await res.json()!==true)return;
    }catch{return}
    const client=crypto.randomUUID();
    let busy=false,last=performance.now(),ordersBusy=false,previous='',revision='',nextCheck=0;
    async function sendOrders(accepted){
      if(ordersBusy||performance.now()<nextCheck)return;
      nextCheck=performance.now()+800;
      const orders=orderList(sim),serialized=JSON.stringify(orders);
      if(previous!==serialized){previous=serialized;revision=crypto.randomUUID()}
      if(accepted===revision)return;
      ordersBusy=true;
      const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),3000);
      try{
        await fetch(url+'/orders',{...opts,method:'POST',signal:controller.signal,
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({client,mapVersion:site.version,revision,orders})});
      }catch{/* The next fleet acknowledgement will request a retry. */}
      finally{clearTimeout(timer);ordersBusy=false}
    }
    async function exchange(){
      if(busy)return;
      busy=true;
      let repeat=false;
      const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),1800);
      try{
        if(document.hidden)backgroundStep();
        const res=await fetch(url,{...opts,method:'POST',signal:controller.signal,
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...frame(site,sim,client,display),visible:!document.hidden,
            backgroundClock:document.hidden,orderRevision:revision,monitor:readMonitor?.()})});
        if(res.status===409)last=0;
        if(!res.ok)throw Error('大屏未发布');
        const data=await res.json();
        if(display){
          const changed=display.receive(data.overlay);
          onDisplay(data.overlay,changed);
        }
        repeat=data.backgroundClock===true;
        if(typeof data.orderRevision==='string')sendOrders(data.orderRevision);
        const active=data.cars.length||sim.units.some(c=>c.external);
        apply(data,site,runner);
        last=performance.now();
        if(active)sync();
      }catch{
        if(display&&performance.now()-last>=2000){display.receive(null);onDisplay(null,false)}
        if((!last||performance.now()-last>=3000)&&sim.units.some(c=>c.external)){
          apply({mapVersion:site.version,cars:[]},site,runner);
          sync();
        }
      }finally{
        clearTimeout(timer);busy=false;
        if(repeat&&document.hidden)exchange();
      }
    }
    exchange();
    setInterval(exchange,300);
    document.addEventListener('visibilitychange',exchange);
  }
  return {frame,orderList,monitor,presentation,apply,publish};
})();
if(typeof module!=='undefined')module.exports=Tablet;
