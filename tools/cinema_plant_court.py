"""Generate coverage for the optional plant paving layer in project metres.
The only exported bitmap is an original packed material mask. There is no
screenshot, artwork, operating data or third-party photographic texture.
"""
import os
for key in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS','NUMEXPR_NUM_THREADS'):
    os.environ[key]='2'
import cv2,numpy as np
cv2.setNumThreads(2)
from pathlib import Path
from math import sin,cos,tau,pi
from hashlib import sha256
import json
from cinema_plant import OUT,LIB,BENTS
AA=3
N=1536
# West, south, east, north, pixels per metre, left and bottom pixels.
REG={'island':(-69.,38.,69.,107.,10.,4,4),
     'base':(-99.,-74.,-43.,16.,9.,4,715),
     'tower':(-31.,-30.,31.,38.,9.,518,715),
     'yard':(57.,-67.,113.,17.,7.9,1086,715)}
def region(label):
    global density,west,south,x0,y0,bounds
    west,south,east,north,density,x0,y0=REG[label]
    bounds=(x0,y0,round(x0+(east-west)*density),round(y0+(north-south)*density))
    assert max(bounds)<=N-3
def xy(x,y):
    return round(AA*(x0+(x-west)*density)),round(AA*(y0+(y-south)*density))
def pt(x):return max(1,round(AA*density*x))
def fill(id,points,alpha=1.):
    pts=np.array([xy(x,y) for x,y in points],np.int32)
    assert pts[:,0].min()>=AA*bounds[0] and pts[:,0].max()<=AA*bounds[2],(id,points,bounds)
    assert pts[:,1].min()>=AA*bounds[1] and pts[:,1].max()<=AA*bounds[3],(id,points,bounds)
    cv2.fillPoly(m[id],[pts],round(alpha*255),lineType=cv2.LINE_AA)
def box(id,x,y,w,d,alpha=1.):
    fill(id,[(x+a*w*.5,y+b*d*.5) for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]],alpha)
def stroke(id,pts,width=.125,a=1.):
    for p,q in zip(pts,pts[1:]):
        cv2.line(m[id],xy(*p),xy(*q),round(a*255),pt(width),cv2.LINE_AA)
def dash(id,p,q,width=.126,l=1.44,gap=.86,a=1.):
    p=np.array(p);d=np.subtract(q,p);dist=np.linalg.norm(d);d=d/dist
    for t in np.arange(0,dist,l+gap):stroke(id,[p+d*t,p+d*min(t+l,dist)],width,a)
def frame(id,x,y,w,d,width=.144,a=.88):
    pts=[(x+u*w*.5,y+v*d*.5) for u,v in [(-1,-1),(1,-1),(1,1),(-1,1),(-1,-1)]]
    stroke(id,pts,width,a)
def circ(id,x,y,r,width,alpha):
    cv2.circle(m[id],xy(x,y),pt(r),round(255*alpha),pt(width),cv2.LINE_AA)
def contact(x,y,w,d,level=.56):
    box('shade',x,y,w+.23,d+.21,.37*level)
    box('shade',x,y,w+.09,d+.09,level)
def hazard(x,y,w,d,k='amber',step=.88):
    frame(k,x,y,w,d,.116,.81)
    for a in np.arange(-w*.5+.12,w*.5-d,step):
        stroke(k,[(x+a,y-d*.5),(x+a+d,y+d*.5)],.183,.74)
def bars(x,y,w,d,n):
    for j in range(n):box('bone',x,y+(j-(n-1)*.5)*d,w,.348,.86)
def arrow(x,y,degrees):
    theta=degrees*pi/180
    p=[(x+cos(theta)*v-sin(theta)*u,y+sin(theta)*v+cos(theta)*u)
       for u,v in [(-.122,-1.476),(.122,-1.476),(.122,.196),(.676,.044),(0.,1.48),(-.676,.044),(-.122,.196)]]
    fill('bone',p,.82)
