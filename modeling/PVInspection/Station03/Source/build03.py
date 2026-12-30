"""Blender 4.3 station publisher. See Station03/README.md for the command line."""
from pathlib import Path
import bpy,sys,ctypes,json,math,struct,shutil,hashlib,importlib
import numpy as np
S=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(S/'Source'))
import pbr03,layout03
ROOT=S.parents[2]
OUT=ROOT/'engine/CarTwinWorks/Assets/Resources/Works'
OUT.mkdir(parents=True,exist_ok=True)
TEXTURES=['coat','zinc','metal','concrete','grille','wood']
EXTRA={None:6,'glass':7,'light':8,'screen':9}
SPEC=pbr03.specs()
def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system='METRIC'
    bpy.context.preferences.filepaths.save_version=0
def save(path):
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(S/path),compress=True,check_existing=False)
def group(name):
    o=bpy.data.objects.new(name,None)
    bpy.context.collection.objects.link(o)
    return o
def build(name,lod):
    root=group('S03_'+name.upper())
    mat=pbr03.create().__getitem__
    if name in ('combiner','inverter'):
        import power03
        power03.build(root,mat,name,lod)
    elif name in ('office','garage','store'):
        import service03,campus03
        service03.build(root,mat,name,lod)
        campus03.identity(root,mat,name,lod)
    elif name in ('yard','apron'):
        import campus03
        campus03.build(root,mat,name,lod)
    else:
        importlib.import_module('yard03' if name=='main' else 'bay03').build(root,mat,lod)
    if name in ('main','combiner','inverter'):
        import campus03
        campus03.identity(root,mat,name,lod)
    bpy.context.view_layer.update()
    return root
def arr(col,key,n,dtype=np.float32):
    a=np.empty(len(col)*n,dtype)
    col.foreach_get(key,a);return a.reshape(-1,n)
def extract(root):
    verts=[];tri=[];start=0
    for o in root.children_recursive:
        if o.type!='MESH':continue
        m=o.data
        assert m.uv_layers.active,o.name
        m.calc_loop_triangles()
        w=np.asarray(o.matrix_world,dtype='f')
        p=arr(m.vertices,'co',3)@w[:3,:3].T+w[:3,3]
        n=arr(m.corner_normals,'vector',3)@np.linalg.inv(w[:3,:3])
        n/=np.maximum(1e-9,np.linalg.norm(n,axis=1)[:,None])
        ids=arr(m.loops,'vertex_index',1,np.int32).ravel()
        uv=arr(m.uv_layers.active.data,'uv',2)
        idx=arr(m.loop_triangles,'loops',3,np.int32)
        slot=arr(m.loop_triangles,'material_index',1,np.int32).ravel()
        data=np.zeros((len(ids),10),'<f4')
        data[:,:3]=p[ids][:,[0,2,1]];data[:,3:6]=n[:,[0,2,1]];data[:,7:9]=uv
        tags=data.view('u1')
        for i in np.unique(slot):
            k=o.material_slots[i].material.name.split('S03_')[-1].split('.')[0]
            color,metal,rough,image,strength=SPEC[k]
            role=TEXTURES.index(image) if image else EXTRA.get(k,6)
            a=idx[slot==i].ravel()
            tags[a,24:28]=[*int(color).to_bytes(3,'big'),255]
            tags[a,36:40]=[round(255*metal),round(255*rough),role,round(strength*255)]
        assert np.isfinite(data[:,[0,1,2,3,4,5,7,8]]).all() and np.all(tags[:,27]>0),o.name
        _,keep,redraw=np.unique(data.view('V40').ravel(),return_index=True,return_inverse=True)
        verts.append(data[keep])
        if np.linalg.det(w[:3,:3])>0: idx=idx[:,[0,2,1]]
        tri.append(redraw.ravel()[idx]+start);start+=len(keep)
    return np.ascontiguousarray(np.concatenate(verts)),np.ascontiguousarray(np.concatenate(tri),dtype='<u4')
def glb(name):
    import bmesh
    seen=set()
    for o in bpy.context.scene.objects:
        if o.type!='MESH' or o.data in seen:continue
        m=o.data;seen.add(m)
        if not any(len(p.vertices)>4 for p in m.polygons):continue
        bm=bmesh.new();bm.from_mesh(m);bmesh.ops.triangulate(bm,faces=[f for f in bm.faces if len(f.verts)>4],ngon_method='EAR_CLIP')
        bm.to_mesh(m);bm.free();m.update()
    bpy.ops.export_scene.gltf(filepath=str(S/'Export'/(name+'.glb')),export_format='GLB',export_yup=True,export_texcoords=True,export_normals=True,export_tangents=True,export_image_format='AUTO')
def asset(name,archive=True):
    result=[];out=OUT/(name+'.bytes')
    dll=ctypes.CDLL(str(ROOT/'.cache/station03/ambient03.dll'))
    bake=dll.Occlude;bake.restype=None
    bake.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_int,ctypes.c_float,ctypes.c_int,ctypes.c_int]
    with out.with_suffix('.tmp').open('wb') as f:
        f.write(b'PVA3')
        for lod in (0,1,2):
            clear();root=build(name,lod)
            v,t=extract(root)
            samples=[24,16,8][lod]
            bake(v.ctypes.data,len(v),t.ctypes.data,len(t),.42 if name in ('combiner','inverter') else 1.4,samples,6)
            mn=v[:,:3].min(0);mx=v[:,:3].max(0)
            print(name,lod,len(v),len(t),mn,mx,flush=True)
            f.write(struct.pack('<ii6f',len(v),t.size,*mn,*mx));f.write(v.tobytes());f.write(t.tobytes())
            result.append(dict(vertices=len(v),triangles=len(t),minXYZ=mn.tolist(),maxXYZ=mx.tolist(),samples=samples,aoMean=float(v.view('u1')[:,27].mean()/255)))
            if not lod and archive:
                save('Models/'+name+'.blend')
                glb(name)
    out.with_suffix('.tmp').replace(out)
    report=dict(asset=name,engineAxes='east height north',lod=result,sha256=hashlib.sha256(out.read_bytes()).hexdigest())
    (S/'Reports'/(name+'.json')).write_text(json.dumps(report,indent=2),'utf8')
def materials():
    clear()
    for material in pbr03.create().values():
        material.use_fake_user=True;material.asset_mark()
    save('Materials/Works_PBR.blend')
    for key in TEXTURES:
        for layer in ('BaseColor','Normal','ORM'):
            stem=key+'_'+layer
            shutil.copyfile(S/'Materials/Textures'/(stem+'.png'),OUT/(stem+'.bytes'))
    layout03.write()
def main():
    args=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else ['materials',*layout03.groups()]
    for name in args:
        if name=='materials':materials()
        elif name in layout03.groups():asset(name,'--runtime' not in args)
        elif name!='--runtime':raise ValueError(name)
if __name__=='__main__':main()
