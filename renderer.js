'use strict';

// The exported player has fixed camera presets, not the dashboard's live coordinates.
const stationShots={panorama:'tower',all:'site',tower:'tower'};
async function playerAvailable(preference){
  if(preference==='three'||!window.isSecureContext||!navigator.gpu?.requestAdapter)return false;
  const controller=new AbortController(),timeout=setTimeout(()=>controller.abort(),3000);
  try{
    const response=await fetch('./tuanjie/available',{cache:'no-store',signal:controller.signal});
    if(response.ok)return await response.json()===true;
    // A static deployment may only provide the exported files.
    if(response.status===404){
      const loader=await fetch('./tuanjie/0a907e23a13d93d4/webgpu.loader.js',{method:'HEAD',signal:controller.signal});
      return loader.ok;
    }
  }catch{
    // The built-in scene is usable even if discovery failed.
  }finally{clearTimeout(timeout)}
  return false;
}

function stationRenderer(preference){
  const {ref,computed,watch}=Vue;
  const scene=ref(null),cinema=ref(null),checking=ref(true),available=ref(false);
  const engine=ref(false),playerReady=ref(false),reason=ref(''),threeGpu=ref(null);
  const gpu=computed(()=>engine.value?(playerReady.value?'团结引擎 · WebGPU':null):threeGpu.value);
  const activeFrame=computed(()=>engine.value?cinema.value:scene.value);
  const bridge=()=>!engine.value&&threeGpu.value!==null?scene.value?.contentWindow?.CSPBusiness:null;
  let shot='panorama',pending=null;
  playerAvailable(preference).then(found=>{
    available.value=found;
    engine.value=found&&checking.value;
    checking.value=false;
    if(!found&&preference==='tuanjie')reason.value='未检测到团结构建或 WebGPU 不可用';
  });
  function showShot(name){
    if(!available.value||!Object.hasOwn(stationShots,name))return false;
    pending=null;
    shot=name;
    engine.value=true;
    if(playerReady.value)cinema.value.contentWindow.stationCamera(stationShots[name]);
    return true;
  }
  // Keep only the latest camera request while the interactive scene starts.
  function interactive(action){
    checking.value=false;
    engine.value=false;
    const api=bridge();
    if(api)action?.(api);
    else if(action)pending=action;
  }
  function ready(value){
    threeGpu.value=value;
    const action=pending;
    pending=null;
    return action;
  }
  watch([engine,playerReady],([active,ready])=>{
    if(ready)cinema.value?.contentWindow.stationPaused(!active);
  },{flush:'post'});
  watch(scene,()=>{threeGpu.value=null},{flush:'sync'});
  function fallback(message){
    reason.value=message;
    available.value=false;
    if(engine.value)interactive(api=>api.camera(shot));
  }
  watch(cinema,(frame,_,cleanup)=>{
    playerReady.value=false;
    if(!frame)return;
    const timer=setTimeout(()=>fallback('团结引擎启动超时'),95000);
    function receive(e){
      if(e.origin!==location.origin||e.source!==frame.contentWindow||e.data?.type!=='tuanjie')return;
      if(e.data.event==='fallback')fallback(e.data.value);
      if(e.data.event==='ready'){
        clearTimeout(timer);
        playerReady.value=true;
        if(engine.value)showShot(shot);
      }
    }
    window.addEventListener('message',receive);
    cleanup(()=>{clearTimeout(timer);window.removeEventListener('message',receive)});
  });
  return {scene,cinema,checking,available,engine,activeFrame,gpu,reason,bridge,ready,showShot,interactive};
}
