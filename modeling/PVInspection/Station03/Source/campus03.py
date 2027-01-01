"""Site furniture, substation envelope, separate O&M forecourts and modelled signage."""
import bpy, math, bmesh
from mathutils import Vector
from math import pi,cos,sin
def finish_mesh(mesh):
    mesh.update()
    while len(mesh.uv_layers):mesh.uv_layers.remove(mesh.uv_layers[0])
    uv=mesh.uv_layers.new(name='UVMap')
    for p in mesh.polygons:
        axis=max(range(3),key=lambda k:abs(p.normal[k]))
        u,v=((1,2),(0,2),(0,1))[axis]
        for i in p.loop_indices:
            pt=mesh.vertices[mesh.loops[i].vertex_index].co
            uv.data[i].uv=(pt[u],pt[v])
    mesh.update()
def sign(root,mat,text,loc,w,h,key='ivory',depth=.012):
    cu=bpy.data.curves.new(text,'FONT');cu.body=text;cu.align_x='CENTER';cu.align_y='CENTER'
    cu.font=bpy.data.fonts.load('C:/Windows/Fonts/simhei.ttf',check_existing=True)
    cu.space_character=1.11;cu.resolution_u=3;cu.extrude=depth*.5
    o=bpy.data.objects.new(text,cu);bpy.context.collection.objects.link(o)
    bpy.context.view_layer.update()
    m=bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(o,do_unlink=True);bpy.data.curves.remove(cu)
    bm=bmesh.new();bm.from_mesh(m)
    bmesh.ops.remove_doubles(bm,verts=bm.verts[:],dist=.00001)
    bmesh.ops.dissolve_degenerate(bm,edges=bm.edges[:],dist=.000001)
    bmesh.ops.triangulate(bm,faces=bm.faces[:]);bm.to_mesh(m);bm.free()
    lo=[min(p.co[k] for p in m.vertices) for k in range(3)]
    hi=[max(p.co[k] for p in m.vertices) for k in range(3)]
    s=min(w/(hi[0]-lo[0]),h/(hi[1]-lo[1]))
    for p in m.vertices:
        u,v,t=p.co;p.co=(loc[0]+(u-(lo[0]+hi[0])*.5)*s,loc[1]-(t-lo[2])+.00012,loc[2]+(v-(lo[1]+hi[1])*.5)*s)
    # Font converters leave UV islands on extrusion walls collapsed to lines.
    # Triangulate after non-uniform scaling; flip collinear cap diagonals onto a valid neighbour.
    bm=bmesh.new();bm.from_mesh(m)
    def thin(f):
        a,b,c=[tuple(v.co) for v in f.verts]
        u=[b[i]-a[i] for i in range(3)]
        v=[c[i]-a[i] for i in range(3)]
        twice=math.sqrt(sum((u[i]*v[(i+1)%3]-u[(i+1)%3]*v[i])**2 for i in range(3)))
        return twice<1e-12 or twice<1.e-4*max(e.calc_length() for e in f.edges)**2
    if any(ord(c)>128 for c in text):
        flat=[f for f in bm.faces if abs(f.normal.y)>.9]
        bmesh.ops.beautify_fill(bm,faces=flat,edges=[e for e in bm.edges if all(abs(f.normal.y)>.9 for f in e.link_faces)],method='AREA')
    for _ in range(6):
        invalid=[f for f in bm.faces if thin(f)]
        if not invalid:break
        for f in invalid:
            if not f.is_valid: continue
            edge=max(f.edges,key=lambda e:e.calc_length())
            if len(edge.link_faces)==2:
                bmesh.utils.edge_rotate(edge,True)
    invalid=[f for f in bm.faces if thin(f)]
    if invalid:raise RuntimeError('Unresolved thin strokes in '+text+str(len(invalid)))
    bm.normal_update();bm.to_mesh(m);bm.free()
    finish_mesh(m);m.materials.append(mat(key))
    obj=bpy.data.objects.new('Letter • '+text,m);obj.parent=root;bpy.context.collection.objects.link(obj)
    return obj
def identity(root,mat,name,lod):
    if lod>1:return
    if name in ('garage','office','store'):
        from service03 import LETTERS
        loc,w,h=LETTERS[name]
        sign(root,mat,{'garage':'车 辆 基 地','office':'运 维 中 心','store':'设 备 库'}[name],loc,w*.88,h*.76,'ivory',.034)
    elif not lod:
        info={'main':('GS  /  MAIN',(-.4,-3.0625,2.181),.62,.118),'combiner':('DC   /   PV 16',(0,-.123,1.445),.30,.042),'inverter':('PV   /   GRID',(-.094,-.218,1.110),.31,.05)}
        text,loc,w,h=info[name]
        sign(root,mat,text,loc,w,h,'black',.001)
