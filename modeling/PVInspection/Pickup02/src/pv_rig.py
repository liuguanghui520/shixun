"""HiLux double-cab *Pick-Up*: standard painted tub, bed liner and drop gate.

Blender 4.3, no linked assets. Body coordinates in metres, +Y forward, +Z up.
Construction coordinates in millimetres: X to the right, T towards the rear,
H above the ground. B1 p.2 last row is the guide for the pressings. The tailgate
rotates 0..+90 degrees on local X. The check-strap mounts are modelled separately.
"""
from math import pi, tau, sin, cos, atan2, sqrt, exp, radians, hypot
import bpy
import bmesh
from mathutils import Vector

AXLE = 1385
ZAXLE = 388.15
HINGE = (0., -2.468, .810)


def _palette():
    def finish(name, rgb, metallic, rough, coat=0, power=0):
        m = bpy.data.materials.get(name)
        if m:
            return m
        m = bpy.data.materials.new(name)
        m.use_nodes = True
        rgb = tuple((int(rgb[i:i+2],16)/255)**2.2 for i in (0,2,4)) + (1.,)
        m.diffuse_color, m.metallic, m.roughness = rgb, metallic, rough
        b = m.node_tree.nodes.get('Principled BSDF')
        for key,value in [('Base Color',rgb), ('Metallic',metallic), ('Roughness',rough),
                          ('Coat Weight',coat), ('Coat Roughness',.125),
                          ('Emission Color',rgb), ('Emission Strength',power)]:
            b.inputs[key].default_value = value
        return m
    return {
        'body':finish('Paint_PearlWhite','f4f4f2',.2,.23,.55),
        'liner':finish('Bed_GrainedPE','33383d',0,.68),
        'rib':finish('Bed_Burnished','434749',.04,.53),
        'pvc':finish('Bed_FenderGuard','282c30',.01,.42),
        'seal':finish('Bed_Epdm','15181b',0,.66),
        'black':finish('Bed_Shadow','08090a',0,.85),
        'trim':finish('Bed_BlackSatin','242830',.22,.28,.22),
        'inox':finish('Bed_Steel','b4babf',.84,.24,.13),
        'chrome':finish('Bed_Brightwork','d5dde4',.9,.19,.22),
        'bumper':finish('Bed_Titanium','8a8f94',.78,.31,.18),
        'charcoal':finish('Bed_Phosphate','41474e',.67,.34),
        'ruby':finish('Bed_RubyLens','990c13',.13,.15,.67),
        'wine':finish('Bed_SmokedRuby','4e060d',.22,.19,.52),
        'on':finish('Light_Tail_On','ff1320',.08,.19,.47,1.72),
        'prism':finish('Bed_Prism','df1220',.21,.18,.47,.16),
        'clear':finish('Bed_ClearLens','cad1dc',.34,.13,.7),
        'signal':finish('Bed_AmberLens','eb6d0f',.22,.15,.63),
        'plate':finish('Bed_PlateReflector','f2f6fc',.2,.29,.1,.24),
    }


def _link(name, mesh, parent, xyz=(0,0,0)):
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.location = xyz
    if mesh is None:
        obj.empty_display_size = .060
    return obj


