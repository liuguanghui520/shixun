"""CSP Repair 01 | pickup cassette, slew joint and six-axis service arm.

The construction dimensions below are millimetres. Mesh coordinates returned
by build() are metres in each *individual* joint frame. No assembly transforms,
tool meshes, material generation or export belong in this module.
"""
from math import pi, sin, cos
import bpy
from mathutils import Vector as V, geometry

X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
O = V((0,0,0))
W, G, R, B = 'ivory', 'graphite', 'rubber', 'black'
S, A, H, T = 'steel', 'alloy', 'amber', 'teal'
TAU = 2*pi
PITCH = 250.0


def _basis(w):
    if w == X: return Y, Z
    if w == Y: return Z, X
    if w == Z: return X, Y
    u = (X if abs(w.x)<.8 else Y).cross(w).normalized()
    return u, w.cross(u)


def _outline(w,d,r,n):
    if not r or not n:
        return [(-w*.5,-d*.5),(w*.5,-d*.5),(w*.5,d*.5),(-w*.5,d*.5)]
    r = min(r,.495*w,.495*d)
    return [(sx*(w*.5-r)+r*cos(a),sy*(d*.5-r)+r*sin(a))
            for j,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1)))
            for a in ((j+i/n)*pi/2 for i in range(n+1))]


