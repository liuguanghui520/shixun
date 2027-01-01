"""Cleaner 10 carrier, A2 long wheelbase. Blender 4.3, +Y forward, +Z up.

Call build(root) in the assembly collection. Construction dimensions are mm.
Only the link boundary converts to metres. Articulated meshes have baked
handedness so that both wheel sides share the same X roll convention.
"""
from math import cos, sin, pi, tau, radians, sqrt, hypot

import bmesh
import bpy
import numpy as np
from mathutils import Vector


RADIUS = 589.75
TRACK = 1820
AXLES = (('F', 1960), ('R', -1940))
DECK = (-3040, 410, 2200, 1430)
X, Y, Z = (1, 0, 0), (0, 1, 0), (0, 0, 1)
# Linear RGB, metalness, roughness. Reserve common paint and light keys.
_SURFACES = {
    'Paint_PearlWhite': ((.824, .824, .795), .22, .235),
    'Light_Tail_On':    ((.63, .006, .005), .15, .19),
    'Frame':            ((.048, .059, .070), .54, .40),
    'Iron':             ((.089, .102, .113), .71, .50),
    'Guard':            ((.037, .045, .052), .15, .39),
    'Black':            ((.009, .012, .014), .16, .57),
    'Hose':             ((.016, .020, .022), .03, .51),
    'Wall':             ((.018, .020, .022), 0, .57),
    'Lug':              ((.027, .029, .030), 0, .67),
    'Mould':            ((.036, .039, .040), 0, .52),
    'Bead':             ((.009, .011, .013), 0, .63),
    'Rim':              ((.345, .379, .407), .71, .30),
    'Hub':              ((.061, .073, .083), .46, .31),
    'Steel':            ((.219, .248, .266), .80, .34),
    'Zinc':             ((.492, .527, .552), .82, .295),
    'Rotor':            ((.276, .262, .245), .79, .41),
    'Caliper':          ((.151, .138, .111), .54, .44),
    'Aluminium':        ((.374, .404, .418), .68, .385),
    'Deck':             ((.120, .139, .148), .43, .63),
    'Enamel':           ((.011, .306, .346), .34, .245),
    'Brass':            ((.458, .248, .074), .74, .35),
    'Garnet':           ((.228, .004, .007), .19, .20),
    'Amber':            ((.96, .223, .007), .16, .20),
    'Clear':            ((.670, .741, .783), .29, .215),
    'Plate':            ((.013, .025, .033), .37, .31),
    'Reflector':        ((.887, .899, .834), .13, .29),
}


def _material(key):
    name = key if key in ('Paint_PearlWhite', 'Light_Tail_On') else 'PV10_Chassis_' + key
    m = bpy.data.materials.get(name)
    if m:
        return m
    rgb, mtl, rough = _SURFACES[key]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color = (*rgb, 1)
    m.metallic, m.roughness = mtl, rough
    s = m.node_tree.nodes.get('Principled BSDF').inputs
    s['Base Color'].default_value = m.diffuse_color
    s['Metallic'].default_value = mtl
    s['Roughness'].default_value = rough
    if key in ('Light_Tail_On', 'Amber', 'Garnet', 'Clear', 'Enamel', 'Paint_PearlWhite'):
        s['Coat Weight'].default_value = .42
        s['Coat Roughness'].default_value = .14
    if key == 'Light_Tail_On':
        s['Emission Color'].default_value = (1, .006, .002, 1)
        s['Emission Strength'].default_value = .68
    return m


def _link(name, data, parent, pos=(0, 0, 0)):
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    obj.location = tuple(x*.001 for x in pos)
    if data is None:
        obj.empty_display_size = .085
    return obj


def _uv(mesh):
    """One metre repeat, continuous over coplanar surfaces, no zero-area caps."""
    points = np.empty((len(mesh.vertices), 3), np.float32)
    normal = np.empty((len(mesh.polygons), 3), np.float32)
    size = np.empty(len(mesh.polygons), np.int32)
    ids = np.empty(len(mesh.loops), np.int32)
    mesh.vertices.foreach_get('co', points.ravel())
    mesh.polygons.foreach_get('normal', normal.ravel())
    mesh.polygons.foreach_get('loop_total', size)
    mesh.loops.foreach_get('vertex_index', ids)
    axis = np.argmax(np.abs(normal), axis=1)
    sign = np.sign(normal[np.arange(len(axis)), axis])
    col = np.repeat(axis, size)
    tex = np.column_stack((points[ids, (col+1) % 3]*np.repeat(sign, size),
                           points[ids, (col+2) % 3]))
    layer = mesh.uv_layers.new(name='UVMap')
    layer.data.foreach_set('uv', (.5+tex).astype('f').ravel())


def _axes(direction):
    w = Vector(direction).normalized()
    u = Vector(Z if abs(w.z) < .92 else X).cross(w).normalized()
    return u, w.cross(u), w


def _at(i, t, a, b):
    if i == 0:
        return t, a, b
    if i == 1:
        return a, t, b
    return a, b, t


def _circle(n, phase=0):
    return (phase+tau*i/n for i in range(n))


