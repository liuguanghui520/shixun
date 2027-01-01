"""Station 03 • oil-filled main transformer. Visual asset only.
Blender 4.3, metres, X east, Y north. South is the instrument face.
"""
from math import sin, cos, pi, hypot, sqrt, radians
from mathutils import Vector as V, geometry
import bpy

X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
E, I, D, T = 'enamel','ivory','slate','teal'
ZN, ST, AL = 'zinc','steel','aluminium'
R, K, CU = 'rubber','black','copper'
PI2=2*pi
BANKS=(-.98,1.53)
FLOOR=.31


def _basis(axis,along=None):
    w=V(axis).normalized()
    q=V(along) if along is not None else (X if abs(w.x)<.8 else Y)
    u=(q-w*q.dot(w)).normalized()
    return u,w.cross(u),w


def _rect(w,d,r,n):
    if not n or not r:
        return [(-w*.5,-d*.5),(w*.5,-d*.5),(w*.5,d*.5),(-w*.5,d*.5)]
    r=min(r,w*.48,d*.48)
    points=[]
    for j,(x,y) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
        for i in range(n+1):
            t=(j+i/n)*pi*.5
            points.append((x*(w*.5-r)+r*cos(t),y*(d*.5-r)+r*sin(t)))
    return points


class _Batch:
    def __init__(self,lod):
        self.lod=lod
        self.hi=lod==0
        self.far=lod==2
        self.pts=[]
        self.faces=[]
        self.keys={}
        self.ids=[]
        self.uv=[]
        self.smooth=[]

    def n(self,hi,mid,far):
        return (hi,mid,far)[self.lod]

    def ring(self,pts):
        i=len(self.pts)
        self.pts.extend(pts)
        return list(range(i,len(self.pts)))

    def face(self,k,f,smooth=False,uv=None):
        if uv is None:
            p=[self.pts[i] for i in f]
            n=geometry.normal(p)
            a=max(range(3),key=lambda x:abs(n[x]))
            u,v=(a+1)%3,(a+2)%3
            if n[a]<0:u,v=v,u
            uv=[(q[u],q[v]) for q in p]
        self.faces.append(tuple(f))
        self.ids.append(self.keys.setdefault(k,len(self.keys)))
        self.uv.extend(uv)
        self.smooth.append(smooth)

    def cap(self,k,row):
        # End caps of convex profiles. Keep all polygons tris or quads.
        if len(row)<=4:
            self.face(k,row)
            return
        mid=self.ring([sum((self.pts[i] for i in row),V())/len(row)])[0]
        for a,b in zip(row,row[1:]+row[:1]):
            self.face(k,(mid,a,b))

    def band(self,k,a,b,smooth=False,offset=0.):
        p=self.pts
        u=0.
        h=sum((p[i]-p[j]).length for i,j in zip(a,b))/len(a)
        for j,x in enumerate(a):
            i=(j+1)%len(a)
            u2=u+.5*((p[x]-p[a[i]]).length+(p[b[j]]-p[b[i]]).length)
            self.face(k,(x,a[i],b[i],b[j]),smooth,
                      ((u,offset),(u2,offset),(u2,offset+h),(u,offset+h)))
            u=u2
        return offset+h

    def loft(self,k,rows,smooth=False,closed=False):
        h=0.
        for a,b in zip(rows,rows[1:]):
            h=self.band(k,a,b,smooth,h)
        if closed:self.band(k,rows[-1],rows[0],smooth,h)
        else:
            self.cap(k,rows[0][::-1])
            self.cap(k,rows[-1])

    def box(self,k,c,size,r=0.,edge=0.,u=X,v=Y,n=None):
        c=V(c)
        w,d,h=size
        a=u.cross(v)
        if n is None:n=self.n(3,1,0)
        e=min(edge,.43*h,r*.78) if self.hi else 0.
        levels=[(-h*.5,0),(h*.5,0)]
        if e>0:
            levels=[(-h*.5,e),(-h*.5+.32*e,.24*e),(-h*.5+e,0),
                    (h*.5-e,0),(h*.5-.32*e,.24*e),(h*.5,e)]
        rows=[self.ring(c+u*x+v*y+a*z for x,y in _rect(w-2*s,d-2*s,r-s,n))
              for z,s in levels]
        self.loft(k,rows,smooth=bool(r and n>=2))

    def beam(self,k,p,q,w,d=None,r=0.,along=None):
        p,q=V(p),V(q)
        u,v,_=_basis(q-p,along)
        self.box(k,(p+q)*.5,(w,d or w,(q-p).length),r,0,u,v,n=self.n(2,0,0))

    def turn(self,k,c,axis,profile,n=None,loop=False,phase=0):
        u,v,w=_basis(axis)
        n=n or self.n(24,10,6)
        c=V(c)
        dirs=[cos(i*PI2/n+phase)*u+sin(i*PI2/n+phase)*v for i in range(n)]
        rows=[self.ring(c+w*l+d*r for d in dirs) for l,r in profile]
        self.loft(k,rows,n>6,loop)

    def cyl(self,k,c,axis,r,l,n=None,e=0.):
        h=l*.5
        profile=[(-h,r),(h,r)]
        if e>0 and self.hi:
            b=min(e,r*.5,l*.4)
            profile=[(-h,r-b),(-h+.27*b,r-.28*b),(-h+b,r),
                     (h-b,r),(h-.27*b,r-.28*b),(h,r-b)]
        self.turn(k,c,axis,profile,n)

    def line(self,k,p,q,r,n=None):
        p,q=V(p),V(q)
        self.cyl(k,(p+q)*.5,q-p,r,(q-p).length,n)

    def rim(self,k,c,axis,r,d,l,n=None):
        self.turn(k,c,axis,[(-l/2,r),(l/2,r),(l/2,r-d),(-l/2,r-d)],n,True)

    def pipe(self,k,path,r,bend=.075,n=None):
        path=list(map(V,path))
        pts=[path[0]]
        for a,b,c in zip(path,path[1:],path[2:]):
            if bend and not self.far:
                rad=min((a-b).length*.435,(c-b).length*.435,bend)
                p=b+(a-b).normalized()*rad
                q=b+(c-b).normalized()*rad
                cuts=6 if self.hi else 2
                for i in range(cuts+1):
                    t=i/cuts
                    pts.append((1-t)**2*p+2*t*(1-t)*b+t*t*q)
            else:pts.append(b)
        pts.append(path[-1])
        n=n or self.n(14,7,5)
        rows=[]
        u=None
        for i,c in enumerate(pts):
            w=(pts[min(i+1,len(pts)-1)]-pts[max(i-1,0)]).normalized()
            if u is None or abs(u.dot(w))>.98:
                u,v,_=_basis(w)
            else:
                u=(u-w*u.dot(w)).normalized()
                v=w.cross(u)
            rows.append(self.ring(c+r*(cos(PI2*j/n)*u+sin(PI2*j/n)*v) for j in range(n)))
        self.loft(k,rows,True)

    def bolts(self,c,axis,r,count,b=.017,h=.023,k=ST):
        if not self.hi:return
        u,v,w=_basis(axis)
        for j in range(count):
            a=PI2*(j+.5)/count
            self.cyl(k,V(c)+r*(u*cos(a)+v*sin(a)),w,b,h,6)

    def finish(self,root,mat,label):
        name='Y03_L%d_'%self.lod+label
        me=bpy.data.meshes.new(name)
        me.from_pydata(self.pts,[],self.faces)
        for key in self.keys:me.materials.append(mat(key))
        me.polygons.foreach_set('material_index',self.ids)
        me.polygons.foreach_set('use_smooth',self.smooth)
        me.uv_layers.new(name='UVMap').data.foreach_set('uv',[s for p in self.uv for s in p])
        me.update()
        me.set_sharp_from_angle(angle=radians(52))
        ob=bpy.data.objects.new(name,me)
        ob.parent=root
        bpy.context.collection.objects.link(ob)
        return ob


