"""Rebuild the graded basin and climate/exposure map for CarTwinCinema.

Run from Car root. No imagery or external height data. Units are metres.
The three inner grids stay byte-identical to the locked Solstice survey.
"""
from pathlib import Path
import os, struct, time
for k in ('OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS', 'OMP_NUM_THREADS',
          'NUMEXPR_NUM_THREADS'):
    os.environ[k]='1'
import cv2
cv2.setNumThreads(2)
import numpy as np
from PIL import Image

ROOT=next(x for x in Path(__file__).resolve().parents if (x/'engine/CarTwinSolstice').is_dir())
BASE=ROOT/'engine/CarTwinSolstice/Assets/Resources/Works'
PREVIEW=ROOT/'.cache/cinema/land'
OUT=(PREVIEW if PREVIEW in Path(__file__).resolve().parents else ROOT/'engine/CarTwinCinema/Assets')/'Resources/Works'
ART=PREVIEW/'Landscape' if PREVIEW in Path(__file__).resolve().parents else ROOT/'modeling/SolarTower/Cinema/Landscape'
STEP=8.
R=6144

def fade(a,b,x):
    t=np.clip((x-a)/(b-a),0,1)
    return t*t*(3.-2.*t)

def field(x,z,wavelength,k,ratio=1.,axis=None):
    """Band limited, independently oriented geological fields."""
    seed=np.random.default_rng(k).standard_normal((512,512),dtype='f')
    q=1.701*k if axis is None else axis
    s,c=np.float32(np.sin(q)),np.float32(np.cos(q))
    u=(x*c+z*s)*(1./wavelength)
    v=(z*c-x*s)*(ratio/wavelength)
    y=cv2.remap(seed,u.astype('f'),v.astype('f'),cv2.INTER_CUBIC,borderMode=cv2.BORDER_WRAP)
    return np.clip(y,-2.6,2.6)*.64

def blur(x,s):
    return cv2.GaussianBlur(x,(0,0),s)

def formation(x,z):
    # Finite ranges are aligned with a regional fold system, splintered into
    # short tilted blocks. Relief is additive along strike rather than a
    # high-frequency multiplication of every existing summit.
    a=x+field(x,z,1270,184)*148+field(x,z,526,19)*56+field(x,z,152,29)*11
    b=z+field(x,z,980,16)*97+field(x,z,335,18)*33+field(x,z,108,21)*9
    high=np.zeros_like(x)
    low=np.zeros_like(x)
    # East/north, strike, half-length, width on each side, rise, bend.
    for cx,cz,angle,span,face,back,height,skew in [
        (-2390,2680,-11,1970, 690, 890,156, .09),
        (-3420,3410, 18,2360, 610,1360,192,-.11),
        ( -645,4030,-23,3610, 870,1260,219, .10),
        ( 2160,3510,-17,2360,1160,1390,194,-.05),
        ( 4160,3440,-42,3100,1120,1400,256, .16),
        ( 4080,-970, 34,2240, 960, 850, 88,-.19),
        ( 2050,-3380,14,2550, 940, 790,135,-.09),
        (-3160,-4500,19,2580,1030, 980,162, .14),
        (-3420,-1110,25,2550, 960, 880,138, .12),
        (-4240,  255,33,2000, 910,1010,193,-.12),
        (-2780,  715,24,1500, 440, 680, 67, .08),
        ( 2540, 1285,-32,1500,425, 580, 39,-.06),
        ( -380, 2260,-26,1330,466, 470, 26, .08),
        ( 1930,-2045, 6, 930, 360, 425, 25, .17),
    ]:
        c,s=np.float32(np.cos(np.radians(angle))),np.float32(np.sin(np.radians(angle)))
        along=((a-cx)*c+(b-cz)*s)/span
        down=(b-cz)*c-(a-cx)*s+skew*span*np.minimum(1.,along**2)
        u=down/np.where(down<0,face,back)
        taper=fade(1.28,.04,abs(along))
        front=np.maximum(0.,1.-np.abs(u))
        apron=np.maximum(0.,1.-np.abs(u)*.55)
        block=(.76*front**1.18+.32*apron**1.54)*taper*height
        high=np.maximum(high,block)+np.minimum(high,block)*.18
        low+=apron**1.6*height*.11*taper
    # A visible mountain pass and its much wider downstream valley. The
    # notch is off axis, exposing the regional ranges beyond the north front.
    notch=(a-1180.+(b-3130.)*.39)/675.
    high*=1.-.38*fade(1110.,2550.,b)*np.exp(-notch*notch)
    mass=fade(4.,92.,high)
    relief=field(a,b,704,161,1.33,-.19)*.17+field(a,b,338,37)*.083
    # Fractures and tributaries in three nested, partially correlated scales.
    # No individual peak is allowed to modulate the entire local relief.
    ribs=field(a,b,274,76,2.36,-.36)
    valleys=field(a,b,369,179,1.96,1.034)+field(a,b,128,180,1.25,.89)*.24
    foot=fade(1.,43.,high)
    ravine=np.exp(-valleys*valleys*17.)
    knoll=9.*field(a,b,206,225,2.36,1.83)+3.3*field(a,b,108,230,1.83,1.34)
    # Ridged erosion along weak beds. A coherent outcrop can remain rough
    # down to the bottom of its exposure, with smoother talus on either side.
    structure=field(a,b,487,448,1.58,-.26)
    firm=fade(-.49,.42,structure)
    spine=np.minimum(1.22,np.abs(field(a,b,363,904,2.16,1.07)+.34*ribs))
    split=np.minimum(1.32,np.abs(field(a,b,135,719,1.43,.73)+.25*structure))
    spur=np.minimum(1.35,np.abs(field(a,b,77,206,1.56,1.28)))
    fault=(.49-spine)*32.+(.46-split)*15.+(.48-spur)*7.
    base=high*(1.+relief)+low
    base+=(15.*(.51-abs(ribs))-21.*ravine+knoll)*(.59*mass+.41*foot)
    base+=(.5*mass+.5*foot)*(.365+firm*.65)*fault
    base+=field(a,b,800,68)*5.1+field(a,b,313,55)*1.92
    base+=field(x,z,73,458)*(.42+2.91*foot)+field(x,z,27,116)*(.104+1.78*foot)
    return np.maximum(base+5.,.7).astype('f')

