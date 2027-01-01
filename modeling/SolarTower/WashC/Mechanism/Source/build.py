"""WCM1. Authored metres and the same local XYZ as the original PV10_Tilt."""
from pathlib import Path
import hashlib, math, struct, json, shutil, sys
import numpy as np
from PIL import Image
from math import pi, sin,cos
HERE=Path(__file__).resolve()
BASE=HERE.parents[1]; ROOT=HERE.parents[5]
OUT=ROOT/'engine/CarTwinWashC/Assets/Resources/WashC/Mechanism'
PBR=BASE/'PBR'
A=np.array
x,y,z=np.eye(3)
def unit(a):return a/np.linalg.norm(a)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
# color, perceptual roughness, metallic, grain amplitude
swatches=[
 ('Storm',(41,64,81),.38,.11,2.3),('Aqua',(7,157,165),.31,.06,2.2),
 ('Ice',(226,233,231),.34,.02,1.7),('Satin',(177,188,194),.37,.92,3.8),
 ('Piston',(202,215,221),.21,.97,2.7),('Rubber',(27,32,38),.61,0,2.1),
 ('Caution',(255,170,36),.39,0,1.3),('Bronze',(198,138,63),.35,.92,3.2),
 ('Pin',(100,122,134),.34,.93,3.6),('Cable',(36,46,53),.51,.02,2.3),
 ('Red',(188,60,39),.42,0,2.3),('Ceramic',(75,200,193),.35,0,3.3),
 ('Shield',(19,52,70),.39,.06,1.6),('Clevis',(125,151,164),.42,.8,2.6),
 ('Grip',(50,59,63),.60,.04,2.8),('Anodized',(67,115,128),.37,.72,2.6)]