class _Part:
    def __init__(self,lod):
        self.lod=lod
        self.hi=lod==0
        self.far=lod==2
        self.v=[]
        self.f=[]
        self.smooth=[]
        self.tex=[]
        self.keys={}
        self.slots=[]

    def q(self,hi,mid,far):
        return (hi,mid,far)[self.lod]

    def row(self,points):
        start=len(self.v)
        self.v.extend(points)
        return list(range(start,len(self.v)))

    def face(self,m,row,smooth=False,uv=None):
        if uv is None:
            pp=[self.v[i] for i in row]
            normal=geometry.normal(pp)
            a=max(range(3),key=lambda j:abs(normal[j]))
            u,v=(a+1)%3,(a+2)%3
            if normal[a]<0:u,v=v,u
            uv=[(p[u],p[v]) for p in pp]
        self.f.append(tuple(row))
        self.smooth.append(smooth)
        self.slots.append(self.keys.setdefault(m,len(self.keys)))
        self.tex.extend(uv)

    def cap(self,m,row):
        if len(row)<=4:
            self.face(m,row)
            return
        origin=self.v[row[0]]
        c=self.row([origin+sum((self.v[i]-origin for i in row),V())/len(row)])[0]
        for i,j in zip(row,row[1:]+row[:1]):
            self.face(m,(c,i,j))

    def strip(self,m,a,b,smooth,v0=0):
        uv0=0.
        p=self.v
        v1=v0+sum((p[i]-p[j]).length for i,j in zip(a,b))/len(a)
        for i in range(len(a)):
            j=(i+1)%len(a)
            uv1=uv0+.5*((p[a[j]]-p[a[i]]).length+(p[b[j]]-p[b[i]]).length)
            self.face(m,(a[i],a[j],b[j],b[i]),smooth,
                      ((uv0,v0),(uv1,v0),(uv1,v1),(uv0,v1)))
            uv0=uv1
        return v1

    def shell(self,m,rows,smooth=True,loop=False):
        d=0
        for a,b in zip(rows,rows[1:]):
            d=self.strip(m,a,b,smooth,d)
        if loop:
            self.strip(m,rows[-1],rows[0],smooth,d)
        else:
            self.cap(m,rows[0][::-1])
            self.cap(m,rows[-1])

    def revolved(self,m,c,w,profile,n=None,loop=False,phase=0):
        c=V(c)
        u,v=_basis(w)
        n=n or self.q(64,28,12)
        rays=[u*cos(a)+v*sin(a) for a in (phase+TAU*k/n for k in range(n))]
        rows=[self.row(c+w*t+r*rho for r in rays) for t,rho in profile]
        self.shell(m,rows,n>=8,loop)

    def drum(self,m,c,w,r,h,e=0,n=None):
        z=h/2
        e=min(.43*h,.42*r,e)
        if self.hi and e:
            p=[(-z,r-e),(-z+.134*e,r-.5*e),(-z+.5*e,r-.134*e),
               (-z+e,r),(z-e,r),(z-.5*e,r-.134*e),(z-.134*e,r-.5*e),(z,r-e)]
        elif not self.far and e>2:
            p=[(-z,r-e*.6),(-z+e*.6,r),(z-e*.6,r),(z,r-e*.6)]
        else:p=[(-z,r),(z,r)]
        self.revolved(m,c,w,p,n)

    def ring(self,m,c,w,r,bore,h,n=None,e=0):
        z=h/2
        if e and self.hi:
            e=min(e,(r-bore)*.38,h*.38)
            p=[(-z,r-e),(-z+e,r),(z-e,r),(z,r-e),
               (z,bore+e),(z-e,bore),(-z+e,bore),(-z,bore+e)]
        else:p=[(-z,r),(z,r),(z,bore),(-z,bore)]
        self.revolved(m,c,w,p,n,True)

    def case(self,m,rows,u=Y,v=Z,n=None):
        # Sections (centre, width, height, corner radius), normal u cross v.
        n=self.q(7,2,1) if n is None else n
        rings=[self.row(V(c)+x*u+y*v for x,y in _outline(w,h,r,n))
               for c,w,h,r in rows]
        self.shell(m,rings,n>0)

    def block(self,m,c,size,r=0,e=0,u=X,v=Y,n=None):
        c=V(c)
        w,h,l=size
        z=l/2
        n=self.q(4,1,0) if n is None else n
        e=min(z*.82,e,.81*r) if self.hi else 0.
        if e:
            shape=[(-z,e),(-z+.28*e,.29*e),(-z+e,0),(z-e,0),(z-.28*e,.29*e),(z,e)]
        else:shape=[(-z,0),(z,0)]
        self.case(m,[(c+u.cross(v)*a,w-2*d,h-2*d,r-d) for a,d in shape],u,v,n)

    def screw(self,c,w,d=1.0):
        # Captive black socket screw. Its hexagonal mouth is open at the front.
        c=V(c)
        self.drum(B,c-w*(.25*d),w,5.22*d,1.3*d,n=12)
        self.revolved(S,c,w,[(t*d,r*d) for t,r in
            ((-.3,4.3),(.96,4.3),(1.65,3.74),(1.65,2.36),(.13,2.36),(-.3,2.61))],12,True)
        self.ring(G,c+w*(.80*d),w,2.82*d,1.89*d,1.53*d,6)

    def pattern(self,c,w,rad,N,d=1.0,phase=0.):
        u,v=_basis(w)
        for j in range(N):
            a=TAU*j/N+phase
            self.screw(c+(u*cos(a)+v*sin(a))*rad,w,d)

    def link(self,label,root,mat):
        name='Repair_L%d_'%self.lod+label
        me=bpy.data.meshes.new(name)
        me.from_pydata([p*.001 for p in self.v],[],self.f)
        for key in self.keys:me.materials.append(mat(key))
        me.polygons.foreach_set('material_index',self.slots)
        me.polygons.foreach_set('use_smooth',self.smooth)
        layer=me.uv_layers.new(name='UVMap')
        layer.data.foreach_set('uv',[x/PITCH for p in self.tex for x in p])
        me.update()
        me.set_sharp_from_angle(angle=pi*.245)
        obj=bpy.data.objects.new(name,me)
        obj.parent=root
        bpy.context.collection.objects.link(obj)
        return obj


