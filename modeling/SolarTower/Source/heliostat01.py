"""CSP01 | two rigid groups for a nominal 30 m² heliostat.
Output in metres. Local Z up, X east; positive X tilt points the glass south.
CAD helpers work in mm. Only the +Z front skin is assigned to mirror.
"""
from math import sin, cos, pi, radians
from array import array
import bpy
import bmesh
from mathutils import Vector as V

X,Y,Z=V((1,0,0)),V((0,1,0)),V((0,0,1))
F=-Y
TOP=(X,Y,Z)
FACE=(X,Z,F)
SIDE=(Y,Z,X)
TAU=2*pi
PIVOT=(0.,0.,3.5)
FACE_Z=3.85
GRID=(4,4)
GAP=.008
O=V((0,0,3500))
BENTS=(-2250,-750,750,2250)
ROWS=(-1875,-625,625,1875)
RAILS=tuple(c+s*364 for c in ROWS for s in (-1,1))


def _axes(z):
    z=z.normalized()
    u=(Y if abs(z.y)<.95 else Z).cross(z).normalized()
    return u,z.cross(u),z


def _circle(n,angle=0.):
    return [(cos(angle+TAU*i/n),sin(angle+TAU*i/n)) for i in range(n)]


def _rect(w,h,r,n):
    a,b=w*.5,h*.5
    if n==0 or r<=0:
        return [(a,b),(-a,b),(-a,-b),(a,-b)]
    r=min(a-.001,b-.001,r)
    return [(i*(a-r)+r*cos(t),j*(b-r)+r*sin(t))
            for k,(i,j) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1)))
            for l in range(n+1) for t in [(k+l/n)*pi/2]]


def _bezier(a,b,c,d,n):
    a,b,c,d=map(V,(a,b,c,d))
    return [a*(1-t)**3+b*(3*t*(1-t)**2)+c*(3*t*t*(1-t))+d*t**3
            for i in range(n+1) for t in [i/n]]