class _Mesh:
    """Separate closed shells, one joined mesh per rigid assembly, no operators."""
    def __init__(self, mirror=1):
        self.mirror = mirror
        self.points = []
        self.faces = []
        self.mats = {}
        self.ids = []

    def row(self, seq):
        at = len(self.points)
        self.points.extend(seq)
        return list(range(at, len(self.points)))

    def face(self, key, ids):
        self.faces.append(tuple(ids))
        self.ids.append(self.mats.setdefault(key, len(self.mats)))

    def band(self, key, a, b, loop=True):
        for i in range(0 if loop else 1, len(a)):
            self.face(key, (a[i-1], a[i], b[i], b[i-1]))

    def loft(self, key, sections, closed=False):
        rows = [self.row(row) for row in sections]
        for i in range(0 if closed else 1, len(rows)):
            self.band(key, rows[i-1], rows[i])
        if not closed:
            self.face(key, rows[0][::-1])
            self.face(key, rows[-1])

    def profile(self, key, c, direction, path, n=24, hollow=False, phase=0):
        """Turn a succession of axial offsets and radii around a shaft."""
        u, v, w = _axes(direction)
        dirs = [u*cos(a)+v*sin(a) for a in _circle(n, phase)]
        o = Vector(c)
        self.loft(key, ([o+w*x+d*r for d in dirs] for x, r in path), hollow)

    def tube(self, key, a, b, r, n=12, bevel=0):
        vec = Vector(b)-Vector(a)
        h = vec.length
        p = [(0, r), (h, r)]
        if bevel:
            f = min(bevel, h*.42, r*.42)
            p = [(0, r-f), (f, r), (h-f, r), (h, r-f)]
        self.profile(key, a, vec, p, n)

    def pipe(self, key, pts, r, n=9):
        """Parallel transport along a hose, spring or bent bracket."""
        p = [Vector(q) for q in pts]
        u = _axes(p[1]-p[0])[0]
        rings = []
        for i, pt in enumerate(p):
            t = (p[min(i+1, len(p)-1)]-p[max(0, i-1)]).normalized()
            v = t.cross(u).normalized()
            u = v.cross(t).normalized()
            rings.append([pt+r*(cos(a)*u+sin(a)*v) for a in _circle(n)])
        self.loft(key, rings)

    def slab(self, key, axis, start, end, polygon):
        self.loft(key, [[_at(axis, t, a, b) for a, b in polygon] for t in (start, end)])

    def box(self, key, c, dims, bevel=0, basis=None):
        x, y, z = (d/2 for d in dims)
        def place(i, j, k):
            if basis is None:
                return c[0]+i, c[1]+j, c[2]+k
            return Vector(c)+basis[0]*i+basis[1]*j+basis[2]*k
        signs = ((-1,-1), (1,-1), (1,1), (-1,1))
        f = min(bevel, min(x, y, z)*.84)
        if f <= 0:
            self.loft(key, [[place(i*x, j*y, k*z) for i,j in signs] for k in (-1,1)])
            return
        # A planar bevel, including the eight clipped corner triangles.
        sides = []
        for k in (-1, 1):
            cap = self.row(place(i*(x-f), j*(y-f), k*z) for i,j in signs)
            bezel = []
            for i, j in signs:
                pts = [place(i*x, j*(y-f), k*(z-f)), place(i*(x-f), j*y, k*(z-f))]
                bezel.extend(pts if i*j == 1 else pts[::-1])
            seam = self.row(bezel)
            sides.append(seam)
            self.face(key, cap)
            for j in range(4):
                self.face(key, (cap[j], seam[2*j], seam[2*j+1]))
                self.face(key, (cap[j-1], cap[j], seam[2*j], seam[2*j-1]))
        self.band(key, *sides)

    def brace(self, key, a, b, w, h, f=0):
        d = Vector(b)-Vector(a)
        self.box(key, Vector(a)+d*.5, (w, h, d.length), f, _axes(d))

    def bolt(self, p, direction, radius=9, key='Zinc', collar=False):
        o, d = Vector(p), Vector(direction).normalized()
        if collar:
            self.tube('Steel', o-d, o+d*(radius*.25), radius*1.28, 10)
            o += d*(radius*.23)
        self.tube(key, o-d*.4, o+d*radius*.86, radius, 6, radius*.13)

    def finish(self, name, parent):
        mesh = bpy.data.meshes.new(name)
        # Work at millimetre scale while orienting very small disconnected pieces.
        pts = np.asarray(self.points, dtype=np.float32)
        pts[:, 0] *= self.mirror
        mesh.from_pydata(pts.tolist(), [], self.faces)
        for m in self.mats:
            mesh.materials.append(_material(m))
        mesh.polygons.foreach_set('material_index', self.ids)
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 4])
        bm.to_mesh(mesh)
        bm.free()
        p = np.empty(len(mesh.vertices)*3, np.float32)
        mesh.vertices.foreach_get('co', p)
        mesh.vertices.foreach_set('co', p*.001)
        mesh.polygons.foreach_set('use_smooth', np.ones(len(mesh.polygons), bool))
        mesh.update()
        mesh.set_sharp_from_angle(angle=radians(37.0))
        _uv(mesh)
        return _link(name, mesh, parent)


def _lettering(batch, key, text, width, height, place):
    """Mesh relief from Blender's bundled font, including closed counters."""
    font = bpy.data.curves.new('PV10 matrix', 'FONT')
    font.body, font.fill_mode, font.resolution_u = text, 'FRONT', 3
    font.space_character = 1.16
    temp = bpy.data.objects.new('PV10 matrix', font)
    try:
        data = temp.to_mesh()
        verts = [v.co.xy.copy() for v in data.vertices]
        faces = [tuple(f.vertices) for f in data.polygons if f.normal.z > 0 and f.area > 1e-10]
    finally:
        temp.to_mesh_clear()
        bpy.data.objects.remove(temp)
        bpy.data.curves.remove(font)
    # The front fill may use multiple vertices at one curve sample.
    mapping = {}
    corners = {}
    for i, p in enumerate(verts):
        corners[i] = mapping.setdefault((round(p.x, 6), round(p.y, 6)), len(mapping))
    xy = list(mapping)
    x, y = zip(*xy)
    wx, wy = max(x)-min(x), max(y)-min(y)
    points = [((u-min(x))/wx*width-width/2, (v-min(y))/wy*height-height/2) for u,v in xy]
    low, high = [batch.row(place(u, v, t) for u,v in points) for t in (0, 1)]
    seams = {}
    for pg in faces:
        ids = [corners[n] for n in pg]
        if len(set(ids)) != len(ids):
            continue
        batch.face(key, [low[i] for i in ids])
        batch.face(key, [high[i] for i in ids])
        for i, j in zip(ids, ids[1:]+ids[:1]):
            if (j, i) in seams:
                del seams[j, i]
            else:
                seams[i, j] = True
    for i, j in seams:
        batch.face(key, (low[i], low[j], high[j], high[i]))


def _rad(x, r, a):
    return x, r*cos(a), r*sin(a)


