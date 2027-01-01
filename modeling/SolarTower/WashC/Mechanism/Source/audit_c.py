"""Read back WCM1 and the actual published components, independent of the modeller."""
from pathlib import Path
import struct,json,sys,types,hashlib,collections,time
BASE=Path(__file__).resolve().parents[1];ROOT=BASE.parents[3]
CACHE=ROOT/'.cache/washC/01'
CACHE.mkdir(exist_ok=True,parents=True)
import os
os.chdir(ROOT)
sys.path.insert(0,str(ROOT/'modeling/SolarTower/Cinema/Wash/Check'))
sys.modules['target']=types.SimpleNamespace(CACHE=CACHE)
from kinematics import *
WCM=ROOT/'engine/CarTwinWashC/Assets/Resources/WashC/Mechanism/GuideMesh.bytes'
if '--candidate' in sys.argv:WCM=CACHE/'GuideMesh.bytes'
stream=Read(WCM.read_bytes())
assert stream.read(4)==b'WCM1'
G={}
for i in range(stream.num('i')):
    n,vc,tc=stream.num('iii')
    key=stream.read(n).decode()
    buf=stream.arr('<f4',vc,8).astype(float)
    tri=stream.arr('<i4',tc,3)
    assert np.isfinite(buf).all() and tri.max()<len(buf)
    G[key]=(buf,tri)
assert not stream.read()
Unity=toPlane@trans([6.6,0,-175.226],rot('y',-90))@inv(base)
X,Y,Z=np.eye(3)
def armSample(u,mode='auto'):
    if mode=='ordinary':return None
    el,up=curves(u)
    if mode=='auto' and u>.59:el=.59+(.48-.59)*ease(u,.59,.85)
    return custom(el,up)
def kit(turn,lift=0,seat=0):
    release=ease(turn,0,.29);swing=ease(turn,.26,.88);travel=ease(turn,.53,1)
    dz=travel*(5*lift-2.50+1.76970747)
    dy=release*(.68-.184*seat-.95619404)
    q=rot('x',-.019619675*release);offset=q@np.array([0,dy,dz])
    spin=q@rot('y',90*swing)
    h=trans(offset,spin)
    mats={'Saddle':np.eye(4),'Carriage':trans(offset),'Turntable':h}
    for j in range(5):mats['Stage'+str(j)]=trans(Z*offset[2]*(j/4))
    for j in range(1,4):mats['Ram'+str(j)]=trans(Y*offset[1]*(j/3)+Z*offset[2])
    return mats
def flexible(mats):
    dy,dz=mats['Turntable'][1:3,3];r=.052; step=dz/4; L=(36*.044-math.pi*r+step)/2
    for j in range(4):
        for k in range(36):
            a=(k+.5)*.044
            q=max(0,min((a-L)/r,math.pi))
            d=min(a,2*L+math.pi*r-a,L+r*math.sin(q))
            yield 'Link',trans([-.609+.066*j,1.11-r*math.cos(q),-.49+step*j+d],rot('x',-math.degrees(q)))
    old=None
    for k in range(45):
        f=k/44;ang=8*math.pi*f
        p=np.array([-.282+.022*math.cos(ang),1.142+f*(.796+dy-1.142),dz+.022*math.sin(ang)])
        if k:
            d=p-old;z=d/np.linalg.norm(d);x=np.cross(X,z);x/=np.linalg.norm(x)
            yield 'Flex',trans(.5*(p+old),np.stack([x,np.cross(z,x),z*(np.linalg.norm(d)+.004)/.054],1))
        old=p
def shape(b):
    k=kit(*b);out={}
    for name,m in k.items():
        buf,ids=G[name];out[name]=(pos(m,buf[:,:3]),ids,None)
    for name,group in [('Chain','Link'),('Hose','Flex')]:
        buf,ids=G[group];q=[pos(m,buf[:,:3]) for g,m in flexible(k) if g==group]
        out[name]=(np.concatenate(q),np.concatenate([ids+i*len(buf) for i in range(len(q))]),None)
    return out
def hit(l,r):
    av,at,_=l;bv,bt,_=r
    hi=np.minimum(av.max(0),bv.max(0));lo=np.maximum(av.min(0),bv.min(0))
    if np.any(hi<lo): return None
    def filt(v,t):
        q=v[t];return t[((q.max(1)>=lo)&(q.min(1)<=hi)).all(1)]
    for it in range(2):
        at=filt(av,at);bt=filt(bv,bt)
        if not(len(at) and len(bt)):return None
        q=av[at].reshape(-1,3);w=bv[bt].reshape(-1,3)
        hi=np.minimum(q.max(0),w.max(0));lo=np.maximum(q.min(0),w.min(0))
        if np.any(hi<lo):return None
    pairs=contacts((av,at,None),(bv,bt,None),1e-8)
    if len(pairs):
        a=av[at[pairs[:,0]]].reshape(-1,3);b=bv[bt[pairs[:,1]]].reshape(-1,3)
        return [len(pairs),np.maximum(a.min(0),b.min(0)).round(4).tolist(),np.minimum(a.max(0),b.max(0)).round(4).tolist()]
def mesh_test():
    r={}
    for name,(buf,t) in G.items():
        v=buf[t,:3];d=np.cross(v[:,1]-v[:,0],v[:,2]-v[:,0])
        uv=buf[t,6:];cross=(uv[:,1,0]-uv[:,0,0])*(uv[:,2,1]-uv[:,0,1])-(uv[:,1,1]-uv[:,0,1])*(uv[:,2,0]-uv[:,0,0])
        q=float(np.min((d*buf[t,3:6].mean(1)).sum(1)/np.linalg.norm(d,axis=1)))
        r[name]=dict(vertices=len(buf),tris=len(t),minArea=float(np.linalg.norm(d,axis=1).min()/2),
                     minNormalCos=q,minUV=float(np.min(abs(cross))))
        assert q>.70 and r[name]['minArea']>1e-13 and r[name]['minUV']>1e-12,r[name]
    return r
def collisionSamples():
    for b in [(0,0,0),(.15,0,0),(.5,0,0),(.7,0,0),(.9,0,0),(1,0,0),(1,.15,1),(1,.5,1),(1,1,1)]:
        S=shape(b)
        M=kit(*b)['Turntable']
        print('pose',b,flush=True)
        for i in (157,159,161,154,153):
            buf,t,_=geo(i)
            m=M if i==157 else inv(world(158,1,armSample(1)))@world(i,1,armSample(1))
            for n,g in S.items():
                h=hit(g,(pos(m,buf),t,None))
                if h:print(n,i,h)
    print('self at 0')
    S=shape((0,0,0))
    for i,(n,g) in enumerate(S.items()):
        for p,w in list(S.items())[:i]:
            h=hit(g,w)
            if h: print(n,p,h)
if __name__=='__main__':
    print('mesh',sum(o['tris'] for o in mesh_test().values()))
    collisionSamples()