def _base(b):
    # Load-spreading floating deck. Three longitudinal channels and bonded
    # shoes share the same z=0 lower plane above the stamped bed ribs.
    for x in (-415,-12,131):
        b.block(R,(x,-313,3),(88,1088,6),11,1)
        b.block(G,(x,-313,10),(81,1082,10),10,2)
    b.block(G,(-141,-313,19),(681,1154,12),57,3)
    b.block(A,(-141,-313,25.8),(659,1134,5),51,1.5)
    b.block(G,(-141,-313,30.6),(644,1118,6),47,1.6)
    if not b.far:
        for i,x in enumerate((-413,133)):
            b.block(B,(x,-313,34),(77,1085,4),20,1)
            b.block(A,(x,-313,37),(66,1078,6),21,1.7)
            b.block(G,(x,-313,40),(46,1064,3),13,.85)
            for y in (-815,-582,-237,181):
                b.block(B,(x,y,41),(44,78,3),14,1)
                b.block(S,(x,y,43),(38,63,3),12,1)
                if b.hi:
                    b.ring(G,V((x,y,45)),Z,13,8.4,2.8,24,.54)
                    b.drum(S,(x,y,46),Z,9.1,5.8,n=6)
                    b.drum(B,(x,y,49),Z,4.13,1.2,n=6)
        for x in (-301,-202,-103,-4,72):
            b.block(R,(x,-525,34.7),(41,600,4),16,.91)
            if b.hi:
                for j in (-1,0,1):
                    b.block(B,(x+j*11,-525,36.9),(6.8,572,1.3),3,.5,n=2)
        # Low sealed cable chase down one side. No cable bridges a joint.
        b.block(B,(-268,4,34),(186,324,4),24,1.5)
        b.block(G,(-268,4,40),(178,312,10),21,3)
        b.block(A,(-268,4,45),(158,294,3),17,1)
        b.block(G,(-268,4,47),(152,287,3.4),16,1)
        b.block(H,(-268,98,48.9),(104,6,1.6),2,.3)
        if b.hi:
            for s in (-1,1):
                for y in (-122,129):b.screw(V((-268+s*59,y,48.6)),Z,.93)
            for j in range(11):
                b.block(B,(-268,-83+12*j,48.9),(95,5.5,1.8),2.58,.6,n=2)
            for y in (-53,52):
                b.block(R,(-152,y,37),(87,35,10),7,2.6)
                b.block(A,(-163,y,42),(17,42,3.8),4,1)
    # Recessed fixed slewing ring. All of its hardware stays under 60 mm.
    b.drum(B,(0,0,34.8),Z,151,6.5,1.6)
    b.drum(A,(0,0,40.4),Z,147,8,2.3)
    b.drum(G,(0,0,46),Z,144,8,2.2)
    b.drum(S,(0,0,51.2),Z,122.5,5,1)
    b.drum(R,(0,0,54),Z,117,4)
    if b.hi:
        b.pattern(Z*49.8,Z,133.3,12,1.19,pi/12)
        b.ring(B,Z*49.8,Z,125.2,123.8,1.2,96)
    elif not b.far:
        for j in range(8):
            a=j*pi/4
            b.drum(S,(133*cos(a),133*sin(a),51),Z,6,4,n=6)


def _hubcap(b,c,w,r,token=True):
    # c is the joint's outside shell plane. Machined stepped rim, pressure
    # seal, fastener circle and shallow ceramic bezel; all move as one.
    q=r/80
    def at(z):return c+w*(z*q)
    b.drum(B,at(.5),w,76*q,4*q,1*q)
    if b.far:
        b.drum(H,at(2.6),w,70*q,3*q)
        b.drum(G,at(5.08),w,63*q,4*q)
        return
    b.drum(A,at(2.1),w,73*q,2.9*q)
    b.drum(G,at(4.1),w,69.5*q,3.6*q,1.1*q)
    b.ring(H,at(6),w,54.2*q,49.5*q,2*q,e=.61*q)
    b.drum(B,at(5.97),w,49.8*q,1.78*q)
    b.drum(G,at(7),w,45.9*q,3.5*q,1.58*q)
    if b.hi:
        b.ring(S,at(5.81),w,67*q,66*q,.64*q)
        b.ring(B,at(8.63),w,39*q,38*q,.6*q)
        b.pattern(at(5.72),w,60.4*q,8,.833*q,pi/8)
        if token:
            u,v=_basis(w)
            b.block(B,at(8.8),(19*q,44*q,1.61*q),9*q,.48*q,u,v)
            b.block('lens',at(9.51),(11*q,37*q,1.2*q),5*q,.48*q,u,v)
            b.block(T,at(10.2),(5.5*q,26*q,.92*q),2.7*q,.28*q,u,v)
            b.block('light',at(10.6),(2.15*q,17*q,.48*q),q,.13*q,u,v)
        else:
            b.drum(A,at(8.58),w,25*q,1.13*q)
            b.drum(G,at(9.1),w,22*q,1.03*q)