def _tyre(b):
    # 20-inch bead seat. The crown surface lies ~29 mm below the pad faces.
    profile = [(144,253), (157,256), (166,271), (167,283), (173,286),
               (174,298), (171,305), (182,325), (191,352), (195,378),
               (195.8,415), (195,450), (192,478), (186,504), (176,530),
               (158,547), (134,555), (101,558), (55,560)]
    back = [(-144,253),(-164,272),(-174,300),(-192,354),(-197.5,408),
            (-193,473),(-178,528),(-154,548),(-101,558)]
    b.profile('Wall', (0,0,0), X, back+[(0,561)]+profile[::-1], 84, True)
    for r, x, h in ((315, 177, 3), (369,195, 2), (456,195, 2.1), (487,190, 2.2)):
        b.profile('Bead' if r in (315,463) else 'Wall', (0,0,0), X,
                  [(x-5,r-h), (x+1,r-h), (x+1,r+h), (x-5,r+h)], 72, True)

    # Four staggered rows. A block's root follows the casing and the outer
    # shoulder rolls onto the sidewall. Pads have tapered webs and bevelled lips.
    center = [(4,-29), (36,-41), (76,-32), (86,-16), (81,4), (89,19),
              (68,36), (45,33), (44,18), (39,34), (10,42), (1,29), (2,0)]
    shoulder = [(99,-28), (125,-42), (150,-31), (176,-35), (192,-20),
                (194,16), (173,34), (142,27), (130,38), (104,36), (93,15), (103,1)]
    count = 36
    for i in range(count):
        for hand in (-1, 1):
            for row, outline in enumerate((center, shoulder)):
                a0 = tau/count*(i + (0 if hand > 0 else .48) + (.38 if row else 0))
                xmid = 144 if row else 45
                def pad(x, t, layer):
                    d = xmid+(x-xmid)*(1.032, 1., .932)[layer]
                    dist = t*(1.035, 1., .926)[layer]
                    if not row:
                        r = RADIUS - .00065*max(0, d-36)**2
                    else:
                        r = RADIUS - 2.4 - .0018*(d-93)**2 - .018*max(0, d-144)**2
                    if not layer:
                        r = min(r-30, 551-.008*max(0, d-122)**2)
                        if row:
                            d -= 15*max(0, (d-158)/38)
                    if layer == 1:
                        r -= 3.2
                    return _rad(hand*d, r, a0 + dist/RADIUS)
                b.loft('Lug', [[pad(x,t,k) for x,t in outline] for k in (0,1,2)])
            # Buttress scallops continue the alternating shoulder onto the flank.
            a = tau/count*(i + (.38 if hand > 0 else .86))
            b.loft('Lug', [[_rad(hand*(x+dx), r, a+t/537)
                           for x,r,t in ((191,481,-9),(194,473,9),(192,503,24),
                                         (184,539,16),(181,545,-18),(192,509,-27))]
                          for dx in (-13, 1.2)])
    # A low raised rubber legend follows the tyre arc on either side.
    for a, msg, w, h, sense in ((pi/2, '395/85 R20', 385, 50, 1),
                                 (-pi/2, 'ALL TERRAIN', 406, 43, -1),
                                 (.16, 'M+S', 96, 31, 1), (pi+.16, 'RADIAL', 158, 29, 1)):
        def mould(u, v, t):
            return _rad(193+4.5*t, 413+sense*v, a-sense*b.mirror*u/413)
        _lettering(b, 'Mould', msg, w, h, mould)
    for a in (.73, 2.36, 3.91, 5.53):
        for j in range(7):
            p = a+(j-3)*.038
            b.loft('Wall', [[_rad(d, r, p+offset) for r, offset in
                             ((384,-.022), (384,-.010), (443,.026), (443,.014))]
                            for d in (193, 196.8)])


def _vented_dish(b):
    """Pressed wheel dish with ten continuous pierced and rolled slots."""
    # One rectangular annular cell per stamping. Its outer edges are shared
    # with the two neighbours, and its inner ring follows the drawn vent lip.
    points = {}
    def vertex(x, r, a):
        p = _rad(x, r, a)
        key = tuple(round(v, 4) for v in p)
        if key not in points:
            points[key] = b.row([p])[0]
        return points[key]

    def depth(r):
        return 96-(r-179)*.85
    for i in range(10):
        a = (i+.5)*tau/10
        rows = [[], [], [], []]
        rim = []
        for t in _circle(16):
            u, v = cos(t), sin(t)
            f = max(abs(u), abs(v))
            r, offset = 209.5+30.5*v/f, a+(pi/10)*u/f
            rim.append(v/f)
            rows[0].append(vertex(depth(r), r, offset))
            rows[3].append(vertex(depth(r)-12, r, offset))
            ry = 210+16*v
            rows[1].append(vertex(depth(ry)-2, ry, a+.150*u))
            ry = 210+13*v
            rows[2].append(vertex(depth(ry)-12, ry, a+.133*u))
        b.band('Rim', rows[0], rows[1])
        b.band('Steel', rows[1], rows[2])
        b.band('Rim', rows[2], rows[3])
        for j in range(16):
            if abs(rim[j]+rim[j-1]) > 1.999:
                b.face('Rim', (rows[0][j-1], rows[0][j], rows[3][j], rows[3][j-1]))


