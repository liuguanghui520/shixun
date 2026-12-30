"""Build Solstice's self-contained three-level site furniture library, no DCC or dependencies."""
from math import pi,sin,cos,degrees
from struct import pack
from pathlib import Path
import json, hashlib
root=Path(__file__).resolve().parents[1]
out=root/'engine/CarTwinSolstice/Assets/Resources/Works/Fixture34.bytes'
records=root/'modeling/SolarTower/Solstice/Industry'
# RGB sRGB, metallic, roughness, night exitance and halo radius.
palette=dict(
 zinc=(164,173,178,210,101,0,0),silver=(203,208,212,233,68,0,0),rubber=(32,36,40,0,168,0,0),
 steel=(66,83,97,41,122,0,0),paint=(204,212,211,0,107,0,0),cement=(164,157,148,0,218,0,0),
 amber=(249,168,37,0,101,0,0),teal=(17,108,121,0,94,0,0),
 warm=(255,202,145,0,68,214,215),cool=(208,228,255,0,68,221,209),
 work=(225,240,255,0,52,162,65),red=(255,46,24,0,77,248,249))
globals().update(palette)
def V(p,n,c,uv=(0,0)):
    x,y,z=p; a,b,d=n
    pts.append((x,y,z))
    buf.extend(pack('<6f4B2f4B',x,z,y,a,d,b,*c[:3],255,*uv,*c[3:]))
def quad(ps,n,c):
    i=len(pts)
    for p,uv in zip(ps,[(-1,-1),(1,-1),(1,1),(-1,1)]):V(p,n,c,uv)
    faces.extend([i,i+2,i+1,i,i+3,i+2])
def box(x,y,z,w,l,h,c):
    center=x,y,z; side=w,l,h
    for a in range(3):
        for s in (1,-1):
            n=tuple(s if k==a else 0 for k in range(3))
            p=[]
            for u,v in [(-1,-1),(1,-1),(1,1),(-1,1)]:
                p.append(tuple(center[k]+.5*side[k]*(s,u,v*s)[(k-a)%3] for k in range(3)))
            quad(p,n,c)
def drum(x,y,b,h,r,c,q=20):
    k=min(q,(40,10,6)[lev])
    xy=[(cos(2*pi*t/k),sin(2*pi*t/k)) for t in range(k)]
    for j,(u,v) in enumerate(xy):
        i=len(pts)
        for a,d in [xy[j],xy[(j+1)%k]]:
            for z in (b,h):V((x+a*r,y+d*r,z),(a,d,0),c)
        faces.extend([i,i+3,i+2,i,i+1,i+3])
    for z,s in [(b,-1),(h,1)]:
        i=len(pts)
        for u,v in xy[::s]:V((x+u*r,y+v*r,z),(0,0,s),c)
        for j in range(2,k):faces.extend([i,i+j,i+j-1])
def halo(x,y,z,c):
    quad([(x+a*.001,y,b*.001+z) for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]],(0,-1,0),c)
def rad(x,y,r,n,z=0):
    for j in range(n):
        a=(j+.5)*2*pi/n
        yield (x+r*sin(a),y+r*cos(a),z,degrees(a))
def pole(z,m,c):
    if lev==3:return halo(0,-m,z,c)
    if lev<2:
        drum(0,0,-.31,.34,.344,cement,32)
        drum(0,0,.34,.389,.255,zinc)
        drum(0,0,.389,1.35,.142,steel)
        drum(0,0,1.27,1.33,.15,amber)
        if not lev:
            for x,y,_,_ in rad(0,0,.206,8):
                drum(x,y,.389,.419,.023,silver,6)
                drum(x,y,.419,.431,.010,steel)
            box(0,.139,.872,.162,.083,.38,zinc)
            box(0,.181,.872,.14,.012,.34,paint)
            drum(0,0,1.35,1.44,.124,zinc)
            for t in range(10):box(0,-m-.24+.05*t,z+.168,.427,.016,.058,zinc)
    drum(0,0,1.35 if lev<2 else -.28,z+.36,.081 if lev<2 else .105,zinc)
    box(0,-m*.5,z+.288,.112,m+.096,.132,steel)
    box(0,-m,z+.17,.185,.178,.194,steel)
    box(0,-m,z+.088,.54,.69,.112,zinc)
    box(0,-m,z+.014,.456,.62,.046,c)
