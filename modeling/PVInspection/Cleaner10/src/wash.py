"""PV10 wash equipment, metres, forward +Y. No scene hooks or operators.

build(root) installs a deck package, nose tank and quick-change head.
pose(u, spin) sets the last assembly absolutely. 0=travel, 1=work, roll in
radians around the spindle's local +Y. Bake transforms after each pose.
The onboard 3.2 m rack and folded linkage are original packaging studies.
"""
import math as m
from math import sin, cos, pi, radians as rad
from array import array
import bpy
from mathutils import Vector as V

_RIG = None
_TAU = 2*pi
_X, _Y, _Z = V((1,0,0)), V((0,1,0)), V((0,0,1))


def _materials():
    # Linear BSDF values. Shared body colour is left intact if provided.
    palette = {
        "white": ("Paint_PearlWhite", (.827,.862,.875), .18,.255),
        "tank": ("PV10_HDPE_Ivory", (.82,.847,.798), .01,.36),
        "ink": ("PV10_Graphite", (.041,.056,.069), .48,.31),
        "dark": ("PV10_Nitrile", (.009,.014,.018), .01,.56),
        "steel": ("PV10_SatinSteel", (.36,.409,.436), .79,.29),
        "rod": ("PV10_RodChrome", (.64,.709,.74), .92,.155),
        "alloy": ("PV10_Aluminium", (.34,.392,.416), .67,.36),
        "teal": ("PV10_Aqua", (.012,.366,.415), .18,.25),
        "brass": ("PV10_Brass", (.561,.325,.098), .75,.265),
        "red": ("PV10_Vermilion", (.666,.031,.013), .16,.315),
        "amber": ("PV10_ReflexAmber", (.944,.246,.013), .06,.22),
        "hose": ("PV10_RedHose", (.365,.032,.019), .025,.456),
        "screen": ("PV10_LevelGlass", (.018,.106,.133), .285,.146),
        "felt": ("PV10_PileShadow", (.004,.025,.123), .0,.74),
        "blue": ("PV10_PileBlue", (.009,.103,.513), .0,.608),
        "ocean": ("PV10_PileOcean", (.008,.064,.389), .0,.66),
        "sky": ("PV10_PileTips", (.022,.207,.708), .0,.601),
        "sky2": ("PV10_PileAzure", (.016,.15,.596), .0,.59),
    }
    result = {}
    for k,(name,rgb,metal,rough) in palette.items():
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
            mat.diffuse_color = (*rgb,1)
            mat.metallic,mat.roughness = metal,rough
            p = mat.node_tree.nodes.get("Principled BSDF")
            p.inputs["Base Color"].default_value = (*rgb,1)
            p.inputs["Roughness"].default_value = rough
            p.inputs["Metallic"].default_value = metal
            if "Pile" in name:
                p.inputs["Sheen Weight"].default_value = .15
            elif k in ("white","teal","screen","amber"):
                p.inputs["Coat Weight"].default_value = .28
                p.inputs["Coat Roughness"].default_value = .17
        result[k]=mat
    return result


def _link(parent,obj):
    collections = parent.users_collection
    (collections[0] if collections else bpy.context.collection).objects.link(obj)
    obj.parent = parent
    return obj


def _pivot(parent,name,loc=(0,0,0),axis=None):
    obj = _link(parent,bpy.data.objects.new("PV10_"+name,None))
    obj.empty_display_size=.07
    obj.location=loc
    if axis:
        obj["axis"]=axis
    return obj


def _basis(d):
    axis=V(d).normalized()
    a=(_Z if abs(axis.z)<.92 else _Y).cross(axis).normalized()
    return a,axis.cross(a)


