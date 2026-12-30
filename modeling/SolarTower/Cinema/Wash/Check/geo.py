"""Isolated read-only analysis. Unity XYZ metres. All rotations on local column vectors."""
import math, struct, json, io, re, hashlib
import numpy as np
from scipy.spatial.transform import Rotation as Rot
from pathlib import Path
A=Path('engine/CarTwinCinema/Assets')
R=A/'Resources'
P=A/'PVInput/Cleaner10'
W=R/'Works'
from target import CACHE
class Read(io.BytesIO):
    def num(self,fmt):
        arr=struct.unpack('<'+fmt,self.read(struct.calcsize('<'+fmt)))
        return arr if len(arr)>1 else arr[0]
    def name(self): return self.read(self.num('i')).decode()
    def arr(self,type,n,k):
        return np.frombuffer(self.read(n*k*np.dtype(type).itemsize),dtype=type).reshape(n,k)
r=Read((P/'Vehicle.bytes').read_bytes())
magic,n,k=r.num('Iii')
assert magic==0x314D5352
nodes=[]; nameOf={}; byName={}
for i in range(n):
    name=r.name();parent,mesh=r.num('ii'); x=np.array(r.num('10f'))
    assert np.allclose(x[7:10],1,atol=1.e-5)
    nodes.append((name,parent,mesh,x[:3],x[3:7]))
    nameOf[i]=name;byName[name]=i
meshes=[]
for i in range(k):
    label=r.name();size,sub=r.num('ii')
    xyz=r.arr('<f4',size,8)
    mats={}
    for j in range(sub):
        mat=r.name();t=r.num('i')
        ids=r.arr('<i4',t//3,3)
        if mat in mats:mats[mat]=np.concatenate([mats[mat],ids])
        else:mats[mat]=ids
    meshes.append((label,xyz[:,:3],mats))
assert not r.read()
orig=Path('modeling/PVInspection/Cleaner10/model/Cleaner10.glb')
assert hashlib.sha256(orig.read_bytes()).hexdigest()==json.loads((P/'geometry.json').read_text())['sha256']
r=Read((R/'PV/WashMotion.bytes').read_bytes())
n,samples=r.num('ii'); tracks={}
for i in range(n):
    name=r.read(r.num('B')).decode();kind=r.num('B')
    values=np.array(r.arr('<f4',samples,kind+3),float)
    tracks[(byName[name],kind)]=values
assert not r.read()
def rot(axis,deg):return Rot.from_euler(axis,deg,degrees=True).as_matrix()
def trans(x,q=np.eye(3)):
    m=np.eye(4);m[:3,3]=x;m[:3,:3]=q;return m
def mat(x,q):return trans(x,Rot.from_quat(q).as_matrix())
def pos(m,p):return p@m[:3,:3].T+m[:3,3]
def inv(m):return trans(-m[:3,:3].T@m[:3,3],m[:3,:3].T)
def part(m):return m[:3,3],m[:3,:3]
r=Read((W/'HeliostatPlan.bytes').read_bytes());magic,n=r.num('Ii')
assert magic==0x43535031
centers=r.arr('<f4',n,2)
origin=np.insert(centers[0],1,0).astype(float)
pivot=origin+np.array([0.,3.5,0])
nrm=np.array([0,.68,-.733212]);nrm/=np.linalg.norm(nrm)
x=np.array([1.,0.,0.]);slope=np.cross(x,nrm)
face=pivot+.35*nrm; plane=trans(face,np.stack([x,nrm,slope],1));toPlane=inv(plane)
r=Read((W/'dish.bytes').read_bytes());assert r.num('I')==0x33415650
dish=[]
for i in range(3):
    n,k=r.num('ii');bounds=r.num('6f')
    data=r.arr('<u1',n,40);idx=r.arr('<i4',k//3,3)
    verts=data.view('<f4')[:,:3].astype(float);verts[:,1]-=3.85
    dish.append((verts,idx,data))
assert not r.read()
r=175.4;theta=-6.5/r
truck=np.array([-r*math.sin(theta),0,-r*math.cos(theta)])
truckR=rot('y',math.degrees(theta)-90)
base=toPlane@trans(truck,truckR)
armNames=['Slide','Slew','Elevation','Leveller','Knuckle','Upper_Pitch','Telescope','Wrist','Wrist_Yaw','Tilt','Coupler_Release','Brush_Roll']
arm=[byName['PV10_'+k] for k in armNames]
def node(n):
    return byName[n] if isinstance(n,str) else n
def sample(n,u):
    item=node(n);name,parent,mesh,x,q=nodes[item]
    idx=min(99,int(u*100));f=u*100-idx
    if (item,0) in tracks:
        values=tracks[item,0];x=(1-f)*values[idx]+f*values[idx+1]
    if (item,1) in tracks:
        values=tracks[item,1]; q=Rot.from_quat(values[idx]); nxt=Rot.from_quat(values[idx+1])
        q=(q*Rot.from_rotvec((q.inv()*nxt).as_rotvec()*f)).as_quat()
    return mat(x,q)
def world(n,u,mods=None,mats=None):
    if mats is None:mats={}
    if -1 not in mats:mats[-1]=base
    i=node(n)
    if i not in mats:
        p=nodes[i][1]; L=sample(i,u)
        if mods and nameOf[i] in mods:L=mods[nameOf[i]](L)
        mats[i]=world(p,u,mods,mats)@L
    return mats[i]
def axis(u,mods=None):
    m=world(arm[-1],u,mods)
    return np.array([m[:3,3]+s*m[:3,2] for s in (-1.6,0.,1.6)])