def forecourt():
    region('base')
    # Exposed-aggregate walk and vestibule, including drainage access to
    # the office at x=-63.1. The near-road approach to the garage is clear.
    for x,y,w,d in ((-61,-51,19,12),(-82,-12,24,10),(-53,4,13,14)):
        box('shade',x,y,w+1.819,d+1.91,.16)
        frame('shade',x,y,w+1.876,d+1.98,.089,.49)
        contact(x,y,w+.165,d+.211,.71)
    box('shade',-61.,-58.68,19.66,3.382,.154)
    box('tone',-61.,-58.68,19.66,3.382,.14)
    for j in range(25):
        x=-70.464+.788*j
        stroke('shade',[(x,-57.009),(x,-59.99)],.047,.398)
    for j in range(4):
        y=-57.263-.793*j
        stroke('shade',[(-70.551,y),(-51.406,y)],.044,.38)
    for x in (-65.988,-60.212):contact(x,-58.878,.349,.333)
    # Disabled-access landing and an amber hatch protecting the ramp toe.
    box('tone',-63.106,-64.26,3.602,7.78,.88)
    for x in (-64.84,-61.33):box('bone',x,-64.16,.129,7.664,.87)
    bars(-63.122,-61.757,2.998,.568,4)
    hazard(-57.335,-60.915,7.246,1.003)
    hazard(-68.46,-60.915,3.296,1.003)
    for x in (-72.617,-50.393):
        box('tone',x,-50.891,1.831,16.321,.694)
        for s in (-1,1):box('bone',x+.811*s,-50.891,.108,16.31,.808)
        if x> -60.:box('shade',x,-55.223,1.602,.861,.18)
    # The narrow plinth and drain recesses catch fine pale grit. Their
    # soft ambient contact remains in the atlas at medium distance.
    for x in (-71.054,-50.943):
        for y in (-56.541,-45.491):
            contact(x,y,.58,.429,.812)
    for d,w,a in ((.461,.222,.223),(.281,.174,.418),(.143,.112,.737)):
        for z in (-51.-6.-d,-51.+6.+d):
            box('shade',-61.,z,19.3,w,a)
        for x in (-61.-9.5-d,-61.+9.5+d):
            box('shade',x,-51.,w,12.26,a)
    for x in (-67.,-66.,-60.,-59.):contact(x,-59.7,.445,.445,.675)
    contact(-63.21,-58.,5.199,2.116)
    contact(-74.42,-55.49,1.175,.664,.63)
    contact(-92.19,-18.04,1.175,.664,.63)
    stroke('tone',[(-72.62,-42.91),(-50.392,-42.91)],1.801,.64)
    for z in (-43.703,-42.109):stroke('bone',[(-72.49,z),(-50.45,z)],.112,.78)
    box('tone',-42.0-6.5,-62.37,4.81,2.2,.32)
    # Service van dock. Retain the open middle bay and normal markings.
    for x in (-85.2,-79.35,-73.5):
        for s in (-1,1):box('amber',x+s*2.207,-21.252,.125,4.5,.93)
        if x!=-79.35:
            hazard(x,-23.024,4.498,.916)
            arrow(x,-20.83,90)
    bars(-90.86,-20.149,2.722,.637,4)
    for x in (-94.727,-69.277):box('tone',x,-12.,1.32,11.59,.493)
    stroke('bone',[(-94.118,-4.65),(-69.65,-4.65)],.128,.81)
    for x in (-58.,-55.5):contact(x,-4.84,.451,.451)
    hazard(-56.69,-6.6,4.075,1.021)
    for x in (-51.985,-49.328):box('amber',x,-10.464,.188,8.954,.91)
    arrow(-50.715,-11.62,90)
    box('tone',-46.199,4.27,1.541,13.736,.48)
    for x,y,w in ((-53,-5.7,12.),(-61,-60.1,18.),(-82,-18.7,24.)):contact(x,y,w,.423)
def tread_wear(center,a):
    """Use the unused alpha under the four inspection decks, not the AO pass.
    The scuffs lie along the existing 18.1 m ring at outer feet only.
    The shader leaves the marking visible and the active access lane intact.
    """
    side=-1 if a< -pi*.5 else 1
    for u0,v0,ru,rv,k in ((-1.094,.341,.562,.497,.613),
                         ( 1.094,.341,.562,.497,.613),
                         (side*3.18,.501,.868,.621,.816)):
        x=center+sin(a)*u0+cos(a)*(17.464+v0)
        z=71.5-cos(a)*u0+sin(a)*(17.464+v0)
        i,j=xy(x-1.125,z-1.125)
        h,l=xy(x+1.125,z+1.125)
        zz,xx=np.ogrid[j:l,i:h]
        dx=((xx+.5)/AA-x0)/density+west-x
        dz=((zz+.5)/AA-y0)/density+south-z
        rr=np.hypot(dx+x-center,dz+z-71.5)
        tangent=sin(a)*dx-cos(a)*dz
        radial=cos(a)*dx+sin(a)*dz
        edge=np.clip((.304-abs(rr-18.1))/.125,0.,1.)
        radius=(tangent/ru)**2+(radial/rv)**2
        grain=.053*np.sin(19.52*tangent+5.28*radial+a)+.052*np.cos(16.57*radial-11.01*tangent)
        fade=np.clip((1.-radius)*1.284+grain,0.,1.)*edge
        alpha=np.rint(255*k*fade*fade*(3.-2.*fade)*(.962+grain)).astype('u1')
        field=m['tone'][j:l,i:h]
        assert not np.any((field>0)&(alpha>0)) and x<14 and 51<z<67
        np.maximum(field,alpha,out=field)