class _Batch:
    """Each loft is closed and consistently wound, with its own UV islands."""
    def __init__(self):
        self.verts=[]
        self.faces=[]
        self.smooth=[]
        self.mats={}
        self.indices=[]
        self.uv=array('f')

    def face(self,ids,key,smooth,uv):
        self.faces.append(ids)
        self.indices.append(self.mats.setdefault(key,len(self.mats)))
        self.smooth.append(smooth)
        self.uv.extend(uv)

    def loft(self,rings,key,smooth=True,band=None):
        n=len(rings[0])
        start=len(self.verts)
        for ring in rings:
            self.verts.extend(ring)
        end=start+n*(len(rings)-1)
        for offset,reverse in ((start,True),(end,False)):
            order=range(n-1,-1,-1) if reverse else range(n)
            self.face(tuple(offset+i for i in order),key,False,
                      [t for i in order for t in (.5+.49*cos(_TAU*i/n),.5+.49*sin(_TAU*i/n))])
        count=len(rings)-1
        for j in range(count):
            off=start+j*n
            tag=band[j] if band else key
            v,w=j/count,(j+1)/count
            for i in range(n):
                a,b=off+i,off+(i+1)%n
                u,t=i/n,(i+1)/n
                self.face((a,b,b+n,a+n),tag,smooth,(u,v,t,v,t,w,u,w))

    def box(self,pos,size,key,r=0,seg=2,axes=None):
        x,y,z=(s*.5 for s in size)
        r=min(r,min(x,y,z)*.95)
        center=V(pos)
        a,b,c=axes if axes is not None else (_X,_Y,_Z)
        rings=[]
        if r>0:
            ns=5 if seg>=5 else 1
            # radial inset, height increment at each shoulder
            fillet=[(.82*r*(1-sin(i*pi*.5/ns)),r*(1-cos(i*pi*.5/ns))) for i in range(ns+1)]
            profile=[(-z+h,d) for d,h in fillet]+[(z-h,d) for d,h in reversed(fillet)]
        else:
            profile=[(-z,0),(z,0)]
            seg=0
        for h,d in profile:
            ring=[]
            for k,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
                corner=center+c*h+a*((x-r)*sx)+b*((y-r)*sy)
                for i in range(seg+1):
                    f=(k+i/max(1,seg))*pi*.5
                    ring.append(corner+(r-d)*(cos(f)*a+sin(f)*b))
            rings.append(ring)
        self.loft(rings,key,seg>=4)

    def beam(self,p,q,w,h,key,r=.004,side=None):
        p,q=V(p),V(q)
        d=q-p
        a,b=_basis(d)
        if side is not None:
            b=d.cross(V(side)).normalized()
            a=b.cross(d).normalized()
        self.box((p+q)*.5,(w,h,d.length),key,r,1,(a,b,d.normalized()))

    def cyl(self,p,q,r,key,n=16,r2=None):
        p,q=V(p),V(q)
        a,b=_basis(q-p)
        rim=[a*cos(i*_TAU/n)+b*sin(i*_TAU/n) for i in range(n)]
        self.loft([[p+r*u for u in rim],[q+(r if r2 is None else r2)*u for u in rim]],key,n>8)

    def pin(self,p,axis,length,r,key,n=16):
        c,d=V(p),V(axis).normalized()*(.5*length)
        self.cyl(c-d,c+d,r,key,n)

    def pipe(self,points,r,key="dark",n=9,steps=3):
        pts=[V(p) for p in points]
        chain=[pts[0]]
        for a,b,c in zip(pts,pts[1:],pts[2:]):
            t=min((b-a).length*.4,(c-b).length*.4,max(3.5*r,.035))
            u=b+(a-b).normalized()*t
            v=b+(c-b).normalized()*t
            for i in range(steps+1):
                f=i/steps
                chain.append((1-f)**2*u+2*f*(1-f)*b+f*f*v)
        chain.append(pts[-1])
        rings=[]
        a=None
        for i,p in enumerate(chain):
            d=(chain[min(len(chain)-1,i+1)]-chain[max(0,i-1)]).normalized()
            if a is None:
                a,b=_basis(d)
            else:
                b=d.cross(a).normalized()
                a=b.cross(d)
            rings.append([p+r*(cos(_TAU*j/n)*a+sin(_TAU*j/n)*b) for j in range(n)])
        self.loft(rings,key)

    def flange(self,p,axis,r,length,key="ink",bolts=6):
        c,d=V(p),V(axis).normalized()
        a,b=_basis(d)
        self.pin(c,d,length,r,key,24)
        face=c+d*length*.5
        self.cyl(face,face+d*.009,r*.59,"steel",20)
        for i in range(bolts):
            t=_TAU*i/bolts
            w=face+.798*r*(a*cos(t)+b*sin(t))
            self.cyl(w,w+d*.007,r*.083,"rod",6)

    def emit(self,parent,name,materials):
        mesh=bpy.data.meshes.new("PV10_"+name)
        mesh.from_pydata(self.verts,[],self.faces)
        for key in self.mats:
            mesh.materials.append(materials[key])
        mesh.polygons.foreach_set('material_index',array('i',self.indices))
        mesh.polygons.foreach_set('use_smooth',array('b',self.smooth))
        mesh.uv_layers.new(name="UVMap",do_init=False).data.foreach_set("uv",self.uv)
        mesh.update()
        return _link(parent,bpy.data.objects.new(mesh.name,mesh))


def _cap(b,x,y,z,r):
    b.pin((x,y,z),_Z,.021,r*1.075,"tank",32)
    b.pin((x,y,z+.021),_Z,.03,r,"ink",32)
    b.pin((x,y,z+.038),_Z,.005,r*.86,"dark",32)
    for i in range(18):
        a=_TAU*i/18
        b.pin((x+r*cos(a),y+r*sin(a),z+.021),_Z,.025,.0055,"ink",6)
    b.box((x,y,z+.046),(r*1.38,.025,.015),"ink",.003,1)


def _wrap(b,center,normal,w,h=.104):
    """Bent steel strap, swept tangent to the HDPE shoulder."""
    axis=normal.cross(_Z)
    rings=[]
    for i in range(9):
        t=.5*pi*i/8
        d=cos(t)*normal+sin(t)*_Z
        rings.append([V(center)+d*(h+.004+v*.006)+axis*(u*w*.5)
                      for u,v in ((-1,-1),(1,-1),(1,1),(-1,1))])
    b.loft(rings,"ink",False)


def _seam(b,center,w,length,h):
    rim=[]
    for k,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1))):
        for i in range(10):
            a=(k+i/9)*pi/2
            rim.append(V(center)+V(((w*.5-.106)*sx+.106*cos(a),
                                    (length*.5-.106)*sy+.106*sin(a),0)))
    b.loft([[p+_Z*z for p in rim] for z in (-h*.5,h*.5)],"tank")


def _band(b,x,y,z,w,h,thick=.045):
    # Wrapped retaining straps on moulded corners
    z1=z+h
    for side in (-1,1):
        b.box((x+side*(w*.5+.004),y,z+.5*h-.051),(.011,thick,h-.102),"ink",.002,1)
        _wrap(b,(x+side*(w*.5-.104),y,z1-.104),side*_X,thick)
        b.box((x+side*(w*.5+.009),y,z+.19),(.017,thick+.013,.104),"steel",.003,1)
        b.pin((x+side*(w*.5+.022),y,z+.2),_X,.012,.012,"rod",6)
    b.box((x,y,z1+.004),(w-.206,thick,.011),"ink",.002,1)


