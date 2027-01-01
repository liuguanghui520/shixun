"""Cinema power block. Author in metres east, north, above grade.
Run from the project root with Python -B. Writes only the Cinema plant
staging directory and its independent authoring library. SF34 geometry
is compatible with the four-stream fixture loader. The existing building
shells, equipment and vehicle datums remain untouched.
"""
from math import pi, tau, cos, sin, sqrt, degrees, radians
import struct, hashlib, json
from pathlib import Path
import solstice_fixture as f

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'.cache/cinema/plant/Resources/Works'
LIB=ROOT/'modeling/SolarTower/Cinema/Plant'
# Last byte on emissive polygons is the halo extent. On non-emitting
# geometry it selects a brushed, jacketed, aggregate or painted finish.
P=dict(f.palette, zinc=(168,177,181,207,107,0,1),bright=(219,224,224,224,79,0,1),
       jacket=(205,209,205,171,97,0,2),gasket=(27,33,39,4,166,0,0),
       lead=(96,112,125,177,134,0,1),navy=(41,59,70,46,137,0,3),
       benzo=(159,69,46,21,118,0,3),moss=(18,95,98,32,114,0,3),
       curb=(169,168,160,0,205,0,4),ash=(115,116,111,2,226,0,4),
       butter=(231,224,209,18,102,0,3),ochre=(238,160,44,11,117,0,3),
       pale=(163,184,180,5,122,0,3),hazard=(209,77,34,20,108,0,3),
       copper=(145,92,61,131,132,0,1),grate=(119,128,133,149,154,0,5),
       work=(225,236,243,0,54,164,62),door=(255,220,169,0,83,129,117),
       bank=(246,236,215,0,95,139,150),board=(189,226,239,0,82,139,115),
       pane=(56,77,89,79,46,0,6),rubber=(29,34,38,0,171,0,0))
X=(1.,0.,0.);Y=(0.,1.,0.);Z=(0.,0.,1.)
def add(a,b):return tuple(a[i]+b[i] for i in range(3))
def sub(a,b):return tuple(a[i]-b[i] for i in range(3))
def mul(a,m):return tuple(a[i]*m for i in range(3))
def at(a,b,t):return add(a,mul(b,t))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def unit(a):return mul(a,1/sqrt(dot(a,a)))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def material(k):return P[k] if isinstance(k,str) else k
def b(k,x,y,z,w,d,h):f.box(x,y,z,w,d,h,material(k))
def v(k,x,y,z0,z1,r,n=12):f.drum(x,y,z0,z1,r,material(k),n)
def lod(a,b,c):return (a,b,c)[f.lev]
def halo(x,y,z,k):f.halo(x,y,z,material(k))
def beam(k,p,q,w,h=None,up=Z):
    """Rectangular hollow-section envelope, right handed, axis p to q."""
    d=sub(q,p);a=unit(d)
    if abs(dot(a,up))>.987:up=Y if abs(a[1])<.95 else X
    u=unit(cross(up,a));r=cross(a,u)
    mid=at(p,d,.5); axes=(u,r,a)
    half=(w*.5,(h if h is not None else w)*.5,sqrt(dot(d,d))*.5)
    for j in range(3):
        n=axes[j]
        for sign in (-1,1):
            center=at(mid,n,half[j]*sign)
            r1=mul(axes[(j+1)%3],half[(j+1)%3])
            r2=mul(axes[(j+2)%3],half[(j+2)%3]*sign)
            f.quad([at(at(center,r1,i),r2,l) for i,l in [(-1,-1),(1,-1),(1,1),(-1,1)]],mul(n,sign),material(k))

def pipe(k,ps,r,n=16,elbow=0.0):
    """One continuous jacket. Circular 90-degree bends with a transported frame."""
    points=[ps[0]]
    for j in range(1,len(ps)-1):
        p=ps[j];u=unit(sub(p,ps[j-1]));d=unit(sub(ps[j+1],p))
        if elbow and abs(dot(u,d))<.0001:
            c=at(at(p,u,-elbow),d,elbow)
            m=lod(5,3,2)
            for i in range(m+1):
                t=.5*pi*i/m
                points.append(at(at(c,d,-elbow*cos(t)),u,elbow*sin(t)))
        else:points.append(p)
    points.append(ps[-1])
    seg=[unit(sub(q,p)) for p,q in zip(points,points[1:])]
    axes=[seg[0]]+[unit(add(a,d)) for a,d in zip(seg,seg[1:])]+[seg[-1]]
    n=min(n,lod(36,9,5)); c=material(k)
    u=Y if abs(axes[0][1])<.88 else X
    xy=[(cos(t*tau/n),sin(t*tau/n)) for t in range(n)]
    ln=0.; first=last=None
    for j,(center,a) in enumerate(zip(points,axes)):
        u=unit(sub(u,mul(a,dot(a,u))))
        v0=cross(a,u)
        ring=[at(mul(u,x),v0,y) for x,y in xy]
        vs=[at(center,d,r) for d in ring]
        if j==0:first=vs
        last=vs
        if j:ln+=sqrt(dot(sub(center,points[j-1]),sub(center,points[j-1])))
        off=len(f.pts)
        for i,(p,d) in enumerate(zip(vs,ring)):f.V(p,d,c,(ln,tau*r*i/n))
        if j:
            for i in range(n):
                a0=off-n+i;a1=off-n+(i+1)%n
                f.faces.extend((a0,a1+n,a1,a0,a0+n,a1+n))
    for vs,a in ((first[::-1],mul(axes[0],-1)),(last,axes[-1])):
        off=len(f.pts)
        for i,p in enumerate(vs):f.V(p,a,c,xy[i])
        for i in range(2,n):f.faces.extend((off,off+i,off+i-1))
