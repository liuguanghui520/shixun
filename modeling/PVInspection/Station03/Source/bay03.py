"""S03 air-insulated outdoor switchyard. Visual asset only.

All dimensions in the shop routines are mm. +Y is the outgoing side.
Separate shells for fabrication details, batched by finish on output.
"""
from array import array
from math import sin, cos, pi, radians
from functools import lru_cache
import bpy
from mathutils import Vector

X,Y,Z = Vector((1,0,0)),Vector((0,1,0)),Vector((0,0,1))
SIDE = (-1,1)
PHASE = (-2140,0,2140)
BUS,IS1,CT,CB,IS2,LA,PORTAL = -9920,-6510,-2690,930,4570,7470,9820
M = 'aluminium'
G = 'zinc'
S = 'steel'
P = 'porcelain'


@lru_cache(None)
def _circle(n):
    return tuple((cos(2*pi*i/n),sin(2*pi*i/n)) for i in range(n))


def _axes(w):
    v = w.cross(X if abs(w.x)<.92 else Y).normalized()
    return v.cross(w),v,w


class _Stock:
    def __init__(self):
        self.v=[]
        self.f=[]
        self.smooth=array('b')
        self.uv=array('f')

    def add(self,idx,uv,soft=False):
        self.f.append(idx)
        self.smooth.append(soft)
        self.uv.extend(uv)

    def loft(self,rows,outline,soft=False):
        # A strip of cross-sections. Metric U runs around the perimeter;
        # V follows the meridian, including the undersides of the sheds.
        n=len(outline)
        base=len(self.v)
        for row in rows:
            self.v.extend(row)
        # Split caps here so Blender can compute tangent space directly.
        if n<=4:
            caps=(tuple(range(n)),)
        elif n==6:
            # Also splits the re-entrant corner of L-section members.
            caps=((0,1,2,3),(3,4,5,0))
        elif n==8:
            caps=((0,1,2,3),(3,4,7,0),(4,5,6,7))
        else:
            caps=[(0,i,i+1) for i in range(1,n-1)]
        for end in (0,len(rows)-1):
            for cap in caps:
                order=cap if end else cap[::-1]
                self.add(tuple(base+end*n+i for i in order),
                         [q*.001 for i in order for q in outline[i]])
        u=[0.]
        for i in range(n):
            u.append(u[-1]+(rows[0][(i+1)%n]-rows[0][i]).length*.001)
        v=0.
        for low,high in zip(rows,rows[1:]):
            t=v+(high[0]-low[0]).length*.001
            for i in range(n):
                a,b=base+i,base+(i+1)%n
                self.add((a,b,b+n,a+n),(u[i],v,u[i+1],v,u[i+1],t,u[i],t),soft)
            base+=n
            v=t

    def link(self,root,key,mat):
        name='Bay03_'+key
        mesh=bpy.data.meshes.new(name)
        mesh.from_pydata([v*.001 for v in self.v],[],self.f)
        mesh.materials.append(mat(key))
        mesh.polygons.foreach_set('use_smooth',self.smooth)
        mesh.uv_layers.new(name='UVMap').data.foreach_set('uv',self.uv)
        mesh.update()
        mesh.set_sharp_from_angle(angle=radians(48))
        obj=bpy.data.objects.new(name,mesh)
        obj.parent=root
        bpy.context.collection.objects.link(obj)
        return obj


