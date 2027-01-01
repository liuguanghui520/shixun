'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');

function setup(available=true){
  const window=Object.assign(new EventTarget(),{isSecureContext:true});
  const context=vm.createContext({window,navigator:{gpu:{requestAdapter(){}}},location:{origin:'http://127.0.0.1:8080'},
    AbortController,clearTimeout,setTimeout,fetch:async (url,opts)=>{
      if(url==='./tuanjie/available')return {ok:true,json:async()=>available};
      assert.equal(url,'./tuanjie/flow-f/webgpu.loader.js');
      assert.equal(opts.method,'HEAD');
      return {ok:available};
    }});
  for(const file of ['vue.global.prod.js','renderer.js'])
    vm.runInContext(fs.readFileSync(require.resolve('../'+file),'utf8'),context);
  return context;
}
const settle=()=>new Promise(resolve=>setImmediate(resolve));

test('no export, WebGPU unavailable or explicit Three.js keeps the interactive scene',async()=>{
  for(const reason of ['missing','unsupported','three']){
    const ctx=setup(reason!=='missing');
    if(reason==='unsupported')delete ctx.navigator.gpu;
    const r=ctx.stationRenderer(reason==='three'?'three':null);
    await settle();
    assert.equal(r.checking.value,false);
    assert.equal(r.engine.value,false);
    assert.equal(r.showShot('all'),false);
  }
});

test('camera selection, GPU loss and recovery reuse the dashboard and latest camera request',async t=>{
  const ctx=setup(),r=ctx.stationRenderer();
  await settle();
  assert.equal(r.engine.value,true);
  assert.equal(r.gpu.value,null);
  const calls=[];
  const player={stationCamera:name=>calls.push(name),stationPaused:value=>calls.push(value)};
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,source=player){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value:'device lost'}}));
  }
  signal('ready');
  await settle();
  assert.match(r.gpu.value,/WebGPU/);
  assert.equal(r.showShot('follow'),false);
  r.interactive(api=>api.camera('map'));
  r.interactive(api=>api.camera('follow'));
  await settle();
  assert.equal(calls.at(-1),true);
  const api={camera:name=>calls.push(name)};
  r.scene.value={contentWindow:{CSPBusiness:api}};
  r.ready('GPU')(r.bridge());
  assert.equal(calls.at(-1),'follow');
  assert.equal(r.showShot('all'),true);
  await settle();
  assert.deepEqual(calls.slice(-2),['site',false]);
  signal('fallback',{});
  assert.equal(r.engine.value,true);
  r.scene.value=null;
  signal('fallback');
  assert.equal(r.engine.value,false);
  assert.equal(r.reason.value,'device lost');
  r.ready('GPU')(api);
  assert.equal(calls.at(-1),'all');
  assert.equal(r.showShot('tower'),false);
});

test('Flow F takes the V02 follow view after the player announces pose support',async t=>{
  const ctx=setup(),r=ctx.stationRenderer('flow-f');
  await settle();
  assert.equal(r.initialShot,'all');
  assert.match(r.cinemaUrl,/\?build=flow-f$/);
  const calls=[];
  const player={stationCamera:name=>calls.push(name),stationPaused(){},stationFollow:pose=>calls.push(pose)};
  r.cinema.value=ctx.Vue.markRaw({contentWindow:player});
  t.after(()=>{r.cinema.value=null});
  await settle();
  function signal(event,source=player){
    ctx.window.dispatchEvent(Object.assign(new Event('message'),{source,origin:ctx.location.origin,
      data:{type:'tuanjie',event,value:'device lost'}}));
  }
  signal('ready');
  assert.equal(calls.at(-1),'site');
  signal('dashboard-ready',{});
  assert.equal(r.showShot('follow','V02'),false);
  signal('dashboard-ready');
  assert.equal(r.showShot('follow','V07'),false);
  assert.equal(r.showShot('follow','V02'),true);
  const pose={x:-8,y:-23,deg:240};
  r.followPose(pose);
  assert.deepEqual(calls.slice(-2),['dashboard-follow',pose]);
  signal('fallback');
  r.followPose({...pose,x:34});
  assert.equal(calls.at(-1),pose);
  const api={camera:name=>calls.push(name)};
  r.ready('GPU')(api);
  assert.equal(calls.at(-1),'follow');
});
