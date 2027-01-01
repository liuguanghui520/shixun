"""Bake deterministic metric meshes and dry mineral PBR maps for the 5203 field.
Usage from Car: D:/MiniConda/envs/cv_hw1/python.exe -B tools/solstice_scatter.py
The handoff binary uses Y up and native Unity winding, four vertex streams.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'): os.environ[k]='1'
import struct, json, math, random, hashlib
from pathlib import Path
import numpy as np
from PIL import Image
from scipy.spatial import ConvexHull
from scipy.ndimage import gaussian_filter

home=Path(__file__).resolve().parents[1]
source=home/'modeling/SolarTower/Solstice/Scatter'
dest=home/'engine/CarTwinSolstice/Assets/Resources/Works'
source.mkdir(parents=True,exist_ok=True)
mat=source/'Materials'
mat.mkdir(exist_ok=True)
sin,cos,pi=math.sin,math.cos,math.pi
Y=np.array((0.,1.,0.))
def polar(a):return np.array([cos(a),0,sin(a)])
def unit(a):return a / max(np.linalg.norm(a),1e-14)

class Geometry:
    def __init__(self):self.xyz=[];self.col=[];self.norm=[];self.tri=[]
    def vertex(self,p,n,color,kind):
        self.xyz.append(p);self.col.append((*color,kind));self.norm.append(n)
    def rock(self,index,lod):
        # Intersect a warped superellipsoid with glacial fracture planes.
        seed=random.Random(10481+index);u=seed.uniform
        shale=index>=10
        depth=u(.52,.98)
        thickness=u(.079,.16) if shale else u(.23,.55)
        yaw=u(-.4,.45)
        cut=u(.63,.93); side=u(.64,.96)
        shape=u(.52,.97)
        tilt=u(-.24,.21); tip=u(-.19,.21)
        pigment=np.array(seed.choice([(110,88,68),(136,115,93),(141,106,76),(95,82,70),(149,129,108),(120,110,97)]))/255.
        ns=[400,85,22][lod]
        t=np.arange(ns)
        xz=np.sqrt(1-(2*(t+.5)/ns-1)**2)
        a=t*2.39996323
        cloud=np.stack((xz*np.cos(a),2*(t+.5)/ns-1,xz*np.sin(a)),axis=-1)
        verts=np.sign(cloud)*np.abs(cloud)**shape
        x,y,z=verts.T
        y[:]=np.minimum(y,cut+tilt*x+tip*z)
        x[:]=np.maximum(x,-side+.17*z-.13*y)
        z[:]=np.minimum(z,.85+.24*x)
        y[:]=np.minimum(y,1.06-.26*z-.42*x)
        verts*=np.array([.5,thickness,.5*depth])
        hull=ConvexHull(verts)
        sign=np.einsum('ij,ij->i',np.cross(verts[hull.simplices[:,1]]-verts[hull.simplices[:,0]],verts[hull.simplices[:,2]]-verts[hull.simplices[:,0]]),hull.equations[:,:3])
        tris=hull.simplices.copy()
        tris[sign<0]=tris[sign<0,::-1]
        x,y,z=verts.T
        out=verts*(1+(.037*np.sin(x*14+z*10)+.026*np.sin(z*27-y*12)+.019*np.sin(y*53+z*26))[:,None])
        out[:,1]+=out[:,0]*yaw*thickness
        n=np.cross(out[tris[:,1]]-out[tris[:,0]],out[tris[:,2]]-out[tris[:,0]])
        vn=np.zeros_like(out)
        for j in range(3):np.add.at(vn,tris[:,j],n)
        n/=np.linalg.norm(n,axis=1)[:,None]
        vn/=np.maximum(1.e-12,np.linalg.norm(vn,axis=1))[:,None]
        for face,normal in zip(tris,n):
            base=len(self.xyz)
            for j in face:
                p=out[j]
                rim=1.-max(0.,np.dot(normal,vn[j]))
                shade=(.68+.44*min(1,max(0.,p[1]/thickness+.17)))*(1-.12*rim)
                self.vertex(p,unit(normal*(.27+min(1,rim*2))+vn[j]*.73),pigment*shade,0)
            self.tri.append([base,base+1,base+2])
    def blade(self,ps,widths,colors,a,kind):
        start=len(self.xyz)
        k=polar(a+pi*.5)
        for i,p in enumerate(ps):
            t=unit(ps[min(len(ps)-1,i+1)]-ps[max(0,i-1)])
            n=unit(np.cross(k,t))
            self.vertex(p-k*widths[i],unit(n-.22*k),colors[i],kind)
            self.vertex(p+k*widths[i],unit(n+.22*k),colors[i],kind)
            if i:
                s=start+2*i
                self.tri.extend(((s-2,s-1,s),(s,s-1,s+1)))
    def twig(self,p,b,r,a,lod,color):
        u=unit(b-p);right=unit(np.cross(polar(a+pi/2),u));up=np.cross(u,right)
        g=(6,4,3)[lod];start=len(self.xyz)
        for i in range(g):
            v=right*cos(i*2*pi/g)+up*sin(i*2*pi/g)
            self.vertex(p+v*r,v,.77*color,.25)
            self.vertex(b+v*r*.61,v,color,.25)
        for i in range(g):
            s=start+2*i;t=start+2*((i+1)%g)
            self.tri.extend(((s,t,s+1),(t,t+1,s+1)))
        # Split at cut ends to keep radial tangents off the end grain.
        caps=len(self.xyz)
        for i in range(g):
            self.vertex(self.xyz[start+2*i],-u,.77*color,.25)
            self.vertex(self.xyz[start+2*i+1],u,color,.25)
        for j in range(1,g-1):
            s=caps+2*j
            self.tri.extend(((caps,s+2,s),(caps+1,s+1,s+3)))
    def grass(self,idx,lod):
        s=random.Random(182+idx);u=s.uniform
        dye=np.array(s.choice([(163,117,52),(134,109,65),(136,127,72),(162,135,90),(123,109,53)]))/255.
        factor=u(.6,1.)
        for i in range([132,50,14][lod]):
            a=i*2.3999632+u(-.31,.31)
            d=polar(a)
            out=u(.08,.57)
            length=u(.51,1.)*(1.-.76*out)
            lean=polar(.54)*.16
            root=d*u(.0,.124)-Y*.126
            w=u(.004,.015)*[1.,1.6,2.7][lod]
            tint=dye*u(.59,1.29)
            paths=np.linspace(0.,1.,(6,4,3)[lod])
            ps=[root+Y*(length*t*factor+.11-.11*(1-t)**2-out*t*t*t*.35)+(d*out+lean)*t*t for t in paths]
            self.blade(ps,[w*(1.02-.99*t**1.58) for t in paths],[tint*(.29+.92*t**.54) for t in paths],a,1.)
            if out<.21 and i%2==1 and lod!=2:
                for j in range(3 if not lod else 1):
                    # Anchor the seed head on the bent blade, even as the
                    # stem leans far outward on mature specimens.
                    base=ps[-1]+(ps[-2]-ps[-1])*.38
                    head=base+d*(.08+.01*j)+Y*.16+polar(a+2.2*j)*.036
                    self.blade([base,(base+head)*.5,head],[.003,.012,.001],[tint*v for v in (.8,1.56,1.87)],a+.91*j,.81)
    def bush(self,idx,lod):
        rng=random.Random(333+idx); u=rng.uniform
        dead=idx>=33
        stem=np.array((99,71,44))/255.
        sage=np.array(rng.choice([(94,100,54),(122,104,42),(116,125,74),(122,134,88)]))/255.
        for k in range(([8,6,4] if not dead else [5,4,3])[lod]):
            a=2.4*k+.08*idx
            h=u(.3,.56);r=u(.2,.43)
            root=polar(a)*.074-Y*.13
            knuckle=polar(a)*r*.33+Y*h*.54
            self.twig(root,knuckle,.026,a,lod,stem)
            for j in range([4,3,2][lod]):
                g=random.Random(idx*144+k*1617+j);v=g.uniform
                az=a+v(-1.23,1.22)
                b=knuckle+Y*v(.025,.25)+polar(az)*v(.09,.19)
                e=b+Y*v(.013,.26)+polar(az-.2)*v(.09,.28)
                self.twig(knuckle,b,.0145,az,lod,stem)
                self.twig(b,e,.0094,az,lod,stem*1.16)
                for m in range([6,4,2][lod]):
                    f=m*2.4+az
                    mid=b+(e-b)*(.12+.86*(1+m)/[6,4,2][lod])
                    tip=mid+polar(f)*v(.02,.18)+Y*v(.06,.20)
                    if lod==0 or dead:self.twig(mid,tip,.004,f,lod,stem*1.22)
                    if dead:continue
                    dye=sage*v(.63,1.30)
                    for l in range([6,3,2][lod]):
                        aLeaf=f+2.4*l
                        start=mid+(tip-mid)*l/[6,3,2][lod] if not lod else mid
                        end=start+polar(aLeaf)*v(.02,.092)+Y*v(.036,.153)*(1+.4*lod)
                        width=v(.009,.019)*(1+1.42*lod)
                        self.blade([start,(start+end)*.5+.008*Y,end],[.002,width,.001],[dye*s for s in (.63,1.,1.39)],aLeaf,.90)
    def encode(self):
        p=np.array(self.xyz,dtype='<f4');n=np.array(self.norm,dtype='<f4')
        c=np.round(np.clip(self.col,0,1)*255).astype('u1')
        tri=np.asarray(self.tri,dtype='<u2')
        assert np.max(tri)<len(p)<65536 and np.isfinite(n).all()
        ar=np.linalg.norm(np.cross(p[tri[:,1]]-p[tri[:,0]],p[tri[:,2]]-p[tri[:,0]]),axis=1)
        assert ar.min()>1e-11 and np.min(np.linalg.norm(n,axis=1))>.999
        return struct.pack('<ii',len(p),tri.size)+p.tobytes()+n.tobytes()+c.tobytes()+tri.tobytes()
def surface():
    N=1024
    rnd=np.random.default_rng(413)
    def f(s):
        n=gaussian_filter(rnd.standard_normal((N,N)),s,mode='wrap')
        return n/n.std()
    y,x=np.mgrid[0:N,0:N]/N
    strata=np.cos(2*pi*(y*21+x*6)+f(48)*2.7+f(12)*.29+f(3)*.057)
    cut=f(4)+f(22)+f(68)
    vein=np.exp(-(cut*7.)**2)
    sand=f(.45);iron=f(31)+f(2)*.54
    h=strata*.52+iron*.18+sand*.12+f(7)*.54-.46*vein
    dx=(np.roll(h,1,1)-np.roll(h,-1,1))*.4
    dy=(np.roll(h,1,0)-np.roll(h,-1,0))*.4
    n=np.stack((dx,dy,np.ones_like(h)),axis=-1);n/=np.linalg.norm(n,axis=-1)[...,None]
    albedo=np.stack([.51+.04*iron-.039*vein,.41+.018*iron,.318-.009*iron],axis=-1)
    albedo+=((sand*.042+strata*.023+f(1.5)*.027))[...,None]
    ao=1.-vein*.29-.112*np.clip(-h,0,1)
    roughness=.784-sand*.032+iron*.038+vein*.012
    orm=np.stack([ao,roughness,np.zeros_like(ao)],axis=-1)
    for label,data in [('BaseColor',albedo),('Height',h*.19+.5),('Normal',n*.5+.5),('ORM',orm)]:
        Image.fromarray((np.clip(data,0,1)*255+.5).astype('u1')).save(mat/('Aeolian_'+label+'.png'))
    # Detail texture in linear data space: tangent XY, roughness, micro-albedo.
    return (np.clip(np.stack([n[...,0]*.5+.5,n[...,1]*.5+.5,roughness,albedo.mean(-1)],-1),0,1)*255+.5).astype('u1').tobytes()
def main():
    specs=[]
    data=bytearray(b'SC34')
    # All 21 lithic variants are also usable as pebbles.
    data.extend(surface())
    for idx in range(36):
        sizes=[]
        for lod in range(3):
            g=Geometry()
            if idx<21:g.rock(idx,lod)
            elif idx<27:g.grass(idx,lod)
            else:g.bush(idx,lod)
            data.extend(g.encode())
            sizes.append(len(g.tri))
        specs.append(dict(id=idx,triangles=sizes))
    (dest/'Scatter34.bytes').write_bytes(data)
    result=dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),meshes=specs)
    (source/'catalog.json').write_text(json.dumps(result,indent=2))
    print(result['sha256'],len(data),np.array([s['triangles'] for s in specs]).sum(0))
if __name__=='__main__':main()