def _pit(g):
    con='concrete'
    g.box(con,(0,0,.092),(9.56,8.38,.184),.082,.02)
    g.box('grille',(0,0,.225),(9.25,8.07,.103),.024)
    for s in (-1,1):
        g.box(con,(0,4.094*s,.242),(9.52,.19,.196),.026,.014)
        g.box(con,(4.679*s,0,.242),(.2,8.006,.196),.024,.014)
    if not g.far:
        # Welded walk-on grating over a dark stone-filled catchment.
        for j in range(13):
            g.box(D,(0,(j-6)*.657,.286),(9.20,.04,.047))
        for j in range(15):
            g.box(ZN,((j-7)*.647,0,.294),(.032,8.04,.038))
        count=g.n(140,56,0)
        for j in range(count):
            x=9.055*((j+.5)/count-.5)
            g.box(ST if g.hi else ZN,(x,0,.293),(.011,8.01,.031))
        if g.hi:
            for j in range(60):
                g.box(ZN,(0,7.93*((j+.5)/60-.5),.291),(9.17,.009,.022))
            for s in (-1,1):
                for t in range(-3,4):
                    g.box(D,(t*1.244,4.094*s,.337),(.007,.164,.008))
                    g.box(D,(s*4.679,t*1.012,.338),(.181,.008,.006))
    g.box(con,(0,.37,.342),(3.47,6.02,.333),.104,.017)
    for y in (-1.35,1.94):
        if g.far:
            g.box(D,(0,y,.758),(2.1,.32,.556))
        else:
            g.box(D,(0,y,.542),(3.34,.246,.084),.022,.008)
            g.box(ST,(0,y,.591),(3.35,.124,.048),.014,.006)
            for s in (-1,1):
                x=.838*s
                g.cyl(D,(x,y,.817),Y,.207,.218,g.n(36,12,6),.009)
                g.box(E,(x,y,1.013),(.52,.413,.101),.024,.008)
                for a in (-1,1):
                    g.box(E,(x,y+a*.144,.915),(.25,.062,.337),.021,.011)
                    g.cyl(ST,(x,y+a*.186,.817),Y,.089,.066,12)
                    if g.hi:
                        g.cyl(D,(x,y+a*.224,.817),Y,.052,.028,6)
                        g.rim(ST,(x,y+a*.104,.817),Y,.227,.056,.031,32)
                if g.hi:g.box(D,(x+s*.244,y,.66),(.132,.213,.119),.016,.004)
    for x in (-.838,.838):
        g.box(D,(x,.36,1.088),(.37,5.05,.132),.024,.009)


