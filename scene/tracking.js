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
  const state={angles:new Map(),light:680,markers:[],path:[],progress:0,tracking:false,motion:true};
  let api,truck,ready=false,follow=false,quiet=false,lastAngle,view='panorama',requested,started=false;
  function camera(key,id){
    if(!ready){requested=[key,id];return}
    quiet=true;
    follow=key==='follow';
    view=key;
    const three=api.space();
    const mode=key==='map'||!three?'plan':'space';
    // Preset flights in 3D predate the optional device transitions.
    const animate=started&&mode===api.mode()&&(mode==='space'||state.motion);
    started=true;
    api.switchView(mode);
    api.flyTo(()=>aim(key,id,three),animate);
    quiet=false;
    send('plan',api.mode()==='plan');
    send('view',three?key:'map');
    api.patch();
  }
  function aim(key,id,three){
    if(key==='map')api.show('all');
    else if(key==='fleet'&&truck.model)api.show('top');
    else if(key==='follow'){
      api.select(truck);
      api.frameTrip(truck.x,truck.y,truck.model==='V07'?7:15,true);
    }
    else if(key==='arm'){api.jump(truck.id);three?.armView(truck.id)}
    else if(key==='object')api.jump(id);
    else if(key==='station')api.jump('G01');
    else if(key==='tower')api.jump('T01');
    else if(key==='route'&&state.path.length){
      const xs=state.path.map(p=>p.x),ys=state.path.map(p=>p.y);
      const l=Math.min(...xs),r=Math.max(...xs),b=Math.min(...ys),t=Math.max(...ys);
      api.frameTrip((l+r)/2,(t+b)/2,Math.max(36,r-l,t-b)*1.12);
    }else api.show(three?key:'all');
  }
  function update(next){
    Object.assign(state,next);
    if(next.units){
      for(const c of next.units)Object.assign(api.get(c.id),c.pose,{tripCar:true});
      // A selection sync precedes camera(). Preserve the current pose for its snapshot.
      const same=truck.id===next.focusId;
      truck=api.get(next.focusId);
      if(same||!state.motion){
        if(follow)api.follow(truck.x,truck.y);
        if(view==='arm'&&truck.model!=='V07')api.space()?.trackArm(truck.id);
      }
    }
    api.patch();
  }
  let lastInk='';
  const badges=new Map();
  const tracks=document.createElementNS(svg.namespaceURI,'g');
  svg.prepend(tracks);
  const trails=new Map();
  const colors={manual:'#7446b3',fault:'#bf3528',yield:'#aa5c00',idle:'#606976',patrol:'#0066cc',work:'#007d64'};
  // Search outward from the anchor. Keep displaced labels connected to their vehicle.
  const slots=[];
  for(let i=-4;i<=4;i++)for(let j=-5;j<=5;j++){
    if(i||j)slots.push([i,j]);
  }
  const cost=([i,j])=>i*i*2.6+j*j;
  slots.sort((a,b)=>cost(a)-cost(b));
  function place(x,y,half,h,occupied,points){
    let fallback;
    for(const [i,j] of slots){
      if(fallback&&cost([i,j])>6)return fallback;
      const u=Math.max(half,Math.min(innerWidth-half,x+i*(half+12)));
      const v=Math.max(h,Math.min(innerHeight-h,y+j*(h+8)));
      if(occupied.some(b=>Math.abs(u-b.x)<half+b.half&&Math.abs(v-b.y)<h+b.h))continue;
      const slot={x:u,y:v,half,h};
      if(!points.some(([a,b])=>Math.abs(u-a)<half+4&&Math.abs(v-b)<h+4))return slot;
      fallback??=slot;
    }
    return fallback||{x:Math.max(half,Math.min(innerWidth-half,x)),y:y>2*h+8?y-h-8:y+h+8,half,h};
  }
  function drawFleet(layers,project,visible){
    const occupied=[];
    const team=state.fleetMode;
    const solo=follow||view==='arm'||state.selectedCar;
    const plan=api.mode()==='plan';
    const points=state.units.map(c=>{
      if(!layers.car||team&&!state.visibleIds.has(c.id))return [-999,-999];
      if(!team&&c.id!==truck.id&&(solo||!plan&&api.distanceTo(c.pose)>300))return [-999,-999];
      const [x,y]=project(c.pose,({V07:1,V02:2.4,V10:3.7})[c.model]);
      if(!team&&c.id===truck.id&&solo){
        if(view==='arm')return [innerWidth/2,Math.max(118,innerHeight*.19)];
        // Lift the label above the roof, including on small screens.
        const [u,v]=project({x:c.pose.x+c.radius,y:c.pose.y},0);
        const [a,b]=project(c.pose,0);
        if(visible([a,b]))return [a,Math.max(45,b-1.12*Math.hypot(u-a,v-b))];
      }
      return [x,y];
    });
    let i=0;
    for(const c of state.units){
      let badge=badges.get(c.id);
      if(!badge){
        badge=document.createElement('button');
        badge.className='vehicle-pin';
        badge.append(document.createElement('span'));
        badge.title=c.id+' · '+c.name;
        badge.onclick=()=>api.select(api.get(c.id));
        const trail=document.createElementNS(svg.namespaceURI,'path');
        trail.setAttribute('stroke-width','2.5');
        tracks.append(trail);trails.set(c.id,trail);
        document.querySelector('#labels').append(badge);
        badges.set(c.id,badge);
      }
      const [x,y]=points[i++];
      const active=c.id===truck.id;
      const trail=trails.get(c.id);
      if(!visible([x,y])){
        if(!badge.hidden){badge.hidden=true;trail.removeAttribute('d')}
        continue;
      }
      if(badge.hidden)badge.hidden=false;
      const group=Patrol.groupOf(c);
      const moving=team&&['travel','patrol','assist','back'].includes(c.phase)&&!c.blocked;
      badge.style.setProperty('--accent',colors[group]);
      badge.classList.toggle('moving',moving);
      let ink='';
      if(moving){
        const angle=c.pose.deg*Math.PI/180;
        const [u,v]=project({x:c.pose.x+10*Math.sin(angle),y:c.pose.y+10*Math.cos(angle)},0);
        const [px,py]=project(c.pose,0);
        badge.style.setProperty('--bearing',Math.atan2(v-py,u-px)+'rad');
        const tail=c.route.slice(Math.max(0,c.index-8),c.index);
        if(tail.length){
          const old=tail.at(-1);
          const d=Math.hypot(c.pose.x-old.x,c.pose.y-old.y);
          if(d>50)tail.splice(0,tail.length,{x:c.pose.x-50*Math.sin(angle),y:c.pose.y-50*Math.cos(angle)});
          ink='M'+tail.map(p=>project(p,0).join(',')).join('L')+'L'+px+','+py;
          if(ink.includes('-999'))ink='';
        }
      }
      trail.setAttribute('stroke',colors[group]);trail.setAttribute('d',ink);
      const distance=api.distanceTo(c.pose);
      const size=Math.round((team&&innerWidth<520?9:10)+5/(1+distance/170));
      const text=badge.firstChild;
      const label=c.id+(c.manual?' · 接管':c.fault?' · 待援':c.rescue?' · 救援':'');
      if(text.textContent!==label)text.textContent=label;
      badge.style.left=x+'px';badge.style.top=y+'px';
      badge.classList.toggle('active',active);
      badge.classList.toggle('manual',c.manual);
      badge.classList.toggle('fault',!!c.fault);
      badge.classList.toggle('near',!team&&distance<55);
      const compact=!layers.pin||!team&&!active&&distance>300;
      badge.classList.toggle('compact',compact);
      if(compact)continue;
      const slot=place(x,y,(label===c.id?1.84:3.63)*size,size,occupied,points);
      occupied.push(slot);
      const dx=slot.x-x,dy=slot.y-y;
      text.style.fontSize=size+'px';
      text.style.left=dx+'px';text.style.top=dy+'px';
      badge.style.setProperty('--line',Math.max(0,Math.hypot(dx,dy)-size)+'px');
      badge.style.setProperty('--angle',Math.atan2(dy,dx)+'rad');
    }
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
    if(state.units)drawFleet(layers,project,visible);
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
    const route=state.tracking&&!state.fleetMode&&layers.car&&state.showPath&&view!=='arm'&&!follow?state.path:[];
    const d=path(route);
    outline.setAttribute('d',d);line.setAttribute('d',d);
    trail.setAttribute('d',route.length?path([...route.slice(0,state.progress),truck]):'');
    const point=project(truck,2.8);
    const show=!state.units&&state.tracking&&layers.car&&visible(point)&&!follow&&view!=='arm';
    beacon.style.display=show?'':'none';
    if(show){beacon.setAttribute('cx',point[0]);beacon.setAttribute('cy',point[1])}
    const marks=[];
    if(view!=='arm'&&!state.fleetMode&&layers.mirror)for(const {id,color} of state.markers){
      const [x,y]=project(api.get(id),4);
      if(visible([x,y]))marks.push('<circle data-id="'+id+'" cx="'+x+'" cy="'+y+'" r="7" fill="'+color+'"/>');
    }
    const ink=marks.join('');
    if(ink!==lastInk){dots.innerHTML=ink;lastInk=ink}
    // The plan view has no 3D rigs. Show the equipment reaching and sweeping there.
    let tools='';
    if(api.mode()==='plan'&&layers.car)for(const c of state.units||[]){
      if(state.fleetMode&&!state.visibleIds.has(c.id))continue;
      const rescue=c.phase==='fix';
      if(!rescue&&(c.phase!=='repair'||!layers.mirror))continue;
      const target=api.get(c.target);
      if(!target||c.manual||c.fault)continue;
      const [x,y]=project(c.pose),[u,v]=project(target),dx=u-x,dy=v-y;
      const k=Math.min(1,c.ratio/.23,(1-c.ratio)/.23);
      const shift=c.model==='V10'?-.5*Math.cos((c.ratio-.23)/.54*2*Math.PI):0;
      tools+='M'+[x,y]+'L'+[x+k*(dx-shift*dy),y+k*(dy+shift*dx)];
    }
    tool.setAttribute('d',tools);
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
    setFrame:bounds=>api.setFrame(bounds),
    selected(o){
      if(quiet)return;
      follow=false;view='free';send('view',view);send('selected',o?.id||'');
    },
    panMode:enabled=>api.space()?.panMode(enabled),
    north:()=>document.querySelector('#north').click(),
    zoom:k=>api.zoom(k),
    layer:(key,value)=>{if(api.layers[key]!==value)document.getElementById('layer-'+key).click()}
  };
})();
