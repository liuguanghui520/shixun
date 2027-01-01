"""Offline relief and surface library. Distances are in Unity metres, X east, Z north.
Use the project's cv_hw1 environment. All construction is deterministic.
"""
from pathlib import Path
import os,struct
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import numpy as np
import cv2
from scipy.spatial import cKDTree
cv2.setNumThreads(2)
ROOT=Path(__file__).resolve().parents[1]
W=ROOT/'engine/CarTwinSolstice/Assets/Resources/Works'
LIB=ROOT/'modeling/SolarTower/Solstice/Land'
LIB.mkdir(exist_ok=True,parents=True)
with (W/'HeliostatPlan.bytes').open('rb') as f:
    sig,count=struct.unpack('<II',f.read(8))
    assert sig==0x43535031
    centres=np.fromfile(f,'<f4',2*count).reshape(-1,2)
pins=cKDTree(centres)
def fade(a,b,x):
    u=np.clip((x-a)/(b-a),0,1)
    return u*u*(3-2*u)

def n(x,z,s,k):
    # Seeded rotated noise, progressively shorter wavelengths
    h=np.random.default_rng(k).uniform(-1,1,(512,512)).astype('f')
    ang=1.271*k
    m=(np.cos(ang)*x+np.sin(ang)*z)/s
    t=(np.cos(ang)*z-np.sin(ang)*x)/s
    return cv2.remap(h,m.astype('f'),t.astype('f'),cv2.INTER_CUBIC,borderMode=cv2.BORDER_WRAP)
def grade(x,z):
    r=np.hypot(x,z)
    a,b=np.abs(x),np.abs(z)
    cross=np.minimum(np.minimum(a,b),np.abs(a-b)*.70710678)
    road=np.minimum(np.maximum(cross-5,r-1020),np.maximum(a-5,z))
    for R,h in [(180,8),(350,4.5),(540,4.5),(750,4.5),(990,4.5)]:
        d=np.abs(r-R)-h
        # Rounded kerb return on every radial road.
        road=np.minimum(np.minimum(d,road),7-np.hypot(np.minimum(0,d-7),np.minimum(0,road-7))+np.maximum(0,np.minimum(d-7,road-7)))
    return np.minimum(road,r-139)
def relief(x,z,pitch):
    r=np.hypot(x,z)
    edge=grade(x,z)
    if pitch>=16:
        # Broad floor, braided drainage, two folded escarpments, apron fan.
        a=x+n(x,z,480,1)*148+n(x,z,104,4)*35
        b=z+n(x,z,361,3)*101+n(x,z,140,2)*21
        radial=np.hypot(a,b)
        ang=np.arctan2(a,b)
        crest=2050+np.sin(ang*5)*190+np.sin(ang*11+1.3)*107
        front=1510+np.cos(ang*6+3)*153+np.sin(ang*4)*61
        ribs=n(a,b,310,11)*.62+n(a,b,148,17)*.25+n(a,b,70,8)*.13
        spur=1-np.abs(n(a,b,153,10))
        cliff=(1.05+ribs*.85)*(.69+.31*spur)+.083*n(a,b,39,12)+.045*n(a,b,20,13)
        throat=np.exp(-((radial-crest)/320)**2)*(.86+.29*np.cos(ang*4+1))
        inner=np.exp(-((radial-front)/205)**2)*(.78+.42*np.sin(ang*6))
        cut=1-.52*np.exp(-(n(x,z,251,15)*4.6)**2)
        shoulder=9+8*n(x,z,190,13)+3*n(x,z,104,22)
        h=shoulder+cliff*(198*throat+71*inner)*cut
        h=np.minimum(445,h)*fade(1030,1345,r)*fade(3200,2630,r)*fade(5+pitch*1.42,160,np.abs(x)+np.maximum(z,0.))
        # Keep all vertices outside the square inner cut. The first 24m are shared.
        h*=fade(1024,1128,np.maximum(abs(x),abs(z)))
    else:
        dist=pins.query(np.stack([x,z],-1),workers=2)[0]
        u=.807*x+.59*z
        v=.807*z-.59*x
        gravel=.067*n(x,z,5.2,12)+.030*n(x,z,2.6,13)+.020*n(x,z,1.31,14)
        drift=.08*n(x,z,19,20)+.10*n(x,z,41,10)
        drift+=.045*n(u*.2,v,2.6,14)+.030*np.sin(v*1.93+.90*n(x,z,5,11))
        pan=.76+.37*n(u,v,27,15)
        dry=-.178*pan*np.exp(-((edge-2.32)*.96)**2)
        wash=-.061*fade(1.6,3.,edge)+.061*fade(6,15,edge)
        h=-.024+dry+wash+gravel+drift*fade(2,9,edge)
        h=np.clip(h,-.24,.245)*fade(1.5+pitch*1.415,3.3+pitch*1.415,dist)
        # At non-intersecting graded strips the minimum flat collar must
        # exceed even the longest triangle diagonal. No hidden mesh offset.
        h*=fade(1.415*pitch,.44+1.415*pitch,edge)
        if pitch==8:h*=0
        if pitch==1.25:h*=fade(320,314,np.maximum(abs(x),abs(z)))
    return h