def _nose(root,materials):
    b=_Batch()
    for s in (-1,1):
        x=.437*s
        b.box((x,3.101,.841),(.157,.061,.53),"ink",.014)
        b.box((x,3.483,.591),(.119,.887,.111),"ink",.012)
        b.beam((x,3.128,1.038),(.207*s,3.135,.602),.062,.068,"steel",.007,_Y)
        b.box((.306*s,3.134,.611),(.329,.083,.083),"ink",.006)
        b.box((x,3.135,.862),(.089,.055,.494),"alloy",.01)
        for z in (.702,.988):
            b.pin((x,3.14,z),_X,.188,.039,"ink")
            b.pin((x,3.14,z),_X,.196,.022,"rod",8)
        b.beam((x,3.622,.586),(.665*s,3.899,.587),.05,.052,"ink",.004,_Z)
    b.box((0,3.927,.605),(1.505,.084,.131),"ink",.018,3)
    b.box((0,3.925,.654),(1.448,.09,.016),"alloy",.005,2)
    b.box((0,3.544,.645),(1.43,.736,.024),"alloy",.01,2)
    b.box((0,3.545,1.025),(1.38,.71,.736),"tank",.103,9)
    _seam(b,(0,3.545,1.043),1.389,.719,.013)
    _cap(b,-.27,3.512,1.391,.119)
    for s in (-1,1):
        x=s*.485
        for sy in (-1,1):
            b.box((x,3.545+sy*.359,.971),(.057,.013,.641),"ink",.003)
            _wrap(b,(x,3.545+sy*.252,1.290),sy*_Y,.057,.103)
        b.box((x,3.545,1.397),(.057,.507,.013),"ink",.003)
        b.box((x,3.915,.85),(.074,.019,.165),"steel",.006)
        for z in (.80,.90):
            b.pin((x,3.928,z),_Y,.017,.013,"rod",6)
        b.box((s*.593,3.916,.801),(.204,.042,.257),"ink",.008)
        b.box((s*.593,3.939,.804),(.184,.008,.233),"white",.002)
        for z in (.756,.853):
            b.beam((s*.515,3.946,z-.026),(s*.671,3.946,z+.026),
                   .006,.05,"red",0,_Y)
        b.box((s*.705,3.813,.786),(.036,.12,.13),"ink",.01)
        b.box((s*.724,3.813,.796),(.012,.085,.043),"amber",.005)
        b.pin((s*.705,3.972,.60),_Y,.02,.018,"rod",6)
        for i in range(3):
            b.box((s*(.121+.113*i),3.893,1.198),(.073,.033,.185),"tank",.015,4)
    b.box((0,3.91,.991),(.80,.015,.023),"teal",.006)
    b.pin((0,3.891,1.141),_Z,.364,.032,"ink")
    b.pin((0,3.923,1.141),_Z,.321,.013,"screen")
    for i in range(7):
        b.box((-.042,3.905,1.012+i*.041),(.048 if i%3==0 else .026,.011,.005),"steel")
    # Keep valve and feed bend below the inboard projector's sightline.
    b.flange((.683,3.51,.759),_X,.081,.034)
    b.pin((.726,3.51,.759),_X,.064,.039,"brass",8)
    b.pipe([(.752,3.51,.759),(.757,3.42,.759),(.729,3.21,.722),(.642,3.063,.735)],.027)
    b.pin((.717,3.51,.819),_Z,.063,.014,"brass",10)
    b.box((.717,3.469,.856),(.025,.13,.013),"red",.005)
    obj=b.emit(root,"Nose_650L",materials)
    obj["capacity_L"]=650


