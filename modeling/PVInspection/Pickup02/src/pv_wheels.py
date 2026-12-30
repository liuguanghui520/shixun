"""Pickup02 A/T road wheels.  Call build(root) in an active Blender collection.

Metres and Z up in scene, millimetres in the wheel's outboard section.
Wheel is a child of Knuckle.  Use local X for rolling, Knuckle Z for yaw.
The brake carrier does not spin.  No negative scales, modifiers, or linked fonts.
"""
from math import pi, tau, radians, sin, cos
import bpy
import bmesh


R = 388.15
FINISH = {
    # Linear base colours for Principled BSDF and metallic-roughness GLB.
    'Rubber_Tyre': ((.017, .019, .021), 0., .55),
    'Rubber_AT_Lugs': ((.029, .0295, .029), 0., .73),
    'Rubber_AT_Groove': ((.006, .007, .008), 0., .77),
    'Rubber_AT_Typography': ((.050, .050, .049), 0., .48),
    'Alloy_SatinGraphite': ((.064, .074, .083), .78, .32),
    'Alloy_FaceCut': ((.337, .358, .374), .87, .28),
    'Alloy_Groove': ((.012, .017, .021), .54, .38),
    'Steel_Lug': ((.48, .507, .523), .92, .21),
    'Steel_TurnedRotor': ((.252, .257, .263), .78, .405),
    'Steel_Hub': ((.123, .123, .118), .69, .45),
    'Brake_Cast': ((.204, .197, .175), .57, .41),
}


def _material(name):
    mat = bpy.data.materials.get(name)
    if mat:
        return mat
    color, metal, rough = FINISH[name]
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.diffuse_color = (*color, 1.)
    mat.metallic, mat.roughness = metal, rough
    shader = mat.node_tree.nodes.get('Principled BSDF')
    for key, value in (('Base Color', mat.diffuse_color), ('Metallic', metal),
                       ('Roughness', rough)):
        shader.inputs[key].default_value = value
    if name in ('Alloy_SatinGraphite', 'Alloy_FaceCut'):
        shader.inputs['Coat Weight'].default_value = .26
        shader.inputs['Coat Roughness'].default_value = .18
    return mat


def _object(name, parent, mesh=None, pos=(0, 0, 0)):
    ob = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(ob)
    ob.parent = parent
    ob.location = pos
    if mesh is None:
        ob.empty_display_type = 'PLAIN_AXES'
        ob.empty_display_size = .06
    return ob


def _polar(x, radius, a, t=0):
    return x, radius*cos(a)-t*sin(a), radius*sin(a)+t*cos(a)


class _Mesh:
    def __init__(self):
        self.vertices, self.faces, self.materials = [], [], []
        self.slots = {}

    def vertex(self, xyz):
        idx = len(self.vertices)
        self.vertices.append(xyz)
        return idx

    def face(self, key, indices):
        face = list(dict.fromkeys(indices))
        if len(face) >= 3:
            self.faces.append(face)
            self.materials.append(self.slots.setdefault(key, len(self.slots)))

    def join(self, key, a, b):
        for j in range(len(a)):
            i = (j+1) % len(a)
            self.face(key if isinstance(key, str) else key[j],
                      (a[j], a[i], b[i], b[j]))

    def sweep(self, key, rings, end_mat=None):
        self.face(end_mat or key, rings[0][::-1])
        for lo, hi in zip(rings, rings[1:]):
            self.join(key, lo, hi)
        self.face(end_mat or key, rings[-1])

    def lathe(self, key, profile, count=72, offset=(0, 0), overrides=None):
        y, z = offset
        rings = []
        for x, r in profile:
            if r == 0:
                rings.append([self.vertex((x, y, z))] * count)
            else:
                rings.append([self.vertex((x, y+r*cos(i*tau/count),
                                           z+r*sin(i*tau/count))) for i in range(count)])
        for i, ring in enumerate(rings):
            self.join((overrides or {}).get(i, key), ring, rings[(i+1) % len(rings)])

    def commit(self, label, direction):
        # Bake a 180 degree rotation on the left side, including lettering.
        points = [(x*direction*.001, y*direction*.001, z*.001) for x, y, z in self.vertices]
        m = bpy.data.meshes.new(label)
        m.from_pydata(points, [], self.faces)
        for k in self.slots:
            m.materials.append(_material(k))
        m.polygons.foreach_set('material_index', self.materials)
        bm = bmesh.new()
        bm.from_mesh(m)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(m)
        bm.free()
        m.update()
        m.polygons.foreach_set('use_smooth', [True] * len(m.polygons))
        m.set_sharp_from_angle(angle=radians(33 if label.startswith('Tyre') else 41))
        uv = m.uv_layers.new(name='UVMap')
        uvdata = [0.] * (len(m.loops)*2)
        for poly in m.polygons:
            d = max(range(3), key=lambda i: abs(poly.normal[i]))
            s = 1 if poly.normal[d] >= 0 else -1
            for j in poly.loop_indices:
                p = points[m.loops[j].vertex_index]
                uvdata[j*2] = .5 + s*p[(d+1) % 3]
                uvdata[j*2+1] = .5 + p[(d+2) % 3]
        uv.data.foreach_set('uv', uvdata)
        return m