class _Kit:
    def __init__(self,root,mat,lod):
        self.root=root
        self.mat=mat
        self.lod=lod
        self.hero=lod==0
        self.far=lod==2
        self.objs=[]
        self._new()

    def _new(self):
        self.v=[]; self.faces=[]; self.smooth=array('b')
        self.keys={}; self.idx=array('i'); self.uv=array('f')

    def finish(self,name):
        if not self.faces:return
        assert name.startswith(("Base_","Dish_"))
        m=bpy.data.meshes.new(name)
        m.from_pydata([p*.001 for p in self.v],[],self.faces)
        for k in self.keys:m.materials.append(self.mat(k))
        m.polygons.foreach_set('material_index',self.idx)
        m.polygons.foreach_set('use_smooth',self.smooth)
        m.uv_layers.new(name='UVMap').data.foreach_set('uv',self.uv)
        m.update()
        # Keep UV corners on planar caps while making the mesh immediately
        # compatible with Blender's MikkTSpace tangent evaluator.
        bm=bmesh.new()
        bm.from_mesh(m)
        bmesh.ops.triangulate(bm,faces=[f for f in bm.faces if len(f.verts)>4])
        bm.to_mesh(m)
        bm.free()
        m.update()
        # Blender's angle pass also enables smooth shading on optical caps.
        # Preserve the triangulated face flags so the front normal remains
        # exactly +Z, independent of its 45-degree polished perimeter.
        authored=array('b',[0])*len(m.polygons)
        m.polygons.foreach_get('use_smooth',authored)
        m.set_sharp_from_angle(angle=radians(48))
        m.polygons.foreach_set('use_smooth',authored)
        m.update()
        o=bpy.data.objects.new(name,m)
        o.parent=self.root
        bpy.context.collection.objects.link(o)
        self.objs.append(o)
        self._new()

    def face(self,key,f,uv,sm=False):
        self.faces.append(f); self.idx.append(self.keys.setdefault(key,len(self.keys)))
        self.smooth.append(sm); self.uv.extend(uv)

    def sweep(self,key,rows,cap=None,smooth=True,loop=False):
        # Each longitudinal strip is unwrapped in metres. End caps have planar UV.
        start=len(self.v); n=len(rows[0])
        for row in rows:self.v.extend(row)
        if not loop:
            for j,side in ((0,-1),(len(rows)-1,1)):
                order=range(n) if side==1 else range(n-1,-1,-1)
                self.face(key,tuple(start+j*n+i for i in order),
                          [q*.001 for i in order for q in (cap[i][0]*side,cap[i][1])])
        dist=0.
        for j in range(len(rows) if loop else len(rows)-1):
            k=(j+1)%len(rows)
            a,b=start+j*n,start+k*n
            l=(rows[j][0]-rows[k][0]).length*.001
            x=0.
            for i in range(n):
                h=(i+1)%n
                w=(rows[j][i]-rows[j][h]).length*.001
                self.face(key,(a+i,a+h,b+h,b+i),
                          (x,dist,x+w,dist,x+w,dist+l,x,dist+l),smooth)
                x+=w
            dist+=l

    def block(self,key,c,dim,r=0,e=0,axes=TOP,n=3):
        # R and E follow the profile corner and rolled edge respectively.
        u,v,w=axes; c=V(c); a,b,d=dim
        m=(n if self.hero else (2 if r>=18 else 1) if r>=25 and not self.far else 0) if r else 0
        if not self.hero:e=0
        e=min(e,.46*d,.48*a,.48*b)
        if e and m:r=max(e+.01,r)
        layers=[(-d/2,0),(d/2,0)]
        if e:
            layers=[(-d/2,e),(-d/2+e,0),(d/2-e,0),(d/2,e)]
        rows=[]
        for z,t in layers:
            uv=_rect(a-2*t,b-2*t,r-t,m)
            rows.append([c+w*z+u*x+v*y for x,y in uv])
        self.sweep(key,rows,uv,bool(m or e))

    def panel(self,key,c,dim,r=0,e=0,n=4):
        self.block(key,c,dim,r,e,FACE,n)

    def turned(self,key,c,axis,profile,n=16,flat=False,angle=0.):
        u,v,w=_axes(axis); c=V(c)
        circle=_circle(n,angle)
        cap=[(x*profile[0][1],y*profile[0][1]) for x,y in circle]
        self.sweep(key,[[c+w*z+(u*x+v*y)*r for x,y in circle] for z,r in profile],
                   cap,not flat)

    def pin(self,key,c,axis,r,l,n=16,flat=False):
        self.turned(key,c,axis,((0,r),(l,r)),n,flat)

    def rivet(self,c,axis,d=8,hexhead=False):
        if not self.hero:return
        q=d/8
        c=V(c)
        if hexhead and d<15:
            self.pin('zinc',c,axis,8.1*q,1.7*q,9)
            self.turned('steel',c,axis,[(1.7*q,6.8*q),(6.3*q,6.8*q),
                        (7.2*q,5.7*q)],6,True,.2)
            self.pin('zinc',c+axis*(7.2*q),axis,3.8*q,2.8*q,6)
            return
        self.turned('zinc',c,axis,[(0,6.9*q),(.3*q,7.6*q),(1.25*q,7.6*q),(1.6*q,7*q)],12)
        if hexhead:
            self.turned('steel',c,axis,[(1.6*q,5.9*q),(2.3*q,6.8*q),
                        (6.5*q,6.8*q),(7.2*q,5.8*q)],6,True,.2)
            self.pin('zinc',c+axis*(7.2*q),axis,3.8*q,2.8*q,10)
        else:
            self.turned('steel',c,axis,[(1.6*q,5.4*q),(2.7*q,5.4*q),
                        (4.3*q,4*q),(4.7*q,2.7*q)],12)
            self.pin('black',c+axis*(4.7*q),axis,1.95*q,.32*q,6,True)

    def cable(self,key,points,r,n=9):
        points=list(map(V,points))
        rows=[]; u=None
        for i,p in enumerate(points):
            w=(points[min(i+1,len(points)-1)]-points[max(i-1,0)]).normalized()
            u=_axes(w)[0] if u is None else (u-w*u.dot(w)).normalized()
            v=w.cross(u)
            rows.append([p+(u*x+v*y)*r for x,y in _circle(n)])
        self.sweep(key,rows,[(r*x,r*y) for x,y in _circle(n)])

    def polygon(self,key,c,xy,depth,axes=FACE):
        u,v,w=axes; c=V(c)
        if sum(a*d-b*f for (a,b),(f,d) in zip(xy,xy[1:]+xy[:1]))<0:xy=xy[::-1]
        self.sweep(key,[[c+w*z+u*x+v*y for x,y in xy] for z in (-depth/2,depth/2)],xy,False)

    def ring(self,key,c,axis,r,t,n=36,m=6):
        c=V(c); u,v,w=_axes(axis)
        self.sweep(key,[[c+(u*x+v*y)*(r+t*a)-w*(t*b) for a,b in _circle(m)]
                        for x,y in _circle(n)],loop=True)


    def tube(self,key,start,end,width,depth,rad=0,u=X):
        a,b=V(start),V(end)
        z=(b-a).normalized()
        v=z.cross(u).normalized()
        self.block(key,(a+b)*.5,(width,depth,(b-a).length),rad,0,(v.cross(z),v,z),2)

    def crown(self,x,y,w,h):
        # Mirror UV spans the entire aperture on every LOD. The skirt and
        # rear have metric UVs. No polished front edge folded onto the back.
        bevel=self.hero
        configs=[(3839.,1.4),(3840.4,0),(3844.,0),(3844.35,.75),
                 (3845.,.75),(3845.6,.12),(3849.32,.12),(3850.,.80)] if bevel else [
                 (3839.,0),(3850.,0)]
        if self.far:configs=[(3825.,0),(3850.,0)]
        rows=[]
        for z,t in configs:
            uv=_rect(w-2*t,h-2*t,4.5-t if bevel else 0,3)
            rows.append([V((x+u,y+v,z)) for u,v in uv])
        count=len(rows[0]); base=len(self.v)
        for row in rows:self.v.extend(row)
        end=len(self.v)-count
        self.face('ivory',tuple(reversed(range(base,base+count))),
                  [q*.001 for v in rows[0][::-1] for q in (-v.x,v.y)])
        if bevel:
            # Avoid slivers from ear-clipping the small radii next to the
            # metre-wide pane. Each triangle has a radial edge to its centre.
            center=len(self.v)
            self.v.append(V((x,y,3850)))
            for i in range(count):
                ids=(center,end+i,end+(i+1)%count)
                self.face('mirror',ids,[q for j in ids for q in
                          (self.v[j].x/6000+.5,self.v[j].y/5000+.5)])
        else:
            self.face('mirror',tuple(range(end,end+count)),
                      [q for v in rows[-1] for q in (v.x/6000+.5,v.y/5000+.5)])
        t=0.
        for i in range(count):
            j=(i+1)%count
            u=(rows[0][j]-rows[0][i]).length*.001
            for k in range(len(rows)-1):
                p=base+k*count
                v=(configs[k][0]-configs[0][0])*.001
                s=(configs[k+1][0]-configs[0][0])*.001
                key=('aluminium','aluminium','slate','rubber','teal','teal','aluminium')[k] if bevel else 'slate'
                self.face(key,(p+i,p+j,p+j+count,p+i+count),(t,v,t+u,v,t+u,s,t,s))
            t+=u


