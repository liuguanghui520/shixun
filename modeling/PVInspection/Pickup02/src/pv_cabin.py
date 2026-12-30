"""Double-cab five-seat interior, model 02. +Y nose, Z up, metres.

The SR cab outline in B2 p.96 informs the seat and backrest profiles.
Interior trim and displays are left-hand-drive adaptations for a white work pickup.
Mesh batching helpers adapted from the project 992 cabin, no runtime imports.
"""
from math import sin, cos, pi, radians
import bpy
import bmesh
from mathutils import Vector, Matrix

TAU = 2*pi
X, Y, Z = (Vector(v) for v in ((1,0,0),(0,1,0),(0,0,1)))
V = Vector
O = V((0,0,0))


def _material(name, color, rough, metal=0., coat=0., glow=0., sheen=0.):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    rgb = tuple((int(color[i:i+2],16)/255.)**2.2 for i in (0,2,4))+(1.,)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    m.diffuse_color, m.metallic, m.roughness = rgb, metal, rough
    bsdf = m.node_tree.nodes.get('Principled BSDF')
    for key,value in (('Base Color',rgb),('Metallic',metal),('Roughness',rough),
                      ('Coat Weight',coat),('Coat Roughness',.17),('Sheen Weight',sheen),
                      ('Emission Color',rgb),('Emission Strength',glow)):
        if key in bsdf.inputs:
            bsdf.inputs[key].default_value = value
    return m


def _link(name, data, parent, location=O, tilt=0., world=False):
    obj = bpy.data.objects.new(name,data)
    bpy.context.collection.objects.link(obj)
    obj.parent = parent
    if parent and world:
        # Door meshes use body-space coordinates. Offset locally so that
        # Blender and exported nodes share the same hinge, without parent inverses.
        location = parent.matrix_world.inverted_safe() @ V(location)
    obj.location = location
    obj.rotation_euler.x = tilt
    return obj


def _outline(width,depth,r,n=3):
    a,b=width*.5,depth*.5
    r=min(r,a*.985,b*.985)
    return [(sx*(a-r)+r*cos((q+k/n)*pi/2), sy*(b-r)+r*sin((q+k/n)*pi/2))
            for q,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1)))
            for k in range(n+1)]


def _circle(center,r,plane='XZ',n=32,start=0.,extent=TAU):
    a,b={'XZ':(X,Z),'XY':(X,Y),'YZ':(Y,Z)}[plane]
    return [V(center)+r*(a*cos(start+extent*i/n)+b*sin(start+extent*i/n))
            for i in range(n+(abs(extent-TAU)>1e-6))]


