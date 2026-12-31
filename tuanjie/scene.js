'use strict';
// The player represents local geometry only. Telemetry and command receipts stay in the outer Vue app.
(() => {
  if(window===parent){
    location.replace('../'+location.search);
    return;
  }
  const notify=(event,value)=>parent.postMessage({type:'tuanjie',event,value},location.origin);
  const $ = id => document.getElementById(id);
  const canvas = $('station-gpu');
  const cars = Object.freeze({V02:'CAR_002', V07:'CAR_003', V10:'CAR_001'});
  const base = './0a907e23a13d93d4/';
  const times = [...document.querySelectorAll('[data-phase]')];
  let instance, ready = false, attached = false, closed = false, shown = false;
  let vehicle = 'V02', seq = 0, view = 'tower', phase = 1, activeVehicle = '';
  let observer, resizeTimer, startupTimer, controlFrame;
  let tierFactor = 1, slow = 0;
  function progress(value, text) {
    if (closed || shown) return;
    const p = Math.max($('bar').value, Math.min(100,Math.floor(value)));
    $('bar').value = p;
    $('step').textContent = text;
    $('percent').textContent = p+'%';
  }
  function send(method, value) {
    if (closed || !attached) return;
    try { instance.SendMessage('CarBridge', method, JSON.stringify(value)); }
    catch { lightweight('场景通信失败'); }
  }
  function closePlayer() {
    if (closed) return;
    closed = true;
    clearTimeout(startupTimer);
    clearTimeout(resizeTimer);
    cancelAnimationFrame(controlFrame);
    observer?.disconnect();
    try { Promise.resolve(instance?.Quit?.()).catch(()=>{}); } catch {}
  }
  function lightweight(reason) {
    if (closed) return;
    closePlayer();
    notify('fallback',reason);
  }
  $('skip').onclick = $('lite').onclick = () => lightweight('已选择轻量场景');
  addEventListener('pagehide', closePlayer, {once:true});

  function size(force=false) {
    if (closed || !canvas.clientWidth || !canvas.clientHeight) return;
    const w=canvas.clientWidth, h=canvas.clientHeight, tier=+$('tier').value;
    const limit = [0, 1800000, 3300000, 6200000][tier];
    const scale = tierFactor * Math.min([0,1.15,1.6,2][tier],Math.sqrt(limit/(w*h)),4096/w,4096/h);
    const width=Math.max(1,Math.round(w*scale)),height=Math.max(1,Math.round(h*scale));
    if (!force && width===canvas.width && height===canvas.height) return;
    instance?.Module?.setCanvasSize?.(width,height,false);
    if (canvas.width!==width) canvas.width=width;
    if (canvas.height!==height) canvas.height=height;
  }
  function scheduleSize() {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(()=>size(),100);
  }
  function lighting() {
    $('power').disabled = phase === 2;
    for (const btn of times) btn.setAttribute('aria-pressed',String(+btn.dataset.phase===phase));
    send('SetHelios',{phase,power:+$('power').value,facilities:$('facilities').checked});
  }
  function quality() {
    const strength=+$('reflectionStrength').value;
    send('ApplyQuality',{
      tier:+$('tier').value,reflections:strength>0,reflectionStrength:strength,
      shadows:$('shadows').checked,bloom:$('bloom').checked,ao:$('ao').checked,
      exposure:+$('exposure').value,lightAngle:0,coating:true,aa:true,
      hdrEnv:true,microDetail:true,contactBlur:true,dynamics:true
    });
  }
  function updateCamera() {
    $('more').value=view;
    if (!attached || closed) return;
    if (activeVehicle!==vehicle) {
      // Exit a previous inspection bay before changing the rig.
      if (activeVehicle) send('SetStation',{view:'normal',guide:false});
      activeVehicle=vehicle;
      send('ApplyState',{vehicleId:cars[vehicle],seq:++seq,speed:0,battery:0,temperature:0,
        headlight:true,leftDoor:false,rightDoor:false,engine:true,view:'orbit',
        night:false,online:false,source:'local'});
      send('SetRS',{vehicleId:cars[vehicle],wing:false,steer:0,camera:'normal',rearLeft:false,
        rearRight:false,tail:false,brush:false,arm:0,pan:0,tilt:0});
      send('SetField',{field:true,tour:false,aerial:false});
    }
    send('SetStation',{view,guide:false});
    // Display the six-axis rig at rest in a close-up, without simulating a real repair.
    if (view==='repair') {
      send('SetRepair',{op:'seek',time:6.3});
      send('SetRepair',{op:'camera',camera:'bed'});
    }
    lighting();
  }
  function select(id) {
    if (id==='repair') vehicle='V02';
    if (id==='work') vehicle='V10';
    view=id;
    updateCamera();
  }
  function panel(open) {
    $('panel').hidden=!open;
  }
  let paused=false;
  window.stationPaused=value=>{
    if(paused===value||!shown||closed)return;
    const runtime=instance.Module;
    if(!runtime?.pauseMainLoop||!runtime.resumeMainLoop)return;
    if(value)runtime.pauseMainLoop();
    else runtime.resumeMainLoop();
    paused=value;
  };
  window.stationCamera=id=>{panel(false);select(id)};
  window.stationLighting=()=>panel(true);
  $('close').onclick=()=>panel(false);
  addEventListener('keydown',e=>{
    if(e.key==='Escape'){
      if($('panel').hidden)parent.postMessage({type:'station',event:'escape'},location.origin);
      panel(false);
    }
  });
  canvas.addEventListener('pointerdown',()=>panel(false));
  for(const btn of times) btn.onclick=()=>{phase=+btn.dataset.phase;lighting();};
  $('more').onchange=e=>select(e.target.value);
  $('panel').oninput=e=>{
    if(e.target.id==='tier'){ tierFactor=1;slow=0;scheduleSize(); }
    cancelAnimationFrame(controlFrame);
    controlFrame=requestAnimationFrame(()=>{quality();lighting();});
  };
  $('reset').onclick=()=>{
    for(const el of $('panel').querySelectorAll('input')) {
      if(el.type==='checkbox') el.checked=el.defaultChecked;
      else el.value=el.defaultValue;
    }
    $('tier').value='3';tierFactor=1;slow=0;quality();lighting();scheduleSize();
  };

  function listen(type,receive) {
    window.addEventListener(type,e=>{
      if (!closed && e.detail?.canvasId===canvas.id) receive(e.detail);
    });
  }
  function reveal(optics) {
    if(!attached || shown || !optics || optics.phase!==phase || closed) return;
    progress(100,'就绪');shown=true;
    clearTimeout(startupTimer);
    $('loading').hidden=true;
    notify('ready');
    canvas.dataset.renderer='tuanjie-webgpu';
  }
  function connect() {
    if(!ready || !instance || attached || closed) return;
    try {
      attached=true;size(true);quality();updateCamera();
      progress(98,'正在生成镜场光影');
    } catch { lightweight('场景通信失败'); }
  }
  listen('car-ready',d=>{
    if(String(d.api).toLowerCase()!=='webgpu') return lightweight('引擎未启用 WebGPU');
    ready=true;connect();
  });
  listen('car-device-lost',()=>lightweight('图形设备中断'));
  listen('car-helios',d=>{
    canvas.dataset.phase=String(d.phase);reveal(d);
  });
  listen('car-applied',d=>{canvas.dataset.vehicle=d.vehicleId;});
  listen('car-metrics',d=>{
    if(!attached || !Number.isFinite(d.fps)) return;
    if(shown && !document.hidden && d.fps>0) {
      slow=d.fps<22?slow+1:0;
      if(slow>=4 && tierFactor>.6) {
        slow=0;tierFactor=Math.max(.6,tierFactor-.15);scheduleSize();
      }
    }
  });
  async function boot() {
    if (!window.isSecureContext || !navigator.gpu?.requestAdapter)
      return lightweight('WebGPU 不可用');
    startupTimer=setTimeout(()=>lightweight('启动超时'),90000);
    try {
      const adapter=await navigator.gpu.requestAdapter();
      if (closed) return;
      if (!adapter) return lightweight('显卡不可用');
      progress(3,'正在加载团结引擎');
      await new Promise((resolve,reject)=>{
        const script=document.createElement('script');
        script.onload=resolve;script.onerror=reject;script.src=base+'webgpu.loader.js';
        document.head.append(script);
      });
      if (closed) return;
      size();
      observer=new ResizeObserver(scheduleSize);observer.observe(canvas);
      const player=await window.createTuanjieInstance(canvas,{
        dataUrl:base+'webgpu.data',frameworkUrl:base+'webgpu.framework.js',codeUrl:base+'webgpu.wasm',
        streamingAssetsUrl:base+'StreamingAssets',companyName:'CarTwin',productName:'Car',productVersion:'1.0',
        matchWebGLToCanvasSize:false,
        showBanner(message,kind) {
          if(kind==='error') lightweight('引擎初始化失败');
        }
      },v=>progress(3+v*93,v>.88?'正在装配光热电站':'正在加载三维资源'));
      if(closed) { await player.Quit?.();return; }
      instance=player;connect();
    } catch {
      lightweight('团结引擎资源加载失败');
    }
  }
  boot();
})();
