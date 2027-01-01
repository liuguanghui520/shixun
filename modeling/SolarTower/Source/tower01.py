"""CSP Tower 01 | independent, local metre geometry, +Z up, -Y entrance.
The closed profile loft helpers are adapted from the project's yard03 module.
No dependence on Station03, file I/O, operator context or scene transforms.
"""
from math import sin, cos, pi, tan, radians
from mathutils import Vector as V, geometry
import bpy

X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
TAU=PI2=2*pi
C, I, D, T = 'concrete', 'ivory', 'slate', 'teal'
JN, ZN, ST, AL = 'jacket', 'zinc', 'steel', 'aluminium'
K, G, H, YL = 'black', 'grille', 'glass', 'yellow'
# The south face is planar up to the perimeter of this blank panel.
SIGN = (0.0, -16.20, 7.60)
SIGN_SIZE = (7.8, 1.4)
RECEIVER = (223.0, 241.0, 9.0)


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
        # Average offsets, not absolute elevations, to keep the 247 m mast exact.
        ref=self.pts[row[0]]
        mid=self.ring([ref+sum((self.pts[i]-ref for i in row),V())/len(row)])[0]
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

    def finish(self,root,mat,label):
        name='CSP_Tower_L%d_'%self.lod+label
        me=bpy.data.meshes.new(name)
        me.from_pydata(self.pts,[],self.faces)
        for key in self.keys:me.materials.append(mat(key))
        me.polygons.foreach_set('material_index',self.ids)
        me.polygons.foreach_set('use_smooth',self.smooth)
        me.uv_layers.new(name='UVMap').data.foreach_set('uv',[s for p in self.uv for s in p])
        me.update()
        me.set_sharp_from_angle(angle=radians(50))
        ob=bpy.data.objects.new(name,me)
        ob.parent=root
        bpy.context.collection.objects.link(ob)
        return ob

def _r(a):
    return V((sin(a), -cos(a), 0))


def _t(a):
    return V((cos(a), sin(a), 0))


def _p(a, r, z, dx=0):
    return _r(a)*r+Z*z+_t(a)*dx


def _panel(b,k,a,r,z,w,d,h,x=0,corner=0,edge=0):
    b.box(k,_p(a,r,z,x),(w,d,h),corner,edge,_t(a),-_r(a),n=b.n(2,0,0))


def _drum(b,k,r,bottom,top,n=None,e=0):
    b.cyl(k,Z*((bottom+top)*.5),Z,r,top-bottom,n or b.n(96,48,24),e)


def _hoop(b,k,r,z,h,depth=.12,n=None):
    b.rim(k,Z*z,Z,r,depth,h,n or b.n(96,48,24))


def _rail(b,r,z,count=36,colour=YL):
    """Rolled toe board, two continuous rails and anchored standards."""
    n=b.n(96,48,24)
    if not b.far:
        _hoop(b,D,r+.034,z+.079,.164,.057,n)
    for h in ((.55,1.08) if not b.far else (1.04,)):
        if b.hi:
            b.turn(colour,(0,0,0),Z,
                   [(z+h+.034*sin(TAU*i/6),r+.034*cos(TAU*i/6)) for i in range(6)],n,True)
        else:
            _hoop(b,colour,r+.044,z+h,.078,.081,n)
    posts=b.n(count,24,8)
    for i in range(posts):
        a=TAU*i/posts
        _panel(b,colour,a,r,z+.522,.060 if b.hi else .085,.071,1.112)
        if b.hi:
            _panel(b,ZN,a,r,z+.025,.152,.149,.058)


def _bank(b,a,r,z,w,h,x=0,window=False):
    """Inset dark reveal, perimeter frame, mullions or weather blades."""
    _panel(b,D,a,r,z,w,.225,h,x,.042)
    if b.far:return
    _panel(b,H if window else G,a,r+.100,z,w-.144,.083,h-.15,x)
    for side in (-1,1):
        _panel(b,AL,a,r+.133,z+side*(h*.5-.031),w+.02,.151,.071,x)
        _panel(b,AL,a,r+.131,z,.063,.117,h-.098,x+side*(w*.5-.034))
    if window:
        _panel(b,ZN,a,r+.151,z,.052,.079,h-.11,x)
        _panel(b,ZN,a,r+.154,z+.16*h,w-.088,.072,.046,x)
    elif b.hi:
        for j in range(int((h-.17)/.147)):
            b.box(ZN,_p(a,r+.180,z-h*.5+.152+.147*j,x),
                  (w-.108,.152,.039),u=_t(a),v=-_r(a)*cos(.51)+Z*sin(.51))
        _panel(b,D,a,r+.222,z,.055,.074,h-.090,x)


