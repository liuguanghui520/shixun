'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const D=require('../dispatch.js');
global.window={};
require('../scene/site-data.js');
const site=global.window.CSP_SITE;
delete global.window;

function exercise(){
  const s=D.initial(),runner=D.machine(s,site);
  function until(condition){
    for(let i=0;i<20000&&!condition();i++)runner.tick(.1);
    assert.ok(condition(),'Unexpected phase: '+s.phase);
  }
  return {s,runner,until};
}

test('manual pin, priority, duplicate parts and standby after current job',()=>{
  const {s,runner:r,until}=exercise();
  const part=(part,priority)=>r.add('H00000',{type:'part',part,priority});
  assert.ok(part(1,2));
  assert.ok(part(2,4));
  assert.ok(part(3,4));
  assert.equal(part(2,1),false);
  assert.deepEqual(r.queue().map(o=>o.part),[2,3,1]);
  r.action(s.orders[0],'pin');
  r.toggle();
  assert.equal(r.current().part,1);
  r.toggle();
  until(()=>s.phase==='idle');
  assert.equal(r.queue().length,2);
  r.action(s.orders[1],'skip');
  r.toggle();
  until(()=>s.phase==='idle');
  assert.deepEqual(s.orders.map(o=>o.status),['done','skipped','done']);
  assert.deepEqual(s.pose,D.initial().pose);
});

test('pause, resume, verify failure, retry and return',()=>{
  const {s,runner:r,until}=exercise();
  r.add('H25593',{type:'heat',priority:4,temperature:70,target:30,fail:true});
  r.toggle();r.tick(.1);r.pause();
  const snapshot=JSON.stringify(s);
  r.tick(30);
  assert.equal(JSON.stringify(s),snapshot);
  r.pause();
  until(()=>s.phase==='verify');
  until(()=>s.orders[0].status==='help');
  assert.match(D.reading(s,s.orders[0]),/^54\.0/);
  r.action(s.orders[0],'retry');
  until(()=>s.phase==='idle');
  assert.equal(s.orders[0].status,'done');
  assert.match(D.reading(s,s.orders[0]),/^30\.0/);
  assert.deepEqual(s.pose,D.initial().pose);
});

test('multiple faults at one mirror and manual resolution',()=>{
  const {s,runner:r,until}=exercise();
  r.add('H00000',{type:'angle',priority:4,offset:10,fail:true});
  r.add('H00000',{type:'part',priority:1,part:2});
  r.toggle();
  until(()=>s.phase==='idle');
  assert.deepEqual(s.orders.map(o=>o.status),['help','done']);
  r.action(s.orders[0],'resolve');
  assert.equal(s.orders[0].status,'done');
  assert.match(D.reading(s,s.orders[0]),/ 0\.0°/);
});
