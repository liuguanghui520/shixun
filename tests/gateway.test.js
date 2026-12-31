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

test('a fresh PatrolVehicle shadow is visible without motion authorization',()=>{
  const data=report(1);
  data.readOnly=true;
  delete data.control;
  data.cars.push({id:'V07',status:'fresh',services:[{id:'PatrolVehicle',at:now,fields:{'运动标志':0,'急停标志':0}}]});
  assert.deepEqual(motionReader('V07')(data,now),{status:'V07 已上报 · 只读',slow:true,readOnly:true});
  data.cars[1].services[0].fields['急停标志']=1;
  assert.equal(motionReader('V07')(data,now).emergency,true);
});

function patrol(pwm=25,at=now){
  return {source:'cloud',testDevice:false,readOnly:true,now:at,
    cars:[{id:'V07',status:'fresh',services:[{id:'PatrolVehicle',at,stale:false,
      fields:{'运动标志':1,'急停标志':0,'驱动占空比 %':pwm,'风速 m/s':9}}]}]};
}

test('V07 shows PWM without inventing speed, even for high duty or repeated reports',()=>{
  const read=motionReader('V07');
  for(const pwm of [10,18,22,75,100]){
    const data=patrol(pwm);
    assert.equal(read(data,now).motion,undefined);
    assert.equal(read(data,now).output,'PWM '+pwm+'%');
  }
  assert.equal(read(patrol(0),now).output,undefined);
  assert.equal(read(patrol(22,now+1000),now+1000).output,'PWM 22%');
  assert.equal(read(patrol(),now+1001).output,undefined);
  assert.equal(read(patrol(22,now+1000),now+7000).output,undefined);
});

test('live PWM follows only authorized high output and never renews from cached samples',()=>{
  for(const id of ['V02','V07']){
    const read=motionReader(id),repair=id==='V02',data=repair?report(1):patrol(60);
    delete data.control;
    data.readOnly=true;
    const fields=data.cars[0].services[0].fields;
    if(repair)fields['左轮PWM']=fields['右轮PWM']=40;
    const end=now+(repair?3500:2500);
    assert.equal(read(data,now).motion.speed,repair?3.2:4.8);
    data.now=end-1;
    assert.equal(read(data,end-1).motion.until,end);
    assert.equal(read(data,end).motion,undefined);
    fields['运动标志']=0;
    assert.equal(read(data,end-1).motion,undefined);
    fields['运动标志']=1;
    fields['急停标志']=1;
    assert.equal(read(data,end-1).motion,undefined);
    fields['急停标志']=0;
    if(repair)fields['行驶授权状态']=0;
    else data.cars[0].status='offline';
    assert.equal(read(data,end-1).motion,undefined);
  }
});

test('only valid V07 shadows show drive output',()=>{
  for(const mutate of [
    d=>d.testDevice=true,d=>d.source='demo',d=>d.readOnly=false,d=>d.control={vehicle:'V02'},
    d=>d.cars[0].status='stale',d=>d.cars[0].id='V10',
    (d,s)=>s.stale=true,(d,s)=>s.at++,(d,s)=>s.id='SmartCockpit',
    (d,s,f)=>f['运动标志']=0,(d,s,f)=>f['急停标志']=1,
    (d,s,f)=>delete f['急停标志'],(d,s,f)=>delete f['驱动占空比 %'],
    (d,s,f)=>f['驱动占空比 %']=101,(d,s,f)=>f['驱动占空比 %']=-1
  ]){
    const data=patrol(),svc=data.cars[0].services[0];
    mutate(data,svc,svc.fields);
    assert.equal(motionReader('V07')(data,now).output,undefined,String(mutate));
  }
});

test('V02 displays authorized signed PWM without assuming translation or rotation',()=>{
  const d=report(1),f=d.cars[0].services[0].fields,read=motionReader('V02');
  d.readOnly=true;
  delete d.control;
  f['左轮PWM']=-50;
  f['右轮PWM']=-50;
  assert.equal(read(d,now).motion,undefined);
  assert.equal(read(d,now).output,'PWM -50/-50%');
  f['左轮PWM']=50;
  assert.equal(read(d,now).motion,undefined);
  assert.equal(read(d,now).output,'PWM 50/-50%');
  f['行驶授权状态']=0;
  assert.equal(read(d,now).output,undefined);
});

test('cleaner follows only its own fresh cockpit speed in km/h',()=>{
  const d=patrol(),c=d.cars[0],read=motionReader('V10');
  c.id='V10';
  c.services=[{id:'CleanVehicle',at:now,fields:{'滚刷 rpm':750}}];
  assert.equal(read(d,now).motion,undefined);
  const cabin={id:'SmartCockpit',at:now-4000,fields:{'车速 km/h':18}};
  c.services.push(cabin);
  assert.equal(read(d,now).motion.speed,5);
  assert.equal(read(d,now).motion.until,now+2000);
  assert.equal(read(d,now+2001).motion,undefined);
  cabin.stale=true;
  assert.equal(read(d,now).motion,undefined);
});

test('each model reads its own cloud reports and ignores control from other models',()=>{
  const snapshot=seq=>{
    const data=report(seq,now+seq);
    const cleaner=structuredClone(data.cars[0]);
    cleaner.id='V10';
    cleaner.services[0].id='CleanVehicle';
    data.cars.push(cleaner,{id:'V07',status:'unconfigured',services:[]});
    return data;
  };
  const clean=motionReader('V10'),inspect=motionReader('V07');
  for(const seq of [1,2]){
    const data=snapshot(seq);
    assert.match(clean(data,data.now).status,/V10.*只读/);
    assert.match(inspect(data,data.now).status,/V07.*未绑定/);
  }
  for(const seq of [3,4]){
    const data=snapshot(seq);
    data.control.vehicle='V10';
    assert.equal(clean(data,data.now).direction,seq===3?undefined:'前进');
    assert.equal(inspect(data,data.now).direction,undefined);
  }
  const data=snapshot(5);
  data.control.vehicle='V10';
  data.cars[1].services[0].fields['急停标志']=1;
  assert.match(clean(data,data.now).status,/V10.*急停/);
});