def _plinth(b):
    _drum(b,C,14.18,0,.34,e=.064)
    _drum(b,C,13.31,.314,1.36,e=.098)
    _drum(b,D,12.94,1.321,1.515)
    _drum(b,C,12.79,1.48,2.27,e=.082)
    if not b.far:
        for i in range(32):
            a=i*TAU/32
            if cos(a)>.68:continue
            _panel(b,C,a,12.91,1.139,.62,.662,1.62,corner=.048,edge=.019)
            if b.hi:
                _panel(b,ZN,a,13.015,1.981,.501,.482,.085)
                b.cyl(ST,_p(a,13.041,2.058),Z,.131,.106,6)
                b.cyl(ZN,_p(a,13.041,2.124),Z,.075,.079,12)

    # Offset enclosure wings and raised centre bay. The steel front faces south.
    b.box(C,(0,-12.41,.144),(31.22,9.28,.288),.316,.044)
    b.box(I,(0,-11.145,3.648),(29.72,6.11,6.83),.112,.033)
    b.box(D,(0,-11.145,.628),(29.94,6.25,.728),.091)
    b.box(D,(0,-11.145,7.081),(30.066,6.469,.321),.135)
    b.box(AL,(0,-11.145,7.305),(30.16,6.616,.163),.12,.038)
    b.box(I,(0,-13.19,4.556),(11.02,5.62,8.68),.116,.041)
    b.box(D,(0,-13.19,8.921),(11.34,5.918,.311),.091)
    b.box(JN,(0,-13.19,9.137),(11.554,6.126,.171),.125,.029)
    # Apron and shutter. Triangular ramp ends keep the front contact at z=0.
    # Cast-in apron with longitudinal fall toward the south.
    row=[(-20.48,0),(-16.052,0),(-16.052,.312),(-16.896,.312),(-20.48,.036)]
    rows=[b.ring(V((x,y,z)) for y,z in row) for x in (-3.82,3.82)]
    b.loft(C,rows)
    b.box(D,(0,-16.042,3.051),(6.33,.227,5.68),.033)
    b.box(ZN,(0,-16.145,3.0),(5.944,.102,5.392))
    b.box(D,(0,-16.703,6.049),(7.924,1.88,.214),.115,.031)
    b.box(AL,(0,-16.731,6.184),(8.083,1.924,.121),.074)
    b.box(D,(0,-16.047,SIGN[2]),(8.073,.174,1.62),.045)
    b.box(T,(0,-16.145,SIGN[2]),(SIGN_SIZE[0],.11,SIGN_SIZE[1]),.035)
    if not b.far:
        for s in (-1,1):
            b.box(AL,(s*3.063,-16.183,3.076),(.184,.144,5.719),.021)
            b.beam(ZN,(s*3.22,-16,5.101),(s*3.22,-17.344,5.980),.113,.102)
            b.box('light',(s*2.24,-17.186,5.93),(1.82,.157,.069),.021)
            b.box(D,(s*4.289,-16.05,3.14),(.29,.228,5.91),.041)
            for z in (1.64,3.152,4.66):
                _panel(b,H,0,16.174,z,.203,.042,1.365,s*4.289)
            b.box(D,(s*5.216,-16.031,4.594),(.24,.145,8.467))
        b.box(K,(0,-16.203,.352),(5.982,.152,.089))
        b.box(D,(0,-16.255,5.764),(6.374,.422,.385),.066,.048)
        b.box(D,(0,-16.201,3.598),(5.874,.091,.549))
        for i in (-2,-1,0,1,2):
            b.box(H,(1.144*i,-16.247,3.598),(1.041,.045,.388),.018)
        if b.hi:
            for i in range(37):
                z=.437+.142*i
                if abs(z-3.598)>.305:b.box(AL,(0,-16.202,z),(5.973,.049,.037),.009)
            for x in (-3.586,3.586):
                b.cyl(D,(x,-16.70,.385),Z,.226,.181,16,.017)
                b.cyl(YL,(x,-16.70,.898),Z,.119,1.081,18,.055)
                for z in (.613,1.012,1.318):
                    b.cyl(K,(x,-16.70,z),Z,.123,.113,18)
            b.box(D,(3.406,-16.033,1.553),(.273,.15,.472),.023)
            for z,m in ((1.65,'green'),(1.474,'red')):
                b.cyl(m,(3.406,-16.106,z),Y,.052,.093,12,.01)
    for s in (-1,1):
        a=s*pi*.5
        for x in (7.05,10.096,13.142):
            _bank(b,0,14.225,5.348,2.576,1.578,x*s,True)
            _bank(b,0,14.262,2.633,2.474,2.259,x*s)
        _bank(b,a,14.90,4.459,4.76,2.604,-s*11.145)
        _bank(b,pi,-8.046,3.973,3.04,3.328,s*12.56)
        if b.far:continue
        # Staff door on each return wall. Frame overlaps the stone skirting,
        # clear of the upper intake and the public south sign.
        x=-s*10.276
        _panel(b,D,a,14.952,1.537,1.404,.262,2.554,x,.019)
        _panel(b,T,a,15.077,1.481,1.21,.107,2.322,x,.016)
        _panel(b,ST,a,15.122,.542,1.155,.043,.322,x)
        _panel(b,K,a,15.131,2.039,.837,.066,.679,x,.022)
        _panel(b,H,a,15.156,2.039,.718,.058,.556,x)
        _panel(b,AL,a,15.106,2.901,1.821,.591,.098,x,.031)
        _panel(b,'light',a,15.146,2.837,.861,.153,.041,x)
        if b.hi:
            _panel(b,D,a,15.152,1.369,.118,.068,.333,x+.476,.017)
            b.pipe(ST,[_p(a,15.157,1.415,x+.478),_p(a,15.242,1.415,x+.478),
                       _p(a,15.242,1.415,x+.313),_p(a,15.119,1.415,x+.313)],
                   .018,.028,10)
            for z in (.552,1.451,2.422):
                b.cyl(ZN,_p(a,15.134,z,x-.61),Z,.031,.208,12,.006)
            # Two compact disconnect enclosures with visible gland conduits.
            for dx in (.0,.583):
                d=-s*(12.601+dx)
                _panel(b,D,a,15.019,1.725,.513,.379,.889,d,.037,.013)
                _panel(b,ZN,a,15.216,1.725,.477,.035,.812,d,.011)
                _panel(b,AL,a,15.061,2.181,.577,.47,.036,d,.031)
                b.cyl('green',_p(a,15.233,1.888,d),_r(a),.036,.061,12)
                b.cyl(K,_p(a,15.229,1.627,d),_r(a),.066,.085,12)
                _panel(b,'red',a,15.283,1.627,.048,.051,.112,d)
                for off in (-.118,.118):
                    b.cyl(ZN,_p(a,15.093,.818,d+off),Z,.035,1.132,10)
                    b.cyl(D,_p(a,15.093,1.219,d+off),Z,.057,.151,10)
        b.box(T,(s*10.20,-14.24,6.685),(9.341,.143,.23))
        for dx in (5.646,8.579,11.622,14.646):
            b.box(I,(s*dx,-14.285,3.714),(.18,.298,5.803),.016)
        # Downpipe between roof and footing, inspection collars.
        b.cyl(ZN,(s*14.659,-14.472,3.787),Z,.088,7.016,b.n(14,7,5))
        if b.hi:
            for z in (1.04,3.213,5.55,6.837):
                b.cyl(ST,(s*14.659,-14.472,z),Z,.105,.086,14)
                b.box(D,(s*14.659,-14.345,z),(.182,.293,.063))
            for k in range(9):
                b.box(ZN,(s*(5.75+k*1.023),-11.18,7.404),(.038,6.478,.067))
    if b.hi:
        for k in range(11):
            b.box(AL,(k*.984-4.92,-13.2,9.240),(.036,5.932,.056))


