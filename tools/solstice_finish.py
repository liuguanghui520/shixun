"""Solstice PBR authoring and linear differential texture array. Run with python -B."""
from pathlib import Path
import os
for name in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[name]='2'
import struct, json, hashlib, math, time, argparse
import numpy as np
import cv2
cv2.setNumThreads(2)
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
LIB=ROOT/'modeling/SolarTower/Solstice/Finish'
MAPS=LIB/'Textures'
TEMP=ROOT/'.cache/solstice/02'
TARGET=ROOT/'engine/CarTwinSolstice/Assets/Resources/Works/SolsticeFinish.bytes'
NWEB=640
# name, size, physical repeat (m), representative linear-PBR material swatch in
# sRGB, roughness, metalness, tangent encoding range. Powder also serves enamel.
RECIPES=(
    ('Powder',4096,.275,'e9e9e5',.413,0.,.128),
    ('Pearl',4096,.154,'f1f1ea',.343,0.,.112),
    ('Brush',2048,.328,'c5c9cd',.338,.98,.158),
    ('Spangle',2048,.492,'b8bec0',.504,.88,.183),
    ('Jacket',4096,.924,'d9dedd',.38,.68,.122),
    ('Cement',2048,.905,'bdbab2',.846,0.,.31),
    ('Glazing',2048,1.37,'1a354e',.151,.31,.061),
    ('Runoff',2048,2.27,'b5a58b',.602,0.,.164),
)
F=np.float32
def byte(a):
    return np.clip(a+.5,0,255).astype('uint8')

def unit(x):
    x-=x.mean(dtype='d')
    x/=max(x.std(dtype='d'),.0000001)
    return x