def _rear(root,materials):
    b=_Batch()
    for x in (-1.024,-.371):
        b.box((x,-1.315,1.477),(.098,3.415,.094),"ink",.008)
    for y in (.323,-.97,-2.273,-2.952):
        b.box((-.69,y,1.472),(.768,.073,.067),"steel",.006)
    b.box((-.69,-1.315,1.528),(.792,3.416,.026),"alloy",.006)
    for j,y in enumerate((-.312,-1.626)):
        c=-.689
        b.box((c,y,2.050),(.72,1.222,1.018),"tank",.104,9)
        _seam(b,(c,y,2.065),.733,1.229,.015)
        for dy in (-.388,.388):
            _band(b,c,y+dy,1.541,.72,1.018)
        for k in (-1,0,1):
            t=y+.206*k
            for z in (1.839,2.289):
                b.box((-1.043,t,z),(.049,.129,.289),"tank",.024,4)
            b.box((c,t,2.552),(.426,.125,.049),"tank",.024,4)
        _cap(b,-.797,y,2.579,.126)
        b.pin((-.473,y+.259,2.567),_Z,.048,.044,"ink",20)
        b.box((-1.060,y,2.065),(.037,.717,.016),"teal",.004)
        b.box((-1.064,y-.299,2.102),(.026,.05,.662),"ink",.009)
        b.pin((-1.078,y-.299,2.102),_Z,.609,.011,"screen",12)
        for k in range(11):
            b.box((-1.086,y-.26,1.837+.053*k),(.005,.04 if k%5==0 else .022,.005),"alloy")
        for k in (-1,1):
            b.pin((-1.07,y-.299,2.102+k*.316),_Z,.036,.022,"steel",8)
        b.flange((-1.047,y+.219,1.675),-_X,.056,.025,"steel",4)
        b.pipe([(-1.057,y+.219,1.675),(-1.079,y+.219,1.675),(-1.078,y+.219,1.557)],.017,"ink")
        b.pipe([(-.479,y-.48,2.55),(-.48,y-.48,2.609),(-.477,y-.763,2.61),
                (-.479,y-.77,2.467 if j==0 else 1.925)],.017,"dark")
    b.pin((-1.075,-1.281,1.559),_Y,2.52,.02,"dark",12)
    for y in (-2.488,-1.9,-1.03,-.133):
        b.pin((-1.075,y,1.559),_Y,.032,.024,"alloy",10)
    obj=b.emit(root,"Rear_Pair_800L",materials)
    obj["capacity_L"]=1600

    # Exposed service face, inlet strainer, two pressure stages and hose drum.
    b=_Batch()
    for x in (-1.008,-.363):
        b.box((x,-2.631,1.584),(.063,.683,.082),"ink",.008)
    b.box((-.676,-2.65,1.625),(.653,.635,.026),"steel",.007)
    for x in (-.936,-.572):
        b.box((x,-2.652,1.927),(.036,.087,.597),"ink",.008)
        b.beam((x,-2.926,1.633),(x,-2.652,2.107),.039,.042,"alloy",.005,_X)
        b.pin((x,-2.65,2.167),_X,.046,.256,"ink",48)
        b.pin((x,-2.65,2.167),_X,.049,.236,"red",44)
        b.pin((x,-2.65,2.167),_X,.052,.199,"ink",36)
        b.flange((x,-2.65,2.167),_X if x>-.7 else -_X,.091,.079,"alloy")
    b.pin((-.756,-2.65,2.167),_X,.482,.128,"ink",36)
    for i in range(10):
        x=-.896+i*.0319
        # Closed hose turns, with a hidden splice behind the guide.
        pts=[(x,-2.65+.192*cos(i*_TAU/34),2.167+.192*sin(i*_TAU/34)) for i in range(35)]
        b.pipe(pts,.017,"hose",8,1)
    b.pipe([(-.612,-2.629,2.359),(-.621,-2.854,2.368),(-.735,-2.967,2.233),
            (-.739,-2.951,1.953),(-.89,-2.898,1.899)],.015,"hose")
    b.pin((-.746,-2.932,2.017),_X,.429,.019,"steel")
    for x in (-.92,-.58):
        b.beam((x,-2.93,2.019),(x,-2.66,1.942),.025,.03,"ink",.002,_X)
    b.pin((-.725,-2.658,1.768),_Y,.422,.114,"ink",24)
    for i in range(12):
        a=i*_TAU/12
        b.pin((-.725+.111*cos(a),-2.637,1.768+.111*sin(a)),_Y,.295,.01,"alloy",8)
    b.flange((-.724,-2.883,1.768),-_Y,.13,.083,"steel",8)
    for x in (-.972,-.435):
        b.pin((x,-2.68,1.797),_Z,.318,.077,"screen",20)
        for z in (1.665,1.936):
            b.pin((x,-2.68,z),_Z,.052,.082,"steel",18)
        b.pin((x,-2.68,1.989),_Z,.056,.053,"brass",8)
        b.pipe([(x,-2.678,1.977),(x,-2.388,1.97),(x,-2.37,1.706),(x,-2.206,1.709)],.025)
        b.pin((x,-2.831,1.776),_Y,.23,.032,"brass",8)
        b.pin((x,-2.925,1.807),_Z,.063,.016,"brass",8)
        b.box((x,-2.924,1.842),(.134,.028,.016),"red",.005,1)
    b.pin((-.698,-2.917,1.712),_X,.631,.028,"brass",12)
    b.pipe([(-1.081,-2.51,1.561),(-1.073,-2.706,1.566),(-.972,-2.69,1.669)],.018)
    b.box((-.389,-2.647,2.065),(.136,.482,.378),"ink",.022)
    b.box((-.389,-2.898,2.06),(.117,.026,.309),"alloy",.009)
    for i,z in enumerate((2.15,2.036)):
        x=-.389
        b.pin((x,-2.926,z),_Y,.033,.049,"steel",24)
        b.pin((x,-2.944,z),_Y,.006,.042,"white",24)
        for k in range(11):
            a=rad(-46+k*26)
            b.pin((x+.033*cos(a),-2.948,z+.033*sin(a)),_Y,.003,.0024,"ink",6)
        a=rad(52+69*i)
        b.beam((x,-2.951,z),(x+.031*cos(a),-2.951,z+.031*sin(a)),.004,.004,"red",0)
        b.pin((x,-2.952,z),_Y,.008,.006,"ink",10)
    for i in (-1,0,1):
        b.pin((-.389+.034*i,-2.923,1.948),_Y,.034,.012,
              ("ink","teal","red")[i+1],10)
    b.emit(root,"Pump_Filter_Service",materials)


_L=2.61
_H=rad(8.5)
_LIFT=.325
_SETBACK=.153  # horizontal offset from kingpin to upper pitch pin
_DROP=.922
# Size the folding upper arm from the travel cradle, rather than snapping
# a displaced head back to a guessed wrist location.
_STOW=V((.538,-1.315,2.26))
_GAP=_STOW+_Z*_DROP - V((-.15,-1.55+_L*cos(_H),2.975+_L*sin(_H)+_LIFT))
_PLAN=m.hypot(_GAP.x,_GAP.y)-_SETBACK
_B=m.hypot(_PLAN,_GAP.z)
_A2=m.atan2(_GAP.x,_GAP.y)
_H2=m.atan2(_GAP.z,_PLAN)