def rod(k,p,q,r,n=12):pipe(k,(p,q),r,n)
def sleeve(k,p,d,r,h,n=16):rod(k,at(p,d,-h*.5),at(p,d,h*.5),r,n)

def chamfer(k,x,y,z,w,d,h,bevel):
    if f.lev:return b(k,x,y,z,w,d,h)
    c=material(k)
    a=w*.5;l=d*.5;e=min(bevel,a*.6,l*.6)
    xy=[(a,l-e),(a-e,l),(-a+e,l),(-a,l-e),(-a,-l+e),(-a+e,-l),(a-e,-l),(a,-l+e)]
    def row(th):return [(x+u,y+v,z+th) for u,v in xy]
    top=row(h/2);bot=row(-h/2)
    for i in range(8):
        f.quad([bot[i-1],bot[i],top[i],top[i-1]],unit(cross(sub(bot[i],bot[i-1]),Z)),c)
    for ring,a in [(top,Z),(bot[::-1],mul(Z,-1))]:
        i=len(f.pts)
        for p in ring:f.V(p,a,c,p[:2])
        for j in range(2,len(ring)):f.faces.extend([i,i+j,i+j-1])

def task():
    # Two full mast bands, clevis ears, triangular bearer and a short sealed LED head.
    if f.lev==3:return halo(-.17,-.57,2.378,'work')
    for h in (2.248,2.521):
        v('navy',0,0,h-.039,h+.039,.125,26)
        b('zinc',0,-.117,h,.223,.071,.061)
        if not f.lev:
            for s in (-1,1):
                b('lead',.132*s,-.013,h,.051,.066,.044)
                sleeve('bright',(.137*s,-.016,h),Y,.017,.103,6)
                sleeve('bright',(.08*s,-.158,h),Y,.013,.025,6)
            for dh in (-.035,.035):v('bright',0,0,h+dh-.003,h+dh+.003,.127,24)
    b('navy',-.056,-.161,2.387,.173,.052,.331)
    beam('zinc',(-.036,-.176,2.518),(-.17,-.571,2.518),.068,.074)
    beam('lead',(-.036,-.17,2.244),(-.135,-.476,2.511),.041,.046)
    b('navy',-.17,-.568,2.483,.103,.094,.081)
    chamfer('lead',-.17,-.57,2.443,.321,.161,.059,.021)
    chamfer('rubber',-.17,-.57,2.411,.297,.135,.014,.014)
    # A frosted diffuser is proud of the visor bottom by 18.5 mm.
    # Keep the leading side visible even when the camera crops the arm.
    chamfer('work',-.17,-.57,2.392,.292,.134,.028,.016)
    b('navy',-.17,-.65,2.427,.299,.013,.061)
    b('ochre',-.17,-.657,2.426,.226,.003,.013)
    if not f.lev:
        for s in (-1,1):
            for j in range(4):b('zinc',-.17+s*(.062+j*.023),-.57,2.481,.01,.123,.022)
            b('navy',-.17+s*.153,-.57,2.423,.012,.143,.052)
        for x in (-.26,-.17,-.08):
            b('gasket',x,-.57,2.378,.0035,.118,.003)
        pipe('rubber',[(.026,-.091,2.43),(.026,-.272,2.43),(.026,-.272,2.549),
                       (-.09,-.272,2.549),(-.09,-.531,2.549),(-.09,-.531,2.46)],.009,7,.035)
        b('ochre',-.143,-.163,2.39,.005,.044,.135)

def pole(h,m,c):
    # Twin-spar street arm. The lower member meets the pole below the lamp
    # plane so that a crop across the cap still shows an attached fixture.
    if f.lev==3:return halo(0,-m,h,c)
    if f.lev<2:
        v('curb',0,0,-.31,.34,.344,24);v('lead',0,0,.34,.389,.255,18)
        v('navy',0,0,.389,1.35,.142);v('ochre',0,0,1.27,1.33,.15)
        if not f.lev:
            for x,y,_,_ in f.rad(0,0,.206,8):v('bright',x,y,.388,.424,.024,6)
            b('zinc',0,.139,.872,.162,.083,.38)
            b('paint',0,.181,.872,.14,.012,.34)
            v('lead',0,0,1.35,1.44,.124)
    v('zinc',0,0,1.323 if f.lev<2 else -.28,h+.139,.081 if f.lev<2 else .104,14)
    beam('lead',(0,0,h+.012),(0,-m+.12,h+.17),.114,.119)
    beam('zinc',(0,-.025,h-.687),(0,-m+.367,h+.102),.079,.091)
    if f.lev<2:
        for z in (h-.687,h+.005):v('navy',0,0,z-.081,z+.081,.107)
        b('navy',0,-m+.183,h+.167,.194,.342,.096)
    chamfer('lead',0,-m,h+.096,.54,.69,.112,.076)
    chamfer('warm' if c=='warm' else 'cool',0,-m,h+.018,.447,.579,.048,.052)
    for x in (-.251,.251):b('navy',x,-m,h+.046,.033,.563,.141)
    if not f.lev:
        for j in range(8):b('zinc',0,-m-.25+.048*j,h+.173,.38,.019,.057)
        b('rubber',0,-m-.314,h+.037,.42,.035,.058)
        for x in (-.119,.119):b('lead',x,-m,h-.006,.009,.541,.006)
        for z in (h-.687,h+.005):sleeve('bright',(0,0,z),X,.032,.242,6)

def thermalLamps():
    # Set elbow on fascia, visor extending toward the ground, no mast through a stair.
    if f.lev==3:return halo(0,0,0,'door')
    b('lead',0,-.456,.194,.087,1.018,.12)
    b('navy',0,-.876,.044,.252,.286,.368)
    chamfer('lead',0,0,.092,.391,.321,.124,.028)
    b('door',0,0,.006,.336,.273,.057)
    if not f.lev:beam('zinc',(0,-.82,-.11),(0,-.35,.198),.052,.055)