class Surface:
    def __init__(self,i):
        self.i=i
        self.name,self.n,self.period,clr,self.rough,self.metal,self.scale=RECIPES[i]
        self.rgb=list(bytes.fromhex(clr))
        self.rng=np.random.default_rng(403211+7919*i)

    def field(self,x,y=None):
        # Cubic interpolation between wrapped control cells. Resolutions are
        # divisors of the physical tile. Every band joins at both boundaries.
        n=self.n; y=y or x
        a=self.rng.standard_normal((y,x),dtype=F)
        if x==y==n:return a
        pad=2
        a=np.pad(a,pad,mode='wrap')
        u=pad*n//x; v=pad*n//y
        a=cv2.resize(a,(n+2*u,n+2*v),interpolation=cv2.INTER_CUBIC)
        return unit(a[v:v+n,u:u+n])

    def pits(self,count,scale):
        # Periodic meniscus profile for powder pinholes, entrained bubbles
        # and shallow mineral craters, radii in millimetres.
        n=self.n; out=np.zeros((n,n),dtype=F)
        for u,v,size,ratio,phase in self.rng.random((count,5)):
            r=(.18+.82*size*size)*scale*n/(1000*self.period)
            pad=int(math.ceil(2*r+1))
            dx=np.arange(-pad,pad+1)
            a=int(u*n)+dx; b=int(v*n)+dx
            x=(a+.5-u*n)/r;y=(b+.5-v*n)[:,None]/(r*(.45+ratio*.55))
            d=x*x+y*y
            out[np.ix_(b%n,a%n)]+=(.36+.64*phase)*(.23*np.exp(-3.8*(d-1.24)**2)-np.exp(-2.21*d))
        return out

    def zinc(self):
        # Periodic nearest crystallite, irregular growth sectors and ribs.
        n=self.n
        j=44
        pts=self.rng.uniform(.08,.92,(j,j,4)).astype(F)
        out=np.empty((n,n),F)
        x=((np.arange(n,dtype=F)+.5)*j/n)[None,:]
        ix=x.astype('i')
        for start in range(0,n,96):
            y=((np.arange(start,min(n,start+96),dtype=F)+.5)*j/n)[:,None]
            iy=y.astype('i')
            near=np.full((len(y),n),4.,dtype=F)
            second=near.copy(); result=np.zeros_like(near)
            for dy in (-1,0,1):
                for dx in (-1,0,1):
                    p=pts[(iy+dy)%j,(ix+dx)%j]
                    a=x-ix-dx-p[:,:,0]; b=y-iy-dy-p[:,:,1]
                    dist=a*a+b*b
                    second=np.minimum(second,np.maximum(dist,near))
                    hit=dist<near
                    near=np.minimum(near,dist)
                    theta=np.arctan2(b[hit],a[hit])+p[:,:,2][hit]*6.28
                    sector=np.cos(6*theta)
                    ribs=np.sin(67*near[hit]+2.4*sector)
                    result[hit]=(p[:,:,3][hit]-.5)*2+.16*sector+.08*ribs
            out[start:start+len(y)]=result-.25*np.exp(-32*(second-near))
        return unit(out)

    def make(self):
        # Height in millimetres. Colour is a relative linear brightness
        # residual. Cavity is deliberately independent of direct illumination.
        f=self.field; i=self.i
        cloud=unit(.71*f(8,16)+.56*f(32,16)+.38*f(128))
        if i in (0,1):
            # Finish04's film-build bands, fused powder particles and pits,
            # recalibrated at a shorter repeat for 4K service surfaces.
            orange=unit(np.tanh(.87*f(128)+.56*f(256))+.27*f(512))
            bead=unit(.81*f(512)+.41*f(1024)+.17*f(2048))
            grain=f(self.n)
            void=self.pits(210 if i==0 else 114,.61 if i==0 else .33)
            height=(.014*cloud+(.0095*orange+.0045*bead+.00051*grain)*
                    np.clip(1+.082*cloud,.69,1.35)+.029*void)*(1. if i==0 else .459)
            rough=.014*cloud+.009*orange-.011*bead+.005*grain-.032*void
            lum=.010*cloud+.006*orange+.003*bead+.002*grain+.032*void
            cavity=np.maximum(0.,-.006*bead-.002*orange-.09*void-.003)
        elif i==2:
            # Drawing lines run along U, with nested abrasion lengths.
            draw=unit(.75*f(8,1024)+.53*f(32,2048)+.44*f(128,512))
            scratch=np.maximum(0.,f(8,1024)-1.92)
            fine=f(2048)
            height=.004*cloud+.0065*draw-.013*scratch+.0014*fine
            rough=.014*cloud+.038*draw+.008*fine+.063*scratch
            lum=.009*cloud+.034*draw+.008*fine-.058*scratch
            cavity=.023*scratch
        elif i==3:
            crystal=self.zinc()
            skin=f(512)
            height=.021*cloud+.012*crystal+.0041*skin+.002*f(2048)
            rough=.026*cloud+.039*crystal+.013*skin
            lum=.021*cloud+.065*crystal+.009*skin
            cavity=np.maximum(-crystal-1.40,0)*.029
        elif i==4:
            # Annealed rolled sheet with oil-canning and uneven draw marks.
            wave=f(8,4); grain=f(16,1024); grain2=f(64,2048)
            height=.19*wave+.024*cloud+.0068*grain+.0031*grain2+.0017*f(1024)
            rough=.014*wave+.018*cloud+.023*grain+.017*grain2
            lum=.011*wave+.016*cloud+.019*grain+.012*grain2
            cavity=np.maximum(-grain2-1.11,0)*.008
        elif i==5:
            stone=f(256); aggregate=f(512); bubble=self.pits(2300,3.82)
            grain=f(2048)
            height=.17*cloud+.095*stone+.055*aggregate+.023*grain+.38*bubble
            rough=.019*cloud+.022*aggregate+.015*grain-.032*bubble
            lum=.043*cloud-.041*stone+.034*aggregate+.017*grain+.25*bubble
            cavity=np.clip(.025*(-aggregate-.35)-.29*bubble,0,.46)
        elif i==6:
            roll=f(8,32); cord=f(64,4); haze=f(64)
            height=.098*roll+.022*cord+.007*haze+.0015*f(256)
            rough=.007*roll+.0038*cord+.009*haze+.0028*f(512)
            lum=.008*roll+.004*cord+.013*haze
            cavity=np.maximum(haze-1.55,0)*.005
        else:
            tracks=f(256,8); wisp=f(512,16); rain=f(64,4)
            run=np.maximum(0.,tracks+.47*wisp+.38*rain-.97)*np.clip(.36+.23*cloud,0,1)
            dust=unit(.75*cloud+.26*rain+.17*f(512))
            height=.015*dust-.067*run+.008*tracks
            rough=.038*dust-.079*run+.009*wisp
            lum=.035*dust-.085*run+.015*tracks
            cavity=np.minimum(.025*run,.1)
        return height,lum,rough,cavity

def resize(a,n):
    if a.ndim==3 and a.shape[2]>4:
        return np.stack([resize(x,n) for x in np.moveaxis(a,-1,0)],-1)
    return cv2.resize(a,(n,n),interpolation=cv2.INTER_AREA)

def gradients(h,period):
    k=F(len(h)/period*.0005)
    dx=(np.roll(h,1,1)-np.roll(h,-1,1))*k
    dy=(np.roll(h,-1,0)-np.roll(h,1,0))*k
    return dx,dy

