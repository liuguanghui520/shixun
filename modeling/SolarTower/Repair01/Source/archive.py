"""Animated six-axis Blender and self-contained GLB for offline review at 24 fps."""
import sys,math,struct,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent))
import bpy,bmesh,numpy as np
import assemble,motion,contact
from assemble import pub,D
from mathutils import Matrix,Vector
pub.clear()
parts,parent=assemble.build(0,True)
sc=bpy.context.scene
sc.render.fps=24;sc.frame_start=0;sc.frame_end=576
sc.render.resolution_x=1920;sc.render.resolution_y=1080
def group(name,root,offset=(0,0,0)):
    o=pub.group(name);o.parent=root;o.location=offset;o.empty_display_size=.05
    return o
def kf(o,path,f):o.keyframe_insert(data_path=path,frame=f)
p01=group('P01 | Truck',parent)
h=group('H00000 | Service',parent,(1.90,-1.42,0))
h.rotation_euler[2]=-math.pi/2
socket=group('E5 | Upper',h,(.139,-.342,1.646))
for k in ['Pedestal','Dish','Status','Housing']:
    for o in parts[k]:o.parent=h if k in ['Pedestal','Dish'] else socket
rotor=group('Slot | Y',socket)
parts['Rotor'][0].parent=rotor
links=[]
for i,k in enumerate(motion.groups[:7]):
    axle=group('Arm | '+k,links[-1] if i else p01,motion.shift[i]);links.append(axle)
    for o in parts[k]:o.parent=axle
for k in ['Tool','Scan']:
    for o in parts[k]:o.parent=links[6]
# A thin amber overlay retracts into the luminous green lens for core glTF playback.
s=parts['Status'][0]
cap=s.copy();cap.data=s.data.copy();cap.name='Confirm | Amber';bpy.context.collection.objects.link(cap)
slot=next(j for j,mat in enumerate(cap.data.materials) if mat.name=='R01_green')
bm=bmesh.new();bm.from_mesh(cap.data)
bmesh.ops.delete(bm,geom=[f for f in bm.faces if f.material_index!=slot],context='FACES')
bm.to_mesh(cap.data);bm.free()
amber=cap.data.materials[slot].copy();amber.name='R01_Standby'
node=next(n for n in amber.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
for pin in ['Base Color','Emission Color']:node.inputs[pin].default_value=(1,.19,.012,1)
cap.data.materials[slot]=amber
for f,d in [(0,-.00015),(386,-.00015),(387,.0015),(576,.0015)]:
    cap.location.y=d;kf(cap,'location',f)
previous=set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=str(contact.PICKUP),import_pack_images=True)
new=set(bpy.data.objects)-previous
for o in new:
    if not o.parent:o.parent=p01
wheels=[bpy.data.objects['Wheel_'+k] for k in ['FL','FR','RL','RR']]
for o in wheels:o.rotation_mode='XYZ'
for f in range(0,577):
    t=f/24;q=motion.pose(t);d=motion.travel(t)
    p01.location[1]=-d;kf(p01,'location',f)
    for o in wheels:
        o.rotation_euler.x=-(8.4-d)/.38815;kf(o,'rotation_euler',f)
    for i,o in enumerate(links[1:]):
        o.rotation_euler=Vector(motion.axes['J'+str(i+1)])*(q[i]*motion.DEG)
        kf(o,'rotation_euler',f)
    rotor.rotation_euler.y=q[-1]*motion.DEG;kf(rotor,'rotation_euler',f)
for ob in bpy.data.objects:
    if ob.animation_data and ob.animation_data.action:
        ob.animation_data.action.name='Repair / '+ob.name
        for curve in ob.animation_data.action.fcurves:
            for key in curve.keyframe_points:key.interpolation='LINEAR'
for label,t in [('Approach',0),('Lift',5),('Locate',9.5),('Insert',13),('Seated',14.4),('Turn',15),('Confirm',16.1),('Release',16.35),('Fold',18),('Park',23.4)]:
    sc.timeline_markers.new(label,frame=round(24*t))
err=0.
for f in range(0,577,3):
    sc.frame_set(f)
    t=f/24;q=motion.pose(t);expect=motion.fk(q)
    for j,ob in enumerate(links):
        m=expect[motion.groups[j]];m[1,3]-=motion.travel(t)
        err=max(err,float(np.max(abs(m-np.asarray(ob.matrix_world)))))
    err=max(err,float(np.max(abs(expect['Rotor']-np.asarray(rotor.matrix_world)))))
print('Blender matrix residual',err,flush=True)
assert err<.00001
sc.frame_set(0)
path=D/'Export/PickupRepair.glb'
ops=bpy.ops.export_scene.gltf
modes=ops.get_rna_type().properties['export_animation_mode'].enum_items.keys()
opts=dict(filepath=str(path),export_format='GLB',export_yup=True,export_texcoords=True,export_normals=True,export_tangents=True,export_image_format='AUTO',export_animations=True,export_force_sampling=True,export_frame_range=True,export_animation_mode='ACTIVE_ACTIONS' if 'ACTIVE_ACTIONS' in modes else 'SCENE')
ops(**opts)
blob=path.read_bytes()
g=json.loads(blob[20:20+struct.unpack_from('<I',blob,12)[0]])
an=g['animations']
names={g['nodes'][c['target']['node']]['name'] for a in an for c in a['channels']}
assert len(an)==1 and set(o.name for o in links[1:]+[rotor,p01,cap]+wheels)<=names,names
assert all('bufferView' in img for img in g['images'])
report=dict(matrixMax=err,channels=sorted(names),images=len(g['images']),bytes=len(blob),sha256=hashlib.sha256(blob).hexdigest(),nodes=len(g['nodes']),frames=577,seconds=24)
assert all(abs(g['accessors'][t['input']]['min'][0])<1e-6 and abs(g['accessors'][t['input']]['max'][0]-24)<1e-6 for t in an[0]['samplers'])
print(report,flush=True)
(D/'Reports/archive.json').write_text(json.dumps(report,indent=2),'utf8')
sc.world=bpy.data.worlds.new('Slate');sc.world.use_nodes=True
sc.world.node_tree.nodes['Background'].inputs['Color'].default_value=(.42,.51,.64,1)
light=bpy.data.lights.new('Warm key','SUN');light.color=(1,.89,.74);light.energy=3.1;light.angle=.15
sun=bpy.data.objects.new(light.name,light);bpy.context.collection.objects.link(sun)
sun.rotation_euler=(.42,.67,-.90)
for name,d in [('Front',(0,-1,0)),('Right',(1,0,0)),('Top',(0,0,1))]:
    pub.camera('Arm | '+name,(.58,-1.54,1.43),d,3.32)
sc.camera=pub.camera('Service | 46mm',(.55,-1.45,1.38),(.61,-1,.46),2.55,False)
sc.frame_set(372)
for area in bpy.context.screen.areas:
    if area.type=='VIEW_3D':
        space=area.spaces.active
        space.region_3d.view_distance=3.3;space.region_3d.view_location=Vector((.48,-1.38,1.34))
        space.region_3d.view_rotation=sc.camera.rotation_euler.to_quaternion()
        space.overlay.show_overlays=False;space.shading.color_type='MATERIAL'
pub.save(D/'Models/PickupRepair.blend')

