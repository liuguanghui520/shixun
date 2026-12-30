"""Publish the local-space robot parts and the replacement control-box pedestal."""
from pathlib import Path
import sys, types, struct, json, hashlib, ctypes, shutil
import numpy as np
import bpy
D=Path(__file__).resolve().parents[1]
S=D.parent
sys.path[:0]=[str(D/'Source'),str(S/'Source')]
import motion,arm01,tool01,finish,heliostat01 as h,surfaces,publish as pub
ORDER=motion.groups+['Pedestal']
class Pedestal(h._Kit):
    def pin(self,key,c,axis,r,length,*args,**kw):
        if key=='steel' and tuple(c)==(139,-336,1646) and (r,length)==(9,5):return
        return super().pin(key,c,axis,r,length,*args,**kw)
    def panel(self,key,c,size,*args,**kw):
        if key=='black' and tuple(c)==(139,-342,1646) and tuple(size)==(3,11,2):return
        return super().panel(key,c,size,*args,**kw)
def build(lod=0,mirror=False):
    root=pub.group('Repair')
    mats=finish.create()
    out=arm01.build(root,mats.__getitem__,lod)
    out.update(tool01.build(root,mats.__getitem__,lod))
    g=Pedestal(root,surfaces.create().__getitem__,0)
    h._pedestal(g);h._controller(g);h._elevation(g)
    out['Pedestal']=[o for o in g.objs if o.name.startswith('Base_')]
    if mirror:
        for x in h.BENTS:h._truss(g,x)
        g.finish('Dish_Trusses');h._purlins(g);g.finish('Dish_Rack');h._aperture(g)
        out['Dish']=[o for o in g.objs if o.name.startswith('Dish_')]
    bpy.context.view_layer.update()
    assert all(out[k] for k in ORDER)
    return out,root

def pack():
    pub.SPEC.update({'R01_'+k:v for k,v in finish.specs().items()})
    pub.TEXTURES=pub.TEXTURES[:6]+[None]*6+['pearl','anodized','nitrile','brush','satin']
    pub.EXTRA.update({'R01_lens':7,'R01_green':17,'R01_light':18,'R01_screen':19})
    for tex in pub.TEXTURES[12:]:
        for suffix in ['BaseColor','Normal','ORM']:
            name=tex+'_'+suffix
            dest=motion.C/(name+'.bytes')
            p=D/'Materials/Textures'/(name+'.png')
            if not dest.exists() or p.read_bytes()!=dest.read_bytes():shutil.copyfile(p,dest)
    dll=ctypes.CDLL(str(pub.ROOT/'.cache/station03/ambient03.dll'))
    bake=dll.Occlude;bake.restype=None
    bake.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p,ctypes.c_int,ctypes.c_float,ctypes.c_int,ctypes.c_int]
    out=motion.C/'ServiceRig.bytes'
    result=[]
    with out.with_suffix('.tmp').open('wb') as f:
        f.write(b'ARM1')
        for lod in range(3):
            pub.clear();bodies,_=build(lod);counts={}
            for key in ORDER:
                objs=types.SimpleNamespace(children_recursive=bodies[key])
                v,t=pub.extract(objs,'service')
                bake(v.ctypes.data,len(v),t.ctypes.data,len(t),.15 if key=='Pedestal' else .04,[24,12,6][lod],4)
                mn=v[:,:3].min(0);mx=v[:,:3].max(0)
                f.write(struct.pack('<ii6f',len(v),t.size,*mn,*mx));f.write(v.tobytes());f.write(t.tobytes())
                counts[key]=dict(vertices=len(v),triangles=len(t),minXYZ=mn.tolist(),maxXYZ=mx.tolist(),aoMean=float(v.view('u1')[:,27].mean()/255))
            result.append(counts)
            print('LOD',lod,{k:v['triangles'] for k,v in counts.items()},flush=True)
    out.with_suffix('.tmp').replace(out)
    report=dict(sha256=hashlib.sha256(out.read_bytes()).hexdigest(),sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (D/'Source').glob('*.py')},lod=result)
    (D/'Reports/pack.json').write_text(json.dumps(report,indent=2),'utf8')
    print(out,out.stat().st_size,report['sha256'])
if __name__=='__main__':pack()