def _radius(z):
    return 12.50-4.95*z/195


def _shaft(b):
    # Slip-form lifts. Reveal the cold joints in the shell profile, without
    # superimposed translucent strips, so silhouettes stay clean at grazing angles.
    contour=[(1.992,_radius(1.992))]
    if b.hi:
        for j in range(1,65):
            z=3*j
            # Put both lips above the hard-edge threshold. Interpolating a
            # shallow bevel across an entire lift gives a false ribbed silhouette.
            contour += [(z-.012,_radius(z-.012)),(z-.006,_radius(z)-.010),
                        (z+.006,_radius(z)-.010),(z+.012,_radius(z+.012))]
    contour.append((195,_radius(195)))
    b.turn(C,(0,0,0),Z,contour,b.n(120,72,36))
    for z in (10.50,190.5):
        _hoop(b,C,_radius(z)+.112,z,.38,.252)
    # The tall, sparse paired stair windows are on two opposing landings.
    for i in range(20):
        z=13.48+i*9
        for a in (pi/6,pi*7/6):
            if b.far:
                _panel(b,D,a,_radius(z)+.012,z,1.43,.207,2.72)
            else:
                _bank(b,a,_radius(z)+.018,z,1.429,2.72,0,True)
                _panel(b,C,a,_radius(z)+.079,z-1.445,1.667,.529,.170)
                if b.hi:
                    _panel(b,I,a,_radius(z)+.055,z+1.448,1.709,.477,.177)
                    for s in (-1,1):
                        _panel(b,C,a,_radius(z)+.010,z,.146,.351,2.78,.773*s)
        if not b.far and i%3==1:
            for a in (pi*.74,pi*1.74):
                _bank(b,a,_radius(z)+.006,z,.925,1.317)
    if not b.far:
        for a in (pi*.45,pi*1.45):
            b.line(ZN,_p(a,_radius(2)+.087,2),_p(a,_radius(194)+.087,194),
                   .097,b.n(12,6,5))
            for j in range(31):
                z=4.6+j*6
                _panel(b,D,a,_radius(z)+.077,z,.308,.293,.092)
        for i in range(6):
            a=TAU*i/6
            _bank(b,a,_radius(187.16)+.023,187.16,1.688,1.943)
    # Reinforced concrete crown and steel bearing seats.
    b.turn(C,(0,0,0),Z,[(191.48,7.57),(193.29,8.32),(194.956,8.32),(195,8.27)],
           b.n(120,72,36))
    _drum(b,D,8.391,194.93,195.194)
    if b.hi:
        for j in range(24):
            a=j*TAU/24
            b.beam(C,_p(a,7.456,190.871),_p(a,8.2,193.986),.65,.492,.036,_t(a))
            _panel(b,ZN,a,8.28,194.944,.911,.171,.311)


