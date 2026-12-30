'use strict';
// Local exercise only. No outbound requests or device commands.
const Dispatch = (() => {
  const names = { normal:'正常运行', dust:'镜面积灰', heat:'设备过热', part:'零件损坏', angle:'角度偏差', other:'其他故障', repair:'维修中', done:'维修完成', help:'待人工处理' };
  const stages = { idle:'工作站待命', travel:'前往维修点', repair:'现场维修', verify:'维修复检', back:'返回工作站' };
  const statuses = { pending:'待处理', active:'执行中', help:'待人工处理', done:'已完成', skipped:'已跳过' };
  const colors = { normal:'#79a8be', dust:'#ae6b31', heat:'#e94e45', part:'#f29924', angle:'#905ada', other:'#727e8e', repair:'#08b7ca', done:'#14ad85', help:'#c83675' };
  const idOf = index => 'H'+String(index).padStart(5,'0');
  const home = {x:0,y:-180,deg:-90};
  const distance = (a,b) => Math.hypot(a.x-b.x,a.y-b.y);
  const polar = (r,a) => ({x:r*Math.cos(a), y:r*Math.sin(a)});
  const delta = a => Math.atan2(Math.sin(a),Math.cos(a));
  const rank = (a,b) => Number(b.pin)-Number(a.pin) || b.priority-a.priority || a.id-b.id;
  const issue = o => names[o.type]+(o.part?' · 零件 '+o.part:'');
  const initial = () => ({
    orders:[], next:1, working:false, paused:false, phase:'idle', active:null, last:null,
    pose:{...home}, route:[], index:1, length:0, meters:0, elapsed:0, ratio:0,
    env:{temperature:24,humidity:45,light:680}, speed:1, events:[]
  });
  // Travel along a service aisle between rows, then a radial road and a ring.
  // Evaluate both adjacent spokes for each end, including direct same-aisle travel.
  function approach(id,mirrors) {
    if(!id) return [{r:180,a:-Math.PI/2,spoke:-Math.PI/2}];
    if(id==='H00000')return [{r:170.6,a:Math.atan2(-166.65,9.6),spoke:-Math.PI/2}];
    const point=typeof id==='object';
    const [x,y]=point?[id.x,id.y]:mirrors[+id.slice(1)], a=Math.atan2(y,x), step=Math.PI/4;
    const r=Math.hypot(x,y)+(point?0:4.85);
    return [Math.floor(a/step),Math.ceil(a/step)].map(i=>({r,a,spoke:i*step}));
  }
  function plan(from,to,mirrors,roads,estimateOnly=false) {
    const starts=approach(from,mirrors), ends=approach(to,mirrors);
    // Score analytically; only tessellate the winning path.
    let best=Infinity, choice;
    for(const s of starts)for(const t of ends)for(const ring of roads){
      const turn=Math.abs(delta(t.spoke-s.spoke));
      const cost=Math.abs(s.r-t.r)<.01?s.r*Math.abs(delta(t.a-s.a)):
        s.r*Math.abs(delta(s.a-s.spoke))+t.r*Math.abs(delta(t.a-t.spoke))+
        (turn>.001?Math.abs(s.r-ring)+ring*turn+Math.abs(t.r-ring):Math.abs(s.r-t.r));
      if(cost<best){best=cost;choice={s,t,ring,turn}}
    }
    if(estimateOnly)return best;
    const {s,t,ring,turn}=choice,route=[polar(s.r,s.a)];
    function arc(r,a,b){
      const sweep=delta(b-a), steps=Math.ceil(Math.abs(sweep)*r/7);
      for(let i=1;i<=steps;i++)route.push(polar(r,a+sweep*i/steps));
    }
    if(Math.abs(s.r-t.r)<.01)arc(s.r,s.a,t.a);
    else{
      arc(s.r,s.a,s.spoke);
      if(turn>.001){
        route.push(polar(ring,s.spoke));
        arc(ring,s.spoke,t.spoke);
      }
      route.push(polar(t.r,t.spoke));
      arc(t.r,t.spoke,t.a);
    }
    const length=route.slice(1).reduce((sum,p,i)=>sum+distance(p,route[i]),0);
    return {route,length};
  }
  function orderBook(s,current,changed,dispatch) {
    const queue=()=>s.orders.filter(o=>o.status==='pending').sort(rank);
    function log(message,o=current()){
      const event={message,at:Date.now(),id:o?.id};
      s.events=[event,...s.events.slice(0,249)];
      if(o)o.events.push(event);
      changed();
    }
    function add(device,spec){
      const duplicate=s.orders.some(o=>o.device===device&&o.type===spec.type&&o.part===spec.part&&['active','pending','help'].includes(o.status));
      if(duplicate)return false;
      const o={...spec,id:s.next++,device,pin:false,status:'pending',events:[],created:Date.now()};
      s.orders.push(o);log('生成工单 · '+device+' '+issue(o),o);
      return true;
    }
    function action(o,op){
      if(op==='pin'&&o.status==='pending'){o.pin=!o.pin;log(o.pin?'人工置顶':'取消置顶',o)}
      if(op==='skip'&&['pending','help'].includes(o.status)){o.status='skipped';log('人工跳过，保留记录',o)}
      if(op==='resolve'&&o.status==='help'){o.status='done';log('仿真人工维修确认完成',o)}
      if(op==='retry'&&o.status==='help'){o.fail=false;o.status='pending';log('解除故障注入，重新排队',o)}
      dispatch();
    }
    return {queue,log,add,action};
  }
  function machine(s,site,changed=()=>{}) {
    const rings=site.items.filter(i=>i.kind==='ring'&&i.id!=='R00').map(i=>i.r);
    const current=()=>s.orders.find(o=>o.id===s.active);
    const {queue,log,add,action}=orderBook(s,current,changed,dispatch);
    function start(o){
      s.active=o?.id??null;
      if(o){o.status='active';o.pin=false}
      Object.assign(s,plan(s.last,o?.device,site.mirrors,rings),{phase:o?'travel':'back',index:1,meters:0,elapsed:0,ratio:0});
      log(o?'派车前往 '+o.device:'任务结束，自动返站');
    }
    function dispatch(){
      if(s.active || s.phase==='back')return;
      const next=s.working&&queue()[0];
      if(next || s.last)start(next);
    }
    function toggle(){
      s.working=!s.working;
      log(s.working?'开启自动调度':s.active?'完成当前工单后返站':'关闭自动调度');
      dispatch();
    }
    function pause(){if(s.phase!=='idle'){s.paused=!s.paused;log(s.paused?'暂停任务':'恢复任务')}}
    function tick(dt){
      if(s.paused||s.phase==='idle')return;
      const o=current();
      dt*=s.speed;
      if(['travel','back'].includes(s.phase)){
        let step=dt*Math.min(18,5+Math.min(s.meters,s.length-s.meters)*.65);
        while(s.index<s.route.length){
          const p=s.route[s.index], d=distance(p,s.pose);
          if(d>1e-6){
            const heading=Math.atan2(p.x-s.pose.x,p.y-s.pose.y);
            s.pose.deg+=delta(heading-s.pose.deg*Math.PI/180)*180/Math.PI*Math.min(1,dt*6);
          }
          if(d>step){
            s.pose.x+=(p.x-s.pose.x)*step/d;s.pose.y+=(p.y-s.pose.y)*step/d;s.meters+=step;
            break;
          }
          step-=d;s.meters+=d;Object.assign(s.pose,p);s.index++;
        }
        s.ratio=Math.min(1,s.meters/(s.length||1));
        if(s.index<s.route.length)return;
        s.ratio=0;s.elapsed=0;
        if(!o){
          Object.assign(s,{phase:'idle',last:null,pose:{...home},route:[],meters:0,length:0});
          log('已返回工作站');dispatch();return;
        }
        s.last=o.device;s.phase='repair';log('到达 '+o.device+'，开始维修');
        return;
      }
      s.elapsed+=dt;
      s.ratio=Math.min(1,s.elapsed/(s.phase==='repair'?16:4));
      if(s.ratio<1)return;
      s.ratio=0;s.elapsed=0;
      if(s.phase==='repair'){s.phase='verify';log('维修结束，开始复检');return}
      o.status=o.fail?'help':'done';
      s.active=null;s.phase='idle';
      log(o.fail?'复检未通过，转人工处理':'复检通过，维修完成',o);
      dispatch();
    }
    return {queue,current,add,dispatch,action,toggle,pause,tick,log};
  }
  function progress(s,o){
    if(o.status==='done')return 1;
    if(o.status==='help')return 1;
    if(s.units)s=s.units.find(c=>c.active===o.id);
    if(!s||o.id!==s.active)return 0;
    return s.phase==='verify'?1:s.phase==='repair'?s.ratio:0;
  }
  function reading(s,o){
    const k=progress(s,o)*(o.fail&&o.status!=='done' ? .4 : 1);
    if(o.type==='heat')return (o.temperature+(o.target-o.temperature)*k).toFixed(1)+' ℃ → '+o.target+' ℃';
    if(o.type==='angle')return '偏差 '+(o.offset*(1-k)).toFixed(1)+'° → 0°';
    if(o.type==='dust')return '清洗进度 '+Math.round(k*100)+'%';
    return o.type==='part'?'零件 '+o.part+' · '+Math.round(k*100)+'%':o.note;
  }
  return {names,stages,statuses,colors,idOf,issue,initial,plan,rank,orderBook,machine,progress,reading};
})();
if(typeof module!=='undefined')module.exports=Dispatch;