def _aperture(g):
    if g.far:g.crown(0.,0.,6000.,5000.)
    else:
        for x in BENTS:
            for y in ROWS:
                w=1500-(4 if abs(x)>1000 else 8)
                h=1250-(4 if abs(y)>1000 else 8)
                g.crown(x+(2 if x>0 else -2) if w>1492 else x,
                        y+(2 if y>0 else -2) if h>1242 else y,w,h)
    g.finish("Dish_Reflectors")


def _pedestal(g):
    if g.far:
        g.block('concrete',(0,0,195),(960,960,390))
        g.pin('zinc',(0,0,390),Z,132,3040,6)
        g.finish('Base_Mast')
        return
    if g.hero:
        g.block('concrete',(0,0,57),(960,960,114),34,10)
        g.turned('concrete',(0,0,114),Z,[(0,388),(17,388),(23,381),
                 (232,365),(246,351)],48)
        g.pin('concrete',(0,0,360),Z,315,18,44)
        g.turned('zinc',(0,0,378),Z,[(0,308),(3,311),(28,311),(32,307)],48)
        for i in range(12):
            t=TAU*(i+.5)/12
            a=X*cos(t)+Y*sin(t); b=Z.cross(a)
            g.block('steel',a*263+Z*413,(48,52,6),4,1,(a,b,Z))
            g.rivet(a*263+Z*416,Z,22,True)
            if i%2:continue
            u=X*cos(t-pi/12)+Y*sin(t-pi/12)
            g.polygon('zinc',Z*410,[(121,0),(274,0),(274,11),(143,234),(121,234)],
                      11,(u,Z,u.cross(Z)))
            for s in (-1,1):
                start=Z*412+u*122+Z.cross(u)*s*5
                g.cable('steel',[start+u*148,start,start+Z*219],3.7,6)
        g.turned('zinc',Z*410,Z,[(0,124),(20,124),(2310,109),(2700,109)],48)
        for z,r in ((425,124),(641,122.5),(2708,109),(3046,109)):
            g.ring('steel',Z*z,Z,r,2.6,44)
        g.turned('zinc',Z*3110,Z,[(0,110),(19,121),(19,153),(22,156),(47,156),(49,153)],40)
    else:
        g.block('concrete',(0,0,57),(960,960,114))
        g.pin('concrete',Z*114,Z,372,264,10)
        g.pin('zinc',Z*378,Z,309,32,10)
        g.turned('zinc',Z*410,Z,[(0,124),(2700,109)],10)
        g.pin('steel',Z*3110,Z,153,49,10)
        for s in (-1,1):
            g.polygon('zinc',Z*410,[(119*s,0),(260*s,0),(119*s,225)],12)
    if g.hero:g.finish('Base_Foundation')

    # A coaxial yaw stage and a compact spherical joint shared by both
    # elevation outputs. The azimuth housing remains fixed to the column.
    if g.hero:
        g.pin('rubber',Z*3159,Z,152,6,44)
        g.turned('slate',Z*3165,Z,[(0,158),(4,164),(22,164),(26,159),
                 (31,139),(104,139),(110,147),(131,147),(135,139)],48)
        for i in range(10):
            a=X*cos(i*TAU/10)+Y*sin(i*TAU/10)
            g.rivet(Z*3129+a*138,-Z,11,True)
        g.pin('rubber',Z*3300,Z,134,6,40)
        g.turned('aluminium',Z*3306,Z,[(0,143),(7,143),(11,140),(21,119),(54,108)],44)
        for z in (3202,3217,3232,3247,3262):
            g.ring('zinc',Z*z,Z,139,2.5,44,5)
        # Vertical motor pod and webbed mounting foot below the yaw carrier.
        g.panel('slate',(0,151,3228),(116,120,74),13,3)
        g.block('steel',(0,184,3185),(103,91,23),7,1)
        g.turned('teal',(0,182,3174),-Z,[(0,43),(12,43),(15,34),
                 (122,34),(129,36),(143,36),(151,29)],28)
        for i in range(10):
            a=X*cos(TAU*i/10)+Y*sin(TAU*i/10)
            g.block('slate',Y*182+Z*3103+a*35,(7,4,98),1,.0,(a,Z.cross(a),Z),1)
        g.ring('steel',Y*182+Z*3045,Z,36,2.2,24)
        g.cable('rubber',_bezier((0,182,3025),(0,183,2934),(0,127,2945),(0,106,2955),10),6.8)
        g.pin('black',(0,109,2955),Y,12,12,8,True)
    else:
        g.pin('slate',Z*3159,Z,157,147,10)
        g.pin('aluminium',Z*3306,Z,122,54,10)
        g.panel('slate',(0,155,3228),(116,120,82))
        g.pin('teal',(0,182,3174),-Z,39,151,6)
    profile=[(-140,105)]
    for angle in (range(-48,61,6) if g.hero else (-48,-24,0,24,48,72)):
        a=radians(angle)
        profile.append((175*sin(a),175*cos(a)))
    g.turned('slate',O,Z,profile,48 if g.hero else 12)
    if g.hero:
        # Split line of the sealed bearing housing. All parts of its lid
        # stay above the two tilt pins, with no preferred azimuth.
        for dz in (-69,69):
            g.ring('steel',O+Z*dz,Z,161,3.1,44,6)
        crown=175*sin(radians(60))
        g.turned('steel',O+Z*crown,Z,[(0,87.5),(2,96),(12,96),(14,93)],32)
        g.pin('rubber',O+Z*(crown+14),Z,85,2.6,32)
        g.turned('slate',O+Z*(crown+16.6),Z,[(0,95),(6,95),(12,87),
                 (12,62),(19,55),(22,52)],32)
        for i in range(8):
            u=cos(TAU*i/8)*X+sin(TAU*i/8)*Y
            g.rivet(O+u*77+Z*(crown+28.6),Z,8,True)
        g.pin('aluminium',O+Z*(crown+38.6),Z,19,7,6,True)
        g.finish('Base_Azimuth')


