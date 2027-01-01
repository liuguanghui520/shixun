"""Blender 4.3.2, two CPU threads. Guide material and original vehicle mesh inspection."""
from pathlib import Path
import json, math
import bpy
import numpy as np
from mathutils import Vector
BASE=Path(__file__).resolve().parents[1];ROOT=BASE.parents[3]
CACHE=ROOT/'.cache/washC/01'
QA=BASE/'QA';MODELS=BASE/'Models'; MODELS.mkdir(exist_ok=True)
def material(k,v):
    m=bpy.data.materials.new(k);m.use_nodes=True
    tree=m.node_tree
    b=tree.nodes.get('Principled BSDF')
    if k=='Atlas':
        b.location=(380,0)
        for slot,name in enumerate(['BaseColor','Normal','ORM']):
            t=tree.nodes.new('ShaderNodeTexImage');t.location=(-540,300-300*slot)
            img=bpy.data.images.load(str(BASE/'PBR'/(name+'.png')))
            if slot:img.colorspace_settings.name='Non-Color'
            img.pack();t.image=img
            if slot==0:tree.links.new(t.outputs[0],b.inputs['Base Color'])
            if slot==1:
                no=tree.nodes.new('ShaderNodeNormalMap');no.location=(-100,50)
                tree.links.new(t.outputs[0],no.inputs['Color']);tree.links.new(no.outputs[0],b.inputs['Normal'])
            if slot==2:
                c=tree.nodes.new('ShaderNodeSeparateColor');c.location=(-100,-260)
                tree.links.new(t.outputs[0],c.inputs['Color']);tree.links.new(c.outputs['Green'],b.inputs['Roughness']);tree.links.new(c.outputs['Blue'],b.inputs['Metallic'])
    else:
        if k=='Glass':v=[.31,.43,.54,.17,.91]
        if k=='Rail':v=[.18,.26,.30,.39,.6]
        b.inputs['Base Color'].default_value=(*v[:3],1)
        b.inputs['Roughness'].default_value=v[3];b.inputs['Metallic'].default_value=v[4]
    return m
def load(label):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    data=np.load(CACHE/(label+'.npz'))
    manifest,colors=json.loads(str(data['all']))
    mats={k:material(k,p) for k,p in colors.items()}
    sc=bpy.context.scene
    own=bpy.data.collections.new('WashC • guide and rotator');reference=bpy.data.collections.new('PV10 • reference meshes only')
    for c in [own,reference]:sc.collection.children.link(c)
    for name,mat in manifest.items():
        mesh=bpy.data.meshes.new(name);v=data[name+'_v'];t=data[name+'_t']
        mesh.vertices.add(len(v));mesh.vertices.foreach_set('co',v.ravel())
        mesh.loops.add(t.size);mesh.loops.foreach_set('vertex_index',t.ravel())
        mesh.polygons.add(len(t));mesh.polygons.foreach_set('loop_start',np.arange(0,t.size,3,dtype='i4'))
        for k in mat:mesh.materials.append(mats[k])
        mesh.polygons.foreach_set('material_index',data[name+'_m'])
        if name+'_uv' in data:
            uv=mesh.uv_layers.new(name='Guide PBR 4x4')
            uv.data.foreach_set('uv',data[name+'_uv'][t.ravel()].ravel())
        mesh.update(calc_edges=True)
        obj=bpy.data.objects.new(name,mesh)
        (own if name.startswith('WC_') else reference).objects.link(obj)
    # neutral workshop for inspection. Reference and active assembly are separate collections.
    sc.world=bpy.data.worlds.new('Studio');sc.world.use_nodes=True
    sc.world.node_tree.nodes['Background'].inputs[0].default_value=(.22,.27,.33,1.)
    sc.world.node_tree.nodes['Background'].inputs[1].default_value=.52
    for pos,color,power,size in [((-3,3,5),(1,.89,.78),480,3.6),((3,0,4),(.67,.84,1),440,2.4),((-1,-4,1.4),(1.,.84,.62),195,3.6)]:
        lamp=bpy.data.lights.new('Softbox','AREA');lamp.energy=power;lamp.color=color;lamp.shape='DISK';lamp.size=size
        obj=bpy.data.objects.new(lamp.name,lamp);sc.collection.objects.link(obj);obj.location=pos
        obj.rotation_euler=(Vector((0,.6,.8))-obj.location).to_track_quat('-Z','Y').to_euler()
    cam=bpy.data.cameras.new('Inspection');eye=bpy.data.objects.new('Camera',cam);sc.collection.objects.link(eye)
    sc.camera=eye;sc.render.engine='CYCLES';sc.cycles.device='CPU';sc.cycles.samples=6;sc.cycles.max_bounces=4
    sc.cycles.use_denoising=True;sc.render.threads_mode='FIXED';sc.render.threads=2
    sc.render.resolution_percentage=100;sc.render.resolution_x=1024;sc.render.resolution_y=700
    sc.render.image_settings.file_format='PNG';sc.render.image_settings.color_mode='RGB'
    sc.view_settings.view_transform='AgX';sc.render.film_transparent=False
    return sc
def expose(sc,cam,target,lens,name,save=None):
    eye=sc.camera;eye.location=cam;eye.data.lens=lens
    eye.rotation_euler=(Vector(target)-eye.location).to_track_quat('-Z','Y').to_euler()
    sc.render.filepath=str(QA/(name+'.png'))
    if save:
        bpy.context.preferences.filepaths.save_version=0
        bpy.ops.wm.save_as_mainfile(filepath=str(MODELS/(save+'.blend')),compress=True)
    bpy.ops.render.render(write_still=True)
import sys
if '--candidate' in sys.argv:
    QA=MODELS=CACHE
sc=load('rise')
expose(sc,(1.76,1.24,1.85),(-.21,2.56,.65),46,'Joint')
if '--joint' not in sys.argv:
    expose(sc,(-3.95,-2.8,5.94),(-.22,1.06,.58),50,'Assembly','Inspection')
    expose(sc,(-1.73,3.45,2.47),(-.31,1.60,.64),61,'Head')
    sc=load('park')
    expose(sc,(-2.52,-1.87,2.24),(-.27,.06,.77),56,'Stowed')