def flood(top):
    """Carve subdued branching valleys in two passes at different scales.
    Transport runoff along the gradient and spread the cut under gravity.
    The coarse channels affect the skyline, the fine channels incise flanks.
    """
    h=top.copy()
    drainage=np.zeros_like(h)
    for k,(factor,iters) in enumerate(((.5,31),(1.,24),(1.,15))):
        localH=cv2.resize(h,None,fx=factor,fy=factor,interpolation=cv2.INTER_AREA) if k==0 else h
        e=blur(localH,1.15 if k==0 else .68)
        sz,sx=np.gradient(e)
        slope=np.hypot(sz,sx)
        norm=1./np.maximum(.125/factor,slope)
        fx=(abs(sx)*norm).clip(0,1)
        fz=(abs(sz)*norm).clip(0,1)
        txp=fx*(sx<0)
        txn=fx-txp
        tzp=fz*(sz<0)
        tzn=fz-tzp
        mass=np.ones_like(localH)
        for _ in range(iters):
            m=mass*(1.-fx)+np.roll(mass*txp,1,axis=1)+np.roll(mass*txn,-1,axis=1)
            mass=1.+.973*(m*(1.-fz)+np.roll(m*tzp,1,axis=0)+np.roll(m*tzn,-1,axis=0))
        # A shallow head gives a delta, not a bottomless impact crater.
        local=np.log1p(np.maximum(0.,mass-5.)*.12)*fade(0.,.32,slope*factor)
        if k==0:
            local=cv2.resize(local,h.shape[::-1],interpolation=cv2.INTER_LINEAR)
        drainage+=local/3.
        incision=blur(local,1.56 if k==0 else .78)*(.69+fade(4.,81.,h)*(4.81,3.2,1.89)[k])
        h-=np.minimum(incision,np.maximum(0.,h-1.)*.51)
        # A local transport limit avoids pointed single-cell pillars. Preserve
        # the long fold, including abrupt but spatially persistent fault faces.
        kernel=cv2.getStructuringElement(cv2.MORPH_CROSS,(3,3))
        for _ in range(3):
            h=np.minimum(h,cv2.erode(h,kernel)+STEP*.85)
        h+=.18*(blur(h,1.1)-h)
    return blur(h,.57),drainage

