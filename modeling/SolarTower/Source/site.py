"""Blender 4.3.2 assembly. Standalone design review, not a second player export."""
from pathlib import Path
import bpy,csv,sys,json
from mathutils import Vector,Matrix
import numpy as np
S=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(S/'Source'))
import publish,surfaces,heliostat01

def collection(label):
    col=bpy.data.collections.new(label)
    bpy.context.scene.collection.children.link(col)
    return col

def geom(group,label,p,face,material):
    mesh=bpy.data.meshes.new(label)
    mesh.from_pydata(p,[],face);mesh.update()
    mesh.materials.append(material)
    o=bpy.data.objects.new(label,mesh);group.objects.link(o)
    return o

def instance(col,asset):
    ref=bpy.data.collections.new(asset.stem)
    with bpy.data.libraries.load(str(asset),link=False) as (src,dst):
        dst.objects=[name for name in src.objects if not name.startswith(('01_','02_','03_','04_'))]
    for ob in dst.objects:
        if ob and ob.type in ('MESH','EMPTY'):
            ref.objects.link(ob)
    return ref

def field(mats):
    rows=np.loadtxt(S/'Reports/mirrors.csv',delimiter=',',skiprows=1)
    assert rows.shape==(25594,5)
    near=(np.abs(rows[:,1])<=100)&(np.abs(rows[:,2]+180)<=100)
    assert int(near.sum())==204
    sun=np.array([.69,-1.04,1.])
    sun/=np.linalg.norm(sun)
    piv=np.column_stack([rows[:,1],rows[:,2],np.full(len(rows),3.5)])
    beam=np.array([0,0,232])-piv
    beam/=np.linalg.norm(beam,axis=1)[:,None]
    n=sun+beam
    n/=np.linalg.norm(n,axis=1)[:,None]
    right=np.cross(n,[0,0,1.])
    right/=np.linalg.norm(right,axis=1)[:,None]
    up=np.cross(n,right)
    front=piv+.35*n
    # Each distant mirror is a proxy surface and two intersecting vertical stem faces.
    far=collection('03  Field · distant mirrors · schematic LOD')
    p=np.stack([front+sx*3*right+sy*2.5*up for sx,sy in [(-1,-1),(1,-1),(1,1),(-1,1)]],1)
    m=p[~near].reshape(-1,3)
    geom(far,'Silver · outer field',m.tolist(),np.arange(len(m)).reshape(-1,4).tolist(),mats['mirror'])
    strip=np.array([[-.12,0,-3.5],[.12,0,-3.5],[.12,0,.025],[-.12,0,.025]])
    v=np.concatenate([strip,strip[:,[1,0,2]]])
    points=(v+piv[~near,None,:]).reshape(-1,3)
    geom(far,'Columns · outer field',points.tolist(),np.arange(len(points)).reshape(-1,4).tolist(),mats['zinc'])
    sample=collection('02  Inner service ring · 204 tracking mounts')
    for lod in [1,0]:
        r=publish.group('Source')
        heliostat01.build(r,mats.__getitem__,lod)
        bpy.context.view_layer.update()
        source=list(r.children_recursive)
        for index in np.where(near)[0]:
            if (index==0)!=(lod==0):continue
            pose=Matrix((right[index],up[index],n[index])).transposed().to_4x4()
            pole=Matrix.Translation(piv[index])
            base=Matrix.Translation((piv[index,0],piv[index,1],0))
            dish=pole@pose@Matrix.Translation((0,0,-3.5))
            ctrl=bpy.data.objects.new('H%05d'%index,None)
            ctrl.empty_display_size=.3
            sample.objects.link(ctrl)
            ctrl['east_m']=float(piv[index,0]);ctrl['north_m']=float(piv[index,1])
            for ob in source:
                new=ob.copy();new.parent=ctrl
                sample.objects.link(new)
                new.matrix_world=(dish if ob.name.startswith('Dish_') else base)@ob.matrix_world
        for ob in [*source,r]:bpy.data.objects.remove(ob,do_unlink=True)

def roads(mats):
    col=collection('04  Service routes · horizontal envelope')
    sand=bpy.data.materials.new("Gobi · massing")
    sand.diffuse_color=(.48,.32,.19,1)
    geom(col,'Sand',[(-1300,-1300,-.04),(1300,-1300,-.04),(1300,1300,-.04),(-1300,1300,-.04)],[(0,1,2,3)],sand)
    a=np.arange(1440)*2*np.pi/1440
    unit=np.column_stack([np.cos(a),np.sin(a),np.zeros_like(a)])
    geom(col,'Service centre',(unit*139).tolist(),[list(range(len(a)))],mats['concrete'])
    for r in [180,350,540,750,990]:
        h=8 if r==180 else 4.5
        v=np.stack([unit*(r-h),unit*(r+h)],axis=1).reshape(-1,3)
        geom(col,'R%03d'%r,v.tolist(),[(i,i+1,(i+3)%len(v),(i+2)%len(v)) for i in range(0,len(v),2)],mats['slate'])
    for i in range(8):
        u=unit[180*i];v=unit[(180*i+360)%1440]
        p=[(u*s+v*t+[0,0,.005]).tolist() for s,t in [(139,-5),(990,-5),(990,5),(139,5)]]
        geom(col,'Access %d'%i,p,[(0,1,2,3)],mats['slate'])

publish.clear()
mats=surfaces.create()
park=collection('01  Receiver · thermal storage · operations')
for piece in json.loads((S/'Reports/Layout.json').read_text())['pieces']:
    name=piece['name']
    folder=S if name in ('tower','island') else S.parent/'PVInspection/Station03'
    data=instance(park,folder/'Models'/(name+'.blend'))
    for p in piece['points']:
        node=bpy.data.objects.new(name,None)
        node.instance_type='COLLECTION';node.instance_collection=data;node.location=(p['x'],p['z'],0)
        park.objects.link(node)
field(mats)
roads(mats)
sc=bpy.context.scene
sc.render.resolution_x=2560;sc.render.resolution_y=1440
sun=bpy.data.lights.new("Jinta · study",type='SUN')
sun.energy=3.8;sun.angle=.012
key=bpy.data.objects.new('Daylight',sun);park.objects.link(key)
key.rotation_euler=Vector((-.69,1.04,-1.)).to_track_quat('-Z','Y').to_euler()
sc.world=bpy.data.worlds.new('Fill');sc.world.color=(.23,.34,.5)
publish.camera('Master plan',(0,0,0),(0,0,1),3780)
sc.camera=publish.camera('Inspection',(0,0,78),(.65,-1,.54),710,False)
for screen in bpy.data.screens:
    for a in screen.areas:
        if a.type=='VIEW_3D':
            v=a.spaces.active;v.clip_end=9000;v.region_3d.view_distance=690
            v.region_3d.view_location=(0,0,85)
            v.overlay.show_overlays=False
            v.shading.color_type='MATERIAL'
bpy.context.view_layer.update()
publish.save('Models/Site.blend')
print('SITE OK',len(bpy.data.objects),len(bpy.data.images))