def _raised_text(b, text, angle, w, h):
    # Wrap and weld extruded Bfont glyphs. Each edge of each glyph has a wall.
    curve = bpy.data.curves.new('AT mould', 'FONT')
    curve.body, curve.resolution_u = text, 2
    curve.space_character = 1.10
    curve.extrude = .04
    curve.fill_mode = 'BOTH'
    obj = bpy.data.objects.new('AT mould', curve)
    try:
        me = obj.to_mesh()
        x, y, _ = zip(*(v.co[:] for v in me.vertices))
        u0, v0, u1, v1 = min(x), min(y), max(x), max(y)
        # Curve the baseline, not the glyph faces. An affine map per glyph
        # avoids folding slender font triangles at the outside of the bend.
        keys = [tuple(round(k, 5) for k in v.co) for v in me.vertices]
        links = {k:set() for k in keys}
        for edge in me.edges:
            k, other = [keys[j] for j in edge.vertices]
            links[k].add(other)
            links[other].add(k)
        index = {}
        for key in keys:
            if key in index:
                continue
            stack = [key]
            segment = {key}
            while stack:
                add = links[stack.pop()] - segment
                stack.extend(add)
                segment.update(add)
            mid = .5 * (min(v[0] for v in segment)+max(v[0] for v in segment))
            a = angle-w*((mid-u0)/(u1-u0)-.5)/308
            for u,v,z in sorted(segment):
                t = w*(u-mid)/(u1-u0)
                s = h*((v-v0)/(v1-v0)-.5)
                index[u,v,z] = b.vertex(_polar(132.45 if z>0 else 130.3,
                                                 308+s, a,-t-.14*s))
        # Bfont uses an exactly collinear closing triangle on some T, A and 4
        # crossbars. Flip its shared diagonal before it collapses in float32.
        faces = [[keys[i] for i in poly.vertices] for poly in me.polygons]
        for i,f in enumerate(faces):
            if len(f)!=3 or len({v[2] for v in f})!=1:
                continue
            a,c,d = f
            area2 = (c[0]-a[0])*(d[1]-a[1])-(c[1]-a[1])*(d[0]-a[0])
            if abs(area2) > 1e-6:
                continue
            j = max(range(3),key=lambda j:sum((f[j][k]-f[j-1][k])**2 for k in range(2)))
            a,c,d = f[j-1], f[j], f[(j+1)%3]
            for p,nb in enumerate(faces):
                if p!=i and len(nb)==3 and a in nb and c in nb:
                    q = next(v for v in nb if v not in (a,c))
                    faces[i], faces[p] = [a,q,d],[q,c,d]
                    break
        for face in faces:
            b.face('Rubber_AT_Typography', [index[k] for k in face])
    finally:
        obj.to_mesh_clear()
        bpy.data.objects.remove(obj)
        bpy.data.curves.remove(curve)


