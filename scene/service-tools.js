'use strict';
// Sample the rig from simulated job progress. No wall clock or previous frame is needed.
window.ServiceTools=(()=>{
  const T=window.THREE,V=T.Vector3,pi=Math.PI
  const {smoothstep:smooth,lerp,clamp}=T.MathUtils
  const up=new V(0,1,0)
  const box=new T.BoxGeometry(),steel=new T.MeshStandardMaterial({color:0x536375,metalness:.55})
  const enamel=new T.MeshStandardMaterial({color:0xf5a432,roughness:.45})
  function block(parent,material,x,y,z,w,h,d){
    const mesh=new T.Mesh(box,material)
    mesh.position.set(x,y,z);mesh.scale.set(w,h,d);parent.add(mesh)
    return mesh
  }
  function save(nodes){
    const poses=nodes.map(o=>[o,o.position.clone(),o.quaternion.clone()])
    return ()=>{for(const [o,p,q] of poses){o.position.copy(p);o.quaternion.copy(q)}}
  }
  // The two ends of a hydraulic actuator have separate pivots in the GLB.
  function aimCylinder(barrel,piston){
    const dir=piston.getWorldPosition(new V()).sub(barrel.getWorldPosition(new V())).normalize()
    for(const node of [barrel,piston]){
      node.quaternion.copy(node.parent.getWorldQuaternion(new T.Quaternion()).invert())
        .multiply(new T.Quaternion().setFromUnitVectors(up,dir))
      dir.negate()
    }
  }
  function spray(parent){
    const points=[]
    for(let i=-9;i<=9;i++)for(const side of [-1,1]){
      const z=i*.163
      points.push(side*.48,.12,z, side*.69,-.49,z-.07, side*.69,-.49,z+.07)
    }
    const geometry=new T.BufferGeometry()
    geometry.setAttribute('position',new T.Float32BufferAttribute(points,3))
    const water=new T.Mesh(geometry,new T.MeshBasicMaterial({color:0xbcefff,transparent:true,depthWrite:false,side:T.DoubleSide}))
    parent.add(water)
    return water
  }
  function cleaner(model){
    const [slide,slew,lift,level,elbow,pitch,boom,wrist,yaw,tilt,roll,barrel,ram,crowd,rod]=
      ['Slide','Slew','Elevation','Leveller','Knuckle','Upper_Pitch','Telescope','Wrist','Wrist_Yaw','Tilt','Brush_Roll',
        'Lift_Barrel','Lift_Piston','Crowd_Barrel','Crowd_Piston'].map(name=>model.getObjectByName('PV10_'+name))
    const reset=save([slide,slew,lift,level,elbow,pitch,boom,wrist,yaw,tilt,roll,barrel,ram,crowd,rod])
    const home=slide.position.clone()
    const brushHeight=3.85+.5-model.getObjectByName('PV10_Coupler_Release').position.y
    // Euler Y alone cannot represent the fully folded joint.
    const foldedYaw=2*Math.atan2(elbow.quaternion.y,elbow.quaternion.w)
    const mast=block(slide.parent,steel,home.x,0,home.z,.17,1,.17)
    const extension=block(pitch,steel,0,0,0,.145,.145,1)
    const water=spray(roll.parent)
    const lower=-level.position.z,restLength=-boom.position.z
    const restLift=lift.rotation.x,restPitch=pitch.rotation.x
    const panel=new T.Matrix4(),orientation=new T.Quaternion()
    return (unit,mirror)=>{
      reset()
      mast.visible=extension.visible=water.visible=false
      if(!unit||!mirror)return
      const t=unit.ratio,edge=Math.min(t,1-t),pass=clamp((t-.24)/.52,0,1)
      const raise=smooth(edge,0,.08),turn=smooth(edge,.055,.17),reach=smooth(edge,.12,.24)
      // Mirror coordinates: 6 x 5 m glass at y=3.85, 3.2 m roller along local Z.
      panel.copy(model.matrixWorld).invert().multiply(mirror)
      const x=2.76*(2*(smooth(pass,0,.45)-smooth(pass,.55,1))-1)
      const z=lerp(-.87,.87,smooth(pass,.43,.57))
      const target=new V(x,brushHeight,z).applyMatrix4(panel)
      target.y-=yaw.position.y+tilt.position.y
      const center=new V(0,brushHeight,0).applyMatrix4(panel).sub(home)
      const dir=target.sub(home),distance=Math.hypot(dir.x,dir.z)
      // Unwrap the azimuth about the panel centre to avoid a flip at +/- pi.
      const az=Math.atan2(-center.x,-center.z)+Math.atan2(center.z*dir.x-center.x*dir.z,center.x*dir.x+center.z*dir.z)
      const height=1.18*raise
      slide.position.y+=height
      mast.visible=height>0;mast.position.y=home.y+height/2-.64;mast.scale.y=height+1.28
      slew.rotation.y=turn*az
      const elevation=lerp(restLift,Math.acos(clamp((distance-2.2)/lower,.04,.62)),raise)
      lift.rotation.x=elevation;level.rotation.x=-elevation
      const swivel=lerp(foldedYaw,0,turn)
      elbow.rotation.set(0,swivel,0)
      const run=distance-lower*Math.cos(elevation)+pitch.position.z
      const rise=dir.y-height-lower*Math.sin(elevation)-elbow.position.y
      const angle=lerp(lerp(restPitch,0,raise),Math.atan2(rise,run),reach)
      pitch.rotation.x=angle;wrist.rotation.x=-angle
      const length=lerp(restLength,Math.hypot(run,rise),reach)
      boom.position.z=-length
      extension.visible=length>restLength
      extension.scale.z=Math.max(.01,length-1.65);extension.position.z=-(length+1.65)/2
      // Keep the wrist level during travel, then align the brush normal to the tilted glass.
      yaw.rotation.y=-pi-slew.rotation.y-swivel
      orientation.setFromAxisAngle(up,pi).multiply(new T.Quaternion().setFromRotationMatrix(panel))
      tilt.quaternion.identity().slerp(orientation,reach)
      roll.rotation.z=pass*24*pi
      water.visible=edge>.24;water.material.opacity=.46+.13*Math.sin(pass*82*pi)
      aimCylinder(barrel,ram);aimCylinder(crowd,rod)
    }
  }
  // The lightweight pickup has an empty bed. Match the L0 pivot locations in metres.
  function compactArm(model){
    function joint(parent,name,x,y,z){
      const node=new T.Group()
      node.name='Arm_|_'+name;node.position.set(x,y,z);parent.add(node)
      return node
    }
    const base=joint(model,'Base',.25,.811,1.42),j1=joint(base,'J1',0,0,0)
    const j2=joint(j1,'J2',0,.264,.19),j3=joint(j2,'J3',.78,0,0)
    const j4=joint(j3,'J4',.515,0,-.19),j5=joint(j4,'J5',.125,0,0),j6=joint(j5,'J6',.1,0,0)
    j1.rotation.y=-pi/2;j3.rotation.z=pi
    block(base,steel,0,.025,0,.4,.05,.42)
    block(j1,enamel,0,.15,.06,.18,.23,.3)
    block(j2,enamel,.39,0,0,.9,.135,.12)
    block(j3,steel,0,0,-.095,.15,.15,.25)
    block(j3,enamel,.26,0,-.19,.55,.12,.12)
    block(j4,steel,.06,0,0,.17,.095,.095)
    block(j5,enamel,.05,0,0,.11,.085,.085)
    block(j6,steel,.095,0,0,.19,.07,.07)
  }
  function repair(model){
    if(!model.getObjectByName('Arm_|_J1'))compactArm(model)
    const joints=Array.from({length:6},(_,i)=>model.getObjectByName('Arm_|_J'+(i+1)))
    const [base,shoulder,elbow,forearm,wrist,tool]=joints,reset=save(joints)
    const mount=base.parent,origin=new V()
    // The stock 1.7 m arm needs a sliding carriage to bridge the service aisle.
    const post=block(mount,steel,0,0,0,.24,1,.24)
    const rails=[enamel,steel,enamel].map((mat,i)=>block(mount,mat,0,0,0,1,.21-i*.04,.25-i*.045))
    const drop=block(mount,steel,0,0,0,.13,1,.13)
    const pad=block(mount,steel,0,0,0,.32,.085,.32)
    const lamp=new T.Mesh(new T.SphereGeometry(.055,10,8),new T.MeshBasicMaterial({color:0x7deaff}))
    lamp.position.x=.187;tool.add(lamp)
    const carriage=[post,pad,drop,lamp,...rails]
    const a=elbow.position.x,b=forearm.position.x+wrist.position.x,tip=tool.position.x+lamp.position.x
    return (unit,mirror,order,victim)=>{
      reset()
      for(const mesh of carriage)mesh.visible=false
      if(!unit||(!victim&&!mirror))return
      const t=unit.ratio,edge=Math.min(t,1-t),work=clamp((t-.23)/.54,0,1)
      const lift=smooth(edge,0,.06)
      const type=victim?'rescue':order?.type
      const cycle=work*pi*2
      mount.getWorldPosition(origin)
      let point,clearance
      if(victim){
        // Intersect the approach ray with the oriented body, including the small inspection rover.
        const [width,length,height]={V02:[.91,2.6,.93],V07:[.34,.48,.42],V10:[1.08,3.04,1.46]}[victim.model]
        point=new V(victim.pose.x,height,-victim.pose.y)
        const ray=origin.clone().sub(point).setY(0).normalize().applyAxisAngle(up,victim.pose.deg*pi/180)
        clearance=Math.min(width/Math.abs(ray.x),length/Math.abs(ray.z))+.04
      }else{
        point=new V(0,3.5,0).applyMatrix4(mirror)
        point.y=({angle:2.48,heat:1.62,part:[0,1.46,1.92,2.36][order?.part]})[type]||1.55
        clearance=type==='heat' ? .38 : .17
      }
      // Fixed routines: scan the housing, adjust the drive, or seat and turn the tool.
      const scan=type==='heat'||type==='other'
      const pulse=(1-Math.cos(3*cycle))/2
      if(scan)point.y+=.38*Math.sin(2*cycle)
      else if(type==='angle')point.y+=.105*Math.sin(2*cycle)
      else clearance+=.13*(1-pulse)
      const local=mount.worldToLocal(point)
      const az=Math.atan2(-local.z,local.x),distance=Math.hypot(local.x,local.z)-clearance
      // In pickup coordinates the bed pivot is at (+.25, .811, +1.42), facing -Z.
      // Test the boom ray against the back of the cab, allowing for the folded arm.
      const dx=Math.cos(az),dz=-Math.sin(az)
      const overCab=dz<0&&Math.abs(mount.position.x+dx*(mount.position.z-.86)/-dz)<1.5
      const height=clamp(local.y-shoulder.position.y,.66,1.18)
      const dy=local.y-height-shoulder.position.y
      const span=Math.max(0,distance-Math.sqrt(Math.max(.1,1.45**2-dy**2)))
      // Clear the 1.87 m roof before slewing. Only lower the carriage past the hood.
      // Sampling the same sequence backwards raises it before retracting.
      const railY=(overCab?2.34-mount.position.y:height)*lift
      const extend=smooth(edge,.08,overCab ? .17:.19)
      const unfold=smooth(edge,overCab ? .17:.1,.23)
      const descent=overCab?(railY-height)*smooth(edge,.17,.23):0
      base.position.set(dx*span*extend,railY-descent,dz*span*extend)
      post.visible=pad.visible=lift>0
      post.position.y=railY/2;post.scale.y=railY
      pad.position.copy(base.position)
      drop.visible=descent>0
      drop.position.copy(base.position);drop.position.y+=descent/2;drop.scale.y=descent
      rails.forEach((rail,i)=>{
        const d=span*extend/3
        rail.visible=d>.005;rail.scale.x=d+.065;rail.rotation.y=az
        rail.position.set(dx*d*(i+.5),railY,dz*d*(i+.5))
      })
      // Solve the shoulder and elbow in the vertical plane through the target.
      const r=distance-span
      const pitch=Math.atan2(dy,r),x=r-tip*Math.cos(pitch),y=dy-tip*Math.sin(pitch)
      const bend=-Math.acos(clamp((x*x+y*y-a*a-b*b)/(2*a*b),-1,1))
      const rise=Math.atan2(y,x)-Math.atan2(b*Math.sin(bend),a+b*Math.cos(bend))
      const turn=az+pi/2
      base.rotation.y=-pi/2+Math.atan2(Math.sin(turn),Math.cos(turn))*smooth(edge,.06,.14)
      shoulder.rotation.z=rise*unfold
      elbow.rotation.z=lerp(-pi,bend,unfold)
      wrist.rotation.z=(pitch-rise-bend)*unfold
      tool.rotation.x=scan ? .5*Math.sin(2*cycle):type==='angle'?1.4*Math.sin(2*cycle):cycle*6
      lamp.visible=edge>.23&&(scan||type==='angle'||pulse>.45)
    }
  }
  return {cleaner,repair}
})()
