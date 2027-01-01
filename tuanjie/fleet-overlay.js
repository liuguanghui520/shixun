'use strict';

function fleetOverlay(root,pick){
  const states={patrol:'巡检',work:'作业',idle:'值守',yield:'避让',fault:'待援',manual:'接管'};
  const markers=new Map();
  let active=false,source,projection,timer,next=0;

  function marker(id){
    const button=document.createElement('button');
    button.type='button';
    button.className='fleet-tag';
    const nose=document.createElement('i');
    nose.setAttribute('aria-hidden','true');
    button.append(nose,id);
    button.onclick=()=>{if(active&&!button.hidden)pick(id);};
    root.append(button);
    markers.set(id,button);
    return button;
  }

  function draw(){
    timer=null;
    if(!active||!source||!projection)return;
    next=performance.now()+80;
    const {units,displayed,groupOf}=source;
    const width=root.clientWidth,height=root.clientHeight;
    const shown=new Set();
    for(const car of units){
      const pose=displayed(car)?.pose;
      if(!pose||!Number.isFinite(pose.x)||!Number.isFinite(pose.y))continue;
      const x=projection.x+pose.x*projection.east,y=projection.y-pose.y*projection.north;
      if(x<.012||x>.988||y<.025||y>.975)continue;
      const id=car.id,button=markers.get(id)||marker(id);
      const status=groupOf(car);
      if(button.dataset.state!==status){
        button.dataset.state=status;
        button.title=id+' · '+states[status];
        button.setAttribute('aria-label','跟随 '+button.title);
      }
      const transform=`translate3d(${Math.round(x*width)}px,${Math.round(y*height)}px,0) translate(-50%,-50%)`;
      if(button.style.transform!==transform)button.style.transform=transform;
      const heading=(Number.isFinite(pose.deg)?Math.round(pose.deg):0)+'deg';
      if(button.style.getPropertyValue('--heading')!==heading)button.style.setProperty('--heading',heading);
      if(button.hidden)button.hidden=false;
      shown.add(id);
    }
    for(const [id,button] of markers)if(!button.hidden&&!shown.has(id))button.hidden=true;
  }

  return {
    show(){active=true;root.hidden=false;},
    hide(){
      active=false;source=projection=null;next=0;
      clearTimeout(timer);timer=null;
      for(const button of markers.values())button.hidden=true;
      root.hidden=true;
    },
    project(value){
      if(!active||![value.x,value.y,value.east,value.north].every(Number.isFinite))return;
      projection=value;
      clearTimeout(timer);draw();
    },
    update(units,displayed,groupOf){
      if(!active)return;
      source={units,displayed,groupOf};
      if(!projection||timer)return;
      const delay=next-performance.now();
      if(delay>0)timer=setTimeout(draw,delay);
      else draw();
    }
  };
}