def _slew(b):
    b.drum(G,Z*64,Z,115,16.4,3)
    b.drum(H,Z*73,Z,113.8,4.7,.94)
    b.revolved(W,O,Z,[(74.9,112.6),(81,112.6),(87.3,110.8),(96,103),
                      (102.6,95),(105.5,85.3),(106,73)] if b.hi else
               [(74.8,112.5),(88,110.5),(105.9,88)])
    if not b.far:
        b.drum(G,Z*105.26,Z,77.5,3.55,1.46)
        b.drum(A,Z*106.45,Z,65.1,1.34,.53)
        if b.hi:
            b.ring(B,Z*69.1,Z,115.38,113,1.60)
            b.ring(G,Z*106.94,Z,55,48,1.49)
            b.pattern(Z*106.92,Z,37,6,.62)
            # An inset azimuth window occupies only the front sector.
            b.block(G,(0,111.4,72.2),(36,10,4.91),3,1,u=X,v=Z)
            b.block(T,(0,113.72,72.2),(29,6.6,1.3),2,.55,u=X,v=Z)
            b.block('light',(0,114.44,72.2),(22,2.9,.69),1,.24,u=X,v=Z)
    # The swept saddle moves outboard under the wrist return tunnel. Beyond
    # z=114, every point is at least 94 mm away from the local centreline.
    sections=[(72,-81,137,84,32),(78,-84,154,99,38),(89,-95,165,95,39),
              (99,-105,166,86,35),(109,-120,162,61,29),
              (115,-123,156,54,25),(135,-125,132,51,23),
              (146,-122,123,45,21),(159,-117,116,39,17),
              (178,-114,117,35,16),(194,-114,125,35,16),
              (212,-114,135,35,16),(232,-114,148,35,16),
              (253,-114,142,35,16),(266,-114,124,34,16)]
    if b.far:sections=[sections[i] for i in (1,5,9,14)]
    elif not b.hi:sections=[sections[i] for i in (1,3,5,7,9,12,14)]
    b.case(W,[((0,y,z),w,d,r) for z,y,w,d,r in sections],X,Y,b.q(8,3,1))
    b.drum(W,(0,-114.5,264),Y,89.5,38.6,6.6)
    b.drum(G,(0,-134.5,264),Y,81,4,1.2)
    b.drum(S,(0,-136.38,264),Y,60.4,1.78)
    if not b.far:
        b.drum(G,(0,-97.68,264),Y,75,6.52,2)
        b.drum(A,(0,-94.82,264),Y,56,1.46)
        b.drum(B,(0,-94.12,264),Y,53,1.24)
        if b.hi:
            b.pattern(V((0,-94.57,264)),Y,65.4,8,.83,pi/8)
            b.ring(H,(0,-93.51,264),Y,44,41.9,1.01)
            b.drum(G,(0,-93.6,264),Y,39.5,1.35,.49)
        for s in (-1,1):
            b.block(G,(s*53,-114.1,162),(16,56,11),6,2,u=Y,v=Z*s)
    # Engagement pilot lies wholly inside its mating shoulder.
    b.drum(B,(0,-138.62,264),Y,43,3.81)


