'use strict';

// The dashboard and the same-origin scene receive keyboard events separately.
function bindDriveKeys(frame,keyboard,drive){
  const controller=new AbortController(),options={signal:controller.signal};
  const held=new Set();
  let move=0,turn=0,last=0;
  const keys={
    KeyW:'up',ArrowUp:'up',KeyS:'down',ArrowDown:'down',
    KeyA:'left',ArrowLeft:'left',KeyD:'right',ArrowRight:'right'
  };
  const editing=target=>target?.isContentEditable||target?.closest?.('input,textarea,select,dialog,[role="textbox"]');
  function stop(){
    held.clear();
    move=turn=0;
    keyboard.value='';
  }
  // Integrate the part of a frame before a key change, including short taps.
  function step(){
    const now=performance.now();
    if((move||turn)&&now>last&&!document.hidden)drive(move,turn,Math.min(.1,(now-last)/1000));
    last=now;
  }
  function update(){
    step();
    if(!held.size)return stop();
    const down=new Set([...held].map(code=>keys[code]));
    move=down.has('up')-down.has('down');
    turn=down.has('right')-down.has('left');
    keyboard.value=['后退','','前进'][move+1]+['左转','','右转'][turn+1]||'停车';
  }
  function keydown(e){
    if(!Object.hasOwn(keys,e.code)||e.defaultPrevented||e.isComposing||e.ctrlKey||e.metaKey||e.altKey||
      document.hidden||editing(e.target))return;
    e.preventDefault();
    if(e.repeat||held.has(e.code))return;
    held.add(e.code);
    update();
  }
  function listen(win){
    win.addEventListener('keydown',keydown,options);
    win.addEventListener('keyup',e=>{if(held.delete(e.code))update()},options);
    win.addEventListener('focusin',e=>{if(editing(e.target))stop()},options);
    win.addEventListener('blur',stop,options);
    win.addEventListener('pagehide',stop,options);
  }
  listen(window);
  listen(frame.contentWindow);
  frame.addEventListener('load',()=>{stop();listen(frame.contentWindow)},options);
  document.addEventListener('visibilitychange',stop,options);
  return {step,dispose(){stop();controller.abort()}};
}
if(typeof module!=='undefined')module.exports=bindDriveKeys;
