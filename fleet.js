'use strict';
// The dashboard and its iframe use the same generated roster and model IDs.
const Patrol = (() => {
  const roles={V02:'维修车',V07:'巡检车',V10:'清洗车'};
  const workSeconds={scan:3,fix:10,verify:4};
  const rad=Math.PI/180;
  const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
  const heading=(a,b)=>Math.atan2(b.x-a.x,b.y-a.y)/rad;
  const gap=(a,b)=>a.radius+b.radius+1;
  function roster(site){
    const templates=site.items.filter(o=>o.kind==='car');
    // Partition the 78 rows by cumulative sweep time, not equal radial width.
    const lanes=[];
    for(const [x,y,row] of site.mirrors)if(row){
      const lane=lanes[row]??={r:Math.hypot(x,y)+4.85,count:0};
      lane.count++;
    }
    const costs=lanes.map(l=>2*Math.PI*l.r/7+3*Math.ceil(l.count/4));
    const hours=costs.reduce((a,b)=>a+b,0)/3600;
    // One hour per sweep, including 40% for turns, acceleration and traffic.
    const bands=Math.ceil(hours*1.4/8);
    const cuts=[0];
    let elapsed=0;
    costs.forEach((cost,i)=>{
      elapsed+=cost;
      if(elapsed>=hours*3600*cuts.length/bands&&cuts.length<bands)cuts.push(i);
    });
    cuts.push(lanes.length-1);
    const units=[];
    const numbers={V07:[1,3,4,5,6,8,7,9],V02:[11,13,15],V10:[10,12,14,16]};
    let next=17;
    function add(model,sector,lo,hi,row,r,a){
      const n=model==='V02'&&sector===6&&r===180?2:numbers[model].shift()||next++;
      const t=templates.find(o=>o.id===model);
      units.push({...t,id:'V'+String(n).padStart(2,'0'),model,sector,row,lo,hi,name:roles[model],
        x:(r+(model==='V02'?8.6:0))*Math.cos(a),y:(r+(model==='V02'?8.6:0))*Math.sin(a),deg:t.deg,radius:{V02:3,V07:.7,V10:4.3}[model]});
    }
    for(let sector=0;sector<8;sector++){
      for(let k=0;k<bands;k++){
        const lo=cuts[k]+1,hi=cuts[k+1],row=lo+Math.floor((hi-lo)*(.28+.12*(sector%4)));
        add('V07',sector,lo,hi,row,lanes[row].r,(45*sector+9+(k*11+sector*7)%28)*rad);
      }
      // Three repair posts per spoke and two mobile cleaners per sector.
      for(const radius of [180,540,750])add('V02',sector,1,78,1,radius,sector*Math.PI/4+14/radius);
      const row=18+sector*3;
      add('V10',sector,1,49,row,lanes[row].r,(45*sector+6)*rad);
      add('V10',sector,50,78,row+35,lanes[row+35].r,(45*sector+36)*rad);
    }
    return units.sort((a,b)=>a.id.localeCompare(b.id));
  }
  function initial(site){
    const units=roster(site).map(o=>({
      id:o.id,model:o.model,name:o.name,sector:o.sector,lo:o.lo,hi:o.hi,row:o.row,radius:o.radius,
      home:{x:o.x,y:o.y},pose:{x:o.x,y:o.y,deg:o.deg},phase:'idle',active:null,
      target:'',route:[],index:1,meters:0,length:0,ratio:0,elapsed:0,blocked:'',
      seconds:0,distance:0,checks:0,jobs:0,rescues:0,history:[],cursor:null,step:1,
      manual:false,fault:'',rescue:'',helper:''
    }));
    return {units,orders:[],next:1,working:true,paused:false,speed:1,events:[],
      env:{temperature:24,humidity:45,light:680},time:0,nextIssue:16,nextFailure:28,issue:0,failures:0,started:false};
  }
  function groupOf(c){
    if(c.manual)return 'manual';
    if(c.fault)return 'fault';
    if(c.blocked)return 'yield';
    if(c.phase==='idle')return 'idle';
    return ['patrol','scan'].includes(c.phase)?'patrol':'work';
  }
  function status(c){
    if(c.manual)return '接管 · 等待指令';
    if(c.fault)return c.servicing?'救援中':c.helper?'等待 '+c.helper+' 救援':'故障待援';
    if(c.blocked)return '避让 '+c.blocked;
    return {idle:c.model==='V02'?'驻点值守':'待命',patrol:'巡检途中',scan:'检查镜面',travel:c.model==='V10'?'前往清洗':'前往维修',
      repair:c.model==='V10'?'清洗镜面':'现场维修',verify:'作业复检',assist:'前往救援',fix:'现场救援',back:'返回驻点'}[c.phase];
  }
  function machine(s,site,D,changed=()=>{},raw=v=>v){
    const rings=site.items.filter(o=>o.kind==='ring'&&o.id!=='R00').map(o=>o.r);
    const reroute=typeof module!=='undefined'?require('./roads.js'):roadPlan;
    const rows=Array.from({length:8},()=>[]);
    site.mirrors.forEach(([x,y,r,k],i)=>{
      if(k>=0)(rows[k][r]??=[]).push({x,y,id:D.idOf(i)});
    });
    rings.aisles=rows[0].slice(1).map(([p])=>Math.hypot(p.x,p.y)+4.85);
    const car=id=>s.units[Number(id.slice(1))-1];
    const free=c=>!c.telemetry&&!c.external&&!c.manual&&!c.fault&&!c.active&&!c.rescue;
    const current=c=>c.active==null?undefined:s.orders[c.active-1];
    const book=D.orderBook(s,()=>null,changed,dispatch);
    const {add,log,queue}=book;
    const plan=(c,to)=>D.plan(c.pose,to,site.mirrors,rings);
    const reset=c=>Object.assign(c,{phase:'idle',target:'',route:[],index:1,length:0,meters:0,elapsed:0,ratio:0,blocked:''});
    function start(c,phase,target,path){
      reset(c);
      Object.assign(c,path,{phase,target});
    }
    function record(c,text){
      c.history.unshift({time:s.time,text});
      c.history.length=Math.min(12,c.history.length);
    }
    function issue(device,type,source){
      const spec={type,priority:{heat:4,part:3,angle:2,dust:2}[type],part:type==='part'?2:null,
        temperature:71,threshold:60,target:35,offset:9,note:'',fail:false,source};
      if(add(device,spec))log(source+' 发现 '+device+' '+D.names[type],s.orders.at(-1));
    }
    function patrol(c){
      let lane=rows[c.sector][c.row];
      if(c.cursor===null){
        c.cursor=lane.reduce((best,p,i)=>dist(c.pose,p)<dist(c.pose,lane[best])?i:best,0);
      }else{
        c.cursor+=c.step*4;
        if(c.cursor>=lane.length||c.cursor<0){
          c.row=c.row===c.hi?c.lo:c.row+1;
          lane=rows[c.sector][c.row];
          c.step*=-1;
          c.cursor=c.step===1?0:lane.length-1;
        }
      }
      const id=lane[c.cursor].id;
      start(c,'patrol',id,plan(c,id));
    }
    function assign(target,model,task,rescue=false){
      let best;
      for(const c of raw(s.units)){
        if(c.external||c.model!==model||!free(c)&&!(rescue&&c.phase==='travel'))continue;
        const length=D.plan(c.pose,target,site.mirrors,rings,true);
        // Interrupt en-route jobs only if the rescue saves at least ten seconds.
        const cost=length+(c.active?130:0);
        if(!best||cost<best.cost)best={c,cost};
      }
      if(best)task(car(best.c.id),plan(best.c,target));
    }
    function rescue(victim){
      const helper=victim.helper&&car(victim.helper);
      assign(victim.pose,'V02',(c,path)=>{
        if(helper){
          const remaining=helper.length-helper.meters;
          if(path.length+(helper.blocked?40:130)>=remaining)return;
          release(helper);
        }
        if(c.active)release(c);
        victim.helper=c.id;c.rescue=victim.id;
        start(c,'assist',victim.id,path);
        log(c.id+' 出发救援 '+victim.id);
      },true);
    }
    function occupied(c,end){
      return raw(s.units).some(v=>v.id!==c.id&&(v.manual||v.fault)&&dist(end,v.pose)<gap(c,v));
    }
    function dispatch(){
      if(!s.working||s.paused)return;
      for(const victim of s.units){
        if(!victim.fault||victim.helper||victim.manual)continue;
        rescue(victim);
      }
      // A service aisle admits one heavy service job at a time.
      const aisle=o=>site.mirrors[+o.device.slice(1)].slice(2).join('/');
      const busy=new Set(s.orders.filter(o=>o.status==='active').map(aisle));
      for(const o of queue()){
        if(busy.has(aisle(o)))continue;
        assign(o.device,o.type==='dust'?'V10':'V02',(c,path)=>{
          // A manually parked car may occupy the work point indefinitely.
          // Leave this order queued and keep the service vehicle available.
          if(occupied(c,path.route.at(-1)))return;
          busy.add(aisle(o));
          Object.assign(o,{vehicle:c.id,status:'active',pin:false});
          c.active=o.id;start(c,'travel',o.device,path);
          log(c.id+' 接单前往 '+o.device,o);
        });
      }
      for(const c of s.units)if(free(c)&&c.phase==='idle'){
        if(c.model!=='V02')patrol(c);
        else if(dist(c.pose,c.home)>.1)start(c,'back','',plan(c,c.home));
      }
    }
    function boot(){
      if(s.started)return;
      s.started=true;
      issue('H00000','angle','站内自检');
      for(const [id,type] of [['V10','dust'],['V11','heat'],['V12','dust'],['V13','part']]){
        const c=car(id),lane=rows[c.sector][c.model==='V02'?c.id==='V11'?5:40:c.row];
        issue(lane[Math.floor(lane.length*.48)].id,type,'站内自检');
      }
      dispatch();
    }
    function release(c){
      if(c.active){
        const o=current(c);
        o.status='pending';o.vehicle=null;c.active=null;
        log(c.id+' 中止作业，工单重新排队',o);
      }
      if(c.rescue){const v=car(c.rescue);v.helper='';v.servicing=false;c.rescue=''}
      reset(c);
    }
    function breakdown(c){
      if(c.telemetry||c.external||c.manual||c.fault||c.rescue)return;
      if(c.model==='V02'&&!s.units.some(v=>v!==c&&v.model==='V02'&&!v.fault&&!v.manual))return;
      release(c);
      c.failedAt=s.time;c.reviewAt=s.time+12;c.wait=null;
      c.fault={V02:'液压异常',V07:'驱动过热',V10:'水泵失压'}[c.model];
      log(c.id+' '+c.fault+'，已停车求援');dispatch();
    }
    function resume(c){
      c.manual=false;
      log(c.id+' 交回自动调度');
      if(!c.telemetry&&!s.working&&!c.fault)start(c,'back','',plan(c,c.home));
    }
    function freeOccupiedJobs(){
      for(const c of s.units){
        if(!c.external&&c.phase==='travel'&&occupied(c,c.route.at(-1)))release(c);
      }
    }
    // Tablet ownership is transient. No change to the 64 IDs or the local order book.
    function external(c,sample){
      if(!sample){
        if(c.external){
          delete c.external;
          reset(c);
          if(!s.working)start(c,'back','',plan(c,c.home));
          dispatch();
        }
        return;
      }
      if(c.manual||c.fault||c.rescue||s.paused)return;
      if(!c.external){
        release(c);
        c.external=true;
        dispatch();
      }
      Object.assign(c,sample);
    }
    function takeover(c){
      delete c.external;
      const previous=s.units.find(v=>v.manual);
      if(previous)resume(previous);
      if(previous!==c){
        release(c);
        if(c.helper){release(car(c.helper));c.helper=''}
        c.manual=true;
        log(c.id+' 已停车，等待键盘或网关指令');
      }
      if(c.manual)freeOccupiedJobs();
      dispatch();
    }
    function toggle(){
      s.working=!s.working;
      for(const c of s.units)if(free(c)){
        if(!s.working)start(c,'back','',plan(c,c.home));
        else if(c.phase==='back'&&c.model!=='V02')reset(c);
      }
      log(s.working?'开启自动巡检':'停止接单，完成作业后返回驻点');
      dispatch();
    }
    function pause(){s.paused=!s.paused;log(s.paused?'暂停仿真':'恢复仿真');dispatch()}

    // Check the entire proposed displacement, even during accelerated playback.
    function obstruction(c,a,b){
      const dx=b.x-a.x,dy=b.y-a.y,len=dx*dx+dy*dy;
      const id=c.id,radius=c.radius+1;
      const blocker=raw(s.units).find(v=>{
        if(id===v.id)return false;
        const x=v.pose.x-a.x,y=v.pose.y-a.y,r=radius+v.radius;
        if(Math.abs(x)>Math.abs(dx)+r||Math.abs(y)>Math.abs(dy)+r)return false;
        const t=len?Math.max(0,Math.min(1,(x*dx+y*dy)/len)):0;
        return (x-t*dx)**2+(y-t*dy)**2<r*r;
      });
      return blocker&&car(blocker.id);
    }
    // Give rescue traffic priority, then service, then routine patrol. Route the other
    // through an adjacent intersection, excluding occupied edges, never across a row.
    function bypass(c,v){
      const end=c.rescue?car(c.rescue).pose:c.route.at(-1);
      if(c.phase==='patrol'&&dist(end,v.pose)<gap(c,v)){
        patrol(c);
        return;
      }
      const self=raw(c);
      const obstacles=raw(s.units).filter(o=>o.id!==self.id&&o.id!==self.rescue&&
        (o.id===v.id||o.manual||o.fault||o.blocked||o.phase==='idle')).map(o=>({
          ...o.pose,clearance:gap(self,o)
        }));
      let goal=end;
      // A rescue can approach from either side. The casualty's centre may be
      // inside the exclusion radius of the vehicle queued on the near side.
      if(c.rescue&&dist(end,v.pose)<gap(c,v)+1){
        const away=heading(v.pose,end)*rad, offset=gap(c,car(c.rescue))+1;
        const radius=Math.hypot(end.x,end.y);
        const angle=Math.atan2(end.y,end.x);
        const tangent=Math.cos(away+angle);
        if(Math.abs(tangent)>.7){
          const theta=angle+Math.sign(tangent)*offset/radius;
          goal={x:radius*Math.cos(theta),y:radius*Math.sin(theta)};
        }else goal={x:end.x+offset*Math.sin(away),y:end.y+offset*Math.cos(away)};
      }
      const path=reroute(c.pose,goal,rings,obstacles)||
        reroute(c.pose,goal,rings,[{...v.pose,clearance:gap(c,v)}]);
      if(!path)return;
      Object.assign(c,path,{index:1,length:path.length+c.meters,blocked:''});
      c.replans=(c.replans||0)+1;
    }
    function move(c,p,d){
      const a=c.pose, from=raw(a), len=dist(from,p), t=len?Math.min(d/len,1):1;
      const b={x:from.x+(p.x-from.x)*t,y:from.y+(p.y-from.y)*t};
      const blocker=obstruction(raw(c),from,b);
      if(blocker){
        c.blocked=blocker.id;
        return blocker;
      }
      c.blocked='';
      c.distance+=dist(from,b);
      Object.assign(a,b);
    }
    function manualMove(c,d,degrees){
      if(!(c?.manual||c?.telemetry)||c.fault||s.paused)return false;
      // Use the midpoint heading when driving through a turn.
      const a=(c.pose.deg+degrees/2)*rad;
      c.pose.deg+=degrees;
      if(!d)return !!degrees;
      const p={x:c.pose.x+Math.sin(a)*d,y:c.pose.y+Math.cos(a)*d};
      if(Math.hypot(p.x,p.y)>1000||move(c,p,Math.abs(d)))return false;
      freeOccupiedJobs();
      dispatch();
      return true;
    }
    function command(c,direction){
      switch(direction){
        case '前进':return manualMove(c,2,0);
        case '后退':return manualMove(c,-2,0);
        case '左转':return manualMove(c,0,-12);
        case '右转':return manualMove(c,0,12);
        default:return false;
      }
    }
    function drive(c,forward,turn,dt){
      if(!Number.isFinite(dt)||dt<=0||![-1,0,1].includes(forward)||![-1,0,1].includes(turn))return false;
      return follow(c,forward*8,turn*90,dt);
    }
    function follow(c,speed,turn,dt,path){
      if(![speed,turn,dt].every(Number.isFinite)||dt<=0)return false;
      if(path){
        if(!c?.telemetry||c.manual||c.fault||s.paused||speed<=0)return false;
        let remaining=speed*dt;
        while(remaining>0&&path.index<path.route.length){
          const next=path.route[path.index],length=dist(c.pose,next);
          if(length<1e-6){path.index++;continue}
          const deg=heading(c.pose,next);
          if(move(c,next,remaining))return false;
          c.pose.deg=deg;
          if(remaining>=length)path.index++;
          remaining-=length;
        }
        return true;
      }
      return manualMove(c,speed*dt,turn*dt);
    }
    function arrive(c,phase){
      Object.assign(c,{phase,ratio:0,elapsed:0,blocked:''});
    }
    function travel(c,dt){
      let left=dt*Math.min(c.model==='V07'?9:13,3+Math.min(c.meters,Math.max(0,c.length-c.meters))*.7);
      const route=raw(c.route);
      while(c.index<route.length){
        const p=route[c.index], d=dist(raw(c.pose),p);
        if(c.rescue&&dist(c.pose,car(c.rescue).pose)<=gap(c,car(c.rescue))+2)break;
        if(d>1e-6){
          const blocker=move(c,p,left);
          if(blocker){
            if(blocker.id===c.rescue)break;
            c.elapsed+=dt;
            const priority=v=>v.rescue?3:v.active?2:v.phase==='back'?1:0;
            const yields=priority(c)<priority(blocker)||priority(c)===priority(blocker)&&c.id>blocker.id;
            const stationary=blocker.fault||blocker.manual||blocker.phase==='idle';
            // Never send both ends of a head-on conflict around the same loop.
            const headOn=yields&&blocker.blocked===c.id;
            const delay=stationary ? .6 : headOn ? .7 : 5;
            if(c.elapsed>delay){
              bypass(c,blocker);
              c.elapsed=0;
            }
            return;
          }
          c.elapsed=0;
          // Use the segment direction even when a frame lands exactly on its endpoint.
          c.pose.deg=heading(route[c.index-1],p);
          c.meters+=Math.min(d,left);
          c.ratio=Math.min(1,c.meters/(c.length||1));
          if(d>left)return;
          left-=d;
        }
        c.index++;
      }
      if(c.phase==='back'){reset(c);if(s.working&&c.model!=='V02')patrol(c);return}
      if(c.phase==='assist'){
        const v=car(c.rescue);
        v.servicing=true;v.wait=s.time-v.failedAt;
        arrive(c,'fix');log(c.id+' 到场检修 '+c.rescue+' · 用时 '+Math.round(v.wait)+' 秒');return;
      }
      if(c.phase==='patrol'){arrive(c,'scan');return}
      arrive(c,'repair');log(c.id+' 到达 '+c.target+'，开始作业',current(c));
    }
    function work(c,dt){
      const phase=c.phase;
      if(phase==='patrol'||phase==='travel'||phase==='assist'||phase==='back')return travel(c,dt);
      const seconds=phase==='repair'?(c.model==='V10'?9:16):workSeconds[phase];
      c.elapsed+=dt;
      c.ratio=Math.min(1,c.elapsed/seconds);
      if(c.ratio<1)return;
      if(phase==='scan'){
        c.checks++;record(c,'巡检 '+c.target);
        if(c.model==='V07'&&s.time>=s.nextIssue&&(c.sector===s.issue%8||s.time>=s.nextIssue+5)&&s.orders.filter(o=>o.status==='pending').length<8){
          issue(c.target,['dust','angle','heat','dust','part'][s.issue++%5],c.id);
          s.nextIssue=s.time+18;
        }else{patrol(c);return}
      }else if(phase==='fix'){
        const v=car(c.rescue);
        record(c,'救援 '+v.id+' · '+v.fault);
        record(v,c.id+' 已排除'+v.fault);
        v.fault='';v.helper='';v.servicing=false;c.rescue='';c.rescues++;
        log(c.id+' 救援完成，'+v.id+' 恢复运行');
        if(!s.working)start(v,'back','',plan(v,v.home));
      }else{
        const o=current(c);
        if(phase==='repair'){arrive(c,'verify');log(c.id+' 作业结束，开始复检',o);return}
        o.status=o.fail?'help':'done';c.active=null;
        if(!o.fail){c.jobs++;record(c,'#'+o.id+' '+o.device+' · '+D.issue(o)+'已处理')}
        log(c.id+(o.fail?' 复检未通过，转人工处理':' 复检通过，作业完成'),o);
      }
      reset(c);
      if(!s.working)start(c,'back','',plan(c,c.home));
      dispatch();
    }
    function tick(dt){
      if(s.paused||!Number.isFinite(dt))return;
      for(let remaining=dt*s.speed;remaining>1e-8;){
        const step=Math.min(.1,remaining);remaining-=step;
        if(s.working){
          s.time+=step;
          if(s.time>=s.nextFailure){
            if(!s.units.some(c=>c.fault)){
              const pool=s.units.filter(c=>!c.telemetry&&!c.external&&!c.manual&&!c.rescue&&!c.active);
              if(pool.length)breakdown(pool[s.failures++%pool.length]);
            }
            s.nextFailure+=105;
          }
        }
        for(const c of s.units){
          if(c.telemetry||c.manual||c.external)continue;
          if(c.fault){
            if(s.working&&!c.servicing&&s.time>=c.reviewAt){
              c.reviewAt=s.time+12;
              rescue(c);dispatch();
            }
            continue;
          }
          if(c.phase==='idle')continue;
          c.seconds+=step;
          work(c,step);
        }
      }
    }
    for(const c of s.units)if(c.external)external(c);
    boot();
    return {...book,external,boot,current,dispatch,car,tick,takeover,breakdown,command,drive,follow,pause,toggle};
  }
  return {initial,roster,machine,status,groupOf,gap};
})();
if(typeof module!=='undefined')module.exports=Patrol;
