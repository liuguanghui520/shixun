"""Read-only rigid-link sampling and collision helpers."""
from geo import *
from functools import lru_cache
def ease(t,a,b):
    z=max(0,min((t-a)/(b-a),1))
    return z*z*(3-2*z)

@lru_cache(None)
def geo(i):
    label,verts,mats=meshes[nodes[i][2]]
    tri=np.concatenate(list(mats.values()))
    tags=np.concatenate([np.full(len(t),k) for k,t in mats.items()])
    return verts.astype(float),tri,tags
def place(i,u,mods=None,mats=None):
    v,tri,tags=geo(i);M=world(i,u,mods,mats)
    return pos(M,v),tri,tags

def contacts(a,b,tol=1e-8):
    # Full triangle SAT including in-plane edge axes for coplanar parts.
    av,at,am=a;bv,bt,bm=b
    if np.any(av.max(0)+tol<bv.min(0)) or np.any(bv.max(0)+tol<av.min(0)):return np.empty((0,2),dtype=int)
    v=av[at];w=bv[bt]
    vl=v.min(1);vh=v.max(1);wl=w.min(1);wh=w.max(1)
    i=np.flatnonzero(((vh>=wl.min(0)-tol)&(vl<=wh.max(0)+tol)).all(1))
    j=np.flatnonzero(((wh>=vl.min(0)-tol)&(wl<=vh.max(0)+tol)).all(1))
    if not(len(i) and len(j)):return np.empty((0,2),dtype=int)
    pieces=[]
    for k in range(0,len(i),80):
        g=i[k:k+80]
        ok=np.ones((len(g),len(j)),bool)
        for dim in (0,1,2):
            ok&=(vh[g,None,dim]+tol>=wl[j,dim])
            ok&=(vl[g,None,dim]-tol<=wh[j,dim])
        q,h=np.where(ok)
        if len(q): pieces.append(np.stack((g[q],j[h]),1))
    if not pieces:return np.empty((0,2),dtype=int)
    ids=np.concatenate(pieces,0)
    v=v[ids[:,0]];w=w[ids[:,1]]
    e=np.roll(v,-1,axis=1)-v; f=np.roll(w,-1,axis=1)-w
    n=np.cross(e[:,0],e[:,1]); m=np.cross(f[:,0],f[:,1])
    axes=[n,m]+[np.cross(e[:,i],f[:,j]) for i in range(3) for j in range(3)]+[
        np.cross(e[:,i],n) for i in range(3)]+[np.cross(f[:,i],m) for i in range(3)]
    keep=np.arange(len(ids))
    for full in axes:
        if not len(keep):break
        z=full[keep];margin=np.linalg.norm(z,axis=1)*tol+1e-15
        p=np.einsum('ijk,ik->ij',v[keep],z);q=np.einsum('ijk,ik->ij',w[keep],z)
        keep=keep[(p.min(1)<=q.max(1)+margin)&(q.min(1)<=p.max(1)+margin)]
    return ids[keep]

def custom(el,upper):
    return {name:(lambda m,key=name:sample(key,el))
        for name in ('PV10_Elevation','PV10_Leveller','PV10_Lift_Barrel','PV10_Lift_Piston')} | {
        name:(lambda m,key=name:sample(key,upper))
        for name in ('PV10_Upper_Pitch','PV10_Crowd_Barrel','PV10_Crowd_Piston')}

UE=0.37223113
UB=0.52305223
def curves(u,endreach=.85,begin=.42):
    if u<=begin:return u,u
    h=min(u,.59)
    h+=(UE-h)*ease(u,.59,endreach)
    dist=UB-begin
    y=min(2*dist,u-begin)
    b=begin+y-y*y/(4*dist)
    return h,b
def best(u,**args):return custom(*curves(u,**args))

def envelope(m,coords=(-1.6,1.6),radius=.5):
    p,Q=part(m);v=Q[:,2]
    hard=p+np.array(coords)[:,None]*v
    s=radius*np.linalg.norm(Q[:,:2],axis=1)
    return hard.min(0)-s,hard.max(0)+s

def strip(m,coords=(-1.6,1.6),radius=.5):
    p,Q=part(m)
    c=Q@np.array([0,0,1])
    r=Q[:,:2].T@np.array([0,-1,0]);r=r/np.linalg.norm(r)
    ps=Q[:,:2]@r*radius+p
    return ps+np.array(coords)[:,None]*c