def _tire():
    m = _Mesh()
    side = [(90, 215), (100, 225), (103, 232), (111, 239), (118, 253),
            (125, 273), (129, 289), (131, 292), (132.3, 293.6), (131, 295),
            (131, 322), (132.5, 324), (130.5, 326), (128.6, 337),
            (125, 348), (121, 359), (114, 369), (104, 373)]
    section = side+[(79, 375), (0, 376.1), (-79, 375)]+[(-x, r) for x,r in reversed(side)]
    m.lathe('Rubber_Tyre', section, 80, overrides={i:'Rubber_AT_Groove' for i in range(16,22)})
    # 36 alternating pitches per revolution, swept shoulder lugs crossing
    # onto the sidewall. The central V in each cross section is a real sipe.
    tooth, void = 'Rubber_AT_Lugs', 'Rubber_AT_Groove'
    steps = [(-.448,-13.),(-.409,-1.6),(-.377,0.),(-.021,0.),(0.,-3.25),
             (.021,0.),(.377,0.),(.409,-1.6),(.448,-13.)]
    pitch = tau/36
    for i in range(36):
        odd = i%2
        def tread(stations, phase):
            rings = []
            for x, r, rake, width, depth in stations:
                verts = []
                for j, (t,d) in enumerate(steps):
                    # Narrow lateral grooves change direction at the elbows.
                    offset = rake+t*width
                    if 3 <= j <= 5:
                        offset += .035*sin(.18*x)
                    a = (i+phase+offset) * pitch
                    rr = r + (d if d>-10. else -depth)
                    verts.append(m.vertex(_polar(x,rr,a)))
                rings.append(verts)
            m.sweep([tooth,tooth,tooth,void,void,tooth,tooth,tooth,void],rings,tooth)
        sign = -1 if odd else 1
        tread([(-22,383.8,.064,.80,12),(-19,387.9,.058,.89,15),
               (0,R,0.,1.,16),(19,387.9,-.130,.85,15),(22,384.8,-.15,.72,13)],.021)
        for hand in (-1, 1):
            h = hand
            tread([(26*h,386.7,-.057,.72,13),(49*h,387.1,.105,.91,15),
                   (68*h,386,.043,.91,14),(72*h,383,.035,.77,13)],.34 if h>0 else -.32)
            shift = 3.*sign*h
            tread([(77*h,382.3,.06,.79,12),(80*h,385.4,.065,.96,14),
                   ((101+shift)*h,383.9,.0,.95,15),(115*h,379.,-.09,.95,15),
                   (122*h,371.5,-.084,.77,17),(129*h,351+shift,-.014,.57,19)],
                  -.16 if h>0 else .14)
    # Circumferential bead guard and alternating shoulder buttresses.
    m.lathe('Rubber_Tyre',[(122,264),(125.3,266),(126.2,268),(123.7,271)],80)
    for i in range(36):
        a = pitch * (i-.16)
        rails=[]
        for r,x,w,q in [(329,130.1,4,.35),(332,131.7,7,.32),(345,130.5,9,.11),
                        (356,128.5,11,-.06),(364,124,13,-.11)]:
            rails.append([m.vertex(_polar(x+dx,r,a+q*pitch,dw*w)) for dx,dw in
                           [(-10,-1),(-1.7,-.9),(0,-.75),(0,.75),(-1.7,.9),(-10,1)]])
        m.sweep('Rubber_Tyre',rails)
    _raised_text(m,'ALL TERRAIN',pi/2,324,24)
    _raised_text(m,'265/65 R17',-pi/2,251,20)
    _raised_text(m,'4X4',0,82,19)
    _raised_text(m,'A/T',pi,79,19)
    return m


def _rim():
    b = _Mesh()
    cast, polished, black, lug = 'Alloy_SatinGraphite','Alloy_FaceCut','Alloy_Groove','Steel_Lug'
    # 17 inch bead seat, 7.5 inch nominal rim channel, rolled flange.
    b.lathe(cast, [(103,215),(104,223),(102,227),(99,228),(96,226),(94,216),
                  (63,216),(50,209),(-57,209),(-71,216),(-94,216),(-98,227),
                  (-102,227),(-103,222),(-100,210),(-69,207),(-54,198),
                  (48,198),(72,207),(93,207),(98,211)],64,
            overrides={0:polished,1:polished,2:polished,16:black,18:black,19:black})
    # Six bifurcated spokes with recessed graphite flanks and a turned facet.
    for k in range(6):
        a = k*pi/3
        for sg in (-1,1):
            rings=[]
            for radius, t, half, x, depth in (
                (77,8,12,83,34),(95,11,14,87,35),(111,14,13,94,26),
                (139,21,12.7,103,24),(165,29,14.8,108,25),
                (187,37,16,105,27),(202,47,19,99,28),(209,51,19,93,29)):
                profile = [(-2,-half+2),(0,-half+7),(0,half-4),(-1,half-1),(-3,half),
                           (-depth,half-1),(-depth,-half+2),(-6,-half)]
                rings.append([b.vertex(_polar(x+dx, radius, a, (t+dt)*sg))
                              for dx,dt in profile])
            b.sweep([cast,polished,polished,cast,cast,black,black,cast], rings, cast)
    b.lathe(cast, [(34,0),(34,82),(39,91),(53,96.5),(72,96.5),
                   (83,92),(85,87),(85,56),(87,52),(90,50),(90,0)],48,
            overrides={6:black,8:polished})
    b.lathe(black, [(89,0),(89,49),(93,48),(99,44),(100,41),
                    (99,38),(101,34),(101,0)],48,overrides={3:polished,4:cast})
    b.lathe(cast, [(100,0),(100,29),(102,28),(104,21),(104,0)],32,overrides={1:polished})
    for i in range(6):
        center = _polar(0,69.85,pi/6+i*pi/3)[1:]
        b.lathe(cast, [(83,12),(86,12),(89,15),(88,17),(84,18)],14,center)
        b.lathe(lug, [(84,0),(84,12.4),(88,12.4),(89.5,11),(89.5,0)],14,center)
        b.lathe(lug, [(88,0),(88,11.7),(101,11.7),(103,9.6),(103,0)],6,center)
    # Capped Schrader valve, recessed between adjacent spokes.
    center = _polar(0,199,pi/6)[1:]
    b.lathe(black,[(61,0),(61,11),(83,8),(87,4.2),(101,4.2),(101,0)],12,center)
    b.lathe(lug,[(100,0),(100,5),(108,5),(109,4.5),(109,0)],8,center)
    return b