def _joint(b,y,z,r,width,key="ink"):
    b.pin((0,y,z),_X,width,r,key,24)
    for s in (-1,1):
        b.pin((s*(width/2+.004),y,z),_X,.012,r*.78,"steel",18)
        b.pin((s*(width/2+.014),y,z),_X,.013,r*.39,"rod",8)


def _seat(root,slide,slew,materials):
    b=_Batch()
    for y in (-1.765,-1.335):
        b.box((.248,y,1.484),(1.097,.091,.108),"ink",.009)
        b.box((.253,y,1.544),(1.072,.064,.025),"rod",.003)
        for x in (-.276,.768):
            b.box((x,y,1.559),(.038,.087,.049),"alloy",.006)
            b.pin((x,y,1.586),_Z,.018,.013,"steel",6)
    b.pin((.237,-1.55,1.506),_X,1.032,.036,"steel")
    for i in range(14):
        b.box((-.194+i*.067,-1.625,1.49),(.034,.075,.06),"dark",.004,1)
    for y in (-2.694,.072):
        b.box((.512,y,1.484),(1.127,.14,.108),"ink",.008)
        for s in (-1,1):
            x=.538+s*.255
            b.box((x,y,1.655),(.073,.102,.252),"alloy",.008)
            b.beam((x-.048*s,y,1.783),(x+.048*s,y,1.839),.127,.032,"dark",.005,_Y)
            b.beam((x-.105*s,y,1.533),(x,y,1.703),.055,.038,"ink",.003,_Y)
            b.pin((x+.047*s,y,1.539),_Z,.022,.014,"rod",6)
    b.emit(root,"Traverse_600_Rests",materials)
    # Slide local origin lies on the vertical slew axis at the elevation pin.
    b=_Batch()
    b.box((0,0,-1.374),(.236,.564,.084),"ink",.009)
    for s in (-1,1):
        b.box((0,s*.215,-1.395),(.269,.106,.05),"steel",.005)
        for t in (-1,1):
            b.pin((.093*t,.215*s,-1.327),_Z,.024,.015,"rod",6)
        b.beam((0,s*.216,-1.333),(0,s*.119,-1.028),.123,.041,"alloy",.005,_X)
    b.box((0,0,-.812),(.19,.253,1.12),"ink",.023,4)
    for s in (-1,1):
        b.box((0,.126*s,-.84),(.131,.017,.829),"white",.006)
        b.box((.09*s,0,-.76),(.015,.168,.446),"steel",.006)
    for z,r,h,k in ((-.298,.123,.1,"ink"),(-.24,.13,.03,"alloy"),
                    (-.216,.108,.035,"dark")):
        b.pin((0,0,z),_Z,h,r,k,32)
    for i in (-1,1):
        x=i*.045
        b.pipe([(x,-.097,-.289),(x,-.183,-.314),(x,-.204,-.413),
                (x,-.171,-.645),(x,-.171,-1.133),(x,-.219,-1.329)],.015)
        for z in (-.677,-1.078):
            b.pin((x,-.171,z),_Z,.047,.019,"brass",8)
    b.box((0,-.149,-.856),(.136,.079,.026),"steel",.004)
    b.emit(slide,"Hydraulic_Mast",materials)
    b=_Batch()
    b.pin((0,0,-.183),_Z,.055,.131,"ink",32)
    for i in range(10):
        a=i*_TAU/10
        b.pin((.114*cos(a),.114*sin(a),-.149),_Z,.017,.011,"rod",6)
    for s in (-1,1):
        b.box((.094*s,0,-.077),(.031,.166,.174),"alloy",.012)
        b.beam((.065*s,.038,-.159),(.065*s,.23,-.39),.032,.068,"ink",.005,_X)
    _joint(b,0,0,.089,.214)
    _joint(b,.23,-.39,.049,.159)
    b.emit(slew,"Slew_Fork",materials)


def _strut(anchor,tip,p,q,label,materials):
    sleeve=_pivot(anchor,label+"_Barrel",p,"aim Z")
    rod=_pivot(tip,label+"_Piston",q,"aim Z")
    b=_Batch()
    for z,length,r,k in ((.376,.606,.049,"ink"),(.088,.052,.054,"alloy"),
                         (.66,.055,.055,"alloy"),(.695,.017,.039,"dark"),
                         (.04,.078,.026,"steel")):
        b.pin((0,0,z),_Z,length,r,k)
    b.pin((0,0,0),_X,.082,.046,"steel",20)
    b.pin((0,.055,.368),_Z,.516,.008,"steel",8)
    for z in (.113,.628):
        b.pin((0,.05,z),_Y,.034,.013,"brass",8)
    b.emit(sleeve,label+"_Cylinder",materials)
    b=_Batch()
    b.pin((0,0,.29),_Z,.57,.026,"rod",20)
    b.pin((0,0,.058),_Z,.05,.031,"steel")
    b.pin((0,0,0),_X,.075,.041,"alloy",20)
    b.emit(rod,label+"_Ram",materials)
    return sleeve,rod


def _galleries(b,length,width,z):
    # Rigid supply runs and short flexible returns terminate at swivel
    # unions on the pivot axes. Each run follows its own moving link.
    for k in range(2):
        x=width+.023
        h=z+.039*k
        b.pipe([(width,.199,z+.014),(x+.013,.238,h),(x,.378,h),
                (x,length-.355,h),(x+.014,length-.234,h),(width,length-.157,z+.014)],
               .012,"dark",9)
        for y in (.385,length-.372):
            b.pin((x,y,h),_Y,.045,.015,"brass",8)
    for t in (.25,.53,.78):
        b.box((width+.013,t*length,z+.02),(.044,.027,.084),"steel",.004,1)