def maps():
    n=256
    rgb=np.empty((n*4,n*4,3),np.uint8);nor=np.empty_like(rgb);orm=np.empty_like(rgb)
    rng=np.random.default_rng(260173)
    X,Y=np.meshgrid(np.arange(n),np.arange(n))
    for i,(label,col,r,m,a) in enumerate(swatches):
        noise=rng.normal(size=X.shape)
        if m>.5:noise=noise*.40+rng.normal(size=(n,1))*.92
        elif i in (9,14):noise=noise*.38+np.sin((X-Y)*.91)*np.cos((X+Y)*.87)
        else: noise=noise*.68+np.roll(noise,1,axis=0)*.32+np.roll(noise,1,axis=1)*.32
        t=np.s_[(3-i//4)*n:(4-i//4)*n,i%4*n:(i%4+1)*n]
        rgb[t]=np.clip(noise[...,None]*a+A(col),0,255)
        dy,dx=np.gradient(noise);bump=np.stack([-dx,dy,np.full_like(X,15 if i in (9,14) else 31)],-1)
        nor[t]=np.round((bump/np.linalg.norm(bump,axis=2)[...,None]+1)*127.5)
        orm[t]=np.round(np.stack([np.ones_like(X),np.clip(r+noise*.019,.14,.84),np.full_like(noise,m)],axis=-1)*255)
    surf=orm[:,:,[2,0,1,1]].copy();surf[:,:,3]=255-orm[:,:,1]
    for key,buf in [('BaseColor',rgb),('Normal',nor),('ORM',orm),('Surface',surf)]:
        Image.fromarray(buf).save(PBR/(key+'.png'),compress_level=3)
        if key!='ORM':shutil.copyfile(PBR/(key+'.png'),OUT/('Guide'+('Color' if key=='BaseColor' else key)+'.bytes'))
    (PBR/'Atlas.json').write_text(json.dumps({'layout':'4x4 left to right, bottom to top','rgb':'sRGB','normal':'tangent space +Y','orm':'linear AO/roughness/metallic','surface':'linear metallic/AO/roughness/1-roughness','tiles':swatches},indent=2),encoding='utf8')

class Group:
    def __init__(self,name):self.name=name;self.v=[];self.t=[]
    def face(self,ps,k,norm=None):
        ps=A(ps); e=ps[1]-ps[0]; g=ps[-1]-ps[0]
        norm=np.cross(e,g) if norm is None else A(norm)
        normal=unit(norm) if norm.ndim==1 else norm
        p=len(self.v)
        u=unit(e);w=unit(np.cross(unit(np.cross(e,g)),u))
        uv=np.stack([ps@u,ps@w],-1);uv-=uv.min(0);uv/=np.maximum(uv.max(0),.0000001)
        uv=(uv*.83+.085+A([k%4,k//4]))*.25
        for i,a in enumerate(ps):self.v.append((*a,*(normal if normal.ndim==1 else normal[i]),*uv[i]))
        self.t.extend([(p,p+j,p+j+1) for j in range(1,len(ps)-1)])
    def box(self,c,size,k,b=.0):
        c=A(c);sx,sy,sz=A(size)/2
        b=min(b,sx*.6,sy*.6)
        pp=[(-sx+b,-sy),(sx-b,-sy),(sx,-sy+b),(sx,sy-b),(sx-b,sy),(-sx+b,sy),(-sx,sy-b),(-sx,-sy+b)] if b else [(-sx,-sy),(sx,-sy),(sx,sy),(-sx,sy)]
        a=A([c+[s,t,-sz] for s,t in pp]);d=a+2*sz*z
        self.face(a[::-1],k);self.face(d,k)
        for i in range(len(a)):self.face([a[i-1],a[i],d[i],d[i-1]],k)
    def pin(self,a,d,r,k,s=12,inner=0):
        a=A(a);d=A(d);v=unit(d-a)
        u=unit(np.cross(v,x if abs(v[0])<.8 else z));w=np.cross(v,u)
        q=A([cos(2*pi*j/s)*u+sin(2*pi*j/s)*w for j in range(s)])
        l=q*r+a;h=q*r+d
        if not inner:self.face(l[::-1],k);self.face(h,k)
        for i in range(s):
            normals=None if s<=6 else [q[i-1],q[i],q[i],q[i-1]]
            self.face([l[i-1],l[i],h[i],h[i-1]],k,normals)
            if inner:
                p=a+inner*q[i-1];b=a+inner*q[i]
                c=d+inner*q[i-1];e=d+inner*q[i]
                self.face([p,c,e,b],k,None if s<=6 else [-q[i-1],-q[i-1],-q[i],-q[i]])
                self.face([l[i],l[i-1],p,b],k);self.face([h[i-1],h[i],e,c],k)
    def tube(self,pts,r,k,n=9):
        for a,b in zip(pts,pts[1:]):self.pin(a,b,r,k,n)
    def disc(self,c,axis,length,r,k,s=12,inside=0):
        self.pin(c-axis*length*.5,c+axis*length*.5,r,k,s,inside)
    def bolt(self,c,v,r=.009):
        self.disc(c+v*.001,v,.002,r*1.28,8,12)
        self.disc(c+v*.005,v,.006,r,4,6)
    def dump(self,f):
        f.write(struct.pack('<iii',len(self.name),len(self.v),len(self.t)))
        f.write(self.name.encode());f.write(A(self.v,'<f4').tobytes());f.write(A(self.t,'<i4').tobytes())
def make():
    groups=[]
    def grp(name): groups.append(Group(name));return groups[-1]
    # Original jaws remain on the wrist. Feed above the moving carriage.
    b=grp('Saddle')
    b.box([.140,.753,.045],[.035,.181,.054],0,.005)
    b.box([.142,.679,.044],[.042,.046,.052],8,.003)
    b.box([.143,.847,.299],[.055,.062,.544],2,.007)
    b.box([.143,1.028,.527],[.055,.346,.084],0,.008)
    b.box([-.239,1.225,.527],[.822,.070,.095],2,.008)
    b.box([-.239,1.263,.527],[.671,.008,.055],1,.001)
    b.box([-.658,1.111,.527],[.028,.207,.085],0,.006)
    for a in (.117,-.614):b.bolt(A([a,1.26,.527]),y,.012)
    for h in (.684,.85,1.058,1.216):b.bolt(A([.162 if h<.84 else .171,h,.036 if h<.84 else .527]),x)
    b.tube([(.136,.693,.009),(.149,.823,.009),(.196,.877,.189),(.196,.853,.451),(.196,1.234,.461),(.136,1.272,.46),(-.648,1.27,.46),(-.68,1.19,.46),(-.68,.963,.46)],.012,9)
    for i in range(5):
        b=grp('Stage'+str(i));cx=-.642+.066*i
        # Alternating guides, stainless raceway strip, capture land and end wipers.
        b.box([cx,.933,0],[.050,.138,1.782],0 if i==0 else (13 if i%2 else 3),.006)
        for s in (-1,1):
            b.box([cx,.933+s*.070,0],[.061,.012,1.79],0,.003)
            b.box([cx,.933+s*.077,0],[.037,.003,1.703],1 if i==0 else 8,.0008)
            if i<4:
                b.box([cx+.029,.933+s*.034,0],[.008,.018,1.754],4,.002)
                b.box([cx+.037,.933+s*.034,0],[.008,.024,1.774],12,.001)
            for h in (-.865,.865):b.bolt(A([cx,.933+s*.076,h]),y*s,.006)
            b.box([cx,.933,s*.898],[.057,.139,.014],6 if i in (0,4) else 5,.005)
        if i==0:
            b.box([cx-.029,.933,0],[.008,.111,1.727],2,.002)
            b.box([cx-.034,.945,0],[.003,.045,1.671],1)
            for j in range(15):b.box([cx-.036,.90,-.663+.094*j],[.002,.013 if j%5 else .024,.006],8)
            for zz in (-.825,.825,.46):b.bolt(A([cx-.034,.933,zz]),-x)
        # Each flexible path spans two adjacent stages.
        if i<4:
            b.box([cx+.014,1.034,-.49],[.032,.058,.036],8,.004)
            b.disc(A([cx+.033,1.058,-.494]),z,.049,.014,7,8)
        if i>0:
            b.box([cx,1.087,-.513],[.023,.156,.025],0,.004)
            b.box([cx-.016,1.162,-.514],[.028,.018,.016],8,.002)
            b.disc(A([cx-.033,1.162,-.495]),z,.039,.015,7,8)
        if i>0 and i<4:
            b.tube([(cx-.033,1.162,-.504),(cx-.033,1.162,-.573),(cx-.015,1.143,-.592),(cx+.016,1.07,-.592),(cx+.033,1.058,-.564),(cx+.033,1.058,-.497)],.009,9)
        if i==0:
            b.tube([(-.68,.963,.46),(-.68,1.026,.434),(-.68,1.031,-.541),(-.609,1.053,-.544),(-.609,1.058,-.50)],.010,9)
        if i==4:
            b.box([-.348,.953,0],[.035,.128,.275],0,.006)
            b.box([-.348,1.074,0],[.035,.134,.254],2,.005)
            b.box([-.315,1.155,0],[.093,.032,.272],0,.005)
            # Threaded elbow, ferrule and rubber gland at the upper coil inlet.
            b.disc(A([-.268,1.154,0]),x,.024,.012,7,12)
            b.disc(A([-.260,1.148,0]),y,.029,.011,7,12)
            b.disc(A([-.260,1.140,0]),y,.014,.013,7,6)
            b.disc(A([-.260,1.132,0]),y,.006,.010,5,12)
            b.tube([(cx-.033,1.162,-.495),(cx-.033,1.162,-.566),(-.348,1.16,-.566),(-.348,1.16,-.143),(-.268,1.155,-.118)],.009,9)
            for s in (-1,1):
                c=A([-.299,0,.082*s])
                b.disc(c+y*.998,y,.286,.039,3,20,.0304)
                b.disc(c+y*.855,y,.024,.044,0,20,.0304)
                b.disc(c+y*.84,y,.007,.035,1,16,.0304)
                b.bolt(c+y*1.171,y,.014)
                for h in (.915,1.081):b.bolt(A([-.261,h,s*.082]),x)
    for level,rad in enumerate([.0295,.0225,.0155],1):
        b=grp('Ram'+str(level))
        for s in (-1,1):
            c=A([-.299,0,s*.082])
            b.disc(c+y*(.951-.018*level),y,.24,rad,4,16,rad-.006 if level<3 else 0)
            b.disc(c+y*(.835-.018*level),y,.012,rad+.004,8,16,rad-.006 if level<3 else 0)
    b=grp('Carriage')
    b.box([-.285,.756,0],[.078,.061,.232],0,.006)
    for s in (-1,1):
        b.box([-.224,.754,s*.082],[.068,.051,.044],13,.004)
        b.bolt(A([-.317,.754,s*.082]),-x,.008)
    b.disc(y*.748,y,.042,.235,0,52,.206)
    b.disc(y*.772,y,.008,.229,6,52,.209)
    b.disc(y*.794,y,.030,.207,8,52,.19)
    b.disc(y*.748,y,.047,.205,4,52,.196)
    for i in range(20):
        a=2*pi*i/20
        b.bolt(A([.219*cos(a),.776,.219*sin(a)]),y,.006)
    b.box([-.271,.793,0],[.048,.034,.053],1,.002)
    b=grp('Turntable')
    b.disc(y*.748,y,.042,.195,3,52,.182)
    b.disc(y*.725,y,.007,.195,8,52,.19)
    for s in (-1,1):
        b.box([0,.691,s*.1835],[.056,.076,.017],0,.006)
        b.box([0,.640,s*.209],[.124,.03702,.063],1,.006)
        for sign in (-1,1):b.bolt(A([sign*.048,.6585,s*.226]),y,.007)
        # Branches to the existing hose runs; these stay on the rotating race.
        b.disc(A([s*.082,.721,-.165]),y,.036,.007,7,12)
        b.disc(A([s*.082,.722,-.165]),y,.011,.009,7,6)
    b=grp('Link')
    for s in (-1,1):
        b.box([s*.014,0,0],[.005,.023,.041],9)
        b.disc(A([s*.016,0,-.016]),s*x,.006,.007,8,6)
        b.box([0,s*.010,0],[.028,.004,.012],0)
    b.disc(A([0.,0.,0.]),z,.050,.0065,11,6)
    b=grp('Flex')
    b.disc(A([0.,0.,0.]),z,.054,.007,9,8)
    return groups
def binary(path,groups):
    with path.open('wb') as f:
        f.write(b'WCM1'+struct.pack('<i',len(groups)))
        for g in groups:g.dump(f)
def export():
    OUT.mkdir(exist_ok=True,parents=True); PBR.mkdir(exist_ok=True,parents=True)
    groups=make();maps()
    binary(OUT/'GuideMesh.bytes',groups)
    # Preserve URP shader features even on a stripped WebGPU player.
    tpl=ROOT/'engine/CarTwinCinema/Assets/PVFinishes/Cleaner10/PV10_PileBlue.mat'
    material=tpl.read_text(encoding='utf-8-sig').replace('PV10_PileBlue','GuideCoat').replace('m_ValidKeywords: []','m_ValidKeywords:\n  - _METALLICSPECGLOSSMAP\n  - _NORMALMAP\n  - _OCCLUSIONMAP')
    material=material.replace('{r: 0.09320178, g: 0.35419902, b: 0.74385506, a: 1}','{r: 1, g: 1, b: 1, a: 1}')
    for key in ('Smoothness','GlossMapScale','Metallic'):
        import re
        material=re.sub(r'(- _'+key+r': )[\d.]+',r'\g<1>1',material)
    (OUT/'GuideCoat.mat').write_text(material,encoding='utf8',newline='\n')
    for p in [OUT,*sorted(q for q in OUT.iterdir() if q.suffix!='.meta'),ROOT/'engine/CarTwinWashC/Assets/CarRuntime/WashCMechanism.cs']:
        meta=Path(str(p)+'.meta')
        if meta.exists():continue
        typ='DefaultImporter' if p==OUT else {'.bytes':'TextScriptImporter','.mat':'NativeFormatImporter','.cs':'MonoImporter'}[p.suffix]
        lines=['fileFormatVersion: 2','guid: '+hashlib.md5(('WashC/Mechanism/'+p.name).encode()).hexdigest()]
        if p==OUT:lines+=['folderAsset: yes']
        lines+=[typ+':','  externalObjects: {}']
        if p.suffix=='.mat':lines+=['  mainObjectFileID: 2100000']
        if p.suffix=='.cs':lines+=['  serializedVersion: 2','  defaultReferences: []','  executionOrder: 0','  icon: {instanceID: 0}']
        lines+=['  userData: ','  assetBundleName: ','  assetBundleVariant: ']
        meta.write_text('\n'.join(lines)+'\n',encoding='utf8',newline='\n')
    print([(g.name,len(g.v),len(g.t)) for g in groups])
if __name__=='__main__':
    if '--candidate' in sys.argv:
        cache=ROOT/'.cache/washC/01';cache.mkdir(exist_ok=True,parents=True)
        path=cache/'GuideMesh.bytes';binary(path,make());print(sha(path))
    else: export()