def header():
    if f.lev==3:return
    # Standard H-bent. Base on concrete feet anchored at grade.
    for x in (.03,3.81):
        chamfer('curb',x,0,.332,.956,.985,.678,.047)
        b('navy',x,0,.716,.658,.628,.122)
        if f.lev:
            b('navy',x,0,3.697,.294,.323,6.024)
        else:
            b('lead',x,0,3.69,.094,.34,6.036)
            for d in (-.158,.158):b('navy',x,d,3.69,.313,.055,6.036)
            for s in (-.229,.229):
                for t in (-.221,.221):v('zinc',x+s,t,.777,.846,.037,6)
        if f.lev<2:
            for zz in (.99,1.45):b('ochre',x,0,zz,.34,.397,.199)
            b('zinc',x,0,6.322,.478,.484,.107)
        beam('lead',(x,0,5.418),(x+(.892 if x<1 else -.892),0,6.45),.151,.182)
    b('navy',1.91,0,6.552,4.391,.388,.448)
    if f.lev<2:
        b('lead',1.91,0,6.756,4.414,.437,.062)
        for x,r in ((1.08,.36),(2.12,.32)):
            b('zinc',x,0,6.942,.671,.354,.345)
            if not f.lev:
                b('lead',x,0,7.075,.749,.397,.119)
                sleeve('lead',(x,0,7.45),Y,r+.039,.146,15)
    else:
        b('lead',1.6,0,6.992,1.712,.396,.500)

BENTS=(15.5,21.1,28.,40.,47.5)
def gantry():
    if f.lev==3:
        for y in (15.5,31.5,47.5):halo(3.58,y,6.39,'door')
        return
    # Physical tie-in. The two north risers terminate on the actual
    # circulation lines located at (52.462, 1.591) and (50.199, 1.901).
    for i,(x,r,y,z,ink) in enumerate(((1.08,.36,52.462,1.591,'benzo'),(2.12,.32,50.199,1.901,'moss'))):
        pipe('jacket',[(x,11.78,7.45),(x,23.55,7.45),(x,23.55,8.8),(x,26.05,8.8),
                        (x,26.05,7.45),(x,y,7.45),(x,y,z)],r,18,.611)
        sleeve('lead',(x,12.16,7.45),Y,r+.224,.417,18)
        sleeve('navy',(x,12.404,7.45),Y,r+.165,.102,16)
        sleeve('lead',(x,y,z+.281),Z,r+.095,.216)
        if f.lev<2:
            for yy in (14.32,20.44,26.95,37.96,46.42):
                sleeve(ink,(x,yy,7.45),Y,r+.012,.341)
                if not f.lev:
                    for t in [-.195,.195]:sleeve('bright',(x,yy+t,7.45),Y,r+.021,.041)
            for yy in (17.85,42.64):
                sleeve('lead',(x,yy,7.45),Y,r+.098,.166,20)
                sleeve('gasket',(x,yy,7.45),Y,r+.106,.039,20)
                if not f.lev:
                    for uv in range(10):
                        t=tau*uv/10
                        sleeve('bright',(x+(r+.069)*cos(t),yy,7.45+(r+.069)*sin(t)),Y,.022,.224,6)
            for z0 in (2.12+z,5.776):v(ink,x,y,z0,z0+.31,r+.017)
            sleeve('lead',(x,y,z+.782),Z,r+.122,.216,16)
            if not f.lev:
                for k in range(28):
                    b0=12.92+k*1.261
                    if not 22.35<b0<27.:sleeve('bright',(x,b0,7.45),Y,r+.009,.038,12)
                sleeve('bright',(x,y,z+.787),Z,r+.127,.049,16)
                b('navy',x+.461,y,3.01,.208,.295,.323)
                sleeve('bright',(x+.495,y-.183,3.027),Y,.103,.102,20)
                sleeve('butter',(x+.495,y-.235,3.027),Y,.085,.015,20)
                beam('rubber',(x+.495,y-.244,3.027),(x+.447,y-.244,3.066),.009,.01)
                b('lead',x+.341,y,3.07,.284,.183,.137)
    # Continuous support chords, an open cable tray and accessible deck.
    for x in (.03,3.81):
        b('navy',x,30.84,6.827,.194,36.82,.355)
        if f.lev<2:b('zinc',x,30.84,6.966,.242,36.825,.056)
    b('grate',3.262,30.77,6.97,1.288,37.25,.127)
    b('lead',.267,30.744,6.994,.341,36.88,.167)
    if f.lev<2:
        for y0,y1 in ((12.1015,46.283),(47.846,49.3185)):
            for z0 in (7.551,8.129):
                b('ochre' if z0>8 else 'zinc',3.889,.5*(y0+y1),z0,.049,y1-y0,.055)
            b('navy',3.889,.5*(y0+y1),7.12,.048,y1-y0,.166)
        for y in tuple(12.166+1.95*j for j in range(18))+(46.283,47.846,49.22):
            b('ochre',3.889,y,7.549,.054,.056,1.172)
            if not f.lev:
                b('lead',3.292,y,6.856,1.292,.071,.19)
                b('zinc',3.314,y,7.024,1.083,.034,.025)
                b('lead',3.881,y,7.118,.074,.103,.286)
        for x in (.172,.277,.38):rod('rubber',(x,12.21,7.095),(x,49.18,7.095),.039,6)
        for y in (12.1,49.22):
            b('ochre',3.268,y,8.133,1.273,.049,.066)
            b('lead',3.268,y,7.551,1.273,.046,.057)
            b('ochre',2.666,y,7.571,.056,.053,1.184)
    # Bolted Warren truss over the 7.5 m road. The rails stay above the
    # deck to preserve the six metre clear envelope over both shoulders.
    for x in (.03,3.81):
        b('lead',x,34.,8.293,.204,12.39,.192)
        for j in range(8):
            y=28.+1.5*j
            a,b0=(6.847,8.259) if j%2==0 else (8.259,6.847)
            beam('navy',(x,y,a),(x,y+1.5,b0),.129,.159)
            if not f.lev:b('lead',x,y,a,.223,.308,.302)
        for y in (28.,40.):b('navy',x,y,7.551,.19,.18,1.59)
    for y in (15.5,31.5,47.5):
        b('navy',3.58,y,6.662,.118,.127,.539)
        b('lead',3.58,y,6.433,.372,.545,.104)
        b('door',3.58,y,6.386,.31,.489,.053)
    # Anchored side ladder, open landing and safety cage for maintenance.
    for x in (4.433,4.985):
        b('lead',x,46.21,3.982,.073,.07,8.015)
        for z in (.58,3.58,6.556):
            beam('lead',(3.81,47.5,z),(x,46.21,z),.072,.09)
    b('grate',4.471,47.056,6.953,1.241,1.591,.153)
    if f.lev<2:
        for j in range(22):b('zinc',4.702,46.207,.257+.308*j,.604,.04,.037)
        for x in (5.09,):
            b('ochre',x,47.083,8.065,.053,1.598,.066)
            for y in (46.302,47.846):b('ochre',x,y,7.521,.054,.054,1.094)
        b('ochre',4.486,47.846,8.065,1.21,.056,.066)
        b('ochre',4.16,46.283,8.065,.56,.066,.066)
        for x,x1 in ((4.433,3.889),(4.985,5.09)):
            beam('ochre',(x,46.21,7.896),(x1,46.283,8.065),.055)
        b('lead',5.087,47.056,7.112,.044,1.594,.204)
        if not f.lev:
            for z in (2.68,3.73,4.78,5.83,6.83):
                pipe('ochre',[(4.705+.392*cos(t*pi/10),46.191-.668*sin(t*pi/10),z) for t in range(11)],.022,6)
                for s in (-1,1):b('lead',4.705+s*.329,46.194,z,.177,.06,.057)
            for a in (.20,.5,.80):
                x=4.705+.392*cos(a*pi);y=46.191-.668*sin(a*pi)
                v('lead',x,y,2.68,6.85,.021,6)
    else:
        b('lead',4.703,46.212,3.52,.533,.071,6.88)

