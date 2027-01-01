"""07 | Autonomous inspection rover. Blender 4.3.2, no assets loaded at import.

All construction dimensions are millimetres. Coordinates are converted to metres
at the mesh and object boundary. The axle midpoint projects to the root. +Y is
the nose and +X is the right side. The neutral pose is the transport envelope.
"""
import math
from math import sin, cos, tau, pi, sqrt, radians, hypot
from mathutils import Vector as V, Euler, Matrix
import bpy

TRACK, WB, ROLL_R = 566., 512., 168.
DECK, BRIDGE, PAN_Y, PAN_Z, TILT_Z = 537.5, -402.8, 382., 604., 754.
TILT_LIMITS = (-75., 105.)
# Blender's positive X turns the front (+Y) towards +Z. Forward wheel angle
# is therefore negative. The demonstration uses slip rings, no pan hard stop.

# name, sRGB, metallic, roughness, clearcoat, emission, opacity
_FINISH = {
    'white': ('Paint_PearlWhite', 'F1F2EE', .15,.245,.62),
    'trim': ('Trim_Satin','222831',.21,.34,.16),
    'rail': ('Observer_Anodised_Rails','414A53',.74,.30,.15),
    'rubber': ('Rubber_Seals','12151B',.03,.55),
    'black': ('Intake_Shadow','07090B',.04,.65),
    'fascia': ('Piano_Graphite','101417',.34,.18,.52),
    'steel': ('Graphite_Alloy','5A636C',.7,.29,.14),
    'nickel': ('Observer_Brushed_Nickel','A8B0B6',.88,.26,.17),
    'rim': ('Observer_Wheel_Powdercoat','323C44',.57,.32,.22),
    'tire': ('Observer_AllTerrain_Compound','202329',.0,.65),
    'rib': ('Observer_Moulded_Sidewall','292B2E',.0,.55),
    'soil': ('Observer_Tread_Sand','454039',.01,.76),
    'lug': ('Observer_Tread_Blocks','302F2D',.02,.67),
    'insert': ('Observer_Fastener_Zinc','737F85',.82,.30),
    'gold': ('Observer_Contact_Gold','BB883C',.78,.255),
    'wire': ('Observer_TPE_Loom','161B23',.025,.395),
    'cyan': ('Observer_Cyan_Pinstripe','009CB3',.23,.276,.30),
    'label': ('Observer_Reflective_ID','F6FAF5',.045,.325,.24),
    'ceramic': ('Observer_Sensor_Ceramic','DADED9',.09,.27,.47),
    'window': ('Observer_Smoked_Visor','182631',.44,.13,.73),
    'iris': ('Observer_Optical_Black','050912',.27,.16,.62),
    'barrel': ('Observer_Lens_Barrel','273446',.65,.275,.24),
    'optic': ('Observer_Optical_Blue','184F74',.69,.11,.9),
    'ir': ('Observer_Germanium','783935',.74,.124,.82),
    'ar': ('Observer_AR_Coating','37879D',.68,.14,.71),
    'glass': ('Observer_Lens_FrontGlass','293C48',.11,.082,.83,0,.062),
    'amber': ('Amber_Marker','FF800A',.18,.21,.37,.38),
    'signal': ('Observer_Amber_Prism','FFAF38',.086,.175,.32,1.3),
    'head': ('Light_Head_On','DAF3FF',.17,.157,.32,2.45),
    'tail': ('Light_Tail_On','FC3D26',.12,.21,.34,1.5),
    'stop': ('Observer_StopRed','BF2014',.042,.325,.35),
    'led': ('Observer_Status_LED','39E2CC',.08,.2,.4,1.6),
}


def _material(name, rgb, metallic, rough, coat=0., emit=0., opacity=1.):
    mat = bpy.data.materials.get(name)
    if mat is not None:
        return mat
    color = tuple((int(rgb[i:i+2], 16)/255.)**2.2 for i in (0, 2, 4))
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, opacity)
    mat.metallic, mat.roughness = metallic, rough
    bs = mat.node_tree.nodes.get('Principled BSDF').inputs
    bs['Base Color'].default_value = (*color, 1.)
    bs['Metallic'].default_value = metallic
    bs['Roughness'].default_value = rough
    bs['Coat Weight'].default_value = coat
    bs['Coat Roughness'].default_value = .115
    if emit:
        bs['Emission Color'].default_value = (*color, 1.)
        bs['Emission Strength'].default_value = emit
    if opacity < 1:
        bs['Alpha'].default_value = opacity
        mat.surface_render_method = 'BLENDED'
        mat.use_transparency_overlap = False
    return mat


def _link(name, parent, data=None, at=(0,0,0)):
    obj = bpy.data.objects.new(name, data)
    (parent.users_collection[0] if parent.users_collection else bpy.context.collection).objects.link(obj)
    obj.parent = parent
    obj.location = V(at)*.001
    if data is None:
        obj.empty_display_type = 'PLAIN_AXES'
        obj.empty_display_size = .029
    return obj


def _angle(x=0, y=0, z=0):
    return Euler((radians(x), radians(y), radians(z)), 'XYZ').to_matrix()


def _axis(ax, u, v, t):
    if ax == 'X':
        return V((t,u,v))
    if ax == 'Y':
        return V((u,t,v))
    return V((u,v,t))


def _round(w, h, r, steps=3):
    a,b = w*.5,h*.5
    r = min(r,a*.995,b*.995)
    if r<=0:
        return [(a,b),(-a,b),(-a,-b),(a,-b)]
    arc = []
    for k,(x,y) in enumerate(((a-r,b-r),(r-a,b-r),(r-a,r-b),(a-r,r-b))):
        for i in range(steps+1):
            t = (k+i/steps)*pi/2
            arc.append((x+r*cos(t),y+r*sin(t)))
    return arc


def _area(path):
    return sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(path,path[1:]+path[:1]))


def _smooth_path(points, n):
    pts = [V(p) for p in points]
    path = []
    for i in range(len(pts)-1):
        a,b = pts[max(i-1,0)],pts[i]
        c,d = pts[i+1],pts[min(i+2,len(pts)-1)]
        for j in range(n):
            t = j/n
            path.append(b+.5*t*((c-a)+t*((2*a-5*b+4*c-d)+t*(3*(b-c)+d-a))))
    return path+[pts[-1]]