class _Batch:
    """Append closed shells in one local frame. One renderer per rigid group."""
    def __init__(self,finishes):
        self.mat=finishes
        self.verts=[]
        self.faces=[]
        self.slots={}
        self.props=[]

    def _face(self,mat,face,smooth=True):
        self.faces.append(face)
        self.props.append((self.slots.setdefault(mat,len(self.slots)),smooth))

    def rings(self,mat,rows,loop=False,smooth=True):
        start=len(self.verts)
        n=len(rows[0])
        for row in rows:
            self.verts.extend(row)
        for j in range(len(rows)-int(not loop)):
            a,b=start+j*n,start+(j+1)%len(rows)*n
            for i in range(n):
                k=(i+1)%n
                self._face(mat,(a+i,a+k,b+k,b+i),smooth)
        if not loop:
            self._face(mat,tuple(reversed(range(start,start+n))),False)
            end=len(self.verts)
            self._face(mat,tuple(range(end-n,end)),False)

    def loft(self,mat,profiles,n=5):
        # Sections: height, x, y, full width, full depth, corner radius.
        self.rings(mat,[[(cx+x,cy+y,z) for x,y in _outline(w,d,r,n)]
                        for z,cx,cy,w,d,r in profiles])

    def pad(self,mat,at,size,rad=.006,tilt=0.,n=3):
        w,d,h=size
        bevel=min(rad*.62,h*.31,w*.18,d*.18)
        m=Matrix.Rotation(tilt,3,'X')
        rows=[]
        for z,b in ((-h/2,bevel),(-h/2+bevel,0),(h/2-bevel,0),(h/2,bevel)):
            rows.append([V(at)+m@V((x,y,z)) for x,y in _outline(w-2*b,d-2*b,max(rad-b,.0001),n)])
        self.rings(mat,rows)

    def slab(self,mat,outline,lo,hi,plane='XZ',bevel=.0):
        # Rounded end bevels on extruded planar profiles.
        a,b,c={'XZ':(X,Z,Y),'YZ':(Y,Z,X),'XY':(X,Y,Z)}[plane]
        center=sum((a*u+b*v for u,v in outline),O.copy())/len(outline)
        ring=[a*u+b*v for u,v in outline]
        levels=[(lo,0),(hi,0)]
        if bevel:
            d=(hi-lo)*.19
            levels=[(lo,bevel),(lo+d,0),(hi-d,0),(hi,bevel)]
        self.rings(mat,[[p.lerp(center,f)+c*w for p in ring] for w,f in levels],smooth=bool(bevel))

    def tube(self,mat,path,r,n=6,loop=False):
        p=[V(a) for a in path]
        radii=r if isinstance(r,(list,tuple)) else [r]*len(p)
        rows=[]
        u=None
        for i,(a,rad) in enumerate(zip(p,radii)):
            prev=p[i-1] if loop or i else a
            nxt=p[(i+1)%len(p)] if loop or i<len(p)-1 else a
            tangent=(nxt-prev).normalized()
            if u is None or abs(u.dot(tangent))>.98:
                u=tangent.orthogonal().normalized()
            else:
                u=(u-tangent*u.dot(tangent)).normalized()
            v=tangent.cross(u)
            rows.append([a+rad*(cos(k*TAU/n)*u+sin(k*TAU/n)*v) for k in range(n)])
        self.rings(mat,rows,loop)

    def line(self,mat,a,b,r,n=6):
        self.tube(mat,[a,b],r,n)

    def disc(self,mat,at,r,depth,n=24,axis=Y):
        c=V(at)
        self.line(mat,c-axis*(depth/2),c+axis*(depth/2),r,n)

    def rim(self,mat,at,r,wire,n=40,plane='XZ',sides=6):
        self.tube(mat,_circle(at,r,plane,n),wire,sides,True)

    def label(self,mat,txt,at,height,face='driver',italic=0.):
        # Transient built-in font datablocks never enter the scene or exported file.
        font=bpy.data.curves.new('_PV02_lettering','FONT')
        font.body=txt
        font.align_x='CENTER'
        font.align_y='CENTER'
        font.shear=italic
        font.resolution_u=4
        ob=bpy.data.objects.new('_PV02_glyph',font)
        try:
            mesh=ob.to_mesh()
            if not mesh or not mesh.vertices:
                return
            a,b={'driver':(X,Z),'front':(-X,Z),'top':(X,Y),'sillL':(Y,-X),'sillR':(-Y,X)}[face]
            origin=len(self.verts)
            for pt in mesh.vertices:
                self.verts.append(V(at)+(a*pt.co.x+b*pt.co.y)*height)
            for f in mesh.polygons:
                if f.area*height*height>1.e-11:
                    self._face(mat,tuple(origin+i for i in f.vertices),False)
        finally:
            ob.to_mesh_clear()
            bpy.data.objects.remove(ob)
            bpy.data.curves.remove(font)

    def panel(self,mat,c,w,h,thick,r=.005,n=2):
        self.pad(mat,c,(w,h,thick),r,pi/2,n)

    def stitch(self,mat,path,step=.008,r=.00086):
        # Equal spacing through bends, without accumulating a visible gap.
        carry=.0
        for p,q in zip(path,path[1:]):
            a,b=V(p),V(q)
            span=(b-a).length
            while carry < span:
                self.line(mat,a.lerp(b,carry/span),a.lerp(b,(carry+.58*step)/span),r,4)
                carry+=step
            carry-=span

    def bake(self,name,parent,local=True):
        mesh=bpy.data.meshes.new(name+'_Mesh')
        mesh.from_pydata(self.verts,[],self.faces)
        for key in self.slots:
            mesh.materials.append(self.mat[key])
        for face,(index,smooth) in zip(mesh.polygons,self.props):
            face.material_index=index
            face.use_smooth=smooth
        mesh.update()
        bm=bmesh.new()
        try:
            bm.from_mesh(mesh)
            bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
            bm.to_mesh(mesh)
        finally:
            bm.free()
        mesh.update()
        return _link(name,mesh,parent,world=not local)


def _finishes():
    return {
        'hide':_material('Cabin_Graphite_Leather','30363d',.43,coat=.1),
        'panel':_material('Cabin_Grained_ABS','242a32',.53),
        'matte':_material('Cabin_Light_Ash','a5b0b6',.55),
        'fabric':_material('Cabin_Slate_Cloth','66707a',.83,sheen=.11),
        'braid':_material('Cabin_Deep_Weave','495460',.76,sheen=.06),
        'carpet':_material('Cabin_Floor_Liner','1d2229',.94,sheen=.05),
        'rubber':_material('Cabin_Elastomer','10161b',.63),
        'thread':_material('Cabin_Turquoise_Thread','46bdc5',.48,sheen=.16),
        'piano':_material('Cabin_Obsidian','09111b',.19,.12,.49),
        'lcd':_material('Cabin_Screen_Substrate','102636',.26,.15,.33),
        'steel':_material('Cabin_Satin_Alloy','b3bac0',.28,.8),
        'metal':_material('Cabin_Dark_Metal','525e69',.32,.65),
        'alert':_material('Cabin_Vermilion','e9422e',.39),
        'on':_material('Display_On','e6f5ff',.27,glow=1.85),
    }


