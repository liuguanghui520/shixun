'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {valid,parse,readings}=require('../weather');
const now=1800000000000;
function response(){
  return {
    current_units:{temperature_2m:'°C',relative_humidity_2m:'%',direct_normal_irradiance:'W/m²'},
    current:{time:now/1000,temperature_2m:-9.3,relative_humidity_2m:84,direct_normal_irradiance:0}
  };
}

test('location accepts zero and negative coordinates but rejects out-of-range or blank values',()=>{
  assert.ok(valid({latitude:0,longitude:-3.7}));
  assert.ok(valid({latitude:-90,longitude:180}));
  for(const point of [null,{}, {latitude:'',longitude:0},{latitude:91,longitude:0},{latitude:0,longitude:-181}]){
    assert.equal(valid(point),false);
  }
});

test('model data preserves freezing temperatures and night-time zero DNI',()=>{
  const sample=parse(response(),now+14*60000);
  assert.deepEqual(sample,{at:now,values:[-9.3,84,0]});
  assert.deepEqual(readings([],sample).map(r=>r.value),[-9.3,84,0]);
  assert.equal(parse(response(),now+31*60000),null);
  assert.equal(parse(response(),now-2*60000),null);
  assert.equal(parse({},now),null);
});

test('bad units and null or out-of-range values never become zero',()=>{
  const data=response();
  data.current_units.temperature_2m='°F';
  data.current.relative_humidity_2m=101;
  assert.deepEqual(parse(data,now).values,[null,null,0]);
  data.current.direct_normal_irradiance=null;
  assert.equal(parse(data,now),null);
});

test('fresh ambient gateway fields take precedence independently of weather and device temperature',()=>{
  const rows=[
    {key:'设备温度 ℃',value:35,number:true,car:'V02'},
    {key:'环境温度 ℃',value:null,number:false,car:'V02'},
    {key:'湿度 %',value:'0',number:true,car:'V02'},
    {key:'光照辐照度 W/m²',value:716,number:true,car:'V07'}
  ];
  const result=readings(rows,parse(response(),now));
  assert.deepEqual(result.map(r=>r.value),[-9.3,'0',716]);
  assert.equal(result[0].estimated,true);
  assert.equal(result[1].source,'V02 上报');
  assert.deepEqual(readings(rows,null).map(r=>r.value),['—','0',716]);
});
