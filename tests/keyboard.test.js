'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const bindDriveKeys=require('../keyboard');

function setup(t){
  global.window=new EventTarget();
  global.document=new EventTarget();
  const frame=new EventTarget(),scene=frame.contentWindow=new EventTarget();
  const keyboard={value:''},moves=[];
  let now=0;
  t.mock.method(performance,'now',()=>now);
  const keys=bindDriveKeys(frame,keyboard,(...delta)=>moves.push(delta));
  t.after(()=>{keys.dispose();delete global.window;delete global.document});
  function key(code,type='keydown',target=window,extra={}){
    const e=Object.assign(new Event(type,{cancelable:true}),{code,...extra});
    target.dispatchEvent(e);
    return e.defaultPrevented;
  }
  function step(ms=16){now+=ms;keys.step()}
  return {key,step,scene,keyboard,moves,keys};
}

test('a held key drives every frame without relying on OS repeat, including in the scene',t=>{
  const {key,step,scene,moves,keyboard}=setup(t);
  assert.ok(key('KeyW'));
  step();step();
  key('ArrowLeft','keydown',scene);
  step(32);
  key('KeyW','keyup',scene);
  step();
  key('ArrowLeft','keyup',scene);
  step();
  assert.equal(keyboard.value,'');
  assert.deepEqual(moves,[[1,0,.016],[1,0,.016],[1,-1,.032],[0,-1,.016]]);
});

test('opposing keys cancel and equivalent keys remain independent',t=>{
  const {key,step,moves}=setup(t);
  key('KeyS');key('ArrowDown');key('ArrowUp');step();
  key('KeyS','keyup');key('ArrowUp','keyup');key('KeyD');step();
  key('KeyA');step();
  key('ArrowRight');key('KeyA','keyup');key('KeyD','keyup');step();
  assert.deepEqual(moves,[[-1,1,.016],[-1,0,.016],[-1,1,.016]]);
});

test('focus loss, editing and unbinding clear keys, and shortcuts are ignored',t=>{
  const {key,step,scene,keys,moves}=setup(t);
  for(const [target,event] of [[scene,'blur'],[window,'blur'],[document,'visibilitychange'],[window,'focusin']]){
    key('KeyA');
    target.isContentEditable=event==='focusin';
    target.dispatchEvent(new Event(event));
    key('KeyA','keydown',window,{repeat:true});
    step();
  }
  assert.equal(key('ArrowUp'),false);
  window.isContentEditable=false;
  assert.equal(key('KeyW','keydown',window,{ctrlKey:true}),false);
  key('ArrowRight');
  keys.dispose();
  assert.equal(key('ArrowDown','keydown',scene),false);
  step();
  assert.deepEqual(moves,[]);
});
