"""Build the Helios long-range sun caches from the candidate's runtime meshes.

Run from the project root via D:/MiniConda/envs/cv_hw1/python.exe -B tools/helios_shadow.py
MSVC is only needed if the cached CPU rasterizer does not match its source.
Output is confined to CarTwinHelios/Assets/Resources/Works/HeliosShadow*.
"""
import os
for key in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS"):
    os.environ[key]="1"

import argparse, ctypes as ct, hashlib, json, struct, subprocess
from pathlib import Path
import numpy as np
from PIL import Image
import cv2
from scipy.spatial import cKDTree

ROOT=Path(__file__).resolve().parents[1]
WORKS=ROOT/"engine/CarTwinHelios/Assets/Resources/Works"
TMP=ROOT/".cache/helios/01"
CPP=Path(__file__).with_suffix(".cpp")
SUNS={"Day":(.69,1.,-1.04),"Gold":(-.97,.42,-.20)}
GRID=24
BLOCK=GRID*4
PAD=4
STRIDE=BLOCK+2*PAD
PAGES=32
POINTER=ct.c_void_p
INT=ct.c_int
FLOAT=ct.c_float


def rasterizer():
    stamp=hashlib.sha256(CPP.read_bytes()).hexdigest()[:16]
    dll=TMP/("cast_"+stamp+".dll")
    if not dll.exists():
        vs=Path(os.environ["ProgramFiles"])/"Microsoft Visual Studio"
        env=next(vs.glob(r"2022/*/VC/Auxiliary/Build/vcvars64.bat"))
        batch=TMP/"compile.cmd"
        batch.write_text('@echo off\ncall "'+str(env)+'" >nul\n'
                         'if errorlevel 1 exit /b 1\ncl /nologo /std:c++17 /O2 /EHsc /LD "'
                         +str(CPP)+'" /Fe:'+dll.name+'\n',encoding="utf-8")
        subprocess.run(["cmd.exe","/d","/c",str(batch)],cwd=TMP,check=True,
                       env=dict(os.environ,TMP=str(TMP),TEMP=str(TMP)))
    lib=ct.CDLL(str(dll))
    lib.hsPlant.argtypes=[POINTER,INT,INT,FLOAT,POINTER,INT,POINTER,INT,POINTER,POINTER]
    lib.hsField.argtypes=[POINTER,INT,FLOAT,INT,POINTER,INT,POINTER,INT,POINTER,INT,
                          POINTER,INT,POINTER,INT,POINTER]
    lib.hsField.restype=lib.hsPlant.restype=None
    return lib


def unit(v):
    return v/np.linalg.norm(v)


def basis(sun):
    w=unit(np.asarray(sun,dtype=np.float64))
    u=unit(np.array([-w[2],0,w[0]]))
    return np.array([u,np.cross(w,u),w],dtype='<f4')


def mesh(key,lod):
    with (WORKS/(key+".bytes")).open("rb") as f:
        assert f.read(4)==b"PVA3"
        for level in range(lod+1):
            nv,ni,*_bounds=struct.unpack("<ii6f",f.read(32))
            if level<lod:
                f.seek(nv*40+ni*4,1)
                continue
            p=np.fromfile(f,"<f4",nv*10).reshape(-1,10)[:,:3].copy()
            inds=np.fromfile(f,"<u4",ni).reshape(-1,3)
            assert len(p)==nv and inds.max()<nv and np.isfinite(p).all()
            return p,inds


def locations():
    with (WORKS/"HeliostatPlan.bytes").open("rb") as f:
        sig,n=struct.unpack("<II",f.read(8))
        points=np.fromfile(f,"<f4",2*n).reshape(-1,2)
    assert sig==0x43535031 and n==25594 and np.allclose(points[0],[9.6,-166.65])
    return points


def save(label,rgba):
    # PNG is top-down; Unity texture row zero denotes the bottom row.
    temp=TMP/("HeliosShadow"+label+".bytes")
    assert rgba.dtype==np.uint8 and rgba.shape[2]==4
    Image.fromarray(np.ascontiguousarray(rgba[::-1])).save(temp,format="PNG",compress_level=6)
    with Image.open(temp) as f:
        assert np.array_equal(rgba,np.asarray(f)[::-1])
    print(label,rgba.shape[:2],temp.stat().st_size,flush=True)
    return temp