class _Parts:
    """Closed profile sweeps. Share rings within each pressing, never across parts."""
    def __init__(self, palette):
        self.palette = palette
        self.v = []
        self.f = []
        self.slot = {}

    def _face(self, ids, mat):
        self.f.append((tuple(ids), self.slot.setdefault(mat,len(self.slot))))

    def loft(self, sections, mat, ends=None, bands=None):
        first, prev = None, None
        for sec in sections:
            sec = list(sec)
            n = len(sec)
            ids = list(range(len(self.v), len(self.v)+n))
            self.v.extend(sec)
            if first is None:
                first = ids
            else:
                for k in range(n):
                    self._face((prev[k-1],prev[k],ids[k],ids[k-1]),
                               bands.get(k,mat) if bands else mat)
            prev = ids
        self._face(reversed(first), ends or mat)
        self._face(prev, ends or mat)

    def plate(self, c, size, mat, r=0, axis=2, n=3, lip=0, warp=None):
        """Rounded rectangle with rolled edge in the plane perpendicular to axis."""
        a,b = (axis+1)%3,(axis+2)%3
        w,h,d = size[a]/2, size[b]/2, size[axis]/2
        r = min(r,.985*w,.985*h)
        lip = min(lip,d*.98,r*.96)
        outline = [(sx*(w-r),sy*(h-r),cos((j+i/n)*pi/2),sin((j+i/n)*pi/2))
                   for j,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1)))
                   for i in range(n+1 if r else 1)]
        def ring(q, rad):
            for cx,cy,u,v in outline:
                pt=list(c)
                pt[axis]+=q
                pt[a]+=cx+rad*u
                pt[b]+=cy+rad*v
                yield warp(*pt) if warp else tuple(pt)
        profile=[(-d,r-lip),(d,r-lip)]
        if lip:
            profile[1:1]=[(-d+lip,r),(d-lip,r)]
        self.loft((ring(*e) for e in profile),mat)

    def rod(self, a, b, rad, mat, n=12, bevel=0):
        va,vb=Vector(a),Vector(b)
        axis=(vb-va).normalized()
        u=axis.orthogonal().normalized()
        v=axis.cross(u)
        dirs=[cos(i*tau/n)*u+sin(i*tau/n)*v for i in range(n)]
        bevel=min(bevel,rad*.8,(vb-va).length*.44)
        path=[(va,rad-bevel),(vb,rad-bevel)]
        if bevel:
            path[1:1]=[(va+axis*bevel,rad),(vb-axis*bevel,rad)]
        self.loft(([tuple(o+t*r) for t in dirs] for o,r in path),mat)

    def handle(self, path, r, mat, n=10):
        pts=list(map(Vector,path))
        cross=(pts[-1]-pts[0]).cross(pts[len(pts)//2]-pts[0]).normalized()
        sections=[]
        for i,p in enumerate(pts):
            direction=(pts[min(i+1,len(pts)-1)]-pts[max(i-1,0)]).normalized()
            side=direction.cross(cross)
            sections.append([tuple(p+cross*(r*cos(j*tau/n))+side*(r*sin(j*tau/n))) for j in range(n)])
        self.loft(sections,mat)

    def finish(self, name, parent, origin=(0,0,0)):
        mesh = bpy.data.meshes.new(name)
        ox,oy,oz=origin
        mesh.from_pydata([(x*.001-ox,-t*.001-oy,z*.001-oz) for x,t,z in self.v],
                         [],[f[0] for f in self.f])
        for key in self.slot:
            mesh.materials.append(self.palette[key])
        mesh.polygons.foreach_set('material_index',[f[1] for f in self.f])
        bm=bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        for edge in bm.edges:
            edge.smooth = edge.calc_face_angle(0.) < radians(39.)
        for face in bm.faces:
            face.smooth=True
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        return _link(name,mesh,parent)


def _ease(v):
    v=max(0.,min(1.,v))
    return v*v*(3-2*v)


def _arc(u):
    # Flatter crown with a pressed shoulder, and a circular lower return.
    s=sin(u)
    c=cos(u)
    return AXLE+447*c*(1+.105*s*s),ZAXLE+452*s*(1+.055*c*c)


def _width(t,z):
    # Taper, rear corner and the narrow catch-light along the belt crease.
    q=_ease((t-2260)/277)
    arch=hypot(t-AXLE,(z-ZAXLE)*.987)
    x=870+7*sin((t-900)*.00158)-4*_ease((1035-t)/157)-36*q
    x+=42*(1-_ease((arch-466)/106))
    x+=10*exp(-((z-1119)/62)**2)-4*exp(-((z-1138)/9)**2)
    x-=21*_ease((z-1144)/119)
    x-=14*_ease((630-z)/145)
    return x


def _side(m,s):
    # Floor return, wheel arch and rising rear valance in one continuous panel.
    start,end=.197,pi-.197
    arc=[_arc(end+(start-end)*i/76) for i in range(77)]
    ts=[(878,482),(882,480),(890,479),(908,478),(925,477)]
    ts+=arc
    ts+=[(1842,479),(1858,480),(1900,484),(1950,491),(2020,503),
         (2080,515),(2140,527),(2200,536),(2250,543),(2290,551),(2330,561),
         (2370,573),(2400,586),(2435,601),(2460,613),(2480,623),(2494,632)]
    rows=[]
    for t,b in ts:
        w=_width
        f=7*_ease((890-t)/12)
        zlist=[b,b+5,b+14,b+24,b+39,b+55,b+71,b+90,b+110,b+132,
               b+153,b+177, (b+177+1045)/2,1045,1064,1080,1094,1104,
               1112,1118,1124,1130,1135,1139,1143,1148,1156,1170,1188,1210,1231,1240]
        seq=[(w(t,z)-f-(3 if z==b else 0),z) for z in zlist]
        seq += [(w(t,1247)-f-1,1247),(w(t,1247)-f-6,1254),
                (w(t,1247)-f-12,1257),(782,1257),(765,1253),(758,1243),
                (757,max(b+98,816)),(758,max(b+43,789)),
                (774,b+7),(781,b+2)]
        rows.append([(s*x,t,z) for x,z in seq])
    m.loft(rows,'body',bands={36:'liner',37:'liner',38:'liner',39:'liner',40:'pvc',0:'pvc'})
    # Black rolled wheel lip and wheelhouse liner.
    rings=[]
    for t,h in arc:
        y,z=t-AXLE,h-ZAXLE
        length=hypot(y,z)
        y,z=y/length,z/length
        x=_width(t,h)
        rings.append([(s*a,t+y*w,h+z*w) for a,w in [
            (626,-1.5),(906,-1.5),(max(915,x+5),-.35),(x+8,2.5),
            (x+8,13.5),(x+6,21),(x+3,25.5),(x-1,26.5),(x-5,23),
            (x-6,5),(626,5)]])
    m.loft(rings,'pvc',bands={0:'seal',1:'seal'})
    # Rear flap with pressed strakes and stamped fasteners.
    def slant(x,t,z): return x,t+(470-z)*.162,z
    m.plate((s*775,1841,373),(266,17,250),'pvc',19,1,4,3,slant)
    for x in [672,717,762,807,852]:
        m.plate((s*x,1850,363),(8,5,171),'pvc',3,1,2,1,slant)
    for x in [674,778,876]:
        m.rod((s*x,1846,478),(s*x,1853,478),5,'charcoal',8)
    # A mud shield follows the leading lip of the tub. The thin yielding web
    # sits inboard of the quarter skin and keeps the cab-to-tub gap in shadow.
    m.plate((s*785,868,874),(9,54,697),'seal',12,0,4,3)
    # Rolled bed rail with stake pockets.
    def rail(x,t,z):return x+s*(_width(t,1240)-850)*((abs(x)-753)/97),t,z
    m.plate((s*806,1676,1258),(110,1578,14),'pvc',15,2,5,4,rail)
    for k in range(3):
        m.plate((s*(781+22*k),1692,1265),(6,1490,2),'rib',2,2,2,0,rail)
    for t in [970,2368]:
        m.plate((s*803,t,1266),(58,85,3),'seal',8,2,3,1,rail)
        m.plate((s*803,t,1268),(38,65,2),'black',6,2,3,0,rail)
    # Filler with gasket and flush cover, vehicle left.
    if s<0:
        def warp(x,t,z):return -_width(t,z)+x,t,z
        m.plate((-1,1002,988),(5,179,151),'seal',26,0,7,1,warp)
        m.plate((-4,1002,988),(5,171,143),'body',23,0,7,1.5,warp)
        m.plate((-7,1079,987),(2,5,32),'pvc',2,0,4,0,warp)


def _liner(m):
    # Bedliner rises over the tyre envelopes. Matching underside to retain clearance.
    m.plate((0,1642,784),(1100,1512,36),'liner',8,2,2,3)
    m.plate((0,899,1021),(1610,42,458),'body',10,1,4,7)
    m.plate((0,922,1025),(1518,11,439),'liner',10,1,3,4)
    m.plate((0,905,1256),(1548,51,19),'pvc',11,2,4,4)
    for i in range(-10,11):
        m.plate((i*69,930,1025),(32,12,374),'rib',13,1,3,5)
    for i in range(-10,11):
        m.plate((i*51,1658,805),(28,1431,12),'rib',10,2,4,4)
    for s in (-1,1):
        arch=[(887,802),(915,802),(945,804),(970,814),(1030,863),(1100,916),
              (1145,934),(1190,943),(1250,946),(1505,946),(1585,942),(1630,932),
              (1680,913),(1740,868),(1790,827),(1816,810),(1842,803),(1880,802),
              (2010,802),(2345,802),(2398,802)]
        def ring(t,h):
            p=(h-802)/144
            return [(s*x,t,z) for x,z in [(545,769),(545,799),(553,802),(572,802),
                     (584,802+5*p),(596,802+p*29),(609,h-17*p),(616,h-5*p),
                     (629,h),(771,h),(780,h-27),(638,h-27),(622,h-36-17*p),
                     (603,769)]]
        m.loft([ring(t,h) for t,h in arch],'liner')
        for x in [633,685,737]:
            m.plate((s*x,2123,805),(28,501,12),'rib',10,2,3,4)
            m.plate((s*x,1385,948),(25,263,9),'rib',9,2,3,3)
        m.plate((s*757,1661,1021),(14,1470,464),'liner',8,0,3,4)
        for t in [1020,1180,1340,1500,1660,1820,1980,2140,2300]:
            bottom=964 if t<=1750 else 820
            m.plate((s*747,t,(1190+bottom)/2),(15,82,1190-bottom),'liner',19,0,4,6)
        for t in [971,2315]:
            m.plate((s*731,t,1114),(38,83,100),'pvc',11,0,3,5)
            m.plate((s*712,t,1114),(5,61,84),'charcoal',8,0,3)
            m.handle([(s*x,t+y,1116) for x,y in [(714,-20),(685,-20),(681,-16),
                       (680,-10),(680,10),(681,16),(685,20),(714,20)]],4.4,'inox')
            for z in [1085,1144]:
                m.rod((s*710,t,z),(s*705,t,z),5.5,'inox',6)
        # Finished return on rear jamb, striker and stay anchor.
        m.plate((s*781,2447,1006),(100,143,475),'body',16,0,4,6)
        for z in (907,1159):
            m.plate((s*730,2461,z),(6,57,51),'charcoal',7,0,3,2)
            m.rod((s*730,2462,z),(s*725,2462,z),10,'inox',12,1.2)
    m.plate((0,2391,786),(1460,14,32),'charcoal',4,2,3,2)
    m.plate((0,2399,794),(1429,4,13),'seal',3,1)


def _tailgate(m,tub):
    # Rolled upper lip, slightly convex rear face and a deep pressed finger recess.
    def rear(x,z):
        a=abs(x)
        q=_ease((z-765)/85)
        catch=5*exp(-((z-886-24*a/720)/12)**2)
        crease=3*exp(-((z-1060-28*a/720)/9)**2)
        pocket=_ease((290-a-(1170-z)*.56)/36)*_ease((z-1035)/22)*_ease((1200-z)/24)
        return 2526+9*q-10*(a/720)**2+catch+crease-25*pocket
    zt=[778,782,788,800,818,837,856,868,877,884,891,898,905,915,931,959,1008,
        1026,1035,1041,1048,1056,1063,1070,1078,1087,1096,1111,1128,1144,
        1164,1176,1183,1189,1195,1201,1212,1225,1238,1246,1251]
    xs=sorted({-718,-716,-711,711,716,718,0,*range(-700,701,25),*range(-288,289,8)})
    rows=[]
    for x in xs:
        edge=5*_ease((abs(x)-709)/9)
        rows.append([(x,2417+edge,778),(x,2421,775),(x,2508,775)] +
                    [(x,rear(x,z)-edge-(6 if z in [778,1251] else 0),z) for z in zt] +
                    [(x,2513,1256),(x,2425,1256),(x,2417+edge,1247)])
    m.loft(rows,'body')
    p=m.plate
    p((0,2471,1256),(1438,130,18),'pvc',14,2,5,4)
    for t in (2434,2450,2466,2482,2498,2514):
        p((0,t,1265),(1368,5,2),'rib',2,2,2)
    p((0,2416,1020),(1368,14,431),'liner',18,1,4,5)
    for x in range(-612,613,68):
        p((x,2408,1024),(33,9,349),'rib',13,1,3,3)
    for s in [-1,1]:
        for z in (859,1030,1180):
            m.rod((s*662,2410,z),(s*662,2404,z),6,'charcoal',10,1)
            m.rod((s*662,2405,z),(s*662,2403,z),3,'seal',6)
        # Pintles and the moving half of each hinge.
        tub.rod((s*703,2468,810),(s*742,2468,810),16,'charcoal',16,2)
        m.rod((s*691,2468,810),(s*721,2468,810),20,'inox',20,1.8)
        for z in [914,1121]:
            p((s*718,2467,z),(4,47,69),'charcoal',7,0,3,1)
            m.rod((s*720,2467,z),(s*722,2467,z),10,'inox',16,1)
            m.rod((s*721,2467,z),(s*723,2467,z),4.5,'black',6)
    # Black grip, inset camera and physical release paddle.
    p((0,2513,1128),(387,22,99),'trim',24,1,6,7)
    p((0,2525,1119),(274,9,52),'black',19,1,5,4)
    p((0,2531,1136),(267,18,37),'pvc',11,1,5,5)
    p((0,2534,1148),(258,14,9),'bumper',4,1,4,2)
    m.rod((161,2524,1132),(161,2532,1132),12,'chrome',18,1.3)
    m.rod((161,2532,1132),(161,2533,1132),8,'trim',18)
    p((161,2534,1132),(9,2,2),'black')
    m.rod((-161,2522,1127),(-161,2532,1127),14,'pvc',18,2)
    m.rod((-161,2532,1127),(-161,2535,1127),10,'seal',20,1.2)
    m.rod((-161,2534,1127),(-161,2536,1127),6,'trim',20,1.3)
    # Narrow high brake repeater, diffuser bars.
    p((0,2532,1221),(349,12,30),'wine',12,1,5,3)
    p((0,2538,1221),(338,7,23),'ruby',10,1,4,2)
    for x in range(-147,148,21):
        p((x,2542,1221),(17,3,11),'on',4,1,2,1)


def _lights(m,s):
    p=m.plate
    # Cluster curves around the body at a shallow angle. Sections share their
    # curved lens profile. The translating outer edge makes the shoulder pointed.
    def taper(z):
        return 206*_ease((z-842)/393)+28*_ease((836-z)/47)
    def f(x,t,z):
        q=abs(x)-728
        return s*x,t-0.0017*q*q,z
    def strip(x,z,w,h,t,d,col,r=4):
        p((x,t,z),(w,d,h),col,r,1,4,min(2,d*.18),f)
    strip(790,994,128,483,2519,29,'seal',17)
    strip(791,1000,124,461,2530,26,'wine',15)
    strip(791,1002,119,450,2538,19,'ruby',13)
    strip(790,1102,102,207,2546,7,'wine',11)
    strip(790,1095,81,157,2550,5,'ruby',10)
    for j in range(9):
        strip(790,1031+j*16,72,11,2553,4,'prism',4)
    for x in [745,835]:
        strip(x,1102,9,180,2552,6,'on',4)
    for z in [1016,1188]:
        strip(790,z,95,11,2552,6,'on',4)
    # Clear indicator and reverse-light prisms, lower tail marker.
    strip(790,967,112,53,2548,10,'clear',7)
    strip(790,906,112,52,2548,10,'clear',7)
    for z,col in [(967,'signal'),(906,'chrome')]:
        for j in range(12):
            strip(746+j*8,z,4.7,36,2553,4,col,2)
    strip(790,826,106,88,2547,10,'wine',8)
    for j in range(5):
        strip(790,799+j*13,92,8,2553,4,'prism',3)
    strip(790,785,89,10,2555,4,'on',3)
    for iz,mat,d in [(0,'seal',4),(5,'wine',8),(10,'ruby',12)]:
        rows=[]
        for i in range(42):
            z=787+iz+i*(435-2*iz)/41
            a=2214+taper(z)+iz
            b=2499
            rows.append([(s*(_width(t,z)+u),t,z) for t,u in (
                         [(a,-4),(a,d*.35),(a+3,d*.9)] +
                         [(a+(b-a)*j/8,d) for j in range(1,8)] +
                         [(b,d-2),(b+10,d-9),(b+9,-8),((a+b)/2,-11)])])
        m.loft(rows,mat)
    for j in range(19):
        z=827+19*j
        a=2240+taper(z)
        b=2483
        hi=4 if j<10 else 3
        rows=[]
        for k in range(10):
            t=a+(b-a)*k/9
            rows.append([(s*(_width(t,z+zoff)+dx),t,z+zoff) for dx,zoff in
                        [(10,-hi),(14,-hi),(15,0),(14,hi),(10,hi)]])
        m.loft(rows,'prism' if j<11 else 'wine')
    for k in (0,1):
        rows=[]
        for i in range(33):
            z=833+i*11
            t=2231+taper(z) if k==0 else 2485
            rows.append([(s*(_width(t+off,z)+dx),t+off,z) for dx,off in
                       [(9,-4),(14,-4),(15,-2),(15,2),(14,4),(9,4)]])
        m.loft(rows,'wine')


def _mark(m, code, x, y, z, scale, mat):
    # Extruded linework. Registration stays geometry in glTF, even without fonts.
    curves={
      'P':[(0,0),(0,1),(.48,1),(.596,.975),(.66,.87),(.66,.645),(.587,.55),(.46,.52),(0,.52)],
      'V':[(0,1),(.29,0),(.37,0),(.66,1)],
      '0':[(.15,0),(.51,0),(.61,.045),(.66,.15),(.66,.85),(.61,.955),(.51,1),(.15,1),
           (.05,.955),(0,.85),(0,.15),(.05,.045),(.15,0)],
      '2':[(0,.82),(.04,.935),(.15,1),(.5,1),(.612,.95),(.66,.84),(.66,.70),(.59,.57),(.04,.12),(0,0),(.66,0)],
      '4':[(.52,0),(.52,1),(.44,1),(0,.35),(0,.3),(.67,.3)],
      'X':[(0,1),(.66,0)],'x':[(0,0),(.66,1)],
    }
    for i,ch in enumerate(code):
        if ch==' ':continue
        q=x+(i-(len(code)-1)*.5)*scale*.93
        for k in ([ch,'x'] if ch=='X' else [ch]):
            pts=[(q+(u-.33)*scale,z+(v-.5)*scale) for u,v in curves[k]]
            for a,b in zip(pts,pts[1:]):
                dx,dz=b[0]-a[0],b[1]-a[1]
                r=scale*.074/hypot(dx,dz)
                seq=[(a[0]-dz*r,a[1]+dx*r),(b[0]-dz*r,b[1]+dx*r),
                     (b[0]+dz*r,b[1]-dx*r),(a[0]+dz*r,a[1]-dx*r)]
                m.loft([[(u,t,v) for u,v in seq] for t in (y-2,y+1)],mat)
            for u,v in pts:
                m.rod((u,y-1.6,v),(u,y+1.1,v),scale*.074,mat,10)


def _bumper(m):
    p=m.plate
    # Wrapped rear impact beam. Textured step pads cap two metallic corner shells.
    p((0,2472,646),(1640,124,193),'pvc',25,1,4,12)
    p((0,2533,548),(1106,142,216),'trim',35,1,6,21)
    p((0,2594,466),(992,45,57),'bumper',18,1,4,8)
    for s in [-1,1]:
        def wrap(x,t,z):
            u=_ease((abs(x)-710)/185)
            return x-11*s*u*_ease((z-547)/120),t-u*91,z+u*9
        p((s*651,2492,564),(502,262,245),'bumper',46,1,6,23,wrap)
        p((s*661,2495,677),(481,270,44),'pvc',20,2,5,8,wrap)
        p((s*652,2569,696),(416,103,13),'seal',16,2,4,4,wrap)
        for j in range(16):
            p((s*(463+24*j),2566,702),(12,83,10),'rib',5,2,3,2,wrap)
        p((s*766,2619,534),(140,14,32),'seal',12,1,5,3,wrap)
        p((s*766,2626,534),(129,7,23),'ruby',9,1,5,2,wrap)
        for x in (484,675):
            m.rod((s*x,2621,590),(s*x,2625,590),13,'seal',16,1.5)
            m.rod((s*x,2624,590),(s*x,2627,590),10,'bumper',16,1)
        p((s*328,2599,622),(63,23,42),'pvc',9,1,4,4)
        p((s*327,2611,614),(44,7,12),'clear',4,1,3,2)
    # Black registration plate with raised white strokes and stainless frame.
    p((0,2605,588),(481,19,158),'seal',10,1,4,4)
    p((0,2615,588),(457,8,141),'chrome',9,1,4,2)
    p((0,2620,588),(449,5,133),'trim',7,1,4,1.5)
    _mark(m,'PV 02',0,2624,588,76,'plate')
    for s in [-1,1]:
        m.rod((s*205,2622,588),(s*205,2627,588),6,'inox',12,1)
    p((0,2395,735),(1440,59,53),'charcoal',8,1,4,4)


def build(root):
    materials=_palette()
    tub=_Parts(materials)
    lamps=_Parts(materials)
    gate=_Parts(materials)
    for s in (-1,1):
        _side(tub,s)
        _lights(lamps,s)
    _liner(tub)
    _bumper(tub)
    _tailgate(gate,tub)
    tub.finish('Pickup_Bed',root)
    lamps.finish('Rear_Clusters',root)
    pivot=_link('Tailgate',None,root,HINGE)
    gate.finish('Tailgate_Panel',pivot,HINGE)
    return pivot