def _spar(b,y,start,end,scale,hand):
    # Hollow-looking two-piece shell with a waisted central web and paired
    # flush service channels. Generating sections in X keeps the shoulder
    # and elbow tangencies stable across levels of detail.
    h=end-start
    detail=[(0,99,104,37),(.019,116,124,44),(.047,124,134,47),
            (.082,126,137,49),(.136,120,132,46),(.216,113,124,41),
            (.332,106,116,38),(.506,103,111,37),(.674,105,113,38),
            (.795,109,119,40),(.866,115,125,42),(.926,121,129,44),
            (.964,121,128,44),(.987,114,121,41),(1,94,106,39)]
    if b.far:detail=[detail[i] for i in (0,3,7,11,14)]
    elif not b.hi:detail=[detail[i] for i in (0,2,3,5,7,9,11,12,14)]
    # Relieve the inboard face of the shoulder root. The moving skin and
    # instrument rail must never be the interface to the stationary saddle.
    def pocket(t):
        return 18*min(1.,max(0.,(.192-t)/.064)) if hand<0 else 0.
    b.case(W,[((start+h*t,y-.5*pocket(t),0),w*scale-pocket(t),d*scale,r*scale)
              for t,w,d,r in detail])
    if b.far:
        for side in (-1,1):
            b.case(G,[((start+h*t,y+side*(.5*w-.9)*scale-
                         (pocket(t) if side>0 else 0),0),6*scale,22*scale,0)
                      for t,w,_,_ in detail],n=0)
        return
    mid=start+h*.50
    # The two lips follow the narrowing section; chamfered graphite and
    # pearl-white skins are separated by a narrow, inset-looking black line.
    for side in (-1,1):
        for m,out,h2,inset in ((B,0,28,0),(G,1.18,23,3.7)):
            rows=[]
            for t,w,_,_ in detail[2:-2] if b.hi else detail[1:-1]:
                c=1 if .22<t<.79 else .78
                u=start+h*t
                if t<.1:u+=inset
                if t>.9:u-=inset
                gap=pocket(t) if side>0 else 0
                rows.append(((u,y+side*(w*.5-1.82+out)*scale-gap,0),
                             (7.42 if m==B else 8.21)*scale,c*h2*scale,3.05*scale))
            b.case(m,rows,n=b.q(4,1,0))
        if b.hi:
            # Flush captive service screws in the access rail.
            for t,w,_,_ in detail[3:12:2]:
                gap=pocket(t) if side>0 else 0
                b.screw(V((start+h*t,y+side*(w*.5+3.11)*scale-gap,0)),Y*side,.79*scale)
            for t,w,_,_ in (detail[5],detail[9]):
                b.block(A,(start+h*t+9,y+side*(w*.5+2.91)*scale,0),
                        (2.22,16*scale,1.58),1,.32,u=X,v=-Z*side)
        # Narrow status capsule on the outside, never wider than the shell ends.
        if side==hand:
            b.block(B,(mid,y+side*54.5*scale,0),(92*scale,17*scale,4*scale),
                    8*scale,1.52*scale,u=X,v=-Z*side)
            b.block('lens',(mid,y+side*56.51*scale,0),(81*scale,12*scale,2*scale),
                    5*scale,.68*scale,u=X,v=-Z*side)
            b.block(T,(mid,y+side*57.53*scale,0),(66*scale,7*scale,1.15*scale),
                    3*scale,.4*scale,u=X,v=-Z*side)
            if b.hi:
                b.block('light',(mid,y+side*58.11*scale,0),(51*scale,2.3*scale,.6*scale),
                        scale,.22*scale,u=X,v=-Z*side)
        else:
            b.block(H,(mid,y+side*54.56*scale,0),(72*scale,8*scale,3.5*scale),
                    3.6*scale,scale,u=X,v=-Z*side)
    # Recessed inspection covers face upward when the arm is parked. Orient
    # each one to the actual longitudinal taper, including the inverted link.
    k=-hand
    u=V((h*.174,0,-k*2.5*scale)).normalized()
    v=Y*k
    normal=u.cross(v)
    c=V((start+h*.419,y,k*56.75*scale))
    length=.147*h
    b.block(G,c,(length,25*scale,3.08),9*scale,1.04,u,v)
    b.block(A,c+normal*1.49,(length-3.56,21.37*scale,1.46),7*scale,.54,u,v)
    if b.hi:
        for sign in (-1,1):
            b.screw(c+normal*2.07+u*(sign*(length/2-9)),normal,.7)
        for j in range(6):
            origin=c+u*((j-2.5)*(length-37)/6)+normal*2.26
            b.block(B,origin,(2.88,13.24*scale,.81),1.31,.221,
                    u*cos(.196)+v*sin(.196),v*cos(.196)-u*sin(.196),n=3)
    else:
        b.block(B,c+normal*2,(length-22,11*scale,1.66),4,u=u,v=v)


