"""Cleaner 10 interior. Blender 4.3.2, mm converted to metres at mesh creation.

The shell, floor plate and glazing belong to the cab. This module builds the
left-hand driving station and twin-stick implement station. A1 p.5 informs
the latter. Upholstery, binnacle scales and HMI layout are design estimates.
Moving parts are neutral at rest. Apply positive rotations around the local
Y axes of SteeringWheel and SpeedNeedle, after the wheel's mounting angle.
"""
from math import sin, cos, pi, tau, radians
import bpy
import bmesh
from mathutils import Vector, Matrix


_PBR = {
    # linear RGB, metallic, roughness
    'Graphite': ((.047, .055, .065), .05, .54),
    'Shadow': ((.006, .008, .011), .04, .58),
    'Leather': ((.022, .026, .033), .01, .39),
    'Rubber': ((.013, .016, .020), .00, .73),
    'Slate': ((.121, .146, .171), .04, .52),
    'Fabric': ((.082, .105, .129), .00, .84),
    'Insert': ((.156, .189, .214), .00, .85),
    'Headliner': ((.257, .254, .240), .00, .78),
    'Piping': ((.427, .316, .162), .00, .67),
    'Alloy': ((.436, .498, .529), .78, .29),
    'Steel': ((.134, .149, .164), .60, .43),
    'Blue': ((.034, .071, .165), .25, .37),
    'Red': ((.624, .019, .009), .02, .32),
    'Amber': ((.949, .331, .019), .08, .36),
    'Ivory': ((.789, .816, .791), .09, .42),
    'LCD': ((.004, .024, .038), .14, .21),
    'Readout': ((.186, .828, .883), .01, .27),
}