def _controller(g):
    if g.far:return
    # Fixed distribution box faces the aisle. Closed cable glands pass
    # service loops into the mast so none has to follow the two moving axes.
    for z in (1332,1664):
        if g.hero:
            r=124-15*(z-410)/2310
            g.turned('steel',Z*z,Z,[(-16,r),(-14,r+5),(14,r+5),(16,r)],36)
            for s in (-1,1):
                g.panel('zinc',(s*93,-92,z),(34,56,57),4,1)
                g.rivet((s*130,-98,z),Y,10,True)
        g.block('zinc',(0,-124,z),(285,52,41),4,.6)
    g.panel('ivory',(0,-227,1498),(358,448,154),13,2)
    g.panel('rubber',(0,-307,1498),(354,444,6),11,.8)
    g.panel('ivory',(0,-320,1498),(358,448,20),13,2)
    g.block('zinc',(0,-249,1726),(382,224,8),6,1.5)
    g.panel('teal',(0,-332,1330),(321,16,4),3,.6)
    g.panel('slate',(-14,-334,1618),(155,46,8),11,1.2)
    if g.hero:
        for i,k in enumerate(('green','screen','black')):
            p=V((-54+i*40,-338,1618))
            g.pin('steel',p,F,10,2,14)
            g.pin(k,p+F*2,F,7,3,14)
        g.panel('steel',(-25,-331,1404),(154,57,2),4,.45)
        for z in (1356,1640):
            g.panel('zinc',(-167,-328,z),(20,49,18),4,1)
            g.pin('steel',(-178,-338,z-27),Z,5,54,12)
            g.panel('slate',(139,-333,z),(24,54,6),5,1.25)
            g.pin('steel',(139,-336,z+6),F,9,5,16)
            g.panel('black',(139,-342,z+6),(3,11,2),1,.3)
        a=V((83,-330,1490))
        tri=[(-42,-25),(42,-25),(0,46)]
        g.polygon('black',a+F,tri,2)
        g.polygon('yellow',a+F*2.7,[(x*.85,z*.85) for x,z in tri],1.4)
        g.polygon('black',a+F*4,[(8,24),(-11,-1),(-1,-1),(-7,-16),(12,5),(4,5)],1.2)
        for i in range(3):
            x=(i-1)*82
            g.pin('steel',(x,-238,1274),-Z,18,14,6,True)
            g.pin('black',(x,-238,1260),-Z,14,19,12)
            b=V((x*.67,-(118**2-(x*.67)**2)**.5,1130-17*i))
            g.pin('rubber',b+Y*5,F,14,16,12)
            g.cable('black',_bezier((x,-238,1241),(x,-238,1024-16*i),
                    b+V((0,-74,-9)),b+F*6,13),7,9)
    g.finish("Base_Controls" if g.hero else "Base_Support")