def generating():
    region('island')
    # A consistent route between the circulation skids, turbine wing and
    # inspection clear zones, with worn transverse hatches at loading bays.
    fill('shade',[(-65,50.),(-62.,47.),(61.,47.),(65.,51.),(65.,91.),(55.,96.),
                  (38.,104.),(-60.,100.),(-65.,94.)],.125)
    for x in (-43.5,-6.):
        for r,w,k in ((16.74,.43,.504),(17.53,.089,.41),(18.62,.176,.34)):
            circ('shade',x,71.5,r,w,k)
        for t in np.linspace(pi+.3,2*pi-.31,13):
            stroke('amber',[(x+18.52*cos(t),71.5+18.52*sin(t)),(x+19.17*cos(t),71.5+19.17*sin(t))],.17,.82)
    for x in (-43.5,-6.):contact(x,54.011,2.174,.826,.64)
    for x,a in ((-43.5,-2.17),(-43.5,-1.092),(-6.,-.956),(-6.,-2.061)):
        tread_wear(x,a)
        def pad(u,v,w,h,k):
            points=[(x+sin(a)*(u+j*w*.5)+cos(a)*(17.464+v+i*h*.5),
                       -cos(a)*(u+j*w*.5)+sin(a)*(17.464+v+i*h*.5)+71.5)
                        for i,j in [(-1,-1),(-1,1),(1,1),(1,-1)]]
            fill('shade',points,k)
        pad(0,0,2.83,1.43,.34)
        for j in (-1,1):
            for i in (-1,1):pad(1.094*j,.338*i,.534,.491,.69)
            pad((-1 if a< -pi*.5 else 1)*3.18,j*.501,.751,.502,.65)
    # Physical support centres measured from the three packed island LODs.
    # Keep the existing tank and seven low pipe supports at their nominal
    # strength. A separate grounding pass can subtract only the missing AO.
    for i in range(6):contact(-24.83,56.078+6.407*i,3.711,1.123,.434)
    for s in (-1,1):
        for i in range(11):contact(-48.4+6.39*i,92.03+s*1.866,1.103,1.121,.417)
        for i in range(6):contact(15.51+s*1.866,85.94-i*5.74,1.103,1.121,.417)
    for x,a in ((-43.5,-2.68),(-6.,-.46)):
        q=[(x+cos(a)*(16.69+i*.8)-sin(a)*j*.91,
            71.5+sin(a)*(16.69+i*.8)+cos(a)*j*.91) for i,j in [(-1,-1),(-1,1),(1,1),(1,-1)]]
        fill('shade',q,.562)
    for x,y,w,d in ((41.5,83.,40.161,35.671),(46.57,60.53,29.092,10.871),
                    (22.16,56.484,16.941,12.4),(30.813,54.142,2.915,7.994)):
        contact(x,y,w,d)
    for x in (-23.23,-18.672,-13.688,-5.21,.27,5.672,10.12):contact(x,51.35,.993,3.823)
    for x,z in ((-10.704,52.462),(-7.86,50.199)):contact(x,z,2.504,2.105)
    for x in (.03,3.81):
        for y in BENTS:
            if y>39.:contact(x,y,1.013,1.043)
    for z in (42.43,46.291):dash('bone',(-58.8,z),(31.7,z),.113,1.603,.783,.66)
    # Leave a full paint margin at both corners of the 7.5 m access road.
    for x in (-58.,-46.5,-14.,25.,46.5,58.):
        arrow(x,41.,0)
    for x0,x1 in ((-60.,-28.),(-22.,-2.),(6.,31.2)):
        box('tone',.5*(x0+x1),46.318,x1-x0,2.05,.71)
        for z in (45.402,47.233):box('bone',.5*(x0+x1),z,x1-x0,.118,.82)
    for x in (36.58,42.69,48.77,55.41):
        for s in (-1,1):box('amber',x+s*2.258,50.34,.156,7.605,.91)
        hazard(x,47.142,4.58,1.151,step=1.096)
        arrow(x,51.285,90)
    hazard(22.821,48.462,20.95,.86)
    hazard(-11.463,48.295,18.559,.896)
    for x in (15.23,23.89):contact(x,49.236,1.993,.751)
    # External aisle on the east turbine facade, offset under the louvres.
    box('tone',63.396,72.61,2.023,34.432,.619)
    for x in (62.47,64.32):stroke('bone',[(x,55.426),(x,89.79)],.123,.8)
    for y in (57.85,70.06,82.14,88.54):
        box('shade',63.48,y,2.118,.136,.78)
