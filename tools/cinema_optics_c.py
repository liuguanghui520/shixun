"""Small CPU checks for the C optical changes. No renderer or media session."""
from pathlib import Path
import os
import json

for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='1'
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
W=ROOT/'engine/CarTwinCinema/Assets/Resources/Works'
B=ROOT/'.cache/cinema/review/B/proof'

def meshes(name):
    with (W/(name+'.bytes')).open('rb') as f:
        assert f.read(4)==b'PVA3'
        for level in range(3):
            nv,ni=np.fromfile(f,np.int32,count=2)
            f.seek(24,1)
            v=np.fromfile(f,dtype=np.dtype([('p','3f'),('n','3f'),('c','4u1'),('uv','2f'),('m','4u1')]),count=nv)
            ind=np.fromfile(f,np.uint32,count=ni).reshape(-1,3)
            yield level,v,ind

def smooth(a,b,x):
    t=np.clip((x-a)/(b-a),0.,1.)
    return t*t*(3.-2.*t)

def geometry():
    # Verify the coverage adjustment recognises only the 64 L1 corners.
    report={}
    for l,v,t in meshes('dish'):
        s=v[v['m'][:,2]==10]
        p=s['p'][:,[0,2]]
        d=((4*s['uv']+.5)%1-.5)*[1.5,1.25]
        expand=((abs(d)<.00427)&(abs(d)>=.00378))*d
        assert np.max(np.abs(p-(s['uv']-.5)*[6.,5.]))<1e-6
        changed=np.count_nonzero(np.linalg.norm(expand,axis=1)>0)
        assert (changed>0)==(l==1)
        report['dish'+str(l)]=dict(total=len(s),expanded=int(changed),maximum=float(abs(expand).max()))
        if l==1:
            gaps=[]
            for width in (.003,.0055,.01,.0145,.08):
                adjusted=p-expand*smooth(.0055,.0145,width)
                gaps.append([width,float(2*np.min(abs(adjusted[:,0])))])
            assert gaps[0][1]>.00799 and gaps[-1][1]<1e-6
            report['horizontalCentralGapM']=gaps
    for name in ('tower','island'):
        for l,v,t in meshes(name):
            x,y,z=v['p'].T
            skip=np.ptp(y[t],axis=1)
            if name=='tower':
                t=t[(skip>155)&(v['m'][t[:,0],2]==3)]
            else:
                radius=np.hypot(x+43.5,z+5.5)
                t=t[(skip>8)&(v['m'][t[:,0],0]==173)&(np.abs(radius[t[:,0]]-16)<.12)]
            if not len(t):continue
            raw=v['c'][np.unique(t),3]
            report[name+str(l)]=[len(raw),int(raw.min()),int(raw.max())]
    return report

def back():
    # Isolate the irradiance term so no tonemap or air change masks the result.
    blue=np.array([.317,.391,.567])
    sand=np.array([.215,.128,.077])
    y=np.array([.2126,.7152,.0722])
    base=((np.array([189,186,178])/255+.055)/1.055)**2.4
    side=np.linspace(-1.,1.,181)
    h=np.linspace(.045,.96,86)[:,None]
    op=np.clip(.56+.34*side+.18*h,0,1)
    ground=(1.-.78*h)*(.74+.26*side*side)
    old=((blue+sand)*.5*base).dot(y)*61/255
    sky=op[...,None]*[.031,.057,.104]+ground[...,None]*[.079,.048,.023]
    after=((sky+(blue+sand)*.5)*base).dot(y)*(.552+.169*op+.048*h)
    assert after.min()>.077 and after.max()<.137
    return dict(before=float(old),after=np.percentile(after,[0,5,50,95,100]).tolist())

def trace():
    data=json.loads((B/'11-detail-gold.json').read_text('utf8'))
    def unit(a):return a/np.linalg.norm(a)
    eye=np.array(list(data['position'].values()))
    sun=np.array(list(data['sun'].values())[:3])
    pivot=np.array([9.60,3.5,-166.65])
    n=unit(sun+unit(np.array([0,232,0])-pivot))
    p=pivot+.35*n
    ax,ay,_=np.deg2rad(list(data['euler'].values()))
    head=np.array([np.sin(ay)*np.cos(ax),-np.sin(ax),np.cos(ay)*np.cos(ax)])
    right=np.array([np.cos(ay),0,-np.sin(ay)]);up=np.cross(head,right)
    samples=[]
    for x,y in [(346,210),(398,152),(460,170),(500,152),(588,150),(633,147),(500,245),(458,115)]:
        d=unit(head+np.tan(np.deg2rad(data['fov'])/2)*((x-480)*right+(270-y)*up)/270)
        pt=eye+d*(np.dot(p-eye,n)/np.dot(n,d))
        ray=d-2*np.dot(d,n)*n
        axisT=-np.dot(pt[::2],ray[::2])/np.dot(ray[::2],ray[::2])
        a=pt+axisT*ray
        dist=np.linalg.norm(a[::2])
        samples.append([x,y,float(dist),float(a[1]),bool(dist<12.5-a[1]*4.95/195.)])
    assert all(x[-1] for x in samples[:6]) and not any(x[-1] for x in samples[6:])
    return samples

def slit():
    result={}
    for m in [.01,.031,.06,.12,.18,.32,.69]:
        # Average energy and standard deviation of one seam's integrated loss
        # across 101 subpixel phases. Ignore the separate physical dark seats.
        pos=np.abs((np.arange(-8,9)[None,:]+np.arange(101)[:,None]/101)*m)
        old=.87*(1-smooth(.002,.065+.55*m,np.maximum(0,pos-.0205)))*min(1,.084/m)
        sigma=np.hypot(.00112**.5,.245**.5*m)
        new=.91*np.exp2(-.72134752*pos**2/sigma**2)*min(1,.055/sigma)
        result[str(m)]=[[float(q.mean()),float(q.std())] for q in (old.sum(axis=1),new.sum(axis=1))]
        if m>=.06: assert result[str(m)][1][1]<result[str(m)][0][1]
    return result

if __name__=='__main__':
    print(json.dumps(dict(geometry=geometry(),shaft=back(),detail=trace(),panel=slit(),
        scope='CPU only. Shadowed shaft diffuse luminance before fog, absent specular. '
              'Detail rays are mirror-plane centre normals. Panel sum/sigma exclude physical gap pixels. '
              'No claim about live performance or render quality.'),indent=2))