def _elevation(g):
    # The first few millimetres of each pivot pin are captured by the
    # bearing. Everything beyond those pins clears the swept yaw housing.
    if g.far:
        g.pin('zinc',O-X*2680,X,93,5360,6)
        for x in (-1780,1780):
            g.polygon('zinc',(x,0,0),[(-2310,3825),(2310,3825),(2290,3762),
                      (0,3490),(-2290,3762)],86,SIDE)
        return
    for sign in (-1,1):
        a=X*sign
        g.pin('steel',O+a*161,a,54,44,24 if g.hero else 8)
        if g.hero:
            g.turned('slate',O,a,[(177,84),(180,89),(185,89),(192,119),
                     (197,128),(208,128),(214,120),(259,120),(268,132),
                     (281,132),(285,120),(294,100)],36)
            g.pin('rubber',O+a*294,a,102,5,36)
            g.turned('zinc',O,a,[(299,113),(302,119),(318,119),(324,100),(331,89)],32)
            for k in range(10):
                v=Y*cos(k*TAU/10)+Z*sin(k*TAU/10)
                g.rivet(O+a*319+v*106,a,10,True)
                g.rivet(O+a*194+v*111,-a,8,True)
            for t in (220,233,246):g.ring('steel',O+a*t,a,120,2.4,36,5)
            g.turned('zinc',O,a,[(331,89),(2552,89),(2556,86)],28)
            g.ring('steel',O+a*336,a,89,2.9,28)
            g.pin('slate',O+a*2556,a,86,7,24)
            g.turned('steel',O,a,[(2563,83),(2568,80),(2571,73)],24)
            g.pin('zinc',O+a*2571,a,30,4,16)
            g.pin('slate',O+a*2575,a,17,3,6,True)
            for i in range(6):
                u=Y*cos(TAU*i/6)+Z*sin(TAU*i/6)
                g.rivet(O+a*2571+u*57,a,8,True)
            for xx in (433,1540,2470):g.ring('steel',O+a*xx,a,89,2.4,28)
        else:
            g.pin('slate',O+a*182,a,126,140,10)
            g.pin('zinc',O+a*322,a,89,2256,8)
    g.block('slate',O+X*240-Y*112,(99,119,88),10,1)
    g.pin('steel',O+X*289-Y*129,X,43,18,24 if g.hero else 6)
    g.pin('teal',O+X*307-Y*129,X,35,157,24 if g.hero else 6)
    if g.hero:
        for k in range(12):
            a=Y*cos(TAU*k/12)+Z*sin(TAU*k/12)
            g.block('slate',O+X*384-Y*129+a*35,(6,4,124),1,0,(a,X.cross(a),X),1)
        g.turned('slate',O-Y*129,X,[(464,37),(481,37),(488,30)],22)
        g.pin('steel',O+X*488-Y*129,X,11,5,18)
        g.panel('black',O+X*237-Y*174,(72,46,5),6,.7)
        g.panel('aluminium',O+X*237-Y*177,(60,34,1),4,.2)
        g.cable('black',_bezier((429,-149,3474),(430,-215,3420),(291,-211,3400),(249,-145,3459),12),5.6,8)
        g.finish('Dish_Elevation')