def _wheel(b):
    o = (0,0,0)
    # Rolled flange, drop centre and safety bead. The inner cavity is open.
    b.profile('Rim', o, X, [(-161,267), (-149,271), (-143,254),
                           (-84,254), (-59,239), (17,239), (44,254),
                           (139,254), (148,269), (154,272), (163,267), (163,261),
                           (151,257), (141,242), (51,241), (22,228), (-58,228),
                           (-89,241), (-146,241), (-161,258)], 68, True)
    b.profile('Steel', o, X, [(140,239), (145,242), (150,253), (148,258)], 68, True)
    _vented_dish(b)
    b.profile('Rim', o, X, [(61,99), (61,161), (77,180), (92,182),
                             (104,176), (109,165), (109,119), (105,99)], 60, True)
    # Hub and ten wheel studs are separate from the final drive casing.
    b.profile('Hub', o, X, [(-42,99), (-32,115), (66,113), (82,107),
                            (116,109), (123,103), (128,92), (155,87),
                            (158,80), (174,77), (179,69), (179,33),
                            (60,33), (14,46), (-42,78)], 48, True)
    b.profile('Steel', o, X, [(154,80), (158,86), (163,85), (163,78)], 48, True)
    b.profile('Hub', o, X, [(177,52), (182,47), (183,40)], 40)
    b.tube('Steel', (183,0,0), (188,0,0), 17, 8, 1)
    for a in _circle(10, pi/2):
        def pin(key, lo, hi, rad, n, f=0):
            b.tube(key, _rad(lo, 145, a), _rad(hi, 145, a), rad, n, f)
        pin('Hub', 108, 112, 24, 16)
        pin('Steel', 112, 118, 21.5, 16)
        pin('Zinc', 117, 141, 18.9, 6, 2)
        pin('Iron', 141, 146, 11, 10, 1)
        b.bolt(_rad(176, 62, a+.14), X, 7.6, 'Steel')
    # Right-angle valve and dust cap.
    b.pipe('Brass', [(120,0,-245), (120,0,-226), (129,0,-218), (151,0,-218)], 4.2)
    b.tube('Black', (146,0,-218), (161,0,-218), 6, 8)
    # Two swept surfaces with an air gap and inner rotor bell.
    b.profile('Iron', o, X, [(-40,90), (-38,175), (-5,176), (4,99)], 48, True)
    for lo in (-39, -17):
        b.profile('Rotor', o, X, [(lo,156), (lo,200), (lo+11,200), (lo+11,156)], 44, True)
    for a in _circle(30):
        b.tube('Iron', _rad(-30,183,a), _rad(-15,183,a+.04), 7, 6)


def _caliper(b):
    # Straddles both rotor faces. All metal stays within the barrel's clear bore.
    b.box('Caliper', (-22,-210.5,0), (117,16,94), 6)
    for x in (-65,23):
        b.slab('Caliper', 0, x-14, x+14,
               [(-129,-53), (-154,-79), (-190,-68), (-209,-32),
                (-209,32), (-190,68), (-154,79), (-129,53)])
        for z in (-36,36):
            b.tube('Iron', (x-16,-166,z), (x+16,-166,z), 30, 14, 3)
            d = 1 if x>0 else -1
            b.bolt((x+15*d,-166,z), (d,0,0), 10)
    b.brace('Iron', (-71,-102,0), (-69,-164,0), 33, 55, 6)
    b.pipe('Hose', [(-79,-158,32),(-113,-139,56),(-113,-96,84),(-69,-89,65)], 8)
    # Bottom sector keeps the caliper clear throughout the steering sweep.
    b.points = [(x,z,y) for x,y,z in b.points]
    b.profile('Iron', (0,0,0), X, [(-77,107),(-69,118),(-49,118),
                                  (-46,102),(-46,87),(-77,100)], 32, True)


def _corners(root):
    # Reuse geometry front-to-back without negative scales or shared transforms.
    for s, side in ((-1, 'L'), (1, 'R')):
        shared = {}
        for end, y in AXLES:
            suffix = end+side
            kn = _link('Knuckle_'+suffix, None, root, (s*TRACK*.5, y, RADIUS))
            wh = _link('Wheel_'+suffix, None, kn)
            for label, fun, parent in (('Tyre', _tyre, wh), ('RimHub', _wheel, wh),
                                       ('Caliper', _caliper, kn)):
                name = 'PV10_'+label+'_'+suffix
                if label in shared:
                    _link(name, shared[label], parent)
                else:
                    batch = _Mesh(s)
                    fun(batch)
                    shared[label] = batch.finish(name, parent).data


def _bridge(b, y, end):
    # Offset live axle. The differential's skid rib is the 441 mm datum.
    d = 1 if end == 'F' else -1
    z = 735
    b.tube('Iron', (-513,y,z), (513,y,z), 86, 20)
    b.profile('Iron', (0,y,659), X, [(-273,92), (-204,135), (-160,182),
               (-122,209), (117,209), (167,173), (207,130), (273,92)], 24)
    b.slab('Frame', 0, -135,135, [(y-187,535), (y-105,441), (y+94,441),
                                  (y+187,531), (y+136,558), (y-137,558)])
    b.profile('Frame', (0,y,683), (0,d,0), [(118,161), (165,171), (185,171),
                 (190,148), (222,128), (237,83)], 24)
    b.tube('Steel', (0,y+d*235,683), (0,y+d*246,683), 24, 6)
    for a in _circle(10):
        b.bolt((157*cos(a),y+d*184,683+157*sin(a)), (0,d,0), 11, 'Steel')
    # Torque enclosure and universal-joint collars.
    sy = y-d*217
    ey = d*275
    b.profile('Iron', (0,y,691), (0,-d,0), [(107,141),(201,125),(245,93),(282,91)], 18)
    b.tube('Frame', (0,sy,691), (0,ey,719), 70, 16)
    for t in (.055,.18,.826,.948):
        p = (0,sy+(ey-sy)*t,691+28*t)
        b.profile('Steel',p,Y,[(-18,73),(-14,81),(14,81),(18,73)],14)
    for s in (-1, 1):
        # Portal side case and kingpin boss. The caliper rotates only with its knuckle.
        b.tube('Frame', (s*393,y,z), (s*529,y,z), 103, 18, 8)
        b.slab('Iron', 0, s*429, s*542, [(y-80,806), (y-110,710), (y-108,582),
                 (y-78,498), (y+78,498), (y+108,582), (y+110,710), (y+80,806)])
        # The tapered stub terminates inside the hub's flared through-bore.
        # Its shoulder clears the swept inside bead, even at full lock.
        b.profile('Hub', (0,y,RADIUS), (s,0,0),
                  [(478,97),(536,109),(553,103),(574,81),(611,62),(647,56),
                   (674,39),(712,36),(757,20),(900,20)],20)
        b.tube('Steel', (s*539,y,RADIUS), (s*551,y,RADIUS), 113, 18)
        b.tube('Frame', (s*481,y,480), (s*481,y,831), 52, 12)
        for a in _circle(8):
            b.bolt((s*550, y+97*cos(a), RADIUS+97*sin(a)), (s,0,0), 11, 'Steel')
        # Independent coil spring, upper/lower cups, jounce bumper and a telescopic shock.
        x = s*447
        b.box('Frame', (s*409,y,1140), (234,217,75), 8)
        b.box('Iron', (s*438,y,813), (210,209,39), 7)
        for h in (824,1090):
            b.tube('Steel', (x,y,h), (x,y,h+26), 102, 16, 4)
        b.tube('Hose', (x,y,1003), (x,y,1093), 41, 12)
        helix = [(x+77*cos(t), y+77*sin(t), 845+251*i/89)
                 for i in range(90) for t in [tau*i*5.35/89]]
        b.pipe('Frame', helix, 15.6, 8)
        a = Vector((s*416,y-d*119,718))
        p = Vector((s*367,y-d*279,1144))
        vec = p-a
        b.tube('Steel', a, p, 18, 12)
        b.tube('Iron', a, a+.63*vec, 36, 12, 5)
        b.tube('Guard', a+.54*vec, p, 44, 12, 5)
        for center in (a,p):
            b.tube('Frame', center-Vector((74*s,0,0)), center+Vector((42*s,0,0)), 46, 12)
            b.bolt(center+Vector((42*s,0,0)), (s,0,0), 17)
        # Radius rods converge on the central torque tube.
        b.tube('Iron', (s*408,y,671), (s*43,y-d*956,690), 28, 10)
        b.brace('Frame', (s*316,y,680), (s*491,y,717), 100, 56, 4)
        b.pipe('Hose', [(s*526,y+44,752),(s*487,y+119,817),(s*429,y+169,913),
                        (s*380,y+141,993)], 9, 7)
        if end == 'F':
            b.brace('Iron', (s*486,y,643), (s*407,y-176,634), 45, 38, 4)
            b.tube('Steel', (s*407,y-176,604), (s*407,y-176,661), 34, 10)
    b.tube('Frame', (-385,y+d*138,1048), (456,y+d*138,787), 28, 10)
    if end == 'F':
        b.tube('Steel', (-407,y-176,634), (407,y-176,634), 21, 12)
        b.tube('Iron', (-338,y-176,634), (241,y-176,634), 38, 14)