class _Shop:
    def __init__(self,lod):
        self.data={}
        self.lod=lod
        self.fine=lod==0
        self.mid=lod==1
        self.far=lod==2

    def stock(self,key):
        if key not in self.data:
            self.data[key]=_Stock()
        return self.data[key]

    def box(self,key,c,size,r=0):
        a,b,d=(k*.5 for k in size)
        r=min(a*.6,b*.6,d*.6,r) if self.fine else 0
        p=Vector(c)
        if r:
            # Four clipped corners and sloping cap edges.
            def ring(shrink):
                u,v=a-shrink,b-shrink
                f=r-.58*shrink
                return ((u,v-f),(u-f,v),(-u+f,v),(-u,v-f),
                        (-u,-v+f),(-u+f,-v),(u-f,-v),(u,-v+f))
            shape=ring(r)
            cuts=((-d,shape),(-d+r,ring(0)),(d-r,ring(0)),(d,shape))
        else:
            shape=((a,b),(-a,b),(-a,-b),(a,-b))
            cuts=((-d,shape),(d,shape))
        rows=[[p+Vector((x,y,z)) for x,y in q] for z,q in cuts]
        self.stock(key).loft(rows,shape)

    def bar(self,key,a,b,width,depth=None,angle=False,turns=0):
        p,q=Vector(a),Vector(b)
        u,v,w=_axes((q-p).normalized())
        for _ in range(turns):
            u,v=v,-u
        d=depth or width
        if angle and self.fine:
            t=width*.144
            pts=[(-t,-t),(width-t,-t),(width-t,0),(0,0),(0,d-t),(-t,d-t)]
        elif self.far and angle:
            pts=[(-width*.62,-d*.4),(width*.62,-d*.4),(0,d*.75)]
        else:
            pts=[(x*width*.5,y*d*.5) for x,y in ((1,1),(-1,1),(-1,-1),(1,-1))]
        self.stock(key).loft([[k+u*x+v*y for x,y in pts] for k in (p,q)],pts)

    def lathe(self,key,x,y,profile,n=None):
        n=n or (20,8,5)[self.lod]
        ring=_circle(n)
        rows=[[Vector((x+a*r,y+b*r,z)) for a,b in ring] for z,r in profile]
        self.stock(key).loft(rows,[(a*profile[0][1],b*profile[0][1]) for a,b in ring],n>6)

    def drum(self,key,x,y,lo,hi,r,n=None,edge=0):
        if edge and self.fine:
            e=min(edge,(hi-lo)*.32)
            prof=((lo,r-e),(lo+e,r),(hi-e,r),(hi,r-e))
        else:
            prof=((lo,r),(hi,r))
        self.lathe(key,x,y,prof,n)

    def pipe(self,key,path,r,n=None):
        pts=[Vector(p) for p in path]
        tangents=[(b-a).normalized() for a,b in zip(pts,pts[1:])]
        n=n or (12,6,4)[self.lod]
        outline=[(a*r,b*r) for a,b in _circle(n)]
        rows=[]
        u=None
        for i,p in enumerate(pts):
            w=(tangents[max(i-1,0)]+tangents[min(i,len(pts)-2)]).normalized()
            if u is None:
                u,v,w=_axes(w)
            else:
                v=w.cross(u).normalized()
                u=v.cross(w)
            rows.append([p+u*a+v*b for a,b in outline])
        self.stock(key).loft(rows,outline,n>4)

    def stud(self,x,y,z,r=16):
        self.drum(S,x,y,z-1,z+1.05*r,r,6)
        self.drum(G,x,y,z+.96*r,z+1.46*r,r*.54,8)

    def flange(self,x,y,z,r,thick=30):
        self.drum(M,x,y,z-thick*.5,z+thick*.5,r,edge=3)
        if self.fine:
            for a,b in _circle(8):
                self.drum(S,x+a*r*.85,y+b*r*.85,z+thick*.5-1,z+thick*.5+13,11,6)

    def porcelain(self,x,y,lo,hi,r,num,key=P):
        # Rounded drip edge, underside return, throat and glazed shoulder.
        if self.far:
            self.lathe(key,x,y,((lo,r*.77),(lo+(hi-lo)*.26,r*1.04),
                                (lo+(hi-lo)*.72,r*.77),(hi,r*.95)))
            return
        count=num if self.fine else (num+1)//2
        root=.54*r
        prof=[(lo,root)]
        for i in range(count):
            k=(hi-lo)/count
            z=lo+k*i
            outer=r*(.86 if self.fine and i%2 and key==P else 1.)
            if self.fine:
                shape=((.28,root),(.235,outer*.82),(.16,outer*.94),(.20,outer),
                       (.32,outer),(.56,outer*.79),(.68,root*1.10),(.78,root))
            else:
                shape=((.24,root),(.22,outer),(.46,outer),(.6,root))
            prof.extend((z+k*dz,rr) for dz,rr in shape)
        prof.append((hi,root))
        self.lathe(key,x,y,prof,(20,9)[self.lod])

    def mount(self,x,y,top,wide=244):
        # Concrete strip and pedestals share a datum; ribs are welded
        # between the baseplates and the webs.
        if self.far:
            self.box(G,(x,y,(top+180)*.5),(wide,wide,top-180))
            return
        self.box('concrete',(x,y,310),(580,590,260),13)
        self.box(S,(x,y,459),(450,460,42),5)
        self.box(G,(x,y,top-21),(460,464,42),4)
        if self.mid:
            self.box(G,(x,y,(top+430)*.5),(wide,wide,top-490))
            return
        for side in SIDE:
            self.box(G,(x,y+side*(wide-18)*.5,(top+438)*.5),(wide,18,top-510),2)
            for k in SIDE:
                self.stud(x+k*183,y+side*185,480,24)
                self.bar(G,(x+k*72,y+side*190,482),(x+k*72,y+side*(wide*.5-5),668),24,16)
        self.box(G,(x,y,(top+438)*.5),(18,wide-30,top-510),3)
        self.box('copper',(x+wide*.5-23,y-wide*.5-4,1030),(23,11,1110))
        self.box('copper',(x+wide*.5-23,y-wide*.5-4,1579),(54,13,58),3)

    def cabinet(self,x,y,z,w,d,h):
        self.box('ivory',(x,y,z),(w,d,h),18)
        front=y-d*.5
        if self.far:
            return
        self.box(S,(x,y,z+h*.5+14),(w+86,d+90,38),7)
        self.box('rubber',(x,front-7,z),(w-38,19,h-46),8)
        self.box('ivory',(x,front-22,z),(w-54,24,h-62),7)
        self.box('glass',(x,front-40,z+h*.23),(w*.63,17,h*.22),6)
        self.box('slate',(x-w*.35,front-63,z-46),(32,71,193),6)
        if not self.fine:
            return
        for t in SIDE:
            self.box(S,(x+w*.44,front-31,z+t*h*.30),(31,33,103),4)
            self.drum(S,x+w*.44,front-46,z+t*h*.30-43,z+t*h*.30+43,19,12,3)
            for side in SIDE:
                self.box(S,(x+t*w*.5,y,z+side*h*.31),(12,d*.74,39),4)
        for i in range(6):
            self.box('grille',(x,front-39,z-h*.34+20*i),(w*.45,16,11),3)
        for i,col in enumerate(('green','yellow','red')):
            px=x+(i-1)*w*.17
            self.pipe('black',[(px,front-29,z+12),(px,front-61,z+12)],27)
            self.pipe(col,[(px,front-60,z+12),(px,front-70,z+12)],19)
        self.box(S,(x+w*.345,front-35,z-h*.30),(94,11,124),4)
        self.box('slate',(x+w*.345,front-41,z-h*.30),(77,4,86))
        for k in SIDE:
            self.pipe(G,[(x+w*.345,front-38,z-h*.30+k*52),
                         (x+w*.345,front-46,z-h*.30+k*52)],5,6)
        for side in SIDE:
            px=x+w*side*.15
            self.box('insulator',(px,front-49,z+h*.23),(w*.22,9,h*.105),3)
            for i in range(4):
                self.box('black',(px+w*(i-1.5)*.048,front-54,z+h*.255),(5,4,14))
            self.bar('red',(px,front-55,z+h*.19),(px+side*17,front-55,z+h*.24),6)

    def terminal(self,x,y,z,sign):
        if self.far:
            return
        self.box(M,(x,y+sign*205,z),(125,355,76),7)
        self.pipe(M,[(x,y+sign*296,z),(x,y+sign*452,z)],53)
        if self.fine:
            for delta in (312,377):
                self.box(G,(x,y+sign*delta,z),(211,42,104),6)
                for k in SIDE:
                    self.stud(x+k*82,y+sign*delta,z+52,13)

    def flex(self,a,b,sag,offset=0):
        n=(24,7,3)[self.lod]
        p,q=Vector(a),Vector(b)
        for k in (SIDE if self.fine else (0,)):
            path=[]
            for i in range(n+1):
                t=i/n
                w=4*t*(1-t)
                path.append(p.lerp(q,t)+Vector((offset*w+k*(15+24*w),0,-sag*w)))
            self.pipe(M,path,(16,32,43)[self.lod],(9,5,4)[self.lod])
            if self.fine:
                for idx in (n//3,2*n//3):
                    if k==1:
                        c=path[idx]
                        self.box(G,(c.x-36,c.y,c.z),(119,24,35),3)

    def isolator(self,y):
        self.box('concrete',(0,y,100),(5260,1270,200),18)
        for x in PHASE:
            self.mount(x,y,2250)
            if not self.fine:
                self.box(G,(x,y,2340),(316,2210,194))
            else:
                for sign in SIDE:
                    self.bar(G,(x,y,1740),(x,y+sign*797,2270),83,72)
                    self.box(G,(x,y,2340+sign*86),(350,2210,18),3)
                self.box(G,(x,y,2340),(20,2140,165))
            for s in SIDE:
                yi=y+s*850
                self.porcelain(x,yi,2590,4110,144,15)
                self.terminal(x,yi,4210,s)
                if self.far:
                    self.box(S,(x,yi,2508),(278,275,193))
                    continue
                self.box(S,(x,yi,2476),(316,320,90),9)
                self.drum(G,x,yi,2500,2610,102,edge=9)
                self.flange(x,yi,2590,145)
                self.flange(x,yi,4110,136)
                self.drum(M,x,yi,4116,4282,114,edge=13)
                self.pipe(M,[(x,yi,4210),(x,y+s*86,4210)],64)
                if self.fine:
                    self.box(G,(x,yi,2555),(376,66,31),5)
                    self.drum(S,x+156*s,yi,2520,2603,24,12)
                    self.box('copper',(x,yi,4290),(122,139,29),4)
                    self.stud(x,yi,4304,21)
                    self.pipe('copper',[(x+47,yi,4250),(x+61,yi-s*115,4328),
                                        (x+52,yi-s*214,4248)],13)
                    self.pipe(G,[(x,yi-s*577,4210),(x,yi-s*656,4210)],76)
            if self.far:
                self.box(M,(x,y,4184),(154,1830,170))
                continue
            self.box('copper',(x,y,4210),(106,299,92),8)
            self.box(S,(x,y+89,4210),(173,108,144),5)
            if self.fine:
                for side in SIDE:
                    for i in range(4):
                        self.box('copper',(x+side*66,y-26,4167+i*29),(32,178,19),4)
                self.pipe(G,[(x-156,y-850,2546),(x+156,y+850,2546)],16)
                self.pipe(S,[(x-156,y-850,2525),(x-156,y-850,2170)],19)
        self.cabinet(-2140,y-584,1475,636,406,906)
        if not self.far:
            self.box(G,(-2140,y-224,1450),(252,540,283))
            self.pipe(S,[(-2140,y-579,1880),(-2140,y-579,2310)],42)
            self.pipe(G,[(-2296,y-850,2187),(1984,y-850,2187)],21)
            if self.mid:
                for x in PHASE:
                    self.pipe(S,[(x-156,y-850,2180),(x-156,y-850,2470)],25)
            if self.fine:
                self.pipe('rubber',[(-2140,y-570,1066),(-2140,y-570,675),
                                    (-2140,y-512,581),(-2140,y-413,531),(-2140,y-120,531)],22)
        else:
            self.box(G,(-2140,y-257,1450),(240,480,240))

    def post(self,x):
        y=BUS
        self.mount(x,y,2240)
        self.porcelain(x,y,2240,4120,163,18)
        self.pipe(M,[(x,y-486,4210),(x,IS1-850,4210)],(68,68,94)[self.lod])
        if self.far:
            return
        self.flange(x,y,2251,188)
        self.flange(x,y,4115,159)
        self.box(S,(x,y,4183),(211,225,131),13)
        for delta in (-401,0,IS1-y-1320):
            self.pipe(G,[(x,y+delta-56,4210),(x,y+delta+56,4210)],84)
            if self.fine:
                self.box(G,(x,y+delta,4210),(276,84,35),5)
                for k in SIDE:
                    self.stud(x+k*113,y+delta,4227,17)
        if self.fine:
            self.pipe(S,[(x,y-491,4210),(x,y-470,4210)],72)
            self.pipe(M,[(x,y-507,4210),(x,y-490,4210)],59)

    def ct(self,x):
        # Rounded inverted head with opposing lugs and terminal housing.
        y=CT
        self.mount(x,y,2340)
        if self.far:
            self.porcelain(x,y,2325,4170,186,14)
            self.drum('enamel',x,y,3920,4570,284)
            return
        self.flange(x,y,2360,226,53)
        self.drum('enamel',x,y,2375,2500,183,edge=12)
        self.box('ivory',(x,y-192,2425),(269,182,246),14)
        self.porcelain(x,y,2492,3880,184,14)
        self.flange(x,y,3882,192,42)
        self.lathe('enamel',x,y,((3882,154),(3933,191),(4010,258),(4044,274),
                                   (4330,274),(4372,243),(4396,201),(4408,167)))
        self.drum(S,x,y,4240,4261,282)
        self.drum(M,x,y,4390,4510,143,edge=13)
        self.drum(G,x,y,4500,4570,165,edge=14)
        for sign in SIDE:
            self.terminal(x,y,4175,sign)
            if self.fine:
                self.pipe('ivory',[(x+sign*234,y,4175),(x+sign*291,y,4175)],136,16)
                self.pipe(S,[(x+sign*290,y,4175),(x+sign*311,y,4175)],99,16)
                self.pipe('black',[(x+sign*290,y,4175),(x+sign*328,y,4175)],61)
        if self.fine:
            self.pipe(S,[(x,y-271,2340),(x,y-271,2190),(x,y-224,2152),
                         (x,y-155,2129),(x,y-136,2078),(x,y-136,460)],16)
            self.box('glass',(x,y-284,2420),(153,10,77),4)

    def breaker(self):
        y=CB
        self.box('concrete',(0,y,100),(4630,1460,200),20)
        self.box(G,(0,y,2210),(4460,330,244),17)
        for i,x in enumerate((-1750,0,1750)):
            self.mount(x,y,2100,292)
            self.porcelain(x,y,2522,3890,173,13)
            self.porcelain(x,y,4082,5204,195,12)
            self.box('enamel',(x,y,2422),(422,420,260),32)
            self.drum(M,x,y,3870,4100,188,edge=16)
            self.drum(M,x,y,5170,5370,176,edge=17)
            if self.far:
                continue
            self.terminal(x,y,3990,-1)
            self.terminal(x,y,5280,1)
            for h in (2540,3878,4082,5195):
                self.flange(x,y,h,203,38)
            self.pipe(S,[(x,y-100,2410),(x,y-251,2410)],127)
            self.pipe(('yellow','green','red')[i],[(x,y-251,2410),(x,y-267,2410)],85)
            if self.fine:
                self.drum('slate',x,y,5355,5384,121)
                self.drum(G,x,y,5377,5410,88,edge=5)
                for a in SIDE:
                    self.box(G,(x+a*147,y-208,2410),(47,37,201),6)
                    for b in SIDE:
                        self.pipe(S,[(x+a*146,y-224,2410+b*67),
                                     (x+a*146,y-250,2410+b*67)],16,6)
        self.cabinet(-2160,y-370,1690,793,570,1100)
        # Offset the bellcrank cover to clear the circular phase marker.
        self.box('enamel',(-2183,y-95,2337),(215,336,278),15)
        if not self.far:
            self.pipe(S,[(-2294,y,2422),(2316,y,2422)],60)
            self.pipe('enamel',[(1900,y,2422),(2317,y,2422)],116)
            if self.fine:
                for dx in (-150,0,150):
                    px=-2160+dx
                    self.pipe('rubber',[(px,y-440,1150),(px,y-440,620),(px,y-401,536),
                                        (px,y-329,440),(px,y-290,361),(px,y-290,188)],24)
                for dx in (-875,875):
                    self.box(G,(dx,y,2365),(93,166,168),11)
                self.pipe(S,[(0,y-142,1890),(0,y-297,1890)],110,20)
                self.pipe('ivory',[(0,y-291,1890),(0,y-311,1890)],99,20)
                self.bar('red',(0,y-315,1890),(49,y-315,1940),14)
                for i in range(9):
                    t=i*pi/6-pi/6
                    self.pipe(S,[(84*cos(t),y-309,1890+84*sin(t)),
                                 (84*cos(t),y-316,1890+84*sin(t))],6,6)

    def arrester(self,x):
        y=LA
        self.mount(x,y,2360)
        self.porcelain(x,y,2350,4680,157,21,'insulator')
        self.drum(M,x,y,4630,4820,133,edge=14)
        if self.far:
            return
        self.flange(x,y,2360,177)
        self.flange(x,y,3510,164)
        self.terminal(x,y,4740,1)
        self.terminal(x,y,4740,-1)
        # Rounded grading hoop using two semicircles, with hanger rods.
        n=20 if self.fine else 8
        for a in SIDE:
            path=[(x+337*cos(i*pi/n),y+a*337*sin(i*pi/n),4520) for i in range(n+1)]
            path[0]=(x+337,y-a,4520)
            path[-1]=(x-337,y-a,4520)
            self.pipe(M,path,21)
            self.pipe(M,[(x+a*75,y,4770),(x+a*243,y,4770),(x+a*337,y,4520)],14)

    def tower(self,x):
        y=PORTAL
        steps=6 if self.far else 11
        def node(k,i,j):
            f=k/steps
            r=418-137*f
            return Vector((x+i*r,y+j*r,430+10460*f))
        self.box('concrete',(x,y,205),(1240,1370,410),20)
        for i in SIDE:
            for j in SIDE:
                low=node(0,i,j)
                high=node(steps,i,j)
                turn={(-1,-1):0,(1,-1):1,(1,1):2,(-1,1):3}[i,j]
                self.bar(G,low-Z*36,high+Z*40,111 if not self.far else 138,
                         angle=True,turns=turn)
                self.bar(G,high,(x,y,12610),68,angle=True)
                if self.far:
                    continue
                self.box(S,(low.x,low.y,424),(324,324,52),6)
                self.bar(G,high,(high.x,high.y,11715),88)
                if self.fine:
                    for a,b in ((-1,-1),(1,-1),(1,1),(-1,1)):
                        self.stud(low.x+a*114,low.y+b*114,450,27)
                    for d in (X,Y):
                        self.bar(S,low+d*124,low+Z*259,38,36)
                        self.bar(S,low-d*124,low+Z*259,38,36)
        self.drum(S,x,y,12536,12905,39,8)
        if self.fine and x<0:
            # Service steps on the south corner of the west tower.
            for j in range(27):
                c=node((2315+314*j)*steps/10460,-1,-1)
                a=1 if j%2 else -1
                self.pipe(S,[c+Y*21,c-Y*122,c-Y*130+X*a*191,
                             c-Y*130+X*a*197+Z*24],14,8)
                self.pipe(G,[c-Y*22,c-Y*79],24,6)
        if not self.far:
            self.box(G,(x,y,12565),(219,219,110))
        for k in range(steps):
            for side in SIDE:
                for plane in (0,1):
                    def edge(h,i):
                        return node(h,i,side) if not plane else node(h,side,i)
                    sign=(-1)**k
                    self.bar(G,edge(k,sign),edge(k+1,-sign),51 if not self.far else 95,angle=True)
                    if self.far:
                        continue
                    self.bar(G,edge(k,-1),edge(k,1),54,angle=True)
                    d=(Y if not plane else X)*side
                    self.bar(G,edge(k,-sign)+d*54,edge(k+1,sign)+d*54,49,angle=True)
                    if self.fine:
                        for i in SIDE:
                            c=edge(k,i)+d*62
                            self.box(S,c,(177,27,212) if not plane else (27,177,211),3)
                            for a in SIDE:
                                p=c+Z*a*68
                                self.pipe(G,[p-d*76,p+d*35],21,6)

    def bridge(self):
        y=PORTAL
        for x in (-3560,3560):
            self.tower(x)
        for side in SIDE:
            v=y+side*280
            for h in (10890,11694):
                self.bar(G,(-3890,v,h),(3890,v,h),101 if self.far else 81,angle=True)
            for k in range(10):
                a=-3560+712*k
                b=a+712
                low,high=(10890,11694) if k%2==0 else (11694,10890)
                self.bar(G,(a,v,low),(b,v,high),90 if self.far else 53,angle=True)
                if self.far:
                    continue
                self.bar(G,(a,v,high),(a,v,low),45,angle=True)
                if side==1:
                    self.bar(G,(a,y-280,low),(a,y+280,low),65)
                if self.fine:
                    self.bar(G,(a,v,low),(b,y-side*280,low),46,angle=True)
                    for z in (10890,11694):
                        self.box(S,(a,v+side*32,z),(167,41,171),4)
                        for t in SIDE:
                            self.pipe(G,[(a+t*49,v+side*47,z),(a+t*49,v+side*73,z)],19,6)
        for x in PHASE:
            self.box(G,(x,y,10874),(178,678,118),8)
            self.pipe(S,[(x,y,10504),(x,y,10872)],42)
            if self.far:
                self.lathe(P,x,y,[(8890+j*202,182 if j%2 else 103) for j in range(9)])
            else:
                self.porcelain(x,y,8890,10512,172,10)
            self.drum(M,x,y,8710,8950,81)
            if self.far:
                continue
            self.box(G,(x,y,10699),(96,139,269),9)
            self.pipe(S,[(x-94,y,10666),(x+94,y,10666)],41)
            self.flange(x,y,10500,108)
            self.box(M,(x,y,8761),(145,211,132),12)
            if self.fine:
                for side in SIDE:
                    self.pipe(S,[(x+side*53,y,10692),(x+side*53,y,10889)],18)
                for i in range(10):
                    self.drum(G,x,y,9002+i*162,9048+i*162,98,14,6)

    def assemble(self):
        self.bridge()
        self.box('concrete',(0,BUS,100),(5120,915,200),17)
        self.box('concrete',(0,CT,100),(5240,1040,200),17)
        self.box('concrete',(0,LA,100),(5220,910,200),17)
        self.isolator(IS1)
        self.isolator(IS2)
        self.breaker()
        for x,t in zip(PHASE,(-1750,0,1750)):
            self.post(x)
            self.ct(x)
            self.arrester(x)
            inset=32 if self.far else 416
            self.flex((x,IS1+850+inset,4210),(x,CT-inset,4175),206,72)
            self.flex((x,CT+inset,4175),(t,CB-inset,3990),260,-59)
            self.flex((t,CB+inset,5280),(x,IS2-850-inset,4210),269,-63)
            self.flex((x,IS2+850+inset,4210),(x,LA-inset,4740),177,88)
            self.flex((x,LA+inset,4740),(x,PORTAL,8780),564,213)


def build(root,mat,lod=0):
    """Create one static bay. The caller owns the parent and materials."""
    if lod not in (0,1,2):
        raise ValueError("bay03 expects lod 0, 1 or 2")
    b=_Shop(lod)
    b.assemble()
    return [m.link(root,key,mat) for key,m in b.data.items()]