def _truss(g,x):
    # A variable-depth truss on a split saddle, shallow enough to keep the
    # glass centre 350 mm above the axis. Mirrored ends share the same datum.
    g.pin('steel',(x-53,0,3500),X,97,106,22 if g.hero else 8)
    g.block('zinc',(x,0,3603),(118,200,26),6,1.5)
    g.block('zinc',(x,0,3684),(50,98,136),4,1)
    g.tube('zinc',(x,-2354,3757),(x,2354,3757),56,56,4)
    if g.hero:
        for xx in (-45,45):
            for y in (-73,73):g.rivet((x+xx,y,3616),Z,10,True)
        for s in (-1,1):
            g.polygon('zinc',(x+s*34,0,0),[(-93,3616),(93,3616),(46,3729),(-46,3729)],20,SIDE)
            g.pin('black',(x,s*2354,3757),s*Y,23,4,12)
            for t in (-1,1):
                g.panel('steel',(x+t*47,s*91,3535),(12,118,22),2,.4)
                g.rivet((x+t*47,s*102,3536),s*Y,11,True)
    for sign in (-1,1):
        start=V((x,sign*53,3494))
        end=V((x,sign*2298,3742))
        g.tube('zinc',start,end,34,28,3)
        for j in range(4):
            y=sign*(494+514*j)
            low=start.lerp(end,(abs(y)-53)/2245)
            for k in (-1,1):
                if not g.hero and j%2 and k==-1:continue
                hi=V((x,y+k*sign*242,3740))
                g.tube('zinc',low,hi,23,21,2)
            if g.hero:
                g.block('zinc',low,(42,46,34),3,.5)
                for s in (-1,1):g.rivet(low+s*X*21,s*X,8,True)
        if g.hero:
            for s in (-1,1):
                a=V((x+28*s,sign*2250,3754))
                g.block('zinc',a+s*X*1.5,(3,115,47),1,.5)
                g.rivet(a+s*X*3,s*X,8,True)