def _frame(root):
    b = _Mesh()
    for s in (-1,1):
        # Folded frame rails, web doublers and bolted bearing plates.
        b.slab('Frame', 0, s*373, s*392, [(-2916,1210),(2837,1210),(2837,1053),
                 (2659,984), (1320,984), (967,936), (-681,936), (-1015,985), (-2916,985)])
        b.box('Frame', (s*347,-39.5,1200), (91,5753,20), 3)
        for y, width, z in ((-1965,1902,990), (1446,220,990), (2096,1080,990),
                            (144,1646,941)):
            b.box('Frame', (s*351,y,z), (82,width,18), 3)
        for y in (-2782,-2250,-1150,-390,319,1262,2228,2657):
            b.slab('Iron', 0, s*390, s*402, [(y-106,1024), (y+78,1024),
                     (y+110,1064), (y+110,1173), (y-106,1173)])
            for dy,dz in ((-67,1058),(46,1058),(-67,1142),(67,1142)):
                b.bolt((s*401,y+dy,dz),(s,0,0),11,'Steel')
        # Brake and hydraulic hard lines, interrupted by swaged couplers.
        for z in (1082,1113):
            b.tube('Steel', (s*349,-2630,z),(s*349,2410,z),6,7)
        for y in (-2395,-1368,-70,967,2000):
            b.box('Black', (s*357,y,1096), (35,27,69), 4)
    for y in (-2836,-2270,-1430,-660,245,1166,2227,2690):
        b.box('Frame', (0,y,1090), (754,92,159), 7)
    b.box('Iron', (0,2691,975), (779,109,89), 8)
    b.finish('PV10_LadderFrame', root)

    b = _Mesh()
    for end,y in AXLES:
        _bridge(b,y,end)
    b.finish('PV10_PortalAxles_Suspension', root)

    b = _Mesh()
    # Engine cradle, wet sump, reduction gearbox, transfer block and exhaust.
    b.box('Iron', (0,1530,1071), (512,970,349), 48)
    b.box('Frame', (0,1333,861), (440,534,86), 23)
    b.box('Black', (0,1350,822), (421,506,38), 14)
    b.box('Hub', (0,2601,1101), (631,94,350), 24)
    for i in range(13):
        b.box('Iron', (0,2650,964+i*23), (569,10,8))
    b.profile('Iron',(0,0,924),Y,[(264,164),(390,169),(403,192),(469,192),
                                  (491,160),(788,162),(878,217),(1048,222)],18)
    b.box('Iron',(0,0,826),(413,575,438),48)
    b.box('Frame',(0,0,815),(449,65,462),15)
    for y in (-288,288):
        b.tube('Iron',(0,y-51,719),(0,y+51,719),124,16,8)
    for s in (-1,1):
        b.brace('Frame',(s*200,0,824),(s*364,0,993),88,80,4)
        for y in (-181,-112,-43,26,95,164):
            b.box('Steel',(s*206,y,803),(19,25,240),4)
    b.pipe('Rotor', [(258,1704,1057),(268,1085,867),(273,653,775),(275,-234,781),
                     (264,-793,849),(268,-1466,874),(264,-1880,958),(255,-2315,904),
                     (240,-2765,668)], 41,12)
    b.profile('Steel',(272,0,785),Y,[(-588,82),(-537,114),(-142,114),(-98,83)],18)
    for y in (-492,-195):
        b.tube('Frame',(272,y-14,785),(272,y+14,785),119,16)
    b.tube('Black',(241,-2764,669),(239,-2772,664),35,12)
    b.finish('PV10_Drivetrain',root)


