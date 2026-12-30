"""Discrete surface overlap audit in pickup-local metres, in Blender background mode."""
from pathlib import Path
import sys,time,json,math,hashlib
sys.path.insert(0,str(Path(__file__).parent))
import assemble,contact,motion
from assemble import D,pub
import numpy as np
import bpy
def mesh(obs):
    v=[];f=[];n=0
    for o in obs:
        m=o.data;m.calc_loop_triangles()
        p=pub.arr(m.vertices,'co',3)
        f.append(pub.arr(m.loop_triangles,'vertices',3,np.int32)+n)
        v.append(p);n+=len(p)
    return np.concatenate(v), np.concatenate(f)
def transform(p,m):return (p@m[:3,:3].T+m[:3,3]).astype('f')
def run(lod,rate):
    inputs={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (D/'Source').glob('*.py')}
    pub.clear();bodies,root=assemble.build(lod)
    gm=motion.groups
    g={k:mesh(bodies[k]) for k in gm}
    # Attachments only. The articulated arm has no closed hull proxy.
    check=contact.Checker()
    trees={k:contact._Static(*g[k],.012 if k in gm[7:] else .025) for k in g}
    c=motion.fk(motion.pose(0))
    rolled=np.concatenate([transform(g[k][0],c[k]) for k in gm[:9]])
    summary={'samplesPerSecond':rate,'lod':lod,'stowedMin':rolled.min(0).tolist(),'stowedMax':rolled.max(0).tolist(),'overlaps':{},'checks':{},'excluded':'mated adjacent joints, bolted base to bed, tool to its own flange/camera, static mounting interfaces'}
    print('stow',summary,flush=True)
    def test(k,v,f,tree):
        summary['checks'][k]=summary['checks'].get(k,0)+1
        if (v.max(0)<tree.lo).any() or (v.min(0)>tree.hi).any():return
        hits=tree.pairs(v,f,*contact._bounds(v,f))
        if hits:
            o=summary['overlaps'].setdefault(k,[t,t,0,0])
            if o[2]==0:print('hit',k,t,len(hits),flush=True)
            o[1]=t;o[2]+=1;o[3]=max(len(hits),o[3])
    # Rigid drive sweep, in the pickup frame. Wheel exterior envelope is laterally invariant.
    v,f=contact.get_station_body()
    for i in range(math.ceil(4.65*rate)+1):
        t=min(4.65,i/rate)
        test('horizontal mirror v truck',v+(0,motion.travel(t),0),f,check.pickup)
    for i in range(5*rate,24*rate+1):
        t=i/rate
        m=motion.fk(motion.pose(t))
        for a in gm[9:]:m[a][1,3]+=motion.travel(t)
        for j,k in enumerate(gm[1:9],1):
            p,f=g[k];v=transform(p,m[k])
            test(k+' v truck',v,f,check.pickup)
            test(k+' v mirror',v,f,check.station)
            for n in [*gm[:min(j-1,5 if j>=7 else 6)],*gm[9:]]:
                vv=((v-m[n][:3,3])@m[n][:3,:3]).astype('f')
                test(k+' v '+n,vv,f,trees[n])
        if i%rate==0:print(t,summary['overlaps'],flush=True)
    summary['sources']=inputs
    (D/'Reports'/('contact_L'+str(lod)+'.json')).write_text(json.dumps(summary,indent=2),'utf8')
    print('FINISH',summary['overlaps'],flush=True)
if __name__=='__main__':
    run(*map(int,sys.argv[-2:]))