def _neck(g,x,y,z,w,h,d):
    for s in (-1,1):
        a=x+s*w*.272
        g.disc('steel',(a,y,z-.019),.0065,.122,12,Z)
        g.disc('rubber',(a,y,z-.045),.016,.013,14,Z)
    # Foam rolls over a narrower bottom, exposing the two chrome posts.
    g.loft('hide',[(z+t*h,x,y+dy*d,w*sw,d*sd,.036) for t,sw,sd,dy in
        [(0,.75,.64,.05),(.045,.92,.82,.04),(.16,1,.99,.035),(.44,.992,1,.01),
         (.81,.90,.87,-.09),(.945,.79,.71,-.12),(.985,.65,.55,-.13),(1,.48,.4,-.13)]])
    for s in (-1,1):
        pts=[(x+s*w*f, y+d*b, z+h*c) for f,b,c in
             [(.361,.346,.07),(.403,.417,.18),(.401,.393,.42),(.38,.303,.74),(.32,.222,.93),(.19,.131,.99)]]
        g.tube('braid',pts,.00165,5)


def _front_seat(mats,root,s):
    g=_Batch(mats)
    x=s*.404
    for q in (-1,1):
        xr=x+q*.174
        g.pad('metal',(xr,.234,.621),(.035,.482,.043),.007,n=2)
        g.pad('rubber',(xr,.234,.647),(.048,.439,.022),.009,n=2)
        for y in (.011,.454):
            g.disc('steel',(xr,y,.642),.010,.009,8,Z)
    g.loft('panel',[(.651,x,.246,.394,.402,.040),(.666,x,.249,.441,.422,.055),
        (.707,x,.254,.468,.473,.057),(.758,x,.266,.492,.482,.054)])
    g.loft('hide',[(.703,x,.254,.466,.472,.06),(.718,x,.259,.493,.512,.056),
        (.779,x,.263,.502,.531,.065),(.803,x,.272,.48,.498,.058),(.814,x,.276,.41,.444,.058)])
    # The seat insert rises toward the front. Soft pleats bridge piping strips.
    for i in range(5):
        y=.111+i*.087
        g.pad('fabric',(x,y,.808+i*.008),(.317,.093,.051),.019,.095,3)
    spine=lambda z: .045-.278*(z-.795)
    for q in (-1,1):
        side=x+.195*q
        g.loft('hide',[(.747,side,.269,.10,.471,.046),(.792,side,.265,.116,.514,.056),
            (.829,side,.257,.116,.486,.055),(.857,side,.230,.104,.403,.048),
            (.875,side,.197,.074,.30,.036),(.880,side,.185,.042,.214,.019)])
        g.tube('braid',[(side+q*.008,y,z) for y,z in
              ((.058,.875),(.149,.880),(.273,.880),(.338,.875),(.426,.857),(.496,.829),(.518,.794))],.0021,6)
        g.stitch('thread',[(side+q*.019,y,z) for y,z in
              ((.066,.875),(.149,.880),(.27,.880),(.337,.875),(.424,.857),(.494,.829),(.514,.794))])
        # Rotary recline knob, metal fastener and outer slide adjuster.
        g.disc('panel',(x+.239*q,.060,.776),.049,.034,20,X)
        g.disc('metal',(x+.257*q,.060,.776),.034,.006,18,X)
        g.disc('rubber',(x+.260*q,.060,.776),.014,.005,12,X)
    # Parallel edge stitching catches a grazing reflection at open doors.
    for q in (-1,1):
        path=[(x+q*.156,y,.822+.095*(y-.111)) for y in (.115,.253,.395,.482)]
        g.stitch('braid',path,.008,.0011)
        g.stitch('matte',[(x+q*.251,.073,.779),(x+q*.251,.434,.779)],.010,.00091)
    g.pad('panel',(x+s*.241,.259,.736),(.031,.162,.032),.010)
    g.pad('metal',(x+s*.256,.275,.735),(.014,.096,.017),.005)
    g.tube('metal',[(x-.147,.400,.693),(x-.144,.49,.698),(x-.115,.508,.703),
                    (x+.115,.508,.703),(x+.144,.49,.698),(x+.147,.400,.693)],.008,8)
    g.line('rubber',(x-.108,.508,.703),(x+.108,.508,.703),.013,12)
    # Back cushion, recessed centre, curved wings and map pocket.
    g.loft('hide',[(z,x,spine(z),w,d,r) for z,w,d,r in
         [(.725,.347,.079,.028),(.779,.442,.114,.040),(.892,.468,.129,.049),
          (1.017,.464,.133,.060),(1.174,.459,.115,.053),(1.275,.470,.113,.051),
          (1.338,.45,.108,.052),(1.375,.388,.084,.042),(1.391,.306,.073,.034)]])
    for z,h,w,offset in [(.932,.142,.321,.074),(1.064,.132,.316,.067),
                          (1.191,.128,.306,.057),(1.297,.09,.278,.053)]:
        g.pad('fabric',(x,spine(z)+offset,z),(w,.051,h),.022,.271,3)
    for q in (-1,1):
        rows=[(.793,.192,.094,.105,.023),(.87,.183,.118,.172,.052),
              (.981,.189,.113,.19,.048),(1.12,.191,.109,.153,.036),
              (1.212,.189,.107,.131,.032),(1.305,.189,.111,.124,.027),
              (1.35,.173,.098,.106,.017),(1.377,.153,.064,.086,.008),(1.387,.133,.045,.063,.004)]
        g.loft('hide',[(z,x+q*dx,spine(z)+dy,w,d,w*.47) for z,dx,w,d,dy in rows])
        g.tube('braid',[(x+q*(dx-.003),spine(z)+dy+d*.499,z) for z,dx,w,d,dy in rows],.0027,6)
        g.stitch('thread',[(x+q*(dx+.006),spine(z)+dy+d*.498,z) for z,dx,w,d,dy in rows],.0093)
    # Raised grain lines on both front backrests.
    for k in range(-6,7):
        xx=x+.018*k
        g.line('braid',(xx,spine(.903)+.101,.903),(xx,spine(.971)+.101,.971),.0011,5)
        g.line('braid',(xx,spine(1.025)+.094,1.025),(xx,spine(1.101)+.094,1.101),.0011,5)
        g.line('braid',(xx,spine(1.155)+.084,1.155),(xx,spine(1.221)+.084,1.221),.0011,5)
    g.pad('hide',(x,spine(1.015)-.064,1.015),(.336,.023,.234),.016,.271,3)
    g.line('braid',(x-.162,spine(1.127)-.074,1.127),(x+.162,spine(1.127)-.074,1.127),.005)
    _neck(g,x,spine(1.40),1.431,.246,.188,.129)
    # Buckle is visible in the gap between the bolster and centre console.
    g.pad('rubber',(x-s*.266,.133,.812),(.039,.069,.112),.011,-.15)
    g.pad('alert',(x-s*.266,.141,.868),(.030,.052,.011),.004,-.15)
    g.bake('Seat_Front_'+('L' if s<0 else 'R'),root)


