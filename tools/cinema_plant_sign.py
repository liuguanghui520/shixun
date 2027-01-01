"""Blender 4.3, -b -t 2 --factory-startup. Correct the name on the switchyard fascia.

Only the separate lettering component is generated. The inherited yard and
its light/visibility bakes stay untouched. The old characters are the first
contiguous 2,904 triangles of the first two inherited LODs. Verify this at
source, so that a future replacement can never silently cut into a building.
"""
import sys,struct
from pathlib import Path
sys.dont_write_bytecode=True
import bpy
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'.cache/cinema/plant/Resources/Works'
OLD=ROOT/'engine/CarTwinSolstice/Assets/Resources/Works/yard.bytes'
sys.path.insert(0,str(ROOT/'modeling/PVInspection/Station03/Source'))
from campus03 import sign

def audit():
    records=[]
    with OLD.open('rb') as f:
        assert f.read(4)==b'PVA3'
        for k in range(3):
            n,m=struct.unpack('<II',f.read(8));f.read(24)
            pts=np.frombuffer(f.read(n*40),'<f4').reshape(n,10)[:,:3]
            idx=np.frombuffer(f.read(m*4),'<u4').reshape(-1,3)
            x,h,y=pts.T
            old=(x>-14.58)&(x< -6.32)&(h>.66)&(h<1.50)&(y< -38.155)
            chosen=old[idx]
            ncut=8712 if k<2 else 0
            assert np.array_equal(np.flatnonzero(chosen.any(axis=1)),np.arange(ncut//3))
            assert np.array_equal(chosen.any(axis=1),chosen.all(axis=1))
            records.append((n,m,ncut))
    return records

def build():
    counts=audit()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bm=sign(None,bpy.data.materials.new,'光热电站   /   升压站',
            (-10.52,-38.1575,1.08),7.78,.66,'ivory',.035).data
    bm.calc_loop_triangles()
    assert not bm.validate()
    unique={};positions=[];indices=[];verts=bytearray()
    for tr in bm.loop_triangles:
        ids=[]
        for k in tr.loops:
            loop=bm.loops[k]
            p=bm.vertices[loop.vertex_index].co
            x,y,h=p
            nx,ny,nh=loop.normal
            uv=bm.uv_layers.active.data[k].uv
            v=struct.pack('<6f4B2f4B',x,h,y,nx,nh,ny,236,235,225,242 if ny<-.8 else 175,*uv,0,106,0,140)
            if v not in unique:
                positions.append((x,h,y));unique[v]=len(unique);verts+=v
            ids.append(unique[v])
        indices.extend((ids[0],ids[2],ids[1]))
    q=np.array(positions)
    assert q[:,2].min()>-38.193 and q[:,2].max()<-38.157 and q[:,1].min()>.70
    dims=q.max(0)-q.min(0)
    assert dims[0]<7.781 and dims[1]<.661
    raw=struct.pack('<4s2i',b'CP51',len(unique),len(indices))
    raw+=b''.join(struct.pack('<3i',*spec) for spec in counts)
    raw+=verts+struct.pack('<%dI'%len(indices),*indices)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'CinemaPlantSign.bytes').write_bytes(raw)
    print('Signature packet',len(unique),len(indices)//3,'triangles',len(raw),'bytes',dims,counts)

if __name__=='__main__':build()
