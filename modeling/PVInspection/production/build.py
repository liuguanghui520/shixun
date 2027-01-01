"""Shared asset build and validation entrypoint for all three vehicles."""
import sys,os,math,json,bpy,base64
from pathlib import Path
from mathutils import Vector as V
import numpy as np
HERE=Path(__file__).resolve().parent
args=sys.argv[sys.argv.index('--')+1:]
key=args[0];asset=HERE.parent/key;out=asset/'model'
sys.path[:0]=[str(HERE),str(asset/'src')]
bpy.ops.wm.read_factory_settings(use_empty=True)
scene=bpy.context.scene;scene.unit_settings.system='METRIC'
scene.render.engine='CYCLES';bpy.context.preferences.filepaths.save_version=0
import parts
parts.paints()
root=parts.empty(key)
parts.body=root
if key=='Pickup02':
    import pickup
    pickup.build(root,'--cab' in args)
elif key=='Cleaner10':
    import cleaner
    cleaner.build(root)
elif key=='Observer07':
    import observer
    observer.build(root)
else:raise ValueError(key)
bpy.context.view_layer.update()
objects=[ob for ob in scene.objects if ob.type=='MESH']
def tri(o):return len(o.data.loop_triangles)
def audit(obj):
    lo=np.array([1e4]*3);hi=-lo
    for ob in obj:
        me=ob.data
        a=np.empty(3*len(me.vertices),'f');me.vertices.foreach_get('co',a)
        m=np.array(ob.matrix_world);a=a.reshape((-1,3))@m[:3,:3].T+m[:3,3]
        lo=np.minimum(lo,a.min(0));hi=np.maximum(hi,a.max(0))
    return np.round([lo,hi,hi-lo],6).tolist()
seen=set()
for o in objects:
    if o.modifiers:
        new=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
        o.modifiers.clear();o.data=new
    me=o.data
    if me in seen:continue
    seen.add(me)
    if me.validate(verbose=False):print('VALIDATED',o.name)
    if not me.materials:raise RuntimeError(o.name+' missing material')
    if not me.uv_layers:
        uv=me.uv_layers.new(name='UV0');a=np.empty(3*len(me.vertices),'f');me.vertices.foreach_get('co',a)
        a=a.reshape((-1,3));a=(a-a.min(0))/np.maximum(.000001,np.ptp(a,axis=0))
        idx=np.empty(len(me.loops),'i');me.loops.foreach_get('vertex_index',idx)
        e=np.empty(len(me.polygons)*3,'f');me.polygons.foreach_get('normal',e)
        n=np.empty(len(me.polygons),'i');me.polygons.foreach_get('loop_total',n)
        ax=np.repeat(np.abs(e.reshape((-1,3))).argmax(1),n)
        uv.data.foreach_set('uv',np.stack((a[idx,(ax+1)%3],a[idx,(ax+2)%3]),axis=1).astype('f').ravel())
    me.update()
bpy.context.view_layer.update()
data=dict(name=key,coordinate='Blender XYZ m, +Y forward',bounds=audit(objects),tris=sum(tri(o) for o in objects),pivots={o.name:dict(parent=o.parent.name if o.parent else '',position=list(o.matrix_world.translation),euler=list(o.rotation_euler)) for o in scene.objects if o.type=='EMPTY'},meshes={o.name:[o.parent.name if o.parent else '',tri(o)] for o in objects})
print('NOSE',sorted([(max((o.matrix_world@v.co).y for v in o.data.vertices),o.name) for o in objects],reverse=True)[:8]);print('BOUNDS',data['bounds'],'TRI',data['tris'],flush=True)
for o in bpy.context.selected_objects:o.select_set(False)
root.select_set(True);bpy.context.view_layer.objects.active=root
for screen in bpy.data.screens:
    for area in screen.areas:
        if area.type=='VIEW_3D':
            v=area.spaces.active
            v.overlay.show_overlays=False;v.shading.color_type='MATERIAL'
            v.region_3d.view_distance=1.85 if key=='Observer07' else 11
            v.region_3d.view_location=(0,0,.5 if key=='Observer07' else 1.0)
            v.region_3d.view_rotation=V((5,-6,-2.3)).to_track_quat('-Z','Y')
if '--test' in args:
    bpy.ops.wm.save_as_mainfile(filepath=str(out/(key+'-test.blend')))
else:
    exec(compile((HERE/'release.py').read_text(encoding='utf-8-sig'),'release.py','exec'))