def fans(x,z):
    # Sparse feeder washes and overlapping gravel lenses. Recursive downslope
    # channels split far from the apex and terminate within different fans.
    # No polar/radial field drives either colour or height.
    rng=np.random.default_rng(1081)
    flow=np.zeros_like(x)
    def branch(start,end,width,density,depth):
        vec=end-start
        length=np.linalg.norm(vec)
        if length<68: return
        side=np.array([vec[1],-vec[0]])/length
        n=max(9,int(length/23))
        t=np.linspace(0,1,n)
        walk=np.zeros(n)
        for spacing,amplitude in [(315,.036),(139,.019),(47,.0064)]:
            m=max(4,int(length/spacing))
            walk+=amplitude*np.interp(t,np.linspace(0,1,m),rng.standard_normal(m))
        curve=start+vec*t[:,None]+side*(length*walk*np.sqrt(t*(1.-t)))[:,None]
        px=np.rint((curve+R)/STEP).astype(np.int32)
        power=np.interp(t,np.linspace(0,1,5),rng.uniform(.35,1.24,5))
        for j in range(1,n):
            f=t[j]
            weight=density*(1.-f**2)*power[j]
            diameter=max(1,int(width*(.45+.94*f)/STEP))
            cv2.line(flow,tuple(px[j-1]),tuple(px[j]),float(weight),diameter)
        if depth:
            for j in rng.choice(np.arange(1,n//2+2),2,replace=False):
                finish=curve[j]+vec*rng.uniform(.33,.72)+side*length*rng.uniform(-.24,.24)
                branch(curve[j],finish,width*.68,density*.74,depth-1)
    for ox,oz,ex,ez,w in [
        (-2120,1770,-270,685,38),(-1400,2640,520,395,52),
        (590,2460,991,517,35),(2490,2100,771,-125,60),
        (2630,675,435,530,37),(3370,-490,320,-580,49),
        (1710,-1780,-330,-1140,57),(-2900,-1070,-150,-460,56),
        (-2430,131,-847,-121,26),(-2100,820,-553,314,44),
        (190,-2900,-880,-1140,42)]:
        branch(np.array([ox,oz]),np.array([ex,ez]),w,rng.uniform(.63,1.03),3)
    # One common warp follows both grains and geometry. Divided by STEP to
    # express the distortion field in terrain samples instead of metres.
    u=(x+R+field(x,z,151,108)*14.+field(x,z,53,122)*5.4)/STEP
    v=(z+R+field(x,z,168,352)*16.+field(x,z,50,224)*4.4)/STEP
    cut=cv2.remap(blur(flow,1.11),u,v,cv2.INTER_LINEAR)
    silt=blur(cut,5.7)*.77+blur(cut,15.2)*.54
    return silt,cut

def grids():
    u=np.arange(-R,R+STEP,STEP,dtype='f')
    x,z=np.meshgrid(u,u)
    top=formation(x,z)
    h,flow=flood(top)
    silt,cut=fans(x,z)
    r=np.hypot(x,z)
    distance=np.maximum(abs(x),abs(z))
    # The inland survey ends at the 1,024 m square. Buffer it with inclined
    # drainage benches rather than a visible hill following the mirror ring.
    bench=field(x,z,871,121,1.36,-.3)*100+field(x,z,332,381)*42
    domain=fade(1024.,1270.+bench.clip(-140.,240.),distance)
    # Keep the access road flat with an uninterrupted shoulder corridor.
    passage=fade(53.,200.,abs(x)+np.maximum(z,0.))
    h-=cut*(1.21+np.minimum(h,53.)*.043)
    h+=silt*.92
    # Restore shoulder mass above the alluvial floor without reinstating
    # isolated pillars. The top percentile is measured on visible ring grids.
    h*=1.+.175*fade(12.,118.,h)
    h*=domain*passage*fade(5940.,5040.,r)
    h=np.maximum(h,-1.25)
    # Structured colour index. Older dark gravel is cut by pale material
    # from the fans and interleaving younger drainage basins.
    wash=fade(.18,1.77,flow)
    iron=field(x,z,701,80,1.3,-.54)*.067+field(x,z,173,150)*.056
    iron+=field(x,z,63,233)*.037+field(x,z,27,209)*.026
    iron+=.34*silt+.138*wash+.268*cut
    rock=fade(13.,91.,h)
    iron-=rock*(.095+wash*.21)
    grade=fade(490.,1600.,r+bench)
    iron=iron*(.67+.33*grade)+.382-.035*grade
    # Keep weathering at 8 m per sample inside the 16 and 32 m grids.
    # XY encode slope, B carries signed changes in albedo/mineralogy, A
    # is residual openness plus the western low-sun ridge visibility.
    sh=blur(h,.60)
    sz,sx=np.gradient(sh)
    xdd=blur(h,2.8)-h
    occ=np.minimum(1.,np.maximum(xdd,0.)*.033)
    # Horizon towards the fixed gold preset. The shader fades this component
    # away on a rotated sun and never injects it in the daylight preset.
    py,px=np.indices(h.shape,dtype='f')
    cover=np.zeros_like(h)
    for ds in (1,2,3,4,5,7,9,12,16,21,28,36,46,58,74,91,112):
        dh=cv2.remap(h,px-ds,py-ds*.20618557,cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)
        cover=np.maximum(cover,fade(-.051,.085,(dh-h)/(ds*STEP)-.433))
    rgb=np.stack([.5-sx*(.36/STEP),.5-sz*(.36/STEP),
                  iron,.99-.37*occ-.62*cover],axis=2)
    rgb=np.clip(rgb[256:1280,256:1280],0.,1.)
    macro=np.rint(255*rgb).astype('u1')
    print('Macro mean/std',macro.mean((0,1)),macro.std((0,1)),flush=True)
    return h.astype('<f4'),macro

def bake():
    OUT.mkdir(parents=True,exist_ok=True)
    ART.mkdir(parents=True,exist_ok=True)
    h,macro=grids()
    from cinema_land_drainage import survey
    macro=survey(h,macro)
    src=BASE/'Land34Height.bytes'
    # Original X/Z and vertex values around all mirrors, including the trial mirror.
    with src.open('rb') as stream:
        sig,count,n=struct.unpack('<III',stream.read(12))
        assert sig==0x34334c53 and count==25594 and n==5
        for _ in range(3):
            x,z,step,side=struct.unpack('<fffI',stream.read(16))
            stream.seek((side+1)**2*4,1)
        p=stream.tell()
        assert (x,z,step,side)==(-1024,-1024,8,256)
        stream.seek(0)
        prefix=stream.read(p)
    close=h[384:1153:2,384:1153:2].copy()
    far=h[::4,::4].copy()
    # Edge shared with the next coarser grid. The odd vertices are exactly
    # collinear and the first derivative is reconstructed from the macro map.
    for a in (close,close.T):
        for j in (0,-1):
            a[j,1::2]=(a[j,0:-2:2]+a[j,2::2])*.5
    assert np.max(np.abs(close[128:257,128:257]))==0
    assert np.isfinite(close).all() and np.isfinite(far).all()
    for part in (far,far.T):
        assert np.max(abs(part[[0,-1]]))==0
    for a,b in ((close,far),(close.T,far.T)):
        assert np.array_equal(a[0,::2],b[96,96:289]) and np.array_equal(a[-1,::2],b[288,96:289])
    with (OUT/'Land34Height.bytes').open('wb') as s:
        s.write(prefix)
        for m,pitch,half in [(close,16,-3072),(far,32,-6144)]:
            s.write(struct.pack('<fffI',half,half,pitch,m.shape[0]-1))
            s.write(m.tobytes())
            print('Range',half,'to',-half,'height',m.min(),m.max(),'nonzero',np.count_nonzero(m))
    # Same sampler, both layers in linear raw byte order. PNG loader formerly
    # supplied Unity's bottom-up order for the repeatable clasts.
    chip=np.asarray(Image.open(BASE/'Land34Chip.bytes'))
    assert chip.shape==(1024,1024,4) and chip.dtype==np.uint8
    (OUT/'Land34Chip.bytes').write_bytes(chip[::-1].tobytes()+macro.tobytes())
    Image.fromarray(macro[::-1]).save(ART/'CinemaTerrain_Macro.png')
    Image.fromarray(np.rint((h[::-1].clip(0,639.99)*100)).astype('uint16')).save(ART/'CinemaTerrain_Relief_cm.png')
    print('PASS grading, seams, finite, survey prefix',len(prefix),flush=True)

if __name__=='__main__':
    t=time.perf_counter()
    bake()
    print('seconds',round(time.perf_counter()-t,2))