def gateunit():
    if f.lev==3:return
    # West gate pier at global x = 82. Access readers, hooded camera, side
    # security enclosure. No coloured status light or invented lettering.
    for s in (-1,1):
        x=s*4.
        b('navy',x,-.271,1.403,.341,.122,.626)
        chamfer('zinc',x,-.348,1.435,.26,.039,.409,.013)
        b('rubber',x,-.375,1.478,.203,.021,.179)
        b('lead',x,-.296,2.286,.184,.175,.256)
        beam('zinc',(x,-.331,2.258),(x,-.542,2.324),.079,.075)
        b('butter',x,-.502,2.406,.247,.345,.152)
        b('gasket',x,-.676,2.407,.203,.028,.118)
        if f.lev<2:
            sleeve('pane',(x,-.701,2.407),Y,.051,.046,16)
            b('lead',x,-.56,2.494,.263,.444,.026)
            for i in range(3):b('lead',x,-.374,1.333-.023*i,.171,.025,.009)
        if not f.lev:
            pipe('lead',[(x+.144*s,-.226,.245),(x+.144*s,-.304,.245),
                         (x+.144*s,-.304,1.29),(x,-.305,1.29)],.017,8)
    # Side barrier drive cabinet and open catch on the inside of the existing fence.
    for s in (-1,1):
        x=s*5.04
        b('curb',x,.688,.164,.883,.744,.328)
        chamfer('moss',x,.687,.696,.72,.576,.779,.038)
        b('lead',x,.683,1.112,.826,.632,.089)
        if f.lev<2:
            b('lead',x,.347,.741,.341,.169,.28)
            b('rubber',x,.462,.857,.491,.105,.116)
            for j in range(5):b('navy',x,.983,.455+j*.051,.522,.023,.031)
    # Shielded indirect sign lighting on the return lip.
    b('navy',-10.749,-.672,1.813,9.505,.363,.115)
    if f.lev<2:
        b('door',-10.61,-.792,1.754,8.094,.054,.025)
    for i in range(5):b('lead',-14.78+2.045*i,-.569,1.682,.125,.259,.267)

def gateLight():
    if f.lev==3:return halo(0,-.487,6.78,'bank')
    chamfer('curb',0,0,.279,.651,.676,.569,.036)
    b('lead',0,0,.614,.47,.47,.139)
    v('navy',0,0,.643,6.964,.098,12)
    beam('lead',(0,0,6.898),(0,-.603,6.898),.128,.128)
    b('lead',0,-.468,6.847,.572,.419,.122)
    b('bank',0,-.468,6.779,.531,.37,.05)
    if not f.lev:
        beam('zinc',(0,0,6.467),(0,-.348,6.865),.064)
        for dx in (-.168,.168):
            for dy in (-.168,.168):v('bright',dx,dy,.675,.742,.034,6)

def parkStop():
    if f.lev>=2:return
    chamfer('rubber',0,0,.079,1.648,.22,.162,.046)
    for x in (-.504,0,.504):
        b('ochre',x,0,.106,.255,.23,.119)
        if not f.lev:v('bright',x,0,.157,.168,.018,8)
def kerb():
    if f.lev>=2:return
    b('curb',0,0,.073,3.943,.215,.156)
    if not f.lev:
        b('ash',0,0,.019,3.968,.273,.039)
        for x in (-1.357,0,1.357):b('butter',x,0,.154,.587,.17,.018)