FLOORS=(195.6,201.8,208.0,214.2,220.4)


def _frame(b):
    # Hollow silhouette through the outer bents. The enclosed riser and lift
    # core is a separate piece so that air gaps remain visible at long range.
    _drum(b,D,3.64,194.99,221.61,b.n(36,24,12))
    for i,z in enumerate(FLOORS):
        r=(10.77,10.03,10.03,10.03,10.46)[i]
        _drum(b,ZN,r,z-.26,z,b.n(96,48,24),.038)
        _hoop(b,D,r+.029,z-.311,.442,.159)
        if not b.far:
            _hoop(b,AL,r+.075,z-.512,.068,.239)
        if i<4:
            _rail(b,r-.138,z)
        if not b.far:
            for j in range(12):
                a=j*TAU/12
                b.beam(ST if b.hi else ZN,_p(a,3.48,z-.378),_p(a,r-.029,z-.378),.267,.391)
                if b.hi:
                    b.beam(ZN,_p(a,3.52,z-.567),_p(a,r-.07,z-.567),.427,.068)
                    _panel(b,D,a,8.07,z-.039,.881,.889,.257)
    for j in range(12):
        a=(j+.5)*TAU/12
        _panel(b,ZN,a,8.034,207.926,.536,.594,25.71)
        if b.hi:
            for u in (-.289,.289):
                _panel(b,ST,a,8.034+u,207.925,.751,.071,25.705)
            b.beam(D,_p(a,7.357,192.048),_p(a,10.138,195.356),.471,.479,.035,_t(a))
        else:
            b.beam(D,_p(a,7.357,192.048),_p(a,10.138,195.356),.494,.498)
        if b.far:
            for i in (0,2):
                b.beam(ST,_p(a,8.04,FLOORS[i]),_p(a+pi/6,8.04,FLOORS[i+2]-.21),.323)
            continue
        for i,z in enumerate(FLOORS[:-1]):
            for s in (-1,1):
                if s<0 and (j+i)%2==0:continue
                r=7.812 if s<0 else 8.183
                a1,a2=(a,a+pi/6) if s>0 else (a+pi/6,a)
                p,q=_p(a1,r,z-.056),_p(a2,r,z+5.968)
                b.beam(ZN,p,q,.193,.240,along=_r(a+pi/12))
                if b.hi:
                    b.beam(ST,p+_r(a+pi/12)*.099,q+_r(a+pi/12)*.099,
                           .042,.301,along=_r(a+pi/12))
            _panel(b,D,a,8.081,z+.342,.694,.761,.723)
            if b.hi:
                for dx in (-.226,.226):
                    for dz in (.161,.532):
                        b.cyl(ST,_p(a,8.481,z+dz,dx),_r(a),.052,.081,6)
    # Pressure vessels, service risers, insulated feed lines and transition bends.
    for j in range(8):
        a=j*TAU/8
        r=5.19
        if b.far and j%2:continue
        if j%2:
            for z in (198.78,211.18):
                b.turn(JN,_p(a,r,z),Z,[(-2.841,.339),(-2.563,.819),(-2.221,1.062),
                    (2.114,1.062),(2.483,.958),(2.787,.622),(2.879,.262)],b.n(20,10,6))
                b.cyl(D,_p(a,r,z-2.817),Z,.686,.874,b.n(16,8,6))
                for dz in (-1.846,1.687):
                    b.cyl(ZN,_p(a,r,z+dz),Z,1.097,.15,b.n(20,10,6))
                b.line(AL,_p(a,r,z+2.529),_p(a,r,z+3.237),.249,b.n(12,8,6))
            if b.hi:
                for z in (202.284,214.685):
                    b.pipe(JN,[_p(a,r,z-.668),_p(a,r,z+2.65),_p(a,3.42,z+2.65)],.327,.606,16)
        else:
            for s in (-1,1):
                rr=.453 if s<0 else .324
                c=_p(a,r,208,s*.831)
                b.cyl(JN,c,Z,rr,25.826,b.n(18,8,5))
                if b.far:continue
                for i in range(4):
                    z=196.713+i*6.2
                    b.cyl(ST,_p(a,r,z,s*.831),Z,rr+.081,.164,b.n(16,8,5))
                    if b.hi:
                        for dz in (.145,1.65,3.05,4.45):
                            b.cyl(AL,_p(a,r,z+dz,s*.831),Z,rr+.016,.067,16)
                        b.pipe(ZN,[_p(a,r+.181,z+3.331,s*.831),_p(a,r+1.12,z+3.331,s*.831),
                                   _p(a,r+1.12,z+1.26,s*.831),_p(a,r+.18,z+1.26,s*.831)],
                               .122,.291,10)