def wall(c,d):
    if lev==3:return halo(0,0,0,c)
    box(0,d*.5,.21,.104,abs(d)+.14,.11,steel)
    box(0,d,.13,.24,.12,.43,zinc)
    box(0,0,.1,.457,.324,.14,steel)
    box(0,0,.006,.413,.283,.058,c)
    if lev==0:
        for t in range(7):box(t*.059-.177,0,.18,.024,.293,.041,zinc)
def beacon():
    if lev==3:return halo(0,0,.18,red)
    drum(0,0,-.155,.045,.15,steel)
    drum(0,0,.045,.261,.113,red)
    drum(0,0,.261,.29,.13,zinc)
def uplight():
    if lev==3:return
    box(0,.15,0,.146,.74,.11,zinc)
    box(0,.48,.075,.575,.31,.161,steel)
    box(0,.48,.169,.507,.244,.041,warm)
def task():
    if lev==3:return halo(-.17,-.57,2.392,work)
    box(-.074,-.163,2.516,.24,.18,.079,steel)
    box(-.17,-.387,2.516,.055,.409,.052,zinc)
    box(-.17,-.57,2.46,.087,.077,.116,steel)
    box(-.17,-.57,2.442,.309,.143,.068,steel)
    box(-.17,-.57,2.399,.275,.098,.023,work)
    if not lev:
        for j in [-1,1]:
            drum(-.07+j*.076,-.19,2.55,2.57,.017,zinc,6)
            box(-.17+j*.15,-.57,2.421,.015,.163,.073,zinc)
            for i in range(4):box(-.17+j*(.056+i*.023),-.57,2.483,.009,.118,.024,zinc)
def rail():
    if lev==3:return
    for x in (-1.9,0,1.9):
        if lev<2:
            box(x,0,.036,.302,.251,.08,cement)
            box(x,0,.105,.22,.21,.06,zinc)
        drum(x,0,.131 if lev<2 else 0,1.07,.046,steel)
    box(0,0,1.076,3.89,.094,.078,amber)
    if lev<2:
        box(0,0,.53,3.89,.057,.057,zinc)
        box(0,0,.225,3.89,.037,.12,steel)
    if lev==0:
        for x in (-1.9,0,1.9):
            for dx in (-.084,.084):
                for dy in (-.073,.073):drum(x+dx,dy,.135,.155,.017,silver,6)
def guard():
    if lev==3:return
    drum(0,0,0,.122,.196,cement)
    drum(0,0,.122,1.078,.105,amber,32)
    drum(0,0,1.078,1.11,.11,rubber)
    if lev<2:
        for z in (.27,.55,.83):drum(0,0,z,z+.139,.108,steel,32)
        drum(0,0,.994,1.056,.109,paint,32)