def lobby():
    if f.lev>=2:return
    # West elevation: separate surface service riser, grab rails and a
    # louvred distribution cabinet, just clear of the first dark mullion.
    for j,x in enumerate((-9.727,9.73)):
        s=-1 if x<0 else 1
        for y in (-5.541,5.509):
            pipe('zinc',[(x-.23*s,y,5.76),(x,y,5.76),(x,y,.273),(x+.271*s,y,.104)],.075,14)
            for h in (.426,2.89,5.417):
                b('navy',x-.125*s,y,h,.285,.148,.07)
                v('lead',x,y,h-.057,h+.057,.091)
            chamfer('ash',x+s*.327,y,.034,.56,.421,.078,.033)
            if not f.lev:
                for u in range(6):b('lead',x+s*(.146+.064*u),y,.078,.022,.362,.015)
    b('lead',-9.571,.007,1.596,.194,.764,1.568)
    chamfer('moss',-9.755,.007,1.477,.304,.675,1.203,.029)
    b('pale',-9.91,.007,1.461,.044,.615,1.114)
    b('navy',-9.793,.007,2.124,.466,.735,.12)
    b('lead',-9.947,-.228,1.538,.063,.068,.256)
    if not f.lev:
        for z in (1.115,1.18,1.245,1.784,1.849,1.914):
            b('navy',-9.94,.027,z,.036,.42,.033)
        for d in (-.153,.107):
            pipe('lead',[(-9.751,d,.992),(-9.751,d,.313),(-9.513,d,.313)],.046,8,.088)
    # The existing soffit has lamps already. Weather trim and braces attach
    # at its column heads without crossing the entrance clearance.
    b('lead',-2.1,-8.128,3.493,6.214,.099,.117)
    b('moss',-2.1,-8.167,3.521,6.227,.088,.049)
    # A real return under the fascia traps a narrow dark line. Terminate
    # the drip at the side caps, just outside the existing weather edge.
    b('rubber',-2.1,-8.149,3.388,6.167,.142,.107)
    b('lead',-2.1,-8.174,3.313,6.19,.145,.056)
    b('zinc',-2.1,-8.235,3.302,6.182,.034,.04)
    for side in (-1,1):
        xx=-2.1+side*3.098
        b('lead',xx,-7.13,3.401,.078,2.115,.164)
        b('zinc',xx+side*.032,-7.145,3.327,.039,2.125,.037)
    if not f.lev:
        for x in (-3.682,-2.108,-.534):
            b('lead',x,-8.219,3.387,.042,.048,.107)
    # Expansion strips and a recessed seal at the concrete plinth. The
    # joints line up with the wall cassette bays and stay off the doors.
    for xx in (-7.255,3.7067,6.6033):
        b('gasket',xx,-6.08,.221,.019,.015,.407)
    for s in (-1,1):
        for yy in (-3.,0.,3.):
            b('gasket',s*9.58,yy,.221,.015,.019,.406)
    for x in (-4.988,.788):
        beam('lead',(x,-7.84,2.791),(x,-7.366,3.327),.078,.096)
        beam('zinc',(x,-7.827,2.942),(x+(.35 if x<0 else -.35),-7.837,3.28),.072,.068)
        b('zinc',x,-7.878,2.828,.161,.198,.099)
    # Recessed threshold insert, tactile strips and a continuous sill.
    chamfer('navy',-2.143,-6.855,.292,2.466,.922,.021,.05)
    if not f.lev:
        for j in range(19):b('lead',-2.143,-7.246+.043*j,.305,2.372,.016,.009)
    for s in (-1,1):
        x=-2.358+1.729*s
        for y,z in ((-1.21,.286),(-1.954,.094)):
            v('bright',x,-6.+y,z-.012,z+.856,.029)
            v('lead',x,-6.+y,z-.012,z+.056,.057)
        pipe('bright',[(x,-6.972,1.14),(x,-7.23,1.14),(x,-7.959,.943),(x,-8.152,.943)],.034,12)
    for x,width in ((-7.247,3.96),(4.32,6.482)):
        b('lead',x,-6.118,.886,width,.322,.052)
        b('zinc',x,-6.157,3.861,width,.061,.046)
        if not f.lev:
            for y in (-.21,-.14):
                for s in (-1,1):
                    b('navy',x+s*(width/2-.059),-6+y,2.201,.024,.038,2.597)
    # Short crop-proof scene accents. No unsupported lettering or signs.
    for y in (-1.314,-4.779):
        b('navy',-9.564,y,5.398,.192,.287,.193)
        beam('zinc',(-9.64,y,5.387),(-9.883,y,5.238),.086)
        chamfer('butter',-9.905,y,5.21,.425,.192,.174,.027)
        b('pane',-10.118,y,5.21,.016,.135,.104)

def standpipe():
    if f.lev>=2:return
    chamfer('curb',0,0,.079,1.153,.655,.164,.043)
    v('lead',-.235,0,.154,.274,.216)
    v('benzo',-.235,0,.25,1.114,.114,18)
    v('hazard',-.235,0,.853,.987,.143,14)
    v('lead',-.235,0,1.11,1.188,.122)
    sleeve('benzo',(-.232,0,.79),X,.08,.512)
    for x in (-.481,.023):
        sleeve('bright',(x,0,.79),X,.097,.108)
        sleeve('navy',(x,0,.79),X,.099,.04)
    b('lead',.253,0,.341,.449,.315,.419)
    chamfer('benzo',.253,0,.862,.505,.367,.832,.032)
    b('lead',.253,-.19,.862,.412,.034,.744)
    b('hazard',.253,-.209,.862,.384,.022,.695)
    b('navy',.4,-.227,.89,.042,.019,.206)
    if not f.lev:
        for x,y,_,_ in f.rad(-.235,0,.179,6):v('bright',x,y,.266,.309,.02,6)
        for j in range(4):b('lead',.242,-.225,.58+.059*j,.228,.017,.019)
        b('butter',.174,-.225,1.127,.136,.012,.094)

