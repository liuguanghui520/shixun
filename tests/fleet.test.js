'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const D=require('../dispatch');
const Patrol=require('../fleet');
const roadPlan=require('../roads');
global.window={};
require('../scene/site-data');
const site=window.CSP_SITE;
delete global.window;

function setup(){
  const s=Patrol.initial(site),r=Patrol.machine(s,site,D);
  return {s,r};
}
function checkSpacing(units){
  for(let i=0;i<units.length;i++)for(let j=0;j<i;j++){
    const a=units[i],b=units[j],dx=a.pose.x-b.pose.x,limit=Patrol.gap(a,b);
    if(Math.abs(dx)<limit)assert.ok(Math.hypot(dx,a.pose.y-b.pose.y)>=limit,a.id+' / '+b.id);
  }
}

test('all sectors have complete patrol bands, cleaners and distributed repair posts',()=>{
  const {s,r}=setup();
  assert.equal(s.units.length,64);
  checkSpacing(s.units);
  for(const c of s.units)assert.equal(r.car(c.id),c);
  for(let i=0;i<8;i++){
    const sector=s.units.filter(c=>c.sector===i);
    assert.equal(sector.filter(c=>c.model==='V02').length,3);
    assert.equal(sector.filter(c=>c.model==='V10').length,2);
    for(let row=1;row<=78;row++){
      assert.equal(sector.filter(c=>c.model==='V07'&&c.lo<=row&&c.hi>=row).length,1);
    }
  }
  for(const o of s.orders)assert.equal(r.car(o.vehicle).model,o.type==='dust'?'V10':'V02');
});

test('A* avoids a parked vehicle on an arc using adjacent roads',()=>{
  const end={x:180/Math.SQRT2,y:180/Math.SQRT2};
  const obstacle={x:180*Math.cos(.4),y:180*Math.sin(.4),clearance:8};
  const path=roadPlan({x:180,y:0},end,[180,350,540],[obstacle]);
  assert.ok(path.length>180*Math.PI/4);
  for(const p of path.route)assert.ok(Math.hypot(p.x-obstacle.x,p.y-obstacle.y)>=8);
  assert.ok(Math.hypot(path.route.at(-1).x-end.x,path.route.at(-1).y-end.y)<.01);
  assert.equal(roadPlan({x:180,y:0},end,[180],[{...end,clearance:8}]),null);
});

test('takeover stops exactly one car, transfers interrupted work, and releases on switch',()=>{
  const {s,r}=setup(),c=r.car('V12'),next=r.car('V07'),order=r.current(c);
  r.tick(2);
  const pose={...c.pose},other=next.distance;
  r.takeover(c);
  r.tick(12);
  assert.deepEqual(c.pose,pose);
  assert.ok(next.distance>other);
  assert.notEqual(order.vehicle,c.id);
  assert.equal(order.status,'active');
  assert.equal(r.command(next,'前进'),false);
  assert.equal(r.command(c,'左转'),true);
  r.takeover(next);
  assert.equal(c.manual,false);
  assert.notEqual(c.phase,'idle');
  assert.deepEqual(s.units.filter(v=>v.manual),[next]);
  r.pause();
  const frozen=JSON.stringify(s);
  assert.equal(r.command(next,'前进'),false);
  r.tick(40);
  assert.equal(JSON.stringify(s),frozen);
  r.pause();
  r.takeover(next);
  assert.ok(!s.units.some(v=>v.manual));
  r.toggle();r.tick(1);r.toggle();r.tick(10);
  assert.ok(s.units.filter(v=>v.model==='V07').every(v=>v.phase!=='idle'));
});

test('shadow motion uses elapsed time and obeys takeover, obstacles, pause and release',()=>{
  const {r,s}=setup(),c=r.car('V07');
  s.speed=20;
  c.pose={x:0,y:0,deg:0};
  assert.equal(r.follow(c,2,0,.1),false);
  r.takeover(c);
  for(let i=0;i<10;i++)r.follow(c,2,0,.1);
  assert.ok(Math.abs(c.distance-2)<1e-6);
  r.pause();
  assert.equal(r.follow(c,2,0,.1),false);
  r.pause();
  r.car('V01').pose={x:0,y:4.5,deg:0};
  assert.equal(r.follow(c,2,0,.1),false);
  assert.equal(c.blocked,'V01');
  r.takeover(c);
  assert.equal(r.follow(c,-2,0,.1),false);
});

