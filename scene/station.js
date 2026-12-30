'use strict';
(()=>{
const $=id=>document.getElementById(id)
let site=window.CSP_SITE&&{...window.CSP_SITE,items:window.CSP_SITE.items.map(o=>o.kind==='car'?{...o}:o)}
if(site&&new URLSearchParams(location.search).has('fleet')){
 const units=Patrol.roster(site)
 site.items=[...site.items.filter(o=>o.kind!=='car'),...units]
 site.vehicleIds=Object.fromEntries(units.map(o=>[o.id,o.asset]))
}
$('scene').insertAdjacentHTML('beforeend','<div id="detailState" hidden></div><button id="armView" hidden>02 货斗特写</button>')
const paths={menu:'M3 5h18M3 12h18M3 19h18',help:'M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4 3q-1 .5-1 2M12 17h.01',box:'M3 6.5L12 2l9 4.5v11L12 22l-9-4.5zM3 6.5l9 5 9-5M12 11.5V22',map:'M3 5l6-2 6 3 6-2v15l-6 2-6-3-6 2zM9 3v15M15 6v15',close:'M6 6l12 12M6 18L18 6',go:'M5 12h14m-6-6 6 6-6 6',search:'M17.5 10.5a7 7 0 1 0-14 0a7 7 0 1 0 14 0M16 16l5 5',target:'M20 12a8 8 0 1 1-16 0a8 8 0 1 1 16 0M12 1v5M12 18v5M1 12h5M18 12h5',cross:'M20 6V4H4v16h2M9 20h11V9M8 12h8M12 8v8',home:'M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10',plus:'M5 12h14M12 5v14',minus:'M5 12h14',stack:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',expand:'M8 4H4v4M16 4h4v4M4 16v4h4M20 16v4h-4',
 tower:'M6 21h12M8 21l2-13h4l2 13M8 4h8v4H8zM12 1v3',camera:'M3 7h4l2-3h6l2 3h4v13H3z M16 13a4 4 0 1 1-8 0a4 4 0 1 1 8 0',
 facility:'M3 21h18M5 21V6l7-3v18m0-12 7 2v10M8 9v1m0 3v1m7 0v2',bolt:'M14 2L4 14h7l-1 8 10-12h-7z',car:'M4 10l2-6h12l2 6M3 10h18v8H3zM5 18v2m14-2v2M6 14h2m8 0h2',mirror:'M5 3h16l-3 12H2zM4 9h15M13 3l-3 12m1 0v5m-4 0h8',drop:'M12 2Q5 10 5 14a7 7 0 1 0 14 0Q19 10 12 2M8.5 14q0 3 3 3',repair:'M14 11l-8 9a2 2 0 0 1-3-3l9-8a6 6 0 0 1 7-7l-4 4 3 3 4-4a6 6 0 0 1-8 6z',pin:'M12 22S4 14 4 9a8 8 0 0 1 16 0c0 5-8 13-8 13M15 9a3 3 0 1 1-6 0a3 3 0 1 1 6 0',copy:'M8 8h12v13H8zM4 16H3V3h12v2'}
const icon=k=>'<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+paths[k]+'"/></svg>'
document.querySelectorAll('[data-icon]').forEach(el=>el.insertAdjacentHTML('afterbegin',icon(el.dataset.icon)))
if(!site||site.mirrors.length!==25594){$('loading').textContent='全站数据没有载入，请检查 site-data.js。';return}
const list=site.items.filter(o=>o.kind==='car'||o.kind==='facility')
const cars=list.filter(o=>o.kind==='car'),plants=list.filter(o=>o.kind==='facility')
const roads=site.items.filter(o=>o.kind==='road'||o.kind==='ring')
const layers={facility:true,car:true,mirror:true,road:true,pin:true}
// Source convention from Map2D/Source/draw.js. Axes and normal are in East, North, Up.
const sunNorm=Math.hypot(.69,1,-1.04)
const frames=site.mirrors.map(([e,n])=>{
 const d=Math.hypot(e,n,228.5)
 let nx=.69/sunNorm-e/d,ny=-1.04/sunNorm-n/d,nz=1/sunNorm+228.5/d
 const len=Math.hypot(nx,ny,nz)
 nx/=len;ny/=len;nz/=len
 const a=Math.hypot(nx,ny)||1,rx=-ny/a,ry=nx/a
 return {nx,ny,nz,rx,ry,cx:e+nx*.35,cy:n+ny*.35}
})
const byID=new Map(list.map(o=>[o.id,o]))
const fmt=n=>Number(n.toFixed(5)).toString(), mid=i=>'H'+String(i).padStart(5,'0')
function get(id){
 if(byID.has(id))return byID.get(id)
 if(!/^H\d{5}$/.test(id))return
 const row=site.mirrors[+id.slice(1)]
 if(row)return{id,kind:'mirror',name:id==='H00000'?'试验镜位':'定日镜',x:row[0],y:row[1],ring:row[2],sector:row[3]}
}
const canvas=$('map'),ctx=canvas.getContext('2d'),world=$('world'),view=$('viewport')
let mode='space',space=null,chosen=null,zone='all',dirty=false,failed=false
let width=1,height=1,scale=1,toastTimer,range=0,viewReady=false
const cam={x:0,y:0,k:.3}
let planFlight=null
function flyTo(move,animate=window.CSPBusiness?.state.motion!==false){
 const start=animate&&(mode==='space'?space?.snapshot():{...cam})
 planFlight=null
 move()
 if(mode==='space')return space?.fly(start)
 if(!start||matchMedia('(prefers-reduced-motion: reduce)').matches)return
 const end={...cam},distance=Math.hypot(end.x-start.x,end.y-start.y)
 planFlight={start,end,path:cameraPath(distance,height/start.k,height/end.k)}
 Object.assign(cam,start)
 patch()
}
function advancePlan(){
 if(!planFlight)return
 const {start,end,path}=planFlight,{k,lift}=path()
 cam.x=start.x+(end.x-start.x)*k
 cam.y=start.y+(end.y-start.y)*k
 cam.k=1/((1-k)/start.k+k/end.k+lift/height)
 if(k===1)planFlight=null
 else patch()
}
function follow(x,y){
 if(mode==='space')space.follow(x,y)
 else if(planFlight)Object.assign(planFlight.end,{x,y})
 else fit(x,y,cam.k)
}
let bounds=null
const centerX=()=>(bounds?.width??width)/2
const centerY=()=>bounds?bounds.top+bounds.height/2:height/2
const project=(x,y)=>[centerX()+(x-cam.x)*cam.k,centerY()-(y-cam.y)*cam.k]
const locate=(x,y)=>[cam.x+(x-centerX())/cam.k,cam.y-(y-centerY())/cam.k]
const clamp=(x,min,max)=>Math.min(Math.max(x,min),max)
const readpoint=(x,y)=>mode==='plan'?locate(x,y):space?.locate(x,y)
function patch(){if(!dirty){dirty=true;requestAnimationFrame(paint)}}
function notify(text){clearTimeout(toastTimer);$('toast').textContent=text;$('toast').hidden=false;toastTimer=setTimeout(()=>$('toast').hidden=true,3300)}
function setFrame(next){
 if(!bounds&&!next)return
 bounds=next
 if(mode==='space')space?.setFrame(bounds)
 if(zone&&viewReady)show(zone,false)
 patch()
}
function resize(){
 width=view.clientWidth;height=view.clientHeight;scale=Math.min(devicePixelRatio||1,2)
 canvas.width=Math.round(width*scale);canvas.height=Math.round(height*scale)
 if(space&&mode==='space')space.resize(bounds)
 if(zone&&viewReady)show(zone,false)
 patch()
}
function fit(x,y,k){cam.x=clamp(x,-1300,1300);cam.y=clamp(y,-1300,1300);cam.k=clamp(k,.057,90);patch()}
function tile(x,y,w,h){fit(x,y,Math.min((bounds?.width??width)/w,(bounds?.height??height)/h))}
function show(key,clear=true){
 if(clear)select(null)
 zone=key
 if(mode==='space')space?.preset(key)
 else if(key==='all')tile(0,-85,2260,2580)
 else if(key==='center')tile(0,0,390,348)
 else if(key==='south')tile(0,-180,280,285)
 else tile(1,-178,30,32)
 patch()
}
function focus(o){
 if(!o)return
 zone=''
 if(mode==='space')space?.focus(o)
 else {
  const b=site.shapes[o.asset]?.bbox
  const d=o.kind==='mirror'?31:o.kind==='car'?Math.max(7,(b[3]-b[1])*3):Math.max(60,Math.max(b[2]-b[0],b[3]-b[1])*2)
  tile(o.x,o.y,d,d)
 }
 patch()
}
function zoom(factor,px=centerX(),py=centerY()){
 planFlight=null
 zone=''
 if(mode==='space')space?.zoom(1/factor)
 else {
  const [x,y]=locate(px,py),k=clamp(cam.k*factor,.057,90)
  fit(x+(cam.x-x)*cam.k/k,y+(cam.y-y)*cam.k/k,k)
 }
 patch()
}
function switchView(next){
 if(mode===next)return
 if(next==='space'&&!space){notify(failed?'三维渲染不可用，请用支持 WebGL 2 的浏览器打开。':'正在装配三维模型');return}
 fingers.clear();down=null;planFlight=null
 const center=mode==='plan'?[cam.x,cam.y,height/cam.k]:space?.center()||[0,0,2100]
 mode=next
 canvas.hidden=mode!=='plan';world.hidden=!canvas.hidden
 space?.setActive(mode==='space')
 for(const key of ['space','plan'])$(key).setAttribute('aria-pressed',String(mode===key))
 if(mode==='space')space.resize(bounds)
 if(chosen)focus(chosen)
 else if(zone)show(zone,false)
 else if(mode==='plan')fit(center[0],center[1],height/center[2])
 else space.look(center[0],center[1],1,center[2]/.8)
 patch()
}
function roads2d(){
 for(const o of roads){
  ctx.beginPath()
  if(o.kind==='ring')ctx.arc(...project(o.x,o.y),o.r*cam.k,0,Math.PI*2)
  else o.pts.forEach(([x,y],i)=>ctx[i?'lineTo':'moveTo'](...project(x,y)))
  ctx.strokeStyle='#a4b9ba';ctx.lineWidth=Math.max(1.5,cam.k*(o.w+1));ctx.stroke()
  ctx.strokeStyle=o.id==='R01'?'#f8d791':'#fff';ctx.lineWidth=Math.max(.65,cam.k*o.w);ctx.stroke()
 }
}
function planDraw(){
 ctx.setTransform(scale,0,0,scale,0,0)
 ctx.fillStyle='#e8f0ee';ctx.fillRect(0,0,width,height)
 const k=cam.k,step=[.5,1,2,5,10,20,50,100,200,500,1000,2000].find(n=>n*k>=65)||2000
 const [min,top]=locate(0,0),[max,bot]=locate(width,height)
 ctx.lineWidth=1;ctx.strokeStyle='#d3e2de';ctx.fillStyle='#71878a';ctx.font='11px Consolas'
 for(let x=Math.ceil(min/step)*step;x<=max;x+=step){
   const [px]=project(x,0);ctx.beginPath();ctx.moveTo(px,0);ctx.lineTo(px,height);ctx.stroke()
   ctx.fillText(fmt(x),px+4,height-43)
 }
 for(let y=Math.ceil(bot/step)*step;y<=top;y+=step){
   const py=project(0,y)[1];ctx.beginPath();ctx.moveTo(0,py);ctx.lineTo(width,py);ctx.stroke()
   ctx.fillText(fmt(y),6,py-5)
 }
 if(layers.road)roads2d()
 if(layers.mirror){
  for(let i=0;i<site.mirrors.length;i++){
    const [e,n,ring]=site.mirrors[i]
    if(e<min-5||e>max+5||n<bot-5||n>top+5)continue
    const {cx,cy,rx,ry,nz}=frames[i]
    const [x,y]=project(cx,cy),w=6*k,h=5*k*nz
    ctx.fillStyle=ring%2?'#396c75':'#548c94'
    if(k<.46){const side=Math.max(1,5*k);ctx.fillRect(x-side/2,y-side/2,side,side);continue}
    ctx.save();ctx.translate(x,y);ctx.transform(rx,-ry,ry,rx,0,0)
    ctx.fillRect(-w/2,-h/2,w,h)
    if(k>=3){
      ctx.strokeStyle='#bee2da';ctx.lineWidth=.65;ctx.beginPath()
      for(let j=-1;j<=1;j++){
        ctx.moveTo(-w/2,j*h/4);ctx.lineTo(w/2,j*h/4)
        ctx.moveTo(j*w/4,-h/2);ctx.lineTo(j*w/4,h/2)
      }
      ctx.stroke()
    }
    ctx.restore()
    if(layers.pin&&k>=7){
      ctx.fillStyle='#25474a';ctx.textAlign='center'
      ctx.fillText(mid(i),x,y+(w*Math.abs(ry)+h*Math.abs(rx))/2+12);ctx.textAlign='start'
    }
  }
 }
 for(const o of list)if(layers[o.kind]&&!o.tripHidden){
  ctx.save();ctx.translate(...project(o.x,o.y));ctx.rotate(o.deg*Math.PI/180)
  ctx.fillStyle=o.kind==='car'?'#f0a733':o.id==='T01'?'#ed8a36':'#6a9499';ctx.strokeStyle='#284852';ctx.lineWidth=1
  for(const poly of site.shapes[o.asset].polys){
   ctx.beginPath();poly.forEach(([x,y],i)=>ctx[i?'lineTo':'moveTo'](x*k,-y*k));ctx.closePath();ctx.fill();ctx.stroke()
  }
  if(o.kind==='car'&&k<2){ctx.beginPath();ctx.arc(0,0,3.5,0,Math.PI*2);ctx.fill();ctx.stroke()}
  ctx.restore()
 }
 if(chosen){
  const b=site.shapes[chosen.asset]?.bbox,r=b?Math.hypot(b[2]-b[0],b[3]-b[1])*.55:4.2
  ctx.strokeStyle='#e58117';ctx.lineWidth=2.7;ctx.beginPath();ctx.arc(...project(chosen.x,chosen.y),Math.max(9,r*k),0,Math.PI*2);ctx.stroke()
 }
 const x=width-24-step*k,y=height-46
 ctx.fillStyle='#e8f0ee';ctx.fillRect(x-6,y-20,step*k+13,28)
 ctx.fillStyle='#324e53';ctx.fillRect(x,y,step*k,2);ctx.fillRect(x,y-4,1,5);ctx.fillRect(x+step*k,y-4,1,5);ctx.fillText(step+' m',x,y-7)
}
function planHit(x,y){
 let found=null,dmin=12
 for(const o of [...list].reverse())if(layers[o.kind]&&!o.tripHidden){
   const [px,py]=project(o.x,o.y),d=Math.hypot(x-px,y-py)
   const [a,b,c,d2]=site.shapes[o.asset].bbox
   const r=-o.deg*Math.PI/180,dx=(x-px)/cam.k,dy=(y-py)/cam.k
   const X=dx*Math.cos(r)-dy*Math.sin(r),Y=-dx*Math.sin(r)-dy*Math.cos(r)
   if(X>=a&&X<=c&&Y>=b&&Y<=d2)return o.id
   if(d<dmin){dmin=d;found=o.id}
 }
 if(found&&get(found)?.kind==='car')return found
 if(layers.mirror)for(let i=0;i<site.mirrors.length;i++){
   const [e,n]=site.mirrors[i],[px,py]=project(e,n)
   const d=Math.hypot(px-x,py-y)
   if(d<=4.5*cam.k){
     const {cx,cy,rx,ry,nz}=frames[i],[a,b]=locate(x,y)
     if(Math.abs((a-cx)*rx+(b-cy)*ry)<=3&&Math.abs((b-cy)*rx-(a-cx)*ry)<=2.5*nz)return mid(i)
   }
   if(d<dmin){dmin=d;found=mid(i)}
 }
 return found
}


const test=get('H00000'),edge=get('H25593')
const sign=o=>({T01:'tower',I01:'bolt',G01:'car',Y01:'bolt'}[o.id]||o.kind)
const items=arr=>arr.map(o=>'<button class="item" data-id="'+o.id+'">'+icon(sign(o))+o.name+'<small>'+o.id+'</small></button>').join('')
const group=(name,n,arr)=>'<div class="group"><h3>'+name+'<b>'+n+'</b></h3>'+items(arr)+'</div>'
$('tree').innerHTML=group('中央厂区',6,plants.slice(0,6))+group('车辆',cars.length,cars)+group('定日镜场','25,594',[test,{...edge,name:'外圈镜位'}])+
 '<details class="group"><summary>升压站设备<b>6</b></summary>'+items(plants.slice(6))+'</details>'
$('armView').onclick=()=>{if(space&&mode==='space')flyTo(()=>{jump('V02');space.armView()})}
const info=$('info'),matches=$('matches'),query=$('query')
function drawer(open){$('side').classList.toggle('open',open);$('shade').hidden=!open}
function pair(k,v){return '<div class="pair">'+k+'<strong>'+v+'</strong></div>'}
function select(o){
 chosen=o||null
 info.hidden=!chosen
 document.querySelectorAll('#tree .item').forEach(el=>el.classList.toggle('active',el.dataset.id===o?.id))
 if(!o){info.replaceChildren();window.CSPBusiness?.selected(null);patch();return}
 layers[o.kind]=true;$('layer-'+o.kind).checked=true
 const extra=o.kind==='mirror'?pair('镜场位置',o.ring?'第 '+o.ring+' 排 · 扇区 '+(o.sector+1):'南侧独立试验位'):
  o.kind==='car'?pair('模型编号',site.vehicleIds[o.id])+pair('朝向角',o.deg+'°'):''
 info.innerHTML='<div class="row"><span class="badge">'+o.id+'</span><h2>'+o.name+'</h2><button class="plain" id="deselect" aria-label="取消选择">'+icon('close')+'</button></div>'+
  pair('东 E',o.x+' m')+pair('北 N',o.y+' m')+extra+
  '<div class="actions"><button id="refocus" class="focus">'+icon('target')+'聚焦</button><button id="copy">'+icon('copy')+'复制编号</button></div>'
 $('deselect').onclick=()=>select(null)
 $('refocus').onclick=()=>flyTo(()=>focus(o))
 $('copy').onclick=async()=>{
  try{await navigator.clipboard.writeText(o.id);notify('已复制 '+o.id)}
  catch{const r=document.createRange();r.selectNodeContents(info.querySelector('.badge'));const s=getSelection();s.removeAllRanges();s.addRange(r);notify('已选中编号，请手动复制')}
 }
 window.CSPBusiness?.selected(o)
 patch()
}
function jump(id){
 const o=get(id)
 if(!o)return
 drawer(false);matches.hidden=true;query.value='';query.blur();$('layerPanel').hidden=true
 select(o);focus(o)
}
const locateDevice=id=>flyTo(()=>jump(id))
function find(){
 const q=query.value.trim().toUpperCase()
 if(!q)return []
 if(/^H?\d{1,5}$/.test(q))return [get(mid(Number(q.replace('H',''))))].filter(Boolean)
 return [...list,test,edge].filter(o=>o.id.includes(q)||o.name.includes(q)||site.vehicleIds[o.id]?.includes(q)||o.asset?.toUpperCase().includes(q))
}
function suggest(){
 matches.hidden=!query.value.trim()
 const results=find()
 matches.innerHTML=results.length?items(results):'<p>找不到该对象。请用 H00000 至 H25593、设施名或车辆编号搜索。旧版编号尚未映射。</p>'
}
query.oninput=query.onfocus=suggest
$('search').onsubmit=e=>{e.preventDefault();const result=find()[0];if(result)locateDevice(result.id);else suggest()}
for(const el of [$('tree'),matches])el.onclick=e=>locateDevice(e.target.closest('[data-id]')?.dataset.id)
$('quick').onclick=e=>{const key=e.target.closest('button')?.dataset.view;if(key)flyTo(()=>show(key))}
$('layers').onclick=()=>{$('layerPanel').hidden=!$('layerPanel').hidden}
for(const [k,name] of Object.entries({facility:'厂区与设备',car:'车辆',mirror:'定日镜',road:'道路',pin:'名称标注'})){
 const box=document.createElement('input'),label=document.createElement('label')
 box.id='layer-'+k;box.type='checkbox';box.checked=layers[k]
 box.onchange=()=>{layers[k]=box.checked;if(!box.checked&&chosen?.kind===k)select(null);patch()}
 label.append(box,name);$('layerPanel').append(label)
}
for(const key of ['space','plan'])$(key).onclick=()=>switchView(key)
$('plus').onclick=()=>zoom(1.5);$('minus').onclick=()=>zoom(1/1.5)
$('north').onclick=()=>{if(mode==='space'){zone='';flyTo(()=>space?.north())}else notify('二维图纸上方为正北')}
$('target').onclick=()=>flyTo(()=>chosen?focus(chosen):show('all'))
$('help').onclick=()=>$('guide').showModal();$('close').onclick=()=>$('guide').close()
$('version').textContent=site.version
$('full').onclick=async()=>{
 try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen()}
 catch{notify('当前浏览器不支持全屏显示')}
}
$('drawer').onclick=()=>drawer(true);$('hide').onclick=$('shade').onclick=()=>drawer(false)
document.addEventListener('pointerdown',e=>{
 if(!e.target.closest('#matches,#search'))matches.hidden=true
 if(!e.target.closest('#layers,#layerPanel'))$('layerPanel').hidden=true
})
document.addEventListener('keydown',e=>{
 if(e.key!=='Escape'||document.querySelector('dialog[open]'))return
 if(!matches.hidden)matches.hidden=true
 else if(!$('shade').hidden)drawer(false)
 else if(!$('layerPanel').hidden)$('layerPanel').hidden=true
 else select(null)
})
const pins=new Map()
function drawPins(){
 const used=[],visible=new Set()
 const all=window.CSPBusiness?.state.fleetMode?[]:chosen?[chosen,...list,test]:[...list,test]
 for(const o of all){
   if(o.tripHidden||o.tripCar||o.id===$('routeInk')?.dataset.target)continue
   const active=chosen?.id===o.id
   if(visible.has(o.id)||!layers[o.kind]||(!active&&!layers.pin))continue
   if(!active&&range>780&&o.id!=='T01')continue
   const z=({T01:235,I01:19,G01:7,O01:7,W01:6,Y01:12,V02:2,V10:3.3,V07:1}[o.id]??(o.kind==='mirror'?4.2:5))
   const [x,y]=mode==='space'?space.project(o.x,o.y,z):project(o.x,o.y)
   const name=o.kind==='mirror'?o.id:active?o.id+' · '+o.name:o.name
   const half=name.length*6+9
   if(y<42||y>height-34||x<half||x>width-half)continue
   if(y<108&&x<380||y<112&&x>width-93||x>width-68&&Math.abs(y-height/2)<137)continue
   if(used.some(([X,Y,W])=>Math.abs(Y-y)<43&&Math.abs(X-x)<W+half+8))continue
   used.push([x,y,half]);visible.add(o.id)
   if(!pins.has(o.id)){
     const pin=document.createElement('button');pin.className='pin';pin.onclick=()=>locateDevice(o.id)
     $('labels').append(pin);pins.set(o.id,pin)
   }
   const pin=pins.get(o.id)
   pin.textContent=name;pin.classList.toggle('active',active)
   pin.style.left=x+'px';pin.style.top=y+'px'
 }
 for(const [id,pin] of pins)if(!visible.has(id)){pin.remove();pins.delete(id)}
}
let pointer=null
function readout(){
 const p=pointer?readpoint(...pointer):chosen?[chosen.x,chosen.y]:mode==='plan'?[cam.x,cam.y]:space?.center()
 const tag=pointer?'地面':chosen?chosen.id:'中心'
 $('coords').textContent=p?tag+'   E '+p[0].toFixed(2)+'    N '+p[1].toFixed(2)+' m':'—'
}
function paint(){
 dirty=false
 if(!viewReady||!width||!height)return
 let angle=0
 if(mode==='space'){
   let state
   try{state=space.draw(chosen,layers)}catch(err){fallback(err);return}
   angle=state.angle;range=state.range
   world.dataset.count=layers.mirror?state.mirrors:0
 }else{advancePlan();planDraw();range=height/cam.k}
 $('armView').hidden=mode!=='space'
 if(mode!=='space')$('detailState').hidden=true
 drawPins();readout()
 $('north').style.transform='rotate('+angle+'rad)'
 window.CSPBusiness?.paint(layers,(o,z=4.5)=>mode==='space'?space.project(o.x,o.y,z):project(o.x,o.y),width,height,chosen)
 $('hint').textContent=mode==='plan'?'拖动平移　滚轮缩放　双击聚焦':'左键旋转　右键平移　滚轮缩放　双击聚焦'
 $('state').textContent=failed?'二维模式':'25,594 个镜位'
 for(const btn of $('quick').querySelectorAll('button'))btn.classList.toggle('active',btn.dataset.view===zone)
}


const fingers=new Map()
let down=null
function point(e){
 const rect=view.getBoundingClientRect()
 return [e.clientX-rect.left,e.clientY-rect.top]
}
function hit(e,move){
 if(!viewReady)return
 const p=point(e)
 const id=mode==='plan'?planHit(...p):space.pick(...p)
 const o=get(id)
 select(o)
 if(o&&move)flyTo(()=>focus(o))
}
function spread(){
 const [[x,y],[a,b]]=fingers.values()
 return [Math.hypot(x-a,y-b),(x+a)/2,(y+b)/2]
}
view.onpointerdown=e=>{
 fingers.set(e.pointerId,point(e))
 down=fingers.size===1&&e.button===0?point(e):null
 if(mode==='plan')canvas.setPointerCapture(e.pointerId)
}
view.onpointermove=e=>{
 const [x,y]=pointer=point(e);readout()
 const prev=fingers.get(e.pointerId)
 if(!prev)return
 const pinch=fingers.size===2&&spread()
 fingers.set(e.pointerId,[x,y])
 if(down&&Math.hypot(x-down[0],y-down[1])<=4)return
 down=null;zone=''
 if(mode==='plan'){
   planFlight=null
   if(pinch){
     const [d,cx,cy]=spread()
     if(pinch[0]&&d)zoom(d/pinch[0],cx,cy)
     fit(cam.x-(cx-pinch[1])/cam.k,cam.y+(cy-pinch[2])/cam.k,cam.k)
   }else fit(cam.x-(x-prev[0])/cam.k,cam.y+(y-prev[1])/cam.k,cam.k)
 }
}
view.onpointerup=e=>{
 fingers.delete(e.pointerId)
 if(down&&e.button===0)hit(e,false)
 down=null
}
view.onpointerleave=()=>{pointer=null;readout()}
view.onpointercancel=e=>{fingers.delete(e.pointerId);down=null}
view.ondblclick=e=>hit(e,true)
view.oncontextmenu=e=>e.preventDefault()
canvas.addEventListener('wheel',e=>{e.preventDefault();zoom(Math.exp(-clamp(e.deltaY,-250,250)*.0017),...point(e))},{passive:false})
world.addEventListener('wheel',()=>{zone=''},{passive:true})
function fallback(reason){
 console.warn('三维场景已暂停',reason)
 failed=true;viewReady=true
 switchView('plan');space=null
 $('loading').hidden=true
 notify('三维渲染不可用，已切换为二维全站图。')
 patch()
}
new ResizeObserver(resize).observe(view)
async function boot(){
 resize()
 try{
   space=await createStationSpace(world,site,patch,fallback,frames)
   viewReady=true;space.setActive(mode==='space');resize()
   if(chosen)focus(chosen)
   $('loading').hidden=true
   patch()
 }catch(err){fallback(err)}
}
function frameTrip(x,y,span,track=false){
 zone=''
 if(!layers.car){layers.car=true;$('layer-car').checked=true}
 if(!layers.road){layers.road=true;$('layer-road').checked=true}
 if(mode==='space')space?.look(x,y,track?1:0,Math.max(14,span*(track?1.2:1.6)*Math.max(1,height/width)),track?28:0,track?61:70)
 else tile(x,y,span*1.38,span*1.38)
 patch()
}
window.CSPBusiness?.init({setFrame,frameTrip,flyTo,follow,get,jump,patch,notify,select,show,focus,zoom,switchView,layers,
  mode:()=>mode,distanceTo:o=>mode==='space'?space.distanceTo(o):height/cam.k,space:()=>space,selected:()=>chosen,fit,ready:()=>viewReady})
boot()
})()