def _rear(mats,root):
    g=_Batch(mats)
    g.loft('panel',[(.596,0,-.446,1.221,.422,.044),(.685,0,-.44,1.276,.472,.053),
                    (.757,0,-.411,1.327,.466,.058)])
    g.loft('hide',[(.691,0,-.417,1.285,.42,.054),(.721,0,-.413,1.342,.458,.063),
                    (.797,0,-.391,1.368,.472,.064),(.831,0,-.382,1.348,.445,.054)])
    # Tucked rear backrest fits under the rear glass. Shorter centre headrest.
    spine=lambda z: -.585-.214*(z-.838)
    g.loft('hide',[(z,0,spine(z),w,d,.046) for z,w,d in
        [(.755,1.216,.108),(.814,1.326,.130),(.886,1.34,.139),(1.151,1.301,.132),
         (1.327,1.263,.125),(1.361,1.201,.094),(1.369,1.155,.079)]])
    for i in (-1,0,1):
        x=i*.443
        w=.34 if i else .37
        for k in range(3):
            g.pad('fabric',(x,-.486+.12*k,.826+.013*k),(w,.126,.046),.02,.11)
            z=.95+.153*k
            g.pad('fabric',(x,spine(z)+.063,z),(w,.048,.155),.020,.211)
        for q in (-1,1):
            g.stitch('braid',[(x+q*w*.401,spine(z)+.088,z) for z in (.893,1.041,1.203,1.307)],.010,.0009)
        _neck(g,x,spine(1.375),1.408,.229 if i else .184,.127 if i else .088,.10)
    for s in (-1,1):
        for x in (s*.217,s*.640):
            g.loft('hide',[(z,x,spine(z)+.041,w,d,min(w,d)*.45) for z,w,d in
                    [(.831,.086,.119),(.960,.099,.157),(1.171,.085,.119),
                     (1.297,.069,.108),(1.349,.051,.065)]])
            g.tube('thread',[(x,spine(z)+dy,z) for z,dy in
                    ((.872,.108),(.96,.120),(1.171,.101),(1.297,.094),(1.345,.072))],.0016,5)
            g.pad('hide',(x,-.365,.844),(.083,.367,.064),.037,.09)
        g.pad('rubber',(s*.226,-.515,.86),(.062,.081,.050),.012)
        g.pad('alert',(s*.226,-.498,.886),(.048,.036,.011),.004)
        # Inertia-reel webbing stowed outboard of rear passengers.
        g.slab('braid', [(-.747,1.392),(-.695,1.392),(-.456,.856),(-.519,.856)],
               .698*s,.703*s,'YZ')
        g.pad('panel',(s*.696,-.717,1.388),(.031,.086,.061),.013)
    g.bake('Seat_Rear_Bench',root)