class _Geometry:
    """A rigid group, with local build frames and one batch per finish.

    Section loops are welded, including both seams on a torus. The side
    strips and planar end caps have separate UV islands. No object-mode
    operations, temporary curves or unapplied modifiers are needed.
    """
    def __init__(self, parent, name, origin=(0,0,0), matrix=None, pool=None):
        self.parent, self.name = parent, name
        self.o = V(origin)
        self.m = Matrix.Identity(3) if matrix is None else matrix
        self.pool = {} if pool is None else pool

    def local(self, at=(0,0,0), rot=(0,0,0), mirror=None):
        m = _angle(*rot)
        if mirror is not None:
            m = m @ Matrix.Diagonal(V(mirror))
        return _Geometry(self.parent,self.name,self.o+self.m@V(at),self.m@m,self.pool)

    def loft(self, mat, rows, flip=False, smooth=True, closed=False):
        vs,fs,shade,uv,tiles = self.pool.setdefault(mat,([],[],[],[],[]))
        start, count, n = len(vs), len(rows), len(rows[0])
        for row in rows:
            vs.extend(tuple((self.o+self.m@V(p))*.001) for p in row)
        inv = flip != (self.m.determinant()<0)
        def face(ids, st, soft):
            fs.append(tuple(start+j for j in (ids[::-1] if inv else ids)))
            shade.append(soft)
            uv.extend((u,v,len(tiles)) for u,v in (st[::-1] if inv else st))
        steps = count if closed else count-1
        for i in range(steps):
            a,b = i*n, ((i+1)%count)*n
            soft = smooth if isinstance(smooth,bool) else smooth[i]
            for j in range(n):
                k = (j+1)%n
                s,t = j/n,(j+1)/n
                face((a+j,a+k,b+k,b+j),((s,i/steps),(t,i/steps),(t,(i+1)/steps),(s,(i+1)/steps)),soft)
        tiles.append(1)
        if closed:
            return
        for last in (False,True):
            row = rows[-1 if last else 0]
            pts = [V(q) for q in row]
            normal = sum((a.cross(b) for a,b in zip(pts,pts[1:]+pts[:1])),V())
            axis = max(range(3),key=lambda i:abs(normal[i]))
            u,v = (axis+1)%3,(axis+2)%3
            lower = [min(q[k] for q in pts) for k in (u,v)]
            scale = [max(q[k] for q in pts)-low for k,low in zip((u,v),lower)]
            st = [((q[u]-lower[0])/max(1e-8,scale[0]),(q[v]-lower[1])/max(1e-8,scale[1])) for q in pts]
            if last:
                face(list(range(n*(count-1),n*count)),st,False)
            else:
                face(list(reversed(range(n))),st[::-1],False)
            tiles.append(1)

    def finish(self):
        objects = []
        for key,(verts,faces,soft,uvs,tiles) in self.pool.items():
            name = 'O7_'+self.name+'_'+key
            mesh = bpy.data.meshes.new(name)
            mesh.from_pydata(verts,[],faces)
            mesh.materials.append(_material(*_FINISH[key]))
            mesh.update()
            mesh.polygons.foreach_set('use_smooth',soft)
            mesh.set_sharp_from_angle(angle=radians(40))
            uv = mesh.uv_layers.new(name='UV0')
            n = math.ceil(sqrt(len(tiles)))
            packed = []
            for u,v,k in uvs:
                packed.extend(((k%n+.015+u*.97)/n,(k//n+.015+v*.97)/n))
            uv.data.foreach_set('uv',packed)
            objects.append(_link(name,self.parent,mesh))
        self.pool.clear()
        return objects

    def box(self, mat, c, size, radius=0, bevel=0, ax='Z', steps=3):
        w,h,t = {'X':(size[1],size[2],size[0]),'Y':(size[0],size[2],size[1]),'Z':size}[ax]
        b = min(bevel,t*.46,w*.19,h*.19)
        r = max(radius,1.28*b)
        cuts = [(-t/2,0),(t/2,0)] if b<=0 else [(-t/2,b),(b-t/2,0),(t/2-b,0),(t/2,b)]
        cc = V(c)
        self.loft(mat,[[cc+_axis(ax,x,y,d) for x,y in _round(w-2*q,h-2*q,r-q,steps)] for d,q in cuts],
                  flip=ax=='Y',smooth=r>0)

    def panel(self, mat, ax, low, high, outline, bevel=0):
        path = list(outline)
        if _area(path)<0:
            path.reverse()
        lo,hi = sorted((low,high))
        b = min(bevel,.44*(hi-lo))
        profiles = [(lo,path),(hi,path)]
        if b>0:
            inner = []
            for i,q in enumerate(path):
                a = (V(q)-V(path[i-1])).normalized()
                t = (V(path[(i+1)%len(path)])-V(q)).normalized()
                d = V((-a.y-t.y,a.x+t.x))*b/max(.15,1.+a.dot(t))
                inner.append(V(q)+d)
            profiles = [(lo,inner),(lo+b,path),(hi-b,path),(hi,inner)]
        self.loft(mat,[[_axis(ax,x,y,z) for x,y in row] for z,row in profiles],flip=ax=='Y',smooth=False)

    def turn(self, mat, ax, center, profile, n=32, closed=False, smooth=True, offset=0.):
        # Axial coordinate, radius. Traverse the outside from low to high.
        c = V(center)
        arc = [(cos(offset+tau*i/n),sin(offset+tau*i/n)) for i in range(n)]
        flip = ax=='Y'
        if closed and _area(profile)>0:
            flip = not flip
        self.loft(mat,[[c+_axis(ax,r*u,r*v,z) for u,v in arc] for z,r in profile],
                  flip=flip,closed=closed,smooth=smooth)

    def cyl(self, mat, ax, c, radius, length, n=20, b=0, offset=0.):
        h = length*.5
        b = min(b,.45*length,.6*radius)
        profile = [(-h,radius),(h,radius)] if b<=0 else [
            (-h,radius-b),(b-h,radius),(h-b,radius),(h,radius-b)]
        self.turn(mat,ax,c,profile,n,smooth=n>8,offset=offset)

    def ring(self, mat, ax, c, r, inner, length, n=32):
        h = length*.5
        self.turn(mat,ax,c,[(-h,r),(h,r),(h,inner),(-h,inner)],n,closed=True)

    def bolt(self, ax, c, side=1, r=3.2, mat='insert', deep=True):
        p = V(c)
        d = _axis(ax,0,0,side)
        self.cyl(mat,ax,p+d*(r*.22),r,.50*r,10 if deep else 6)
        if deep:
            self.cyl('black',ax,p+d*(r*.48),r*.46,r*.12,6,offset=.29)

    def hose(self, mat, pts, r, n=8, steps=1):
        path = _smooth_path(pts,steps) if steps>1 else [V(p) for p in pts]
        u = None
        rows = []
        for i,p in enumerate(path):
            tangent = (path[min(i+1,len(path)-1)]-path[max(0,i-1)]).normalized()
            if u is None:
                u = tangent.orthogonal().normalized()
            u = (u-tangent*u.dot(tangent)).normalized()
            v = tangent.cross(u)
            rows.append([p+(u*cos(tau*j/n)+v*sin(tau*j/n))*r for j in range(n)])
        self.loft(mat,rows)


def _wheel(axle, side):
    # C7 section width 114.3. The hub hardware defines the overall 698.
    geo = _Geometry(axle,'Port' if side<0 else 'Starboard')
    g = geo.local(mirror=(side,1,1))
    o = (0,0,0)
    half = [(0,157.6),(26,157),(39,155.7),(45,153.8),(50,150.2),
            (54,144),(56.4,136),(57.15,127),(56.1,116),(53,104),
            (49.6,97),(47.6,91),(46,86),(41,83.5)]
    g.turn('tire','X',o,[(-x,r) for x,r in half[:0:-1]]+half,72,True)
    for s in (-1,1):
        # Directional agricultural lugs bend from crown to shoulder. The
        # two banks interleave and cover the rolling radius at all angles.
        for i in range(16):
            phase = tau*(i+(.5 if s<0 else 0))/16-8/168
            rows = []
            for x,root,crest in [(-6,155,166.2),(0,155,168),(10,155,168),(20,155,168),(28,154,168),(36,153,168),
                                 (45,151,167),(51,145,165),(54,138,158),(56.8,129,144)]:
                a = phase+.00437*x+.00001*x*x
                width = 10 if x<40 else 10+(x-40)*.08
                cross = [(-width,root),(width,root),(width-1,crest-1.45),(width-2,crest),
                         (0,crest),(2-width,crest),(1-width,crest-1.45)]
                rows.append([(s*x,r*sin(a+y/168),-r*cos(a+y/168)) for y,r in cross])
            g.loft('soil' if i in (3,8,14) else 'lug',rows,flip=s>0,smooth=False)
    # Mould parting lines and raised sidewall ribs.
    for x,r in ((48.3,94),(54.4,109),(56.95,125.5),(56.1,137.4)):
        g.turn('rib','X',o,[(x-1.3,r+1.),(x+.32,r+.86),(x+.89,r),
                            (x+.24,r-.86),(x-1.3,r-1.)],52,True)
    for i in range(16):
        a = g.local(rot=(i*22.5+8,0,0))
        a.box('rib',(56.9,0,126),(1.2,18,1.6),.65,ax='X',steps=1)
        for j in (0,1):
            a.local((56.9,7*j-7,119),(22,0,0)).box('rib',(0,0,0),(1.,2.2,6.5))
    # Spun inner wheel and outboard drop centre, retaining bead and machined lip.
    g.turn('rim','X',o,[(-46,84),(-44,87),(45,87),(49,90),(51,89),(51,86.5),
                         (48,83),(40,81),(32,77),(31,73),(28,70),(27,31),
                         (24,26),(-19,26),(-20,52),(-26,65),(-39,73),(-46,74)],56,True)
    g.ring('steel','X',(50.7,0,0),89.1,85.7,2.1,56)
    g.ring('rubber','X',(31,0,0),75,71,2.8,48)
    g.ring('rail','X',(27.3,0,0),61,58,1.4,48)
    g.turn('steel','X',o,[(-56,22),(-53,27),(25,27),(27,30),(32,30),(34,27)],40)
    g.cyl('rim','X',(35.1,0,0),24,3,32,.8)
    g.cyl('trim','X',(36.7,0,0),13,.7,20)
    for i in range(6):
        a = g.local(rot=(60*i,0,0))
        a.cyl('trim','X',(27.6,46,0),10.2,2,14)
        a.cyl('nickel','X',(30.5,46,0),7.35,6.6,6,.76,pi/6)
        a.cyl('steel','X',(34.2,46,0),4.18,1.6,10)
        a.cyl('black','X',(27.3,59,0),3.75,1.1,10)
        if i%2:
            a.bolt('X',(36.5,16,0),1,2.35)
    # Rim valve with brass stem and knurled cap. X reaches 66 mm from centre.
    g.cyl('rubber','X',(32,0,69),7,9,16,1)
    g.cyl('gold','X',(46,0,69),3.25,22,12)
    g.cyl('trim','X',(60.5,0,69),4.6,11,12,.65)
    g.ring('insert','X',(56.8,0,69),4.8,3,1.9,16)
    return geo.finish()


def _bumpers(g):
    for sign in (-1,1):
        # One continuous 25 mm tube. The contact plane is 151 mm up.
        rail = [(-175,374,163.5),(-175,409,163.5)]
        rail += [(-101.5-73.5*cos(i*pi/20),409+73.5*sin(i*pi/20),163.5) for i in range(1,11)]
        rail += [(-x,y,z) for x,y,z in rail[::-1]]
        g.hose('trim',[(x,sign*y,z) for x,y,z in rail],12.24,16)
        g.cyl('rubber','X',(0,sign*482.5,163.5),12.5,188,24,.8)
        for s in (-1,1):
            g.box('rail',(s*175,sign*378,165),(29,46,27),6,1.5,'Y')
            g.bolt('X',(s*189.5,sign*382,161),s,5)
            g.ring('steel','Y',(s*175,sign*400,163.5),12.45,10,5,16)


def _frame(g):
    # Axle tubes terminate inside the bearing recesses. Lower skid at 130 mm.
    g.box('rail',(0,0,137),(330,691,14),13,3)
    g.panel('trim','X',-186,186,[(-380,144),(379,144),(409,192),(409,281),
            (365,362),(-361,362),(-409,281),(-409,200)],4)
    for side in (-1,1):
        g.panel('rail','X',side*186,side*192,[(-379,145),(384,145),(428,201),
                (428,302),(364,364),(-361,364),(-449,282),(-449,226)],2)
        for z in (157,197):
            for y in (-25,25):
                g.cyl('rubber','X',(side*193,y,z),8,4,12)
                g.bolt('X',(side*195,y,z),side,6)
        for y in (-256,256):
            g.cyl('steel','X',(side*203,y,168),37.5,24,28,2)
            g.cyl('black','X',(side*218,y,168),25.5,8,24,1)
            g.cyl('insert','X',(side*222.25,y,168),18.5,6.3,24)
            for t in range(6):
                angle=t*tau/6
                g.bolt('X',(side*215.1,y+31*sin(angle),168+31*cos(angle)),side,4.)
    g.box('rail',(0,0,365),(420,740,14),7,1.65)
    for y in (-345,-225,-105,0,105,225,345):
        for s in (-1,1):
            g.bolt('X',(s*210,y,365),s,2.3,'insert',False)
    for s in (-1,1):
        face=g.local(mirror=(1,s,1))
        face.panel('white','X',-183,183,[(373,158),(425,190),(430,205),(430,290),(360,360),
                                       (350,345),(409,281),(409,210),(365,174)],2.7)
        # Diagonal lamps follow the upper glacis.
        for x in (-109,109):
            patch=face.local((x,395,325),(-45,0,0))
            patch.box('rubber',(0,0,1),(73,14,3),5,0,steps=3)
            patch.box('head' if s==1 else 'tail',(0,0,2.6),(64,8.2,2.6),3.8,.65,steps=3)
        for x in (-168,168):
            face.bolt('Y',(x,430,215),1,4.)
    _bumpers(g)


def _shell(g):
    # Folded side doors follow the C1 end tapers. Black sensor bays are
    # recessed below the overhang, leaving a clear forward lidar aperture.
    g.panel('trim','X',-188,188,[(-370,372),(370,372),(419,451),(401,524),
                                 (-401,524),(-419,451)],3.2)
    g.box('rubber',(0,0,376),(409,747,8),7,1)
    g.box('trim',(0,0,525.25),(380,958,13.5),9,2)
    g.box('rail',(0,0,534.75),(376,956,5.5),8,1.1)
    for s in (-1,1):
        face=g.local(mirror=(1,s,1))
        face.box('fascia',(0,417,453),(368,6,126),8,1.2,'Y')
        face.panel('rail','X',-186,186,[(365,372),(424,428),(423,437),(358,384)],1.)
        for side in (-1,1):
            face.panel('trim','X',side*178,side*195,[(365,372),(403,372),(484,511),
                                                    (484,527),(335,527)],1.5)
    for side in (-1,1):
        skin=g.local(mirror=(side,1,1))
        skin.panel('rubber','X',187,204,[(-371,370),(370,370),(434,451),(350,532),
                                        (-350,532),(-434,451)],2)
        skin.panel('white','X',202,209,[(-364,375),(364,375),(427,451),(345,529),
                                        (-345,529),(-427,451)],2)
        for y in (-345,345):
            for z in (394,503):
                skin.bolt('X',(209,y,z),1,5.3,'rail')
        skin.panel('cyan','X',209,209.38,[(-334,495),(335,495),(330,501),(-329,501)])
        skin.panel('steel','X',209,209.34,[(-328,490),(331,490),(330,492),(-327,492)])
    # Paired guide strips with eleven fixing stations on 80 mm centres.
    for s in (-1,1):
        g.box('trim',(s*170,0,538.8),(14,946,3.3),2.5,.65)
        g.box('black',(s*170,0,540.7),(5,926,.8),1)
        for i in range(-5,6):
            g.cyl('insert','Z',(s*170,80*i,541.2),4.45,1.1,12)
            g.cyl('black','Z',(s*170,80*i,541.9),2.8,.7,10)


def _number(g, height):
    """A compact rounded zero and swept seven, raised off the face by 0.3 mm."""
    w = height*.55
    rows = []
    for depth,inset in ((0,0),(.32,0),(.32,height*.124),(0,height*.124)):
        rows.append([(depth,y-w*.62,z) for y,z in
                     _round(w-2*inset,height-2*inset,height*.24-inset,5)])
    g.loft('label',rows,closed=True)
    path = [(.15,.5),(1.15,.5),(1.15,.347),(.53,-.5),(.25,-.5),(.87,.35),(.15,.35)]
    g.panel('label','X',0,.32,[(w*y,height*z) for y,z in path])


def _mushroom(g):
    g.cyl('rubber','Y',(0,3,0),18.7,7.5,30,1.3)
    g.cyl('amber','Y',(0,7,0),17.7,4,28,.7)
    g.turn('stop','Y',(0,0,0),[(8,11),(12,11),(14,16),(20,16.7),(21.5,15.8),(22.4,11)],32)
    g.cyl('stop','Y',(0,22.5,0),9,1,24)
    g.ring('label','Y',(0,23.02,0),7.3,6.4,.15,24)
    g.box('label',(0,23.13,0),(1.6,.28,7),.65,ax='Y',steps=1)


def _ports(g):
    # Low-voltage and power sockets in the rear service panel.
    g.box('trim',(0,433,246),(338,12,74),9,2.2,'Y',4)
    g.box('black',(0,439.5,246),(315,2,61),6,.6,'Y')
    _mushroom(g.local((132,440,246)))
    g.box('steel',(65,441,246),(74,4.5,50),4,.8,'Y')
    g.box('window',(65,444,246),(66,3,38),3,.7,'Y')
    for x in (32,98):
        for z in (225,267):
            g.bolt('Y',(x,443.5,z),1,2.25)
    for x in (44,53,62,71,80):
        g.box('led' if x<75 else 'steel',(x,445.9,244),(5,1,12))
    for x,r,k in ((-26,16,4),(-69,13,5),(-114,17,3)):
        a=g.local((x,440,246))
        a.cyl('rail','Y',(0,2,0),r+3,5,6)
        a.ring('nickel','Y',(0,7,0),r,r-2,11,24)
        a.cyl('rubber','Y',(0,4.5,0),r-2,6,20)
        for j in range(k):
            t=tau*j/k
            a.cyl('gold','Y',(r*.49*sin(t),9,r*.49*cos(t)),5/k+1,4,8)
        a.box('rubber',(0,10,r-2),(3,5,3))
    for x in (-161,161):
        g.bolt('Y',(x,439,246),1,3.3)
    for i in range(5):
        g.box('trim',(4*i,442,245),(1.6,3,43),.42,ax='Y',steps=1)


def _nose(g):
    # Recessed cooling louvers either side of the scan window.
    for x in (-106,106):
        g.box('rail',(x,422,468),(116,7,78),8,1.5,'Y')
        g.box('black',(x,426,468),(106,5,70),6,1.,'Y')
        for dz in range(-26,27,9):
            g.local((x,431,468+dz),(18,0,0)).box('trim',(0,0,0),(104,12,3.5),1.1,.46,'Y',1)
        for dx in (-33,31):
            g.box('rail',(x+dx,428.8,468),(2.3,3,66))
        for dx in (-52,52):
            for dz in (-34,34):
                g.bolt('Y',(x+dx,425.6,468+dz),1,2.5,'insert',False)
    scan = g.local((0,437,460))
    scan.box('trim',(0,-13,-1),(99,16,106),6,1,'Y')
    scan.cyl('trim','Z',(0,0,-30),44,18,40,2.)
    scan.cyl('rail','Z',(0,0,-21),40.2,4,40,.7)
    scan.turn('window','Z',(0,0,0),[(-19,38),(-18,40),(28,40),(30,38)],52)
    scan.cyl('rail','Z',(0,0,31),43,6,40,1)
    scan.cyl('trim','Z',(0,0,40),44,14,40,1.7)
    scan.box('trim',(0,1,50),(111,88,8),9,1.7)
    for s in (-1,1):
        scan.bolt('Y',(s*43,42,50),1,2.6)
        scan.box('rail',(s*47,4,34),(5,60,29),4,.8,'X',2)
    scan.box('led',(0,44,39),(8,1.1,2),.85,ax='Y')
    scan.cyl('black','Z',(0,0,54),33,10,20)
    # E-stop and diagnostic strip.
    g.box('rubber',(-87,431,249),(134,6,38),18,1.5,'Y',6)
    g.box('fascia',(-86,434,249),(126,3,31),14,1.,'Y',5)
    _mushroom(g.local((-133,435,249)))
    for x in (-94,-80,-66):
        g.cyl('steel','Y',(x,435.9,249),4.7,2.1,12)
        g.cyl('led' if x==-94 else 'black','Y',(x,437.3,249),3.1,1.5,12)
    g.box('rail',(104,431,248),(90,5,44),8,1.6,'Y')
    _number(g.local((104,433.6,248),(0,0,90)),28)
    for x in (69,139):
        g.bolt('Y',(x,433.5,248),1,2.4)
    for x in range(-45,46,9):
        g.box('black',(x,430.5,217),(4,2,11),1.7,.3,'Y',2)


def _equipment(g):
    _nose(g)
    rear=g.local(mirror=(1,-1,1))
    _ports(rear)
    rear.box('trim',(0,434,453),(134,39,72),10,2,'Y')
    rear.box('steel',(0,453,450),(120,8,51),7,1.3,'Y')
    rear.box('window',(0,458,451),(91,5,31),5,1.2,'Y')
    _lens(rear.local((0,461,451)),12,False,18)
    for x in (-52,52):
        rear.bolt('Y',(x,457.3,452),1,3.)
    for s in (-1,1):
        # Change the writing direction with the observer's side.
        a = g.local(mirror=(s,s,1))
        _number(a.local((305.6,0,328)),40.)
        a.box('cyan',(305.73,0,296),(.46,54,3.4),.8,ax='X',steps=2)
        for y in (-55,-49,-43,43,49,55):
            a.box('steel',(305.76,y,328),(.5,2.2,22),.78,ax='X',steps=1)
        # Heat sink combs, cast corner bosses and beacon ribs.
        for side in (-1,1):
            for k in range(14):
                a.box('steel',(274,side*83.2,266+k*9),(29,6.4,2.9))
            a.box('trim',(236,side*85,272),(46,9,42),5,1.2,'Y',2)
            a.bolt('Y',(238,side*89.5,268),side,5)
        a.cyl('rubber','Z',(268,0,445),22,4,22,.7)
        for j in range(18):
            k=tau*j/18
            a.cyl('signal','Z',(268+19.8*cos(k),19.8*sin(k),463),.76,29,6)
        a.ring('nickel','Z',(268,0,476.7),20.8,18.6,2.1,24)
        # The leads are fixed to the frame, outside the swept tyre volume.
        for y in (-1,1):
            a.hose('wire',[(210,48*y,272),(215,47*y,239),(215,52*y,222),
                            (212,75*y,211),(207,98*y,208),(191,118*y,208)],4.3,8,4)
            a.cyl('steel','Z',(210,48*y,258),7,12,10)
        # A pair of reflective chevrons and a stamped return along the sill.
        for k in range(2):
            u=-307+18*k
            a.panel('rail','X',209.05,209.48,[(u,403),(u+9,403),(u+21,431),(u+12,431)])
        a.box('trim',(209.21,199,405),(.58,164,1.4))
        for y in (120,277):
            a.bolt('X',(209.55,y,405),1,2.6,'nickel',False)


def _deck(g):
    # Separate lids on the service spine. The folded housing itself ends
    # at z=537.5. All the fixings and gaskets here are above that datum.
    g.box('trim',(0,376,539.15),(263,198,3.3),12,1.15,steps=4)
    for s in (-1,1):
        for y in (298,376,455):
            g.bolt('Z',(s*113,y,540.8),1,4.9,'nickel')
        for y in (-268,40,263):
            g.box('rail',(s*158,y,541),(10,26,6),2,.95)
            g.bolt('Z',(s*158,y,544),1,3.1)
    for y,h in ((-193,220),(31,210),(205,116)):
        g.box('rubber',(0,y,538.8),(269,h,3),9,.8)
        g.box('steel',(0,y,541),(264,h-5,3.2),7,.9)
        for s in (-1,1):
            for j in (-1,1):
                g.bolt('Z',(s*118,y+j*(h/2-15),542.6),1,3.8)
    # Parallel cooling vanes with the dark intake visible between them.
    for x in (-55,55):
        g.box('black',(x,-193,544),(95,159,4),8,.9)
        for k in range(13):
            g.local((x,-264+12*k,547),(15,0,0)).box('rail',(0,0,0),(88,9,3.6),1.6,.54,steps=1)
        for y in (-44,105):
            g.box('trim',(x,y,544),(84,21,4),6,.95,steps=2)
            g.box('black',(x,y,546.3),(75,14,1.3),4,steps=2)
            g.hose('nickel',[(x-31,y,546),(x-30,y,550),(x-26,y,553),
                             (x+26,y,553),(x+30,y,550),(x+31,y,546)],2.6,10)
    # Captive protective caps and two cable glands.
    for x in (-92,-46,0,46,92):
        g.cyl('rail','Z',(x,209,544.6),14,4,16)
        g.cyl('nickel','Z',(x,209,549),11.3,5,6)
        g.cyl('steel','Z',(x,209,553),9.7,5,16)
        g.cyl('rubber','Z',(x,209,556),9,5,16,.7)
        for z in (552,554):
            g.cyl('nickel','Z',(x,209,z),9.9,.8,16)
    for s in (-1,1):
        g.cyl('rail','Z',(s*92,209,560),7.8,9,12,.9)
        g.hose('wire',[(s*92,209,560),(s*92,210,570),(s*84,224,578),(s*55,254,575),
                       (s*32,274,563),(s*26,297,561),(s*26,312,561)],4.4,10,4)
        # Side cable trunk stops short of the rotating pan interface.
        g.hose('wire',[(s*144,-377,563),(s*145,-339,549),(s*145,-304,545),
                       (s*145,-150,545),(s*145,116,545),(s*145,156,547),(s*144,166,555),
                       (s*132,168,564),(s*117,174,563),(s*112,185,542)],3.3,8,3)
        for y in (-248,-59,107):
            g.box('trim',(s*145,y,546),(14,11,11),3.4,.8,ax='Y',steps=2)
        g.box('rail',(s*112,185,546),(16,16,10),3,.6,steps=1)
        # Clamping brackets at the front plinth.
        g.box('trim',(s*26,298,560),(21,22,27),4,1.1,'Y')
        g.cyl('insert','Y',(s*26,286.5,561),7.9,5,12)


def _mast_hardware(g):
    # All Y offsets on this assembly are relative to the C4 bridge datum.
    for s in (-1,1):
        a=g.local(mirror=(s,1,1))
        # The inner cable follows the rake of the arch. Rigid clamps, not
        # free-floating wires, carry it from the base to the cross-member.
        a.hose('wire',[(145,14,547),(150,14,570),(146,14,590),(131,14,665),
                       (103,14,805),(80,14,920),(78,14,941),(61,14,953)],4.3,9,3)
        for z in (597,688,797,896,935):
            x=173-(z-555)*79/398
            a.local((x-18.5,14,z),(0,-11.22,0)).box('rail',(0,0,0),(14,15,10),2,.5,steps=2)
            for side in (-1,1):
                a.bolt('X',(x+15.7,side*26,z),1,2.7,'steel')
        for f in (-1,1):
            # Sloping shoulder trim, with a machine screw at each end.
            a.local((134.1,f*72,752),(0,-11.22,0)).panel('rail','X',-13,13,
                  [(-f*2.2,-183),(f*2.2,-183),(-f*24,179),(-f*28,179)])
        a.box('rail',(148,18,553),(21,26,29),3.,.7)
        a.box('trim',(259,0,984.5),(85,79,2.2),11,.6)
        a.cyl('nickel','Z',(212,-7,1003),6.3,14,12)
        a.hose('wire',[(212,-7,1003),(211,-8,994),(205,-9,990),
                       (193,-9,990),(186,-9,994),(182,-9,998),(174,-9,998)],2.45,8,3)
        a.cyl('gold','X',(177,-9,998),6,8,10)
        for y in (-62,62):
            for x in (204,303):
                a.bolt('Z',(x,y,984),1,3.4)
        for f in (-1,1):
            # Bracket, trunnion and gland for a downward-looking corner camera.
            mount=a.local((302,f*45,922),mirror=(1,f,1))
            mount.box('trim',(0,0,43),(28,34,13),3,.9)
            mount.cyl('steel','X',(0,0,33),8,41,14,1)
            mount.box('rail',(0,0,28),(30,21,18),4,.9,'X')
            mount.bolt('X',(20.5,0,33),1,4.)
            mount.hose('wire',[(-24,-4,0),(-32,-4,1),(-39,-3,5),
                               (-44,0,14),(-45,1,26),(-44,1,47)],2.7,7,3)
            camera=mount.local(rot=(-17,0,-20))
            camera.box('rail',(0,20,25),(49,32,2.4),3,.5)
            for u in (-19,19):
                camera.bolt('Y',(u,27.5,-17),1,2.15)
    for x in (-121,0,121):
        g.cyl('insert','Z',(x,-61,987),8,5,6)
        for z in (993,997,1001):
            g.cyl('rubber','Z',(x,-61,z),6.8,1.3,12)
        g.hose('wire',[(x,-61,969),(x,-61,948),(x*.91,-49,942),
                       (x*.82,-31,943),(x*.78,-28,960)],2.34,7,3)
    g.box('trim',(0,49,936),(107,9,38),5,1,'Y',3)
    g.box('ceramic',(0,54,936),(99,6,34),4,1,'Y',3)
    g.box('fascia',(0,57,936),(86,3,23),4,.6,'Y',3)
    for x in (-27,27):
        _lens(g.local((x,59,936)),8,False,16)
    g.cyl('led','Y',(0,59,937),2,1.2,10)
    rear=g.local((0,-49,926),(26,0,0))
    rear.box('trim',(0,1,0),(115,21,43),5,1.2,'Y')
    rear.box('rail',(0,-8,0),(106,7,35),5,1,'Y')
    rear.box('tail',(0,-12,1),(92,3,22),4,.6,'Y')
    for x in range(-38,39,9):
        rear.box('rail',(x,-13.8,1),(.9,.9,23))
    for x in range(-148,149,14):
        g.box('rail',(x,43,1005),(6,3,26),.65,ax='Y',steps=1)


def _lens(g, radius, thermal=False, n=36):
    """Assembly faces +Y. Front glass is independent of the coated objective."""
    o = (0,0,0)
    r = radius
    main = r>20
    accent = 'gold' if thermal else 'ar'
    g.turn('barrel','Y',o,[(-.09*r,.94*r),(-.03*r,r),(.17*r,r),
                            (.214*r,.951*r),(.214*r,.872*r),(.033*r,.819*r),(-.076*r,.8*r)],n,True)
    g.cyl('iris','Y',(0,-.012*r,0),r*.86,.069*r,n)
    g.ring(accent,'Y',(0,.048*r,0),r*.771,r*.737,r*.05,n)
    # Steep meniscus edges catch oblique light, while the pupil remains
    # dark. The thermal window has a larger clear aperture and warm rim.
    pupil = .381 if thermal else .29
    g.turn('ir' if thermal else 'optic','Y',o,[(d*r,v*r) for d,v in
            [(.005,.69),(.05,.688),(.105,.642),(.152,.55),(.184,.434),
             (.199,.32),(.205,.186),(.208,.063)]],n)
    g.turn('iris','Y',o,[(d*r,v*r*pupil) for d,v in
            [(.158,1),(.201,1),(.214,.75),(.219,.36),(.22,.1)]],n)
    if main:
        g.ring(accent,'Y',(0,.202*r,0),r*(pupil+.042),r*(pupil+.013),r*.018,n)
        g.ring('iris','Y',(0,.135*r,0),r*.891,r*.831,r*.147,n)
        g.ring('rail','Y',(0,.21*r,0),r*.938,r*.911,r*.02,n)
        for k in range(6):
            a = tau*k/6
            g.cyl('black','Y',(.904*r*cos(a),.214*r,.904*r*sin(a)),.93,.71,8)
    g.turn('glass','Y',o,[(.222*r,.871*r),(.226*r,.863*r),(.23*r,.55*r),(.232*r,.19*r)],n)


def _pan_fittings(g):
    # The lower annulus and its connector block stay fixed during a scan.
    for z,r in ((551,88.5),(592.5,89.0)):
        g.ring('steel','Z',(0,0,z),r,87.,1.12,64)
    for t in (-60,0,60,120,180,240):
        patch=g.local(rot=(0,0,t))
        patch.cyl('rubber','Y',(0,88.1,564),4.8,1.6,16)
        patch.bolt('Y',(0,88.9,564),1,3.5)
    g.box('trim',(0,-88,567),(78,15,38),7.,1.2,'Y')
    g.box('rail',(0,-95,567),(72,4,31),6.,.91,'Y')
    for s in (-1,1):
        g.cyl('rubber','Y',(s*26,-97,561),9,3.8,16)
        g.cyl('steel','Y',(s*26,-99.3,561),7.7,1.3,6)
        g.bolt('Y',(s*26,-97,577),-1,2.3)
    g.box('rubber',(0,88.5,578),(27,3.1,9),4,.6,'Y')
    g.box('led',(0,90,578),(12,.95,2.5),1.,ax='Y')


def _cheek(g):
    # Seal around the removable outboard cover. The centre fastener sets
    # the 165 mm half-width of the head without growing the main casting.
    g.box('rubber',(163.15,1,0),(1.23,134,18),8.,.35,'X',5)
    g.box('ceramic',(163.79,1,0),(.98,131,15.8),7.7,.33,'X',5)
    g.cyl('steel','X',(164.42,0,0),4.4,.91,16,.28)
    g.cyl('black','X',(164.65,0,0),2.,.7,6)
    for s in (-1,1):
        g.bolt('X',(164.25,s*59,0),1,1.31,'steel')
        for k in range(3):
            g.box('rail',(164.31,s*(34+4*k),0),(.31,1.3,6),.62,ax='X',steps=1)
    g.ring('rubber','X',(42.78,0,0),99.1,95.,1.03,64)


def _gimbal(root):
    base = _Geometry(root,'PanFoot').local((0,PAN_Y,0))
    base.cyl('rubber','Z',(0,0,539.25),82,3.5,52,1)
    base.turn('ceramic','Z',(0,0,541),[(0,80),(3,87),(5,88),(56,88.7),(58.5,87.5)],64)
    base.cyl('trim','Z',(0,0,601),84.6,4.4,64,.7)
    _pan_fittings(base)
    base.finish()
    pan = _link('CameraPan',root,at=(0,PAN_Y,PAN_Z))
    tilt = _link('CameraTilt',pan,at=(0,0,TILT_Z-PAN_Z))
    pan['axis'] = 'Z'
    pan['continuous'] = True
    tilt['axis'] = 'X'
    tilt['limits_deg'] = TILT_LIMITS
    tilt['positive_angle'] = 'up'
    g = _Geometry(pan,'PanYoke')
    g.turn('ceramic','Z',(0,0,0),[(0,86.7),(1.5,88.7),(12,88.7),(15,86.5),(19,68),(20,54)],64)
    # Fixed central web, with a half-round crown and room on both sides
    # for the independently pitching twin instrument pods.
    path = [(-78,12),(78,12),(88,22),(89,69),(92,95),(99,143)]
    path += [(100*cos(t*pi/32),150+100*sin(t*pi/32)) for t in range(33)]
    path += [(-99,143),(-92,95),(-89,69),(-88,22)]
    g.panel('white','X',-39,39,path,1.7)
    for s in (-1,1):
        g.cyl('trim','X',(s*39.4,0,150),95,2,48,.6)
        g.cyl('steel','X',(s*40.35,0,150),54,1.53,48,.46)
    g.finish()
    arm = _Geometry(tilt,'Imager')
    for s in (-1,1):
        a = arm.local(mirror=(s,1,1))
        a.cyl('rubber','X',(42.1,0,0),51,1.4,48)
        # Rounded cross-sections flatten towards the outer cheek.
        sections = [(42.5,98,97,1),(44,99.2,99.8,1),(59,99.5,99.9,1),
                    (66,99,98.7,1),(70,98.4,95.5,.98),(76,97.8,86,.96),
                    (82,97.3,79,.89),(93,96,73,.80),(138,93.8,59,.69),
                    (147,93,55,.67),(153,92,49,.65),(158,89.5,38,.69),
                    (162,85,23,.81),(163.6,77,10,.92)]
        def raised(t,p):
            return math.copysign(abs(t)**p,t)
        rows=[]
        for x,ry,rz,k in sections:
            rows.append([(x,ry*raised(cos(tau*i/44),k),rz*raised(sin(tau*i/44),k)) for i in range(44)])
        a.loft('white',rows)
        _cheek(a)
        a.box('trim',(101,79,0),(92,40,103),12,3.5,'Y',5)
        a.box('rubber',(101,99,0),(87,5,97),10,1,'Y',4)
        a.box('fascia',(101,101.8,0),(81,2,90),8,.6,'Y',4)
        a.box('rail',(101,97,52),(89,28,4),3,1.1,'Z',4)
        _lens(a.local((101,103,1)),34 if s>0 else 30,s<0,52)
        a.box('rubber',(101,103,-38),(29,1.35,5),2.4,ax='Y')
        for k in (-1,0,1):
            a.cyl(('led' if s>0 else 'ir') if k==-1 else 'barrel','Y',
                  (101+7*k,103.86,-38),1.23,.8,10)
        for dx in (-34,34):
            for dz in (-39,39):
                a.bolt('Y',(101+dx,102.8,dz),1,2.7,'steel')
        sensor = _link('OpticalAxis_RGB' if s>0 else 'OpticalAxis_Thermal',tilt,at=(s*101,111,1))
        sensor['forward'] = '+Y'
    arm.finish()
    return pan,tilt


def _bridge(root):
    g = _Geometry(root,'SurveyArch').local((0,BRIDGE,0))
    for s in (-1,1):
        a = g.local(mirror=(s,1,1))
        a.box('trim',(170,0,547),(38,150,11),5,1.8)
        rows=[]
        for x,z,depth in ((173,552,146),(173,555,149),(94,953,87),(94,959,84)):
            rows.append([(x+dx,y,z) for dx,y in _round(32,depth,4,3)])
        a.loft('white',rows)
        a.box('rail',(94,0,960),(40,94,9),4,1)
        a.cyl('stop','X',(196,0,582),15,14,24,1.7)
        a.cyl('trim','X',(186,0,582),16,9,24,1)
    g.box('white',(0,0,977),(650,166,14),8,2)
    g.panel('rail','Y',-81,81,[(-323,971),(-113,954),(113,954),(323,971)],1)
    g.box('trim',(0,8,1004),(350,69,41),9,3)
    for s in (-1,1):
        x=259*s
        g.turn('ceramic','Z',(x,0,984),[(0,22),(4,27),(5,29),(27,69),(31,73)],44)
        g.cyl('amber','Z',(x,0,1017),76,5,48,1.1)
        g.turn('white','Z',(x,0,1019),[(0,74),(6,73),(12,61),(18,46),(23,31),(25.7,15),(26.3,6)],48)
        _link('GNSS_L' if s<0 else 'GNSS_R',root,at=(x,BRIDGE,1017))
        for f in (-1,1):
            d=g.local((s*302,f*45,922),(-17*f,0,-s*f*20),mirror=(1,f,1))
            d.box('trim',(0,0,0),(51,55,49),6,2,'Y')
            d.cyl('black','Y',(0,28,0),18,9,22,1)
            _lens(d.local((0,32,0)),14,False,20)
    for x in (-121,0,121):
        g.cyl('trim','Z',(x,-61,995),6,22,14,.5)
        g.turn('wire','Z',(x,-61,1006),[(0,4.8),(5,4.8),(65,4.1),(67,3.2),(68,1.8)],12)
    g.box('rail',(0,0,932),(111,91,49),6,1.7)
    g.box('window',(0,47,936),(96,7,28),6,1,'Y')
    _mast_hardware(g)
    g.finish()


def _sidecars(g):
    for s in (-1,1):
        a=g.local(mirror=(s,1,1))
        a.box('trim',(231,0,337),(79,166,153),9,2.6,'X')
        a.box('rail',(278,0,324),(24,164,159),13,3.3,'X')
        a.box('trim',(296,0,324),(12,154,150),11,2,'X')
        a.box('window',(303,0,324),(5,145,141),9,1.2,'X')
        a.cyl('trim','Z',(268,0,429),24,31,24,1.5)
        a.cyl('amber','Z',(268,0,462),20,35,30,1.2)
        a.cyl('rail','Z',(268,0,481),20.5,4,28,.9)
        for y in (-63,63):
            for z in (263,385):
                a.bolt('X',(305.6,y,z),1,4.1,'steel')


def build(root):
    """Populate a linked identity root. No scene reset, camera or file I/O."""
    frame=_Geometry(root,'RunningGear')
    _frame(frame)
    frame.finish()
    shell=_Geometry(root,'Enclosure')
    _shell(shell)
    _sidecars(shell)
    _equipment(shell)
    _deck(shell)
    shell.finish()
    _bridge(root)
    _gimbal(root)
    for side,label in ((-1,'L'),(1,'R')):
        pair=None
        for y,end in ((WB/2,'F'),(-WB/2,'R')):
            axle=_link('Wheel_'+end+label,root,at=(side*TRACK/2,y,ROLL_R))
            axle['axis']='X'
            axle['radius_m']=ROLL_R*.001
            axle['drive']='differential'
            if pair is None:
                pair=_wheel(axle,side)
            else:
                for source in pair:
                    _link(source.name.replace('O7_','O7_Rear_'),axle,source.data)
    bpy.context.view_layer.update()
    return root