def coverage(height):
    # Blur only mutually exclusive emitter-height bands. Adding their filtered
    # coverages, then clamping, keeps abutting opaque surfaces dark. The last
    # channel carries an independent high blocker across the URP hand-over.
    h,w=height.shape
    total=np.zeros_like(height,dtype=np.uint8)
    high=np.zeros_like(total)
    for lo,hi,mid in ((.055,4,2.2),(4,10,7),(10,24,16),(24,64,43),
                      (64,110,85),(110,158,134),(158,199,180),(199,256,231)):
        # Approximate a finite solar disc in orthographic light space.
        y,x=np.nonzero((height>=round(lo*256)) & (height<round(hi*256)))
        if not len(y):continue
        sigma=max(.61,mid*.00240*GRID/coverage.elevation)
        extend=int(np.ceil(4*sigma))
        x0,x1=max(0,x.min()-extend),min(w,x.max()+extend+1)
        y0,y1=max(0,y.min()-extend),min(h,y.max()+extend+1)
        local=np.zeros((y1-y0,x1-x0),np.uint8)
        local[y-y0,x-x0]=255
        del y,x
        factor=max(1,int(sigma/3))
        if factor>1:
            local=cv2.resize(local,((x1-x0)//factor,(y1-y0)//factor),interpolation=cv2.INTER_AREA)
        local=cv2.GaussianBlur(local,(0,0),sigma/factor,borderType=cv2.BORDER_CONSTANT)
        if factor>1:local=cv2.resize(local,(x1-x0,y1-y0),interpolation=cv2.INTER_LINEAR)
        dst=total[y0:y1,x0:x1]
        cv2.add(dst,local,dst=dst)
        if lo>=24:
            dst=high[y0:y1,x0:x1]
            cv2.add(dst,local,dst=dst)
    return total,high


def plant(lib,name,frame):
    depth=np.zeros((GRID*320,GRID*256),dtype='<u2')
    layout=json.loads((WORKS/"Layout.json").read_text(encoding="utf-8-sig"))
    count=0
    for item in layout["pieces"]:
        xyz,indices=mesh(item['name'],0)
        for a in item["points"]:
            at=np.array([a["x"],0,a["z"]],'<f4')
            lib.hsPlant(depth.ctypes.data,depth.shape[1],depth.shape[0],GRID,
                        xyz.ctypes.data,len(xyz),indices.ctypes.data,len(indices),
                        frame.ctypes.data,at.ctypes.data)
            count+=len(indices)
        del xyz,indices
    print(name,'plant triangles',count,'height',depth.max()/256,flush=True)
    assert depth.max()>=246*256
    coverage.elevation=float(frame[2,1])
    full,high=coverage(depth)
    # Store occupied 4 m pages in a single RGBA8 atlas. Four guard texels
    # on every side come from the full raster, never a clamped neighbouring page.
    # Skip slot 0 for the 64 x 80 indirection table at the texture origin.
    live=[]
    for v in range(80):
        for u in range(64):
            r=np.s_[v*BLOCK:(v+1)*BLOCK,u*BLOCK:(u+1)*BLOCK]
            if np.any(full[r]) or np.any(depth[r]):live.append((v,u))
    rows=(len(live)+PAGES)//PAGES
    atlas=np.zeros((rows*STRIDE,PAGES*STRIDE,4),np.uint8)
    assert rows<=PAGES+7 and len(live)>100
    occupied=0
    for i,(v,u) in enumerate(live,1):
        ay,ax=divmod(i,PAGES)
        y=v*BLOCK-PAD
        x=u*BLOCK-PAD
        assert x>=0 and y>=0 and y+STRIDE<=depth.shape[0] and x+STRIDE<=depth.shape[1]
        r=np.s_[y:y+STRIDE,x:x+STRIDE]
        a=atlas[ay*STRIDE:(ay+1)*STRIDE,ax*STRIDE:(ax+1)*STRIDE]
        a[:,:,0]=depth[r]>>8
        a[:,:,1]=depth[r]&255
        a[:,:,2]=full[r]
        a[:,:,3]=high[r]
        atlas[v,u]=[ax,ay,255,255]
        occupied+=1
    print(name,'pages',occupied,'uncompressed MiB',round(atlas.nbytes/1048576,2),flush=True)
    # Cache the raw reference for independent CPU comparisons only.
    depth.tofile(TMP/(name+".depth"))
    return save(name+"Depth",atlas)


def field(lib,name,frame,pins,ss=4):
    # Preserve segmented glass, the actual back rack, pedestals and cabinets.
    a,ai=mesh("base",1)
    b,bi=mesh("dish",1)
    out=[]
    for side,extent,label in ((4096,2048,"Field"),(3072,512,"Inner")):
        buf=np.zeros((side,side),np.uint8)
        lib.hsField(buf.ctypes.data,side,extent,ss,pins.ctypes.data,len(pins),
                    a.ctypes.data,len(a),ai.ctypes.data,len(ai),
                    b.ctypes.data,len(b),bi.ctypes.data,len(bi),frame[2].ctypes.data)
        assert buf.max()==255
        # The inner crop intentionally crosses the mirror field on all sides.
        if label=="Field":
            assert not any(np.any(edge) for edge in (buf[:8],buf[-8:],buf[:,:8],buf[:,-8:]))
        print(name,label,'projected area',round(float(buf.sum())/255*(extent/side)**2,2),flush=True)
        # Four adjacent unorm samples are transported as a lossless PNG pixel.
        # The loader immediately unpacks the byte stream to a mipmapped R8.
        out.append(save(name+label,buf.reshape(side,side//4,4)))
    return out


def neighbours(pins):
    # Two nearest supports per 4 m cell, relative xz offsets at 1/8 m.
    # Used only by the arbitrary-sun analytic branch. Exclude H00000 here too.
    z,x=np.meshgrid(np.arange(512)*4-1022,np.arange(512)*4-1022,indexing="ij")
    xy=np.stack((x,z),-1)
    dist,idx=cKDTree(pins[1:]).query(xy,k=2,workers=1)
    offsets=pins[1:][idx]-xy[:,:,None,:]
    data=np.clip(np.rint(offsets*8)+128,1,255).astype(np.uint8)
    data[dist>15.75]=0
    return save("Cells",data.reshape(512,512,4))


def main():
    cmd=argparse.ArgumentParser()
    cmd.add_argument("--stage",choices=("all","plant","field"),default="all")
    cmd.add_argument("--test",action="store_true",help="leave results in .cache")
    args=cmd.parse_args()
    TMP.mkdir(parents=True,exist_ok=True)
    cv2.setNumThreads(1)
    lib=rasterizer()
    pins=locations()
    pending=[]
    for name,sun in SUNS.items():
        frame=basis(sun)
        if args.stage!="field":pending.append(plant(lib,name,frame))
        if args.stage!="plant":pending.extend(field(lib,name,frame,pins))
    if args.stage!="plant":pending.append(neighbours(pins))
    print("output MiB",sum(f.stat().st_size for f in pending)/1048576,flush=True)
    if not args.test:
        for f in pending:f.replace(WORKS/f.name)


if __name__=="__main__":main()