def _card(mats,hinge,key):
    g=_Batch(mats)
    side=-1 if key[1]=='L' else 1
    front=key.startswith('F')
    y0,y1=(-.031,.993) if front else (-.661,-.122)
    def y(u):return y0+(y1-y0)*u
    def strip(mat,profile,a,b,bevel=0.):
        g.slab(mat,[(y(u),z) for u,z in profile],a*side,b*side,'YZ',bevel)
    # Lower lip inclines toward the front wheel arch. The rear panel is
    # shorter but uses the same lift handles and switch depth.
    bottom=[(.949,.712),(.837,.638),(.797,.612)] if front else [(.973,.647),(.936,.612)]
    strip('panel',[(.025,1.145),(.056,1.159),(.95,1.154),(.996,1.115),(.99,.826)]
          +bottom+[(.081,.612),(.035,.646),(.012,.712),(.003,1.087)],.765,.803,.022)
    strip('hide',[(.018,1.137),(.036,1.156),(.957,1.15),(.991,1.123),(.964,1.073),
                  (.624,1.085),(.493,1.053),(.032,1.054)],.751,.786,.027)
    strip('fabric',[(.038,1.041),(.565,1.041),(.68,.957),(.552,.864),(.122,.838),
                    (.058,.882)],.754,.769,.037)
    strip('metal',[(.137,1.054),(.554,1.053),(.618,1.081),(.868,1.081),
                   (.873,1.068),(.65,1.065),(.57,1.039),(.188,1.039)],.746,.764,.039)
    g.tube('thread',[(side*.752,y(u),z) for u,z in ((.055,1.064),(.49,1.067),(.633,1.098),
                                                     (.86,1.099),(.955,1.096))],.00145,5)
    # Recessed release cup, lever, push lock and tubular pull.
    x=side*.747
    strip('rubber',[(.545,1.049),(.622,1.074),(.787,1.069),(.762,1.009),(.557,1.014)],
          .744,.772,.053)
    g.tube('steel',[(side*.744,y(.576),1.03),(side*.741,y(.62),1.031),
                     (side*.741,y(.725),1.042),(side*.751,y(.737),1.05)],
           [.005,.009,.009,.008],9)
    g.pad('alert',(x,y(.767),1.057),(.012,.018,.009),.002,n=1)
    g.tube('hide',[(side*.76,y(.768),.995),(side*.749,y(.699),.978),
                    (side*.747,y(.543),.90),(side*.748,y(.46),.889)],.015,9)
    g.tube('metal',[(side*.748,y(.757),1.002),(side*.739,y(.698),.978),
                    (side*.739,y(.543),.902),(side*.738,y(.46),.893)],.003,6)
    g.pad('hide',(side*.756,y(.358),.884),(.048,y(.669)-y(.037),.060),.022)
    g.stitch('thread',[(side*.732,y(.064),.879),(side*.732,y(.653),.879)],.009)
    g.pad('piano',(side*.752,y(.499),.914),(.036,.155 if front else .084,.013),.008,n=2)
    for delta in ((-.043,0,.043) if key=='FL' else (0.,)):
        g.pad('panel',(side*.751,y(.499)+delta,.923),(.022,.029,.010),.004,-.14,2)
        g.pad('matte',(side*.751,y(.499)+delta+.009,.927),(.012,.003,.003),.001,n=1)
    strip('rubber',[(.057,.799),(.565,.796),(.51,.672),(.121,.668)],.758,.768,.045)
    strip('panel',[(.057,.761),(.575,.738),(.532,.665),(.129,.652)],.739,.764,.047)
    g.tube('hide',[(side*.74,y(u),z) for u,z in ((.064,.759),(.192,.754),(.569,.738))],.005)
    # Concentric speaker surrounds with clipped horizontal protective slats.
    r=.079 if front else .061
    c=V((side*.76,y(.737),.748))
    g.disc('rubber',c,r,.017,32,X)
    g.rim('metal',c-X*side*.008,r,.002,32,'YZ',5)
    for n in range(-7,8):
        h=n*r*.117
        dy=(r*r*.91-h*h)**.5
        g.line('panel',c+V((-side*.01,-dy,h)),c+V((-side*.01,dy,h)),.0022,4)
    g.bake('DoorCard_'+key,hinge,local=False)


