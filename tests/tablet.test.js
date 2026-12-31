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