def _platform(root):
    y0,y1,width,top = DECK
    mid = (y0+y1)/2
    length = y1-y0
    b = _Mesh()
    for s in (-1,1):
        b.box('Frame',(s*349,-1246,1250),(100,3182,80),7)
        for y in (247,-695,-1435,-2249,-2785):
            b.box('Iron',(s*407,y,1234),(20,138,172),6)
            for z in (1170,1230,1285):
                b.bolt((s*417,y,z), (s,0,0), 11)
    for y in (352,-41,-447,-887,-1245,-1625,-2031,-2450,-2831,-2999):
        b.box('Frame',(0,y,1340),(2140,71,100),5)
    b.box('Deck', (0,mid,top-15), (width-204,length,30))
    for s in (-1,1):
        b.box('Steel', (s*1049,mid,1414), (102,length,28))
        b.box('Frame', (s*1050,mid,1344), (86,length,112), 6)
        b.box('Paint_PearlWhite', (s*1087,mid,1368), (19,length-2,54), 4)
        b.box('Enamel',(s*1093,mid,1332),(2,length-124,11))
        # Flush tread strips. The raised diamonds terminate at the top datum.
        for i in range(65):
            yy = y0+55+i*52
            for j in (-1,1):
                x = s*(1048+22*j)
                sh = s*j*(1 if i%2 else -1)
                b.slab('Aluminium',2,1427.5,1430,
                       [(x-15,yy-16*sh),(x+4,yy-5*sh),(x+15,yy+16*sh),(x-4,yy+5*sh)])
        for i,y in enumerate((272, -372, -1030, -1612, -2310, -2863)):
            b.box('Frame',(s*1097,y,1369),(4,111,34),1.4)
            b.box('Black',(s*1099,y,1369),(2,84,20))
            for dy in (-78, 78):
                b.tube('Zinc',(s*1096,y+dy,1369),(s*1100,y+dy,1369),6,8)
            if i in (0,2,5):
                b.box('Guard',(s*1089,y,1300),(21,120,33),4)
                b.box('Amber',(s*1097,y,1300),(6,91,22),2)
        # Forged tie loops below the edge, entirely outside the rear wheel arch.
        for y in (-2743,-977,-249):
            b.box('Iron',(s*1047,y,1284),(94,152,20),4)
            b.pipe('Steel',[(s*1072,y-47,1281),(s*1072,y-47,1241),
                   (s*1072,y-34,1227),(s*1072,y+34,1227),(s*1072,y+47,1241),
                   (s*1072,y+47,1281)],8,8)
        for y in (y0+31,y1-31):
            b.box('Guard',(s*1085,y,1352),(30,59,109),6)
    for y in (y0+12,y1-12):
        b.box('Paint_PearlWhite',(0,y,1354),(2035,24,87),4)
        b.box('Frame',(0,y,1301),(2010,24,18),3)
    b.finish('PV10_Flatbed_3450x2200', root)


def _fenders(root):
    b = _Mesh()
    y = AXLES[1][1]
    for s in (-1,1):
        def arch(x0,x1,r0,r1,lo,hi,key='Guard',segments=32):
            b.loft(key, [[(s*x, y+r*cos(a), RADIUS+r*sin(a))
                           for x,r in ((x0,r0),(x1,r0),(x1,r1),(x0,r1))]
                          for i in range(segments+1) for a in [radians(lo+i*(hi-lo)/segments)]])
        arch(659,1133,644,661,4,182)
        arch(1126,1145,622,663,3,183)
        arch(1138,1150,653,668,4,182)
        arch(667,685,635,672,3,183)
        for x in (737, 874,1011,1098):
            arch(x,x+13,659,667,7,180)
        for dy in (-444,444):
            b.brace('Frame', (s*377,y+dy,1002), (s*695,y+dy,1071), 53,45,4)
            b.brace('Frame', (s*408,y+dy,1165), (s*654,y+dy,1075), 48,35,3)
            b.tube('Iron', (s*657,y+dy,1084), (s*1141,y+dy,1084), 19, 10)
            b.bolt((s*1140,y+dy,1084), (s,0,0), 10)
        for a in (16,71,108,164):
            b.bolt((s*1144,y+641*cos(radians(a)),RADIUS+641*sin(radians(a))),
                   (s,0,0), 6, 'Steel')
        # Flexible trailing shield with embossed grooves and a riveted clamp.
        p = [(s*x,z) for x,z in ((686,636),(1132,636),(1132,361),(1098,326),
                                 (713,326),(686,350))]
        b.slab('Hose',1,y-660,y-646,p)
        for i in range(9):
            b.box('Black',(s*(742+i*42),y-660,463),(11,6,204))
        b.box('Steel',(s*909,y-665,618),(456,16,43),4)
        b.box('Guard',(s*902,y-662,352),(380,7,19))
        for x in (738,853,968,1086):
            b.bolt((s*x,y-673,619),(0,-1,0),8)
        b.box('Guard',(s*914,y+652,607),(441,19,109),4)
    b.finish('PV10_RearArches_SplashGuards',root)


def _steps(root):
    b = _Mesh()
    for s in (-1,1):
        for y in (617,1180):
            b.slab('Guard', 1, y-17,y+17,
                   [(s*x,z) for x,z in ((749,1259),(1003,1259),(1108,521),
                    (1095,483),(996,483),(824,1010),(749,1056))])
            b.brace('Frame',(s*369,y,1120),(s*878,y,1120),60,131,6)
            b.brace('Frame',(s*393,y,992),(s*982,y,735),44,49,5)
            for z in (556,835,1109):
                b.bolt((s*(1109-.143*(z-520)),y,z),(s,0,0),9,'Steel')
        for i, z in enumerate((510,786,1062)):
            xo=1138-38*i
            for offset in (15,131,249):
                b.box('Guard',(s*(xo-offset),898,z-18),(32,615,36),5)
            for y in (617,1180):
                b.box('Guard',(s*(xo-132),y,z-17),(262,45,37),5)
            for x in (xo-253,xo-11):
                b.box('Aluminium',(s*x,898,z+4),(22,614,26),4)
            for j in range(13):
                y=612+47.5*j
                b.box('Aluminium',(s*(xo-132),y,z+6),(229,22,19))
                b.box('Steel',(s*(xo-132),y,z+16),(225,4,3))
            b.box('Steel',(s*(xo-130),898,z+2),(21,580,18))
        b.box('Frame',(s*864,899,1271),(250,620,58),6)
        b.box('Enamel',(s*991,899,1283),(5,611,13),2)
    b.finish('PV10_SerratedAccessSteps',root)