def _swivel_hoses(b,origin,side,route,port,wide=.19):
    """Clamped hose bundle from a swivel on X into a hard-line block.

    Moving bends stay on the link side of the rotary unions. The connection
    is coaxial even when the two adjacent links have different angles.
    """
    def point(x,y,z):
        return (side*x,origin+y,z)
    b.pin(point(.145,0,0),_X,.076,.039,"alloy",18)
    b.pin(point(.174,0,0),_X,.024,.034,"brass",8)
    b.pin(point(.158,0,0),_X,.012,.041,"ink")
    y,z=port
    b.box(point(.089,y,z),(.07,.092,.093),"ink",.007)
    for k in (-1,1):
        end=point(.107,y,z+k*.019)
        path=[point(.157,0,k*.015)]
        for i,(dy,dz) in enumerate(route):
            x=wide+.023+k*.017 if i<len(route)-2 else .142+k*.017
            path.append(point(x,dy,dz+k*.019))
        path.append(end)
        b.pipe(path,.013 if k<0 else .012,"dark",10,5)
        a,c=V(path[-2]),V(end)
        v=(a-c).normalized()
        b.cyl(c,c+.029*v,.017,"brass",8)
        b.cyl(c+.029*v,c+.054*v,.016,"steel",10)


def _arms(r,materials):
    b=_Batch()
    b.box((0,_L/2,0),(.144,_L-.064,.187),"white",.021,3)
    for s in (-1,1):
        x=.073*s
        b.box((x,1.42,.011),(.009,1.687,.114),"alloy",.004,1)
        b.box((x*1.08,1.42,.027),(.006,1.59,.017),"teal",.002,1)
        b.box((.054*s,1.12,-.103),(.025,.133,.135),"ink",.009)
        b.beam((x,.199,-.055),(x,.344,.052),.015,.131,"ink",.003,_X)
    _joint(b,1.12,-.145,.042,.135,"alloy")
    _galleries(b,_L,.075,-.034)
    _swivel_hoses(b,0,-1,[(-.115,.05),(-.19,.169),(-.1,.236),(.094,.25),
                           (.296,.14),(.51,.117)],(.571,.018),.157)
    _swivel_hoses(b,_L,-1,[(.126,.025),(.186,.096),(.122,.159),
                             (-.115,.163),(-.268,.104),(-.453,.098)],(-.517,.023),.154)
    b.emit(r["elev"],"Lower_Box_Galleries",materials)
    b=_Batch()
    _joint(b,0,0,.088,.225)
    for s in (-1,1):
        b.box((.096*s,0,.067),(.028,.166,.149),"steel",.012)
    for z,diam,h,k in ((.125,.117,.056,"ink"),(.164,.108,.023,"steel"),
                       (.19,.112,.037,"dark")):
        b.pin((0,0,z),_Z,h,diam,k,24)
    b.emit(r["level"],"Elbow_Lower_Kingpin",materials)
    b=_Batch()
    b.pin((0,0,-.107),_Z,.046,.121,"ink",24)
    _joint(b,_SETBACK,0,.09,.246,"alloy")
    b.box((0,-.022,-.035),(.193,.122,.15),"ink",.012)
    for s in (-1,1):
        b.box((.105*s,.069,-.028),(.028,.237,.127),"ink",.008)
        b.beam((.057*s,_SETBACK-.026,.033),(.057*s,_SETBACK+.08,.21),.027,.071,"ink",.005,_X)
    _joint(b,_SETBACK+.08,.21,.047,.15)
    b.emit(r["elbow"],"Elbow_High_Yoke",materials)
    b=_Batch()
    b.box((0,1.004,0),(.156,1.907,.177),"white",.017,3)
    for y in (.165,1.855,1.952):
        b.box((0,y,0),(.174,.058,.189),"ink",.006)
    for s in (-1,1):
        b.box((.079*s,.978,-.016),(.008,1.422,.061),"ink",.003)
        b.box((.084*s,.951,-.036),(.005,1.322,.012),"teal",.002,1)
        b.box((.052*s,1.08,.095),(.024,.132,.113),"ink",.007)
    _joint(b,1.08,.13,.039,.138,"steel")
    _galleries(b,1.935,.082,.019)
    _swivel_hoses(b,0,-1,[(-.167,.021),(-.251,.128),(-.178,.182),
                            (-.034,.201),(.249,.179),(.429,.098)],(.538,.009))
    for i in range(2):
        x=-.108
        z=-.015+.036*i
        b.pin((x,1.179,z),_Y,1.224,.013,"dark",10)
        b.pin((x,1.754,z),_Y,.055,.017,"brass",8)
    b.box((-.098,1.8,0),(.061,.072,.091),"alloy",.008)
    for y in (.865,1.247,1.616):
        b.box((-.101,y,.004),(.057,.026,.076),"steel",.004,1)
    b.box((0,1.984,0),(.151,.022,.167),"dark",.008)
    b.emit(r["reach"],"Upper_Shell",materials)
    b=_Batch()
    b.box((0,-.761,0),(.122,1.464,.133),"alloy",.013)
    for s in (-1,1):
        b.box((.061*s,-.751,.021),(.004,1.386,.013),"rod",.001,1)
    b.box((0,-.152,0),(.141,.051,.154),"ink",.009)
    b.box((-.069,-.292,0),(.052,.14,.103),"steel",.007)
    _swivel_hoses(b,0,-1,[(.119,.113),(.067,.226),(-.081,.281),
                            (-.241,.269),(-.296,.181),(-.313,.097)],(-.294,.013),.14)
    b.emit(r["extension"],"Extension_750",materials)
    b=_Batch()
    _joint(b,0,0,.081,.199)
    for s in (-1,1):
        b.box((.081*s,0,-.042),(.029,.145,.126),"alloy",.009)
    b.pin((0,0,-.091),_Z,.045,.111,"ink",26)
    b.emit(r["wrist"],"Wrist_Rotator",materials)
    b=_Batch()
    b.pin((0,0,-.006),_Z,.039,.099,"steel",24)
    _joint(b,0,-.05,.054,.18)
    b.emit(r["yaw"],"Wrist_Swivel_230",materials)
    b=_Batch()
    b.box((0,0,-.039),(.151,.135,.081),"ink",.009)
    b.box((0,0,-.089),(.247,.246,.038),"white",.01)
    for s in (-1,1):
        b.pin((s*.096,0,-.113),_Y,.275,.021,"steel",12)
        b.pin((s*.056,-.11,-.065),_Y,.09,.023,"brass",10)
    b.emit(r["tilt"],"Quick_Locking_Jaws",materials)
    r["cyl"]=[_strut(r["slew"],r["elev"],(0,.23,-.39),(0,1.12,-.145),"Lift",materials),
              _strut(r["elbow"],r["reach"],(0,_SETBACK+.08,.21),(0,1.08,.13),"Crowd",materials)]