class Pieces:
    def __init__(self,lod):
        self.v=[];self.faces=[];self.ids=[];self.keys=[];self.lod=lod
    def add(self,mat,verts,faces):
        if mat not in self.keys:self.keys.append(mat)
        q=self.keys.index(mat)
        n=len(self.v);self.v.extend(verts)
        for f in faces:self.faces.append(tuple(a+n for a in f));self.ids.append(q)
    def box(self,mat,x,y,z,w,d,h,angle=0):
        a,b=cos(angle),sin(angle)
        self.add(mat,[(x+a*u*w/2-b*v*d/2,y+b*u*w/2+a*v*d/2,z+k*h/2)
            for k in (-1,1) for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))],
            [(0,3,2,1),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)])
    def tube(self,mat,p,q,r,n=8):
        d=Vector(q)-Vector(p);a=d.normalized()
        u=a.cross(Vector((1,0,0)) if abs(a.x)<.83 else Vector((0,1,0))).normalized();v=a.cross(u)
        ring=[r*(u*cos(i*2*pi/n)+v*sin(i*2*pi/n)) for i in range(n)]
        self.add(mat,[tuple(Vector(pt)+off) for pt in (p,q) for off in ring],
            [tuple(reversed(range(n))),tuple(range(n,n*2))]+[(i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n)])
    def finish(self,root,mat):
        m=bpy.data.meshes.new(root.name+' / structure')
        m.from_pydata(self.v,[],self.faces)
        for k in self.keys:m.materials.append(mat(k))
        m.polygons.foreach_set('material_index',self.ids)
        finish_mesh(m)
        o=bpy.data.objects.new(m.name,m);o.parent=root;bpy.context.collection.objects.link(o)
        return o
def fence(g,x1,y1,x2,y2):
    b=g.box;dx=x2-x1;dy=y2-y1;length=math.hypot(dx,dy);n=math.ceil(length/2.55);ang=math.atan2(dy,dx)
    def rail(k,z,w,d,h):b(k,(x1+x2)/2,(y1+y2)/2,z,w,d,h,ang)
    rail('concrete',.15,length,.225,.32)
    for z in (.42,2.18):rail('slate',z,length,.065,.075)
    for i in range(n+1):
        x=x1+dx*i/n;y=y1+dy*i/n
        b('slate',x,y,1.28,.105,.105,2.17)
        if g.lod<2:
            b('zinc',x,y,2.38,.13,.13,.044)
            b('slate',x,y,.33,.154,.154,.05)
    count=(14,8,3)[g.lod]
    for i in range(count*n):
        t=(i+.5)/(count*n)
        b('zinc',x1+dx*t,y1+dy*t,1.34,.026 if not g.lod else .041,.032,1.89,ang)
def mast(g,x,y,h):
    b=g.box
    b('concrete',x,y,.263,.74,.74,.54);b('slate',x,y,.57,.44,.44,.084)
    g.tube('zinc',(x,y,.59),(x,y,h),.098,10)
    if not g.lod:
        for sx in (-1,1):
            for sy in (-1,1):b('steel',x+sx*.16,y+sy*.16,.63,.05,.05,.041)
    b('slate',x,y,h,.18,1.18,.135)
    for d in (-.46,.46):
        b('slate',x,y+d,h+.103,.596,.395,.15)
        b('light',x,y+d,h+.025,.52,.327,.012)