def _headers(b):
    """Two outside pipe chases hung off the shoulder on opposite bents."""
    if b.far:return
    for a in (-pi/6,5*pi/6):
        for x,r,m in ((-.58,.232,T),(.58,.208,'red')):
            # Sweeps enter the core through the first and fourth truss bays.
            b.pipe(JN,[_p(a,3.45,196.752,x),_p(a,8.673,196.752,x),
                       _p(a,8.673,218.869,x),_p(a,3.45,218.869,x)],r,.773,b.n(18,8,4))
            for z in (197.831,204.031,210.231,216.431):
                c=_p(a,8.673,z,x)
                b.cyl(D,c,Z,r+.052,.184,b.n(16,8,5))
                b.cyl(m,c+Z*.276,Z,r+.018,.185,b.n(18,8,5))
                if b.hi:
                    for h in (-.53,.981,2.02):
                        if z+h<=218:b.cyl(ST,c+Z*h,Z,r+.013,.051,18)
                    for h in (-.121,.121):
                        b.cyl(AL,c+Z*h,Z,r+.102,.066,24,.009)
                    for i in range(10):
                        v=_r(i*TAU/10)*(r+.071)
                        b.cyl(ST,c+v,Z,.022,.377,6)
                        b.cyl(ZN,c+v+Z*.162,Z,.032,.048,6)
        for z in (197.831,204.031,210.231,216.431):
            _panel(b,D,a,8.007,z,4.196,.187,.231)
            for dx in (-.58,.58):
                _panel(b,ZN,a,8.333,z,.133,.653,.123,dx)
            if b.hi:
                for s in (-1,1):
                    _panel(b,ZN,a,8.011,z,.382,.201,.522,1.994*s)
                    b.beam(ZN,_p(a,7.98,z-.901,2.052*s),_p(a,8.021,z,1.229*s),.094,.107)
    if not b.hi:return
    # Compact weather hoods and marker lights under alternating landings.
    for j in range(6):
        a=j*TAU/6
        for z in FLOORS[1:]:
            _panel(b,D,a,9.106,z-.339,1.085,.387,.217,corner=.052)
            _panel(b,'light',a,9.106,z-.457,.979,.252,.056,corner=.026)


