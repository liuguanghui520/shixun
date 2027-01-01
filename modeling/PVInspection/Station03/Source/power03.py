"""Station03 outdoor DC combiner and string inverter, in millimetres internally.
Each call makes a separate asset in metres below the caller's unmodified root.
Front is -Y.  No scene state, assets or global handlers are created on import.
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
BACK=(-X,Z,Y)
SIDE=(Y,Z,X)
TAU=2*pi
# Post half-span and northing, roof datum, width and sloping depth.
# Leave the cable duct curb distinct from the two column foundations.
_SUPPORT={'combiner':(382,147,1800,1220,720),'inverter':(438,217,1980,1560,920)}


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
    def __init__(self,root,mat,kind,lod):
        self.root=root
        self.mat=mat
        self.inv=kind=='inverter'
        self.support=_SUPPORT[kind]
        self.prefix='INV03_' if self.inv else 'DC03_'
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
        name=self.prefix+name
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
        m.set_sharp_from_angle(angle=radians(48))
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
        m=(n if self.hero else (2 if r>=18 else 1) if r>=8 and not self.far else 0) if r else 0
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

    def frame(self,key,c,w,h,depth,lip,r,e=0,axes=FACE):
        # Hollow bezel with real opening, continuous inner wall and rolled edges.
        c=V(c); u,v,k=axes
        n=5 if self.hero else (1 if not self.far else 0)
        b=min(e,depth*.35,lip*.32) if self.hero else 0.
        p=depth/2
        d=[(-p,0),(p,0),(p,lip),(-p,lip)]
        if b:d=[(-p,b),(-p+b,0),(p-b,0),(p,b),(p,lip-b),(p-b,lip),(-p+b,lip),(-p,lip-b)]
        self.sweep(key,[[c+u*x+v*y+k*z for x,y in
                          _rect(w-2*t,h-2*t,max(.12,r-t),n)]
                         for z,t in d],loop=True)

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


def _mount(g):
    inv=g.inv
    span,py,roof,w,d=g.support
    a=radians(4); v=Y*cos(a)-Z*sin(a); n=Y*sin(a)+Z*cos(a)
    pitched=(X,v,n); origin=Z*roof
    def p(x,y,h):return origin+X*x+v*y+n*h
    for s in (-1,1):
        x=s*span
        if g.far:
            g.block('concrete',(x,py,85),(282,292,170))
        else:
            g.block('concrete',(x,py,39),(310,304,78),12,5)
            g.block('concrete',(x,py,115),(266,272,74),11,5)
            g.block('concrete',(x,py,155),(214,219,6),6,1)
            g.block('zinc',(x,py,164),(195,206,12),6,1.2)
            for sx in (-1,1):
                for sy in (-1,1):
                    b=V((x+sx*72,py+sy*72,170))
                    if g.hero:
                        g.block('steel',b+Z*2,(31,31,4),3,.65)
                        g.rivet(b+Z*4,Z,15,True)
                    else:g.pin('steel',b,Z,12,16,6,True)
                if g.hero:
                    g.polygon('zinc',(x,py,170),[(sx*33,0),(sx*79,0),(sx*79,8),
                              (sx*40,83),(sx*33,83)],7)
                    g.polygon('zinc',(x,py,170),[(sx*35,0),(sx*84,0),(sx*84,8),
                              (sx*42,83),(sx*35,83)],7,SIDE)
        top=roof-(py*sin(a)+58)/cos(a)+2.6
        g.block('zinc',(x,py,(170+top)/2),(66,70,top-170),5,1)
        g.block('zinc',p(x,0,-35),(66,d-94,46),4,.6,pitched)
        if not g.far:
            # Knee braces and angle cleats at the post heads.
            q=V((x,py,top-251)); b=p(x,-d*.28,-58)
            z=(b-q).normalized(); h=z.cross(X)
            g.block('zinc',(q+b)*.5,(42,37,(b-q).length),3,0,(X,h,z))
            for t in (-1,1):
                g.polygon('zinc',(x+36*t,py,top),[(-35,-103),(35,-103),(35,20),
                          (-35,25)],6,SIDE)
                for delta in (-78,-28,10):g.rivet((x+39*t,py,top+delta),X*t,10,True)
        if g.hero:
            for yy in (-d*.37,0,d*.37):
                g.rivet(p(x,yy,0),n,8,True)
            for yy in (-1,1):
                g.block('slate',p(x,yy*(d/2-45.65),-35),(65,4,45),3,1,pitched)
    # The roof has a folded drip edge and a contrasting underside.
    g.block('ivory',p(0,0,-6),(w,d,12),10,1.8,pitched)
    for s in (-1,1):
        g.block('slate',p(0,s*(d/2-4),-29),(w-12,8,34),2,.9,pitched)
        g.block('ivory',p(s*(w/2-4),0,-25),(8,d-18,26),2,.6,pitched)
        if not g.far:
            g.block('teal',p(0,s*(d/2-10),-46),(w-20,20,3),1,.4,pitched)
            for i in (-1,0,1):g.rivet(p(i*span,s*d/2,-27),s*v,5)
    if g.hero:
        for i in range(-4,5):
            x=i*(w*.10)
            if abs(abs(x)-span)<45:continue
            g.block('ivory',p(x,0,2),(16,d-38,4),7,1.8,pitched)
    if g.hero:g.finish('Shelter')
    # Cross rails bridge both posts and close on the rear bearing faces.
    y=150 if inv else 67
    for z in ((1010,1570) if inv else (975,1445)):
        g.block('zinc',(0,(py-35+y)/2,z),(2*span+112,py-35-y,62),3,.9)
        if not g.far:
            for x in (-span,span):
                g.panel('steel',(x,py+38,z),(82,92,6),5,1)
                for dx in (-25,25):g.rivet((x+dx,py+41,z),Y,10,True)
                g.block('zinc',(x,py-44,z-37),(88,18,12),1,.5)
    g.finish('WallRails' if g.hero else 'Shelter')


def _danger(g,x,y,z,width):
    # Black and yellow chamfered warning triangle and an embossed bolt.
    tri=[(-.47,-.30),(.47,-.30),(.492,-.259),(.024,.529),(-.024,.529),(-.492,-.259)]
    def graphic(key,pts,start,d,scale):
        g.polygon(key,(x,y-start-d/2,z),[(a*width*scale,b*width*scale) for a,b in pts],d)
    graphic('black',tri,0,1.7,1.)
    graphic('yellow',tri,1.7,1.2,.858)
    bolt=[(.052,.285),(-.129,-.016),(-.015,-.013),(-.102,-.175),
          (.139,.062),(.026,.057),(.135,.285)]
    graphic('black',bolt,2.9,.78,1.)


def _label(g,x,y,z,w,h):
    # South-facing blank pad. Face centre is shared by all three LODs.
    g.panel('slate',(x,y-1,z),(w,h,2),7,.55)
    g.panel('aluminium',(x,y-2.5,z),(w-5,h-5,1),5,.25)
    if not g.far:
        for sx in (-1,1):
            for sz in (-1,1):g.rivet((x+sx*(w/2-11),y-3,z+sz*(h/2-10)),F,4)


def _lock(g,x,y,z):
    g.panel('slate',(x,y-3,z),(32,62,6),8,1.4)
    g.panel('steel',(x,y-7,z),(27,56,4),6,.9)
    if g.hero:
        g.pin('black',(x,y-9,z+10),F,10,2,20)
        g.turned('aluminium',(x,y-11,z+10),F,[(0,8),(2,8),(3.5,6.5)],24)
        g.panel('black',(x,y-14.9,z+10),(2.6,10,.8),1.23,.2)
        g.panel('zinc',(x,y-12,z-11),(17,20,6),3,1.3)
        g.panel('slate',(x,y-15.4,z-11),(12,1.7,.8),.65,.15)


def _hinge(g,x,y,z):
    g.panel('steel',(x,y-2,z),(29,77,4),4,.7)
    if not g.hero:return
    for i in (-1,0,1):
        c=V((x-11,y-7,z+i*24))
        g.turned('zinc' if i else 'steel',c,Z,[(-11,5),(-10.3,6),(10.3,6),(11,5)],16)
        if i:g.rivet((x+6,y-4,z+i*24),F,5)
    g.pin('slate',(x-11,y-7,z-37),Z,3.2,74,10)


def _pilot(g,x,y,z,r,k):
    if g.far:
        g.panel(k,(x,y-2,z),(r*2,r*2,4))
        return
    g.pin('black',(x,y,z),F,r*1.32,2.5,16 if g.hero else 6)
    g.turned(k,(x,y-2.5,z),F,[(0,r),(2,r),(3.3,r*.73)],16 if g.hero else 6)
    if g.hero:g.ring('steel',(x,y-2.5,z),F,r*1.15,1.05,24)


def _indicator(g,x,y,z,w):
    g.panel('slate',(x,y-3,z),(w,67,6),29,2,9)
    g.panel('glass',(x,y-7,z),(w-10,57,4),25,1.5,8)
    if g.far:
        g.panel('screen',(x,y-10,z),(w*.60,11,2))
        return
    for i,k in enumerate(('green','green','screen','slate')):
        xx=x+(i-1.5)*w*.214
        _pilot(g,xx,y-9,z-5,6.4,k)
        if g.hero:
            g.panel('aluminium',(xx,y-9.4,z+12),(14,1.7,.8),.75,.21)
            if i<3:g.panel('steel',(xx+w*.107,y-9.4,z),(1,24,.8),.4,.18)


def _fuses(g):
    # Two distinct rows of sixteen DIN carriers. The channels remain visible
    # through the front opening, with a little slack on each jumper.
    if g.far:return
    for h in (1200,1300):
        g.panel('zinc',(-54,27,h),(503,57,68),3,.6)
        for s in (-1,1):
            g.panel('aluminium',(-54,-10,h+21*s),(498,6,6),2,.5)
        for i in range(16):
            x=-279+30*i
            g.panel('insulator',(x,-36,h),(28,78,58),3,.9)
            g.panel('ivory',(x,-73,h),(24.5,49,16),3.5,.9)
            g.panel('teal' if h==1300 else 'slate',(x,-83,h+5),(21,13,4),1.9,.8)
            if not g.hero:continue
            g.panel('glass',(x,-81.6,h-11),(10,5,1.2),1,.25)
            g.panel('green',(x,-82.7,h-11),(6,2.8,1),.8,.2)
            for sign in (-1,1):
                g.pin('slate',(x,-65,h+sign*31),F,4.5,1,12)
                g.rivet((x,-66,h+sign*31),F,4)
                if (h==1200 and sign==1) or (h==1300 and sign==-1):continue
                g.cable('black' if h==1300 else 'red',
                        _bezier((x,-30,h+sign*39),(x,-30,h+sign*70),
                                (x+4,3,h+sign*81),(x+4,61,h+sign*81),7),3.6)
            if h==1200:g.pin('copper',(x,-31,h+39),Z,3.4,22,8)
    g.panel('slate',(246,0,1250),(101,197,122),6,1.3)
    g.panel('insulator',(246,-69,1250),(86,162,16),4,.7)
    for i in (-1,0,1):
        x=246+i*26
        g.panel('ivory',(x,-81,1250),(24,76,8),3,.7)
        if g.hero:
            for z in (1192,1308):
                g.panel('copper',(x,-80,z),(15,32,6),2,.8)
                g.rivet((x,-83,z),F,6,True)
    g.panel('black',(246,-88,1250),(72,18,6),3,1)
    g.panel('red',(246,-93,1253),(64,11,4),3,.9)
    if g.hero:
        g.panel('grille',(-54,20,1047),(500,91,82),7,2)
        for i in range(8):
            g.panel('insulator',(-272+29*i,-34,1047),(26,66,26),2,.7)
            g.pin('copper',(-272+29*i,-47,1047),F,6.5,4,12)
        g.panel('teal',(55,-28,1047),(202,76,14),3,.9)
        for i in range(6):
            g.panel('black',(-14+i*27,-40,1054),(19,17,10),1,.32)
        g.panel('slate',(245,-5,1029),(107,133,132),7,2)
        g.pin('steel',(245,-71,1029),F,12,29,12)


def _combiner(g):
    if g.far:
        g.panel('ivory',(0,-16.5,1210),(876,600,167))
    else:
        g.panel('ivory',(0,64,1210),(876,600,6),15,1.5)
        g.frame('ivory',(0,-17.5,1210),876,600,157,7,15,1)
        g.frame('rubber',(0,-98,1210),870,594,4,7,13,.6)
    g.finish('Box')
    _fuses(g)
    if not g.far:g.finish('FuseBanks')
    if g.far:
        g.panel('ivory',(0,-110,1210),(876,600,20))
        g.panel('slate',(0,-124,1250),(669,254,8))
        # Distant representation of the inspection band.
        for h in (1200,1300):g.panel('insulator',(-54,-129,h),(487,63,2))
    else:
        # Offset square opening, with each corner radiused independently.
        def aperture(w,h,z,r,y):
            return [V((a,y,z+b)) for a,b in _rect(w,h,r,5 if g.hero else 1)]
        rim=[(-100,1),(-101,0),(-118,0),(-120,2)] if g.hero else [(-100,0),(-120,0)]
        outer=[aperture(876-2*b,600-2*b,1210,15-b,a) for a,b in rim]
        inner=[aperture(654+2*b,238+2*b,1250,14+b,a) for a,b in reversed(rim)]
        g.sweep('ivory',outer+inner,loop=True)
        g.frame('slate',(0,-125,1250),681,265,10,21,26,1.3)
        g.frame('rubber',(0,-128,1250),640,224,6,6,9,.7)
        g.frame('aluminium',(0,-131,1250),670,254,2,3,21,.6)
        for x in (-325,-160,0,160,325):
            for s in (-1,1):g.rivet((x,-130,1250+s*118),F,4)
        for z in (1010,1407):
            _lock(g,385,-120,z)
            _hinge(g,-414,-120,z)
        for x in (-413,414):
            for z in (935,1210,1485):g.rivet((x,-120,z),F,6)
        g.panel('teal',(0,-120.9,941),(820,10,1.8),4,.44)
    _label(g,0,-120,1445,356,77)
    _danger(g,-259,-120,1019,102)
    _indicator(g,-28,-120,1036,214)
    # Red lever with an indexed circular skirt, no lettering or settings.
    n=36 if g.hero else (12 if not g.far else 6)
    g.panel('yellow',(245,-125,1029),(113,111,10),13,1.3)
    g.pin('black',(245,-130,1029),F,46,6,n)
    g.pin('red',(245,-136,1029),F,36,14,n)
    v=(X*.5+Z*.8660254).normalized()
    g.block('red',(245,-160,1029),(29,86,20),8,3,(v.cross(F),v,F))
    if g.hero:
        for i in range(11):
            a=radians(35+i*11)
            g.pin('ivory',(245+40*cos(a),-136,1029+40*sin(a)),F,1.3,.9,6)
        for x in (-46,46):
            for z in (-45,45):g.rivet((245+x,-130,1029+z),F,5)
        g.pin('slate',(245,-170,1029),F,6,1,16)
        for i in (-1,0,1):
            g.block('ivory',V((245,-170.5,1029))+v*(21+5*i),(17,1.7,1),.4,.18,(v.cross(F),v,F))
    g.finish('InspectionCover')


def _fan(g,x,z):
    c=V((x,106,z))
    if not g.hero:
        g.pin('grille',c,Y,101,35,12)
        g.pin('steel',c+Y*35,Y,30,8,8)
        for r in (53,89):g.ring('steel',c+Y*41,Y,r,2.6,18,4)
        for i in range(3):
            u=Z*cos(i*pi/3)+X*sin(i*pi/3)
            g.block('slate',c+Y*37,(188,7,5),0,0,(u,Y.cross(u),Y))
        return
    g.panel('slate',c+Y*4,(213,213,8),18,2)
    g.pin('grille',c+Y*8,Y,102,2,48)
    g.turned('black',c,Y,[(10,27),(23,27),(26,24)],32)
    g.turned('steel',c,Y,[(26,20),(27.5,19),(28,15)],24)
    for k in range(9):
        theta=TAU*k/9
        def blade(r,t,h):
            a=theta+t
            return c+Y*h+(-X*cos(a)+Z*sin(a))*r
        # Curved, skewed impeller vanes with changing pitch along the chord.
        rows=[]
        for j in range(8):
            t=j/7
            r=23+69*t
            a0=.28*t*t-.05*t
            da=.31+.13*sin(t*pi)
            rows.append([blade(r,a0+da*f,15+7*f+dh) for dh,seq in
                         ((-.9,range(5)),(.9,range(4,-1,-1))) for m in seq for f in [m/4]])
        cap=[(k0*5,h+.14*k0*(4-k0)) for h,seq in ((-.9,range(5)),(.9,range(4,-1,-1))) for k0 in seq]
        g.sweep('slate',rows,cap,True)
    for r in (30,43,56,69,82,95):
        g.ring('steel',c+Y*32,Y,r,1.75,48,6)
    for i in range(4):
        a=pi/4+i*pi/2
        d=X*cos(a)+Z*sin(a)
        g.cable('steel',[c+d*21+Y*34,c+d*94+Y*34,c+d*118+Y*10,c+d*134+Y*10],2.15,8)
        g.rivet(c+d*131+Y*8,Y,6,True)
    g.pin('black',c+Y*28,Y,25,8,24)
    g.pin('aluminium',c+Y*36,Y,19,1.5,24)


def _radiator(g):
    if g.far:
        g.panel('grille',(0,92,1290),(956,598,116))
        return
    g.panel('steel',(0,46,1290),(973,620,24),13,1.6)
    for side in (-1,1):
        x=side*437
        g.panel('zinc',(x,104,1290),(71,615,92),4,1)
        for h in (1103,1480):g.rivet((x,150,h),Y,10,True)
    g.panel('black',(0,82,1263),(800,244,48),12,2)
    m=58 if g.hero else 32
    for z,h in ((1065,146),(1491,200)):
        g.panel('slate',(0,64,z),(781,h+2,12),4,1)
        for i in range(m):
            x=(i-(m-1)/2)*771/m
            g.block('aluminium',(x,103,z),(4 if g.hero else 10,66,h),1.55,.65)
    if g.hero:g.finish('HeatSink')
    for x in (-249,0,249):_fan(g,x,1263)
    if not g.far:g.finish('FanTray')


def _inverter(g):
    g.panel('ivory',(0,-63,1290),(1035,700,194),35,4,9)
    g.finish('Body')
    _radiator(g)
    if g.far:g.finish('Radiator')
    for x,w in ((-94,847),(425,185)):
        g.panel('rubber',(x,-163,1290),(w-6,690,6),32,1.2,7)
        g.panel('ivory',(x,-190.5,1290),(w,695,49),34,10,8)
        if g.hero:
            for xx in (-1,1):
                for z in (-166,166):
                    g.rivet((x+xx*(w/2-25),-215,1290+z),F,9)
            for xx in ((-358,0,358) if x<0 else (-43,43)):
                for z in (-316,316):g.rivet((x+xx,-215,1290+z),F,9)
        if x>0:continue
        _label(g,-94,-215,1110,370,85)
        _indicator(g,-94,-215,1328,253)
        if not g.far:
            for sign in (-1,1):
                g.panel('teal',(-94+sign*254,-216.3,1328),(221,5,2.6),2.4,.5)
            g.panel('slate',(-94,-216.1,1527),(719,9,2.2),4,1)
            g.panel('teal',(-94,-216.1,1518),(676,4,2.2),1.9,.6)
        g.finish('FrontCover')
    _danger(g,425,-215,1335,103)
    if not g.far:
        for z in (1114,1464):_lock(g,426,-215,z)
        for z in (1010,1570):_hinge(g,371,-215,z)
        g.panel('slate',(425,-218,1210),(97,33,6),5,1)
        g.panel('aluminium',(425,-221.5,1210),(87,25,1),3,.38)
    g.finish('ServiceCover')
    if not g.far:
        for s in (-1,1):
            axes=(s*Y,Z,s*X)
            for z in (1074,1506):
                g.block('slate',(s*519.5,-56,z),(133,114,4),13,1,axes)
                g.block('grille',(s*522.25,-56,z),(122,104,2.5),8,.5,axes)
                for i in range(-3,4):
                    g.block('ivory',(s*526,-56,z+13*i),(119,6,5),2,.7,axes)
            for h in (1210,1370):
                g.block('steel',(s*519.5,-49,h),(35,43,4),5,1,axes)
            g.block('slate',(s*541,-49,1290),(21,164,22),7,2,axes)
            for z in (1210,1370):g.block('slate',(s*531,-49,z),(21,21,23),5,2,axes)
        g.finish('SideVents')


def _plug(g,x,y,z,r,mc):
    p=V((x,y,z))
    if not g.hero:
        g.pin('black' if mc else 'slate',p,-Z,r+4,52,6,True)
        return 52
    g.pin('rubber',p,-Z,r+5,3,16)
    g.pin('steel' if not mc else 'slate',p-Z*3,-Z,r+4,8,6,True)
    if mc:
        g.turned('black',p,-Z,[(11,r+1),(23,r+1),(24,r-1),(29,r-1),(30,r+2),
                               (44,r+2),(46,r+1)],14)
        for s in (-1,1):
            g.panel('slate',p+X*(r+1.4)*s-Z*27,(2.1,18,5),.75,.25)
        g.pin('rubber',p-Z*46,-Z,r,4,14)
        g.pin('slate',p-Z*50,-Z,r+1.5,11,10,True)
        g.pin('rubber',p-Z*61,-Z,r-1,3,12)
        return 64
    g.turned('slate',p,-Z,[(11,r+1),(19,r+1),(20,r+2),(23,r+2)],18)
    g.pin('zinc',p-Z*23,-Z,r+3,13,10,True)
    g.turned('rubber',p,-Z,[(36,r+1),(40,r+1),(44,r-2)],16)
    return 44


def _earth(g):
    # An exterior lug, saddle clips and the visible section of a bonding lead.
    span,py=g.support[:2]
    x,y,z=(-517.5,18,1161) if g.inv else (-438,28,1140)
    p=V((x,y,z)); out=-X
    side=(-Y,Z,out)
    g.block('copper',p-X*1.9,(24,47,3.8),4,.6,side)
    g.rivet(p-X*3.8+Z*10,out,9,True)
    g.pin('copper',p-X*8-Z*14,-Z,6.8,27,14 if g.hero else 6)
    u=-span-42
    a=V((u,py,839))
    b=V((u,py,431))
    c=V((-span-60,py+39,290))
    cable=_bezier(p-X*8-Z*39,p-X*8-Z*203,a+Z*85-X*29,a,14 if g.hero else 5)
    cable.extend(_bezier(b,b-Z*64,c+Z*68,c,10 if g.hero else 4))
    cable.append(c-Z*106)
    g.cable('copper',cable,4.3,10 if g.hero else 6)
    for h in (485,782):
        g.block('rubber',(u+2,py,h),(23,17,14),4,.6,side)
        g.block('zinc',(u-6,py,h),(41,17,3),2,.4,side)
        for sy in (-16,16):
            g.block('steel',(u+2,py+sy,h),(5,17,15),2,.4,side)
            g.rivet((u-7.5,py+sy,h),-X,4)
    g.pin('black',c-Z*120,Z,13,10,16 if g.hero else 6)
    g.pin('zinc',c-Z*110,Z,10,13,6,True)


def _auxiliary(g,z,mid):
    # Recessed service area beside the last DC bank, with a dust cap and
    # cable tether. These are inert visual elements.
    g.block('slate',(333,mid,z-2),(61,119,4),9,1)
    a=V((333,mid-25,z-4)); b=V((333,mid+28,z-4))
    g.pin('steel',a,-Z,19,9,8,True)
    g.pin('rubber',a-Z*9,-Z,17,22,16 if g.hero else 8)
    g.pin('slate',b,-Z,19,18,16 if g.hero else 8)
    if not g.hero:return
    g.turned('slate',a,-Z,[(19,18),(20,19),(31,19),(33,17)],24)
    g.pin('black',b-Z*18,-Z,15,2,18)
    for j in range(5):g.block('steel',b+V(((j-2)*5,0,-21)),(1.9,22,2),.8,.3)
    for v in (-1,1):
        for u in (-1,1):g.rivet((333+u*24,mid+v*50,z-4),-Z,4)
    g.cable('black',_bezier(a+X*16-Z*26,a+X*43-Z*48,
                            b+X*27-Z*36,b+X*15-Z*11,12),1.8,7)


def _wiring(g):
    inv=g.inv
    z,mid=(940,-84) if inv else (910,-24)
    span,py=g.support[:2]
    # Covered trunk, inlet hood, banding and cross stays.
    g.block('concrete',(0,mid,61),(428,238,122),15,5)
    g.block('zinc',(0,mid,130),(398,202,16),6,1)
    g.panel('slate',(0,mid,301),(354,326,130),9,1.1)
    g.panel('zinc',(0,mid,512),(685,96,132),9,1.45)
    if g.far:
        g.panel('slate',(-67,mid,(z+560)/2),(456,z-560,71))
        g.panel('black',(234,mid,(z+560)/2),(57,z-560,42))
        g.finish('Routes')
        return
    g.panel('steel',(0,mid-67,300),(344,310,4),8,.8)
    for xx in (-148,148):
        for h in (169,299,431):g.rivet((xx,mid-69,h),F,8)
    for h in (213,402):
        g.block('aluminium',(0,mid,h),(362,145,17),8,1)
        g.block('zinc',(0,py-48,h),(span*2+72,26,33),3,.5)
        for s in (-1,1):
            low,high=mid+72,py-61
            g.block('steel',(s*132,(low+high)/2,h),(24,high-low,32),2,.55)
            g.rivet((s*span,py+35,h),Y,10,True)
    g.block('slate',(0,mid,562),(677,126,4),7,.7)
    g.panel('slate',(0,mid-67,512),(629,56,2),6,.4)
    for i in range(-8,9):
        g.panel('zinc',(i*34,mid-70,512),(21,39,4),3,.4)
    _earth(g)
    if g.hero:g.finish('Trunk')
    if inv:_auxiliary(g,z,mid)
    banks=[[-442+257*j+i*29 for i in range(6)] for j in range(3)] if inv else [
        [-336+i*33 for i in range(8)],[-72+i*33 for i in range(8)]]
    for j,bank in enumerate(banks):
        for i,x in enumerate(bank):
            for sign in (-1,1):
                y=mid+sign*29
                plug=_plug(g,x,y,z,8.9 if inv else 9.5,inv)
                tx=x*.744+(43 if inv else 0)
                ty=mid+sign*24
                points=_bezier((x,y,z-plug),(x,y,z-156-5*(i%3)),
                               (tx,ty,685+4*(i%4)),(tx,ty,563),
                               13 if g.hero else 4)
                g.cable('black' if sign<0 else 'rubber',points,4.7,9 if g.hero else 5)
                g.pin('black',(tx,ty,564),Z,7.4,7,12 if g.hero else 5)
                g.pin('red' if sign>0 else 'teal',(x,y,z-plug-15),Z,5.45,12,12 if g.hero else 5)
                if g.hero:
                    q=points[5];axis=(points[6]-points[4]).normalized()
                    g.pin('slate',q,axis,5.8,6,10)
        if inv:
            xx=bank[-1]+43
            g.pin('slate',(xx,mid,z),-Z,24,9,18 if g.hero else 8)
            g.pin('red',(xx,mid,z-9),-Z,18,15,18 if g.hero else 8)
            g.block('red',(xx,mid,z-32),(13,49,16),4,1)
    out=[(415,298,18.5)] if inv else [(244,226,11.5),(307,294,11.5)]
    for x,tx,r in out:
        k=_plug(g,x,mid,z,r+5,False)
        curve=_bezier((x,mid,z-k),(x,mid,z-194),(tx,mid,710),(tx,mid,564),17 if g.hero else 5)
        g.cable('black',curve,r,18 if g.hero else 7)
        g.pin('rubber',(tx,mid,564),Z,r+7,14,16 if g.hero else 7)
        for t in (.16,.79):
            j=round(t*(len(curve)-1))
            g.pin('zinc',curve[j],(curve[j+1]-curve[j-1]).normalized(),r+1.4,13,16 if g.hero else 7)
    g.finish('Harness')


def build(root,mat,kind,lod=0):
    """Build a south-facing 'combiner' or 'inverter' and return linked meshes."""
    if kind not in ('combiner','inverter') or lod not in (0,1,2):
        raise ValueError('power03 expects combiner/inverter and lod 0, 1, or 2')
    g=_Kit(root,mat,kind,lod)
    _mount(g)
    if g.inv:_inverter(g)
    else:_combiner(g)
    _wiring(g)
    return g.objs