def _upper(b):
    # Shoulder stator sits behind the link. Both outboard caps face -Y.
    b.drum(G,(0,-5,0),Y,90,109,8.1)
    b.drum(A,(0,49.71,0),Y,83,2)
    b.drum(R,(0,51.23,0),Y,77,1.76)
    _hubcap(b,V((0,-59.2,0)),-Y,89)
    _spar(b,0,37,742,1.,-1)
    b.drum(G,(780,0,0),Y,86.2,115,8.09)
    _hubcap(b,V((780,-57.34,0)),-Y,85,False)
    b.drum(B,(780,58,0),Y,81,6)
    b.drum(A,(780,62.4,0),Y,78,4.1,1.1)
    b.drum(S,(780,66.3,0),Y,43,5.8,1.32)
    if b.hi:
        b.ring(G,(780,63.81,0),Y,76.1,70.1,2.1,e=.46)


def _fore(b):
    # Coaxial offset gearbox. No exposed cable crosses the elbow.
    b.drum(R,(0,67.80,0),Y,74,4.32)
    b.drum(G,(0,96.5,0),Y,75.7,57.8,5.2)
    b.drum(H,(0,118,0),Y,76.09,5.9,1)
    b.drum(A,(0,126.13,0),Y,73.72,6.1,1.63)
    b.drum(B,(0,131.13,0),Y,78.9,6.4)
    b.drum(G,(0,190,0),Y,83.4,113,8.9)
    _hubcap(b,V((0,246,0)),Y,82)
    if b.hi:
        for z in (73.3,80.2,87.1,94,100.9,107.8):
            b.drum(B,(0,z,0),Y,76.16,2.65,.65,48)
    _spar(b,190,34,446,.864,1)
    b.drum(G,(449,190,0),X,61.9,99,6.4)
    b.drum(A,(501.1,190,0),X,59.4,9,1.73)
    b.drum(H,(508,190,0),X,59.39,6.35,1.2)
    b.drum(B,(512.6,190,0),X,54.3,4.5)
    b.drum(S,(515,190,0),X,41,4.1)
    if not b.far:
        b.drum(R,(466,190,0),X,62.3,9,1.78)
        if b.hi:
            for x in (476,481,486,491):
                b.drum(B,(x,190,0),X,62.21,2.1,.44,48)


def _roll(b):
    b.drum(G,(6.2,0,0),X,55.55,11.87,2.5)
    b.drum(W,(27.2,0,0),X,58.42,33.1,7.25)
    b.drum(G,(43.3,0,0),X,47.04,7.8,1.52)
    if not b.far:
        b.drum(A,(11.8,0,0),X,56.8,2.8,.8)
        if b.hi:
            b.pattern(V((47,0,0)),X,25.9,6,.68)
    for s in (-1,1):
        # Each cheek is tangent to the rolled barrel. Keep a separate opening
        # for the pitching wrist, including at the -90 degree folded pickup.
        sections=[(20,35.22,23,64,9),(31,39,25,74,10),
                  (42,41.68,22.67,74,10),(58,42.84,19.3,67,8),
                  (78,43.1,18.4,59.6,7),(95,43.3,18.36,60.3,7),
                  (111,43.34,18.62,63.3,8),(126,43.22,18.25,62.99,8)]
        if b.far:sections=sections[::3]+[sections[-1]]
        b.case(W,[((x,y*s,0),w,h,r) for x,y,w,h,r in sections],n=b.q(6,2,1))
        b.drum(G,(125,43.3*s,0),Y,35.48,20.64,3.13)
        b.drum(S,(125,32.5*s,0),Y,24.24,3.7)
        _hubcap(b,V((125,53.27*s,0)),Y*s,35.4,s<0)


def _pitch(b):
    b.drum(G,O,Y,37.3,61,5)
    b.drum(A,(0,30.33,0),Y,31.13,1.95)
    b.drum(A,(0,-30.33,0),Y,31.13,1.95)
    b.drum(W,(45,0,0),X,29.84,47,5.2)
    b.drum(B,(68,0,0),X,29.58,6,1)
    b.drum(H,(71.85,0,0),X,30.14,3.46,.78)
    b.drum(G,(77.47,0,0),X,30.91,9.9,1.64)
    b.drum(S,(82.9,0,0),X,21.5,3.52)
    if b.hi:b.drum(A,(65.82,0,0),X,30.1,1.7,.33)


