"""Repair01 end effector and cabinet hardware.
Dimensions here are mm. Output is in metres, local to each named rigid frame.
Tool/Scan look down +X, Rotor/Housing/Status use +Y into the cabinet.
"""
from math import sin, cos, pi, radians, atan, tan
from array import array
import bpy
import bmesh
from mathutils import Vector as V

X, Y, Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
F = -Y
TOP, FACE, AXIAL = (X,Y,Z), (X,Z,F), (Y,Z,X)
TAU=2*pi
BIT_TIP=(.190,0.,0.)
LOCK_ORIGIN=(.139,-.342,1.646)
# At the scan hold (tip 78 mm from the lock face), the optical axis
# intersects the drive centre. OPTIC is the local front barrel datum in mm.
CAMERA_AXIS=V((162,-49,0)).normalized()
OPTIC=V((106,49,0))
STATUS=V((-193,4,-28))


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
        self.groups={}
        self._new()

    def _new(self):
        self.v=[]; self.faces=[]; self.smooth=array('b')
        self.keys={}; self.idx=array('i'); self.uv=array('f')

    def finish(self,name):
        if not self.faces:return
        tag='R01_'+name
        m=bpy.data.meshes.new(tag)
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
        # Preserve flat optical and contact surfaces after splitting hard edges.
        authored=array('b',[0])*len(m.polygons)
        m.polygons.foreach_get('use_smooth',authored)
        m.set_sharp_from_angle(angle=radians(53))
        m.polygons.foreach_set('use_smooth',authored)
        m.update()
        o=bpy.data.objects.new(tag,m)
        o.parent=self.root
        bpy.context.collection.objects.link(o)
        self.groups[name]=[o]
        self._new()

    def face(self,key,ids,uv,smooth=False):
        self.faces.append(ids)
        self.idx.append(self.keys.setdefault(key,len(self.keys)))
        self.smooth.append(smooth)
        self.uv.extend(uv)

    def sweep(self,keys,rows,cap=None,smooth=True,loop=False,uv_end=None,face_maps=None):
        # Metric circumferential coordinates on strips, planar UVs on caps.
        start=len(self.v); n=len(rows[0])
        for r in rows:self.v.extend(r)
        if not loop:
            for j,side in ((0,-1),(len(rows)-1,1)):
                k=keys if isinstance(keys,str) else keys[0 if j==0 else -1]
                uv=uv_end if j and uv_end is not None else cap
                order=range(n) if side==1 else range(n-1,-1,-1)
                ids=tuple(start+j*n+i for i in order)
                self.face(k,ids,[s*.004 for i in order for s in (uv[i][0]*side,uv[i][1])])
        dist=0.
        for j in range(len(rows) if loop else len(rows)-1):
            k=(j+1)%len(rows)
            a,b=start+j*n,start+k*n
            l=(rows[j][0]-rows[k][0]).length*.004
            x=0.
            label=keys if isinstance(keys,str) else keys[j]
            for i in range(n):
                h=(i+1)%n
                w=(rows[j][i]-rows[j][h]).length*.004
                mat=label if isinstance(label,str) else label[i]
                sm=smooth if isinstance(smooth,bool) else smooth[j]
                if face_maps is not None and j in face_maps:
                    # The planar face of the lock is brushed continuously
                    # across its rim, printed index and the slot lead-in.
                    uv=tuple(t*.004 for pt in (rows[j][i],rows[j][h],rows[k][h],rows[k][i])
                             for t in (pt.x,pt.z))
                else:
                    uv=(x,dist,x+w,dist,x+w,dist+l,x,dist+l)
                self.face(mat,(a+i,a+h,b+h,b+i),uv,sm)
                x+=w
            dist+=l

    def lathe(self,c,axis,profile,n,loop=False,flat=False,phase=0):
        # A profile carries (axial coordinate, radius, outgoing material).
        # A hollow profile closes around a real bore, never a dark decal.
        u,v,w=_axes(axis); c=V(c)
        cir=_circle(n,phase)
        ring=[u*x+v*y for x,y in cir]
        rows=[[c+w*d+p*r for p in ring] for d,r,_ in profile]
        uv=lambda r:[(x*r,y*r) for x,y in cir]
        self.sweep([p[2] for p in profile],rows,uv(profile[0][1]),not flat,loop,uv(profile[-1][1]))

    def pin(self,key,c,axis,r,d,n,flat=False):
        self.lathe(c,axis,[(0,r,key),(d,r,key)],n,flat=flat)

    def sleeve(self,key,c,axis,r,t,d,n):
        self.lathe(c,axis,[(0,r,key),(d,r,key),(d,r-t,key),(0,r-t,key)],n,True)

    def bolt(self,p,n,d=3.4):
        if self.far:return
        if not self.hero:
            self.pin('steel',p,n,d*.82,d*.44,8)
            return
        p=V(p)
        u,v,w=_axes(n)
        circle=_circle(18)
        layers=[(0,.91,'steel'),(.11,.96,'steel'),(.18,.87,'graphite'),
                (.18,.69,'steel'),(.39,.69,'alloy'),(.48,.61,'steel'),
                (.48,.37,'graphite'),(.41,.29,'black'),(.22,.29,'black')]
        rows=[]
        for j,(z,r,k) in enumerate(layers):
            uv=[(x*r*d,y*r*d) for x,y in circle]
            if j>=6:
                uv=[(x*.8660254/cos((TAU*i/18)%(pi/3)-pi/6),
                     y*.8660254/cos((TAU*i/18)%(pi/3)-pi/6)) for i,(x,y) in enumerate(uv)]
            if j==0:cap0=uv
            rows.append([p+n*(z*d)+u*x+v*y for x,y in uv])
        self.sweep([l[2] for l in layers],rows,cap0,[True]*5+[False]*3,False,uv)

    def block(self,key,c,dim,r=0,e=0,axes=TOP,n=3):
        # R and E follow the profile corner and rolled edge respectively.
        u,v,w=axes; c=V(c); a,b,d=dim
        m=(n if self.hero else (2 if r>=4 else 1) if r>=1.2 and not self.far else 0) if r else 0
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