def _service(root):
    b = _Mesh()
    for s in (-1,1):
        for y in (-992,-503,148):
            b.box('Frame',(s*560,y,1124),(384,61,93),6)
            b.brace('Frame',(s*477,y,1093),(s*641,y,581),57,55,5)
            b.box('Frame',(s*777,y,572),(344,67,47),6)
        for y in (-1080,248):
            b.box('Frame',(s*431,y,1044),(100,78,110),5)
            for z in (1016,1074):
                b.bolt((s*481,y,z), (s,0,0), 10, 'Steel')
            b.brace('Iron',(s*461,y,1040),(s*531,y,482),55,52,6)
            b.box('Frame',(s*796,y,491),(570,51,54),7)
            b.box('Frame',(s*1060,y,689),(46,86,448),6)
        # Recessed twin underrun bars with replaceable rub pads and reflectors.
        for z in (535,874):
            b.box('Guard',(s*1080,-421,z),(74,1598,94),12)
            b.box('Aluminium',(s*1117,-421,z+10),(7,1470,38),3)
            b.box('Enamel',(s*1120,-421,z+12),(3,1235,14))
            for y in (-1105,265):
                b.box('Reflector',(s*1120,y,z+11),(3,74,24))
            for y in (-1180,338):
                b.bolt((s*1116,y,z),(s,0,0),8,'Steel')
        for y in (-1182,340):
            b.box('Guard',(s*1081,y,710),(76,76,404),10)
    b.finish('PV10_SideProtection',root)

    b = _Mesh()
    # Two longitudinal air receivers and a battery cabinet on the left.
    for i,z in enumerate((726,1003)):
        p = (-803,-180,z)
        path = [(-464,43),(-450,85),(-423,116),(-379,132),(-343,134),
                (342,134),(386,131),(419,117),(446,87),(464,40)]
        b.profile('Iron', p,Y,path,22)
        for y in (-523,162):
            b.tube('Steel',(-803,y-5,z),(-803,y+5,z),136,20)
        for y in (-448,85):
            b.tube('Frame',(-803,y-18,z),(-803,y+18,z),139,24)
            b.box('Steel',(-931,y,z+15),(28,40,65),5)
            b.bolt((-944,y,z+21),(-1,0,0),8)
        for y,d in ((-643,-1),(283,1)):
            b.tube('Brass',(-803,y,z),(-803,y+d*30,z),20,6,2)
        b.tube('Steel',(-803,-301,z-149),(-803,-301,z-127),12,8)
    b.pipe('Hose',[(-803,310,726),(-803,367,726),(-781,397,766),(-790,397,962),
                   (-803,367,1003),(-803,310,1003)],13)
    b.pipe('Hose',[(-803,-672,1003),(-787,-694,1003),(-495,-694,1027),(-379,-631,1062)],11)
    b.pipe('Hose',[(-803,-672,726),(-743,-708,727),(-563,-721,784),(-395,-700,956)],10)
    b.box('Guard',(-766,-958,838),(445,470,489),22)
    b.box('Frame',(-992,-958,846),(44,455,438),13)
    b.box('Iron',(-1015,-958,850),(8,381,344),3)
    for y in (-1093,-818):
        b.box('Black',(-1025,y,1009),(28,69,112),7)
        b.box('Zinc',(-1042,y,1011),(13,51,68),4)
        b.box('Steel',(-1047,y,1002),(16,23,46),3)
    for i in range(7):
        b.box('Black',(-1022,-958,906-i*26),(8,268,13),2)
    # Strapped alloy saddle tank on the right, with a filler neck and sender.
    def saddle(y, swell):
        # Rounded rectangular pressing, followed by the two saddle bands.
        points = []
        for i, (sx,sz) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
            for j in range(6):
                a = (i + j/5)*pi/2
                points.append((750+sx*167+(75+swell)*cos(a),
                               y,874+sz*196+(75+swell)*sin(a)))
        return points
    b.loft('Aluminium',[saddle(y,f) for y,f in ((-1116,-48),(-1109,-22),
                          (-1091,-7),(-1071,0),(247,0),(267,-7),(285,-22),(292,-48))])
    for y in (-1043,215):
        b.loft('Steel',[saddle(y+t,f) for t,f in ((-10,-2),(-4,5),(4,5),(10,-2))])
    for y in (-877,56):
        b.loft('Hose',[saddle(y+t,f) for t,f in ((-36,-1),(-33,8),(33,8),(36,-1))])
        b.loft('Frame',[saddle(y+t,f) for t,f in ((-26,6),(-24,14),(24,14),(26,6))])
        b.box('Iron',(1007,y,1039),(24,67,75),5)
        b.bolt((1018,y,1057), X, 11)
        b.bolt((1018,y,1023), X, 11)
    b.box('Steel',(990,-415,855),(10,530,311),4)
    b.box('Aluminium',(996,-415,855),(9,495,285),3)
    for y in (-613,-479,-344,-211):
        b.box('Steel',(1001,y,839),(9,14,229),3)
    a = (943,-125,1071)
    b.tube('Iron',a,(1039,-125,1167),54,20,5)
    b.tube('Guard',(1019,-125,1147),(1049,-125,1177),69,20,7)
    b.brace('Black',(1040,-179,1168),(1040,-71,1168),29,36,6)
    b.tube('Steel',(764,-688,1136),(764,-688,1166),71,20,4)
    for j in (0,1):
        b.pipe('Hose',[(758,-706+35*j,1163),(758,-706+35*j,1191),
                       (690,-682+35*j,1206),(399,-675+35*j,1163)],11)
    # Recessed sight glass with stainless end fittings and a level scale.
    b.box('Iron',(994,-740,881),(14,64,300),5)
    b.tube('Clear',(1009,-739,766),(1009,-739,996),10,12)
    for z in (759,1001):
        b.tube('Brass',(988,-739,z),(1028,-739,z),19,6,3)
        b.bolt((1026,-739,z),X,10,'Steel')
    for j in range(9):
        b.box('Black',(1002,-756,796+22*j),(4,21 if j%4==0 else 12,4))
    b.finish('PV10_AirReceivers_Fuel_Battery',root)