def _tank(g):
    # Welded octagonal bell with a tapered sump and separate lid overhang.
    levels=[(1.133,2.02,5.02,.21),(1.456,2.55,5.60,.335),(4.19,2.55,5.60,.335)]
    if not g.far:levels.insert(1,(1.225,2.07,5.09,.225))
    loops=[g.ring(V((x,y+.36,z)) for x,y in _rect(w,d,r,1)) for z,w,d,r in levels]
    g.loft(E,loops)
    g.box(E,(0,.36,4.242),(2.782,5.812,.151),.403,.009,n=1)
    if not g.far:
        g.box(D,(0,.36,4.201),(2.79,5.82,.018),.41,0,n=1)
        g.box(E,(0,.36,1.46),(2.634,5.684,.08),.354,.008,n=1)
    for s in (-1,1):
        for y in ((-1.88,.30,2.58) if g.far else (-1.96,-1.276,-.67,.02,.624,1.23,1.828,2.434,2.67)):
            g.box(E,(s*1.322,y,2.834),(.143,.067,2.72))
            if g.hi:
                g.box(E,(s*1.40,y,2.83),(.027,.16,2.64),.008,.003)
        for x in (-.824,0,.824):
            g.box(E,(x,.36+s*2.847,2.827),(.084,.114,2.734),.011)
            if g.hi:g.box(E,(x,.36+s*2.91,2.83),(.147,.025,2.69),.008)
        if not g.far:
            for z in (2.19,3.5):
                g.box(E,(0,.36+s*2.821,z),(1.84,.067,.073),.012)
        if g.hi:
            for j in range(24):
                g.cyl(ST,(1.334*s,-2.04+j*.208,4.325),Z,.021,.03,6)
            for j in range(10):
                g.cyl(ST,(-.911+j*.202,.36+s*2.854,4.325),Z,.021,.03,6)
    for y in (-.77,1.48):
        if not g.far:
            g.cyl(E,(-.023,y,4.346),Z,.325,.082,g.n(36,12,6),.01)
            g.bolts((-.023,y,4.393),Z,.269,12)
            if g.hi:g.pipe(ST,[(-.164,y,4.36),(-.164,y,4.47),(.101,y,4.47),(.101,y,4.36)],.013,.035,10)


def _radiator(g):
    for s in (-1,1):
        a=s*X
        for y in BANKS:
            if g.far:
                g.box(E,(2.38*s,y,2.75),(1.58,1.72,2.3))
                for z in (1.64,3.85):
                    g.box(E,(1.53*s,y,z),(.63,.22,.15))
                for j in (-1,1):g.box(D,(2.39*s,y+j*.3,2.72),(1.5,.06,2.34))
            else:
                for center in (y-.6,y,y+.6):
                    for z in (1.64,3.85):
                        g.cyl(E,(2.228*s,center,z),a,.075,1.99,g.n(18,8,6))
                        g.cyl(E,(1.538*s,center,z),a,.124,.107,g.n(20,8,6),.008)
                        if g.hi:
                            g.cyl(D,(1.539*s,center,z),a,.126,.014,20)
                            g.bolts((1.597*s,center,z),a,.102,8,.013,.03)
                            g.cyl(ST,(3.228*s,center,z),a,.046,.023,12)
                    count=g.n(30,19,4)
                    for j in range(count):
                        x=s*(1.665+1.45*j/(count-1))
                        if g.hi:_fin(g,x,center)
                        else:g.box(E,(x,center,2.745),(.036,.519,2.22))
                    for dy in (-.247,.247):
                        for z in ((1.829,2.296,2.745,3.19,3.66) if g.hi else (1.89,3.59)):
                            g.box(ZN,(s*2.389,center+dy,z),(1.536,.032,.017))
                for dy in (-.705,.705):
                    g.box(E,(3.149*s,y+dy,2.76),(.108,.064,2.18))
                for z in (1.99,3.51):
                    g.box(E,(3.185*s,y,z),(.074,1.58,.088))
                g.beam(E,(s*1.237,y,1.396),(s*2.34,y,1.633),.105,.114)
            _fan(g,s,y)