def rootveil():
    if f.lev>=2:return
    # Shallow inspection trench across the tower apron, each end is tied
    # straight to a separated bank of capped duct risers. The ramp stays clear.
    for s in (-1,1):
        for j in range(5):
            x=(6.48+j*1.93)*s
            b('ash',x,-17.64,.036,1.933,.806,.078)
            b('curb',x,-17.64,.084,1.889,.733,.036)
            if not f.lev:
                for dx in (-.617,.617):b('lead',x+dx,-17.64,.101,.233,.066,.012)
        b('lead',s*5.75,-16.991,.291,.57,1.454,.171)
        b('navy',s*5.75,-16.845,.566,.427,.561,.561)
        for x in (5.636,5.86):
            pipe('zinc',[(x*s,-16.884,.41),(x*s,-16.884,1.236),(x*s,-14.155,1.236)],.092,12,.296)
            sleeve('moss',(x*s,-15.182,1.236),Y,.104,.252)
        b('lead',s*5.741,-15.318,.749,.434,.206,.871)
        for z in (.41,1.21):b('lead',s*5.692,-15.318,z,.372,.166,.103)
        chamfer('curb',s*16.35,-10.26,.129,1.492,2.076,.274,.036)
        b('curb',s*17.343,-10.26,.067,.575,1.691,.141)
        for y in (-11.21,-9.31):
            for x in (15.89,17.036):v('lead',s*x,y,.241,1.188,.036)
            rod('ochre',(15.857*s,y,1.19),(s*17.073,y,1.19),.041)

def mounted():
    # Bracket-mounted process lamps, backing plates, and accessible control boxes.
    if f.lev>=2:return
    for x in (36.58,42.69,48.77,55.41):
        b('navy',x,54.22,4.055,1.616,.193,.074)
        b('door',x,54.22,4.012,1.519,.144,.038)
        for s in (-1,1):
            beam('lead',(x+s*2.237,54.371,4.019),(x+s*2.237,55.085,3.527),.078,.087)
    for x,h in ((20.9,15.60),(28.2,10.89)):
        b('lead',x,50.684,h+.142,.152,.85,.131)
        b('navy',x,50.38,h+.074,.474,.336,.128)
        b('bank',x,50.38,h,.392,.27,.044)
        b('zinc',x,50.97,h+.417,.132,.141,.718)
    for x,y,x0,y0,z in ((51.8,93.6,51.8,93.27,18.8),(32.,70.2,32.,69.885,18.55)):
        b('lead',x0,y0,18.13,.106,.102,1.91)
        beam('zinc',(x0,y0,z+.16),(x,y,z+.085),.127)
        b('navy',x,y,z+.073,.64,.348,.112)
        b('bank',x,y,z,.55,.257,.046)
    # Instrument rail, isolation boxes and narrow cable rise on the
    # outboard face of the exchanger, kept off the existing platform.
    for x in (15.23,23.89):
        b('curb',x,49.236,.274,1.767,.631,.563)
        for s in (-1,1):b('lead',x+s*.625,49.232,1.262,.087,.099,1.634)
        chamfer('zinc',x,49.205,1.482,1.467,.372,1.161,.042)
        b('navy',x,49.188,2.114,1.557,.565,.093)
        for dx in (-.339,.339):
            b('pale',x+dx,49.002,1.473,.653,.047,1.026)
            b('lead',x+dx+.25,48.956,1.521,.044,.06,.238)
            b('navy',x+dx,48.974,1.744,.244,.038,.108)
            if not f.lev:
                pipe('lead',[(x+dx,49.244,1.179),(x+dx,49.244,.474),(x+dx,50.852,.474)],.047,8,.155)
                for j in range(5):b('zinc',x+dx,48.977,1.084+j*.05,.423,.035,.025)
    # Longitudinal runs on the exchanger beams, separated clamped services.
    for z in (5.23,10.96):
        for j in (0,1):
            h=z-.261*j
            rod('jacket' if j==0 else 'zinc',(14.64,50.108,h),(29.62,50.108,h),.115 if j==0 else .083,12)
            for x in (14.69,19.64,24.61,29.58):
                b('navy',x,50.647,h-.105,.114,1.194,.088)
                sleeve('lead',(x,50.108,h),X,.144,.091,10)
        for x in (14.64,29.62):
            b('lead',x,50.109,z-.139,.274,.301,.644)

def alcove():
    if f.lev>=2:return
    # Existing gateposts and transformer railings remain in place. Duct riser
    # and service hatch are confined to the covered relay annex, east wall.
    b('navy',102.453,-45.629,.237,.971,3.965,.483)
    for j in range(3):
        y=-44.329-1.31*j
        chamfer('zinc',102.433,y,1.327,.839,1.25,1.732,.045)
        b('lead',102.861,y,1.327,.033,1.079,1.56)
        b('pale',102.886,y,1.327,.036,1.034,1.523)
        b('navy',102.921,y+.376,1.323,.058,.07,.215)
        b('moss',102.443,y,2.239,1.026,1.265,.111)
        if not f.lev:
            for k in range(9):b('lead',102.907,y,.707+.052*k,.022,.738,.024)
    for j in range(2):
        x=99.11+.46*j
        y=-44.231-1.057*j
        pipe('zinc',[(x,y,4.002),(x,y,4.606),(102.482,y,4.606),(102.482,y,2.134)],.148,14,.248)
    b('moss',95.211,-46.311,4.299,3.861,2.227,.531)
    b('lead',95.221,-46.311,4.596,3.993,2.324,.114)
    for x in (94.228,96.189):
        v('navy',x,-46.311,4.641,4.854,.721,24)
        v('grate',x,-46.311,4.849,4.881,.608,24)
        if not f.lev:
            for i in range(9):
                y=-.541+.135*i
                b('lead',x,-46.311+y,4.884,2*sqrt(.37-y*y),.029,.029)

