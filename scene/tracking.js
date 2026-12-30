'use strict';
(()=>{
  if(!new URLSearchParams(location.search).has('dashboard'))return;
  document.body.classList.add('dashboard');
  const send=(event,value)=>parent.postMessage({type:'station',event,value},location.origin);
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('id','routeInk');
  svg.innerHTML='<path class="outline"/><path class="path"/><path class="trail"/><path class="tool"/><g/><circle class="beacon" r="6"/>';
  document.querySelector('#labels').before(svg);
  const [outline,line,trail,tool,dots,beacon]=svg.children;
  const state={angles:new Map(),arm:0,light:680,markers:[],path:[],progress:0,tracking:false};
  let api,truck,ready=false,follow=false,quiet=false,lastAngle,view='panorama',requested,started=false;
  function camera(key,id){
    if(!ready){requested=[key,id];return}
    quiet=true;
    follow=key==='follow';
    view=key;
    const three=api.space();
    const start=started&&api.mode()==='space'&&key!=='map'?three?.snapshot():null;
    started=true;
    api.switchView(key==='map'||!three?'plan':'space');
    if(key==='map')api.show('all');
    else if(key==='follow')api.frameTrip(truck.x,truck.y,16,true);
    else if(key==='arm'){api.jump('V02');three?.armView()}
    else if(key==='object')api.jump(id);
    else if(key==='station')api.jump('G01');
    else if(key==='tower')api.jump('T01');
    else if(key==='route'&&state.path.length){
      const xs=state.path.map(p=>p.x),ys=state.path.map(p=>p.y);
      const l=Math.min(...xs),r=Math.max(...xs),b=Math.min(...ys),t=Math.max(...ys);
      api.frameTrip((l+r)/2,(t+b)/2,Math.max(36,r-l,t-b)*1.12);
    }else api.show(three?key:'all');
    three?.fly(start);
    quiet=false;
    send('view',three?key:'map');
    api.patch();
  }
  function update(next){
    Object.assign(state,next);
    if(next.pose){
      Object.assign(truck,next.pose,{tripCar:state.tracking});
      if(follow&&api.mode()==='space')api.space()?.follow(truck.x,truck.y);
      if(view==='arm'&&state.tracking)api.space()?.armView();
    }
    api.patch();
  }
  function paint(layers,project,w,h){
    if(!ready){
      ready=true;
      send('ready',api.space()?.gpu||'');
      camera(...(requested||['panorama']));
    }
    const angle=api.mode()==='space'?document.querySelector('#north').style.transform:'';
    if(lastAngle!==angle){send('angle',angle);lastAngle=angle}
    const visible=([x,y])=>x>0&&y>0&&x<w&&y<h;
    const path=points=>{
      let start=true,d='';
      for(const p of points){
        const [x,y]=project(p,.15);
        if(x===-999&&y===-999){start=true;continue}
        d+=(start?'M':'L')+x.toFixed(1)+' '+y.toFixed(1);
        start=false;
      }
      return d;
    };
    const route=state.tracking&&layers.car&&state.showPath&&view!=='arm'?state.path:[];
    const d=path(route);
    outline.setAttribute('d',d);line.setAttribute('d',d);
    trail.setAttribute('d',route.length?path([...route.slice(0,state.progress),truck]):'');
    const point=project(truck,2.8);
    const show=state.tracking&&layers.car&&visible(point)&&!follow&&view!=='arm';
    beacon.style.display=show?'':'none';
    if(show){beacon.setAttribute('cx',point[0]);beacon.setAttribute('cy',point[1])}
    const marks=[];
    if(layers.mirror)for(const {id,color} of state.markers){
      const [x,y]=project(api.get(id),4);
      if(visible([x,y]))marks.push('<circle data-id="'+id+'" cx="'+x+'" cy="'+y+'" r="7" fill="'+color+'"/>');
    }
    dots.innerHTML=marks.join('');
    const target=state.arm&&state.target&&api.get(state.target);
    const a=project(truck,1.7),b=target&&project(target,3.5);
    tool.setAttribute('d',target&&layers.mirror&&layers.car&&visible(a)&&visible(b)?'M'+a+'L'+b:'');
  }
  dots.onclick=e=>{if(e.target.dataset.id)api.select(api.get(e.target.dataset.id))};
  function init(ctx){
    api=ctx;truck=api.get('V02');truck.name='02 维修车';
    const free=()=>{
      if(view!=='free'){
        follow=false;view='free';send('view',view);
      }
    };
    document.querySelector('#viewport').addEventListener('pointermove',e=>{if(e.buttons)free()});
    document.querySelector('#viewport').addEventListener('wheel',free,{passive:true});
    document.addEventListener('keydown',e=>{if(e.key==='Escape')send('escape')});
    send('init');
  }
  window.CSPBusiness={state,init,paint,update,camera,
    selected(o){
      if(quiet)return;
      follow=false;view='free';send('view',view);send('selected',o?.id||'');
    },
    north:()=>document.querySelector('#north').click(),
    zoom:k=>api.zoom(k),
    layer:(key,value)=>{if(api.layers[key]!==value)document.getElementById('layer-'+key).click()}
  };
})();
