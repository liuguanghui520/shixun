// Back out on long trips between close-ups so the surrounding site stays legible.
function cameraPath(distance,from,to){
  const lift=window.CSPBusiness?.state.motion===false?0:Math.max(0,distance*.52-Math.max(from,to)*.65)
  const duration=720+Math.min(380,lift*1.4),time=performance.now()
  return ()=>{
    const t=Math.min(1,(performance.now()-time)/duration),k=t*t*(3-2*t)
    return {k,lift:4*lift*k*(1-k)}
  }
}

// The authoritative coordinate system is East / North in metres.
window.createStationSpace = async function(canvas, site, change, failure, frames) {
  const T=window.THREE, V=T.Vector3, mat=T.Matrix4, DEG=Math.PI/180
  const scene=new T.Scene(), camera=new T.PerspectiveCamera(43,1,0.12,13500)
  const render=new T.WebGLRenderer({canvas,antialias:true,alpha:false,powerPreference:'high-performance',failIfMajorPerformanceCaveat:true})
  const gl=render.getContext(),debug=gl.getExtension('WEBGL_debug_renderer_info')
  const gpu=debug?gl.getParameter(debug.UNMASKED_RENDERER_WEBGL):gl.getParameter(gl.RENDERER)
  if(/SwiftShader|llvmpipe|Microsoft Basic Render/i.test(gpu))throw Error('未检测到硬件加速')
  canvas.dataset.gpu=gpu
  render.setPixelRatio(Math.min(1.65,devicePixelRatio || 1))
  const orbit=new T.OrbitControls(camera,canvas)
  orbit.minPolarAngle=.04; orbit.maxPolarAngle=Math.PI*.492
  orbit.minDistance=2; orbit.maxDistance=9600; orbit.screenSpacePanning=false
  orbit.zoomSpeed=1.25; orbit.rotateSpeed=.66; orbit.enableDamping=false
  const lights=new T.HemisphereLight(0xe6f2ff,0xffdcad,1.78)
  const sunVec=new V(.69,1,1.04).normalize(),sun=new T.DirectionalLight(0xfff2d5,2.1)
  sun.position.copy(sunVec).multiplyScalar(1200)
  scene.background=new T.Color(0xb5d1da);scene.fog=new T.Fog(0xd5dbd8,2550,6350)
  scene.add(lights,sun)
  const cars=[],facilities=[],picks=[],zUp=new V(0,1,0)
  const mats={main:new T.MeshStandardMaterial({vertexColors:true,roughness:.74,metalness:.05}),dish:new T.MeshPhongMaterial({vertexColors:true,shininess:24,specular:0x46535d})}
  async function data(name,encoded=CSP_ASSETS[name]){
    const raw=atob(encoded),buf=new Uint8Array(raw.length)
    for(let i=0;i<raw.length;i++) buf[i]=raw.charCodeAt(i)
    return new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer()
  }
  async function unpack(key,encoded){
    const b=await data(key,encoded), [nv,ni]=new Uint32Array(b,0,2)
    const bytes=new Uint8Array(b,8,nv*28), f=new Float32Array(b,8,nv*7)
    const pos=new Float32Array(nv*3),norm=new Float32Array(nv*3),col=new Float32Array(nv*3)
    const color=new T.Color()
    for(let i=0;i<nv;i++){
      for(let j=0;j<3;j++){const sign=j===2?-1:1
        pos[i*3+j]=f[i*7+j]*sign;norm[i*3+j]=f[i*7+j+3]*sign}
      const k=i*28+24
      color.setRGB(bytes[k]/255,bytes[k+1]/255,bytes[k+2]/255,T.SRGBColorSpace)
      if(key.startsWith('dish')&&bytes[k]===224&&bytes[k+1]===243)color.setHex(0x6dadd4)
      color.toArray(col,i*3)
    }
    const ix=new Uint32Array(b,8+nv*28,ni)
    for(let i=0;i<ni;i+=3){const t=ix[i+1];ix[i+1]=ix[i+2];ix[i+2]=t}
    const g=new T.BufferGeometry()
    for(const [name,attr] of [['position',pos],['normal',norm],['color',col]])g.setAttribute(name,new T.BufferAttribute(attr,3))
    g.setIndex(new T.BufferAttribute(ix,1));g.computeBoundingBox();g.computeBoundingSphere()
    return g
  }
  function rng(x,z){const f=Math.sin(x*371.5+z*171.9)*43853.87;return f-Math.floor(f)}
  // The outer two surveyed elevation grids reproduce the CSP mountain silhouette.
  // The inner station is level at the design datum. All horizontal pins use full precision.
  const land=await data('terrain'), dv=new DataView(land)
  let offset=12
  for(let k=0;k<dv.getInt32(8,true);k++){
    const step=dv.getFloat32(offset+8,true),count=dv.getInt32(offset+12,true),n=count+1
    const heights=new Float32Array(land,offset+16,n*n)
    offset+=16+n*n*4
    if(k<3)continue
    const vertices=[],colors=[],idx=[]
    for(let r=0;r<=count;r++)for(let c=0;c<=count;c++){
      const i=r*n+c,x=(c-count/2)*step,y=(r-count/2)*step,h=heights[i]
      vertices.push(x,h-.24,-y)
      const col=new T.Color(0xcda980).lerp(new T.Color(0x896c62),Math.min(1,Math.max(0,h/230)))
      col.multiplyScalar(.86+.14*rng(x,y));colors.push(...col.toArray())
      if(c===count||r===count)continue
      if(Math.max(Math.abs(x+step/2),Math.abs(y+step/2)) < (k===3?1024:3072))continue
      idx.push(i,i+1,i+n,i+1,i+n+1,i+n)
    }
    const g=new T.BufferGeometry()
    g.setAttribute('position',new T.Float32BufferAttribute(vertices,3));g.setAttribute('color',new T.Float32BufferAttribute(colors,3));g.setIndex(idx);g.computeVertexNormals()
    const mountain=new T.Mesh(g,new T.MeshLambertMaterial({vertexColors:true}))
    mountain.renderOrder=-6;scene.add(mountain)
  }
  function sand(){
    const c=document.createElement('canvas');c.width=c.height=512
    const g=c.getContext('2d'),p=g.createImageData(512,512)
    for(let y=0;y<512;y++)for(let x=0;x<512;x++){
      const i=4*(y*512+x),f=rng(x,y)*19+1.5*Math.cos(y*.098+x*.061)+2*Math.sin(x*.0123+Math.sin(.049*y))
      p.data.set([187+f,152+f,114+f,255],i)
    }
    g.putImageData(p,0,0)
    const t=new T.CanvasTexture(c);t.colorSpace=T.SRGBColorSpace;t.wrapS=t.wrapT=T.RepeatWrapping;t.repeat.set(18,18)
    return t
  }
  const flat=new T.Mesh(new T.PlaneGeometry(2050,2050),new T.MeshLambertMaterial({map:sand()}))
  flat.renderOrder=-5;flat.rotation.x=-Math.PI/2;flat.position.y=-.035;scene.add(flat)
  // Paint ground, shoulders, asphalt and lane markings in order before all above-ground meshes.
  // Separate pass ordering avoids coplanar depth loss across the kilometre-wide field.
  const roadGroup=new T.Group();scene.add(roadGroup)
  function stripe(item,width,color,y){
    const m=new T.MeshLambertMaterial({color,depthWrite:false,depthTest:false})
    if(item.kind==='ring'){
      const ring=new T.Mesh(new T.RingGeometry(item.r-width/2,item.r+width/2,512),m)
      ring.renderOrder=-4+y;ring.rotation.x=-Math.PI/2;ring.position.set(item.x,y,-item.y);roadGroup.add(ring)
    }else{
      item.pts.slice(1).forEach(([x2,y2],i)=>{
        const [x1,y1]=item.pts[i],dx=x2-x1,dy=y2-y1
        const road=new T.Mesh(new T.PlaneGeometry(width,Math.hypot(dx,dy)+.15),m)
        road.renderOrder=-4+y;road.rotation.order='YXZ';road.rotation.x=-Math.PI/2;road.rotation.y=-Math.atan2(dx,dy)
        road.position.set((x1+x2)/2,y,-(y1+y2)/2);roadGroup.add(road)
      })
    }
  }
  for(const road of site.items.filter(i=>/^(road|ring)$/.test(i.kind))){
    stripe(road,road.w+.8,0xc6b599,-.025);stripe(road,road.w,0x6d7373,-.015)
    if(road.id==='R01')stripe(road,.1,0xe3bb6b,-.006)
  }
  const geometry={}
  await Promise.all([...new Set(site.items.filter(i=>i.kind==='facility').map(i=>i.asset)),'dish','base'].flatMap(asset=>[1,2].map(async lev=>geometry[asset+lev]=await unpack(asset+lev))))
  const shadeMat=new T.MeshBasicMaterial({color:0x312c36,transparent:true,opacity:.27,depthWrite:false,side:T.DoubleSide})
  // Bake the projected silhouettes of the original plant meshes once, without a shadow render pass.
  const atlas=document.createElement('canvas');atlas.width=atlas.height=2048
  const pen=atlas.getContext('2d',{willReadFrequently:true});pen.fillStyle='#2a2630'
  pen.setTransform(3.2,0,0,3.2,1024,1024)
  function silhouette(g,o){
    const p=g.attributes.position.array,ix=g.index.array
    for(let i=0;i<ix.length;){
      pen.beginPath()
      for(let k=0;k<3;k++){
        const j=ix[i++]*3
        pen.lineTo(o.x+p[j]-.69*p[j+1],-o.y+p[j+2]-1.04*p[j+1])
      }
      pen.closePath();pen.fill()
    }
  }
  const shadeMap=new T.CanvasTexture(atlas);shadeMap.colorSpace=T.SRGBColorSpace
  const plantShade=new T.Mesh(new T.PlaneGeometry(640,640),new T.MeshBasicMaterial({map:shadeMap,transparent:true,opacity:.35,depthWrite:false}))
  plantShade.rotation.x=-Math.PI/2;plantShade.position.y=.03;scene.add(plantShade)
  for(const o of site.items.filter(i=>i.kind==='facility')){
    const g=geometry[o.asset+1]
    const mesh=new T.Mesh(g,mats.main)
    mesh.position.set(o.x,0,-o.y);mesh.userData.record=o
    silhouette(geometry[o.asset+2],o)
    scene.add(mesh);facilities.push({mesh,o});picks.push(mesh)
  }
  // SolarPark: upward reference of each dish tilts toward the sun/receiver bisector.
  const pos=new V(),nrm=new V(),ax=new V(),axis=new V(),normal=[],matrices=[],shafts=[]
  const zcount=site.mirrors.length
  const tileMap=new Map(),positions=[]
  const frame=new mat()
  for(let i=0;i<zcount;i++){
    const [e,n]=site.mirrors[i]
    pos.set(e,3.5,-n);positions.push(pos.clone())
    const {nx,ny,nz}=frames[i]
    nrm.set(nx,nz,-ny);normal.push(nrm.clone())
    ax.set(nrm.z,0,-nrm.x).normalize();axis.crossVectors(ax,nrm)
    frame.makeBasis(ax,nrm,axis)
    frame.setPosition(e-3.5*nrm.x,3.5-3.5*nrm.y,-n-3.5*nrm.z)
    matrices.push(frame.clone());shafts.push(new mat().makeTranslation(e,0,-n))
    const key=(Math.floor(e/110)+12)*32+Math.floor(n/110)+12
    if(!tileMap.has(key))tileMap.set(key,[])
    tileMap.get(key).push(i)
  }
  const simple=new T.PlaneGeometry(6,5);simple.rotateX(-Math.PI/2);simple.translate(0,3.85,0)
  const glass=new T.MeshBasicMaterial({side:T.DoubleSide,vertexColors:false})
  const plates=new T.InstancedMesh(simple,glass,zcount)
  const shadows=new T.InstancedMesh(simple,shadeMat,zcount)
  const castShade=new mat().set(1,-.69,0,0,0,0,0,.003,0,-1.04,1,0,0,0,0,1)
  const colors=new T.Color(),metal=new T.Color(0x315879),sky=new T.Color(0xadd3e5)
  for(let i=0;i<zcount;i++){
    shadows.setMatrixAt(i,new mat().multiplyMatrices(castShade,matrices[i]))
  }
  const nearBase=new T.InstancedMesh(geometry.base2,mats.main,4000)
  const nearDish=new T.InstancedMesh(geometry.dish2,mats.dish,4000)
  const detailBase=new T.InstancedMesh(geometry.base1,mats.main,150)
  const detailDish=new T.InstancedMesh(geometry.dish1,mats.dish,150)
  const arrays=[plates,shadows,nearBase,nearDish,detailBase,detailDish]
  for(const a of arrays){a.frustumCulled=false;scene.add(a);a.userData.ids=[]}
  // Only update distance-dependent instance batches on a changed view.
  let oldEye=new V(1e6,1e6,1e6),oldSelected='',highId=-1
  const tilted=new Map()
  function tilt(angles){
    for(const idx of new Set([...tilted.keys(),...angles.keys()])){
      const value=angles.get(idx)||0
      if(value===(tilted.get(idx)||0))continue
      const p=positions[idx],m=matrices[idx]
      nrm.copy(normal[idx]);ax.set(nrm.z,0,-nrm.x).normalize()
      nrm.applyAxisAngle(ax,value*DEG);axis.crossVectors(ax,nrm)
      m.makeBasis(ax,nrm,axis).setPosition(p.x-3.5*nrm.x,p.y-3.5*nrm.y,p.z-3.5*nrm.z)
        if(idx===highId){
          highPanels[1].matrix.copy(m)
          highPanels[1].matrixWorldNeedsUpdate=true
        }
      shadows.setMatrixAt(idx,new mat().multiplyMatrices(castShade,m))
      shadows.instanceMatrix.needsUpdate=true
      if(value)tilted.set(idx,value);else tilted.delete(idx)
      oldEye.setScalar(1e6)
    }
  }
  function field(selected){
    if(camera.position.distanceToSquared(oldEye)<.12 && oldSelected===selected)return
    oldSelected=selected;oldEye.copy(camera.position)
    const screen=camera.position.clone().normalize()

    let far=0,mid=0,close=0
    for(let i=0;i<zcount;i++){
      if(i===highId)continue
      const d=camera.position.distanceToSquared(positions[i])
      if(d<41**2 && close<150){
        detailDish.setMatrixAt(close,matrices[i]);detailBase.setMatrixAt(close,shafts[i]);detailDish.userData.ids[close++]=i
      }else if(d<250**2 && mid<4000){
        nearDish.setMatrixAt(mid,matrices[i]);nearBase.setMatrixAt(mid,shafts[i]);nearDish.userData.ids[mid++]=i
      }else{
        plates.setMatrixAt(far,matrices[i])
        const k=normal[i].dot(screen)
        colors.copy(metal).lerp(sky,Math.min(1,.18+.73*k*k+.08*rng(i,2)))
        plates.setColorAt(far,colors);plates.userData.ids[far++]=i
      }
    }
    plates.count=far;nearBase.count=nearDish.count=mid;detailBase.count=detailDish.count=close
    nearBase.userData.ids=nearDish.userData.ids;detailBase.userData.ids=detailDish.userData.ids
    for(const t of arrays)if(t!==shadows){t.instanceMatrix.needsUpdate=true;t.boundingSphere=null}
    if(plates.instanceColor)plates.instanceColor.needsUpdate=true
  }

  // Feather the contact patch at the actual wheel plane of each GLB.
  const contact=document.createElement('canvas');contact.width=contact.height=128
  const pixel=contact.getContext('2d'),soft=pixel.createImageData(128,128)
  for(let j=0;j<128;j++)for(let i=0;i<128;i++){
    const r=((i/64-1)**4+(j/64-1)**4)**.25
    soft.data[(j*128+i)*4+3]=Math.round(156*Math.min(1,Math.max(0,(1-r)*2.15))**1.45)
  }
  pixel.putImageData(soft,0,0)
  const footprint=new T.MeshBasicMaterial({map:new T.CanvasTexture(contact),transparent:true,depthWrite:false})
  const gltf=new T.GLTFLoader()
  const templates=new Map()
  await Promise.all(site.items.filter(o=>o.kind==='car').map(async o=>{
    if(!templates.has(o.asset))templates.set(o.asset,data(o.asset).then(buf=>gltf.parseAsync(buf,'')))
    const model=(await templates.get(o.asset)).scene.clone()
    model.rotation.y=-o.deg*DEG
    model.position.set(o.x,0,-o.y)
    const b=new T.Box3().setFromObject(model,true)
    model.position.y-=b.min.y
    const shadow=new T.Mesh(new T.PlaneGeometry(1.27*(b.max.x-b.min.x),1.56*(b.max.z-b.min.z)),footprint)
    shadow.rotation.x=-Math.PI/2;shadow.position.set((b.max.x+b.min.x)/2,.009,(b.max.z+b.min.z)/2)
    model.traverse(obj=>{if(obj.isMesh){obj.userData.record=o;picks.push(obj)}})
    scene.add(model,shadow);cars.push({model,shadow,o,original:o.deg,offset:shadow.position.clone().sub(new V(o.x,0,-o.y))})
  }))
  // Each optional L0 package is loaded directly from this folder on first use.
  const waiting=new Map(),pending=new Map(),highCars=new Map(),errors=new Set(),highPanels=[]
  // Bind only vehicles that actually work, including the lightweight model while L0 loads.
  const rigs=new WeakMap()
  function service(model,unit,state){
    const active=unit&&!unit.manual&&!unit.fault&&unit.ratio>0&&unit.ratio<1&&
      (unit.phase==='repair'||unit.phase==='fix')
    let animate=rigs.get(model)
    if(!active){animate?.();return}
    if(!animate){
      animate=unit.model==='V10'?ServiceTools.cleaner(model):ServiceTools.repair(model)
      rigs.set(model,animate)
    }
    model.updateWorldMatrix(true,false)
    const victim=unit.phase==='fix'?state.units.find(c=>c.id===unit.rescue):null
    const mirror=unit.phase==='repair'?matrices[+unit.target.slice(1)]:null
    animate(unit,mirror,state.orders?.[unit.active-1],victim)
  }
  window.CSP_DETAIL=(key,encoded)=>{waiting.get(key)?.(encoded)}
  function payload(key){
    return new Promise((resolve,reject)=>{
      const script=document.createElement('script')
      let received=false
      const clean=()=>{waiting.delete(key);script.remove()}
      waiting.set(key,s=>{received=true;resolve(s)})
      script.src='detail/'+key+'.js'
      script.onerror=()=>{clean();reject(Error('Missing detail '+key))}
      script.onload=()=>{clean();if(!received)reject(Error('Invalid detail '+key))}
      document.head.append(script)
    })
  }
  function request(key,o){
    if(pending.has(key))return
    pending.set(key,true)
    ;(async()=>{
      const raw=await payload(key)
      if(o.kind==='car'){
        const model=(await gltf.parseAsync(await data(key,raw),'')).scene
        // Validate geometry at its authored heading, independent of a moving car's yaw.
        model.rotation.y=-cars.find(c=>c.o.id===o.id).original*DEG
        model.position.set(o.x,0,-o.y)
        const box=new T.Box3().setFromObject(model,true)
        model.position.y-=box.min.y
        let arm=false,faces=0
        model.traverse(obj=>{
           if(obj.name.startsWith('Arm')&&obj.name.includes('Base'))arm=true
           if(obj.isMesh)faces+=(obj.geometry.index?.count||obj.geometry.attributes.position.count)/3
        })
        if(key==='Pickup02'&&(!arm||box.max.x-box.min.x>5.5||box.max.z-box.min.z>2.5))throw Error('Unexpected repair geometry')
        model.rotation.y=-o.deg*DEG
        model.userData.faces=faces;model.visible=false
        for(const car of cars.filter(c=>c.o.asset===key)){
          const instance=model.clone()
          highCars.set(car.o.id,instance);scene.add(instance)
        }
      }else geometry[key]=await unpack(key,raw)
      change()
    })().catch(e=>{errors.add(key);console.warn(key,e.message);change()})
  }
  function detail(selected,layers){
    const truck=cars.find(x=>x.o.id==='V02').o
    const nearby=layers.car&&!truck.tripHidden&&camera.position.distanceToSquared(new V(truck.x,0,-truck.y))<350**2
    if(nearby)request(truck.asset,truck)
    const focus=layers.car&&cars.find(c=>c.o.tripCar&&camera.position.distanceToSquared(c.model.position)<95**2)
    const o=selected||focus?.o||(nearby?truck:null)
    const info=document.getElementById('detailState')
    if(o){
      const keys=o.kind==='mirror'?['dish0','base0']:o.kind==='car'?[o.asset]:[o.asset+'0']
      for(const k of keys)request(k,o)
      const loaded=o.kind==='car'?highCars.has(o.id):keys.every(k=>geometry[k])
      const status=loaded?'ready':keys.some(k=>errors.has(k))?'fallback':'loading'
      const faces=loaded?(o.kind==='car'?highCars.get(o.id).userData.faces:keys.reduce((n,k)=>n+geometry[k].index.count/3,0)):0
      info.hidden=false;info.dataset.status=status;info.dataset.id=o.id;info.dataset.faces=String(faces)
      info.textContent=o.id+' · '+(loaded?(o.id==='V02'?'六轴检修高模':'L0 高模'):status==='fallback'?'高模不可用，显示中模':'正在加载高模…')
    }else{info.hidden=true;info.dataset.status='idle'}
    const next=selected?.kind==='mirror'&&layers.mirror&&geometry.dish0&&geometry.base0?+selected.id.slice(1):-1
    if(highId!==next){
      highId=next;oldSelected=null
      if(next>=0&&highPanels.length===0){
        for(const key of ['base0','dish0']){
          const mesh=new T.Mesh(geometry[key],key==='base0'?mats.main:mats.dish)
          mesh.matrixAutoUpdate=false;scene.add(mesh);highPanels.push(mesh)
        }
      }
      for(const [j,mesh] of highPanels.entries()){
        mesh.visible=next>=0
        if(next>=0){mesh.matrix.copy((j?matrices:shafts)[next]);mesh.matrixWorldNeedsUpdate=true;mesh.userData.record=selected}
      }
    }
  }
  function armView(id='V02'){
    const o=cars.find(x=>x.o.id===id).o
    const unit=window.CSPBusiness?.state.units?.find(c=>c.id===id)
    if(['repair','fix','verify'].includes(unit?.phase)){
      const target=cars.find(c=>c.o.id===unit.rescue)?.o
      const mirror=positions[+unit.target.slice(1)]
      if(target||mirror){
        const dx=(target?target.x:mirror.x)-o.x,dn=(target?target.y:-mirror.z)-o.y
        const wash=o.model==='V10',heading=o.deg*DEG
        // Look along the aisle from the bed side. For washing, prefer the reflective face.
        const n=normal[+unit.target.slice(1)]
        const side=wash?n.x*dn+n.z*dx:Math.cos(heading)*dx-Math.sin(heading)*dn
        const angle=Math.atan2(dn,dx)/DEG+(target?-51:side<0?193:-13)
        const range=Math.max(wash?15:8.5,Math.hypot(dx,dn)*1.9)*Math.max(1,1/camera.aspect)
        if(target)look(o.x+dx*.35,o.y+dn*.35,1.22,range,angle,7)
        else look(o.x+dx*.5,o.y+dn*.5,wash?3.6:1.55,range,angle,wash?46:5)
        return
      }
    }
    if(o.model==='V10')return focus(o)
    const a=(o.deg+90)*DEG
    look(o.x+1.65*Math.cos(a),o.y+1.65*Math.sin(a),1.32,Math.max(4,3/camera.aspect),116-a/DEG,40)
  }
  // Selection ring in physical space, with an overlaid clickable pin in screen space.
  const mark=new T.Mesh(new T.RingGeometry(.973,1,96),new T.MeshBasicMaterial({color:0xffb42b,transparent:true,opacity:.96,side:T.DoubleSide,depthTest:true,depthWrite:false}))
  mark.rotation.x=-Math.PI/2;mark.renderOrder=4;scene.add(mark)
  const ray=new T.Raycaster(),ground=new T.Plane(zUp,0)
  let w=0,h=0,enabled=true,layer={}
  function cast(x,y){
    ray.setFromCamera({x:x/w*2-1,y:1-y/h*2},camera)
    return ray.ray.intersectPlane(ground,new V())
  }
  function project(x,y,z=0){
    const v=new V(x,z,-y).project(camera)
    return v.z>=1||v.z< -1 ? [-999,-999] : [(v.x+1)*w/2,(1-v.y)*h/2]
  }
  function locate(x,y){
    const p=cast(x,y)
    if(!p)return null
    return [p.x,-p.z]
  }
  function pick(x,y){
    cast(x,y)
    const candidates=picks.filter(obj=>!obj.userData.record.tripHidden && layer[obj.userData.record.kind] && (obj.userData.record.kind!=='car'||camera.position.distanceToSquared(obj.parent.getWorldPosition(new V()))<500**2))
    if(highId>=0)candidates.push(...highPanels)
    if(layer.mirror)candidates.push(...[plates,nearBase,nearDish,detailBase,detailDish].filter(a=>a.count))
    const hit=ray.intersectObjects(candidates,false)[0]
    if(hit){
      if(hit.object.userData.record)return hit.object.userData.record.id
      return 'H'+String(hit.object.userData.ids[hit.instanceId]).padStart(5,'0')
    }
    if(!layer.mirror)return null
    // In the overview, accept the closest projected pivot for narrow gaps.
    const aim=ray.ray.intersectPlane(new T.Plane(zUp,-3.5),new V())
    if(!aim)return null
    const r=Math.max(3.8,aim.distanceTo(camera.position)*.8*7/h)
    let best=9.5**2,idx=-1
    for(const [,batch] of tileMap){
      if(positions[batch[0]].distanceToSquared(aim)>(180+r)**2) continue
      for(const i of batch){
        const p=positions[i];if(p.distanceToSquared(aim)>r*r*4)continue
        const [sx,sy]=project(p.x,-p.z,3.5)
        const d=(sx-x)**2+(sy-y)**2
        if(d<best){best=d;idx=i}
      }
    }
    return idx<0?null:'H'+String(idx).padStart(5,'0')
  }
  function setFrame(bounds){
    // Extend the projection behind the drawer without cropping the canvas.
    if(bounds)camera.setViewOffset(bounds.width,bounds.height,0,-bounds.top,w,h)
    else{
      camera.aspect=w/h
      camera.clearViewOffset()
    }
  }
  function resize(bounds){
    w=canvas.clientWidth;h=canvas.clientHeight
    if(!w||!h)return
    setFrame(bounds)
    render.setSize(w,h,false)
  }
  function look(x,n,y,r,angle=0,el=43){
    const a=angle*DEG,e=el*DEG
    orbit.target.set(x,y,-n)
    camera.position.set(x+r*Math.cos(e)*Math.sin(a),y+r*Math.sin(e),-n+r*Math.cos(e)*Math.cos(a))
    orbit.update();change()
  }
  let flight=null
  function snapshot(){
    const v=camera.position.clone().sub(orbit.target)
    return {target:orbit.target.clone(),radius:v.length(),az:Math.atan2(v.x,v.z),el:Math.asin(v.y/v.length())}
  }
  function fly(start){
    flight=null
    if(!start||matchMedia('(prefers-reduced-motion: reduce)').matches)return
    const end=snapshot()
    flight={start,end,path:cameraPath(start.target.distanceTo(end.target),start.radius,end.radius)}
    advance()
  }
  function advance(){
    if(!flight)return
    const {start,end,path}=flight,{k,lift}=path(),turn=end.az-start.az
    const a=start.az+k*Math.atan2(Math.sin(turn),Math.cos(turn)),e=start.el+k*(end.el-start.el)
    const r=start.radius+(end.radius-start.radius)*k+lift
    orbit.target.lerpVectors(start.target,end.target,k)
    camera.position.set(r*Math.cos(e)*Math.sin(a),r*Math.sin(e),r*Math.cos(e)*Math.cos(a)).add(orbit.target)
    orbit.update()
    if(k===1)flight=null
    else change()
  }
  orbit.addEventListener('start',()=>flight=null)
  function preset(name){
    switch(name){
      case 'panorama':look(0,0,84,Math.max(553,598/camera.aspect),28,34);break
      case 'top':look(0,0,0,Math.max(2900,3090/camera.aspect),0,89);break
      case 'center':look(0,5,95,Math.max(510,363/camera.aspect),26,35);break
      case 'south':look(0,-175,1.5,275,0,64);break
      case 'fleet':look(1,-180,1.5,Math.max(27,32/camera.aspect),-21,24);break
      default:{
        const r=Math.max(2160,(camera.aspect<.85?3220:2740)/camera.aspect),shift=685000/r
        look(-.24192*shift,-.97030*shift,0,r,-14,41)
      }
    }
  }
  function focus(o){
    const a=camera.aspect<1?Math.min(2,1/camera.aspect):1
    if(o.kind==='mirror'){
      const n=normal[+o.id.slice(1)],az=Math.atan2(n.x,n.z)/DEG
      look(o.x,o.y,3,16*a,az-14,32)
    }else if(o.asset==='Pickup02')look(o.x,o.y,1,10.5*a,50,38)
    else if(o.kind==='car')look(o.x,o.y,o.asset==='Observer07'?.55:1.75,(o.asset==='Observer07'?4:16)*a,-48,18)
    else if(o.id==='T01')look(0,0,118,415,32,17)
    else if(o.kind==='facility'){
      const [x,y,u,v]=site.shapes[o.asset].bbox
      look(o.x,o.y,Math.min(10,(u-x)*.16),Math.max(32,Math.hypot(u-x,v-y)*1.65)*a,-27,33)
    }
  }
  function draw(selected,layers){
    if(!enabled)return
    advance()
    layer=layers;plantShade.visible=layers.facility;detail(selected,layers)
    const tracking=window.CSPBusiness?.state
    if(tracking){
      tilt(tracking.angles)
      sun.intensity=0.75+tracking.light/680*1.35
      lights.intensity=1.25+tracking.light/680*.53
    }
    const eye=camera.position
    for(const {mesh,o} of facilities){
      mesh.visible=layers.facility
      mesh.geometry=(selected?.id===o.id&&geometry[o.asset+'0'])||geometry[o.asset+(eye.distanceTo(mesh.position)<(o.id==='T01'?720:360)?1:2)]
    }
    for(const {model,shadow,o,offset,original} of cars){
      const hi=highCars.get(o.id)
      if(o.tripCar||model.position.x!==o.x||model.position.z!==-o.y||model.rotation.y!==-o.deg*DEG){
        model.position.set(o.x,model.position.y,-o.y);model.rotation.y=-o.deg*DEG
        shadow.rotation.y=0;shadow.rotation.order='YXZ';shadow.rotation.y=(original-o.deg)*DEG
        shadow.position.copy(offset).applyAxisAngle(zUp,shadow.rotation.y);shadow.position.x+=o.x;shadow.position.z-=o.y
      }
      if(hi){
        hi.position.set(o.x,hi.position.y,-o.y)
        // Cloning a yaw beyond 90° can leave equivalent X/Z rotations of pi.
        hi.rotation.set(0,-o.deg*DEG,0)
      }
      const d2=eye.distanceToSquared(model.position)
      const show=layers.car&&!o.tripHidden&&d2<500**2,use=show&&hi&&(selected?.id===o.id||(o.id==='V02'&&d2<350**2)||(o.tripCar&&d2<95**2))
      shadow.visible=show;model.visible=show&&!use
      if(hi)hi.visible=!!use
      if(show&&o.tripCar&&o.model!=='V07'){
        service(use?hi:model,tracking?.units?.[+o.id.slice(1)-1],tracking)
      }
    }
    for(const group of arrays)group.visible=layers.mirror
    roadGroup.visible=layers.road
    if(layers.mirror)field(selected?.id)
    mark.visible=!!selected&&layers[selected.kind]
    if(mark.visible){
      const o=selected
      const r=o.kind==='mirror'?4.6:o.kind==='car'?({V02:3.3,V10:4.4,V07:.95}[o.model||o.id]):Math.max(6,site.shapes[o.asset].bbox[2]*1.26)
      mark.scale.setScalar(r);mark.position.set(o.x,.06,-o.y)
    }
    camera.near=Math.max(.07,Math.min(120,orbit.getDistance()*.031))
    camera.far=16000;camera.updateProjectionMatrix();camera.updateMatrixWorld()
    const first=Math.max(550,orbit.getDistance()*1.06)
    scene.fog.near=first;scene.fog.far=first+4350
    render.render(scene,camera)
    return {angle:orbit.getAzimuthalAngle(),range:orbit.getDistance(),mirrors:plates.count+nearDish.count+detailDish.count+(highId>=0?1:0)}
  }
  function zoom(scale){
    flight=null
    const diff=camera.position.clone().sub(orbit.target)
    camera.position.copy(orbit.target).add(diff.multiplyScalar(scale));orbit.update();change()
  }
  function north(){look(orbit.target.x,-orbit.target.z,orbit.target.y,orbit.getDistance(),0,Math.max(38,90-orbit.getPolarAngle()/DEG))}
  orbit.addEventListener('change',()=>{
    const t=orbit.target
    if(Math.abs(t.x)>1350||Math.abs(t.z)>1350||t.y>247||t.y<0){
      t.x=T.MathUtils.clamp(t.x,-1350,1350); t.z=T.MathUtils.clamp(t.z,-1350,1350);t.y=T.MathUtils.clamp(t.y,0,247)
    }
    if(enabled)change()
  })
  canvas.addEventListener('webglcontextlost',e=>{e.preventDefault();failure('三维图形上下文丢失')})
  resize()
  return {resize,setFrame,look,preset,draw,project,locate,pick,zoom,north,focus,armView,gpu,fly,snapshot,
    distanceTo(o){return Math.hypot(camera.position.x-o.x,camera.position.z+o.y,camera.position.y)},
    panMode(enabled){
      orbit.mouseButtons.LEFT=enabled?T.MOUSE.PAN:T.MOUSE.ROTATE
      orbit.mouseButtons.RIGHT=enabled?T.MOUSE.ROTATE:T.MOUSE.PAN
      orbit.touches.ONE=enabled?T.TOUCH.PAN:T.TOUCH.ROTATE
      canvas.style.cursor=enabled?'move':'grab'
    },
    follow(x,y){
      if(flight){flight.end.target.x=x;flight.end.target.z=-y;return}
      const shift=new V(x-orbit.target.x,0,-y-orbit.target.z)
      camera.position.add(shift);orbit.target.add(shift);orbit.update();change()
    },
    trackArm(id){
      armView(id)
      if(flight){flight.end=snapshot();advance()}
    },
    setActive(value){enabled=orbit.enabled=value;if(!value)flight=null},
    center:()=>[orbit.target.x,-orbit.target.z,orbit.getDistance()*.8]}
}