def _fin(g,x,y):
    # Pressed oil channels, folded seam, reduced tip width at the headers.
    profile=[(-.26,.002),(-.246,.005),(-.217,.008),(-.18,.012),(-.112,.012),
             (-.092,.005),(-.069,.006),(-.047,.012),(.047,.012),(.069,.006),
             (.092,.005),(.112,.012),(.18,.012),(.217,.008),(.246,.005),(.26,.002)]
    loops=[]
    for z,scale in ((1.621,.80),(1.744,1.),(3.747,1.),(3.869,.80)):
        chain=[V((x+w,y+d*scale,z)) for d,w in profile]
        chain.extend(V((x-w,y+d*scale,z)) for d,w in profile[::-1])
        loops.append(g.ring(chain))
    for a,b in zip(loops,loops[1:]):g.band(E,a,b)
    for row,reverse in ((loops[0],True),(loops[-1],False)):
        for i in range(len(profile)-1):
            f=(row[i],row[i+1],row[-i-2],row[-i-1])
            g.face(E,f[::-1] if reverse else f)


def _fan(g,s,y):
    # Tangentially swept blades inside a separate circular bellmouth.
    a=s*X
    v=Z*s
    o=V((3.36*s,y,2.75))
    if g.far:
        g.cyl(D,o-a*.022,a,.733,.356,12)
        g.cyl(ZN,o+a*.168,a,.202,.085,8)
        return
    g.rim(E,o,a,.744,.049,.31,g.n(56,20,12))
    g.cyl(D,o-a*.13,a,.701,.065,g.n(48,18,10))
    g.cyl(ST,o,a,.168,.315,g.n(28,12,8),.023)
    for i in range(6):
        rows=[]
        for t,sw,ch,width in ((.12,0,.064,.020),(.36,.18,.107,.022),(.614,.34,.113,.012),(.663,.36,.076,.008)):
            b=i*PI2/6+sw
            radial=cos(b)*Y+sin(b)*v
            tan=a.cross(radial)
            skew=.45-.48*t
            u=tan*cos(skew)+a*sin(skew)
            w=radial.cross(u)
            pts=_rect(2*ch,2*width,width*.88,2 if g.hi else 0)
            rows.append(g.ring(o+t*radial+c*u+h*w for c,h in pts))
        g.loft(ZN,rows,g.hi)
    g.cyl(E,o+a*.168,a,.124,.076,g.n(30,12,6),.025)
    g.bolts(o+a*.214,a,.081,6,.011,.024)
    for r in ((.22,.29,.36,.43,.5,.57,.64,.717) if g.hi else (.36,.555,.713)):
        g.rim(ST,o+a*.17,a,r,.012 if g.hi else .019,.019,g.n(56,16,8))
    for i in range(8 if g.hi else 4):
        d=cos(i*pi/(4 if g.hi else 2))*Y+sin(i*pi/(4 if g.hi else 2))*v
        g.beam(E,o+a*.166+d*.081,o+a*.166+d*.741,.024,.025)
        if g.hi:g.cyl(ST,o+a*.184+d*.723,a,.021,.043,6)
    for z in (-1,1):
        g.box(E,o-a*.147+Z*z*.722,(.105,.19,.14),.016)


def _bushings(g):
    for high in (True,False):
        yy=(-1.39,.36,2.11) if high else (-1.47,-.24,.99,2.22)
        for j,y in enumerate(yy):
            x=-.738 if high else .732
            foot=V((x,y,4.3))
            axis=V((-.055 if high else .028,(j-(len(yy)-1)*.5)*(.124 if high else .026),1)).normalized()
            r=.304 if high else .206
            g.cyl(E,foot+.112*Z,Z,r+.072,.244,g.n(36,12,6),.026)
            c=foot+.20*Z
            g.cyl(E,c+axis*.175,axis,r,.393,g.n(32,12,6),.016)
            if not g.far:
                g.cyl(ST,c+axis*.359,axis,r+.043,.063,g.n(36,12,6),.008)
                g.bolts(c+.4*axis,axis,r+.016,12 if high else 8,.017,.032)
                g.cyl(D,c+.41*axis,axis,r*.82,.074,g.n(24,10,6))
            pitch=.115 if high else .095
            N=21 if high else (10 if j else 12)
            neck=.122 if high else .087
            prof=[(.34,neck*1.21),(.466,neck)]
            top=.466+N*pitch
            if g.far:
                num=6 if high else 3
                for i in range(num):
                    pos=.466+(top-.466)*(i+.42)/num
                    prof.extend(((pos,neck*1.735),(pos+.058,neck*.93)))
            else:
                for i in range(N):
                    z=.466+pitch*i
                    w=neck*(1.-.17*i/N)
                    brim=w*(2.04 if i%2==0 else 1.73)
                    if g.hi:
                        prof.extend(((z+.017,w),(z+.025,w*1.12),(z+.022,brim*.85),
                                     (z+.014,brim*.946),(z+.015,brim*.988),(z+.021,brim),
                                     (z+.031,brim*.99),(z+.037,brim*.963),
                                     (z+pitch*.69,w*1.11),(z+pitch*.77,w)))
                    else:
                        prof.extend(((z+.014,brim),(z+.039,brim*.99),(z+.077,w)))
            prof.append((top+.019,neck*.87))
            g.turn('porcelain' if high else 'insulator',c,axis,prof,g.n(36,12,6))
            tip=c+top*axis
            g.cyl(AL,tip+axis*.07,axis,neck*1.21,.18,g.n(28,10,6),.015)
            g.cyl(CU,tip+axis*.224,axis,neck*.49,.192,g.n(24,8,5))
            if g.far:
                u,v,_=_basis(axis,X)
                g.box(AL,tip+axis*.34,(.144,.07,.223),u=u,v=v)
            if not g.far:
                u,v,_=_basis(axis,X)
                g.box(AL,tip+axis*.34,(.144,.07,.223),.016,.008,u,v)
                g.bolts(tip+.163*axis,axis,neck*.92,6,.011,.022)
                if g.hi:
                    for x1 in (-.041,.041):
                        for h in (.306,.393):
                            g.cyl(ST,tip+axis*h+x1*u,v,.021,.109,6)


