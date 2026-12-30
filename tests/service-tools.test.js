'use strict';
const test=require('node:test');
const assert=require('node:assert/strict');
const {gunzipSync}=require('node:zlib');
global.window=global;
global.self=global;
require('../scene/three-local');
require('../scene/service-tools');
require('../scene/site-assets');
const T=THREE,V=T.Vector3;
const close=(a,b)=>assert.ok(Math.abs(a-b)<1e-4,a+' vs '+b);

test('front rescue raises the entire boom over the cab in both directions',()=>{
  const pickup=new T.Group(),animate=ServiceTools.repair(pickup);
  const mount=pickup.getObjectByName('Arm_|_Base');
  const cab=new T.Box3(new V(-1.15,0,-2.7),new V(1.15,1.97,.86));
  const bounds=new T.Box3();
  for(const x of [-1,0,1]){
    const victim={model:'V07',pose:{x,y:4.7,deg:180}};
    for(let i=0;i<=240;i++){
      animate({ratio:i/240},null,null,victim);
      pickup.updateMatrixWorld(true);
      mount.traverseVisible(o=>{
        if(!o.isMesh)return;
        bounds.setFromObject(o,true);
        assert.ok(!bounds.intersectsBox(cab),'cab collision at '+i+' / 240, x='+x);
      });
    }
    animate({ratio:.5},null,null,victim);
    const tip=pickup.getObjectByName('Arm_|_J6').localToWorld(new V(.187,0,0));
    close(tip.y,.42);
    close(tip.z,-4.7+.48+.04*(4.7+1.42)/Math.hypot(x-.25,4.7+1.42));
    animate();
    close(pickup.getObjectByName('Arm_|_J1').position.length(),0);
  }
});

test('mirror repairs select a part height and remain repeatable at frozen progress',()=>{
  const pickup=new T.Group(),animate=ServiceTools.repair(pickup);
  pickup.rotation.y=2.4;
  const mirror=new T.Matrix4().makeTranslation(4.85,0,0);
  function tip(ratio,part){
    animate({ratio},mirror,{type:'part',part});
    return pickup.getObjectByName('Arm_|_J6').localToWorld(new V(.187,0,0));
  }
  const first=tip(.5,1);
  close(first.y,1.46);
  close(tip(.5,3).y,2.36);
  close(tip(.5,1).distanceTo(first),0);
});

test('both brush passes stay on the tilted glass and stow after interruption',async()=>{
  const glb=gunzipSync(Buffer.from(CSP_ASSETS.Cleaner10,'base64'));
  // Use the real vehicle joints without loading browser textures in Node.
  const loader=new T.GLTFLoader();
  loader.register(parser=>({name:'noTextures',beforeRoot(){
    parser.json.materials=parser.json.materials.map(()=>({}));
  }}));
  const {scene}=await loader.parseAsync(glb.buffer.slice(glb.byteOffset,glb.byteOffset+glb.length),'');
  const animate=ServiceTools.cleaner(scene),roll=scene.getObjectByName('PV10_Brush_Roll');
  scene.rotation.y=-2.7;scene.updateMatrixWorld(true);
  const rest=roll.getWorldPosition(new V());
  const mirror=new T.Matrix4().makeRotationX(.61).setPosition(4.85,0,0);
  const inverse=mirror.clone().invert();
  for(const [ratio,x,z] of [[.24,-2.76,-.87],[.5,2.76,0],[.76,-2.76,.87]]){
    animate({ratio},mirror);
    const center=roll.getWorldPosition(new V()).applyMatrix4(inverse);
    close(center.x,x);close(center.y,3.85+.5);close(center.z,z);
    close(roll.localToWorld(new V(0,0,1.6)).applyMatrix4(inverse).y,center.y);
  }
  animate();
  close(roll.getWorldPosition(new V()).distanceTo(rest),0);
  close(roll.rotation.z,0);
});
