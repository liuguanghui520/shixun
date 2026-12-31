'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const D=require('../dispatch'),Patrol=require('../fleet'),Tablet=require('../tablet');
global.window={};
require('../scene/site-data');
const site=window.CSP_SITE;
delete global.window;

function setup(){
  const s=Patrol.initial(site),r=Patrol.machine(s,site,D);
  const apply=(...cars)=>Tablet.apply({mapVersion:site.version,cars},site,r);
  const sample={id:'V07',phase:'前往片区',target:'H02360',x:3,y:4,route:[[0,4],[5,4]],progress:60};
  return {s,r,apply,sample};
}

test('publishing 64 poses and polling without commands leave local dispatch unchanged',()=>{
  const {s,apply}=setup(),before=structuredClone(s);
  const frame=Tablet.frame(site,s,'test');
  assert.equal(frame.cars.length,64);
  for(const [i,c] of frame.cars.entries()){
    assert.equal(c.id,s.units[i].id);
    assert.equal(c.x,s.units[i].pose.x);
    assert.equal(c.y,s.units[i].pose.y);
  }
  apply();
  assert.deepEqual(s,before);
});

test('a tablet target shares the existing map pose and yields to local manual control',()=>{
  const {s,r,apply,sample}=setup(),c=r.car('V07');
  const other=r.car('V01'),previous=other.distance;
  apply(sample);
  r.tick(.5);
  assert.deepEqual(c.pose,{x:3,y:4,deg:90});
  assert.ok(other.distance>previous);
  assert.equal(s.units.filter(v=>v.external).length,1);
  assert.equal(Tablet.frame(site,s,'test').cars[6].x,3);
  r.takeover(c);
  apply({...sample,x:5});
  assert.equal(c.pose.x,3);
  assert.equal(c.manual,true);
  assert.ok(!c.external);
  assert.equal(s.units.length,64);
});

test('invalid data, pause and release never replace the fleet',()=>{
  const {s,r,apply,sample}=setup(),c=r.car('V07');
  assert.throws(()=>apply(sample,{...sample,id:'V11'}));
  assert.ok(!c.external);
  r.pause();apply(sample);
  assert.ok(!c.external);
  r.pause();apply(sample);apply();
  assert.ok(!c.external);
  assert.equal(c.phase,'patrol');
  assert.equal(s.units.length,64);
});

test('tablet receives all dashboard orders but no notes or event text',()=>{
  const {s}=setup();
  const snapshot=structuredClone(s), rows=Tablet.orderList(s);
  assert.ok(rows.length>0);
  assert.equal(rows.length,s.orders.length);
  rows.forEach((row,i)=>{
    const o=s.orders[i];
    for(const key of ['id','device','type','priority','status','created','pin'])assert.equal(row[key],o[key]);
    assert.equal(row.updated,o.events.at(-1).at);
    assert.equal(row.vehicle,o.vehicle||null);
    assert.ok(!('events' in row || 'note' in row));
  });
  assert.deepEqual(s,snapshot);
});

test('LAN monitor uses the displayed sample including negative temperature and zero DNI',()=>{
  const weather=require('../weather'),sample={at:1798714800000,values:[-6.7,58,0]};
  const send=rows=>Tablet.monitor([],[],rows,'敦煌',null,null,sample).environment;
  const readings=weather.readings([],sample);
  const expected=sample.values.map(value=>({source:'weather',at:sample.at,value}));
  assert.deepEqual(send(readings),expected);
  const older=readings.map(({at,...r})=>r);
  assert.deepEqual(send(older),expected);
  older[0].value=-5;
  assert.equal(send(older)[0],null);
  const sensor={key:'环境温度 ℃',value:21.4,number:true,at:sample.at+10000,car:'V02'};
  assert.deepEqual(send(weather.readings([sensor],sample))[0],{source:'V02',value:21.4,at:sensor.at});
  assert.deepEqual(send(weather.readings([],null)),[null,null,null]);
});

test('live routes ignore tablet timing, preview remains animated',()=>{
  for(const id of ['V02','V07','V10']){
    const display=Tablet.presentation(),c={id,telemetry:true,pose:{x:3,y:4,deg:90}};
    const data={car:id,path:[[0,0],[10,0]],progress:.8,session:'live',preview:false};
    display.receive(data,1000);
    const drawn=display.draw(c,1100);
    assert.deepEqual(drawn.pose,c.pose);
    assert.ok(display.pathFor(c,1100));
    assert.equal(display.pathFor(c,3000),undefined);
    display.receive({...data,session:'demo',preview:true},1200);
    assert.equal(display.draw(c,1300).pose.x,8);
    assert.equal(display.draw(c,3300),c);
  }
});

test('a live cloud vehicle moves in both views and keeps its last pose on route release',()=>{
  for(const id of ['V02','V07','V10']){
    const {s,r}=setup(),c=r.car(id),display=Tablet.presentation();
    c.telemetry=true;
    const before={...c.pose};
    assert.ok(r.follow(c,4,0,.25));
    assert.notDeepEqual(c.pose,before);
    const {x,y}=c.pose;
    const data={car:id,path:[[x,y],[x+1,y],[x+1,y+4]],progress:.9,session:'live',preview:false};
    display.receive(data,1000);
    r.follow(c,4,0,.5,display.pathFor(c,1100));
    display.receive(data,1200);
    assert.equal(display.draw(c,1200).index,2);
    assert.equal(c.pose.x,x+1);
    assert.equal(c.pose.y,y+1);
    display.receive(null);
    assert.equal(Tablet.frame(site,s,'client',display).cars.find(o=>o.id===id).y,y+1);
  }
});