def _collars(b):
    # Two oven covers set behind the visible tube faces. Borders are restricted
    # to z < 223 and z > 241 so the optical aim height is identical on all LODs.
    _drum(b,K,8.76,221.46,242.09,b.n(96,72,48))
    b.turn(JN,(0,0,0),Z,[(220.33,9.22),(220.62,10.231),(221.862,10.20),
           (222.711,9.722),(222.958,9.482)],b.n(96,48,24))
    b.turn(JN,(0,0,0),Z,[(241.042,9.482),(241.252,9.7),(241.745,9.949),
           (242.497,9.949),(242.785,9.19)],b.n(96,48,24))
    for z,r in ((220.604,10.255),(221.824,10.219),(241.767,9.979),(242.489,9.973)):
        if not b.far:_hoop(b,AL,r,z,.106,.159)
    for z in (222.888,241.103):
        _hoop(b,I,9.613,z,.122,.30)
    if not b.far:
        for j in range(48):
            a=j*TAU/48
            _panel(b,AL,a,10.211,221.224,.044,.068,1.209)
            _panel(b,AL,a,9.941,242.135,.039,.066,.704)
            if b.hi:
                b.beam(AL,_p(a,10.193,221.858),_p(a,9.712,222.737),.042,.055,along=_t(a))
                b.beam(AL,_p(a,9.687,241.242),_p(a,9.949,241.771),.051,.053,along=_t(a))
                for z,r in ((220.875,10.241),(221.619,10.231),(241.981,9.969),(242.332,9.969)):
                    b.cyl(ST,_p(a,r,z),_r(a),.036,.059,6)
    # Panel seams and insulated header joints, accessible from inside.
    for j in range(24):
        a=j*TAU/24
        if not b.far:
            _panel(b,D,a+pi/24,8.861,232,.095,.213,18.155)
            for z in (222.974,241.026):
                b.cyl(D,_p(a,8.839,z),_t(a),.119,2.30,b.n(12,6,4))


def _panels(b):
    # Plane chords of a regular 24-gon. Each tube bites the recessed dark
    # absorber strip. No second glow shell and no emissive crown or targets.
    ap=RECEIVER[2]*cos(pi/24)
    w=2*ap*tan(pi/24)-.041
    for j in range(24):
        a=j*TAU/24
        face=ap-.029 if b.hi else ap
        # Keep the inside strip below both tube end planes to avoid coplanar caps.
        _panel(b,'receiver',a,face-.112,232,w,.224,17.91 if b.hi else 18)
        if b.hi:
            pitch=w/56
            for i in range(56):
                b.cyl('receiver',_p(a,ap-.0204,232,(i-27.5)*pitch),
                      Z,.02033,18,14)
        elif not b.far:
            for i in range(1,8):
                _panel(b,'receiver',a,ap+.004,232,.049,.027,17.987,(i-4)*w/8)