def _disc():
    b = _Mesh()
    steel, hub, burnish = 'Steel_TurnedRotor','Steel_Hub','Alloy_Groove'
    b.lathe(hub, [(-81,0),(-81,60),(-41,61),(-34,86),(-17,100),
                  (14,104),(21,98),(24,95),(31,91),(34,79),(34,0)],48)
    b.lathe(steel,[(7,101),(7,155),(8.3,157),(14,157),(14,140),(22,140),
                   (22,157),(27,157),(28,155),(28,150),(28,149),(28,109),
                   (28,107),(28,103),(27,101)],60,overrides={4:burnish,9:hub,11:hub})
    for i in range(30):
        a=i*tau/30
        b.sweep(hub,[[b.vertex(_polar(x,r,a,t+offset))
                      for x,t in [(13,-1.7),(23,-1.7),(23,1.7),(13,1.7)]]
                      for r,offset in [(139,0),(156,4)]])
    return b


def _caliper(side):
    b = _Mesh()
    cast, hub, lug = 'Brake_Cast','Steel_Hub','Steel_Lug'
    a = pi-.07 if side>0 else .07
    def shoe(key, x0, x1, r0, r1, angle):
        rings=[]
        for j in range(-6,7):
            t = abs(j)
            d = 5 if t==6 else (1.5 if t==5 else 0.)
            lo, hi = r0+d, r1-d
            x, y = x0+d*.52,x1-d*.52
            rings.append([b.vertex(_polar(k,r,a+j*angle/6)) for k,r in
                         [(x,lo+2.8),(x,hi-2.8),(x+2.8,hi),(y-2.8,hi),
                          (y,hi-2.8),(y,lo+2.8),(y-2.8,lo),(x+2.8,lo)]])
        b.sweep(key,rings)
    shoe(hub,31,49,110,165,.475)
    shoe(cast,37,60,113,176,.424)
    shoe(cast,-26,4,113,171,.462)
    shoe(cast,-20,52,160,182,.376)
    for t in (-.238, .238):
        p=_polar(0,143,a+t)[1:]
        b.lathe(cast,[(57,0),(57,21),(63,20),(65,16),(65,0)],18,p)
        b.lathe(lug,[(64,0),(64,7),(68,7),(69,5.8),(69,0)],6,p)
    return b


def build(root):
    common = {'Tyre':_tire(), 'Rim':_rim(), 'BrakeDisc':_disc()}
    result={}
    for hand, side in (('L',-1),('R',1)):
        data = {role:m.commit(role+'_'+hand,side) for role,m in common.items()}
        shoe = _caliper(side).commit('Caliper_'+hand,side)
        for end,x,y in [('F',.7675,1.700),('R',.775,-1.385)]:
            tag=end+hand
            carrier=_object('Knuckle_'+tag,root,pos=(x*side,y,R*.001))
            spin=_object('Wheel_'+tag,carrier)
            spin['tyre_size']='265/65 R17'
            spin['nominal_radius_m']=R*.001
            for role,mesh in data.items():
                _object(role+'_'+tag,spin,mesh)
            _object('Caliper_'+tag,carrier,shoe)
            result[tag]=(carrier,spin)
    return result