def _tail(root):
    b = _Mesh()
    # Rear crossmember, bolted outriggers and low protection beam.
    b.box('Frame',(0,-2880,1067),(1102,104,259),11)
    b.box('Iron',(0,-2947,1020),(937,56,217),9)
    for s in (-1,1):
        b.box('Frame',(s*775,-2857,1117),(680,105,89),7)
        b.slab('Frame',0,s*475,s*543,
               [(-3019,579),(-3019,1011),(-2883,1129),(-2712,1113),(-2905,567)])
        b.brace('Iron',(s*474,-2870,1026),(s*901,-2997,592),59,56,6)
        for x in (262,404):
            for z in (963,1080):
                b.bolt((s*x,-2974,z),(0,-1,0),15,'Steel',True)
        b.box('Guard',(s*984,-3025,554),(182,107,146),17)
        b.box('Reflector',(s*981,-3079,559),(115,2,24))
    b.box('Guard',(0,-3022,554),(2080,102,122),12)
    b.box('Steel',(0,-3073,555),(1774,6,50),2)
    for s in (-1,1):
        b.box('Garnet',(s*710,-3077,555),(229,5,31),2)
        for x in (234,525):
            b.tube('Zinc',(s*x,-3074,555),(s*x,-3079,555),10,10)
    # Clevis, pin, safety sockets and guide cone.
    b.box('Iron',(0,-2993,969),(246,80,232),15)
    for h in (920,1012):
        b.slab('Steel',2,h-18,h+18,[(-101,-3003),(-96,-3059),(-68,-3080),
                                   (68,-3080),(96,-3059),(101,-3003)])
    b.tube('Hub',(0,-3053,857),(0,-3053,1073),24,14,3)
    b.tube('Zinc',(0,-3053,1031),(0,-3053,1044),27,16)
    for x in (-353,353):
        b.tube('Black',(x,-2972,1018),(x,-3018,1018),46,16,5)
        b.tube('Iron',(x,-3017,1018),(x,-3024,1018),39,16)
        b.box('Hose',(x,-3025,1035),(49,9,17),3)
        b.tube('Steel',(x-36,-3022,1050),(x+36,-3022,1050),8,8)
    # Secondary tow eyes on the crossmember and colour-coded air couplings.
    for s in (-1,1):
        b.pipe('Iron',[(s*374,-2931,943),(s*374,-2963,882),(s*344,-2974,854),
                (s*283,-2974,854),(s*253,-2963,882),(s*253,-2931,943)],16,10)
        key = 'Garnet' if s < 0 else 'Amber'
        b.tube('Brass',(s*184,-2972,1025),(s*184,-3022,1025),24,8,3)
        b.tube(key,(s*184,-3018,1025),(s*184,-3039,1025),31,14,4)
        b.box('Black',(s*184,-3040,1025),(39,5,9),2)
        b.pipe('Hose',[(s*184,-2978,1006),(s*187,-2985,923),(s*216,-2983,897),
                  (s*248,-2981,917),(s*264,-2966,958)],7,7)
        for x in (584,1064):
            b.box('Frame',(s*x,-2883,1218),(47,81,155),6)
            b.bolt((s*x,-2923,1242),(0,-1,0),10)
            b.bolt((s*x,-2923,1183),(0,-1,0),10)
        b.pipe('Hose',[(s*417,-2844,1067),(s*562,-2786,1067),
                (s*669,-2777,1037),(s*771,-2816,977),(s*771,-2862,977)],11,7)
    b.finish('PV10_RearBeam_Coupling',root)

    b = _Mesh()
    for s in (-1,1):
        # Lens blocks are nested in the rubber gasket. Ribbing follows the lens,
        # with amber outer turn, ruby stop/tail and clear inboard reverse cells.
        x = s*836
        b.box('Guard',(x,-2927,977),(500,158,210),24)
        b.box('Black',(x,-3007,978),(470,29,164),10)
        b.box('Guard',(x,-2969,827),(476,67,112),9)
        b.box('Steel',(x,-3023,978),(452,9,142),4)
        for offset,width,key,rib in ((-174,89,'Clear','Reflector'),(-50,145,'Light_Tail_On','Garnet'),
                                     (68,81,'Garnet','Light_Tail_On'),(168,95,'Amber','Amber')):
            xc=x+s*offset
            b.box(key,(xc,-3034,980),(width,23,128),9)
            for k in range(6):
                b.box(rib,(xc,-3045,934+18*k),(width-12,4,3))
            for k in (-1,1):
                b.box(rib,(xc+k*(width*.5-6),-3044,980),(4,5,104))
        for dx in (-231,231):
            b.tube('Steel',(x+dx,-3019,979),(x+dx,-3028,979),6,8)
        b.pipe('Guard',[(x-247,-2899,1095),(x-247,-3019,1095),
                        (x-222,-3045,1095),(x+222,-3045,1095),
                        (x+247,-3019,1095),(x+247,-2899,1095)],15,10)
    b.box('Plate',(-836,-3010,792),(456,44,149),9)
    b.box('Reflector',(-836,-3033,792),(436,6,126),2)
    b.box('Plate',(-836,-3036,792),(422,3,114),1)
    b.box('Enamel',(-1031,-3038,792),(23,3,110),1)
    _lettering(b,'Reflector','PV 10',311,82,lambda x,z,t:(-825+x,-3036-4*t,792+z))
    for x in (-997,-649):
        for z in (741,843):
            b.tube('Steel',(x,-3036,z),(x,-3041,z),4,8)
    for x in (-944,-728):
        b.box('Black',(x,-3030,869),(76,46,21),6)
        b.box('Clear',(x,-3036,858),(50,26,5),2)
    for i in range(6):
        b.box('Black',(838,-3002,789+i*15),(317,5,7),2)
    b.finish('PV10_TailLights_PV10',root)


def build(root):
    """Add a carrier to the current collection without touching the cab or rig."""
    _corners(root)
    _frame(root)
    _platform(root)
    _fenders(root)
    _steps(root)
    _service(root)
    _tail(root)