def _meter(g,c,u,v,r):
    c=V(c)
    a=u.cross(v)
    g.cyl(D,c,a,r,.105,g.n(40,14,8),.009)
    if g.far:return
    g.cyl(I,c+.056*a,a,r*.88,.013,g.n(44,16,8))
    g.rim(ST,c+.058*a,a,r*.975,r*.106,.031,g.n(48,16,8))
    angle=(-.87 if c.x<-.43 else .53)
    needle=v*cos(angle)+u*sin(angle)
    g.beam('red',c+.066*a,r*.748*needle+c+.066*a,r*.067,.012)
    g.cyl(D,c+.074*a,a,r*.106,.018,12)
    if g.hi:
        for i in range(25):
            t=radians(-120+i*10)
            radial=cos(t)*v+sin(t)*u
            g.beam(D if i<20 else 'red',c+a*.063+r*(.59 if i%4==0 else .711)*radial,
                   c+a*.063+r*.818*radial,.008 if i%4==0 else .004,.006,along=a)


def _vessel(g):
    o=V((0,-3.052,5.64))
    if g.far:
        g.cyl(E,o,X,.654,4.32,12)
    else:
        prof=[(-2.16,.545),(-2.146,.589),(-2.11,.627),(-2.058,.648),
              (-1.997,.654),(1.997,.654),(2.058,.648),(2.11,.627),(2.146,.589),(2.16,.545)]
        g.turn(E,o,X,prof,g.n(48,18,10))
        for x in (-2.01,-.88,.88,1.64,2.01):
            g.rim(ZN if abs(x)<1 else E,o+x*X,X,.679,.032,.072,g.n(40,16,8))
    for s in (-1,1):
        p=o+s*2.152*X
        g.cyl(E,p,X,.51,.066,g.n(48,16,8),.015)
        g.bolts(p+s*.043*X,s*X,.459,20,.019,.035)
        _meter(g,p+s*.067*X,s*Y,Z,.236)
        x=s*.873
        g.box(E,(x,-2.678,4.935),(.208,1.325,.175),.025,.009)
        g.box(E,(x,-2.35,4.563),(.163,.164,.728),.013)
        g.beam(E,(x,-2.454,3.73),(x,-3.25,4.968),.133,.136,.01)
    g.pipe(E,[(.06,-2.06,4.25),(.06,-2.06,4.73),(.06,-2.94,4.825),(.06,-2.94,5.12)],.076,.135)
    if not g.far:
        g.cyl(D,(.06,-2.466,4.772),Y,.136,.266,12)
        g.box(E,(.06,-2.47,4.877),(.199,.21,.116),.024,.007)
        g.pipe(E,[(-1.52,-3.05,5.11),(-1.52,-3.05,4.82),(-1.84,-3.05,4.82),(-1.84,-3.05,2.98)],.047,.095)
        g.cyl(E,(-1.84,-3.05,2.72),Z,.138,.677,18)
        g.cyl('glass',(-1.84,-3.05,2.722),Z,.147,.397,18)
        g.cyl(D,(-1.84,-3.05,2.32),Z,.116,.215,16)
        g.cyl(E,(-1.5,-3.052,6.329),Z,.123,.133,g.n(24,10,6))
        g.cyl(ST,(-1.5,-3.052,6.397),Z,.152,.038,g.n(24,10,6))
        g.cyl(D,(1.829,-3.052,6.31),Z,.104,.141,g.n(20,8,6))


