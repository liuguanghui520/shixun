'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const motionReader=require('../gateway');
const now=1800000000000;
function report(seq,at=now){
  return {
    source:'cloud',testDevice:false,now:at,
    control:{vehicle:'V02',motion:{seq,at,left:16,right:16,direction:'前进'}},
    cars:[{id:'V02',status:'fresh',services:[{id:'RepairCar',at,fields:{
      '左轮PWM':16,'右轮PWM':16,'行驶授权状态':1,'运动标志':1,'急停标志':0
    }}]}]
  };
}

test('a new binding, disconnect and sequence rollback each require a fresh baseline',()=>{
  const read=motionReader();
  assert.equal(read(report(7),now).direction,undefined);
  assert.equal(read(report(8,now+10),now+20).direction,'前进');
  assert.equal(read(report(8,now+10),now+25).direction,undefined);
  assert.equal(read(report(7),now+35).direction,undefined);
  assert.equal(read(report(8,now+10),now+40).direction,undefined);
  assert.equal(read(report(0,now+50),now+50).direction,undefined);
  assert.equal(read(report(1,now+60),now+65).direction,'前进');
  read(null,now+70);
  assert.equal(read(report(2,now+75),now+80).direction,undefined);
  assert.equal(read(report(3,now+85),now+90).direction,'前进');
  assert.equal(motionReader()(report(3,now+85),now+95).direction,undefined);
});

test('only fresh, authorized, matching V02 motion can animate the selected car',()=>{
  for(const mutate of [
    d=>d.source='can',d=>d.testDevice=true,d=>d.control.vehicle='V12',
    d=>d.control.motion.at-=500,d=>d.control.motion.at++,
    d=>d.control.motion.left=0,d=>d.control.motion.direction='未知',
    d=>d.cars[0].status='waiting',d=>d.cars[0].services[0].at-=6001,
    d=>d.cars[0].services[0].stale=true,
    d=>d.cars[0].services[0].fields['行驶授权状态']=0,
    d=>d.cars[0].services[0].fields['运动标志']=0,
    d=>d.cars[0].services[0].fields['急停标志']=1
  ]){
    const read=motionReader();
    read(report(1,now-1000),now-1000);
    const d=report(2);
    mutate(d);
    assert.equal(read(d,now).direction,undefined,String(mutate));
  }
});