def _wheel(mats,root):
    c=V((-.404,.610,1.076))
    tilt=-radians(18)
    axis=Matrix.Rotation(tilt,3,'X')@Y
    g=_Batch(mats)
    g.line('rubber',c+axis*.021,c+axis*.251,.041,24)
    for s in (-1,1):
        g.tube('panel',[c+axis*.107,c+axis*.099+X*(s*.080),c+axis*.067+X*(s*.143)],
               [.014,.011,.013],10)
        g.line('rubber',c+axis*.078+X*(s*.12),c+axis*.061+X*(s*.174),.016,14)
        for o in (0,.005,.011):
            g.disc('metal',c+axis*(.061+o*.3)+X*(s*(.163-o)),.0165,.0018,14,X)
    g.bake('Steering_Column',root)
    pivot=_link('SteeringWheel',None,root,c,tilt)
    pivot.empty_display_size=.047
    g=_Batch(mats)
    pts=_circle(O,.17,n=96)
    g.tube('hide',pts,[.0188+.0045*max(0,1-abs(p.z-.038)/.063) for p in pts],16,True)
    g.rim('rubber',(0,-.007,0),.153,.0019,88,'XZ',5)
    for i in range(116):
        a=i*TAU/116
        u=X*cos(a)+Z*sin(a)
        v=-X*sin(a)+Z*cos(a)
        if abs(u.z)<.22 or u.z<-.96:continue
        g.line('thread',u*.153-v*.0029-Y*.009,u*.153+v*.0029-Y*.006,.00086,4)
    g.disc('panel',(0,.024,0),.068,.040,36)
    for s in (-1,1):
        def spoke(mat,coords,lo,hi,bevel=.06):
            g.slab(mat,[(s*x,z) for x,z in coords],lo,hi,'XZ',bevel)
        spoke('panel',[(.042,.033),(.145,.027),(.165,.015),(.166,-.015),
                       (.094,-.053),(.051,-.048)],-.010,.029)
        spoke('steel',[(.057,-.030),(.114,-.025),(.155,-.011),(.14,-.028),
                       (.093,-.054),(.045,-.044)],-.011,.013)
        spoke('piano',[(.057,.025),(.126,.021),(.137,.008),(.124,-.026),
                       (.083,-.040),(.059,-.034)],-.016,.006)
        spoke('panel',[(.009,-.035),(.053,-.049),(.032,-.154),(.011,-.166)],-.003,.024)
        spoke('metal',[(.049,-.043),(.057,-.043),(.030,-.158),(.023,-.155)],-.009,.005)
        dx=s*.095
        g.disc('metal',(dx,-.017,.000),.020,.007,24)
        g.rim('steel',(dx,-.021,0),.0165,.0013,24,'XZ',5)
        g.disc('panel',(dx,-.021,0),.009,.008,16)
        g.label('matte','OK' if s<0 else 'SET',(dx,-.0252,-.002),.0081)
        for i in (-1,1):
            g.disc('panel',(dx+i*.026,-.018,-.003),.006,.009,12)
            g.line('matte',(dx+i*.026-.003,-.023,-.003),(dx+i*.026+.003,-.023,-.003),.00065,4)
            if i==1:
                g.line('matte',(dx+i*.026,-.023,-.006),(dx+i*.026,-.023,0),.00065,4)
    g.panel('rubber',(0,-.010,0),.139,.127,.032,.047,5)
    g.panel('hide',(0,-.026,.001),.130,.115,.021,.042,5)
    g.panel('metal',(0,-.037,.004),.053,.023,.004,.008)
    g.label('matte','4x4',(0,-.0394,.004),.015)
    g.label('braid','SRS AIRBAG',(0,-.0367,-.031),.010)
    g.bake('Steering_Grip',pivot)