def _services(g):
    # South-facing marshalling cabinet, split filter and maintenance ladder.
    g.box(E,(-.378,-2.561,2.33),(.79,.36,1.35),.049)
    g.box(I,(-.378,-2.754,2.33),(1.082,.481,1.518),.05,.014)
    g.box(D,(-.378,-2.997,2.33),(1.028,.043,1.45),.02,.006)
    g.box(E,(-.378,-3.019,2.33),(1.004,.049,1.426),.025,.007)
    g.box(D,(-.378,-2.772,3.114),(1.168,.605,.068),.025,.009)
    g.box(I,(-.4,-3.051,2.181),(.719,.228,.023),.013,.005,u=X,v=Z)
    if not g.far:
        for x in (-.611,-.214):
            _meter(g,(x,-3.073,2.786),X,Z,.156)
        for j,k in enumerate(('red','yellow','green')):
            p=V((-.705+j*.173,-3.051,2.465))
            g.cyl(K,p,Y,.044,.04,12)
            g.cyl(k,p-.023*Y,Y,.031,.025,12,.005)
        g.pipe(ST,[(.043,-3.032,2.53),(.043,-3.109,2.53),(.043,-3.109,2.24),(.043,-3.032,2.24)],.017,.029)
        for i in range(6):
            g.box(D,(-.385,-3.049,1.75+.044*i),(.736,.039,.018),.006)
    p=V((-1.301,-2.89,2.667))
    g.cyl(E,p,Z,.211,1.526,g.n(28,12,6),.024)
    for s in (-1,1):
        g.beam(E,(-.793,-2.417,2.667+.461*s),p+.461*s*Z,.094,.09)
        if not g.far:
            g.rim(ST,p+.461*s*Z,Z,.225,.021,.068,20)
            g.cyl(E,p+s*.747*Z,Z,.251,.087,20,.009)
            g.bolts(p+s*.798*Z,Z*s,.212,10,.016,.026)
    g.pipe(E,[(-1.3,-2.89,3.36),(-1.3,-2.89,3.89),(-1.3,-2.037,3.89),(-.96,-2.037,3.89)],.053,.116)
    g.pipe(E,[(-1.3,-2.89,1.95),(-1.3,-2.89,1.43),(-1.3,-1.731,1.43),(-.93,-1.731,1.43)],.048,.1)
    for x in (.45,1.002):
        g.box(ZN,(x,-2.871,2.509),(.061,.079,4.067),.009)
        for z in (1.49,2.845,4.159):
            g.box(E,(x,-2.605,z),(.065,.59,.064))
    for j in range(g.n(14,14,8)):
        z=.656+(j*(.276 if not g.far else .48))
        if g.far:g.box(ZN,(.726,-2.871,z),(.551,.04,.047))
        else:g.cyl(ZN,(.726,-2.871,z),X,.024,.565,g.n(12,6,4))


def _flange(g,c,a,r):
    c=V(c)
    if not g.hi:
        g.cyl(E,c,a,2.04*r,1.53*r,10)
        return
    profile=[(-.96,1.07),(-.73,1.22),(-.65,1.96),(-.55,2.04),
             (-.12,2.04),(-.08,1.79),(.08,1.79),(.12,2.04),
             (.55,2.04),(.65,1.96),(.73,1.22),(.96,1.07)]
    g.turn(E,c,a,[(t*r,b*r) for t,b in profile],24)
    g.cyl(R,c,a,1.91*r,.172*r,24)
    for s in (-1,1):
        g.bolts(c+s*.72*r*a,a,1.61*r,6,.217*r,.29*r)


def _wheel(g,p,a,r=.123):
    # Valve handwheel shaft, boss and six cast spokes.
    p=V(p)
    u,v,a=_basis(a)
    g.cyl(ST,p+.094*a,a,.024,.223,12)
    g.cyl(T,p+.046*a,a,.063,.109,12)
    hub=p+.187*a
    g.cyl('red',hub,a,.037,.043,12)
    g.rim('red',hub,a,r,.016,.019,g.n(28,12,6))
    for i in range(3):
        radial=u*cos(i*pi/3)+v*sin(i*pi/3)
        g.line('red',hub-(r-.009)*radial,hub+(r-.009)*radial,.0077,6)
    if g.hi:g.cyl(ST,hub+.023*a,a,.019,.021,6)


def _saddles(g):
    # Each lifting eye has an open bore, welded foot and gusseted shoulders.
    for s in (-1,1):
        for y in (-1.952,2.588):
            center=V((1.101*s,y,4.496))
            g.box(E,center-Z*.145,(.234,.398,.083),.029,.009)
            g.box(E,center-Z*.098,(.092,.264,.055),.008)
            if g.hi:
                g.turn(E,center,X,[(-.042,.12),(-.036,.13),(.036,.13),(.042,.12),
                                   (.042,.069),(.034,.062),(-.034,.062),(-.042,.069)],28,True)
            else:g.rim(E,center,X,.13,.068,.078,g.n(28,12,8))
            if g.hi:
                for h in (-1,1):
                    g.beam(E,center+Y*h*.159-Z*.134,center+Y*h*.09-Z*.022,.051,.042,.006)
    if g.far:return
    # Bolted tap-changer cover, pressure vent, and the small sensor sockets.
    g.cyl(E,(.058,2.696,4.368),Z,.302,.142,g.n(36,12,8),.012)
    g.bolts((.058,2.696,4.451),Z,.248,12,.019,.033)
    g.cyl(AL,(.058,2.696,4.514),Z,.162,.168,g.n(28,10,6),.012)
    g.turn(T,(.058,2.696,4.591),Z,[(0,.211),(.032,.211),(.086,.143)],g.n(28,10,6))
    g.pipe(E,[(.058,2.74,4.482),(.058,3.46,4.482),(.058,3.46,3.965),
              (.058,3.46,1.648),(.058,3.09,1.648)],.048,.124)
    for z in (1.976,3.608):
        g.box(E,(.058,3.281,z),(.076,.332,.072))
        g.cyl(ZN,(.058,3.46,z),Z,.075,.072,12)
    for y in (-1.787,.033,2.176):
        g.cyl(E,(.054,y,4.365),Z,.082,.137,12)
        g.cyl(ST,(.054,y,4.445),Z,.058,.058,6)
    if g.hi:
        for i in range(4):
            x=-.91+i*.198
            g.cyl(ST,(x,2.845,4.369),Z,.057,.127,14)
            g.cyl(CU,(x,2.845,4.443),Z,.045,.033,6)
        for s in (-1,1):
            for y in (-1.79,.28,2.483):
                p=V((1.282*s,y,1.729))
                g.box(E,p,(.276,.248,.084),.018,.005)
                g.beam(E,p+X*s*.102-Z*.032,p-X*s*.058-Z*.22,.062,.072,.004)