def _material(key):
    name = 'PV10_Cabin_' + key
    m = bpy.data.materials.get(name)
    if m:
        return m
    rgb, met, rough = _PBR[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (*rgb, 1.)
    m.metallic, m.roughness = met, rough
    inputs = m.node_tree.nodes.get('Principled BSDF').inputs
    inputs['Base Color'].default_value = m.diffuse_color
    inputs['Metallic'].default_value = met
    inputs['Roughness'].default_value = rough
    if key in ('Readout', 'LCD'):
        inputs['Emission Color'].default_value = (*rgb, 1.)
        inputs['Emission Strength'].default_value = .78 if key == 'Readout' else .35
    if key in ('Insert', 'Fabric'):
        inputs['Sheen Weight'].default_value = .21
        inputs['Sheen Roughness'].default_value = .69
    return m


def _rx(a):
    return Matrix.Rotation(radians(a), 3, 'X')


def _ry(a):
    return Matrix.Rotation(radians(a), 3, 'Y')


def _rounded(w, d, r, n):
    a, b = w/2, d/2
    if r <= 0:
        return [(a,b), (-a,b), (-a,-b), (a,-b)]
    r = min(a*.98, b*.98, r)
    ring = []
    for i, (sx,sy) in enumerate(((1,1), (-1,1), (-1,-1), (1,-1))):
        for j in range(n+1):
            t = (i + j/n) * pi/2
            ring.append((sx*(a-r)+r*cos(t), sy*(b-r)+r*sin(t)))
    return ring


class _Batch:
    def __init__(self):
        self.v, self.f, self.m, self.slots = [], [], [], {}

    def _shell(self, material, rings, loop=False):
        n, k, j = len(rings[0]), len(rings), len(self.v)
        m = self.slots.setdefault(material, len(self.slots))
        start = len(self.f)
        self.v.extend(p for row in rings for p in row)
        for i in range(k if loop else k-1):
            a, b = j+i*n, j+(i+1)%k*n
            for u in range(n):
                v = (u+1)%n
                self.f.append((a+u, a+v, b+v, b+u))
        if not loop:
            self.f.extend((tuple(range(j+n-1,j-1,-1)), tuple(range(j+(k-1)*n,j+k*n))))
        self.m.extend([m]*(len(self.f)-start))

    def loft(self, mat, rows, n=3):
        # Centre X/Y, elevation Z, total width/depth, corner radius
        self._shell(mat, [[(x+a,y+b,z) for a,b in _rounded(w,d,r,n)]
                          for x,y,z,w,d,r in rows])

    def box(self, mat, p, dim, bevel=0, rot=None, n=1):
        w, d, h = dim
        r = min(bevel, min(dim)*.43)
        f = min(r*.62, h*.28)
        layers = [(-h/2, f),(-h/2+f, 0),(h/2-f, 0),(h/2, f)] if r else [(-h/2,0),(h/2,0)]
        rings = [[(a,b,z) for a,b in _rounded(w-2*s, d-2*s, r-s, n)] for z,s in layers]
        if rot is not None:
            self._shell(mat, [[Vector(p) + rot @ Vector(v) for v in row] for row in rings])
        else:
            x,y,z = p
            self._shell(mat, [[(a+x,b+y,c+z) for a,b,c in row] for row in rings])

    def path(self, mat, coords, radius, n=8, loop=False):
        ps = list(map(Vector, coords))
        rr = radius if isinstance(radius,(tuple,list)) else [radius]*len(ps)
        rings = []
        u = None
        for i, p in enumerate(ps):
            a = ps[i-1] if i or loop else p
            b = ps[(i+1)%len(ps)] if i+1<len(ps) or loop else p
            axis = ((p-a).normalized()+(b-p).normalized()).normalized()
            if u is None:
                u = axis.orthogonal().normalized()
            v = axis.cross(u).normalized()
            u = v.cross(axis)
            rings.append([p + rr[i]*(cos(tau*j/n)*u + sin(tau*j/n)*v) for j in range(n)])
        self._shell(mat, rings, loop)

    def disc(self, mat, p, radius, depth, n=20):
        x,y,z = p
        self.path(mat, [(x,y+depth/2,z),(x,y-depth/2,z)], radius, n)

    def loop(self, mat, p, radius, tube, steps=32, n=6, axis='Y'):
        x,y,z = p
        rings = []
        for i in range(steps):
            a = tau*i/steps
            rings.append([])
            for j in range(n):
                b = tau*j/n
                r = radius + tube*cos(b)
                dx, dy, dz = r*cos(a), tube*sin(b), r*sin(a)
                rings[-1].append((x+dx,y+dy,z+dz) if axis=='Y' else (x+dx,y+dz,z+dy))
        self._shell(mat, rings, True)

    def link(self,name,parent,position=(0,0,0),rot=None,offset=(0,0,0)):
        mesh = bpy.data.meshes.new(name)
        shift = Vector(offset)
        mesh.from_pydata([(Vector(v)-shift)*.001 for v in self.v],[],self.f)
        for key in self.slots:
            mesh.materials.append(_material(key))
        mesh.polygons.foreach_set('material_index',self.m)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.polygons.foreach_set('use_smooth',[True]*len(mesh.polygons))
        mesh.set_sharp_from_angle(angle=radians(41))
        # One metre texture scale, dominant plane of each face.
        uv = mesh.uv_layers.new(name='UVMap')
        vals = [0.]*(2*len(mesh.loops))
        for f in mesh.polygons:
            axis = max(range(3), key=lambda i: abs(f.normal[i]))
            u,v = (axis+1)%3,(axis+2)%3
            for j in f.loop_indices:
                co = mesh.vertices[mesh.loops[j].vertex_index].co
                vals[2*j],vals[2*j+1] = co[u], co[v]
        uv.data.foreach_set('uv',vals)
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        obj.parent = parent
        obj.location = Vector(position)*.001
        if rot is not None:
            obj.rotation_euler = rot.to_euler()
        return obj


def _stick(m,x):
    m.box('Blue',(x,1385,1922),(112,194,89),11,n=2)
    m.box('Slate',(x,1381,1966),(108,186,12),5)
    m.box('Shadow',(x,1323,1973),(76,42,6),2)
    for k in (-1,1):
        m.box('Amber' if k<0 else 'Leather',(x+19*k,1323,1978),(23,26,10),3)
    m.path('Shadow',[(x,1416,1971+i*5) for i in range(11)],
           [46,47,39,44,36,41,34,38,30,34,28],16)
    m.path('Red',[(x,1416,2020),(x,1416,2026)],30,16)
    m.path('Graphite',[(x,1416,2025),(x,1416,2038),(x,1426,2080),
                         (x,1436,2098),(x,1441,2119),(x,1441,2128)],
           [27,21,19,27,29,25],16)
    m.box('Shadow',(x,1426,2119),(44,19,33),5,_rx(-23))
    for k in (-1,1):
        m.box('Slate',(x+k*10,1418,2121),(15,12,23),4,_rx(-23))
    m.disc('Amber',(x,1409,2095),7,8,12)


def _seat(root,x):
    m = _Batch()
    operator = x>0
    for k in (-1,1):
        u = x+166*k
        m.box('Steel',(u,1080,1448),(53,512,42),7)
        m.box('Shadow',(u,1080,1472),(39,447,20),4)
    m.box('Graphite',(x,1060,1496),(402,420,49),14,n=2)
    if operator:
        m.path('Alloy',[(x,1060,1516),(x,1060,1544)],191,36)
        m.loop('Shadow',(x,1060,1532),188,8,36,6,'Z')
    z0 = 1541 if operator else 1518
    m.loft('Rubber',[(x,1060,z0+(1652-z0)*i/14,366+i%2*32,336+i%2*31,43)
                     for i in range(15)],2)
    m.box('Graphite',(x,1084,1671),(459,463,69),20,n=3)
    m.box('Leather',(x,1083,1712),(486,506,74),29,n=3)
    m.loft('Fabric',[(x,1102,1723,469,480,51),(x,1096,1760,493,526,53),
                     (x,1091,1787,470,526,53),(x,1090,1801,399,498,54)])
    for j in range(5):
        v = 993+j*77
        m.loft('Insert',[(x,v,1791,310,78,15),(x,v,1805,310,75,14),
                          (x,v,1810,288,64,14)],2)
    # Tilted back shell, sculpted lumbar and shoulder areas, transverse pleats.
    m.loft('Leather',[(x,876,1718,427,124,37),(x,872,1805,474,148,53),
                       (x,828,2110,470,132,45),(x,798,2255,435,113,40),
                       (x,795,2294,370,104,38),(x,794,2307,308,78,28)])
    m.loft('Fabric',[(x,937,1797,414,94,40),(x,928,1880,427,141,46),
                      (x,885,2050,420,123,45),(x,848,2220,409,114,40),
                      (x,838,2286,347,90,34)])
    for j in range(7):
        z = 1846+63*j
        y = [997,992,975,963,950,937,923][j]
        m.loft('Insert',[(x,y-26,z-32,290,54,17),(x,y-21,z-23,300,70,19),
                          (x,y-28,z+19,300,70,19),(x,y-31,z+31,290,54,16)],2)
    for k in (-1,1):
        u = x+196*k
        m.loft('Fabric',[(u,1114,1773,79,439,29),(u,1110,1799,101,447,34),
                          (u,1102,1819,88,412,34),(u,1070,1827,47,320,20)])
        m.path('Piping',[(u-25*k,918,1825),(u-25*k,1227,1825),
                         (u-25*k,1285,1817),(u-25*k,1324,1802)],1.8,6)
        m.loft('Fabric',[(u,939,1804,79,128,29),(u,944,1871,101,172,38),
                          (u,902,2047,89,157,35),(u,862,2188,82,133,30),
                          (u-25*k,841,2253,68,112,28)])
        m.path('Piping',[(u-22*k,1000,1810),(u-22*k,1030,1870),
                         (u-22*k,979,2047),(u-22*k,928,2188),
                         (u-42*k,897,2253)],1.8,6)
        # Recessed double stitch at the outer edges of the woven centre.
        for j in range(7):
            z = 1846+63*j
            y = [997,992,975,963,950,937,923][j]
            for d in (-16,-6,4,14):
                m.box('Fabric',(x+127*k,y+10-(d+1.5)/6,z+d),
                      (2.1,2.3,6.8),0,_rx(9.5))
        for j in range(5):
            for d in (-19,-9,1,11,21):
                m.box('Fabric',(x+126*k,993+77*j+d,1810),(2,6,1.6))
        m.path('Alloy',[(x+k*78,807,2294),(x+k*78,807,2378)],9,12)
        m.box('Shadow',(x+k*78,807,2307),(36,42,15),6)
        arm = x+k*298
        m.path('Steel',[(x+k*222,901,1900),(arm,901,1900)],33,16)
        m.box('Graphite',(arm,1100,1919),(77,448,58),17,n=2)
        m.box('Leather',(arm,1089,1951),(95,404,51),18,n=3)
        if operator:
            _stick(m,arm)
    m.loft('Fabric',[(x,803,2342,235,114,36),(x,804,2357,276,142,45),
                     (x,796,2469,275,138,45),(x,796,2498,247,109,39),
                     (x,796,2507,206,70,28)])
    m.box('Insert',(x,862,2421),(217,31,115),13,_rx(4),3)
    m.box('Shadow',(x,879,2420),(68,4,19),1)
    for i in range(3):
        m.box('Piping',(x-20+18*i,882,2420),(9,2,11),0,_ry(22))
    sign = 1 if operator else -1
    a = x+sign*230
    m.path('Shadow',[(a,873,1711),(a+sign*22,769,2173),(a+sign*5,795,2255)],13)
    m.box('Graphite',(a,798,2244),(76,69,84),13,n=2)
    m.box('Steel',(a,829,2220),(55,17,35),6)
    m.box('Rubber',(a+sign*17,859,2040),(49,8,393),3,_rx(10))
    a = x-sign*250
    m.path('Steel',[(a,1019,1708),(a,1111,1815)],12)
    m.box('Shadow',(a,1116,1811),(44,62,64),8,_rx(-24))
    m.box('Red',(a,1124,1843),(30,35,20),5,_rx(-24))
    return m.link('Seat_Implement' if operator else 'Seat_Driver',root)


def _gauge(m,x,z,speed):
    y = 1753
    m.disc('Steel',(x,y+4,z),62,19,40)
    m.disc('Shadow',(x,y-6,z),59,4,40)
    m.loop('Alloy',(x,y-9,z),58,1.75,40,5)
    for i in range(41):
        a = -128+6.4*i
        t = radians(a)
        major = i%4==0
        r = 47 if major else 50
        col = 'Red' if i>=34 and not speed else ('Ivory' if major else 'Slate')
        m.box(col,(x+r*sin(t),y-8.5,z+r*cos(t)),
              (2.3 if major else 1.5,1.1,12 if major else 6),0,_ry(a))
    m.box('LCD',(x,y-9,z-24),(45,1.7,13))
    for i in range(7):
        m.box('Readout' if i<5 else 'Slate',(x-17+5.6*i,y-10,z-24),(4,1,6))
    if not speed:
        m.path('Amber',[(x+11,y-13,z-4),(x-42,y-13,z+16)],[3,1],6)
        m.disc('Alloy',(x,y-14,z),6,4,14)


def _pivot(name,root,position,rot=None):
    obj = bpy.data.objects.new(name,None)
    bpy.context.collection.objects.link(obj)
    obj.empty_display_size = .035
    obj.parent = root
    obj.location = Vector(position)*.001
    if rot is not None:
        obj.rotation_euler = rot.to_euler()
    return obj


def _dash(root):
    m = _Batch()
    m.loft('Graphite',[(0,2016,1544,1660,218,27),(0,1990,1585,1719,332,49),
                       (0,1972,1719,1765,389,56),(0,1974,1742,1739,376,45)],4)
    m.box('Leather',(0,1980,1746),(1768,392,40),16,n=3)
    m.box('Steel',(0,1784,1723),(1652,11,7),3)
    for x in (-684,-410,-142,142,410,684):
        m.box('Shadow',(x,2078,1766),(234,55,6),2)
        for j in range(4):
            m.box('Graphite',(x,2058+13*j,1769),(224,4,4))
    for x in (-775,-188,188,775):
        m.box('Steel',(x,1782,1658),(116,35,93),13,n=2)
        m.box('Shadow',(x,1761,1658),(101,19,78),7)
        for j in range(6):
            m.box('Slate',(x,1750,1628+12*j),(96,10,4),0,_rx(-18))
        m.box('Alloy',(x,1742,1658),(20,10,10),3)
    m.box('Slate',(481,1785,1646),(414,42,133),16,n=3)
    m.box('Shadow',(481,1764,1678),(112,13,36),5)
    m.box('Graphite',(481,1756,1684),(99,11,16),4)
    m.box('Graphite',(-485,1854,1731),(397,174,150),29,n=3)
    m.box('Leather',(-485,1838,1798),(397,194,33),14,n=3)
    m.box('Shadow',(-485,1767,1728),(368,22,131),9,n=2)
    _gauge(m,-581,1728,True)
    _gauge(m,-389,1728,False)
    m.box('LCD',(-485,1754,1731),(58,10,76),3)
    for i in range(6):
        m.box('Readout' if i!=4 else 'Amber',(-502+3*i,1748,1706+10*i),(12+6*i,2,3))
    m.box('Leather',(0,1796,1630),(251,103,197),22,n=2)
    m.box('Steel',(0,1745,1669),(217,12,77),5)
    m.box('Shadow',(0,1737,1669),(211,8,70),3)
    for i in range(7):
        x = (i-3)*29
        m.box('Red' if i==3 else 'Graphite',(x,1727,1669),(23,19,56),4)
        m.box('Ivory',(x,1717,1657),(12,2,3))
        m.box('Amber' if i in (0,3) else 'Slate',(x,1717,1687),(9,2,4))
    for x in (-74,0,74):
        m.disc('Shadow',(x,1749,1590),34,20,24)
        m.disc('Alloy',(x,1738,1590),27,16,24)
        m.disc('Graphite',(x,1727,1590),25,17,24)
        m.box('Ivory',(x,1718,1606),(4,2,12))
        for i in range(11):
            a = radians(-125+25*i)
            m.box(('Readout' if i<5 else 'Red') if x==-74 else 'Ivory',
                  (x+31*sin(a),1737,1590+31*cos(a)),(3,3,3))
    for x in (-485,485):
        m.box('Rubber',(x,1628,1433),(544,524,11),4)
        for j in range(-9,10):
            m.box('Shadow',(x+j*26,1628,1440),(11,473,4))
    for x,w in ((-638,63),(-490,80),(-373,51)):
        m.path('Steel',[(x,1889,1555),(x,1796,1467)],11,8)
        m.box('Rubber',(x,1797,1490),(w,24,99),9,_rx(-28))
        for j in (-32,-16,0,16,32):
            m.box('Slate',(x,1784+.47*j,1497+.88*j),(w-12,5,5),0,_rx(-28))
    # Steering column runs down and forward into the binnacle.
    m.path('Graphite',[(-485,1595,1883),(-485,1662,1841),(-485,1792,1760)],
           [36,53,56],24)
    for k in (-1,1):
        m.path('Leather',[(-485+k*31,1670,1832),(-485+k*117,1657,1852),
                          (-485+k*159,1654,1854)],[9,9,13],10)
        m.box('Ivory',(-485+k*143,1644,1857),(3,2,6))
    return m.link('Cabin_Dashboard',root)


def _steer(root):
    m = _Batch()
    m.loop('Leather',(0,0,0),202,18,80,12)
    m.loop('Graphite',(0,-7,0),187,2,72,5)
    m.disc('Graphite',(0,15,0),72,37,32)
    for a in (-84,84,148,-148):
        t = radians(a)
        m.box('Leather',(118*sin(t),6,118*cos(t)),(49,29,163),12,_ry(a),2)
        m.box('Steel',(116*sin(t),-9,116*cos(t)),(28,5,99),2,_ry(a))
        for r in (102,127):
            m.box('Graphite',(r*sin(t),-13,r*cos(t)),(21,7,20),3,_ry(a))
            m.box('Ivory',(r*sin(t),-17,r*cos(t)),(12,2,2),0,_ry(a))
    m.box('Graphite',(0,-8,0),(159,47,122),21,n=4)
    m.disc('Shadow',(0,-32,0),34,4,32)
    m.loop('Alloy',(0,-36,0),28,2.7,36,6)
    for x in (-13,0,13):
        m.box('Alloy',(x,-35,0),(6.5,4,18),1,_ry(22))
    wheel = _pivot('SteeringWheel',root,(-485,1600,1880),_rx(-32))
    wheel['pv_axis'] = 'local +Y, after mounting rotation'
    grip = m.link('Cabin_Grip',wheel)
    m = _Batch()
    m.path('Red',[(11,0,8.6),(0,0,0),(-40,0,-31)],[3,3,1],6)
    m.disc('Alloy',(0,-1,0),6,6,16)
    needle = _pivot('SpeedNeedle',root,(-581,1739,1728))
    needle['pv_axis'] = 'local +Y, 0 to 256 degrees for full scale'
    return grip,m.link('Cabin_Pointer',needle)


def _terminal(root):
    m = _Batch()
    m.box('Graphite',(0,1270,1513),(240,745,172),29,n=3)
    m.box('Slate',(0,1265,1609),(241,727,42),17,n=2)
    for x in (-53,53):
        m.path('Shadow',[(x,988,1627),(x,988,1634)],43,24)
        m.loop('Steel',(x,988,1634),43,4,24,6,'Z')
    m.box('Leather',(0,1263,1633),(173,180,25),10)
    m.path('Rubber',[(0,1263,1644+i*8) for i in range(9)],
           [81,74,69,67,55,53,41,40,26],20)
    m.path('Alloy',[(0,1263,1706),(-25,1251,1835)],13,12)
    m.box('Leather',(-26,1251,1850),(67,79,69),28,n=3)
    m.box('Steel',(-26,1251,1884),(49,56,6),2)
    for j in (-1,0,1):
        m.box('Ivory',(-26+12*j,1251,1888),(2,32,2))
    m.box('Ivory',(-26,1251,1888),(25,2,2))
    m.box('Steel',(39,1499,1635),(119,175,17),6)
    for j in range(3):
        m.box('Graphite',(41,1445+j*53,1651),(90,34,24),5)
        m.box('Amber' if j==1 else 'Ivory',(14,1445+j*53,1664),(15,4,3))
    m.path('Steel',[(0,1580,1617),(0,1580,1740),(80,1620,1790),(80,1642,1931)],18,12)
    m.path('Shadow',[(24,1580,1621),(38,1590,1732),(100,1600,1785),
                     (110,1654,1842),(90,1663,1903)],6,8)
    m.box('Graphite',(80,1629,1912),(115,54,110),16,n=2)
    m.box('Graphite',(80,1591,1920),(309,44,206),16,n=3)
    # The rear of the control terminal is prominent through the windshield.
    for s in (-1,1):
        x = 80+102*s
        m.box('Shadow',(x,1614,1937),(62,6,96),2)
        for j in range(9):
            m.box('Slate',(x,1618,1897+10*j),(53,7,5),2)
        for z in (1841,1999):
            m.disc('Shadow',(80+127*s,1614,z),6,4,12)
            m.disc('Alloy',(80+127*s,1616,z),3.7,3,6)
        m.disc('Steel',(x,1619,1857),14,17,12)
        m.disc('Shadow',(x,1630,1857),10,11,12)
        m.path('Rubber',[(x,1634,1857),(x,1647,1857),(x,1655,1846),
                         (x,1656,1824),(80+s*76,1651,1804),
                         (80+s*31,1634,1805),(80,1621,1813)],6)
    m.box('Shadow',(80,1614,1996),(94,5,19),2)
    for i in range(13):
        m.box('Ivory',(45+i*4,1617,1996),(1+i%2,2,11))
    m.disc('Amber',(112,1617,1996),4,4,10)
    m.box('Steel',(80,1569,1920),(294,8,190),3)
    m.box('LCD',(58,1564,1920),(240,6,161),2)
    for j in range(6):
        m.box('Shadow',(202,1563,1852+j*27),(32,10,22),4)
        m.box('Amber' if j==0 else 'Ivory',(202,1557,1852+j*27),(12,2,4))
    # A small PV field schematic, brush travel bar, three status meters.
    for i in range(5):
        for j in range(4):
            m.box('Amber' if (i,j)==(3,2) else 'Blue',(-38+25*i,1559,1894+j*21),(23,2,19))
    m.box('Readout',(12,1558,1938),(130,2,3))
    for j in range(3):
        a = 27+j*12
        m.box('Blue',(134,1559,1903+j*25),(56,2,12))
        m.box('Readout',(106+a/2,1557,1903+j*25),(a,2,9))
    for x,w,z,k in ((7,112,1983,'Readout'),(139,45,1983,'Amber'),
                    (57,211,1864,'Blue'),(14,125,1864,'Readout')):
        m.box(k,(x,1559 if k=='Blue' else 1557,z),(w,2,5))
    return m.link('Cabin_PV_Terminal',root)


def _card(parent,side):
    m = _Batch()
    def trim(key,x,y,z,d,bevel=0,n=1):
        m.box(key,(side*x,y,z),d,bevel,n=n)
    trim('Graphite',941,1328,1627,(26,1103,249),11,3)
    trim('Slate',927,1302,1632,(13,984,194),5)
    trim('Leather',917,1212,1674,(24,506,60),9,3)
    trim('Shadow',918,1587,1693,(12,169,55),5)
    trim('Alloy',913,1587,1696,(10,122,21),4)
    trim('Red',911,1654,1695,(7,8,15),2)
    trim('Shadow',920,1284,1571,(15,622,53),5)
    trim('Graphite',911,1284,1552,(13,614,31),5)
    trim('Shadow',916,1352,1705,(17,121,9),3)
    for j in (-1,1):
        trim('Slate',916,1352+27*j,1711,(15,37,9),3)
    for i in range(9):
        trim('Shadow',918,1738,1552+i*10,(7,131,5),2)
    hinge = parent.location * 1000.
    return m.link('Cabin_Trim_F'+('L' if side<0 else 'R'),parent,offset=hinge)


def _header(root):
    m = _Batch()
    for x in (-485,485):
        m.box('Headliner',(x,1780,2746),(646,258,42),15,_rx(4),3)
        m.path('Steel',[(x-271,1898,2750),(x+271,1898,2750)],9,10)
        for k in (-1,1):
            m.box('Graphite',(x+k*247,1898,2761),(35,33,41),7)
        m.box('Graphite',(x,1699,2718),(166,34,14),4)
        m.box('Amber',(x-53,1699,2710),(36,21,3))
        for j in range(3):
            m.box('Ivory',(x+18,1691+j*8,2710),(78-7*j,3,3))
    m.box('Slate',(0,1644,2752),(254,413,59),17,n=3)
    for j in (-1,1):
        m.box('Steel',(j*61,1648,2722),(99,186,9),3)
        m.box('Ivory',(j*61,1648,2716),(89,176,9),3)
    for j in range(4):
        m.box('Graphite',(-69+46*j,1790,2718),(37,37,17),4)
    return m.link('Cabin_Overhead',root)


def build(root,doors):
    """Link nine meshes in the current collection, retaining the supplied hinges."""
    objects = [_seat(root,-485),_seat(root,485),_dash(root),
               *_steer(root),_terminal(root),_header(root)]
    objects.extend((_card(doors['FL'],-1),_card(doors['FR'],1)))
    return objects