def accessDeck(side):
    """Freestanding service landings for the existing vessel inspection covers.
    Axes are tangential, outward, up. The manway swings toward the clear area.
    The low-tread end runs away from the lower half of the spiral stair.
    """
    s=side
    if f.lev==3:return halo(-s*1.278,.484,2.237,'door')
    # No load path into the thin corrugated cover. Four separate pad shoes.
    for x in (-1.094,1.094):
        for y in (-.336,.341):
            b('curb',x,y,.097,.469,.403,.208)
            b('lead',x,y,.231,.294,.301,.074)
            b('navy',x,y,.685,.132,.136,.906)
            if not f.lev:
                for dx in (-.104,.104):
                    for dy in (-.106,.106):v('zinc',x+dx,y+dy,.267,.298,.023,6)
        b('lead',x,.0,1.077,.193,1.316,.164)
    for y in (-.539,.539):
        b('navy',0,y,1.168,2.796,.147,.199)
        if f.lev<2:
            for i in (-1,1):
                beam('lead',(0.,y,1.128),(i*1.11,y,.381),.074)
                b('navy',i*1.094,y*.853,.408,.141,.289,.133)
    b('grate',0,0,1.271,2.803,1.294,.078)
    if f.lev<2:
        b('zinc',0,.636,1.387,2.803,.061,.178)
        b('lead',-s*1.377,0,1.387,.061,1.286,.178)
        for a in (-1.343,0.,1.343):
            b('lead',a,.571,1.803,.071,.068,1.17)
            b('ochre',a,.571,2.274,.079,.077,.22)
        for z in (1.819,2.376):
            b('ochre',0,.571,z,2.772,.072,.067)
            b('ochre',-1.343*s,.0,z,.072,1.18,.067)
        b('lead',-1.343*s,-.55,1.803,.074,.078,1.18)
        # A downward-facing service lamp, never in front of the manway.
        b('lead',-s*1.278,.484,2.305,.342,.212,.089)
        b('door',-s*1.278,.484,2.249,.296,.173,.041)
    else:
        b('ochre',0,.591,2.334,2.806,.08,.121)
        for x in (-1.347,1.347):b('lead',x,.591,1.784,.115,.107,1.148)
    for y in (-.501,.501):
        beam('lead',(1.24*s,y,1.187),(3.321*s,y,.089),.102,.177)
        b('curb',s*3.18,y,.068,.627,.405,.148)
        if f.lev<2:
            for u,z in ((1.366,1.234),(3.13,.212)):
                b('lead',u*s,y,z+.452,.071,.069,1.222)
            beam('ochre',(1.361*s,y,2.262),(3.221*s,y,1.213),.063)
            beam('zinc',(1.361*s,y,1.741),(3.136*s,y,.738),.043)
    if f.lev<2:
        for j in range(6):
            x=1.534+j*.301;z=(6-j)*1.309/7.
            b('grate',s*x,0,z-.044,.312,.997,.097)
            if not f.lev or j in (0,5):b('ochre',s*(x+.126),0,z+.001,.062,.983,.021)
    else:beam('grate',(1.35*s,0,1.213),(3.272*s,0,.101),1.029,.16)
    if not f.lev:
        for x in (-.96,-.48,0.,.48,.96):b('lead',x,0,1.303,.023,1.274,.029)
        # Short conduit to the luminaires, secured along one post.
        pipe('rubber',[(-s*1.098,.346,.397),(-s*1.098,.346,1.041),(-s*1.098,.533,1.041),
                       (-s*1.317,.533,1.041),(-s*1.317,.533,2.307)],.021,7,.055)

def instrument():
    if f.lev>=2:return
    # Ancillary low-voltage test cabinet and paired insulated connections.
    chamfer('curb',0,0,.147,2.16,.803,.313,.044)
    for x in (-.723,.723):
        b('lead',x,0,.358,.264,.226,.122)
        b('navy',x,0,1.067,.114,.123,1.366)
    b('lead',0,0,.692,1.763,.141,.168)
    b('moss',0,0,1.328,1.653,.471,1.236)
    chamfer('navy',0,0,1.971,1.86,.62,.107,.043)
    for s in (-1,1):
        b('pale',s*.402,-.241,1.34,.774,.078,1.087)
        b('lead',s*.108,-.306,1.323,.041,.068,.223)
        b('navy',s*.463,-.292,1.663,.387,.031,.179)
        if not f.lev:
            for j in range(5):b('lead',s*.461,-.288,.914+.055*j,.453,.025,.027)
            for j in (-1,1):b('zinc',s*.769,-.293,1.324+.4*j,.048,.058,.127)
        x=.478*s
        pipe('zinc',[(x,0,.88),(x,0,.473),(x,.651,.473)],.066,9,.108)
        sleeve('lead',(x,.349,.473),Y,.097,.123,9)
        b('ash',x,.682,.331,.298,.366,.667)
    if not f.lev:
        for s in (-1,1):
            b('zinc',s*.918,.0,.749,.068,.261,.117)
            rod('lead',(s*.918,0,.699),(s*.918,0,1.236),.041,8)
            sleeve('lead',(s*.917,0,1.263),Y,.155,.183,16)
            sleeve('bright',(s*.917,-.101,1.263),Y,.161,.054,16)
            sleeve('navy',(s*.917,-.139,1.263),Y,.13,.046,16)
            sleeve('butter',(s*.917,-.166,1.263),Y,.103,.018,16)
            beam('lead',(s*.917,-.177,1.263),(s*.874,-.177,1.287),.013)