def _housing(g):
    # The small end bears on the retained 24 mm slate plate at local +6.
    # A solid thrust pad and a separate open bezel receive the rotating plug.
    n=(80,44,20)[g.lod]
    if g.far:
        base=[(-6,10.50,'rubber'),(-2,13.9,'graphite'),(-.65,13.9,'black')]
        rim=[(-.65,13.9,'alloy'),(8.7,13.9,'alloy'),(8.7,9.88,'black'),(-.65,9.88,'black')]
    else:
        base=[(-6,10.50,'rubber'),(-5.55,11.28,'rubber'),(-4.8,11.48,'steel'),
              (-4.8,12.1,'alloy'),(-3.1,13.75,'steel'),(-2.6,14,'graphite'),
              (-1.55,14,'rubber'),(-1.55,13.48,'black'),(-.65,13.48,'black')]
        rim=[(-.65,13.48,'alloy'),(-.48,14,'steel'),(.9,14,'steel'),(1.4,13.62,'graphite'),
             (5.0,13.62,'steel'),(5.4,13.95,'steel'),(6.8,13.95,'alloy'),
             (7.45,13.62,'alloy'),(8.5,12.72,'steel'),(8.5,12.45,'graphite'),
             (8.36,12.35,'graphite'),(8.36,10.75,'steel'),(8.6,10.58,'alloy'),
             (8.6,10.3,'steel'),(8.13,9.84,'rubber'),(7.45,9.84,'black'),
             (-.65,9.84,'black')]
    g.lathe((0,0,0),F,base,n)
    g.lathe((0,0,0),F,rim,n,True)
    if g.hero:
        for i in range(32):
            a=(i+.5)*TAU/32
            u=cos(a)*X+sin(a)*Z
            g.block('steel',u*13.6+F*3.2,(.68,3.15,.31),.26,.09,(Y.cross(u),Y,u),2)
    if not g.far:
        # The two fixed stops read against the single amber index on the plug.
        for u,key in ((X,'amber'),(-Z,'teal')):
            v=F.cross(u)
            g.polygon(key,u*11.53+F*8.49,[(-.72,0),(.60,-1.12),(.60,1.12)],.26,(u,v,F))
        for i in range(1,6):
            u=X*cos(i*pi/12)-Z*sin(i*pi/12)
            g.block('alloy',u*11.53+F*8.43,(.96 if i==3 else .64,.30,.14),.08,.02,(u,F.cross(u),F),1)
    g.finish('Housing')


