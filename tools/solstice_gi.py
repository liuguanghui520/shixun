"""Build the static incident-light volume for CarTwinSolstice. CPU only.

Run from the project root with D:/MiniConda/envs/cv_hw1/python.exe -B tools/solstice_gi.py
Pass --check for a read-only resource test or --cache-only to skip publication.
"""
import os
for k in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k]="1"

import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import struct
import subprocess
from time import perf_counter

import numpy as np
from scipy.spatial import cKDTree

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/".cache/solstice/01"
ASSETS=ROOT/"engine/CarTwinSolstice/Assets/Resources/Works"
OUTPUT="SolsticeGI.bytes"
X,Y,Z=640,352,16
HEADER=struct.pack("<4I",0x31494753,X,Y,Z)
PTR=ct.c_void_p
INT=ct.c_int
F32=ct.c_float
# name, atlas x/y, grid width/depth, centre east/north, metric spacing, height polynomial,
# contact length, ray count for the upper and lower hemispheres.
GRIDS=[
    ("core",0,0,320,256,0.,21.,.6875,.75,(.0625,.153,.087),.84,112,56),
    ("yard",64,288,128,64,86.,-29.,.25,.25,(.042,.140,.035),.42,144,72),
    ("steam",192,288,128,64,-10.,54.,.25,.25,(.042,.140,.035),.42,144,72),
    ("mast",0,256,64,64,0.,0.,.04,.04,(.014,.244,0.),.14,192,96),
    ("cabinet",0,320,64,32,0.,-.254,.013,.013,(.985,.064,0.),.057,256,128),
]


def engine():
    src=Path(__file__).with_suffix(".cpp")
    key=hashlib.sha256(src.read_bytes()).hexdigest()[:16]
    out=CACHE/("gibake_"+key+".dll")
    if not out.is_file():
        vs=Path(os.environ["ProgramFiles"])/"Microsoft Visual Studio"
        vc=next(vs.glob("2022/*/VC/Auxiliary/Build/vcvars64.bat"))
        cmd=CACHE/"compile.cmd"
        cmd.write_text('@echo off\ncall "%VS_GI%" >nul || exit /b 1\n'
                       'cl /nologo /O2 /std:c++17 /EHsc /LD "%SRC_GI%" /Fe:'+out.name+'\n',encoding="ascii")
        subprocess.run(["cmd.exe","/d","/c",str(cmd)],cwd=CACHE,check=True,
                       env=dict(os.environ,VS_GI=str(vc),SRC_GI=str(src),TMP=str(CACHE),TEMP=str(CACHE)))
    lib=ct.CDLL(str(out))
    lib.giClear.argtypes=[]
    lib.giAdd.argtypes=[PTR,PTR,INT,F32,F32]
    lib.giPrepare.argtypes=[]
    lib.giBake.argtypes=[PTR,INT,INT,INT,F32,PTR]
    lib.giClear.restype=lib.giAdd.restype=lib.giBake.restype=None
    return lib


def geometry(lib,items,lod):
    lib.giClear()
    for item in items:
        with (ASSETS/(item["name"]+".bytes")).open("rb") as f:
            assert f.read(4)==b"PVA3"
            for i in range(lod+1):
                nv,ni,*_=struct.unpack("<ii6f",f.read(32))
                assert nv>0 and ni>0 and ni%3==0
                if i<lod:f.seek(40*nv+4*ni,1)
            points=np.fromfile(f,"u1",nv*40)
            indices=np.fromfile(f,"<u4",ni)
            assert len(points)==nv*40 and len(indices)==ni and indices.max()<nv
        for pin in item["points"]:
            lib.giAdd(points.ctypes.data,indices.ctypes.data,ni,pin["x"],pin["z"])
    print("BVH triangles",lib.giPrepare(),flush=True)


def mirrors():
    with (ASSETS/"HeliostatPlan.bytes").open("rb") as f:
        sig,count=struct.unpack("<II",f.read(8))
        pins=np.fromfile(f,"<f4",2*count).reshape(count,2)
    assert sig==0x43535031 and count==25594 and np.allclose(pins[0],[9.6,-166.65])
    return pins


def lookup(atlas):
    # 512x512 addresses occupy 16 strips. Each pair of bytes is a signed
    # offset from the centre of a 4 m cell with a 0.244 mm increment.
    pins=mirrors()
    z,x=np.meshgrid(np.arange(512)*4-1022,np.arange(512)*4-1022,indexing="ij")
    origins=np.stack((x,z),-1)
    dist,idx=cKDTree(pins).query(origins,k=1,workers=1)
    offsets=pins[idx]-origins
    pairs=np.clip(np.rint(offsets*4096)+32768,1,65535).astype("<u2")
    pairs[dist>7.9]=0
    raw=pairs.view("u1").reshape(Z,32,512,4)
    # Leave the two mast charts untouched at x=0..63 and x=320..383.
    atlas[:,256:288,64:320]=raw[:,:,:256]
    atlas[:,256:288,384:640]=raw[:,:,256:]