test('held steering follows elapsed time at different frame rates and ignores playback speed',()=>{
  for(const fps of [30,60,120]){
    const {r,s}=setup(),c=r.car('V02');
    s.speed=20;
    assert.equal(r.drive(c,1,0,.1),false);
    r.takeover(c);
    c.pose={x:0,y:0,deg:0};
    for(let i=0;i<fps;i++)r.drive(c,1,1,1/fps);
    const radius=16/Math.PI;
    assert.ok(Math.abs(c.pose.x-radius)<.001&&Math.abs(c.pose.y-radius)<.001);
    assert.equal(c.pose.deg,90);
    assert.ok(Math.abs(c.distance-8)<1e-6);
    for(let i=0;i<fps;i++)r.drive(c,-1,-1,1/fps);
    assert.ok(Math.hypot(c.pose.x,c.pose.y)<1e-6);
    assert.equal(c.pose.deg,0);
    r.pause();
    assert.equal(r.drive(c,1,1,.1),false);
    r.pause();
    c.fault='故障';
    assert.equal(r.drive(c,1,1,.1),false);
  }
});

test('manual jog respects the clearance of a nearby vehicle',()=>{
  const {s,r}=setup(),a=r.car('V02'),b=r.car('V07');
  r.takeover(a);
  b.pose={x:a.pose.x,y:a.pose.y+Patrol.gap(a,b)+1,deg:0};
  a.pose.deg=0;
  const pose={...a.pose};
  assert.equal(r.command(a,'前进'),false);
  assert.deepEqual(a.pose,pose);
  for(let i=0;i<20;i++)r.drive(a,1,0,.05);
  assert.ok(a.pose.y>pose.y&&a.pose.y<=pose.y+1);
  assert.equal(r.command(a,'后退'),true);
  checkSpacing(s.units);
});

test('an occupied work point remains queued until released',()=>{
  const {r}=setup(),a=r.car('V02'),o=r.current(a);
  for(let i=0;i<100&&a.phase==='travel';i++)r.tick(.2);
  assert.equal(a.phase,'repair');
  r.takeover(a);
  assert.equal(o.status,'pending');
  r.tick(20);
  assert.equal(o.status,'pending');
  r.takeover(a);
  r.tick(30);
  assert.equal(o.status,'done');
});

test('breakdown stops patrol, replacing a commandeered responder completes rescue',()=>{
  const {r}=setup(),victim=r.car('V07');
  r.breakdown(victim);
  const pose={...victim.pose},first=r.car(victim.helper);
  assert.equal(first.rescue,victim.id);
  r.takeover(first);
  assert.ok(victim.helper&&victim.helper!==first.id);
  for(let i=0;i<120&&victim.fault;i++){
    assert.deepEqual(victim.pose,pose);
    r.tick(1);
  }
  assert.equal(victim.fault,'');
  assert.ok(victim.wait>0&&victim.wait<90);
  assert.ok(victim.history.some(e=>e.text.includes('已排除')));
  assert.notEqual(victim.phase,'idle');
});

test('accelerated fleet keeps separation, completes jobs and records rescue times',t=>{
  const {s,r}=setup(),waits=new Map();
  s.speed=20;
  const stopped=r.car('V12');
  r.tick(.25);r.takeover(stopped);
  const pose={...stopped.pose};
  for(let i=0;i<1800;i++){
    r.tick(.05);
    checkSpacing(s.units);
    for(const c of s.units)if(c.servicing)waits.set(c.id+'/'+c.failedAt,c.wait);
  }
  assert.deepEqual(stopped.pose,pose);
  assert.ok(waits.size>=16);
  assert.ok(Math.max(...waits.values())<90);
  assert.ok(s.orders.filter(o=>o.status==='done').length>=80);
  for(const c of s.units.filter(v=>v.model==='V07'))assert.ok(c.checks>60);
  t.diagnostic(waits.size+' rescues, max arrival '+Math.max(...waits.values()).toFixed(1)+' simulated seconds');
});

test('two-hour baseline samples every sector-row and measures rescue arrival by incident',t=>{
  const {s,r}=setup(),covered=new Set(),arrivals=new Map();
  let sweepTime;
  for(let second=1;second<=7200;second++){
    r.tick(1);
    for(const c of s.units){
      if(c.model==='V07'&&c.phase==='scan')covered.add(c.sector+'/'+c.row);
      if(c.servicing)arrivals.set(c.id+'/'+c.failedAt,c.wait);
    }
    if(!sweepTime&&covered.size===8*78)sweepTime=second;
  }
  const times=[...arrivals.values()].sort((a,b)=>a-b);
  const p95=times[Math.ceil(.95*times.length)-1];
  const avg=times.reduce((sum,n)=>sum+n,0)/times.length;
  t.diagnostic('First scan in all sector-rows by '+sweepTime+'s, '+times.length+
    ' rescues, mean '+avg.toFixed(1)+'s, P95 '+p95.toFixed(1)+'s, max '+times.at(-1).toFixed(1)+'s');
  assert.ok(sweepTime<=3600);
  assert.ok(times.length>=65);
  assert.ok(p95<=60);
  assert.ok(s.orders.filter(o=>o.status==='done').length>=340);
});