def _drilled_plate(b):
    """Six bolted sectors with shared radial edges, through holes and spotfaces.

    The front datum is x=0; the circular openings are part of the same
    continuous boundary as the mounting face. No booleans or coincident plugs.
    """
    sectors=6
    n=b.q(16,8,4)
    radial=b.q(9,4,2)
    total=n*sectors
    def ray(i):
        a=TAU*i/total
        return V((0,cos(a),sin(a)))
    def turn_at(x,r):
        return b.row(X*x+r*ray(i) for i in range(total))
    # Front/rear concentric flanks, and the chamfer on each lip.
    inner,outer=16.14,37.35
    od=[turn_at(x,r) for x,r in ((-6.08,outer),(-5.43,38),(-.65,38),(0,outer))]
    bore=[turn_at(x,r) for x,r in ((0,inner),(-.64,15.5),(-5.44,15.5),(-6.08,inner))]
    for rows in (od,bore):
        v=0.
        for a,c in zip(rows,rows[1:]):v=b.strip(S,a,c,True,v)
    def boundary(x,i,o):
        # The two ends of each spoke reuse the circular wall's vertices.
        spokes=[]
        for j in range(sectors):
            row=[i[j*n]]+b.row(X*x+ray(j*n)*(inner+(outer-inner)*h/radial)
                                for h in range(1,radial))+[o[j*n]]
            spokes.append(row)
        rings=[]
        for j in range(sectors):
            rings.append(o[j*n:(j+1)*n]+spokes[(j+1)%sectors][:0:-1]+
                         [i[((j+1)*n-k)%total] for k in range(n)]+spokes[j][:-1])
        return rings
    face=boundary(0,bore[0],od[-1])
    back=boundary(-6.08,bore[-1],od[0])
    for j,(a,c) in enumerate(zip(face,back)):
        center=28*ray(j*n+n//2)
        dirs=[(b.v[i]-center).normalized() for i in a]
        path=[(0,4.39),(-.43,3.96),(-1.5,3.96),(-1.5,2.98),
              (-1.92,2.56),(-5.68,2.56),(-6.08,2.96)]
        rows=[b.row(center+v*r+X*x for v in dirs) for x,r in path]
        for side,ring in ((a,rows[0]),(rows[-1],c)):
            for i in range(len(side)):
                b.face(S,(side[i-1],side[i],ring[i],ring[i-1]))
        v=0.
        for h,(one,two) in enumerate(zip(rows,rows[1:])):
            v=b.strip(G if h==4 else S,one,two,h!=2,v)


def _flange(b):
    # The zero datum is the tool seating surface. No bolt extends past it.
    b.drum(B,(-14.89,0,0),X,32.6,4.7,1.21)
    b.drum(A,(-12.4,0,0),X,35.02,3.67,.67)
    b.drum(G,(-8.38,0,0),X,37.17,5.9,1.08)
    if b.far:b.ring(S,(-3.04,0,0),X,38,15.5,6.08)
    else:_drilled_plate(b)
    if not b.far:
        b.drum(B,(-4.2,0,0),X,16,4.4)
        b.ring('copper',(-1.96,0,0),X,12.3,9,1.7)
        b.drum(R,(-2,0,0),X,8,1.6)
        if b.hi:
            for j in range(24):
                a=j*TAU/24
                v=(Y*cos(a)+Z*sin(a))
                b.block(B,v*37.262-X*8.89,(3.12,4.65,.873),.88,.227,u=X,v=v.cross(X),n=2)
            for j in range(6):
                a=j*TAU/6
                b.drum('copper',V((-1.39,5*cos(a),5*sin(a))),X,.862,.793,.19,12)


def build(root,mat,lod=0):
    """Build the isolated links at zero local transform, in metres."""
    if lod not in (0,1,2):
        raise ValueError('lod must be 0, 1 or 2')
    result={}
    for key,func in (('Base',_base),('J1',_slew),('J2',_upper),('J3',_fore),
                     ('J4',_roll),('J5',_pitch),('J6',_flange)):
        batch=_Part(lod)
        func(batch)
        result[key]=[batch.link(key,root,mat)]
    return result