def _brush(r,materials):
    b=_Batch()
    # The centre truss sits above the bristle envelope. The outboard yokes,
    # wet lines and distance sensors remain fixed to the detachable cassette.
    b.box((0,0,.576),(.154,3.32,.091),"ink",.012)
    b.box((0,0,.629),(.26,.342,.031),"alloy",.006)
    for s in (-1,1):
        b.box((.077*s,0,.579),(.009,3.088,.019),"teal",.003,1)
        b.box((.103*s,0,.643),(.026,.237,.025),"ink",.005)
        for t in (-1,1):
            b.pin((.107*s,t*.146,.647),_Z,.019,.012,"rod",6)
        y=s*1.642
        b.box((0,y,.278),(.126,.051,.625),"ink",.012)
        b.box((0,y,.58),(.422,.054,.081),"ink",.01)
        b.flange((0,y,0),s*_Y,.122,.071,"alloy",8)
        b.pin((0,s*1.686,0),_Y,.032,.062,"ink",20)
        b.pin((0,s*1.702,0),_Y,.009,.037,"steel",12)
        b.pin((0,s*1.618,0),_Y,.032,.077,"dark")
        for t in (-1,1):
            b.beam((t*.043,y,.108),(t*.191,y,.562),.04,.044,"steel",.004,_Y)
            b.beam((t*.188,y,.582),(t*.526,y,.21),.034,.04,"ink",.005,_Y)
            b.box((t*.521,y,.21),(.067,.074,.074),"alloy",.007)
            b.box((t*.34,y,.345),(.087,.083,.115),"ink",.011)
            b.pin((t*.34,y,.279),_Z,.032,.032,"steel")
            b.pin((t*.34,y,.26),_Z,.011,.022,"screen")
        b.box((0,y+s*.03,.36),(.071,.012,.112),"alloy",.004)
        for z in (.326,.394):
            b.pin((0,y+s*.042,z),_Y,.012,.013,"rod",6)
    # Parallel feed rails. Outer fan nozzles discharge just clear of the pile.
    for j,(x,z) in enumerate(((-.528,.21),(.528,.21),(.177,.54))):
        b.pin((x,0,z),_Y,3.304,.017,"brass",16)
        side=1 if x>0 else -1
        direction=V((.055*side,0,-1)).normalized() if j<2 else V((.98,0,-.15)).normalized()
        for i in range(13):
            y=-1.481+i*.247
            p=V((x,y,z))
            b.pin(p,_Y,.039,.023,"ink",10)
            b.cyl(p+direction*.011,p+direction*.039,.012,"steel",8)
            b.cyl(p+direction*.039,p+direction*.055,.016,"red",8,.011)
            b.cyl(p+direction*.055,p+direction*.058,.007,"dark",6)
        for y in (-1.601,1.601):
            b.pin((x,y,z),_Y,.046,.024,"steel",8)
        if j<2:
            for y in (-1.186,-.422,.422,1.186):
                b.pipe([(.063*side,y,.578),(.307*side,y,.559),(.476*side,y,.373),
                        (x,y,z)],.012,"ink",8)
        else:
            b.pipe([(.069,0,.582),(.177,0,.582),(.177,0,.54)],.015,"steel")
    for s in (-1,1):
        b.pipe([(s*.056,-.123,.706),(.156*s,-.258,.696),
                (.143*s,-.45,.612),(.141*s,-1.51,.617),(.192*s,-1.644,.598),
                (.527*s,-1.644,.21)],.014)
        for y in (-.61,-1.26):
            b.box((s*.102,y,.613),(.119,.027,.034),"steel",.004,1)
    b.pipe([(-.127,1.377,.578),(-.159,1.636,.574),(-.157,1.643,.151),
            (-.108,1.644,.039)],.015)
    obj=b.emit(r["head"],"Spray_39_Head_Frame",materials)
    obj["roller_length_m"]=3.2
    obj["diameter_m"]=1.
    b=_Batch()
    b.pin((0,0,0),_Y,3.237,.051,"rod",24)
    b.pin((0,0,0),_Y,3.193,.16,"ink",32)
    b.pin((0,0,0),_Y,3.17,.434,"felt",64)
    for s in (-1,1):
        b.flange((0,s*1.59,0),s*_Y,.161,.018,"steel",8)
        b.pin((0,s*1.589,0),_Y,.012,.284,"ocean",48)
    # Flat tufts splay from a dark backing. Two interlaced helices, with
    # deliberate gaps between courses; no shells outside the 1 m envelope.
    import random
    rng=random.Random(7003200)
    nt,ny=94,137
    da,dy=_TAU/nt,3.2/ny
    for k in range(ny):
        y=-1.6+(k+.5)*dy
        for i in range(nt):
            phase=(i+.407*k+.159*sin(k*.34)+rng.uniform(-.106,.106))*da
            a=V((sin(phase),0,cos(phase)))
            t=V((cos(phase),0,-sin(phase)))
            color=("ocean","blue","blue","ocean")[(i//2)%4]
            edge=rng.choice(("ocean","blue","sky2","blue","sky"))
            height=.5 if (3*i+k)%9==0 else rng.uniform(.484,.5)
            if i%12==0:
                height-=.025
                color="felt"
            drift=rng.uniform(.012,.031)
            sway=0 if k in (0,ny-1) else rng.uniform(-.23,.23)
            chord=rng.uniform(.143,.284)
            rings=[]
            for layer in (0,1):
                ring=[]
                for dx,dv in ((-1,-1),(1,-1),(1,1),(-1,1)):
                    w=dx*.444*da
                    length=.425
                    if layer:
                        w=dx*chord*da+drift/.5+dv*.003
                        length=height-(rng.uniform(.001,.008) if dx<0 else 0)
                    tip=0. if k in (0,ny-1) else dx*layer*.123
                    ring.append((cos(w)*a+sin(w)*t)*length+
                                _Y*(y+dy*(sway*layer+dv*.5+tip)))
                rings.append(ring)
            b.loft(rings,edge,False,(color,))
    b.emit(r["roll"],"Blue_Spiral_3200",materials)


def _ease(t,a,b):
    f=max(0.,min(1.,(t-a)/(b-a)))
    return f*f*(3-2*f)


def _ram(sleeve,rod):
    # Solve in the two link coordinate frames. Neither metal part is scaled.
    hinge=rod.parent
    rel=hinge.rotation_euler.to_matrix()
    d=hinge.location+rel @ rod.location-sleeve.location
    sleeve.rotation_euler.x=m.atan2(-d.y,d.z)
    rev=rel.transposed() @ -d
    rod.rotation_euler.x=m.atan2(-rev.y,rev.z)


def pose(u,spin):
    """Travel -> lift -> move clear of cab -> align -> work, reversible."""
    if _RIG is None:
        raise RuntimeError("Call wash.build(root) before wash.pose(u, spin)")
    r=_RIG
    u=max(0.,min(1.,float(u)))
    az=rad(90)*_ease(u,.31,.77)
    elev=_H+rad(27.5)*_ease(u,.22,.68)
    out=_A2+(rad(128)-_A2)*_ease(u,.2,.42)-rad(38)*_ease(u,.42,.84)
    reach=_H2*(1-_ease(u,0,.14))-rad(41)*_ease(u,.32,.98)
    heading=pi-rad(90)*_ease(u,.46,.78)
    r["slide"].location.x=-.15+.600*_ease(u,.09,.245)
    r["slew"].rotation_euler.z=-az
    r["elev"].rotation_euler.x=elev
    r["level"].rotation_euler.x=-elev
    r["elbow"].rotation_euler.z=az-out
    r["reach"].rotation_euler.x=reach
    r["extension"].location.y=_B+.750*_ease(u,.58,.98)
    r["wrist"].rotation_euler.x=-reach
    r["yaw"].rotation_euler.z=out-heading
    r["tilt"].rotation_euler.x=rad(23)*_ease(u,.68,.97)
    r["roll"].rotation_euler.y=float(spin)
    for pair in r["cyl"]:
        _ram(*pair)


def build(root):
    """Create one rig under a unit vehicle root without touching existing data."""
    global _RIG
    materials=_materials()
    base=_pivot(root,"Wash")
    _nose(base,materials)
    _rear(base,materials)
    r={}
    r["slide"]=_pivot(base,"Slide",(-.15,-1.55,2.975),"+X 0.600 m")
    r["slew"]=_pivot(r["slide"],"Slew",axis="Z")
    r["elev"]=_pivot(r["slew"],"Elevation",axis="X")
    r["level"]=_pivot(r["elev"],"Leveller",(0,_L,0),"X")
    r["elbow"]=_pivot(r["level"],"Knuckle",(0,0,_LIFT),"Z")
    r["reach"]=_pivot(r["elbow"],"Upper_Pitch",(0,_SETBACK,0),"X")
    r["extension"]=_pivot(r["reach"],"Telescope",(0,_B,0),"+Y 0.750 m")
    r["wrist"]=_pivot(r["extension"],"Wrist",axis="X")
    r["yaw"]=_pivot(r["wrist"],"Wrist_Yaw",(0,0,-.126),"Z")
    r["tilt"]=_pivot(r["yaw"],"Tilt",(0,0,-.05),"X")
    r["head"]=_pivot(r["tilt"],"Coupler_Release",(0,0,-(_DROP-.176)))
    r["roll"]=_pivot(r["head"],"Brush_Roll",axis="Y")
    _seat(base,r["slide"],r["slew"],materials)
    _arms(r,materials)
    _brush(r,materials)
    _RIG=r
    pose(0.,0.)
    return base