def _plumbing(g):
    # Conservator expansion elbow, sight glass and relay line.
    if not g.far:
        g.pipe(E,[(-1.666,-3.02,5.944),(-1.666,-3.02,6.459),
                  (-1.666,-2.38,6.459),(-1.666,-2.38,5.292),
                  (-1.666,-2.38,4.694),(-1.156,-2.38,4.694),
                  (-1.156,-1.829,4.694),(-1.156,-1.829,4.261)],.035,.103)
        for x in (-1.666,-1.156):
            y=-2.38 if x< -1.4 else -1.829
            _flange(g,(x,y,4.899 if x< -1.4 else 4.432),Z,.035)
        g.box(E,(-1.668,-2.568,5.565),(.065,.508,.061))
        g.cyl(ST,(-1.666,-2.38,5.565),Z,.054,.063,10)
        for y in (-2.704,-2.237):
            _flange(g,(.06,y,4.772-.108*(y+2.466)),Y,.074)
        for z in (1.43,3.89):
            _flange(g,(-1.30,-2.653,z),Y,.048)
            _wheel(g,(-1.302,-2.511,z),-X,.118)
        # Lower draw-off, capped spout and its support against the tank.
        g.pipe(E,[(-.286,-1.95,1.342),(-.286,-2.693,1.342),
                  (-.286,-2.693,.813),(-.286,-2.933,.813)],.067,.13)
        _flange(g,(-.286,-2.693,1.219),Z,.067)
        g.cyl(E,(-.286,-2.693,1.031),Z,.12,.176,g.n(24,10,6),.012)
        _wheel(g,(-.286,-2.79,1.031),-Y,.147)
        g.cyl(D,(-.286,-2.923,.813),Y,.097,.077,10)
        # Breather bracket, visible guard rods and collector bowl.
        g.box(E,(-1.576,-3.035,3.365),(.591,.086,.074))
        g.cyl(ZN,(-1.84,-3.05,3.365),Z,.076,.08,12)
        for z in (2.491,2.946):
            g.cyl(ZN,(-1.84,-3.05,z),Z,.156,.045,g.n(24,10,6))
        if g.hi:
            for j in range(6):
                x=-1.84+.15*cos(j*pi/3)
                y=-3.05+.15*sin(j*pi/3)
                g.cyl(ST,(x,y,2.717),Z,.0085,.487,8)
            g.cyl(CU,(-1.84,-3.05,2.192),Z,.044,.063,6)
            for z in (3.97,4.49):
                g.cyl(ZN,(-1.84,-3.05,z),Z,.063,.066,16)
            for x in (-1.97,1.97):
                g.cyl(E,(x,-3.052,6.306),Z,.083,.124,16)
                g.cyl(ST,(x,-3.052,6.389),Z,.056,.079,6)
            for s in (-1,1):
                # Tank strap shoes and end scale index strip.
                for side in (-1,1):
                    g.box(E,(s*.872,-3.055+side*.311,5.019),(.142,.188,.176),.01)
                    g.cyl(ST,(s*.872,-3.055+side*.355,5.128),Z,.035,.075,6)
                z=5.64
                x=s*2.198
                g.box(D,(x,-2.736,z),(.066,.067,.582),.013,.007)
                g.cyl('glass',(s*2.237,-2.736,z),Z,.025,.492,14)
                g.cyl('yellow',(s*2.24,-2.736,z-.129),Z,.027,.207,14)
                for d in [-.266,.266]:
                    g.cyl(ST,(s*2.226,-2.736,z+d),Z,.054,.075,16)
    # Legs below the oil vessel form a triangulated truss at each end.
    for x in (-.872,.872):
        g.box(E,(x,-2.338,4.345),(.28,.294,.085),.015)
        g.beam(E,(x,-2.35,4.371),(x,-3.12,4.97),.093,.102)
        if not g.far:
            for side in (-1,1):
                g.cyl(ST,(x+side*.104,-2.322,4.398),Z,.023,.052,6)


