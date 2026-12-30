"""Called by build.py. Release the editable source before simplifying any mesh."""
from mathutils import Matrix
import bmesh
from collections import defaultdict

def finish_paint():
    # A periodic fine orange-peel normal and a glTF ORM. No baked lighting.
    paint=bpy.data.materials.get('Paint_PearlWhite')
    if not paint or not paint.users:return
    bs=next(n for n in paint.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    nodes=paint.node_tree.nodes;links=paint.node_tree.links
    size=512
    rng=np.random.default_rng(381)
    k=np.fft.fftfreq(size)
    f=np.add.outer(k*k,k*k)
    texture=np.fft.ifft2(np.fft.fft2(rng.standard_normal((size,size)))*np.exp(-f*80)).real
    texture/=texture.std()
    def sample(suffix,r,g,b,y):
        name='PearlWhite_'+suffix+'.png'
        im=bpy.data.images.new(name,width=size,height=size,alpha=False)
        im.colorspace_settings.name='Non-Color'
        pix=np.ones((size,size,4),np.float32)
        pix[:,:,0]=r;pix[:,:,1]=g;pix[:,:,2]=b
        im.pixels.foreach_set(np.clip(pix,0,1).ravel())
        im.filepath_raw=str(asset/'materials'/name);im.file_format='PNG';im.save();im.pack()
        tex=nodes.new('ShaderNodeTexImage');tex.image=im;tex.location=(-1000,y)
        return tex.outputs[0]
    normal=nodes.new('ShaderNodeNormalMap');normal.location=(-485,-380)
    links.new(sample('Normal',.5+.017*np.gradient(texture,axis=1),.5-.017*np.gradient(texture,axis=0),1.,-380),normal.inputs['Color'])
    links.new(normal.outputs[0],bs.inputs['Normal'])
    split=nodes.new('ShaderNodeSeparateColor');split.location=(-485,130)
    links.new(sample('ORM',1.,.245+texture*.009,.15,130),split.inputs[0])
    links.new(split.outputs[1],bs.inputs['Roughness']);links.new(split.outputs[2],bs.inputs['Metallic'])
    paint['role']='Paint | metallic clearcoat'
finish_paint()
mats=set(m for o in objects for m in o.data.materials if m)
bpy.data.libraries.write(str(asset/'materials'/(key+'_PBR.blend')),mats,fake_user=True,compress=True)
data['materials']=sorted(m.name for m in mats)
bpy.ops.wm.save_as_mainfile(filepath=str(out/(key+'.blend')),compress=True)
def export(label):
    f=out/(key+label+'.glb')
    bpy.ops.export_scene.gltf(filepath=str(f),export_format='GLB',export_yup=True,export_apply=True,export_extras=False,export_materials='EXPORT',export_cameras=False,export_lights=False,export_animations=key=='Cleaner10',export_animation_mode='SCENE',export_anim_scene_split_object=False,export_frame_range=True,export_force_sampling=True,export_current_frame=False,export_optimize_animation_size=True)
    if label=='':
        (asset/'review'/'model.js').write_text("window.PV_BASE64='"+base64.b64encode(f.read_bytes()).decode('ascii')+"';",encoding='ascii')
export('')
bpy.ops.export_scene.fbx(filepath=str(out/(key+'.fbx')),use_selection=False,axis_forward='-Z',axis_up='Y',use_mesh_modifiers=True,add_leaf_bones=False,bake_anim=False,path_mode='COPY',embed_textures=True)
# Merge by rigid domain. Keep moving nodes independent, including the unsprung assemblies.
groups=defaultdict(list)
for ob in objects:
    if ob.data.users>1:ob.data=ob.data.copy()
    if ob.data.uv_layers:ob.data.uv_layers.active.name='UV0'
    if ob.children or ob.animation_data or ob.constraints:continue
    if ob.parent:
        groups[ob.parent].append(ob)
for parent,obs in groups.items():
    if len(obs)<2:continue
    a=obs[0];bpy.context.view_layer.objects.active=a
    with bpy.context.temp_override(active_object=a,selected_objects=obs,selected_editable_objects=obs):
        bpy.ops.object.join()
    a.name='Domain_'+parent.name
objects=[o for o in scene.objects if o.type=='MESH']
sources={}
for o in objects:
    bm=bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm,verts=list(bm.verts),dist=.000004)
    bmesh.ops.dissolve_degenerate(bm,edges=list(bm.edges),dist=.000001)
    # Preserve silhouette creases where faces meet at a sharp angle
    for e in bm.edges:
        if e.is_manifold and e.calc_face_angle(0)>.71:e.smooth=False
    bm.to_mesh(o.data);bm.free();o.data.update()
    sources[o]=o.data
budgets={'Pickup02':[400000,120000,25000],'Cleaner10':[550000,160000,30000],'Observer07':[180000,50000,10000]}[key]
basecount=sum(tri(o) for o in objects)
stats=[]
for level,budget in enumerate(budgets):
    ratio=min(.9999,budget/basecount*(.974 if level<2 else .885))
    for o,me in sources.items():
        o.data=me
        if ratio<.996 and len(me.polygons)>12:
            mod=o.modifiers.new('Screen space approximation','DECIMATE');mod.decimate_type='COLLAPSE'
            mod.ratio=max(ratio,min(1,22/len(me.polygons)));mod.use_collapse_triangulate=True
    graph=bpy.context.evaluated_depsgraph_get()
    prepared={o:bpy.data.meshes.new_from_object(o.evaluated_get(graph)) for o in objects if o.modifiers}
    for ob,me in prepared.items():
        ob.modifiers.clear()
        me.validate(clean_customdata=True)
        me.update()
        assert not me.validate(),me.name
        if len(me.polygons):ob.data=me
    n=sum(tri(o) for o in objects)
    print('PV LOD',level,n,len(objects),flush=True)
    stats.append(n);export('_LOD'+str(level))
data['lod']=stats
(asset/'review'/'nodes.json').write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf8')
print('RELEASED',key,data['tris'],stats,len(mats))