def _purlins(g):
    # X rails bear on the four Y trusses. Each facet has four independent
    # pads. The rail extrusions include the pad height in the middle LOD.
    for y in RAILS:
        if not g.hero:
            g.block('aluminium',(0,y,3812.25),(5836,48,54.5))
            continue
        g.block('zinc',(0,y,3806),(5836,46,42),3,.65)
        for x in BENTS:
            g.block('steel',(x,y,3789),(98,62,8),3,.7)
            for s in (-1,1):
                g.rivet((x+s*39,y,3785),-Z,8,True)
                xx=x+446*s
                g.block('aluminium',(xx,y,3830),(91,72,6),7,.9,n=2)
                g.block('rubber',(xx,y,3836),(80,62,6),7,.75,n=1)
                g.block('steel',(xx,y,3799),(29,54,28),4,.9,n=1)
                g.rivet((xx,y,3785),-Z,7,True)
    if g.hero:
        for x in (-1500,0,1500):
            for s in (-1,1):
                # Lateral straps on either side of the torque tube.
                g.tube('steel',(x-750,s*314,3734),(x+750,s*1988,3734),23,7,1.4,Z)
        g.finish('Dish_Purlins')


def build(root,mat,lod=0):
    """Create one horizontal heliostat. Transform only Dish_* about PIVOT."""
    if lod not in (0,1,2):
        raise ValueError('heliostat01 requires lod 0, 1 or 2')
    g=_Kit(root,mat,lod)
    _pedestal(g)
    _controller(g)
    _elevation(g)
    if not g.far:
        for x in BENTS:_truss(g,x)
        if g.hero:g.finish('Dish_Trusses')
        _purlins(g)
    g.finish('Dish_Rack')
    _aperture(g)
    return g.objs