def compose():
    # A single compact library retains all existing bedside anchors except
    # the thin former light cards, superseded by view-dependent glazing.
    groups=[]
    def put(key,builder,positions,ranges=(45,180,396)):
        positions=list(positions)
        models=[];counts=[];bounds=[]
        for f.lev in range(4):
            f.buf=bytearray();f.pts=[];f.faces=[]
            builder()
            counts.append(len(f.faces)//3)
            if not f.pts:models.append(b'\0');continue
            assert len(f.buf)==len(f.pts)*40 and max(f.faces)<len(f.pts)
            box=[fn(p[i] for p in f.pts) for fn in (min,max) for i in (0,2,1)]
            bounds.append([round(v,5) for v in box])
            models.append(struct.pack('<Bii6f',1,len(f.pts),len(f.faces),*box)+f.buf+struct.pack('<%dI'%len(f.faces),*f.faces))
        assert positions and counts[0]>0 and len(key)<128
        record=struct.pack('<B',len(key))+key.encode()+struct.pack('<3fi',*ranges,len(positions))+b''.join(models)
        record+=b''.join(struct.pack('<4f',x,z,y,t) for x,y,z,t in positions)
        groups.append((key,counts,positions,record,bounds))
    A=f.anchors
    put('ring',lambda:pole(8.06,1.42,'warm'),[p for r,n in [(126,24),(190,48),(355.65,32),(545.65,32),(755.65,32),(995.65,32)] for p in f.rad(0,0,r,n)],(39,180,1490))
    put('foot',lambda:pole(6.66,1.4,'cool'),f.rad(0,0,27.9,8))
    put('yard',lambda:pole(8.06,1.42,'cool'),A([(x,y+1.42) for x in (66,106) for y in (-43,.5)]))
    put('task',task,A([(9.6,-166.65)]))
    put('tank',thermalLamps,[p for x in (-43.5,-6) for p in f.rad(x,71.5,16.78,12,14.58)])
    put('turbine',lambda:f.wall(f.cool,.923),[(25+8.27*j,64.65,10.7,0) for j in range(5)])
    put('beacon',f.beacon,list(f.rad(0,0,8.58,4,244.05))+[(0,0,246.546,0)],(40,185,1900))
    put('lift',f.uplight,[p for z in (9,51,99,147) for p in f.rad(0,0,12.5-4.95*z/195,8,z)],(56,170,560))
    put('apron',f.rail,A([(x,y) for y in (-54,12) for x in (70,74,78,94,98,102)]))
    put('access',f.service,A([(x,-39) for x in (75,97)]))
    put('grates',f.grate,A([(x,y) for x0,n,y in [(-82,12,-18.7),(-61,9,-60.1),(-53,6,-5.7),(86,18,10.49)] for x in [x0+2*t-n+1 for t in range(n)]]))
    put('guard',f.guard,A([(-79.35+dx,-18.05) for dx in (-3.2,-2.75,2.75,3.2)]+[(x,-59.7) for x in (-67,-66,-60,-59)]+[(x,y) for x in (79.8,80.6,91.4,92.2) for y in (-61,13.8)]))
    put('bridge',gantry,A([(0,0)]),(145,315,1260))
    put('bent',header,A([(0,y) for y in BENTS]),(100,315,1260))
    put('gate',gateunit,A([(86,-59.5)]),(61,152,417))
    put('relay',alcove,A([(0,0)]),(93,242,390))
    put('applique',gateLight,A([(77.5,-34.252),(94.5,-34.252)]),(46,147,389))
    put('entry',lobby,A([(-61,-51)]),(44,148,267))
    put('collar',rootveil,A([(0,0)]),(51,221,350))
    put('auxiliary',mounted,A([(0,0)]),(136,355,420))
    put('hydrant',standpipe,A([(-74.42,-55.49),(13.32,-18.11),(-15.16,-18.11),(61.07,53.05),(-60.73,51.28),(-46.67,-5.23),(-92.19,-18.04),(91.88,-51.55)]),(39,145,240))
    put('parking',parkStop,[(x,y,0,90) for x in (21.06,32.94) for y in (-43.5,-46.5,-49.5,-52.5,-55.5,-58.5,-61.5)],(42,148,205))
    put('edge',kerb,[(x,y,0,0) for x0,count,y in [(-63.,4,-44.17),(-86.,5,-6.20),(-52.,3,11.85),(-14.,6,43.6),(24.,4,43.6),(74.,4,43.6)] for x in [x0+(j-(count-1)*.5)*4 for j in range(count)]],(34,139,201))
    for side in (-1,1):
        poses=[]
        for x,a in ((-43.5,-2.17),(-43.5,-1.092),(-6.,-.956),(-6.,-2.061)):
            if side!=(-1 if a< -pi*.5 else 1):continue
            poses.append((x+17.464*cos(a),71.5+17.464*sin(a),0.,90.-degrees(a)))
        put('landing'+('E' if side==1 else 'W'),lambda:accessDeck(side),poses,(78,178,287))
    put('servicecase',instrument,A([(-43.5,54.011),(-6.,54.011)]),(80,246,346))
    return groups

def generate():
    groups=compose()
    raw=struct.pack('<II',0x34334653,len(groups))+b''.join(r[3] for r in groups)
    OUT.mkdir(parents=True,exist_ok=True);LIB.mkdir(parents=True,exist_ok=True)
    (OUT/'Fixture34.bytes').write_bytes(raw)
    (LIB/'materials.json').write_text(json.dumps(P,indent=1)+'\n')
    entries={k:dict(faces=n,eastNorthHeightYaw=p,boundsUnity=b) for k,n,p,r,b in groups}
    (LIB/'layout.json').write_text(json.dumps(entries,indent=1)+'\n')
    print('Plant SF34 bytes',len(raw),'sha256',hashlib.sha256(raw).hexdigest(),'instances',sum(len(p) for k,n,p,r,b in groups))
    print('Sum prototype triangles',sum(sum(z[1]) for z in groups))
    for k,n,p,r,u in groups:print(k,len(p),n)
if __name__=='__main__':generate()