def _gauge(g,root,x,speed):
    r=.066
    c=V((x,.765,1.124))
    def axis(t):
        a=radians(-125+250*t)
        return X*sin(a)+Z*cos(a)
    g.disc('rubber',c+Y*.017,r+.007,.037,48)
    g.disc('piano',c,r,.004,48)
    g.rim('steel',c-Y*.002,r,.0026,56,'XZ',7)
    g.rim('thread',c-Y*.002,r*.83,.0008,48,'XZ',4)
    major=6
    for i in range(major*5+1):
        u=axis(i/(major*5))
        big=i%5==0
        col='alert' if not speed and i>=23 else ('on' if big else 'matte')
        g.line(col,c-Y*.0029+u*r*(.77 if big else .887),c-Y*.0029+u*r*.949,
               .00112 if big else .0006,4)
        if big:
            g.label('on',str((i//5)*(40 if speed else 1)),c-Y*.0032+u*r*.625,.0127 if speed else .0148)
    g.label('matte','km/h' if speed else 'x1000',c-Y*.0034-Z*.024,.0108)
    needle=_Batch(g.mat) if speed else g
    pos=O if speed else c-Y*.007
    v=axis(0 if speed else .14)
    needle.tube('alert',[pos-v*.013,pos,pos+v*.054],[.0014,.0023,.00085],7)
    needle.disc('rubber',pos,.008,.006,18)
    needle.disc('metal',pos-Y*.003,.0048,.002,14)
    if speed:
        pivot=_link('SpeedNeedle',None,root,c-Y*.007)
        pivot.empty_display_size=.014
        needle.bake('Speed_Pointer',pivot)
def _dash(mats,root):
    g=_Batch(mats)
    g.loft('panel',[(.824,0,.979,1.253,.218,.041),(.897,0,.947,1.416,.301,.061),
        (1.022,0,.951,1.425,.316,.072),(1.137,0,.948,1.424,.324,.060),
        (1.173,0,.965,1.406,.287,.044)])
    g.loft('hide',[(1.138,0,.946,1.415,.332,.06),(1.16,0,.948,1.425,.338,.061),
        (1.181,0,.966,1.418,.31,.068),(1.20,0,.982,1.368,.258,.069)])
    for s in (-1,1):
        # Short surface slots at the base of the windscreen.
        for y in (1.031,1.042,1.053):
            g.pad('rubber',(s*.327,y,1.200),(.476,.006,.002),.002,n=1)
        g.panel('metal',(s*.409,.794,1.053),.517,.016,.021,.006)
        g.panel('rubber',(s*.646,.805,1.104),.092,.134,.056,.020)
        g.panel('steel',(s*.646,.781,1.104),.089,.127,.017,.016)
        g.panel('rubber',(s*.646,.772,1.104),.079,.115,.014,.015)
        for j in range(7):
            g.pad('metal',(s*.646,.763,1.104+(j-3)*.014),(.074,.02,.004),.001,-.17,1)
        g.pad('matte',(s*.646,.756,1.107),(.025,.011,.007),.002,n=1)
    g.panel('hide',(.399,.792,.946),.43,.168,.025,.025,4)
    g.panel('panel',(.398,.777,.981),.122,.041,.017,.015)
    g.panel('steel',(.398,.767,.983),.099,.011,.007,.004)
    g.panel('hide',(.393,.784,1.11),.409,.081,.029,.023)
    g.stitch('matte',[(.202,.769,1.090),(.576,.769,1.09)],.0086)
    # Driver binnacle. The dials float in front of the lower moulding.
    g.slab('panel',[(-.59,1.024),(-.595,1.145),(-.564,1.193),(-.514,1.217),
                   (-.301,1.217),(-.243,1.193),(-.217,1.142),(-.223,1.024)],.805,.960,'XZ',.022)
    g.slab('hide',[(-.602,1.134),(-.578,1.196),(-.517,1.226),(-.302,1.226),(-.234,1.199),
                  (-.213,1.131),(-.25,1.178),(-.299,1.198),(-.51,1.198),(-.564,1.177)],.749,.947,'XZ',.032)
    _gauge(g,root,-.504,False)
    _gauge(g,root,-.304,True)
    g.panel('piano',(-.404,.782,1.12),.066,.112,.026,.012)
    g.panel('lcd',(-.404,.767,1.12),.058,.096,.008,.005)
    g.label('on','P',(-.404,.7624,1.139),.028)
    g.label('on','TRIP A',(-.404,.7624,1.112),.011)
    g.label('matte','236.4',(-.404,.7624,1.094),.014)
    # Centre stack. The black inlay supports the screen and hard keys.
    g.panel('metal',(0,.792,1.058),.362,.324,.099,.037,4)
    g.panel('panel',(0,.743,1.07),.345,.317,.023,.029)
    for s in (-1,1):
        g.panel('rubber',(s*.089,.732,1.195),.132,.048,.017,.012)
        for k in (-1,0,1):
            g.pad('metal',(s*.089,.724,1.194+k*.011),(.122,.014,.003),.001,n=1)
        g.pad('steel',(s*.09,.719,1.191),(.023,.012,.005),.002,n=1)
    g.slab('alert',[(-.010,1.187),(.010,1.187),(0,1.205)],.722,.733)
    g.panel('piano',(0,.729,1.088),.300,.155,.028,.013,3)
    g.panel('lcd',(0,.714,1.088),.211,.132,.006,.007)
    # No raster assets, external fonts or non-exportable text objects.
    for s in (-1,1):
        x=s*.127
        g.disc('metal',(x,.710,1.041),.016,.014,24)
        g.disc('rubber',(x,.703,1.041),.013,.013,20)
        g.line('matte',(x,.696,1.047),(x,.696,1.052),.001,5)
        for i,txt in enumerate(('MAP','NAV','INFO') if s<0 else ('RADIO','TEL','SET')):
            z=1.14-i*.031
            g.panel('panel',(x,.714,z),.032,.022,.007,.003,1)
            g.label('matte',txt,(x,.7102,z),.0082)
    for z in (1.054,1.126):
        g.line('metal',(-.098,.710,z),(.098,.710,z),.00065,4)
    g.label('on','FM     RADIO',(-.058,.7104,1.139),.012)
    g.label('on','12:48',(.068,.7104,1.139),.015)
    g.label('on','98.6',(0,.7104,1.093),.047)
    g.label('thread','MHz',(.066,.7104,1.087),.014)
    for i in range(29):
        x=(i-14)*.0063
        g.line('thread' if i==14 else 'matte',(x,.7101,1.061),(x,.7101,1.061+(.008 if i%4==2 else .004)),.00066,4)
    g.label('on','1       2       3       4       5       6',(0,.7104,1.037),.0122)
    for i,txt in enumerate(('22','A/C','22')):
        x=(i-1)*.103
        g.disc('rubber',(x,.728,.96),.039,.018,32)
        g.disc('metal',(x,.710,.96),.035,.031,32)
        g.rim('steel',(x,.696,.96),.033,.0022,32,'XZ',5)
        g.disc('piano',(x,.693,.96),.029,.012,32)
        g.label('on',txt,(x,.6864,.96),.021)
        g.line('matte',(x,.686,.979),(x,.686,.986),.0014,6)
        if i!=1:
            for sign,mat in ((-1,'thread'),(1,'alert')):
                g.tube(mat,_circle((x,.716,.96),.039,'XZ',8,pi/2+.22*sign,sign*1.18),.00135,5)
    g.bake('Cockpit_Dashboard',root)


def _console(mats,root):
    g=_Batch(mats)
    g.loft('panel',[(.573,0,.43,.261,1.016,.054),(.728,0,.425,.251,.99,.039),
                    (.765,0,.427,.236,.945,.032)])
    g.loft('panel',[(.692,0,.783,.243,.256,.043),(.811,0,.794,.278,.277,.032),
                    (.909,0,.803,.321,.204,.025),(.955,0,.804,.325,.156,.024)])
    g.panel('rubber',(0,.680,.834),.220,.072,.048,.015)
    g.panel('metal',(0,.655,.81),.217,.010,.013,.004)
    g.pad('panel',(0,.098,.808),(.220,.307,.129),.033)
    g.pad('hide',(0,.098,.885),(.227,.305,.057),.039)
    for s in (-1,1):
        g.stitch('matte',[(.093*s,-.026,.9135),(.093*s,.222,.9135)],.01,.0007)
        g.disc('metal',(.053*s,.316,.765),.047,.011,32,Z)
        g.disc('rubber',(.053*s,.316,.771),.042,.006,32,Z)
        g.rim('panel',(.053*s,.316,.775),.034,.002,24,'XY',5)
    g.pad('steel',(0,.526,.765),(.218,.258,.024),.027)
    g.pad('piano',(0,.526,.777),(.203,.246,.012),.021)
    g.loft('hide',[(.782,-.016,.524,.119,.174,.025),(.795,-.024,.541,.109,.123,.025),
                    (.816,-.016,.53,.078,.104,.027),(.838,-.016,.526,.058,.063,.027),
                    (.861,-.016,.525,.032,.035,.014)])
    g.disc('steel',(-.016,.525,.876),.013,.064,18,Z)
    g.loft('hide',[(.885,-.016,.525,.031,.044,.014),(.91,-.016,.52,.054,.074,.026),
                    (.943,-.016,.515,.071,.088,.034),(.963,-.016,.514,.063,.076,.028),
                    (.970,-.016,.516,.038,.058,.018)])
    g.pad('metal',(-.016,.518,.967),(.045,.064,.012),.017)
    g.label('matte','4WD',(-.016,.517,.9734),.013,'top')
    for i,letter in enumerate('PRNDS'):
        g.label('on' if i==0 else 'matte',letter,(.068,.594-.035*i,.7835),.017,'top')
    g.bake('Centre_Console',root)


def _tub(mats,root):
    g=_Batch(mats)
    g.pad('carpet',(0,.165,.579),(1.434,1.865,.037),.045)
    g.pad('carpet',(0,1.032,.744),(1.391,.115,.329),.022,-.045)
    for s in (-1,1):
        g.pad('panel',(s*.695,.124,.616),(.044,1.672,.048),.019)
        g.pad('metal',(s*.695,.258,.643),(.032,.413,.008),.009)
        g.pad('rubber',(s*.41,.693,.603),(.449,.54,.016),.041)
        for i in range(-7,8):
            g.line('panel',(s*.41+i*.025,.485,.612),(s*.41+i*.025,.90,.612),.0027,5)
        g.slab('braid',[(-.088,1.399),(-.043,1.399),(.009,.692),(-.042,.692)],s*.689,s*.693,'YZ')
        g.pad('panel',(s*.688,-.064,1.398),(.035,.084,.06),.013)
        g.pad('metal',(s*.691,-.031,.973),(.018,.055,.041),.009)
    for x,w,h,z in ((-.536,.083,.146,.713),(-.389,.115,.074,.755),(-.278,.057,.123,.713)):
        g.line('metal',(x,.872,z),(x,.966,.844),.010,8)
        g.pad('rubber',(x,.873,z),(w,.021,h),.01,-.244)
        for i in range(-int(h/.036),int(h/.036)+1):
            g.pad('metal',(x,.861+.0044*i,z+.0178*i),(w*.84,.005,.005),.002,-.244,1)
    g.tube('panel',[(0,.544,1.692),(0,.487,1.661),(0,.413,1.651)],.013,10)
    g.pad('panel',(0,.414,1.643),(.245,.031,.077),.015,.085,4)
    g.pad('steel',(0,.397,1.643),(.234,.008,.065),.009,.085,3)
    g.bake('Cabin_Floor_Trim',root)


def build(root,doors):
    """Left hand drive. Door keys FL, FR, RL, RR are vehicle-space hinges.
    SteeringWheel retains a -18 degree X base tilt followed by local +Y.
    SpeedNeedle moves from 0 to +250 degrees local Y for 0..240 km/h.
    """
    bpy.context.view_layer.update()
    mats=_finishes()
    _tub(mats,root)
    for s in (-1,1):
        _front_seat(mats,root,s)
    _rear(mats,root)
    _console(mats,root)
    _dash(mats,root)
    _wheel(mats,root)
    for key in ('FL','FR','RL','RR'):
        _card(mats,doors[key],key)
    bpy.context.view_layer.update()