def grate():
    if lev>=2:return
    box(0,0,.005,1.991,.412,.018,rubber)
    for y in [-.194,.194]:box(0,y,.017,1.99,.036,.027,zinc)
    count=(39,17)[lev]
    for t in range(count):box((t-count//2)*1.942/count,0,.021,.021 if not lev else .06,.364,.017,steel)
def service():
    if lev==3:return
    box(0,0,.056,4.,1.64,.12,cement)
    box(0,0,.356,3.88,1.48,.156,steel)
    for x in (-1.89,0,1.89):
        for y in (-.69,.69):
            drum(x,y,.109,.32,.071,zinc)
            if y>0:drum(x,y,.424,1.524,.033,amber)
    for z in (1.,1.52):box(0,.69,z,3.85,.08,.074,amber)
    box(0,.69,.549,3.87,.039,.18,steel)
    box(0,-.94,.112,1.42,.42,.222,zinc)
    if lev<2:
        for j in range(16):box((j-7.5)*.24,0,.44,.233,1.423,.017,zinc)
        for j in range(3):
            box(0,-1.11+.132*j,.23,1.4,.048,.02,rubber)
    if not lev:
        for x in (-1.89,1.89):
            drum(x,0,.432,1.52,.034,amber)
            for z in (1.,1.52):box(x,.34,z,.069,.729,.072,amber)
def panes(island=False):
    if lev==3:return
    # Original glass remains in place. Thin luminous cores sit inside the mullions.
    for x,z,w,h,count,b in [] if island else [(-7.24,2.212,3.64,2.368,3,.25),(4.32,2.212,6.14,2.368,5,.41),(8.456,2.22,1.47,2.39,1,.12)]:
        pitch=(w-.088)/count
        for j in range(count):
            a=x+pitch*(j+.5-count*.5)
            s=.44 if (j*5+count)%3==1 else 1.0
            c=(246,191,133,0,89,int(67*b*s),0)
            box(a,-.150,z-.115*h,pitch-.084,.005,h*.69,c)
            box(a,-.150,z+.365*h,pitch-.084,.005,h*.157,(246,210,166,0,88,int(122*b*s),0))
            if not lev:
                for t in range(9):box(a,-.154,z+.12-t*.092,pitch-.098,.007,.016,steel)
    for j in range(19 if island else 0):
        x=(j-9)*39.6/19
        if abs(x)>17.6:continue
        # Turbine house's existing continuous ribbon of glass faces south.
        for k in [0,1]:
            box(x,-.262,10.569+k*.854,1.96,.016,.886 if not k else .498,
                (243,197,148,0,91,(14+j%4*3+k*26) if j%4 else 7,0))
def anchors(p):return [(x,y,0,0) for x,y in p]
def generate():
    families=[]
    def add(name,fun,pos,ranges=(44,166,432)):
        global lev,buf,pts,faces
        pos=list(pos)
        models=[]; stats=[]
        for lev in range(4):
            buf=bytearray();pts=[];faces=[]
            fun()
            stats.append(len(faces)//3)
            if not pts:
                models.append(b'\x00');continue
            assert len(buf)==len(pts)*40 and max(faces)<len(pts)
            bounds=[func(p[i] for p in pts) for func in (min,max) for i in [0,2,1]]
            models.append(pack('<Bii6f',1,len(pts),len(faces),*bounds)+buf+pack('<%dI'%len(faces),*faces))
        record=pack('<B',len(name))+name.encode()+pack('<fffi',*ranges,len(pos))+b''.join(models)
        families.append((name,stats,pos,record+b''.join(pack('<4f',x,z,y,t) for x,y,z,t in pos)))
    add('ring',lambda:pole(8.06,1.42,warm),[p for r,n in [(126,24),(190,48),(355.65,32),(545.65,32),(755.65,32),(995.65,32)] for p in rad(0,0,r,n)],(39,180,1490))
    add('foot',lambda:pole(6.66,1.4,cool),rad(0,0,27.9,8))
    add('yard',lambda:pole(8.06,1.42,cool),anchors([(x,y+1.42) for x in [66,106] for y in [-43,.5]]))
    add('task',task,anchors([(9.6,-166.65)]))
    add('tank',lambda:wall(warm,-.93), [p for x in (-43.5,-6) for p in rad(x,71.5,16.78,12,14.58)])
    add('turbine',lambda:wall(cool,.923),[(25+8.27*j,64.65,10.7,0) for j in range(5)])
    add('night',panes,[(-61,-57,0,0)],(61,250,540))
    add('ribbon',lambda:panes(True),[(41.5,65.5,0,0)],(65,305,680))
    add('facade',lambda:wall(warm,1.65),[(x+dx,y,h,0) for x,y,h in [(-63.1,-58.506,3.26),(-91,-17.857,2.806),(-56.92,-3.9,2.85)] for dx in [-1.4,1.4]])
    add('beacon',beacon,list(rad(0,0,8.58,4,244.05))+[(0,0,246.546,0)],(40,185,1900))
    add('lift',uplight,[p for z in (9,51,99,147) for p in rad(0,0,12.5-4.95*z/195,8,z)],(56,170,560))
    add('apron',rail,anchors([(x,y) for y in [-54,12] for x in (70,74,78,94,98,102)]))
    add('access',service,anchors([(x,-39) for x in [75,97]]))
    add('grates',grate,anchors([(x,y) for x0,n,y in [(-82,12,-18.7),(-61,9,-60.1),(-53,6,-5.7),(86,18,10.49)] for x in [x0+2*t-n+1 for t in range(n)]]))
    add('guard',guard,anchors([(-79.35+dx,-18.05) for dx in (-3.2,-2.75,2.75,3.2)]+[(x,-59.7) for x in (-67,-66,-60,-59)]+[(x,-4.84) for x in (-58,-55.5)]+[(x,y) for x in [79.8,80.6,91.4,92.2] for y in (-61,13.8)]))
    raw=pack('<II',0x34334653,len(families))+b''.join(f[3] for f in families)
    records.mkdir(parents=True,exist_ok=True)
    (records/'materials.json').write_text(json.dumps(palette,indent=1)+'\n')
    (records/'layout.json').write_text(json.dumps({k:{'faces':n,'eastNorthHeightYaw':p} for k,n,p,r in families},indent=1)+'\n')
    print(len(raw),hashlib.sha256(raw).hexdigest(),sum(len(p) for k,n,p,r in families))
    for k,n,p,r in families:print(k,len(p),n)
    out.write_bytes(raw)
if __name__=='__main__':generate()