def yard(root,mat,g):
    b=g.box
    # The east service lane at northing -48 is already excluded by StationRoute.
    b('concrete',0,0,-.054,38.6,76.4,.119)
    for i in (-1,1):
        fence(g,i*18.8,-37.5,i*18.8,37.5)
        fence(g,i*18.69,-37.5,i*4.1,-37.5)
        # Gate posts, gate open into two fenced runs with hazard striping.
        b('slate',i*4,-37.5,1.38,.48,.48,2.76)
        b('zinc',i*4,-37.5,2.78,.56,.56,.08)
        b('light',i*4,-37.5,2.90,.28,.28,.16)
        b('teal',i*4,-37.5,1.75,.515,.515,.24)
        b('slate',i*6.22,-37.27,1.14,3.87,.125,2.07)
        if g.lod<2:
            for j in range(22):b('zinc',i*(4.39+.171*j),-37.353,1.14,.026,.059,1.98)
        b('yellow',i*6.22,-37.35,.43,3.88,.054,.12)
        for j in range(8):b('black',i*(4.52+.482*j),-37.384,.43,.21,.02,.12)
        # Service road and equipment colour boundaries.
        for x in (3.2,14.1):b('ivory',x*i,-7,.015,.098,10.54,.015)
        for y in (-12.26,-1.74):b('ivory',8.65*i,y,.015,10.94,.098,.015)
        for y in (-14.1,.01,3.99,27.62):b('yellow',0,y,.017,33,.098,.018)
        for j in range(10):b('yellow',i*2.82,-35.3+j*2.2,.015,.115,1.41,.015)
        for y in (-28,1.95,30.1):mast(g,i*17.42,y,8.56)
        # Grated cable raceways and marble-coloured cover slabs.
        for y in (-13.22,3.1,28.52):
            b('grille',8.67*i,y,.021,16.86,1.04,.026)
            for j in range(19 if g.lod<2 else 5):
                w=16.86/(19 if g.lod<2 else 5)
                b('zinc' if j%5==0 else 'concrete',i*(.24+w*(j+.5)),y,.043,w-.025,.943,.037)
        # Phase-contrast firewall, between independent main transformer bays.
        b('concrete',i*14.61,-7,2.59,.225,9.92,5.18)
        b('zinc',i*14.61,-7,5.21,.34,10,.071)
        if not g.lod:
            for y in (-11.78,-8.59,-5.41,-2.22):b('concrete',i*14.61,y,2.57,.445,.28,5.07)
    fence(g,-18.69,37.5,18.69,37.5)
    # Control annex, louvered doors and bus duct under the raised canopy.
    x=10.55;y=-23.9
    b('concrete',x,y,.195,11.44,6.62,.41)
    b('ivory',x,y,2.09,10.8,5.98,3.46)
    b('slate',x,y,3.92,11.3,6.42,.25)
    b('teal',x,y,3.62,10.9,6.04,.23)
    for j in range(7):
        xx=x-4.5+j*1.5
        b('slate',xx,y-3,1.69,1.339,.111,2.538)
        b('enamel',xx,y-3.065,1.69,1.255,.04,2.457)
        b('yellow',xx,y-3.09,2.25,.232,.014,.148)
        b('steel',xx+.47,y-3.117,1.49,.061,.068,.301)
        if g.lod<2:
            for k in range(9):b('grille',xx,y-3.114,.67+k*.051,1.05,.05,.023)
        if not g.lod:
            for k in range(14):b('steel',xx,y-3.124,.65+k*.034,1.02,.032,.01)
    for i in range(3):b('concrete',x,y-3.43-.34*i,.164-.062*i,10.8,.372,.334-.124*i)
    b('slate',x,y-3.11,3.36,5.45,.141,.65)
    # Phase labels and structural site sign.
    b('concrete',-10.75,-37.95,.28,9.57,.69,.585)
    b('slate',-10.75,-37.98,1.08,9.18,.355,1.35)
    b('teal',-14.88,-38.17,1.08,.33,.052,1.32)
    if g.lod<2:
        sign(root,mat,'戈壁光伏   /   升压站',(-10.52,-38.1575,1.08),7.78,.66,'ivory',.035)
        sign(root,mat,'继电保护室',(x,y-3.1805,3.36),4.25,.437)
    for i in range(4):
        xx=-13.5+9*i
        b('slate',xx,30,.075,7.56,2.3,.137)
        b('teal',xx,30,.251,7.31,2.04,.226)
        if g.lod<2:
            for j in range(6):b('zinc',xx-3+j*1.2,30,.394,1.17,1.87,.064)
    # Access arrows on the internal service lane.
    for y in (-34,-18):
        b('ivory',0,y,.02,.16,1.70,.017)
        for i in (-1,1):b('ivory',i*.29,y+.54,.02,.94,.155,.018,-i*pi/4)
def apron(g):
    b=g.box
    for x,y,w,d,z in [(-24,63.8,27,22,77),(79,15,30.8,22,25),(-31,-90,19,11,0)]:
        b('concrete',x,y,-.061,w,d,.14)
        for i in (-1,1):
            xx=x+i*(w*.5-.17)
            b('concrete',xx,y,.058,.34,d,.15)
            if g.lod!=2:
                for j in range(int(d/1.65)):
                    b('slate' if j%2==0 else 'yellow',xx,y-d*.5+.89+j*1.65,.15,.306,1.618,.045)
            for yy in [y-d*.5+1.6,y+d*.5-1.78]:mast(g,xx,yy,4.85)
        for j in range(1,int(d/4)+1):b('slate',x,y-d*.5+j*4,.012,w-.63,.027,.006)
        for j in range(1,int(w/5)+1):b('slate',x-w*.5+j*5,y,.012,.018,d-.22,.006)
        if x==79:
            for xx in (72.85,78.75,84.58,90.45):
                b('yellow',xx,15,.017,.105,20.8,.012)
            for i in range(14):b('ivory',67.2,5.6+.54*i,.021,4.83,.286,.022)
            for j in range(3):
                xx=x+(-3.2,2.65,8.5)[j]
                for i in (-1,1):b('ivory',xx+.354*i,16.1,.027,.97,.16,.015,-i*pi*.246)
                b('ivory',xx,15.01,.024,.16,2.8,.012)
        if x==-24:
            for i in range(4):
                xx=x-10.92+i*2.72
                b('ivory',xx,63,.017,.094,5.51,.014)
                if i<3:b('slate',xx+1.36,65.21,.084,1.8,.19,.168)
            for i in range(8):b('ivory',x+2.3,67.5+.588*i,.025,2.89,.277,.014)
            b('teal',x+2.3,67.01,.019,3.12,.45,.016)
def build(root,mat,name,lod):
    g=Pieces(lod)
    if name=='yard':yard(root,mat,g)
    else:apron(g)
    return [g.finish(root,mat)]
