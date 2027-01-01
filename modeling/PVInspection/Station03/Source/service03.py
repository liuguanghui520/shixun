"""Station03 service buildings. Metric exterior models with interchangeable LODs.

build(root, mat, kind, lod=0) returns material-batched, editable meshes in the
parent's local frame (+X east, +Y north, +Z up). The public face is south.
There are no resources to load or scene edits at import time.
"""
from math import cos, sin, pi, tau, hypot, ceil, sqrt, radians
from array import array
from mathutils import Vector as V

SIZES = {'office': (19., 12., 5.88), 'garage': (24., 10., 5.11), 'store': (13., 14., 3.99)}
# Centre on the physical mounting plane, width and height of the clear area.
LETTERS = {'office': ((-2.1, -6.22, 4.58), 4.94, .72),
           'garage': ((-9., -5.22, 3.85), 4.64, .68),
           'store': ((-3.45, -7.22, 3.17), 3.80, .58)}
BAYS = (-3.2, 2.65, 8.5)
X,Y,Z = V((1,0,0)),V((0,1,0)),V((0,0,1))
_AX = ((X,Y), (Y,-X), (-X,-Y), (-Y,X))


class _Batch:
    def __init__(self):
        self.v = []
        self.f = []
        self.uv = array('f')
        self.smooth = []

    def face(self, vs, uv, smooth=False):
        self.f.append(vs)
        self.uv.extend(uv)
        self.smooth.append(smooth)

    def finish(self, name, root, mat):
        import bpy
        m = bpy.data.meshes.new(name)
        m.from_pydata(self.v, [], self.f)
        m.materials.append(mat)
        m.polygons.foreach_set('use_smooth', self.smooth)
        layer = m.uv_layers.new(name='UVMap')
        layer.data.foreach_set('uv', self.uv)
        layer.active_render = True
        m.update()
        if any(self.smooth):
            m.set_sharp_from_angle(angle=radians(62))
        o = bpy.data.objects.new(name, m)
        bpy.context.collection.objects.link(o)
        o.parent = root
        return o


