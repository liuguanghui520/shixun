'use strict';
// Exchange the same 64 poses that workspace.sync sends to both map renderers.
const Tablet = (() => {
  const ids = ['V02','V07','V10'];
  function frame(site,sim,client){
    return {client,mapVersion:site.version,cars:sim.units.map(c=>({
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
  async function publish(site,sim,runner,sync){
    const url='/station/link',opts={cache:'no-store',redirect:'error',credentials:'omit'};
    try{
      const res=await fetch(url,opts);
      if(!res.ok||await res.json()!==true)return;
    }catch{return}
    const client=crypto.randomUUID();
    let busy=false,last=performance.now();
    async function exchange(){
      if(busy)return;
      busy=true;
      const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),1800);
      try{
        const res=await fetch(url,{...opts,method:'POST',signal:controller.signal,
          headers:{'Content-Type':'application/json'},
          body:JSON.stringify({...frame(site,sim,client),visible:!document.hidden})});
        if(res.status===409)last=0;
        if(!res.ok)throw Error('大屏未发布');
        const data=await res.json();
        const active=data.cars.length||sim.units.some(c=>c.external);
        apply(data,site,runner);
        last=performance.now();
        if(active)sync();
      }catch{
        if((!last||performance.now()-last>=3000)&&sim.units.some(c=>c.external)){
          apply({mapVersion:site.version,cars:[]},site,runner);
          sync();
        }
      }finally{clearTimeout(timer);busy=false}
    }
    exchange();
    setInterval(exchange,300);
    document.addEventListener('visibilitychange',exchange);
  }
  return {frame,apply,publish};
})();
if(typeof module!=='undefined')module.exports=Tablet;
