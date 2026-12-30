'use strict';
// A* on a small polar road graph. Each intersection connects a spoke and a ring.
// Only the two service aisles and main rings are needed for a normal trip.
// Include neighbouring aisles when a stopped vehicle cuts a road.
function roadPlan(from,to,rings,obstacles=[]){
  const tau=2*Math.PI,sector=tau/8;
  const polar=p=>({r:Math.hypot(p.x,p.y),a:(Math.atan2(p.y,p.x)+tau)%tau});
  const start=polar(from),finish=polar(to);
  const radii=[...rings,start.r,finish.r];
  if(obstacles.length)for(const p of obstacles){
    const r=Math.hypot(p.x,p.y);
    for(const offset of [-25,25]){
      const aisle=rings.aisles?.findLast(v=>v<=r+offset);
      if(aisle)radii.push(aisle);
    }
  }
  const lanes=[],spokes=Array.from({length:8},()=>[]);
  function node(r,a){
    const n={r,a,x:r*Math.cos(a),y:r*Math.sin(a),edges:[],cost:Infinity};
    return n;
  }
  for(const r of radii.sort((a,b)=>a-b)){
    if(lanes.length&&r-lanes.at(-1)[0].r<.03)continue;
    lanes.push(spokes.map((list,i)=>{
      const n=node(r,i*sector);
      list.push(n);
      return n;
    }));
  }
  function join({r,a}){
    const lane=lanes.find(l=>Math.abs(l[0].r-r)<.03);
    const same=lane.find(n=>Math.abs(Math.sin((a-n.a)/2))*2*r<.03);
    if(same)return same;
    const n=node(lane[0].r,a);
    lane.push(n);
    return n;
  }
  const first=join(start),last=join(finish);
  const clamp=(x,limit)=>Math.max(0,Math.min(x,limit));
  function connect(u,v,arc){
    const sweep=arc?(v.a-u.a+tau)%tau:0;
    const length=arc?sweep*u.r:v.r-u.r;
    for(const p of obstacles){
      let x,y;
      if(arc){
        const a=(Math.atan2(p.y,p.x)-u.a+tau)%tau;
        const t=u.a+(a>sweep&&tau-a<a-sweep?0:clamp(a,sweep));
        x=u.r*Math.cos(t);y=u.r*Math.sin(t);
      }else{
        const t=clamp(((p.x-u.x)*(v.x-u.x)+(p.y-u.y)*(v.y-u.y))/(length*length),1);
        x=u.x+t*(v.x-u.x);y=u.y+t*(v.y-u.y);
      }
      if(Math.hypot(x-p.x,y-p.y)<p.clearance)return;
    }
    u.edges.push({next:v,length,sweep});
    v.edges.push({next:u,length,sweep:-sweep});
  }
  for(const lane of lanes){
    lane.sort((a,b)=>a.a-b.a);
    lane.forEach((n,i)=>connect(n,lane[(i+1)%lane.length],true));
  }
  for(const list of spokes)for(let i=1;i<list.length;i++)connect(list[i-1],list[i],false);
  first.cost=first.score=0;
  const open=new Set([first]);
  while(open.size){
    let best;
    for(const n of open)if(!best||n.score<best.score)best=n;
    if(best===last)break;
    open.delete(best);
    for(const {next,length,sweep} of best.edges){
      const cost=best.cost+length;
      if(cost>=next.cost)continue;
      Object.assign(next,{prev:best,sweep,cost,score:cost+Math.hypot(next.x-last.x,next.y-last.y)});
      open.add(next);
    }
  }
  if(!Number.isFinite(last.cost))return null;
  const chain=[];
  for(let n=last;n.prev;n=n.prev)chain.push(n);
  const route=[{x:from.x,y:from.y}];
  let length=0;
  for(const n of chain.reverse()){
    const steps=Math.max(1,Math.ceil(Math.abs(n.sweep)*n.r/6));
    for(let i=1;i<=steps;i++){
      const a=n.prev.a+n.sweep*i/steps;
      const p=i===steps?{x:n.x,y:n.y}:{x:n.r*Math.cos(a),y:n.r*Math.sin(a)};
      length+=Math.hypot(p.x-route.at(-1).x,p.y-route.at(-1).y);
      route.push(p);
    }
  }
  return {route,length};
}
if(typeof module!=='undefined')module.exports=roadPlan;