def _cabinet_details(g):
    # Rain edge, lock, hinge barrels and a small pilot strip. Preserve
    # the centre of the ivory inset for the station ID added at assembly.
    g.box(D,(.726,-2.976,.355),(.858,.469,.203),.034,.009)
    if g.far:return
    for i in range(8):
        g.box(ZN,(.726,-3.164+.051*i,.455),(.81,.017,.016))
    for s in (-1,1):
        x=.726+.276*s
        g.box(ZN,(x,-2.871,.469),(.135,.142,.064),.016,.005)
        g.box('yellow',(x,-2.871,4.423),(.068,.085,.19),.012)
        g.pipe(ZN,[(x,-2.871,4.508),(x,-2.871,4.695),(x,-2.435,4.695),
                   (x,-2.435,4.274)],.029,.089,g.n(14,8,5))
        g.box(E,(x,-2.435,4.326),(.139,.162,.064),.016)
        for z in (1.488,2.848,4.157):
            g.box(ZN,(x,-2.882,z),(.113,.101,.119),.011)
            g.cyl(ST,(x,-2.944,z),Y,.024,.034,6)
    for z in (1.79,2.32,2.836):
        g.cyl(ST,(-.886,-3.04,z),Z,.029,.149,10)
        g.box(D,(-.868,-3.027,z),(.102,.055,.097),.009)
    g.cyl(ST,(.04,-3.046,2.09),Y,.042,.04,12)
    g.box(K,(.04,-3.069,2.09),(.012,.012,.044))
    g.box(D,(-.072,-3.045,2.468),(.232,.027,.088),.01)
    g.box('screen',(-.072,-3.066,2.468),(.188,.018,.051))
    for z in (1.76,2.93):
        g.box(D,(-.382,-2.661,z),(1.128,.116,.085))
    for i in range(3):
        x=-.802+i*.116
        g.cyl(R,(x,-2.719,1.54),Z,.04,.135,8)
        g.pipe(R,[(x,-2.719,1.55),(x,-2.719,1.146-.084*i),
                  (x,-2.488,1.04-.084*i),(x,-2.154,1.04-.084*i),
                  (x,-2.154,.467)],.022,.092,10 if g.hi else 6)
    # Secondary mechanism/control box and conduits on the north end.
    g.box(E,(-.533,3.345,2.338),(.778,.454,1.237),.051,.016)
    g.box(D,(-.533,3.579,2.338),(.762,.035,1.19),.021,.007)
    g.box(I,(-.533,3.612,2.338),(.726,.051,1.158),.024,.009)
    g.box(E,(-.533,3.361,2.981),(.853,.628,.078),.02,.007)
    g.box('glass',(-.533,3.64,2.573),(.508,.029,.273),.014,.003)
    g.pipe(ZN,[(-.533,3.302,2.936),(-.533,3.302,3.817),(-.533,3.076,3.817)],.045)
    g.pipe(D,[(-.672,3.354,1.87),(-.672,3.354,.68),(-.672,3.017,.68),(-.672,3.017,.415)],.039)
    if not g.hi:return
    for y in (-3.116,-2.978):
        for x in (.594,.858):
            g.cyl(ST,(x,y,.463),Z,.025,.028,6)
    for x in (-.727,-.071):
        for z in (2.105,2.257):
            g.cyl(ST,(x,-3.065,z),Y,.011,.016,8)
    for i in range(5):
        g.box(I,(-.144+.033*i,-3.076,2.46+.003*i),(.017,.003,.017+.006*i))
    for i in range(6):
        g.box(D,(-.533,3.646,1.917+.054*i),(.562,.04,.024),.007)
    for x in (-.869,.079):
        g.cyl(ST,(x,-3.046,3.006),Y,.016,.014,6)
    # Door conduit clips, tinned earth straps and tank terminal lugs.
    for s in (-1,1):
        x=s*1.075
        g.pipe(CU,[(x,-2.261,1.938),(x,-2.566,1.941),(x,-2.567,.82),
                   (x,-2.295,.82),(x,-2.295,.473)],.017,.069,10)
        g.box(D,(x,-2.403,1.938),(.159,.218,.114),.016)
        g.cyl(CU,(x,-2.522,1.938),Y,.036,.053,6)
        for z in (1.518,1.76):
            g.box(E,(x,-2.439,z),(.056,.298,.031))
            g.cyl(ST,(x,-2.568,z),Z,.029,.038,10)
    # South-face lift brackets with a punched eye in the outer edge.
    for x in (-.855,.216):
        g.box(E,(x,-2.556,3.566),(.12,.229,.14),.009)
        g.rim(E,(x,-2.689,3.566),X,.099,.052,.06,24)


def _extras(g):
    _saddles(g)
    _plumbing(g)
    _cabinet_details(g)


def build(root,mat,lod=0):
    """Create a single transformer in the supplied root's local coordinates."""
    if lod not in (0,1,2):
        raise ValueError('lod must be 0, 1 or 2')
    objects=[]
    for label,emit in (('Catchment',_pit),('Tank',_tank),('Coolers',_radiator),
                       ('Bushings',_bushings),('Conservator',_vessel),
                       ('Instruments',_services),('Fittings',_extras)):
        batch=_Batch(lod)
        emit(batch)
        objects.append(batch.finish(root,mat,label))
    return objects
