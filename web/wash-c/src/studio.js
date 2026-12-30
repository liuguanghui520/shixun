import * as T from 'three'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js'
import { cars } from './vehicle.js'

const PI = Math.PI
const clamp = T.MathUtils.clamp

// Longitudinal axis +X faces forward. The driver's left is -Z.
export function createStudio(canvas, initial, metrics) {
  let state = initial
  const renderer = new T.WebGLRenderer({ canvas, alpha: true, antialias: true, powerPreference: 'high-performance' })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.toneMapping = T.ACESFilmicToneMapping
  const scene = new T.Scene()
  const camera = new T.PerspectiveCamera(30, 1, .08, 75)
  const pmrem = new T.PMREMGenerator(renderer)
  const room = new RoomEnvironment()
  const environment = pmrem.fromScene(room, .04)
  scene.environment = environment.texture
  room.dispose()
  pmrem.dispose()

  const ambient = new T.HemisphereLight(0xf2f7ff, 0x8094bf, 1.25)
  const key = new T.DirectionalLight(0xfffaff, 2.3)
  key.position.set(3, 6, -3)
  const rim = new T.DirectionalLight(0xceddff, 2.8)
  rim.position.set(-3, 2, 4)
  scene.add(ambient, key, rim)

  function group(parent, x = 0, y = 0, z = 0) {
    const g = new T.Group()
    g.position.set(x, y, z)
    parent.add(g)
    return g
  }
  const body = group(scene)
  const paint = new T.MeshPhysicalMaterial({color: 0x1465d6, metalness: .65, roughness: .25,
    clearcoat: .84, clearcoatRoughness: .21, side: T.DoubleSide })
  const mat = (color, metalness = 0, roughness = .4) => new T.MeshStandardMaterial({
    color, metalness, roughness, side: T.DoubleSide
  })
  const glass = mat(0x102135, .65, .135)
  const dark = mat(0x0c1420, .45, .33)
  const rubber = mat(0x0b0d10, .01, .83)
  const silver = mat(0xc4cedb, .88, .22)
  const chrome = mat(0x6b798c, .89, .24)
  const seat = mat(0x303a4b, .15, .7)
  const brake = mat(0xd12e13, .24)
  const lamp = mat(0x9dbad6, .48, .28)
  const tail = mat(0x820316, .32, .22)
  const running = mat(0xd5eeff)
  running.emissive.set(0xc9eeff)
  running.emissiveIntensity = 1.7
  const tyres = [], doors = [], pools = []
  function mesh(p, geo, material, x = 0, y = 0, z = 0) {
    const m = new T.Mesh(geo, material)
    m.position.set(x, y, z)
    p.add(m)
    return m
  }
  function box(p, material, x,y,z, a,b,c, r = 0) {
    return mesh(p, r ? new RoundedBoxGeometry(a,b,c,2,r) : new T.BoxGeometry(a,b,c), material,x,y,z)
  }
  function rod(p, material, points, radius, smooth = false) {
    const v = points.map(a => new T.Vector3(...a))
    const curve = v.length === 2 ? new T.LineCurve3(...v) : new T.CatmullRomCurve3(v, false, 'catmullrom', smooth ? .5 : .06)
    return mesh(p, new T.TubeGeometry(curve, v.length === 2 ? 1 : v.length * 5, radius, 7, false), material)
  }
  // Build a connected skin with shared vertices across each cross section.
  function skin(p, material, rows, omit) {
    const count = rows[0].length, index = []
    const geo = new T.BufferGeometry()
    geo.setAttribute('position', new T.Float32BufferAttribute(rows.flat(2), 3))
    for (let i = 0; i < rows.length-1; i++) {
      for (let j = 0; j < count-1; j++) {
        if (omit?.(i,j)) continue
        const a = i*count+j, b = a+count
        index.push(a,b,b+1, a,b+1,a+1)
      }
    }
    geo.setIndex(index)
    geo.computeVertexNormals()
    return mesh(p,geo,material)
  }
  function disk(p, material, radius, depth, z, n = 48) {
    const m = mesh(p,new T.CylinderGeometry(radius,radius,depth,n),material,0,0,z)
    m.rotation.x = PI/2
    return m
  }
  function ring(p, material, radius, tube, z) {
    return mesh(p, new T.TorusGeometry(radius,tube,10,64),material,0,0,z)
  }
  function fade(color,opacity) {
    const c = document.createElement('canvas')
    c.width = c.height = 128
    const ctx = c.getContext('2d')
    const grad = ctx.createRadialGradient(64,64,0,64,64,64)
    for (const [k,v] of [[0,1],[.4,.82],[.72,.36],[1,0]]) grad.addColorStop(k,'rgba(255,255,255,' + v + ')')
    ctx.fillStyle = grad
    ctx.fillRect(0,0,128,128)
    return new T.MeshBasicMaterial({map:new T.CanvasTexture(c), color, transparent:true, depthWrite:false, opacity})
  }
  function ground(material,x,z,w,d) {
    const m = mesh(scene,new T.PlaneGeometry(w,d),material,x,.002,z)
    m.rotation.x = -PI/2
    return m
  }
  const shadow = fade(0x17223a,.64)
  ground(shadow,0,0,6.2,3.15)
  ground(shadow,0,0,5.35,2.28)
  const contact = fade(0x050914,.92)

  // Rounded shoulder, sculpted hood, and four cut-out wheel arches.
  const stations = [
    [-2.34,.71,.97],[-2.29,.83,1.02],[-2.14,.94,1.05],[-1.85,.988,1.065],
    [-1.5,1.005,1.075],[-.97,.976,1.03],[.1,.957,1.012],[.92,.97,1.002],
    [1.5,.998,.998],[1.85,.989,.956],[2.12,.941,.895],[2.32,.813,.844],[2.38,.684,.805]
  ]
  function sample(x,col) {
    const i = Math.max(1,stations.findIndex(row => row[0] >= x))
    const a = stations[i-1], b = stations[i]
    return T.MathUtils.lerp(a[col],b[col],clamp((x-a[0])/(b[0]-a[0]),0,1))
  }
  const archY = x => {
    const dx = Math.abs(Math.abs(x)-1.5)
    return dx < .484 ? .404 + Math.sqrt(.484**2-dx**2) : .205
  }
  const sections = []
  for (let i=0;i<=188;i++) {
    const x = -2.34+4.72*i/188
    const w = sample(x,1), h = sample(x,2), y = archY(x)
    const flare = Math.max(0,1-Math.abs(Math.abs(x)-1.5)*1.9)
    const half = [
      [x,y,w-.036],[x,y+(h-y)*.17,w-.017],[x,y+(h-y)*.55,w-.007],
      [x,y+(h-y)*.78,w],[x,h-.054,w-.018],[x,h-.008,w-.098],
      [x,h+.004,w-.174],[x,h-.014,w-.24],[x,h+.004-flare*.052,w*.53]
    ]
    sections.push([...half,[x,h+.021-flare*.046,0],...half.slice().reverse().map(([X,Y,Z])=>[X,Y,-Z])])
  }
  // Leave a real cabin opening between the A and B pillars. The moving
  // panels cover the lip when closed, and expose the cockpit when open.
  skin(body,paint,sections,(i,j)=>{
    const x = sections[i][0][0]
    if (x > -.395 && x < .722) return true
    return x > -1.25 && x < .82 && j >= 5 && j < 13
  })
  for (const i of [0,sections.length-1]) {
    const row = sections[i]
    skin(body,paint,[row,row.map(([x,,z])=>[x,.205,z])])
  }
  box(body,rubber,0,.254,0,4.45,.17,1.56,.065)
  box(body,dark,-1.29,.58,0,1.77,.65,1.54,.12)
  box(body,dark,1.5,.511,0,1.46,.55,1.54,.12)
  box(body,seat,.775,.91,0,.45,.21,1.71,.075)
  box(body,dark,.195,.56,0,1.19,.38,.25,.07)
  box(body,chrome,.24,.756,0,.57,.019,.146,.009)
  const steering = group(body,.431,1.021,-.436)
  steering.rotation.y = PI/2
  steering.rotation.x = -.24
  ring(steering,rubber,.165,.019,0)
  disk(steering,seat,.068,.069,0)
  box(steering,dark,0,0,0,.307,.041,.03)
  box(steering,dark,0,-.09,0,.038,.14,.03)
  // Tinted wraparound glazing and the roof.
  const canopy = [
    [-1.88,1.057,.825],[-1.65,1.164,.806],[-1.26,1.365,.749],[-.96,1.463,.714],
    [-.64,1.502,.705],[-.50,1.507,.705],[.04,1.492,.71],[.32,1.436,.738],[.66,1.262,.787],[1.061,1.003,.843]
  ]
  skin(body,glass,canopy.map(([x,h,w]) => [
    [x,1.0,-.88],[x,h,-w],[x,h+.033,-w*.75],[x,h+.05,0],[x,h+.033,w*.75],[x,h,w],[x,1.0,.88]
  ]), (i,j)=>i>=5 && (j===0 || j===5))
  box(body,dark,-1.114,.988,0,1.37,.12,1.77,.05)
  for (const side of [-1,1]) {
    const chair=group(body,-.047,0,.438*side)
    box(chair,seat,0,.492,0,.577,.154,.536,.068)
    box(chair,seat,-.247,.795,0,.151,.646,.529,.072).rotation.z=.21
    box(chair,dark,-.319,1.166,0,.163,.223,.297,.074).rotation.z=.22
    for(const s of [-1,1]) {
      box(chair,dark,-.181,.793,.223*s,.19,.548,.101,.042).rotation.z=.21
      box(chair,dark,.021,.519,.234*s,.499,.177,.084,.04)
    }
    box(body,paint,.132,.247,.871*side,1.66,.116,.154,.055)
    box(body,dark,.134,.315,.821*side,1.395,.04,.213,.018)
    rod(body,dark,[[-.39,.299,.864*side],[-.399,.773,.904*side],[-.405,1.021,.839*side]],.021)
    rod(body,dark,[[.733,.309,.917*side],[.731,.862,.926*side],[.737,1.011,.876*side]],.025)
    // Body-colour roof rail, bright window surround and black B pillar.
    const rail = canopy.map(([x,h,w])=>[x,h,w*side])
    rod(body,paint,rail,.044,true)
    rod(body,chrome,rail.map(([x,h,z])=>[x,h-.046,z+.006*side]),.012,true)
    rod(body,dark,[[-.425,1.014,.878*side],[-.55,1.49,.71*side]],.048)
    rod(body,silver,[[-1.8,1.065,.875*side],[-.44,1.042,.893*side]],.012,true)
    skin(body,paint,[
      [[-1.94,1.05,.87*side],[-1.66,1.06,.883*side]],
      [[-1.27,1.382,.75*side],[-1.12,1.342,.774*side]],
      [[-.97,1.474,.722*side],[-.94,1.444,.737*side]]
    ])
    // Hinged front door with inset glazed upper frame, mirror and handle.
    const pivot = group(body,.834,0,.928*side)
    doors.push({pivot,side})
    const local = (x,y,z) => [x-.834,y,(z-.928)*side]
    const panel = [
      [-.47,.684,.27,.285,.893],[-.498,.755,.367,.345,.947],
      [-.49,.8,.72,.68,.968],[-.47,.827,.96,.949,.965],[-.43,.828,1.044,1.019,.885]
    ]
    // Each row uses a subtle convex highlight along the centre of the door.
    const rows = panel.map(([l,r,h,k,z])=>[local(l,h,z),local((l+r)/2,(h+k)/2,z+.008),local(r,k,z+.009)])
    skin(pivot,paint,rows)
    for (const col of [0,2]) rod(pivot,dark,rows.map(row=>row[col]),.006)
    rod(pivot,dark,rows[0],.007)
    const frame = [
      [local(-.432,1.034,.896),local(1.016,1.012,.861)],
      [local(-.466,1.268,.811),local(.634,1.26,.797)],
      [local(-.5,1.492,.716),local(.315,1.434,.741)]
    ]
    skin(pivot,glass,frame)
    rod(pivot,dark,[frame[0][0],frame[2][0],frame[2][1],frame[1][1],frame[0][1]],.021)
    rod(pivot,chrome,frame[0],.013)
    box(pivot,dark,...local(-.264,.89,.972),.208,.036,.025,.012)
    box(pivot,silver,...local(-.264,.897,.983),.164,.015,.011,.005)
    box(pivot,seat,...local(.162,.651,.875),1.16,.669,.048,.024)
    box(pivot,dark,...local(.131,.615,.823),.91,.124,.115,.052)
    box(pivot,chrome,...local(.302,.801,.839),.224,.037,.034,.016)
    box(pivot,rubber,...local(.162,.401,.838),.784,.087,.068,.032)
    rod(pivot,dark,[local(.67,1.027,.871),local(.648,1.1,1.045)],.028)
    box(pivot,dark,...local(.62,1.12,1.072),.153,.108,.224,.043)
    box(pivot,paint,...local(.635,1.144,1.078),.155,.083,.232,.04)
    box(pivot,silver,...local(.54,1.127,1.081),.014,.068,.177,.007)
    box(body,dark,-.7,.917,.977*side,.177,.025,.019,.009)
    rod(body,dark,[[-1.39,1.06,.896*side],[-1.17,.923,.986*side],[-.984,.65,.969*side],[-.84,.27,.917*side]],.006)
    box(body,dark,0,.21,.927*side,2.04,.115,.092,.04)
    box(body,chrome,-.02,.226,.976*side,1.9,.021,.015)
    // Separate tyre, machined split spokes, ventilated rotor and red calliper.
    for (const x of [-1.5,1.5]) {
      const arch = Array.from({length:41},(_,i)=>{
        const a = PI*i/40, xx = x+.48*Math.cos(a)
        return [xx,.408+.478*Math.sin(a),(sample(xx,1)-.029)*side]
      })
      rod(body,dark,arch,.024,true)
      rod(body,paint,arch.map(([xx,y,z])=>[xx,y+.017,z+side*.007]),.012,true)
      ground(contact,x,.87*side,.98,.65)
      const wheel = group(body,x,.418,.86*side)
      wheel.rotation.y = side===1 ? 0 : PI
      const tyre = group(wheel)
      tyres.push({tyre,side})
      disk(tyre,rubber,.403,.225,0)
      for (const z of [-.077,0,.077]) ring(tyre,rubber,.37,.048,z)
      for (const r of [.315,.33,.373]) ring(tyre,rubber,r,.004,.124)
      disk(tyre,dark,.302,.022,.117)
      ring(tyre,silver,.297,.009,.13)
      disk(tyre,chrome,.219,.01,.131)
      ring(tyre,silver,.199,.004,.136)
      box(wheel,brake,-.173,.018,.146,.068,.214,.035,.017)
      for (let j=0;j<5;j++) {
        const hub = group(tyre)
        hub.rotation.z = j*PI*.4
        for (const sign of [-1,1]) {
          const spoke = box(hub,silver,sign*.038,.17,.169,.034,.244,.022,.007)
          spoke.rotation.z = sign*-.367
          const inset = box(hub,dark,sign*.022,.178,.168,.021,.22,.021)
          inset.rotation.z = sign*-.3
        }
        box(hub,chrome,0,.094,.17,.055,.105,.025,.01)
      }
      disk(tyre,dark,.064,.04,.17)
      ring(tyre,silver,.056,.005,.19)
      disk(tyre,silver,.027,.012,.19,6)
    }
    // Headlamp blades follow the rounded front corner.
    const strip = [[2.392,.715,.35*side],[2.375,.728,.675*side],[2.285,.746,.833*side],[2.087,.803,.939*side]]
    rod(body,dark,strip,.061,true)
    rod(body,running,strip.map(([x,y,z])=>[x+.039,y+.023,z+side*.023]),.014,true)
    for (let j=0;j<4;j++) box(body,lamp,2.445-j*.004,.701,(.408+j*.074)*side,.02,.038,.055,.009)
    const intake = group(body,2.315,.394,.716*side)
    intake.rotation.y = -side*.38
    box(intake,dark,0,0,0,.135,.261,.196,.052)
    for (let i=0;i<3;i++) box(intake,chrome,.069,-.06+i*.058,0,.012,.011,.143)
    rod(body,tail,[[-2.375,.814,.3*side],[-2.356,.82,.724*side],[-2.2,.846,.922*side],[-1.93,.918,.965*side]],.035,true)
    rod(body,dark,[[1.04,1.004,.687*side],[1.56,.97,.699*side],[2.16,.855,.628*side]],.005,true)
    const pool = fade(0xa7daff,.5)
    ground(pool,3.11,.653*side,2.55,1.08)
    pools.push(pool)
  }
  box(body,dark,2.38,.415,0,.089,.317,1.18,.043)
  for(let i=0;i<6;i++) box(body,chrome,2.427,.29+i*.046,0,.019,.008,1.13)
  box(body,dark,2.288,.211,0,.27,.083,1.641,.04)
  box(body,dark,-2.303,.271,0,.195,.17,1.725,.072)
  for (const s of [-1,1]) {
    box(body,tail,-2.382,.327,s*.635,.028,.035,.24,.013)
    box(body,chrome,-2.357,.508,s*.529,.032,.036,.172,.016)
    box(body,dark,-2.359,.531,s*.664,.037,.23,.06,.017)
    for(const z of [.11,.29,.46]) box(body,rubber,-2.384,.215,z*s,.121,.113,.025,.011)
  }
  box(body,silver,-2.355,.718,0,.028,.057,.099,.011).rotation.x=PI/4
  box(body,tail,-2.368,.82,0,.041,.05,1.436,.018)
  box(body,dark,-2.328,1.006,0,.078,.065,1.637,.027)
  box(body,silver,2.393,.73,0,.024,.059,.109,.012).rotation.x = PI/4

  const screen = document.createElement('canvas')
  screen.width = 512
  screen.height = 128
  const ctx = screen.getContext('2d')
  const led = new T.CanvasTexture(screen)
  led.colorSpace = T.SRGBColorSpace
  const panelMat = new T.MeshBasicMaterial({map:led,toneMapped:false})
  for (const end of [1,-1]) {
    const x = end > 0 ? 2.453 : -2.371, y = end>0?.463:.558
    box(body,dark,x,y,0,.039,.205,.729,.019)
    mesh(body,new T.PlaneGeometry(.69,.172),panelMat,x+.021*end,y,0).rotation.y=end*PI/2
  }
  function display() {
    ctx.fillStyle='#031321'
    ctx.fillRect(0,0,512,128)
    ctx.font='bold 49px Consolas, monospace'
    ctx.textBaseline='middle'
    ctx.fillStyle='#effdff'
    ctx.fillText(state.vehicleId,20,64)
    ctx.fillStyle=state.engine?'#4aedff':'#ffb047'
    ctx.fillText(state.engine?Math.round(state.speed)+' KM/H':'OFF',271,64)
    led.needsUpdate=true
  }

  const angles={orbit:-.83,front:0,side:-PI/2,rear:PI}
  let yaw=angles[state.view], elevation=state.view==='orbit'?.294:.17, targetYaw=yaw, targetElevation=elevation, zoom=1
  let aspect=1, pointer
  function resize() {
    const w = canvas.clientWidth, h = canvas.clientHeight
    if (w<1||h<1) return
    aspect=w/h
    camera.aspect=aspect
    camera.updateProjectionMatrix()
    renderer.setSize(w,h,false)
  }
  const observer = new ResizeObserver(resize)
  observer.observe(canvas)
  resize()
  function apply(next) {
    if (state.view!==next.view || state.vehicleId!==next.vehicleId) {
      targetYaw=angles[next.view]
      targetElevation=next.view==='orbit'?.294:.17
      zoom=1
    }
    state=next
    paint.color.set(cars.find(c=>c.id===state.vehicleId).color)
    renderer.toneMappingExposure=state.night?.66:1.04
    scene.environmentIntensity=state.night?.55:.94
    ambient.intensity=state.night?.39:1.25
    key.intensity=state.night?.89:2.3
    rim.intensity=state.night?3.6:2.8
    lamp.emissive.set(state.headlight?0xb5dcff:0)
    lamp.emissiveIntensity=state.night?4:2
    running.emissiveIntensity=state.headlight?2:0
    running.color.set(state.headlight?0xe0f5ff:0x6a7789)
    tail.emissive.set(state.engine||state.headlight?0xe00011:0)
    for (const light of pools) light.opacity=state.headlight?(state.night?.68:.23):0
    display()
    canvas.style.cursor=state.view==='orbit'?'grab':'default'
  }
  apply(initial)
  canvas.onpointerdown=e=>{
    if(state.view!=='orbit')return
    canvas.setPointerCapture(e.pointerId)
    pointer=[e.clientX,e.clientY]
    canvas.style.cursor='grabbing'
  }
  canvas.onpointermove=e=>{
    if (!pointer) return
    targetYaw+=(e.clientX-pointer[0])*.009
    targetElevation=clamp(targetElevation+(e.clientY-pointer[1])*.008,.045,1.18)
    pointer=[e.clientX,e.clientY]
  }
  canvas.onlostpointercapture=()=>{pointer=null;canvas.style.cursor='grab'}
  canvas.onwheel=e=>{
    if(state.view!=='orbit')return
    e.preventDefault()
    zoom=clamp(zoom+e.deltaY*.00069,.75,1.55)
  }
  let last=performance.now(), measured=last, frames=0
  function animate(now) {
    const dt=clamp((now-last)/1000,0,.22)
    last=now
    for(const {pivot,side} of doors) {
      const open = side < 0 ? state.leftDoor : state.rightDoor
      pivot.rotation.y=T.MathUtils.damp(pivot.rotation.y,open?side*1.07:0,6,dt)
    }
    for(const {tyre,side} of tyres) tyre.rotation.z -= side*dt*state.speed/3.6/.418
    const delta=targetYaw-yaw
    yaw+=Math.atan2(Math.sin(delta),Math.cos(delta))*(1-Math.exp(-dt*7))
    elevation=T.MathUtils.damp(elevation,targetElevation,7,dt)
    const span = 3.95+1.17*Math.abs(Math.sin(yaw))
    const dist = Math.max(span/(.449*aspect),5.95+elevation*8.85)*zoom
    // Centre the projected silhouette instead of the chassis origin.
    camera.setViewOffset(aspect,1,.04*aspect*Math.sin(2*yaw),.032,aspect,1)
    camera.position.set(dist*Math.cos(elevation)*Math.cos(yaw),.69+dist*Math.sin(elevation),dist*Math.cos(elevation)*Math.sin(yaw))
    camera.lookAt(0,.68,0)
    renderer.render(scene,camera)
    frames++
    if(now-measured>=1000) {
      metrics({fps:frames*1000/(now-measured),api:'WebGL 2'})
      measured=now
      frames=0
    }
  }
  renderer.setAnimationLoop(animate)
  return {apply,dispose() {
    renderer.setAnimationLoop(null)
    observer.disconnect()
    const materials=new Set()
    scene.traverse(obj=>{
      obj.geometry?.dispose()
      if(obj.material) materials.add(obj.material)
    })
    for (const m of materials) {m.map?.dispose();m.dispose()}
    environment.dispose()
    renderer.dispose()
    renderer.forceContextLoss()
  }}
}