def filter_points(raw):
    # Cross-bilateral denoising. A large visibility or contact jump rejects
    # the neighbour, including across a thin canopy. Never fill invalid cells.
    conf=raw[...,7:8]
    total=raw[...,:7].copy()
    weight=np.ones_like(conf)
    for axis,scale in ((2,.55),(1,.55),(0,.22)):
        for delta in (-1,1):
            lo=slice(None,-1) if delta<0 else slice(1,None)
            hi=slice(1,None) if delta<0 else slice(None,-1)
            dst=tuple(lo if i==axis else slice(None) for i in range(3))
            src=tuple(hi if i==axis else slice(None) for i in range(3))
            diff=raw[dst]-raw[src]
            q=scale*conf[src]/(1+24*diff[...,2:3]**2+12*diff[...,4:5]**2+9*diff[...,6:7]**2)
            total[dst]+=raw[src][...,:7]*q
            weight[dst]+=q
    raw[...,:7]=total/weight*conf
    return np.rint(np.clip(raw,0,1)*255).astype("u1")


def volume(lib,atlas,spec,quick):
    name,u,v,nx,nz,x,z,sx,sz,poly,radius,up,down=spec
    if quick:up,down=12,6
    start=perf_counter()
    raw=np.empty((Z,nz,nx,8),np.float32)
    at=np.empty((nz,nx,3),np.float32)
    at[...,0]=x+(np.arange(nx)+.5-nx*.5)*sx
    at[...,2]=z+(np.arange(nz)[:,None]+.5-nz*.5)*sz
    for i in range(Z):
        at[...,1]=poly[0]+i*(poly[1]+poly[2]*i)
        lib.giBake(at.ctypes.data,nx*nz,up,down,radius,raw[i].ctypes.data)
        if i in (0,3,7,15):print(name,"layer",i+1,"seconds",round(perf_counter()-start,2),flush=True)
    assert np.isfinite(raw).all()
    samples=filter_points(raw)
    atlas[:,v:v+nz,u:u+nx]=samples[...,:4]
    atlas[:,v:v+nz,u+320:u+320+nx]=samples[...,4:]
    print(name,"valid fraction",round(float(np.mean(raw[...,7]>.5)),4),"mean sky",round(float(raw[...,2].mean()),4),flush=True)


def validate(path):
    with path.open("rb") as f:
        assert f.read(16)==HEADER
        data=np.fromfile(f,"u1").reshape(Z,Y,X,4)
    assert path.stat().st_size<14*1048576
    for name,u,v,nx,nz,*_ in GRIDS:
        sky=data[:,v:v+nz,u:u+nx]
        rest=data[:,v:v+nz,u+320:u+320+nx]
        assert np.all(sky<=rest[...,3:4]) and np.all(rest[...,:3]<=rest[...,3:4])
        assert sky[...,2].max()>200 and rest[...,2].max()>64
        assert np.mean(rest[...,3]>128)>.48
    pins=mirrors()
    strips=np.concatenate([data[:,256:288,64:320],data[:,256:288,384:640]],axis=2)
    table=strips.reshape(512,512,4).view("<u2")
    cell=np.floor((pins+1024.)/4.).astype(np.int32)
    delta=table[cell[:,1],cell[:,0]].astype(np.int32)-32768
    err=np.abs(cell*4.-1022.+delta/4096.-pins)
    print("mirror max error (m)",err.max(),flush=True)
    assert err.max()<.00013
    print("SGI1",path.stat().st_size,"bytes",hashlib.sha256(path.read_bytes()).hexdigest(),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--check",action="store_true")
    parser.add_argument("--cache-only",action="store_true")
    parser.add_argument("--quick",action="store_true",help="low sample CPU preview in cache only")
    args=parser.parse_args()
    if args.check:
        validate(ASSETS/OUTPUT)
        return
    CACHE.mkdir(parents=True,exist_ok=True)
    lib=engine()
    atlas=np.zeros((Z,Y,X,4),np.uint8)
    lookup(atlas)
    layout=json.loads((ASSETS/"Layout.json").read_text(encoding="utf-8-sig"))
    geometry(lib,layout["pieces"],1 if args.quick else 0)
    for spec in GRIDS[:3]:volume(lib,atlas,spec,args.quick)
    geometry(lib,[dict(name="base",points=[dict(x=0,z=0)])],0)
    for spec in GRIDS[3:]:volume(lib,atlas,spec,args.quick)
    lib.giClear()
    temp=CACHE/("quick.bytes" if args.quick else OUTPUT)
    with temp.open("wb") as f:
        f.write(HEADER)
        atlas.tofile(f)
    validate(temp)
    if not (args.cache_only or args.quick):temp.replace(ASSETS/OUTPUT)


if __name__=="__main__":main()