# A fixed diagonal and a shared edge at every ring make the assembly continuous.
# The outer cap fades fully to the atmospheric horizon before its far vertices.
zones=[(-120,-310,384,.625),(-320,-320,512,1.25),(-1024,-1024,256,8.),(-3328,-3328,416,16.),(-6656,-6656,52,256.)]
def meshes():
    levels=[]
    with (W/'Land34Height.bytes').open('wb') as stream:
        stream.write(struct.pack('<III',0x34334c53,count,len(zones)))
        for i,(x0,z0,N,step) in enumerate(zones):
            g=np.arange(N+1,dtype='f')*step
            x,z=np.meshgrid(g+x0,g+z0)
            heights=relief(x,z,step) if i!=4 else np.zeros_like(x)
            if not i:
                # Snap the entire transition to the coarser outer plane. The
                # same guard handles the two 1.25m cell junctions with spokes.
                heights*=fade(0,8,np.minimum.reduce((x-x0,z-z0,x0+240-x,z0+240-z)))
            if i==1:
                dist=np.maximum(np.abs(x)-120,np.abs(z+190)-120)
                heights*=fade(0,8,dist)
            heights=np.round(heights,4).astype('<f4')
            assert np.isfinite(heights).all()
            assert max(abs(heights[0]).max(),abs(heights[-1]).max(),abs(heights[:,0]).max(),abs(heights[:,-1]).max())==0
            levels.append(heights)
            stream.write(struct.pack('<fffI',x0,z0,step,N))
            stream.write(heights.tobytes())
            print('Level',i,N,float(np.min(heights)),float(np.max(heights)),np.count_nonzero(heights),flush=True)
    # Same linear interpolation as runtime. This tests construction tolerances
    # on actual triangles, including grade corners, foundations and guide route.
    def point(x,z):
        h=np.zeros_like(x)
        for (x0,z0,N,step),image in zip(zones[::-1],levels[::-1]):
            a=(x-x0)/step
            b=(z-z0)/step
            ii=np.clip(a.astype(int),0,N-1)
            jj=np.clip(b.astype(int),0,N-1)
            m=(a>=0)&(a<=N)&(b>=0)&(b<=N)
            u=a-ii;v=b-jj
            p=image[jj,ii+1];q=image[jj+1,ii]
            h[m]=np.where(u+v<=1,image[jj,ii]*(1-u-v)+u*p+v*q,image[jj+1,ii+1]*(u+v-1)+(1-u)*q+(1-v)*p)[m]
        return h
    a=np.linspace(0,2*np.pi,65536)
    for radius in (139,172,180,188,345.5,354.5,535.5,544.5,745.5,754.5,985.5,994.5):
        assert not np.any(point(radius*np.cos(a),radius*np.sin(a)))
    for a in np.arange(0.,np.pi*2,.3):
        assert not np.any(point(centres[:,0]+np.sin(a)*1.4,centres[:,1]+np.cos(a)*1.4))
    for a in np.arange(0.,np.pi*2,.25*np.pi):
        r=np.linspace(-1000,1000,65000)
        xx=r*np.sin(a);zz=r*np.cos(a)
        assert not np.any(point(xx,zz))
    print('PASS exact grades, pads and road rings')