def tower():
    region('tower')
    for r,w,k in ((14.283,.516,.58),(15.286,.129,.36),(22.819,.16,.44),(24.722,.17,.29)):
        circ('shade',0.,0.,r,w,k)
    for angle in np.linspace(0.,tau,41)[:-1]:
        x,y=cos(angle),sin(angle)
        if abs(x)> .23:stroke('amber',[(22.97*x,22.97*y),(23.42*x,23.42*y)],.157,.82)
    contact(0.,-12.41,31.459,9.423)
    for s in (-1,1):
        hazard(s*10.476,-18.742,9.43,1.033)
        box('amber',s*3.95,-20.648,.143,6.975,.86)
        contact(s*16.35,-10.26,1.594,2.144)
    bars(0.,-25.624,5.484,.632,4)
    for x in (.03,3.81):
        for y in BENTS:
            if y<37.:
                contact(x,y,1.187,1.147)
                frame('amber',x,y,1.694,1.588,.119,.87)
    for x in (-1.02,4.89):dash('bone',(x,14.92),(x,28.9),.125,1.112,.723,.75)
def feeders():
    region('yard')
    for x in (66.406,105.553):
        box('tone',x,-22.,1.02,75.65,.68)
        for t in (-.494,.494):box('bone',x+t,-22.,.116,75.7,.7)
    for x in (80.66,91.39):
        contact(x,-61.,.54,.548)
        hazard(x,-61.791,3.31,1.21)
    for x in (82.535,89.465):box('amber',x,-63.121,.17,5.364,.919)
    arrow(87.79,-63.49,90)
    arrow(84.15,-63.49,-90)
    for y in (-43.,.5):
        for x in (66.,106.):contact(x,y+1.42,.73,.777)
    for y in (9.49,-51.09):dash('bone',(65.214,y),(63.10,y),.137,.496,.29,.81)
def finish_stamp(out):
    """Use a reserved 192 by 192 guard tile inside the existing linear sheet.
    RG are slopes, B is a broad mottled tint, A is linked micro-roughness.
    """
    rng=np.random.default_rng(85257)
    def blur(q,w):
        a=cv2.GaussianBlur(np.tile(q,(3,3)),(0,0),w)
        a=a[128:256,128:256]
        return (a-a.mean())/max(1e-7,a.std())
    raw=rng.standard_normal((128,128),dtype='f4')
    medium=blur(raw,1.53)
    broad=blur(raw,6.21)
    bump=.57*blur(raw,.613)+.25*medium+.18*broad
    slope=[np.roll(bump,-1,c)-np.roll(bump,1,c) for c in (1,0)]
    late=rng.standard_normal((128,128),dtype='f4')
    z=np.stack((.5-slope[0]*.162,.5-slope[1]*.162,.5+.13*broad+.087*medium,.5+.128*raw+.095*late),axis=-1)
    master=np.rint(255*z).clip(0.,255.).astype('u1')
    assert 768-32>REG['base'][5]+(REG['base'][2]-REG['base'][0])*REG['base'][4]+16
    assert 1376-32>REG['tower'][6]+(REG['tower'][3]-REG['tower'][1])*REG['tower'][4]+16
    assert (out[1344:1536,736:928]==0).all()
    out[1344:1536,736:928]=np.pad(master,((32,32),(32,32),(0,0)),mode='wrap')
    return master

def generate():
    global m
    m={k:np.zeros((N*AA,N*AA),np.uint8) for k in ('shade','bone','amber','tone')}
    forecourt();generating();tower();feeders()
    out=np.dstack([cv2.resize(m[k],(N,N),interpolation=cv2.INTER_AREA) for k in m])
    out[:,:,0]=cv2.GaussianBlur(out[:,:,0],(5,5),.655)
    stamp=finish_stamp(out)
    # Source row zero is south. PNG top row is north. Unity's LoadImage
    # restores lower-left coordinates without a second vertical inversion.
    pixels=out[::-1,:,[2,1,0,3]].copy()
    ok,binary=cv2.imencode('.png',pixels,[cv2.IMWRITE_PNG_COMPRESSION,8])
    assert ok
    OUT.mkdir(exist_ok=True,parents=True)
    LIB.mkdir(exist_ok=True,parents=True)
    (LIB/'Textures').mkdir(exist_ok=True)
    (LIB/'Textures/PlantCourt.png').write_bytes(binary)
    cv2.imwrite(str(LIB/'Textures/PlantGrain.png'),stamp[::-1,:,[2,1,0,3]].copy())
    (OUT/'CinemaPlantCourt.bytes').write_bytes(binary)
    (LIB/'coverage.json').write_text(json.dumps(dict(size=N,masks=list(m),regions=REG,
        tankWearAlpha=dict(east=[-65,14],north=[50,67],radius=18.1,units='m'),
        grain=dict(origin=[768,1376],size=128,pad=32)),indent=1)+'\n')
    assert np.array_equal(cv2.imdecode(binary,cv2.IMREAD_UNCHANGED),pixels)
    print('Linear coverage',out.shape,len(binary),sha256(binary).hexdigest(),np.count_nonzero(out,axis=(0,1)))
if __name__=='__main__':generate()