def _recess(a,b,r,lod):
    # Traverse a rounded socket counter-clockwise with denser sampling on
    # the long sides. Both the throat and its lead-in have the same topology.
    sv,sc,sh=((15,5,3),(9,3,2),(4,3,1))[lod]
    phi=atan((b-r)/a)
    q=[(a,a*tan(i*phi/sv)) for i in range(sv)]
    q.extend((a-r+r*cos(i*pi/(2*sc)),b-r+r*sin(i*pi/(2*sc))) for i in range(sc))
    q.extend(((a-r)*(1-i/sh),b) for i in range(sh+1))
    upper=q+[(-x,z) for x,z in q[-2::-1]]
    return upper+[(-x,-z) for x,z in upper[1:-1]]


def _rotor(g):
    outline=_recess(1.2,5.8,.48,g.lod)
    unit=[(x/(x*x+z*z)**.5,z/(x*x+z*z)**.5) for x,z in outline]
    def circle(r):return [(x*r,z*r) for x,z in unit]
    rows=[]; keys=[]; smooth=[]
    # Front plane at y=-10.00. The machined slot ends at -5.80.
    if g.far:
        seq=[(-.65,7.85,'steel'),(0,9.35,'steel'),(10,9.35,'alloy')]
    else:
        seq=[(-.65,7.85,'steel'),(-.14,8.5,'black'),(.44,9.15,'steel'),
             (1,9.40,'steel'),(7.8,9.40,'graphite'),(8.08,9.22,'graphite'),
             (8.4,9.22,'steel'),(8.55,9.40,'alloy'),(9.35,9.40,'steel'),
             (9.82,9.06,'alloy'),(10,8.66,'alloy')]
    def add(t,uv,k,s):
        keys.append(k);smooth.append(s)
        rows.append([V((x,-t,z)) for x,z in uv])
    for j,(t,r,k) in enumerate(seq):add(t,circle(r),k,j<len(seq)-1)
    idx=['amber' if (x+unit[(i+1)%len(unit)][0])*.5>.934 else 'steel'
         for i,(x,z) in enumerate(unit)]
    add(10,circle(8.48),idx,False)
    add(10,circle(6.63),'steel',False)
    add(10,_recess(1.52,6.12,.80,g.lod),'graphite',False)
    add(9.66,outline,'graphite',False)
    add(5.8,outline,'black',False)
    g.sweep(keys,rows,circle(7.85),smooth,False,outline,range(len(seq)-1,len(seq)+2))
    g.finish('Rotor')


def _status(g):
    # Cover the old left (green) indicator without deleting it. Recess clears
    # the old metal collar (R10 x 2) and its projecting lamp (R7 x 3).
    n=(64,32,12)[g.lod]
    if g.far:
        profile=[(0,13,'graphite'),(7,13,'graphite'),(7,10.5,'black'),(0,10.5,'black')]
    else:
        profile=[(0,13.4,'rubber'),(.65,13.65,'steel'),(1.05,14.15,'alloy'),
                 (2.4,14.15,'graphite'),(3,13.72,'graphite'),(5.7,13.72,'steel'),
                 (6.65,13,'alloy'),(7,12.3,'black'),(7,10.65,'black'),(0,10.65,'rubber')]
    g.lathe(STATUS,F,profile,n,True)
    cap=[(5.7,11.1,'black'),(7.12,11.1,'green'),(7.12,10.4,'green'),
         (7.95,9.85,'green'),(8.54,8.8,'green'),(8.95,6.0,'green')] if not g.far else [
         (5.7,10.85,'black'),(7,10.85,'green'),(8.95,9.2,'green')]
    g.lathe(STATUS,F,cap,n)
    if g.hero:
        g.ring('steel',STATUS+F*7,F,11.8,.25,54,6)
        for s in (-1,1):
            g.block('graphite',STATUS+F*3.45+X*(14.8*s),(3.5,6.9,8),1.2,.35)
            g.bolt(STATUS+F*6.9+X*(15.1*s),F,1.15)
    g.finish('Status')


def _blade(g):
    # A rolled 2.0 x 11.2 flat blade seats 4 mm into the rounded broach.
    # The narrow section begins before the lock face, including its lead-in.
    seq=[(173.9,6.8,8.4,2.1),(177,6,9.35,1.6),(182,2.55,11.2,.52),
         (184.5,2,11.2,.28),(189.88,2,11.2,.28),(190,1.82,11.02,.19)]
    if g.far:seq=[seq[i] for i in (0,3,4,5)]
    rows=[]; kk=[]
    for d,w,h,r in seq:
        uv=_rect(w,h,r,(5,3,3)[g.lod])
        if not rows:cap=uv
        rows.append([V((d,y,z)) for y,z in uv])
        kk.append('steel' if d<189.88 else 'alloy')
    g.sweep(kk,rows,cap,True,False,uv)