def material():
    """Separate GL-compatible material, then pack normal XZ, albedo and height."""
    from PIL import Image
    rng=np.random.default_rng(342815)
    N=1024
    def softened(img,s):
        r=int(3*s+1)
        out=cv2.GaussianBlur(np.pad(img,r,mode='wrap'),(2*r+1,2*r+1),s)
        return out[r:-r,r:-r]
    def noise(s):
        b=softened(rng.standard_normal((N,N),dtype=np.float32),s)
        return b/b.std()
    # Angular clasts. A periodic wrap is applied before edge rounding;
    # the exposed chips and sand fines have different reflectance statistics.
    bed=np.zeros((N,N,2),'f')
    for scale,num in [(7,2070),(3,8500),(1.5,18000)]:
        for k in range(num):
            x,y=rng.integers(N,size=2)
            ang=rng.uniform(0,6.283)
            a=ang+np.arange(6)*1.0472
            size=scale*rng.uniform(.55,1.88)
            shape=size*rng.uniform(.56,1.23,6)
            axis=np.array([np.cos(ang),np.sin(ang)])
            vector=np.stack([np.sin(a),np.cos(a)],axis=1)*shape[:,None]
            vector-=np.outer(vector@axis,axis)*rng.uniform(.05,.54)
            col=(.32+size*.039,rng.uniform(.08,.89))
            for i in ([0,N] if x<18 else ([0,-N] if x>N-18 else [0])):
                for j in ([0,N] if y<18 else ([0,-N] if y>N-18 else [0])):
                    cv2.fillConvexPoly(bed,(vector+[x+i,y+j]).round().astype('i'),col)
    dust=noise(10)
    fines=noise(.58)
    fine2=noise(2.4)
    height=np.clip(.32+softened(bed[:,:,0],.95)*.63+.033*dust+.027*fines+.039*fine2,.01,.99)
    albedo=np.clip(.51+softened(bed[:,:,1]-.75*bed[:,:,0],.52)*.63+.048*fine2+.075*fines-.025*dust,.06,.94)
    rough=np.clip(.743-.195*height+.095*fines,.32,.96)
    ao=np.clip(.98+.48*(height-softened(height,2.)),.5,1.)
    x=(np.roll(height,1,axis=1)-np.roll(height,-1,axis=1))*1.66
    z=(np.roll(height,-1,axis=0)-np.roll(height,1,axis=0))*1.66
    normals=np.stack((x,z,np.ones_like(height)),axis=2)
    normals/=np.linalg.norm(normals,axis=-1,keepdims=True)
    def image(field):
        return Image.fromarray(np.round(np.clip(field,0,1)*255).astype('uint8'))
    image(.5*normals+.5).save(LIB/'Land34_Normal.png')
    image((.68+.61*albedo[:,:,None])*np.array([.565,.495,.416])).save(LIB/'Land34_BaseColor.png')
    image(np.stack([ao,rough,np.zeros_like(ao)],axis=2)).save(LIB/'Land34_ORM.png')
    Image.fromarray(np.round(height*65535).astype('uint16')).save(LIB/'Land34_Height.png')
    image(np.dstack([.5*normals[:,:,:2]+.5,albedo,height])).save(W/'Land34Chip.bytes',format='PNG')
    print('Normal sigma',normals[:,:,:2].std(),'albedo, height means',albedo.mean(),height.mean())
if __name__=='__main__':
    meshes()
    material()