def _roof(b):
    _drum(b,D,9.294,242.72,242.937)
    _drum(b,ZN,9.32,242.915,243.026)
    if not b.far:_rail(b,9.04,243.02,36,ZN)
    _drum(b,I,5.09,242.984,244.106,b.n(48,24,12),.104)
    _drum(b,D,5.195,244.062,244.221,b.n(48,24,12))
    _drum(b,AL,5.239,244.201,244.293,b.n(48,24,12))
    for j in range(4):
        a=j*pi/2+pi/4
        c=_p(a,8.58,0)
        b.cyl(D,c+Z*243.353,Z,.226,.717,b.n(16,8,4))
        b.cyl('red',c+Z*243.956,Z,.142,.512,b.n(18,8,4),.044)
        b.cyl('light',c+Z*244.102,Z,.155,.065,b.n(16,8,4))
        b.cyl(AL,c+Z*244.189,Z,.149,.072,b.n(14,8,4))
        if not b.far:
            b.cyl(ST,c+Z*244.798-_t(a)*.251,Z,.044,3.668,b.n(10,6,4))
            for z in (243.25,243.612):
                b.box(ZN,c+Z*z-_t(a)*.175,(.309,.156,.092),u=_t(a),v=-_r(a))
    if not b.far:
        for j in range(12):
            a=TAU*j/12
            _bank(b,a,5.04,243.572,1.928,.759)
        for j in range(4):
            a=j*pi/2
            _panel(b,JN,a,6.51,243.713,2.56,1.365,1.43,corner=.09,edge=.051)
            _panel(b,D,a,6.51,244.441,2.685,1.521,.118)
            for x in (-.663,.663):
                c=_p(a,6.51,244.549,x)
                b.cyl(K,c,Z,.529,.183,b.n(24,10,6))
                b.rim(ZN,c+Z*.078,Z,.543,.077,.166,b.n(24,10,6))
                if b.hi:
                    for i in range(7):
                        b.box(AL,c+Z*.115,(.912,.026,.058),u=_t(a+pi*i/7),v=-_r(a+pi*i/7))
                    b.cyl(D,c+Z*.136,Z,.160,.129,16)
    # Parked maintenance jib, counterweight, slewing base and short central finial.
    _drum(b,ZN,1.041,244.271,244.682,b.n(32,12,6))
    _drum(b,D,.683,244.651,245.772,b.n(24,10,6))
    b.box(YL,(-2.647,0,245.164),(1.657,1.69,1.194),.097,.056)
    b.box(D,(-3.397,0,245.157),(.299,1.772,1.26),.04)
    for s in (-1,1):
        for z in (244.871,245.764):
            b.box(YL,(2.58,s*.408,z),(10.232,.162,.151),.036)
        for i in range(9):
            b.beam(YL,(-1.989+i*1.063,s*.408,244.88+.884*(i%2)),
                   (-.926+i*1.063,s*.408,245.764-.884*(i%2)),.135)
    for x in (-1.78,.04,3.56,7.56):
        b.box(D,(x,0,245.012),(.197,1.009,.302))
    if not b.far:
        # Parked trolley clear of the roof fans. A real eye is visible under
        # the pair of return sheaves even in silhouette against the cap.
        for i in range(5):
            b.box(YL,(-1.99+2.126*i,0,245.777),(.135,.903,.116))
        b.box(D,(7.524,0,244.801),(.399,1.092,.168),.024)
        for s in (-1,1):
            b.cyl(ST,(7.524,s*.396,244.744),Y,.193,.184,b.n(18,8,6),.014)
            b.line(K,(7.524,s*.298,244.796),(7.531,s*.093,244.169),.026,b.n(8,5,4))
        b.box(YL,(7.531,0,244.138),(.211,.299,.199),.036,.021)
        b.rim(D,(7.531,0,243.961),Y,.155,.053,.091,b.n(18,8,6))
        if b.hi:
            for i in range(8):
                b.beam(YL,(-1.989+i*1.063,.397*(-1)**i,245.737),
                       (-.926+i*1.063,-.397*(-1)**i,245.737),.065,.072)
            b.cyl(D,(1.476,0,245.234),Y,.238,.898,20,.026)
            for s in (-1,1):
                b.cyl(ZN,(1.476,s*.383,245.234),Y,.287,.061,18)
                b.line(K,(1.503,s*.288,245.461),(7.564,s*.288,244.895),.021,8)
            for i in range(12):
                b.cyl(ST,(1.476,-.285+i*.051,245.234),Y,.26,.039,18,.011)
            for a in (pi*.27,pi*1.27):
                _panel(b,D,a,3.583,244.372,1.562,1.853,.213,corner=.092)
                _panel(b,JN,a,3.583,244.50,1.486,1.762,.106,corner=.071,edge=.022)
                for dx in (-.555,.555):
                    _panel(b,ST,a,4.399,244.553,.132,.246,.074,dx)
    _drum(b,ST,.099,245.737,247.0,b.n(14,8,4))
    _drum(b,'red',.179,246.419,246.719,b.n(16,8,4),.028)


def build(root,mat,lod=0):
    """Return new Mesh objects in the supplied root frame. Never alter the root."""
    if lod not in (0,1,2):
        raise ValueError('lod must be 0, 1 or 2')
    result=[]
    for label,make in (('MachineHall',_plinth),('Core',_shaft),
                       ('Transfer',_frame),('Insulation',_collars),
                       ('TubeBank',_panels),('Crown',_roof)):
        batch=_Batch(lod)
        make(batch)
        if make is _frame:
            _headers(batch)
        result.append(batch.finish(root,mat,label))
    return result