def _tool(g):
    # A continuous profile avoids coplanar discs at the material transitions.
    n=(88,36,12)[g.lod]
    profile=[
        (0,38,'steel'),(4.4,38,'alloy'),(5.1,37.3,'graphite'),(5.1,35,'black'),
        (6,35,'rubber'),(6,36.8,'graphite'),(7.45,37.5,'graphite'),(13,37.5,'steel'),
        (13.7,37,'black'),(13.7,36,'black'),(14.3,36,'amber'),(14.6,37.3,'amber'),
        (17.3,37.3,'amber'),(17.6,36.8,'black'),(18.1,36.8,'ivory'),
        (19.3,37.2,'ivory'),(22.5,37.2,'ivory'),(26,36.4,'ivory'),(30,34,'ivory'),
        (74,34,'ivory'),(78,33.55,'ivory'),(81,32.65,'ivory'),(84,31,'ivory'),
        (85.6,29.8,'graphite'),(85.6,28.9,'black'),(86.4,28.9,'graphite'),
        (86.8,29.65,'graphite'),(90,29.65,'teal'),(90.3,29.3,'teal'),
        (91.65,29.3,'graphite'),(92,29.65,'graphite'),(100.5,29.65,'graphite'),
        (102,29,'graphite'),(105,26.8,'steel'),(105,21.8,'black'),(106.2,21.8,'steel'),
        (107.6,22.5,'alloy'),(114.2,22.5,'steel'),(114.6,22.1,'rubber'),(115.3,22.1,'rubber'),
        (115.8,22.6,'graphite'),(121,22.6,'graphite'),(130.5,20.5,'graphite'),
        (132.1,19.9,'black'),(132.1,18.8,'rubber'),(133.3,18.8,'alloy'),
        (133.6,19.2,'steel'),(135.6,19.2,'alloy'),(136.5,18.6,'steel'),
        (138,15.4,'steel'),(138,14.4,'black'),(138.5,14.4,'black'),
        (139.6,15,'graphite'),(146.5,15,'graphite'),(148.9,13.6,'graphite'),
        (150,12.1,'black'),(150,11.1,'steel'),(151.1,11.1,'alloy'),
        (151.5,11.4,'steel'),(154.9,11.4,'alloy'),(155.5,10.65,'steel'),
        (155.5,9.5,'black'),(156.6,9.5,'graphite'),(157.1,10.4,'graphite'),
        (163,10.4,'graphite'),(166.5,8.4,'steel'),(166.5,7.1,'steel'),
        (167.3,6.75,'steel'),(171,6.75,'black'),(171,6.45,'black'),
        (172,6.45,'steel'),(172.3,6.75,'steel'),(173.65,6.75,'alloy'),(174,6.2,'steel')]
    if not g.hero:
        if g.far:
            profile=[(0,38,'steel'),(5,38,'graphite'),(14,37,'amber'),(18,37,'ivory'),
                     (30,34,'ivory'),(75,34,'ivory'),(85.6,29.6,'graphite'),
                     (90,29.6,'teal'),(92,29.6,'graphite'),(101,29.6,'graphite'),
                     (105,26.8,'steel'),(105,22,'steel'),(115,22,'graphite'),
                     (130,20.5,'steel'),(138,15,'graphite'),(147,15,'steel'),
                     (156,10.5,'graphite'),(163,10.5,'steel'),(167,6.7,'steel'),(174,6.2,'steel')]
        else:
            profile=[p for p in profile if p[0] not in
                     (5.1,6,13,13.7,14.3,17.6,18.1,19.3,26,78,81,86.4,90.3,91.65,
                      102,106.2,114.6,115.3,132.1,133.3,135.6,138.5,148.9,151.1,
                      154.9,156.6,171,172,172.3,173.65)]
    g.lathe((0,0,0),X,profile,n)
    _blade(g)
    if not g.far:
        for i in range(6):
            a=(i+.5)*TAU/6
            u=Y*cos(a)+Z*sin(a)
            g.bolt(X*104.88+u*24.38,X,2.21)
            g.bolt(X*10+u*37.21,u,2.63)
        # Moulded central collar, ribbed slip sleeve and exposed lock socket.
        for count,x,r,l,w,h,key in ((24,143.1,14.93,6.6,1.17,.64,'rubber'),
                                      (15,160.1,10.3,4.96,1.15,.51,'steel')):
            if g.hero:
                for i in range(count):
                    a=i*TAU/count
                    u=Y*cos(a)+Z*sin(a)
                    g.block(key,X*x+u*r,(l,w,h),w*.44,.18,(X,u.cross(X),u),2)
        # Two side vents and a slim spine light leave the camera side clear.
        for a in (pi*.5,pi*1.5):
            u=Y*cos(a)+Z*sin(a)
            v=u.cross(X)
            axes=X,v,u
            g.block('graphite',X*54+u*33.8,(40,20,3.6),8.2,.7,axes,6)
            g.block('black',X*54+u*35.62,(35,16,1.25),6,.55,axes,5)
            for off in (-11,-5.5,0,5.5,11):
                b=X*(54+off)+u*36.23
                t=radians(17)
                g.block('graphite',b,(2.7,10 if off else 11.5,1.46),1.28,.51,
                        (X*cos(t)+v*sin(t),v*cos(t)-X*sin(t),u),4)
            for x in (34.9,73.1):
                g.bolt(X*x+u*35.39,u,1.44)
        g.panel('graphite',(52,-34,0),(44,10.5,1.74),4.9,.52)
        g.panel('black',(52,-34.89,0),(38,7.4,.84),3.5,.36)
        g.panel('teal',(52,-35.34,0),(32,4.1,.81),1.96,.34)
        g.panel('light',(52,-35.73,0),(27.5,1.7,.42),.78,.14)
        if g.hero:
            for i in range(16):
                a=i*TAU/16
                u=Y*cos(a)+Z*sin(a)
                g.block('black',X*96.15+u*29.54,(5.78,1.76,.64),.83,.17,(X,u.cross(X),u),3)
            g.ring('rubber',X*105.76,X,21.88,.38,70)
            g.ring('copper',X*109.6,X,22.44,.34,70)
            g.ring('rubber',X*132.81,X,18.74,.53,70)
            for i in range(10):
                a=(i+.5)*TAU/10
                u=Y*cos(a)+Z*sin(a)
                q=V((1,0,0))-u*.22
                normal=q.normalized().cross(u.cross(X)).normalized()
                g.block('black',X*125.51+u*21.46,(8.52,2.75,.68),1.28,.18,
                        (q.normalized(),u.cross(X),normal),3)
            # Retaining collet, lip and a dark annulus around the replaceable bit.
            g.lathe((0,0,0),X,[(173.05,6.68,'graphite'),(173.36,6.88,'steel'),
                   (174.53,6.88,'alloy'),(174.9,6.6,'steel'),(174.9,5.68,'black'),
                   (174.64,5.38,'graphite'),(173.05,5.38,'black')],56,True)
            g.ring('black',X*173.94,X,6.82,.13,48)
            for i in range(4):
                a=pi*(i+.5)*.5
                u=Y*cos(a)+Z*sin(a)
                g.bolt(X*111.98+u*22.37,u,1.45)
            # Two mouldings meet above and below the small inspection light.
            # Countersunk bosses hold the outer cover against the motor sleeve.
            for s in (-1,1):
                u=-Y*cos(.73)+Z*(s*sin(.73))
                v=u.cross(X)
                g.block('rubber',X*52+u*33.93,(43.98,.57,.32),.27,.09,(X,v,u),3)
                for x in (35.5,68.5):
                    p=X*x+u*33.74
                    g.lathe(p,u,[(0,2.74,'ivory'),(.29,2.55,'ivory'),
                                 (.56,2.34,'graphite'),(.56,2.13,'rubber')],30)
                    g.bolt(p+u*.50,u,1.92)
            g.ring('graphite',X*30.1,X,33.93,.22,88)
            g.ring('graphite',X*74.04,X,33.93,.22,88)
    g.finish('Tool')