class _Works:
    def __init__(self, kind, lod):
        self.w, self.d, self.h = SIZES[kind]
        self.kind,self.lod = kind,lod
        self.fine = lod==0
        self.mid = lod<2
        self.data = {}
        self.space()

    def space(self, side=None):
        # In wall mode the second coordinate is penetration, negative outside.
        self.ex,self.ey = _AX[side or 0]
        self.origin = V((0,0,0)) if side is None else -self.ey*((self.w if side%2 else self.d)*.5)

    def point(self, p):
        return self.origin+self.ex*p[0]+self.ey*p[1]+Z*p[2]

    def frame(self, v):
        return self.ex*v[0]+self.ey*v[1]+Z*v[2]

    def body(self, k, p, u, v, w, rows, soft):
        # Counterclockwise cross-sections, two closed end faces and one UV
        # strip. Distances along the section and surface are in metres.
        m = self.data.get(k)
        if m is None:
            m = self.data[k] = _Batch()
        n = len(rows[0][1])
        s = len(m.v)
        last = None
        t = 0.
        for stepno,(z,outline) in enumerate(rows+rows[:1] if soft is None else rows):
            a = len(m.v)
            o = p+w*z
            join = stepno==len(rows)
            if not join:
                m.v.extend(tuple(o+u*x+v*y) for x,y in outline)
            if last is not None:
                length = t + sqrt((z-prev)**2+(last[0][0]-outline[0][0])**2+(last[0][1]-outline[0][1])**2)
                d = 0.
                for i in range(n):
                    j = (i+1)%n
                    step = hypot(last[j][0]-last[i][0],last[j][1]-last[i][1])
                    e = s if join else a
                    m.face((a-n+i,a-n+j,e+j,e+i),(t,d,t,d+step,length,d+step,length,d),soft is not False)
                    d += step
                t = length
            last,prev = outline,z
        if soft is None:
            return
        for off,ring,order in ((s,rows[0][1],range(n-1,-1,-1)),(a,last,range(n))):
            if n<=4:
                m.face(tuple(off+i for i in order), [c for i in order for c in ring[i]])
            else:
                # A true centre fan avoids the sliver ears of a triangulated
                # rounded rectangle. All published polygons are tris/quads.
                q = len(m.v)
                m.v.append(tuple(sum(m.v[off+i][j] for i in range(n))/n for j in range(3)))
                for i in order:
                    j = (i+(1 if off==a else -1))%n
                    m.face((q,off+i,off+j),(0.,0.,*ring[i],*ring[j]))

    def box(self,k,p,size,r=.006,axes=None):
        u,v,w = (self.ex,self.ey,Z) if axes is None else tuple(self.frame(a) for a in axes)
        x,y,z = (a*.5 for a in size)
        if min(x,y,z)<=0.:
            raise ValueError((k,p,size))
        b = min(r,.83*min(x,y,z)) if self.fine else 0.
        if b<.00125:
            rect = ((x,y),(-x,y),(-x,-y),(x,-y))
            rings = [(-z,rect),(z,rect)]
        else:
            # Rolled corners maintain a small true radius at the flat caps.
            n = 2 if b>.011 else 1
            arc = [(sx*(x-b),sy*(y-b),cos(a),sin(a))
                   for i,(sx,sy) in enumerate(((1,1),(-1,1),(-1,-1),(1,-1)))
                   for j in range(n+1) for a in [(i+j/n)*pi*.5]]
            samples = ((0,.22),(.236,.77),(.78,1.)) if n==2 else ((0,.24),(.76,1.))
            rings = [(side*(z-b*t),[(xx+b*q*cx,yy+b*q*cy) for xx,yy,cx,cy in arc])
                     for side,seq in ((-1,samples),(1,reversed(samples))) for t,q in seq]
        self.body(k,self.point(p),u,v,w,rings,b>=.00125)

    def beam(self,k,a,b,width,depth,r=.004,reference=Z):
        a,b = V(a),V(b)
        d = b-a
        axis = d.normalized()
        if abs(axis.dot(reference))>.995:
            reference = Y
        u = reference.cross(axis).normalized()
        self.box(k,(a+b)*.5,(width,depth,d.length),r,(u,axis.cross(u),axis))

    def solid(self,k,outline,a,b,normal=Y):
        # Cap coordinates in XZ for gables or YZ for cast end profiles.
        if normal==Y:
            axes,anchor = (self.ex,Z,-self.ey),self.point((0,b,0))
        else:
            axes,anchor = (self.ey,Z,self.ex),self.point((a,0,0))
        self.body(k,anchor,*axes,[(0,outline),(b-a,outline)],False)

    def turned(self,k,c,axis,profile,n,closed=False):
        d = V(axis).normalized()
        a = (X if abs(d.x)<.97 else Y)
        u = (a-d*a.dot(d)).normalized()
        circle = [(cos(tau*j/n),sin(tau*j/n)) for j in range(n)]
        rows = [(h,[(r*x,r*y) for x,y in circle]) for h,r in profile]
        self.body(k,self.point(c),self.frame(u),self.frame(d.cross(u)),self.frame(d),
                  rows,None if closed else True)

    def ring(self,k,c,axis,r,t,n=32):
        self.turned(k,c,axis,[(sin(j*tau/6)*t,r+cos(j*tau/6)*t)
                              for j in range(6)],n,True)

    def rod(self,k,a,b,r,n=12):
        a,b = V(a),V(b)
        self.turned(k,a,b-a,[(0,r),((b-a).length,r)],n if self.fine else max(6,n//2))

    def bolt(self,x,y,z,r=.012):
        if self.fine:
            self.turned('steel',(x,y,z),-Y,[(-.004,r*1.28),(.002,r*1.28),
                        (.003,r),(.009,r),(.010,r*.83)],6)

    def finish(self,root,mat):
        prefix = 'S03_'+self.kind.title()+'_L'+str(self.lod)+'_'
        return [b.finish(prefix+k,root,mat(k)) for k,b in self.data.items()]


def _clad(g,a,b,bottom,top,color='ivory',panel=2.9,course=1.08):
    # A dark metal return behind each open joint. Individual cassettes
    # terminate at real reveals, rather than drawing lines over glazing.
    if b-a<.02 or top-bottom<.02:
        return
    B = g.box
    cx,cz = (a+b)/2,(bottom+top)/2
    if not g.mid:
        B(color,(cx,.069,cz),(b-a,.174,top-bottom))
        return
    B('slate',(cx,.092,cz),(b-a,.164,top-bottom),.003)
    nx,nz = max(1,round((b-a)/panel)),max(1,round((top-bottom)/course))
    dx,dz = (b-a)/nx,(top-bottom)/nz
    for i in range(nx):
        for j in range(nz):
            B(color,(a+dx*(i+.5),.002,bottom+dz*(j+.5)),(dx-.016,.048,dz-.012),.004)
    if g.fine:
        for i in range(1,nx):
            x = a+dx*i
            B('aluminium',(x,-.004,cz),(.012,.034,top-bottom-.009),.002)


def _sign(g):
    (x,_,z),w,h = LETTERS[g.kind]
    g.box('slate',(x,-.083,z),(w+.48,.274,h+.29),.021)
    g.box('teal',(x,-.073,z-.5*h-.173),(w+.45,.226,.076),.008)
    if g.mid:
        for i in (-1,1):
            g.box('aluminium',(x+i*(.5*w+.18),-.212,z),(.021,.024,h+.116),.004)
            for j in (-1,1):
                g.bolt(x+i*(w*.5+.101),-.219,z+j*h*.46)
        g.box('steel',(x,-.107,z+.5*h+.149),(w+.55,.27,.026),.004)


def _frame(g,k,x,y,z,w,h,b,d,r=.006):
    for s in (-1,1):
        g.box(k,(x+s*(w-b)*.5,y,z),(b,d,h),r)
        g.box(k,(x,y,z+s*(h-b)*.5),(w-2*b+.003,d-.002,b),r)


def _window(g,x,z,w,h,count,shade=False,transom=True):
    B = g.box
    B('slate',(x,-.013,z),(w+.08,.23,h+.076),.013)
    B('glass',(x,-.132,z),(w-.074,.029,h-.068),.004)
    if not g.mid:
        for j in range(1,count):
            B('aluminium',(x+w*(j/count-.5),-.155,z),(.056,.087,h))
        return
    _frame(g,'aluminium',x,-.123,z,w+.072,h+.056,.079,.184,.008)
    B('steel',(x,-.122,z-h/2-.038),(w+.148,.298,.058),.007)
    B('slate',(x,-.245,z-h/2-.077),(w+.134,.039,.045),.005)
    rail = z+h*.267
    pitch = (w-.088)/count
    for j in range(1,count):
        xx = x-w/2+.044+pitch*j
        B('slate',(xx,-.153,z),(.068,.108,h-.08),.004)
        B('aluminium',(xx,-.205,z),(.052,.029,h-.102),.005)
    if transom:
        B('slate',(x,-.164,rail),(w-.071,.087,.064),.004)
        B('aluminium',(x,-.204,rail),(w-.09,.024,.043),.003)
    if g.fine:
        _frame(g,'rubber',x,-.158,z,w-.083,h-.091,.022,.052,.003)
        for j in range(count):
            cx=x-w/2+.044+pitch*(j+.5)
            if transom and j%2==0:
                _frame(g,'steel',cx,-.178,(rail+z+h/2)*.5-.011,
                       pitch-.056,h*.233-.056,.032,.04,.003)
                B('black',(cx,-.205,rail+.05),(.146,.046,.029),.006)
                for d in (-1,1):
                    B('steel',(cx+d*pitch*.303,-.197,z+h/2-.071),(.091,.048,.035),.004)
            for d in (-1,1):
                B('black',(cx+d*pitch*.212,-.219,z-h/2+.009),(.061,.012,.01),.002)
    if shade:
        top=z+h/2+.114
        B('slate',(x,-.209,top),(w+.314,.526,.084),.009)
        B('teal',(x,-.46,top+.002),(w+.339,.054,.093),.006)
        if g.fine:
            for j in range(count+1):
                xx=x+(j/count-.5)*(w-.084)
                g.beam('steel',(xx,-.09,top-.015),(xx,-.41,top-.025),.042,.063)


def _louvre(g,x,z,w,h):
    B=g.box
    B('slate',(x,-.003,z),(w+.086,.208,h+.079),.009)
    B('grille',(x,-.111,z),(w,.043,h),.004)
    if not g.mid:
        return
    _frame(g,'aluminium',x,-.128,z,w+.03,h+.037,.054,.151)
    n=max(3,round(h/(.099 if g.fine else .175)))
    for j in range(n):
        zz=z+(h-.075)*((j+.5)/n-.5)
        g.beam('steel' if g.fine else 'zinc',(x,-.211,zz-.024),(x,-.113,zz+.023),
               w-.069,.016 if g.fine else .028,.003)
    if w>1.32:
        B('slate',(x,-.185,z),(.039,.084,h-.058),.004)
    if g.fine:
        B('zinc',(x,-.16,z-h*.5-.019),(w+.091,.224,.046))
        for a in (-1,1):
            for b in (-1,1): g.bolt(x+a*(w/2-.009),-.202,z+b*(h/2-.066),.009)


def _door(g,x,width,bottom=.04,h=2.43,double=False):
    B = g.box
    z = bottom+h*.5
    B('slate',(x,-.048,z+.042),(width+.178,.272,h+.142),.012)
    if g.mid:
        _frame(g,'aluminium',x,-.147,z+.031,width+.147,h+.115,.074,.18)
        B('steel',(x,-.17,bottom+.012),(width+.205,.309,.052),.006)
    n=2 if double else 1
    for j in range(n):
        u = width/n
        xx = x-width/2+u*(j+.5)
        side = (1 if j==0 else -1)
        B('teal' if double else 'slate',(xx,-.19,z),(u-.014,.092,h-.018),.01)
        if double or g.mid:
            B('glass',(xx,-.234,z+.158),(u-.171,.048,h-.554),.005)
        if not g.mid:
            continue
        _frame(g,'aluminium',xx,-.23,z+.158,u-.113,h-.492,.036,.079,.004)
        B('steel',(xx,-.242,bottom+.132),(u-.076,.041,.206),.005)
        B('teal',(xx,-.257,bottom+1.062),(u-.162,.025,.047),.004)
        grip = xx+side*(u/2-.157)
        if double:
            for dz in (.74,1.47):
                g.rod('steel',(grip,-.235,bottom+dz),(grip,-.351,bottom+dz),.018)
            g.rod('steel',(grip,-.344,bottom+.668),(grip,-.344,bottom+1.54),.019,16)
        else:
            B('steel',(grip,-.265,bottom+1.011),(.063,.057,.186),.009)
            B('steel',(grip-side*.048,-.31,bottom+1.045),(.149,.082,.032),.009)
        if g.fine:
            for dz in (.32,1.26,h-.25):
                xp=xx-side*(u/2-.012)
                g.rod('steel',(xp,-.231,bottom+dz-.075),(xp,-.231,bottom+dz+.075),.019)
            _frame(g,'rubber',xx,-.261,z+.158,u-.184,h-.563,.015,.021,.002)
            g.rod('steel',(xx+side*(u/2-.044),-.205,bottom+.925),
                   (xx+side*(u/2-.044),-.263,bottom+.925),.026,16)
    if g.mid:
        p=x+width/2+.231
        B('black',(p,-.057,bottom+1.23),(.164,.19,.291),.013)
        B('screen',(p,-.149,bottom+1.259),(.127,.023,.154),.006)
        B('green',(p,-.158,bottom+1.146),(.056,.015,.012),.003)

def _lamp(g,x,z):
    if not g.mid:
        return
    B=g.box
    B('slate',(x,-.047,z),(.136,.176,.225),.015)
    B('black',(x,-.157,z),(.295,.164,.106),.017)
    B('light',(x,-.172,z-.059),(.246,.122,.025),.006)
    if g.fine:
        for j in range(6):
            B('aluminium',(x+(j-2.5)*.039,-.162,z+.063),(.013,.108,.035),.003)
        B('teal',(x,-.233,z-.012),(.244,.023,.017),.003)


def _canopy(g,x,z,w,depth,pillars=False):
    B=g.box
    B('slate',(x,-depth*.5+.05,z),(w,depth+.1,.205),.014)
    B('teal',(x,-depth+.01,z+.039),(w+.042,.071,.135),.006)
    if pillars:
        for s in (-1,1):
            xx=x+(w/2-.189)*s
            B('teal',(xx,-depth+.214,z/2),(.144,.172,z),.014)
            B('steel',(xx,-depth+.214,.247),(.204,.22,.48),.009)
    if not g.mid:
        return
    B('aluminium',(x,-depth*.5,z+.111),(w+.028,depth+.063,.039),.004)
    B('ivory',(x,-depth*.5,z-.112),(w-.19,depth-.162,.043),.005)
    for s in (-1,1):
        xx=x+s*(w/2-.335)
        B('slate',(xx,-depth*.493,z-.138),(.092,depth-.185,.151))
        if not pillars:
            g.beam('steel',(xx,-.066,z-.331),(xx,-depth+.13,z-.142),.071,.081)
            B('slate',(xx,-.075,z-.227),(.103,.198,.405))
        if g.fine:
            B('steel',(xx,-depth+.21,z-.247),(.12,.174,.086),.008)
        q=x+s*w*.245
        B('black',(q,-depth*.72,z-.141),(w*.347,.124,.043))
        B('light',(q,-depth*.72,z-.168),(w*.329,.078,.019),.004)
    if g.fine:
        for i in range(1,8):
            B('aluminium',(x+w*(i/8-.5),-depth*.49,z-.133),(.016,depth-.222,.009),.002)


def _approach(g,x):
    B=g.box
    B('concrete',(x,-.702,.143),(4.49,1.506,.286),.016)
    for i in range(2):
        z=.094*(i+1)
        y=-2.054+.397*i
        B('concrete',(x-.27,y,z/2),(3.752,.436,z),.012)
        if g.mid:
            B('aluminium',(x-.27,y-.181,z),(3.65,.036,.008),.002)
    # Side apron and wedge. The last 18 mm keep a solid beveled toe.
    a,b=x+2.221,x+6.19
    g.solid('concrete',[(a,0),(b,0),(b,.018),(a,.286)],-1.449,-.086)
    if not g.mid:
        return
    for y in (-1.388,-.19):
        for j in range(4):
            xx=a+.09+j*1.221
            z=.286-(xx-a)*.268/(b-a)
            g.rod('steel',(xx,y,z-.018),(xx,y,z+.935),.026)
            if g.fine:
                g.rod('slate',(xx,y,z-.019),(xx,y,z+.025),.059,16)
        for z in (.465,.925):
            g.rod('steel',(a,y,.286+z),(b,y,.018+z),.029 if z>.8 else .018,16)
    for i in range(6):
        B('rubber',(x-1.79+i*.716,-1.417,.284),(.684,.043,.01),.002)


def _office(g):
    B=g.box
    g.space(0)
    # The dark edge of the high control room turns into a sun screen east.
    _clad(g,-9.5,-5.01,.43,5.8)
    _clad(g,.81,9.5,.43,5.8)
    _clad(g,-5.01,.81,.265,5.8,'slate')
    _window(g,-7.24,2.212,3.64,2.368,3,True)
    _window(g,4.32,2.212,6.14,2.368,5,True)
    _window(g,8.456,2.22,1.47,2.39,1)
    for s in (-1,1):
        B('teal',(-2.1+s*2.832,-.118,2.938),(.244,.401,5.876),.018)
        _window(g,-2.1+s*1.974,1.743,1.245,2.801,1,False,False)
    B('teal',(-2.1,-.116,5.706),(5.571,.39,.314),.011)
    _door(g,-2.1,2.104,.286,2.789,True)
    _canopy(g,-2.1,3.452,6.154,2.092,True)
    _approach(g,-2.1)
    _sign(g)
    for xx,w in ((-7.273,4.44),(5.163,8.625)):
        B('slate',(xx,-.057,4.694),(w,.164,.943))
        B('teal',(xx,-.134,4.246),(w,.05,.079))
        if g.mid:
            _window(g,xx,4.727,w-.336,.648,round(w/1.38),False,False)
    if g.mid:
        for z in (.858,3.612):
            B('slate',(8.431,-.244,z),(1.74,.653,.076))
        for i in range(10):
            B('teal' if i in (0,9) else 'aluminium',(7.68+i*.167,-.394,2.232),(.046,.299,2.755),.005)
    for xx in (-8.975,1.462,4.16,7.228): _lamp(g,xx,3.99)
    for side in (1,2,3):
        g.space(side)
        w=9.5 if side==2 else 6.
        _clad(g,-w,w,.43,5.81)
        if side==2:
            _door(g,4.93,1.19)
            _canopy(g,4.93,2.974,1.94,.937)
            _window(g,-4.04,2.17,6.79,1.993,5)
            _louvre(g,1.89,2.157,2.212,1.52)
            _louvre(g,7.368,2.157,1.807,1.52)
        else:
            for xx in (-2.62,2.62):
                _window(g,xx,2.24,4.104,2.106,3,True)
        B('teal',(0,-.051,4.32),(w*2,.138,.109))
        for xx in (-w*.63,w*.63): _lamp(g,xx,3.857)


def _bollard(g,x):
    B=g.box
    B('slate',(x,-.631,.048),(.293,.281,.096),.011)
    if not g.mid:
        B('yellow',(x,-.63,.495),(.139,.139,.94))
        return
    g.turned('yellow',(x,-.631,0),Z,[(.056,.09),(.119,.09),(.128,.078),
             (.91,.078),(.952,.073),(.978,.041)],16 if g.fine else 8)
    for z in (.538,.767):
        g.rod('black',(x,-.631,z),(x,-.631,z+.111),.08,16)
    if g.fine:
        for u in (-.102,.102):
            for v in (-.097,.097):
                g.rod('steel',(x+u,-.631+v,.089),(x+u,-.631+v,.118),.018,6)


def _shutter(g,x,opened):
    B=g.box
    # Clear throat is 4700 x 4400, after allowing for the lower rubber lip.
    for s in (-1,1):
        xx=x+s*2.453
        B('slate',(xx,-.039,2.259),(.204,.456,4.518),.012)
        B('teal',(xx,-.271,2.282),(.182,.058,4.495))
        if g.mid:
            B('steel',(xx-s*.079,-.177,2.226),(.047,.239,4.45),.005)
            B('rubber',(xx-s*.097,.036,2.201),(.031,.086,4.402),.004)
        _bollard(g,x+s*2.604)
    B('slate',(x,-.11,4.692),(5.111,.648,.502),.025)
    B('teal',(x,-.427,4.79),(5.186,.11,.266),.009)
    if g.mid:
        B('zinc',(x,-.145,4.975),(5.188,.739,.075),.006)
        B('steel',(x,-.463,4.61),(4.946,.087,.066))
        for s in (-1,1):
            B('slate',(x+s*2.491,-.217,4.695),(.178,.527,.49),.01)
            B('black',(x+s*2.519,-.299,2.882),(.142,.119,.333),.019)
            B('green' if opened else 'red',(x+s*2.519,-.36,2.926),(.087,.031,.139),.011)
        B('black',(x,-.369,4.455),(2.007,.131,.075))
        B('light',(x,-.389,4.417),(1.947,.084,.016),.002)
        if g.fine:
            for s in (-1,1):
                for j in range(7): g.bolt(x+s*2.454,-.30,.403+j*.607)
                for z in (4.544,4.842):g.bolt(x+s*2.488,-.481,z,.018)
            # Switch enclosure and limit reader on the right guide.
            B('steel',(x+2.445,-.291,1.37),(.147,.098,.286),.01)
            for j,k in enumerate(('green','black','red')):
                g.rod(k,(x+2.445,-.331,1.44-j*.073),(x+2.445,-.362,1.44-j*.073),.023,12)
    if opened:
        B('rubber',(x,.051,4.453),(4.818,.159,.106),.008)
        return
    B('slate',(x,.057,2.248),(4.802,.162,4.485),.008)
    B('rubber',(x,-.045,.055),(4.781,.164,.11))
    if not g.mid:
        B('teal',(x,-.052,1.419),(4.757,.099,.232))
        B('glass',(x,-.058,1.999),(4.409,.111,.343))
        return
    n=47 if g.fine else 22
    for j in range(n):
        z=.104+(j+.5)*4.358/n
        k='teal' if 1.298<z<1.551 else ('zinc' if z>1.551 else 'slate')
        B(k,(x,-.035,z),(4.76,.051,4.358/n-.007),.0075)
        if g.fine:
            B(k,(x,-.06,z+.021),(4.726,.017,.014),.003)
    for j in range(6):
        xx=x+(j-2.5)*.718
        B('rubber',(xx,-.08,1.977),(.617,.081,.301),.032)
        B('glass',(xx,-.117,1.977),(.538,.035,.216),.021)
        if g.fine:
            _frame(g,'steel',xx,-.123,1.977,.558,.236,.013,.033,.004)


def _garage(g):
    B=g.box
    g.space(0)
    for i,(a,b) in enumerate(((-12.,-5.566),(-.834,.284),(5.016,6.134),(10.866,12.))):
        _clad(g,a,b,.016,5.03,panel=1.55)
        B('slate',((a+b)/2,.211,2.507),(b-a,.384,5.014))
        if i:
            B('slate',((a+b)/2,-.031,.505),(b-a+.016,.109,1.01))
    _window(g,-10.35,1.759,1.927,1.75,2)
    _door(g,-8.098,1.222)
    _canopy(g,-8.995,2.996,5.384,1.19)
    _louvre(g,-6.592,1.898,.771,1.047)
    _sign(g)
    for j,x in enumerate(BAYS):
        B('slate',(x,.247,4.738),(4.81,.648,.606),.007)
        _shutter(g,x,j==1)
    # Solid cheeks and an unobstructed floor in the open centre bay.
    if g.mid:
        for s in (-1,1):
            xx=2.65+s*2.834
            B('ivory',(xx,4.976,2.329),(.211,9.719,4.635))
            B('slate',(xx-s*.102,4.948,.511),(.04,9.422,.997))
            B('teal',(xx-s*.104,4.948,1.043),(.044,9.422,.092))
            B('yellow',(2.65+s*1.923,4.51,.0215),(.103,8.802,.006),.002)
        B('slate',(2.65,9.665,.318),(4.491,.428,.61))
    for side in (1,2,3):
        g.space(side)
        w=12. if side==2 else 5.
        _clad(g,-w,w,.433,5.035,panel=2.46)
        B('teal',(0,-.036,3.126),(2*w,.12,.146))
        if side==2:
            for xx in (-8.43,-2.67,3.17,8.612):
                _window(g,xx,3.94,4.252,1.013,4,False,False)
                if g.mid:_lamp(g,xx,2.847)
            _door(g,5.674,1.207)
        else:
            for xx in (-2.18,2.18):
                _louvre(g,xx,3.959,2.891,1.058)
                _lamp(g,xx,2.738)
            if g.mid:
                for i in range(15):
                    x=-4.44+i*.634
                    B('ivory',(x,-.033,1.745),(.066,.083,2.618),.004)

def _store(g):
    B=g.box
    g.space(0)
    _clad(g,-6.5,6.5,.418,3.975,panel=1.822)
    _sign(g)
    _door(g,-4.96,1.221)
    _louvre(g,-2.497,1.607,2.165,1.107)
    _lamp(g,-5.99,2.673)
    B('slate',(2.344,-.072,1.633),(5.423,.348,3.266),.016)
    for s in (-1,1):
        x=2.344+s*1.294
        B('ivory',(x,-.241,1.577),(2.572,.157,3.122),.014)
        B('teal',(x,-.321,.477),(2.547,.052,.341),.006)
        if g.mid:
            _frame(g,'slate',x,-.304,1.577,2.597,3.146,.087,.155)
            for j in range(11):
                xx=x+(j-5)*.214
                B('ivory',(xx,-.33,1.826),(.048,.044,2.392),.004)
            for j in range(2):
                a=x+(j-.5)*1.019
                B('zinc',(a,-.368,3.16),(.173,.15,.43),.014)
                g.rod('steel',(a,-.393,3.313),(a,-.488,3.313),.069)
                g.bolt(a,-.442,3.063,.018)
            grip=x-s*1.146
            for zz in (.979,1.405):
                g.rod('black',(grip,-.304,zz),(grip,-.458,zz),.025)
            g.rod('steel',(grip,-.449,.941),(grip,-.449,1.444),.023)
            g.bolt(grip,-.454,.984)
            g.bolt(grip,-.454,1.397)
        _lamp(g,x,3.746)
    B('slate',(2.344,-.167,3.338),(7.424,.534,.13),.01)
    B('teal',(2.344,-.299,3.464),(7.608,.694,.137),.012)
    if g.mid:
        B('steel',(2.344,-.461,3.38),(7.419,.088,.06),.005)
        for i in range(4):
            B('slate',(2.344+(i-1.5)*2.359,-.21,3.297),(.098,.468,.184))
        for x in (-.654,5.289):_bollard(g,x)
    for side in (1,2,3):
        g.space(side)
        w=6.5 if side==2 else 7.
        _clad(g,-w,w,.415,3.974,panel=1.72)
        B('teal',(0,-.041,.88),(2*w,.12,.19))
        if side==2:
            _door(g,-3.922,1.322)
            _louvre(g,1.782,2.711,3.694,1.012)
            _lamp(g,-3.859,2.797)
        else:
            for xx in (-3.342,3.342):
                _window(g,xx,2.909,4.518,.92,5,False,False)
                _lamp(g,xx,2.066)
            if g.mid:
                for j in range(6):
                    B('slate',((j-2.5)*2.338,-.057,2.157),(.167,.179,3.676))
    g.space()
    # Continuous ridge, structural gable cheeks and two standing-seam slopes.
    for s in (-1,1):
        y=s*6.876
        g.solid('slate',[(-6.503,3.897),(6.503,3.897),(0,4.761)],y-.172,y+.172)
        g.beam('slate',(0,0,4.717),(s*6.883,0,3.845),14.813,.153,.012)
        for j in (-1,1):
            g.beam('teal',(0,j*7.369,4.723),(s*6.914,j*7.369,3.847),.136,.22,.012)
        if not g.fine:
            B('zinc',(s*6.849,0,3.767),(.285,14.832,.215),.015)
        if g.mid:
            for i in range(27 if g.fine else 15):
                y=-7.14+14.28*i/(26 if g.fine else 14)
                g.beam('zinc',(.066*s,y,4.793),(s*6.824,y,3.937),.046,.046,.004)
    B('zinc',(0,0,4.797),(.331,14.89,.13),.018)
    for side in (0,2):
        g.space(side)
        _louvre(g,0,4.162,2.166,.362)


def _shell(g):
    W,D,H = g.w,g.d,g.h
    B=g.box
    g.space()
    B('concrete',(0,0,.012),(W+.067,D+.064,.024),0)
    for side in range(4):
        g.space(side)
        w=W if side%2==0 else D
        if not (side==0 and g.kind=='garage'):
            # The shell only occupies the wall thickness. The inside of the
            # vehicle bay stays usable with a closed slab and real door jambs.
            B('concrete',(0,.076,.222),(w+.071,.315,.444),.012)
            B('slate',(0,.196,H*.5),(w-.157,.187,H-.055),.011)
            if g.mid:
                B('zinc',(0,-.042,.445),(w+.031,.141,.037),.005)
        for s in (-1,1):
            B('slate',(s*(w*.5-.074),-.004,H/2),(.20,.154,H),.009)
            if g.mid:
                B('teal',(s*(w*.5-.129),-.079,H*.54),(.047,.043,H*.907),.003)
    g.space()
    if g.kind!='store':
        z=H-.28
        B('slate',(0,0,z-.128),(W-.194,D-.19,.256),.008)
        B('zinc',(0,0,z-.008),(W-.303,D-.31,.054),.008)
        for i in range(4):
            g.space(i)
            w=W if i%2==0 else D
            B('slate',(0,.061,H-.221),(w+.108,.296,.454),.008)
            lap=.006 if i%2 else 0.
            B('aluminium',(0,.037,H+.027+lap),(w+.224,.39,.087),.009)
            if g.mid:
                B('teal',(0,-.099,H-.097),(w+.123,.086,.091),.005)
                for j in range(1,round(w/2.14)):
                    B('steel',((j/round(w/2.14)-.5)*w,.039,H+.038+lap),(.045,.41,.103),.004)
        g.space()
        if g.mid:
            for i in range(1,round(W/.656)):
                x=W*(i/round(W/.656)-.5)
                B('zinc',(x,0,z+.026),(.039,D-.4,.041),.005)


def _fan(g,x,y,z,size=1.):
    B=g.box
    n=40 if g.fine else 16
    k=size
    B('slate',(x,y,z+.083),(.658*k,.658*k,.246),.014)
    B('zinc',(x,y,z+.224),(.728*k,.728*k,.111),.012)
    if not g.mid:
        B('aluminium',(x,y,z+.352),(.639*k,.639*k,.229))
        return
    g.turned('grille',(x,y,z),Z,[(.257,.247*k),(.355,.271*k),(.47,.284*k)],n)
    g.turned('aluminium',(x,y,z),Z,[(.352,.383*k),(.383,.382*k),(.437,.357*k),
             (.507,.293*k),(.539,.22*k),(.546,.153*k)] if g.fine else [(.354,.379*k),(.408,.377*k),(.533,.233*k)],n)
    g.rod('slate',(x,y,z+.354),(x,y,z+.389),.392*k,n)
    if g.fine:
        # Guard follows the flared struts beneath the fan hood.
        for h in (.285,.3,.315,.33,.345):
            g.ring('steel',(x,y,z+h),Z,k*(.286+.029*(h-.272)/.094),.0037,36)
        for j in range(12):
            a=j*tau/12
            g.beam('steel',(x+.286*k*cos(a),y+.286*k*sin(a),z+.272),
                   (x+.315*k*cos(a),y+.315*k*sin(a),z+.366),.031,.017)
        for sx in (-1,1):
            for sy in (-1,1):
                xx,yy=x+.283*k*sx,y+.283*k*sy
                g.rod('steel',(xx,yy,z+.269),(xx,yy,z+.308),.019,6)


def _utilities(g):
    g.space()
    store = g.kind=='store'
    W,D,H=g.w,g.d,g.h
    B=g.box
    if store:
        for y in (-3.52,3.52):
            _fan(g,-2.831,y,4.328)
    else:
        for x in ((-6.36,4.023,5.556) if g.kind=='office' else BAYS):
            _fan(g,x,1.665,H-.28)
    for side in (1,3) if store else (2,):
        g.space(side)
        w=D if store else W
        for s in (-1,1):
            x=(w/2-.657)*s
            top=3.77 if store else H-.264
            d=.696 if store else .311
            if not g.mid:
                B('steel',(x,-.105,top/2),(.126,.295,top))
                continue
            g.rod('zinc',(x,-.184,.199),(x,-.184,top-.456),.068)
            g.rod('zinc',(x,-.184,top-.503),(x,-d,top-.191),.068)
            g.rod('zinc',(x,-d,top-.23),(x,-d,top+.017),.076)
            B('slate',(x,-d*.5,top),(.299,d+.277,.242),.013)
            g.rod('zinc',(x,-.184,.252),(x,-.349,.122),.066)
            for zz in (.51,1.918,top-.695):
                B('slate',(x,-.089,zz),(.11,.242,.066))
                g.rod('steel',(x,-.184,zz-.031),(x,-.184,zz+.031),.078)
            if g.fine:
                g.rod('black',(x,-.345,.125),(x,-.354,.117),.054)
                for zz in (.507,1.922,top-.692):
                    for sign in (-1,1):g.bolt(x+sign*.046,-.233,zz,.01)


def _impeller(g,centre,top=False):
    # Flush guard with individual ribs, spindle, swept blades and a rolled
    # edge. Align the same unit to either a roof curb or the rear elevation.
    p=V(centre)
    a,b,d=(X,Y,Z) if top else (X,Z,-Y)
    g.rod('grille',p-.024*d,p+.027*d,.306,28)
    g.rod('black',p+.021*d,p+.033*d,.267,32)
    g.rod('steel',p+.026*d,p+.079*d,.068,20)
    if not g.fine:
        return
    g.turned('aluminium',p,d,[(0.,.314),(.051,.311),(.077,.299),(.087,.286),
            (.081,.273),(.024,.261)],40,True)
    for j in range(6):
        theta=(j+.12)*tau/6
        radial=a*cos(theta)+b*sin(theta)
        forward=d.cross(radial)
        blade=(radial+forward*.242).normalized()
        g.box('slate',p+radial*.151+d*.041+forward*.028,(.206,.072,.024),.01,
              (blade,d.cross(blade),d))
    for j in range(8):
        q=a*cos(j*pi/4)+b*sin(j*pi/4)
        g.rod('steel',p+d*.074+q*.036,p+d*.074+q*.305,.006,7)
        g.rod('slate',p+d*.071+q*.284,p+d*.094+q*.284,.011,6)
    g.rod('aluminium',p+d*.068,p+d*.092,.048,24)
    for r in (.074,.103,.133,.163,.193,.223,.253,.281):
        g.ring('zinc',p+d*.079,d,r,.0041,36 if r>.165 else 28)


def _condenser(g,x,z):
    B = g.box
    if not g.mid:
        B('ivory',(x,-.28,z),(1.228,.578,.785))
        B('grille',(x-.182,-.566,z),(.594,.044,.58))
        return
    for s in (-1,1):
        xx=x+.416*s
        B('slate',(xx,-.047,z-.416),(.082,.186,.652))
        B('steel',(xx,-.365,z-.455),(.091,.653,.064))
        g.beam('zinc',(xx,-.109,z-.727),(xx,-.586,z-.466),.054,.058)
        for yy in (-.238,-.512):
            B('rubber',(xx,yy,z-.413),(.122,.099,.081))
            if g.fine:
                g.rod('steel',(xx+.019,yy,z-.508),(xx+.019,yy,z-.365),.015,6)
        for zz in (z-.642,z-.305):
            g.bolt(xx,-.14,zz)
    B('ivory',(x,-.37,z),(1.241,.447,.776),.022)
    B('aluminium',(x,-.363,z+.392),(1.286,.477,.046),.009)
    B('slate',(x,-.36,z-.362),(1.253,.469,.061),.011)
    _impeller(g,(x-.189,-.587,z))
    B('aluminium',(x+.389,-.59,z),(.404,.036,.688))
    B('ivory',(x+.39,-.605,z),(.386,.025,.674))
    B('teal',(x+.393,-.62,z+.238),(.22,.021,.057))
    if g.fine:
        for j in range(8):
            B('grille',(x+.402,-.62,z-.255+j*.031),(.208,.018,.013),.003)
        for side in (-1,1):
            for dz in (-.274,.286):
                g.bolt(x+.391+side*.161,-.616,z+dz,.008)
        for s in (-1,1):
            for i in range(8):
                B('grille',(x+.622*s,-.51+.039*i,z+.059),(.023,.019,.503),.005)
    for j in range(2):
        z1=z-.097-j*.126
        x1=x+.895+j*.125
        y=-.296-j*.083
        g.rod('copper',(x+.604,y,z1),(x1-.045,y,z1),.018)
        g.rod('steel',(x+.616,y,z1),(x+.692,y,z1),.035,6)
        g.rod('black',(x1-.062,y,z1),(x1,y,z1+.081),.03)
        g.rod('rubber',(x1,y,z1+.067),(x1,y,z+.166),.027)
        g.rod('black',(x1,y,z+.146),(x1,y+.057,z+.229),.031)
        g.rod('rubber',(x1,y+.046,z+.22),(x1,.051,z+.22),.027)
        g.rod('steel',(x1,-.089,z+.22),(x1,.094,z+.22),.059)


def _distribution(g,x,end,z):
    # Service isolation box, parallel conduits with swaged couplings, cable
    # drop, wall saddles and a separate low-level inspection hatch.
    B=g.box
    B('slate',(x,-.043,1.326),(1.264,.262,1.495),.019)
    B('ivory',(x,-.219,1.328),(1.168,.194,1.391),.015)
    B('teal',(x,-.317,1.885),(1.076,.037,.145))
    if not g.mid:
        return
    B('steel',(x,-.179,2.076),(1.338,.468,.055))
    B('black',(x,-.325,1.269),(.031,.044,1.038),.004)
    for s in (-1,1):
        B('steel',(x+s*.094,-.363,1.372),(.042,.105,.23))
        B('slate',(x+s*.273,-.324,1.635),(.28,.051,.122))
        for i in range(6):
            B('grille',(x+s*.266,-.321,.80+i*.036),(.341,.021,.018),.003)
        for h in (1.08,1.797):
            B('steel',(x+s*.569,-.314,h),(.063,.069,.122))
            g.bolt(x+s*.569,-.348,h)
        g.rod('slate',(x+s*.388,-.112,.012),(x+s*.388,-.112,.657),.047)
        g.rod('zinc',(x+s*.388,-.112,.476),(x+s*.388,-.112,.632),.061)
        if g.fine:
            for j,key in enumerate(('green','yellow','black')):
                g.rod(key,(x+s*.273+(j-1)*.069,-.343,1.635),
                     (x+s*.273+(j-1)*.069,-.367,1.635),.017,10)
    for j in range(2):
        z1=z+.117*j
        p=x+(1 if end>x else -1)*(.19-j*.14)
        step=.116 if end>x else -.116
        y=-.183
        g.rod('zinc',(p,y,2.053),(p,y,z1-.092),.031)
        g.rod('steel',(p,y,z1-.113),(p+step,y,z1),.036)
        g.rod('zinc',(p+step*.856,y,z1),(end,y,z1),.031)
        g.rod('steel',(end,y,z1),(end+step*.666,-.108,z1),.037)
        g.rod('steel',(end+step*.627,-.124,z1),(end+step*.627,.063,z1),.03)
        g.rod('black',(p,y,2.089),(p,y,2.153),.049)
        if g.fine:
            for i in range(3):
                q=p+(i+.605)*(end-p)/3
                g.rod('aluminium',(q-.031,y,z1),(q+.031,y,z1),.045)
    for i in range(4):
        q=x+(end-x)*(.135+i*.272)
        B('slate',(q,-.076,z+.068),(.065,.211,.324))
        if g.fine:
            for h in (z,z+.117):
                g.rod('steel',(q-.018,-.183,h),(q+.018,-.183,h),.041)
                g.bolt(q,-.22,h,.008)


def _roof_unit(g,x,y):
    B=g.box
    z=g.h-.28
    B('slate',(x,y,z+.057),(2.322,1.192,.164),.021)
    B('ivory',(x,y,z+.288),(2.14,1.037,.328),.014)
    if not g.mid:
        return
    B('steel',(x,y,z+.456),(2.237,1.083,.045),.009)
    for side in (-1,1):
        _impeller(g,(x+side*.518,y,z+.457),True)
        B('grille',(x,y+side*.523,z+.287),(1.95,.047,.222))
        for j in range(5 if g.fine else 2):
            B('zinc',(x,y+side*.542,z+.198+j*(.044 if g.fine else .165)),(1.96,.063,.014))
    for s in (-1,1):
        B('slate',(x+s*.842,y,z+.054),(.146,1.452,.146))
        if g.fine:
            for t in (-1,1):
                for u in (-1,1):
                    xx,yy=x+s*.84+u*.028,y+t*.655
                    g.rod('steel',(xx,yy,z+.112),(xx,yy,z+.148),.013,6)
    for j in range(2):
        yy=y-.231+j*.179
        g.rod('rubber',(x+1.03,yy,z+.288),(x+1.498,yy,z+.288),.054)
        g.rod('zinc',(x+1.074,yy,z+.288),(x+1.189,yy,z+.288),.068)
        g.rod('steel',(x+1.473,yy,z+.288),(x+1.604,yy,z+.161),.061)
        g.rod('slate',(x+1.591,yy,z-.036),(x+1.591,yy,z+.176),.059)
    B('steel',(x+1.592,y-.126,z+.060),(.292,.499,.131))


def _detail(g):
    B=g.box
    g.space(2)
    if g.kind=='office':
        _condenser(g,7.312,.915)
        _distribution(g,.065,3.358,3.593)
    if g.kind=='garage':
        _condenser(g,-9.246,1.298)
        _distribution(g,-5.45,-2.421,2.481)
    if g.kind=='store':
        _condenser(g,1.782,1.392)
        _distribution(g,4.442,5.754,3.147)
    g.space()
    if g.kind!='store':
        _roof_unit(g,-2.31 if g.kind=='office' else -8.606,1.715)
    if not g.mid:
        return
    g.space(0)
    if g.kind=='garage':
        # Track returns, side-mounted bearings and service lights are outside
        # the delivery envelope of the central through-opening.
        x = BAYS[1]
        g.rod('zinc',(x-2.642,.606,4.648),(x+2.642,.606,4.648),.185,32)
        for s in (-1,1):
            xx=x+s*2.488
            B('steel',(xx,.424,4.484),(.162,.878,.357),.011)
            g.rod('steel',(xx-.115,.606,4.648),(xx+.115,.606,4.648),.206,30)
            B('zinc',(xx,.119,2.225),(.193,.325,4.449))
            for j in range(4):
                yy=1.482+j*2.343
                B('steel',(x+s*2.624,yy,2.301),(.179,.151,4.583))
                B('yellow',(x+s*2.539,yy,.941),(.033,.157,.194))
            for j in range(2):
                yy=2.276+4.71*j
                B('slate',(x+s*1.627,yy,4.56),(.237,2.429,.116))
                B('light',(x+s*1.627,yy,4.504),(.174,2.38,.046))
    elif g.kind=='store':
        for s in (-1,1):
            xx=2.344+s*1.294
            B('slate',(xx,-.348,1.57),(.044,.093,3.025))
            for dz in (.36,1.512,2.74):
                B('steel',(xx,-.382,dz),(.189,.048,.122))
                g.rod('aluminium',(xx,-.411,dz-.077),(xx,-.411,dz+.077),.019)
                for a in (-1,1):g.bolt(xx+a*.068,-.401,dz,.013)
        for j in range(2):
            p=2.344+(j-.5)*.212
            B('zinc',(p,-.385,.277),(.062,.158,.18))
            g.rod('steel',(p,-.445,.044),(p,-.445,.432),.018)
    else:
        if g.fine:
            # Pier caps and ribs on the sheltered underside of the canopy.
            for s in (-1,1):
                xx=-2.1+s*2.888
                B('slate',(xx,-1.878,3.267),(.23,.235,.167),.009)
                for d in (-1,1):
                    g.bolt(xx+d*.066,-1.989,3.245,.015)
    if not g.fine:
        return
    g.space()
    if g.kind=='store':
        # Folded standing seams and two-part ridge cap clips.
        for i in range(11):
            yy=-6.82+i*1.364
            B('aluminium',(0,yy,4.813),(.371,.088,.131),.007)
            for s in (-1,1):
                g.rod('steel',(.124*s,yy,4.861),(.124*s,yy,4.896),.015,6)
        for s in (-1,1):
            for j in range(13):
                yy=(j-6)*1.183
                B('slate',(s*6.76,yy,3.686),(.451,.069,.102))
                g.beam('steel',(s*6.835,yy,3.718),(s*6.781,yy,3.911),.064,.056)
    else:
        # Narrow access route across standing seams, separate sleepers on
        # the roof surface, paired routing channels and metal cover laps.
        z=g.h-.28
        run=g.w-2.324
        for j in range(2):
            B('slate',(0,-.524+j*.647,z+.046),(run,.088,.095))
        n=int(run/.478)
        for i in range(n):
            xx=run*((i+.5)/n-.5)
            B('steel',(xx,-.2,z+.106),(run/n-.018,.917,.049))
            for j in range(3):
                B('zinc',(xx+.129*(j-1),-.201,z+.134),(.023,.895,.014),.002)
        for j in range(2):
            y=-.939-j*.13
            g.rod('zinc',(-run/2,y,z+.13),(run/2,y,z+.13),.046)
            for x in (-run/2,run/2):
                g.rod('slate',(x,y,z-.03),(x,y,z+.171),.066)
        for i in range(11):
            xx=run*(i/11-.45)
            B('slate',(xx,-1.011,z+.049),(.127,.467,.128))
            for y in (-.939,-1.069):
                g.rod('steel',(xx-.041,y,z+.13),(xx+.041,y,z+.13),.057,12)
    for side in range(4):
        g.space(side)
        width=g.w if side%2==0 else g.d
        for hand in (-1,1):
            x=hand*(width/2-.052)
            for j in range(7):
                g.bolt(x,-.081,.372+j*(g.h-.698)/6,.012)
            if not (side==0 and g.kind=='garage'):
                for j in range(1,6):
                    q=hand*(j-.5)*width/10
                    g.bolt(q,-.106,.444,.011)


def _store_finish(g):
    B=g.box
    g.space()
    for hand in (-1,1):
        # The open box gutter has hemmed edges, closing plates and a
        # retaining strap folded over each cantilevered hanger.
        B('slate',(hand*6.849,0,3.679),(.285,14.832,.04))
        for x in (6.718,6.98):
            B('zinc',(hand*x,0,3.773),(.025,14.832,.203))
            g.rod('zinc',(hand*x,-7.425,3.87),(hand*x,7.425,3.87),.019,14)
        for y in (-7.409,7.409):
            B('zinc',(hand*6.849,y,3.76),(.294,.037,.21))
        for j in range(13):
            y=(j-6)*1.183
            B('steel',(hand*6.992,y,3.754),(.033,.074,.238))
            B('steel',(hand*6.971,y,3.871),(.076,.074,.037))
            B('steel',(hand*6.907,y,3.644),(.196,.076,.029))
            g.turned('slate',(hand*7.002,y,3.724),X*hand,
                     [(0,.018),(.012,.018),(.014,.012),(.029,.012)],6)
        # Folded seam retainers follow the fall of each roof plane. Keep
        # the standing rib distinct from the fastening head at close range.
        axis=V((hand*6.758,0,-.856)).normalized()
        normal=axis.cross(Y*hand)
        for j in range(27):
            y=-7.14+14.28*j/26
            for t in (.164,.924):
                p=V((hand*.066,y,4.793))+axis*t*hypot(6.758,.856)
                B('zinc',p,(.097,.072,.067),.005,(axis,Y*hand,normal))
                g.turned('steel',p,normal,[(.027,.017),(.037,.017),(.039,.012),(.048,.012)],6)
    g.space(0)
    # Independent vertical keeper rods on the two folding leaves.
    for s in (-1,1):
        x=2.344+s*.342
        g.rod('steel',(x,-.423,.105),(x,-.423,3.086),.022,16)
        for h in (.174,.762,1.755,2.961):
            B('slate',(x,-.364,h),(.19,.123,.092),.008)
            g.rod('zinc',(x,-.423,h-.06),(x,-.423,h+.06),.039,16)
            for a in (-1,1):
                g.bolt(x+.071*a,-.425,h)
        g.rod('slate',(x,-.423,1.116),(x,-.423,1.254),.047,16)
        g.rod('zinc',(x,-.425,1.19),(x+s*.238,-.462,1.053),.022)
        g.rod('rubber',(x+s*.21,-.459,1.07),(x+s*.322,-.472,1.005),.029)
        B('steel',(x+s*.269,-.388,1.004),(.085,.176,.065))
        for z in (.089,3.113):
            B('slate',(x,-.378,z),(.125,.146,.123))
            g.bolt(x,-.449,z)


def build(root,mat,kind,lod=0):
    """Append one exterior kit to the supplied root, returning its meshes."""
    if kind not in SIZES or lod not in (0,1,2):
        raise ValueError('Expected office, garage or store and lod 0, 1 or 2')
    g=_Works(kind,lod)
    _shell(g)
    {'office':_office,'garage':_garage,'store':_store}[kind](g)
    _utilities(g)
    _detail(g)
    if kind=='store' and g.fine:
        _store_finish(g)
    return g.finish(root,mat)