def to_web(s,fields):
    height,lum,rough,ao=fields
    n=NWEB
    dx,dy=gradients(resize(height,n),s.period)
    # The represented height band contracts with filtering. Add a fraction
    # of unresolved micro-normal variance to perceptual roughness at each mip.
    base=resize(lum-ao*.79,n)
    r=resize(rough,n)
    data=np.stack([dx,dy,base,r,dx*dx+dy*dy],-1)
    levels=[]
    while n>=1:
        a,b,x,y,z=np.moveaxis(data,-1,0)
        variance=np.maximum(z-a*a-b*b,0)
        rgba=byte(np.stack([128+a*125/s.scale,128+b*125/s.scale,
                            128+x*545,128+(y+variance*.56)*702],-1))
        levels.append(rgba[::-1].tobytes())
        if n==1:break
        n>>=1
        data=resize(data,n)
    return b''.join(levels)

def save_normal(s,height):
    # Thin, nearly flat glass and rolled sheet need more than 8 bits per
    # channel. Avoid discrete normal islands on the authored surface.
    dx,dy=gradients(height,s.period)
    inv=F(32767.5)/np.sqrt(1.+dx*dx+dy*dy)
    bgr=np.empty((s.n,s.n,3),dtype=np.uint16)
    bgr[:,:,0]=np.minimum(65535.,32768.+inv)
    bgr[:,:,1]=32768.+dy*inv
    bgr[:,:,2]=32768.+dx*inv
    ok,png=cv2.imencode('.png',bgr,[cv2.IMWRITE_PNG_COMPRESSION,2])
    if not ok:raise RuntimeError('Normal encoding failed: '+s.name)
    (MAPS/s.name/(s.name+'_Normal.png')).write_bytes(png.tobytes())

def save_maps(s,fields):
    height,lum,rough,ao=fields
    dst=MAPS/s.name
    dst.mkdir(exist_ok=True,parents=True)
    def put(key,plane):
        out=dst/(s.name+'_'+key+'.png')
        Image.fromarray(plane).save(out,compress_level=2)
    rgb=np.empty((s.n,s.n,3),dtype='u1')
    for i,c in enumerate(s.rgb):
        rgb[:,:,i]=byte(c*np.power(np.maximum(.12,1+lum),1/2.2))
    put('BaseColor',rgb)
    rgb[:,:,0]=byte(255*(1-ao));rgb[:,:,1]=byte(255*np.clip(s.rough+rough,.06,.98))
    rgb[:,:,2]=round(s.metal*255)
    put('ORM',rgb)
    del rgb
    save_normal(s,height)

def normals_only():
    # Rebuild the high precision archive without touching a live Resources
    # folder. Verify that every regenerated runtime slice remains identical.
    with TARGET.open('rb') as f:
        assert f.read(16)==struct.pack('<4sIII',b'SFT1',NWEB,NWEB,len(RECIPES))
        for idx in range(len(RECIPES)):
            s=Surface(idx)
            fields=s.make()
            buf=to_web(s,fields)
            assert f.read(len(buf))==buf,s.name
            save_normal(s,fields[0])
            print('Identical SFT1 slice, RGB16 normal:',s.name,flush=True)
            del fields
        assert not f.read(1)

def generate():
    TEMP.mkdir(exist_ok=True,parents=True)
    LIB.mkdir(exist_ok=True,parents=True)
    info=[]; t=time.monotonic()
    temp=TEMP/TARGET.name
    with temp.open('wb') as stream:
        stream.write(struct.pack('<4sIII',b'SFT1',NWEB,NWEB,len(RECIPES)))
        for i,entry in enumerate(RECIPES):
            s=Surface(i)
            fields=s.make()
            buf=to_web(s,fields)
            stream.write(buf)
            save_maps(s,fields)
            info.append(dict(layer=i,name=s.name,side=s.n,repeat_m=s.period,
                srgb=''.join('%02X'%c for c in s.rgb),rough=s.rough,metal=s.metal,
                slopeRange=s.scale,seed=403211+7919*i,
                heightRMS_um=round(1000*float(fields[0].std()),4)))
            del fields
            print(s.name,s.n,len(buf),'elapsed',round(time.monotonic()-t,2),flush=True)
    assert temp.stat().st_size<18*1024*1024
    package=dict(format='SFT1',tile=NWEB,layers=info,bytes=temp.stat().st_size,
                 sha256=hashlib.sha256(temp.read_bytes()).hexdigest())
    (LIB/'Library.json').write_text(json.dumps(package,indent=2)+'\n',encoding='utf8')
    temp.replace(TARGET)
    print('Ready',package['bytes'],'bytes',package['sha256'])

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--normals-only',action='store_true')
    if parser.parse_args().normals_only:normals_only()
    else:generate()