def _camera(g):
    # Optical axis crosses the bit axis 78 mm beyond the driver. Both the
    # illuminator and camera are bolted to the +Y side of the moving wrist.
    c=OPTIC; w=CAMERA_AXIS; u=Z.cross(w); v=Z
    axes=u,v,w
    g.block('graphite',(65,36.5,0),(48,11.2,27.5),4,.82,TOP,5)
    g.block('ivory',(68.5,44.7,0),(48,13.6,33.5),6,1.68,TOP,5)
    g.block('graphite',c-w*12.2,(26.2,30.5,25.1),6.9,1.15,axes,6)
    if not g.far:
        g.block('ivory',c-w*14.5,(27.4,31.8,17.6),7.4,1.45,axes,6)
        g.block('black',c-w*5.21,(26.6,31.1,1.5),7,.55,axes,5)
        for sign in (-1,1):
            g.bolt(V((50,44.8,sign*16.62)),sign*Z,2.64)
            g.bolt(c-w*14+v*(sign*15.73),v*sign,2.32)
        g.block('graphite',c-w*14+u*13.52,(14,12,1.48),3,.48,(Z,w,u),5)
        g.block('teal',c-w*14+u*14.28,(9.8,3,.76),1.32,.3,(Z,w,u),4)
        if g.hero:
            for s in (-1,1):
                g.bolt(c-w*(14+s*4.1)+u*14.12,u,1.35)
                for x in (58.5,63.3,68.1,72.9):
                    g.block('graphite',(x,45,16.67*s),(2.05,8.3,.94),.95,.27)
            # Flexible service loop enters the rear through two sealed glands.
            p=c-w*24.5
            g.lathe(p,-w,[(0,5.4,'steel'),(3.1,5.4,'graphite'),(3.1,4.1,'rubber'),
                          (6.5,3.4,'black')],32)
            g.lathe((55,51.26,0),Y,[(0,5.5,'steel'),(2.3,5.5,'graphite'),(2.6,4.15,'rubber'),
                                     (4.65,3.35,'rubber')],32)
            g.cable('rubber',_bezier(p-w*6,p-w*17+Y*2,(55,69.1,0),(55,55.75,0),20),2.53,14)
            for d in (3.55,4.45,5.35):
                g.ring('black',p-w*d,w,4.01-.216*(d-3.1),.25,24)
    n=(72,32,12)[g.lod]
    profile=[
        (0,13.1,'graphite'),(.72,13.89,'alloy'),(1.25,14.24,'black'),(2.61,14.24,'teal'),
        (2.96,14.32,'teal'),(4.38,14.32,'graphite'),(4.8,14.42,'graphite'),
        (8,14.42,'alloy'),(8.64,13.98,'steel'),(8.64,13.36,'black'),(8.39,13.14,'black'),
        (8.39,12.65,'teal'),(8.7,12.34,'light'),(8.92,11.73,'light'),
        (8.92,10.32,'light'),(8.67,9.95,'teal'),(8.39,9.72,'black'),
        (8.39,8.74,'graphite'),(10.1,8.74,'steel'),(10.85,8.31,'graphite'),
        (10.85,7.59,'black'),(10.46,7.15,'black'),(8.6,7.15,'steel'),
        (8.6,6.74,'black'),(8.25,6.34,'lens'),(8.73,5.91,'lens'),(9.11,4.8,'lens'),
        (9.34,3.22,'lens'),(9.42,1.95,'lens')]
    if g.far:
        profile=[(0,14,'graphite'),(8,14,'graphite'),(8,12.4,'light'),(8,9.9,'graphite'),
                 (10.8,8.4,'graphite'),(10.8,7.1,'black'),(9.3,6.4,'lens')]
    elif not g.hero:profile=[profile[i] for i in (0,2,3,5,7,8,10,12,14,16,17,19,20,22,24,26,28)]
    g.lathe(c,w,profile,n)
    if g.hero:
        for i in range(24):
            a=TAU*i/24
            b=u*cos(a)+v*sin(a)
            g.block('black',c+w*6.36+b*14.35,(1.98,.66,.45),.3,.12,(w,b.cross(w),b),2)
        for i in range(8):
            a=(i+.5)*TAU/8
            b=u*cos(a)+v*sin(a)
            g.block('teal',c+w*8.86+b*11.15,(2.08,.3,.2),.1,.05,(b,w.cross(b),w),2)
        # Rolled optical baffle and the narrow locking bead at the diffuser.
        g.ring('teal',c+w*8.46,w,6.51,.145,64)
        g.ring('rubber',c+w*2.23,w,14.20,.23,64)
    g.finish('Scan')


def build(root,mat,lod=0):
    """Return one linked mesh per rigid frame. Scan follows Tool exactly."""
    if lod not in (0,1,2):
        raise ValueError('lod must be 0, 1 or 2')
    g=_Kit(root,mat,lod)
    _tool(g)
    _camera(g)
    _housing(g)
    _rotor(g)
    _status(g)
    return g.groups
