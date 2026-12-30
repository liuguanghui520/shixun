"""CSP plant island, metres. X east, Y north, Z up. Blender 4.3.
The caller supplies a root and a material lookup. No scene changes on import.
"""
from array import array
from math import pi, tau, sin, cos, sqrt, acos, hypot
from mathutils import Vector as V

X,Y,Z = V((1,0,0)), V((0,1,0)), V((0,0,1))
TANKS = ((-43.5,-5.5,0.), (-6.0,-5.5,0.))
EAVE, CROWN = 14.68, 16.04


def _az(t):
    return V((cos(t),sin(t),0))


def _poly(n,r=1.):
    return [(r*cos(i*tau/n),r*sin(i*tau/n)) for i in range(n)]


class _Mesh:
    def __init__(self):
        self.verts=[]
        self.faces=[]
        self.uv=array('f')
        self.soft=[]

    def face(self,indices,uv,smooth=False):
        self.faces.append(indices)
        self.uv.extend(uv)
        self.soft.append(smooth)

    def new(self,root,name,material):
        import bpy
        m=bpy.data.meshes.new(name)
        m.from_pydata(self.verts,[],self.faces)
        m.polygons.foreach_set('use_smooth',self.soft)
        u=m.uv_layers.new(name='UVMap')
        u.data.foreach_set('uv',self.uv)
        u.active_render=True
        m.materials.append(material)
        m.update()
        if any(self.soft):
            m.set_sharp_from_angle(angle=.76)
        ob=bpy.data.objects.new(name,m)
        bpy.context.collection.objects.link(ob)
        ob.parent=root
        return ob


class _Kit:
    def __init__(self,lod):
        self.lod=lod
        self.hi=lod==0
        self.mid=lod<2
        self.batch={}

    def n(self,*steps):
        return steps[self.lod]

    def emit(self,k,rows,soft=False,loop=False):
        # Oriented sections. Each row carries real contour coordinates for
        # the cap UV and strip length for non-planar bevels and bent tubes.
        if k not in self.batch:
            self.batch[k]=_Mesh()
        m=self.batch[k]
        start=len(m.verts)
        count=len(rows[0][1])
        along=0.
        for j in range(len(rows)+int(loop)):
            pts,profile=rows[j%len(rows)]
            index=len(m.verts)
            cur=start if j==len(rows) else index
            if cur==index:
                m.verts.extend(tuple(v) for v in pts)
            if j:
                last,old=rows[j-1]
                end=along+(pts[0]-last[0]).length
                u=0.
                for i in range(count):
                    z=(i+1)%count
                    v=u+(last[i]-last[z]).length
                    m.face((index-count+i,index-count+z,cur+z,cur+i),
                           (u,along,v,along,v,end,u,end),soft)
                    u=v
                along=end
        if loop:
            return
        for off,row,step in ((start,rows[0],-1),(index,rows[-1],1)):
            vs,uv=row
            if count==4:
                order=range(4) if step>0 else range(3,-1,-1)
                m.face(tuple(off+i for i in order),tuple(t for i in order for t in uv[i]))
            else:
                a=len(m.verts)
                m.verts.append(tuple(sum(vs,V((0,0,0)))/count))
                for i in range(count):
                    b=(i+step)%count
                    m.face((a,off+i,off+b),(0.,0.,*uv[i],*uv[b]))

    def box(self,k,p,size,rad=0.,basis=(X,Y,Z)):
        p=V(p)
        a,b,c=basis
        x,y,z=[d*.5 for d in size]
        r=min(x*.62,y*.62,z*.62,rad) if self.hi else 0.
        if r>0.:
            xy=[(x-r,y),(-x+r,y),(-x,y-r),(-x,-y+r),(-x+r,-y),(x-r,-y),(x,-y+r),(x,y-r)]
            xy1=[(u*(1-r*.67/x),v*(1-r*.67/y)) for u,v in xy]
            profiles=((-z,xy1),(r-z,xy),(z-r,xy),(z,xy1))
        else:
            xy=((x,y),(-x,y),(-x,-y),(x,-y))
            profiles=((-z,xy),(z,xy))
        self.emit(k,[([p+c*h+a*u+b*v for u,v in q],q) for h,q in profiles])

    def bar(self,k,a,b,w,d=None,ref=Z):
        a,b=V(a),V(b)
        direction=(b-a).normalized()
        if abs(direction.dot(ref))>.995:
            ref=Y if abs(direction.y)<.99 else X
        cross=ref.cross(direction).normalized()
        self.box(k,(a+b)*.5,(w,d or w,(b-a).length),0,(cross,direction.cross(cross),direction))

    def turn(self,k,p,axis,profile,n=16,loop=False):
        c=V(p)
        axis=V(axis).normalized()
        a=(X if abs(axis.x)<.8 else Y)
        a=(a-axis*a.dot(axis)).normalized()
        b=axis.cross(a)
        path=_poly(n)
        radial=[a*u+b*v for u,v in path]
        self.emit(k,[([c+h*axis+r*t for t in radial],[(u*r,v*r) for u,v in path])
                     for h,r in profile],True,loop)

    def rod(self,k,a,b,r,n=None):
        a,b=V(a),V(b)
        self.turn(k,a,b-a,[(0,r),((b-a).length,r)],n or self.n(12,7,5))

    def ring(self,k,c,r,t,h,n,axis=Z):
        self.turn(k,c,axis,[(-h*.5,r-t),(-h*.5,r),(h*.5,r),(h*.5,r-t)],n,True)

    def route(self,k,points,r,n=None,bend=0.):
        """Swept insulated line, with transported frames and tangent elbows."""
        pts=list(map(V,points))
        path=[pts[0]]
        for a,b,c in zip(pts,pts[1:],pts[2:]):
            e=(b-a).normalized()
            f=(c-b).normalized()
            rad=min(bend,.43*(b-a).length,.43*(c-b).length)
            if rad>0. and abs(e.dot(f))<.0001 and self.mid:
                for j in range(self.n(6,3,2)+1):
                    t=pi*.5*j/self.n(6,3,2)
                    path.append(b+rad*((sin(t)-1)*e+(1-cos(t))*f))
            else:
                path.append(b)
        path.append(pts[-1])
        strips=[]
        shape=_poly(n or self.n(14,8,5),r)
        for i,q in enumerate(path):
            u=(q-path[i-1]).normalized() if i else (path[1]-q).normalized()
            v=(path[i+1]-q).normalized() if i+1<len(path) else u
            w=(u+v).normalized()
            if not i:
                a=X if abs(w.x)<.8 else Y
            a=(a-w*w.dot(a)).normalized()
            b=w.cross(a)
            strips.append(([q+a*x+b*y for x,y in shape],shape))
        self.emit(k,strips,True)

    def done(self,root,mat):
        return [m.new(root,'CSP_Island_L%d_%s'%(self.lod,key),mat(key))
                for key,m in self.batch.items()]


def _fence(g,a,b,span=2.35,height=1.06):
    if not g.mid:
        return
    a,b=V(a),V(b)
    n=max(1,round((b-a).length/(span if g.hi else span*1.75)))
    for i in range(n+1):
        p=a.lerp(b,i/n)
        g.bar('yellow',p-Z*.09,p+Z*height,.061)
    for h in ((height,.52) if g.hi else (height,)):
        g.bar('yellow',a+Z*h,b+Z*h,.066)
    if g.hi:
        g.bar('steel',a,b,.09,.172)


def _stairs(g,c,direction):
    # Climb round the southern face, with two enlarged landing treads.
    B=g.box
    a0=-2.68 if direction>0 else -.46
    widths=[.318 if i not in (31,63) else 1.46 for i in range(96)]
    dz=(EAVE-.185)/96
    loc=lambda t,r,h:c+_az(t)*r+Z*h
    stations=[(a0,.185)]
    for i,w in enumerate(widths):
        stations.append((stations[-1][0]+direction*w/16.685,.185+dz*(i+1)))
    t1=stations[-1][0]
    def tread(t,r,h,w,d,th,k):
        a=_az(t)
        B(k,loc(t,r,h), (w,d,th),0,(a,Z.cross(a),Z))
    tread(a0,16.69,.095,1.56,1.76,.19,'concrete')
    tread(t1,16.11,EAVE-.085,2.74,1.65,.176,'slate')
    if g.hi:
        for i in range(96):
            t,h=stations[i+1]
            t=(t+stations[i][0])*.5
            tread(t,16.685,h-.043,1.285,widths[i]+.029,.086,'zinc')
            tread(t,16.685,h-.097,.225,widths[i]+.011,.18,'slate')
            if i in (0,30,31,62,63,95):
                tread(t,16.685,h+.004,1.29,.057,.02,'yellow')
    # In the distance the outside stringer is the entire stair flight.
    step=g.n(3,6,8)
    for rad in ((16.112,17.263) if g.hi else (16.68,)):
        for i in range(0,96,step):
            t,h=stations[i]
            t2,h2=stations[i+step]
            p=loc(t,rad,h-.014)
            q=loc(t2,rad,h2-.014)
            d=(q-p).normalized()
            g.bar('slate' if g.mid else 'zinc',p-.034*d,q+.034*d,.132 if g.hi else 1.26,.251)
    if not g.mid:
        return
    for i in range(0,96,6 if g.hi else 12):
        t,h=stations[i]
        if i:
            g.bar('steel',loc(t,15.87,h-.15),loc(t,17.31,h-.15),.143,.17)
            g.bar('steel',loc(t,15.85,max(.18,h-1.08)),loc(t,17.22,h-.172),.117)
    for rad in ((16.075,17.288) if g.hi else (17.288,)):
        for i in range(0,97,4 if g.hi else 8):
            t,h=stations[i]
            g.bar('yellow',loc(t,rad,h-.083),loc(t,rad,h+1.036),.06)
        for lift in ((.50,1.034) if g.hi else (1.034,)):
            # Follow both landings exactly.
            ids=sorted(set(range(0,97,4 if g.hi else 8))|{31,63})
            g.route('yellow',[loc(stations[i][0],rad,stations[i][1]+lift) for i in ids],.036,g.n(7,5,4))
    seg=g.n(120,60,24)
    gap=.065
    angles=[t1+gap+(tau-gap*2)*j/seg for j in range(seg+1)]
    for i,t in enumerate(angles):
        if i%(3 if g.hi else 2)==0 or i==seg:
            g.bar('yellow',loc(t,15.85,EAVE-.17),loc(t,15.85,EAVE+1.078),.059)
    for h in ((.54,1.07) if g.hi else (1.07,)):
        g.route('yellow',[loc(t,15.85,EAVE+h) for t in angles],.036,6 if g.hi else 4)


def _pump(g,p,colour):
    B=g.box
    n=g.n(28,12,7)
    B('slate',p+Z*.108,(1.72,1.72,.28),.041)
    if not g.mid:
        g.rod(colour,p,p+Z*2.834,.584,n)
        return
    g.turn('steel',p,Z,[(.195,.741),(.331,.741),(.362,.443),(.957,.443),(1.004,.639),(1.128,.639)],n)
    g.turn('enamel',p,Z,[(1.071,.603),(1.231,.606),(1.37,.529),(2.455,.529),(2.502,.578),(2.701,.575),(2.834,.426)],n)
    g.rod(colour,p+Z*2.26,p+Z*2.382,.556,n)
    B('slate',p+X*.563+Z*1.774,(.401,.594,.534),.043)
    g.rod('grille',p+Z*2.789,p+Z*2.854,.387,n)
    if g.hi:
        for i in range(22):
            a=_az(tau*i/22)
            B('enamel',p+a*.541+Z*1.818,(.094,.048,.846),0,(a,Z.cross(a),Z))
        for i in range(12):
            q=p+_az(tau*i/12)*.646
            g.rod('steel',q+Z*.304,q+Z*.394,.044,6)
        for j in range(-3,4):
            B('steel',p+X*(.09*j)+Z*2.857,(.024,2*sqrt(.15-(.09*j)**2),.037))


def _tank(g,idx):
    c=V(TANKS[idx])
    col='red' if idx==0 else 'teal'
    B=g.box
    n=g.n(160,72,28)
    def at(t,r,z):
        return c+_az(t)*r+Z*z
    g.turn('concrete',c,Z,[(0,16.482),(.672,16.482),(.765,16.34)] if g.mid else [(0,16.48),(.765,16.48)],n)
    if not g.hi:
        g.rod('steel',c-X*16.428+Z*.357,c-X*16.525+Z*.357,.129,8)
    profile=[(.731,15.876),(.89,15.975),(14.491,15.975),(14.665,15.874),(15.687,6.84),(CROWN,.99)]
    g.turn('jacket',c,Z,profile if g.mid else [(.731,15.975),(14.61,15.975),(CROWN,1.)],n)
    if g.mid:
        for h,r,w,k in ((.905,16.105,.315,'slate'),(1.179,16.062,.149,'steel'),
                       (13.311,16.044,.155,col),(14.535,16.135,.319,'steel')):
            g.ring(k,c+Z*h,r,.273,w,n)
        if g.hi:
            for j in range(1,12):
                h=1.144+j*1.057
                g.ring('aluminium',c+Z*h,16.016,.075,.046,n)
            for j in range(80):
                t=j*tau/80
                a=_az(t)
                B('aluminium',at(t,15.99,7.674),(.056,.047,12.978),0,(a,Z.cross(a),Z))
                if j%2==0:
                    g.bar('aluminium',at(t,1.464,16.014),at(t,6.855,15.699),.067,.075)
                    g.bar('aluminium',at(t,6.816,15.702),at(t,15.881,14.67),.075,.076)
                    g.rod('black',at(t,16.412,.357),at(t,16.51,.357),.143,10)
                    g.rod('steel',at(t,16.476,.357),at(t,16.525,.357),.118,10)
            for t in (-.37,pi+.37,.66,2.482):
                a=_az(t)
                g.rod('steel',at(t,16.147,.8),at(t,16.147,14.551),.106)
                for j in range(6):
                    B('slate',at(t,16.042,1+j*2.514),(.392,.236,.095),0,(a,Z.cross(a),Z))
        for a in (0.,pi,-pi*.5):
            p=at(a,10.58,15.029)
            g.rod('steel',p,p+Z*.454,.686,24 if g.hi else 10)
            g.rod('jacket',p+Z*.41,p+Z*.56,.869,24 if g.hi else 10)
        g.rod('zinc',c+Z*15.901,c+Z*16.393,1.141,g.n(42,12,8))
        g.rod('slate',c+Z*16.328,c+Z*16.502,1.272,g.n(42,12,8))
    if g.mid:
        g.ring(col,c+Z*12.569,16.048,.163,.888,n)
    else:
        g.rod(col,c+Z*12.04,c+Z*13.399,16.082,n)
    _stairs(g,c,1 if not idx else -1)
    # Common pump deck over roof penetrations, with ventilated motor heads.
    B('slate',c+V((0,9.376,15.859)),(10.254,5.145,.337),.052)
    for s in (-1,1):
        p=c+V((s*2.63,8.895,16.013))
        B('steel',p-Z*.659,(1.28,1.496,1.15))
        _pump(g,p,col)
        if g.mid:
            for y in (7.22,11.531):
                B('zinc',c+V((4.724*s,y,15.429)),(.235,.226,1.09))
            _fence(g,c+V((s*5.,6.943,16.013)),c+V((s*5.,11.856,16.013)))
    entry=2.16 if idx==0 else -2.16
    for a,b in ((-5.,entry-.714),(entry+.714,5.)):
        _fence(g,c+V((a,6.94,16.013)),c+V((b,6.94,16.013)))
    if g.mid:
        _roofwalk(g,c,idx)
    for i in range(2):
        y=13.913+2.242*i
        x=c.x+(-2.63 if i==0 else 2.63)
        zz=7.754+i*.827
        r=.342 if not i else .286
        # Go out over the lip before dropping onto the back gallery.
        path=[(x,3.464,16.677),(x,11.796,16.677),(x,11.796,zz),(x,y,zz)]
        g.route('jacket',path,r,g.n(20,8,5),.594)
        if g.mid:
            for yy in (4.18,5.26,9.974):
                g.rod(col,(x,yy,16.677),(x,yy+.166,16.677),r+.039)
            B('slate',(x,9.44,15.441),(.289,.32,1.974))
            B('steel',(x,9.44,16.327),(.932,.36,.196))


def _gallery(g):
    B=g.box
    for side in range(2):
        # Two-storey bent supports with longitudinal ties.
        n=10 if not side else 5
        def v(q,b,h):
            return V((-48.4+6.39*q,15.03+b,h)) if side==0 else V((15.51+b,8.94-q*5.74,h))
        for i in range(n+1):
            for s in (-1,1):
                q=v(i,s*1.866,0)
                B('concrete',q+Z*.386,(1.073,1.091,.772),.06)
                B('slate',q+Z*4.092,(.363,.35,7.174))
                if g.mid:
                    B('steel',q+Z*.793,(.681,.698,.137),.026)
                    g.bar('steel',v(i,1.865*s,5.812),v(i,s*.676,7.172),.174)
                    if i<n and i%3==0:
                        g.bar('zinc',v(i,s*1.869,1.136),v(i+1,s*1.869,6.362),.137)
                        g.bar('zinc',v(i,s*1.869,6.362),v(i+1,s*1.869,1.136),.137)
            g.bar('steel',v(i,-2.273,7.174),v(i,2.273,7.174),.503,.457)
            if g.mid:
                B('steel',v(i,1.122,7.864),(.624,.654,1.086))
        for s in (-1,1):
            g.bar('slate',v(0,s*1.861,6.72),v(n,s*1.861,6.72),.357,.687)
        if g.mid:
            g.bar('zinc',v(0,0,7.38),v(n,0,7.38),1.066,.177)
            if g.hi:
                g.bar('steel',v(0,-.195,5.65),v(n,-.195,5.65),.52,.263)
                for i in range(n):
                    g.bar('steel',v(i,-.19,5.638),v(i,-.19,7.404),.136)
            _fence(g,v(0,-.431,7.422),v(n,-.431,7.422),3.)
    for i in range(2):
        x=14.438+2.176*i
        zz=7.754+i*.827
        y=13.913+2.242*i
        delivery=-17.41 if not i else -20.09
        g.route('jacket',[(TANKS[0][0]+(-2.63 if not i else 2.63)-.166,y,zz),(x+.01,y,zz),(x+.01,delivery,zz),
                           (17.115 if not i else 22.13,delivery,zz)],.342 if not i else .286,g.n(20,8,5),.75)


def _fan(g,x,y):
    B=g.box
    c=V((x,y,17.53))
    n=g.n(64,24,12)
    # Induced-draft W bundles under each cell, with open blade clearance.
    B('grille',c-Z*.14,(9.43,10.92,.309),.036)
    if g.mid:
        for j in range(4):
            d=1 if j%2==0 else -1
            a=c+V((-4.56+j*2.28,0,-.231 if d>0 else -3.698))
            b=c+V((-4.56+(j+1)*2.28,0,-3.698 if d>0 else -.231))
            g.bar('grille',a,b,10.74,.179)
            for s in (-1,1):
                g.bar('aluminium',a+Y*5.31*s,b+Y*5.31*s,.173,.304)
            if g.hi:
                for i in range(1,13):
                    p=a.lerp(b,i/13)
                    g.bar('steel',p-Y*5.409,p+Y*5.409,.151,.153)
            if d>0:
                g.rod('jacket',b-Y*5.64,b+Y*5.64,.27)
                B('slate',b-Z*.258,(.423,10.605,.331))
    else:
        B('grille',c-Z*2.242,(9.074,10.742,4.32))
    if g.mid:
        g.turn('jacket',c,Z,[(-.043,4.322),(.157,4.404),(.304,4.244),(.978,4.151),
             (1.087,4.246),(1.117,4.036),(.306,3.983),(-.064,3.942)] if g.hi else
             [(-.092,4.362),(1.085,4.188),(1.085,3.979),(-.092,3.979)],n,True)
        g.rod('black',c-Z*.015,c+Z*.086,4.026,n)
        g.rod('steel',c,c+Z*1.221,.743,g.n(30,12,8))
        for j in range(8):
            a=_az(tau*j/8+.217)
            b=Z.cross(a)
            # A swept blade with chord taper and changing pitch.
            strips=[]
            for r,o,w,dz in ((.601,-.119,.225,.123),(1.593,-.086,.389,.097),
                              (3.555,.279,.357,.057),(3.881,.411,.307,.032)) if g.hi else ((.61,-.074,.234,.136),(3.833,.368,.352,.042)):
                p=c+a*r+b*o+Z*.592
                sec=[(-w,dz-.066),(w,-dz-.066),(w,-dz+.066),(-w,dz+.066)]
                strips.append(([p+b*u+Z*v for u,v in sec],sec))
            g.emit('aluminium',strips)
        B('slate',c+Z*1.208,(.327,10.797,.214),.024)
        B('teal',c+Z*1.389,(1.161,1.461,.603),.096)
        for s in (-1,1):
            B('steel',c+Y*s*4.811+Z*.544,(.355,.371,1.184))
        if g.hi:
            g.ring('steel',c+Z*1.087,4.269,.187,.089,n)
            for j in range(16):
                a=_az(j*tau/16)
                g.bar('zinc',c+a*4.475,c+a*4.188+Z*.973,.089)
    else:
        g.rod('jacket',c,c+Z*1.086,4.248,n)
        g.rod('grille',c+Z*1.053,c+Z*1.103,3.945,n)
        B('teal',c+Z*1.317,(1.161,1.461,.744))


def _hall(g):
    B=g.box
    # Steel-framed turbine house and lower operations wing.
    for x,y,w,d,h in ((41.5,6.,39.6,35.,13.23),(46.57,-16.47,28.55,10.341,7.36)):
        B('concrete',(x,y,.514),(w+.399,d+.402,1.028),.052)
        B('ivory',(x,y,(h+.752)/2),(w,d,h-.752),.131)
        B('slate',(x,y,h-.291),(w+.262,d+.267,.721),.042)
        B('teal',(x,y,h-.698),(w+.304,d+.289,.27))
        B('zinc',(x,y,h+.119),(w+.522,d+.52,.223),.052)
        for j in range(4):
            a=_az(pi*.5*j)
            b=Z.cross(a)
            half=(d if not j%2 else w)*.5
            length=w if not j%2 else d
            base=V((x,y,0))-b*half
            def wall(k,t,q,z,span,depth,H,r=0):
                B(k,base+a*t-b*q+Z*z,(span,depth,H),r,(a,b,Z))
            if h<10 and j==2:
                continue
            wall('slate',0,.075,h-2.351,length+.051,.21,2.237)
            wall('glass',0,.187,h-2.326,length-.896,.136,1.654)
            if g.mid:
                wall('steel',0,.174,h-3.309,length,.433,.138)
                wall('slate',0,.275,h-1.43,length+.116,.613,.18)
                n=round(length/2.14)
                for i in range(1,n):
                    wall('aluminium',(i/n-.5)*length,.232,h-2.342,.097,.165,1.808)
                for i in range(round(length/5.6)+1):
                    xx=(i/round(length/5.6)-.5)*(length-.39)
                    wall('slate',xx,.114,h*.49,.371,.359,h*.98,.028)
                    wall('teal',xx,.291,h*.544,.102,.04,h*.834)
                if g.hi:
                    wall('steel',0,.262,h-2.097,length-.693,.075,.069)
                    for i in range(round(length/.86)):
                        wall('ivory',(.5-(i+.5)/round(length/.86))*length,.018,(h-2.53)*.5,.064,.058,h-4.401)
                if (j in (1,3) or (h>10 and j==2)):
                    for i in range(1,round(length/5.6)+1):
                        t=length*((i-.5)/round(length/5.6)-.5)
                        bh=4.787 if h>10 else 1.843
                        z=1.497+.5*bh
                        wall('slate',t,.118,z,4.271,.32,bh+.286,.032)
                        wall('grille',t,.264,z,4.056,.154,bh,.011)
                        for u in range(g.n(18,5,1)):
                            wall('steel',t,.353,1.497+bh*(u+.5)/g.n(18,5,1),4.103,.21,.074)
                        if g.hi:
                            wall('aluminium',t,.388,z,.116,.162,bh)
    if not g.mid:
        B('slate',(41.5,23.775,11.8),(39.716,.613,.18))
    for x in (36.58,42.69,48.77,55.41):
        B('slate',(x,-21.77,2.062),(4.74,.543,4.124),.073)
        B('zinc',(x,-22.,1.899),(4.121,.229,3.788),.027)
        B('teal',(x,-22.126,1.36),(4.21,.182,.316))
        B('slate',(x,-22.37,4.182),(5.068,1.581,.254),.031)
        if g.mid:
            for j in range(g.n(16,5,1)):
                B('steel',(x,-22.129,(j+.5)*3.663/g.n(16,5,1)),(4.098,.044,.04))
            for j in range(4):
                B('glass',(x+.911*(j-1.5),-22.153,2.041),(.775,.082,.393),.044)
    for i in range(4):
        for j in range(2):
            _fan(g,27.25+9.5*i,-1.5+12.07*j)
    if g.mid:
        for i in range(5):
            x=22.5+9.5*i
            for y in (-7.105,4.536,16.282):
                B('slate',(x,y,15.383),(.384,.418,4.52))
            B('steel',(x,4.52,17.513),(.492,23.95,.488))
        for y in (-7.123,4.546,16.297):
            B('slate',(41.5,y,17.251),(38.498,.504,.688))
            _fence(g,(22.28,y,17.618),(60.75,y,17.618))
        for x in (22.465,60.534):
            _fence(g,(x,-7.29,17.684),(x,16.38,17.684))
        for x in (24.33,33.609,45.35,57.544):
            B('slate',(x,20.192,13.51),(5.343,3.786,.504),.08)
            B('ivory',(x,20.22,14.382),(4.746,3.298,1.491),.133)
            B('zinc',(x,20.225,15.119),(4.898,3.473,.172),.061)
            B('grille',(x,21.872,14.363),(4.33,.202,.93))


def _valve(g,p,axis,col):
    n=g.n(16,8,5)
    g.turn('steel',p,axis,[(-.514,.381),(-.392,.381),(-.354,.301),
                            (0.,.47),(.354,.301),(.392,.381),(.514,.381)],n)
    g.rod(col,p,p+Z*.624,.201,n)
    g.rod('steel',p+Z*.526,p+Z*.972,.076,n)
    if g.hi:
        g.ring(col,p+Z*.935,.39,.061,.061,22)
        for a in (X,Y):
            g.bar(col,p+Z*.938-a*.362,p+Z*.938+a*.362,.043)
    else:
        g.rod(col,p+Z*.88,p+Z*.958,.346,n)


def _exchange(g):
    B=g.box
    # Three vertical vessels on a common rack, drum, headers and steam bridge.
    B('concrete',(22.16,-20.516,.354),(16.84,12.297,.708),.14)
    for x in (14.617,19.622,24.626,29.634):
        for y in (-25.739,-15.422):
            B('slate',(x,y,8.78),(.462,.474,16.69))
            if g.mid:
                B('steel',(x,y,.799),(.956,.947,.235),.035)
                if x<29.:
                    for z in (1.,5.64,11.38):
                        g.bar('steel',(x,y,z),(x+5.004,y,z+4.63),.208)
                        if g.hi:g.bar('steel',(x,y,z+4.63),(x+5.004,y,z),.139)
        for z in (5.566,11.276,16.004):
            g.bar('steel',(x,-25.88,z),(x,-15.334,z),.442,.682)
    for z in (5.566,11.276,16.004):
        for s in (-1,1):
            y=-20.58+s*5.217
            B('slate',(22.08,y,z),(15.71,.57,.741))
            if g.mid:
                B('zinc',(22.08,y,z+.358),(15.841,1.901,.173))
                _fence(g,(14.226,y+s*.889,z+.429),(29.906,y+s*.889,z+.429))
        B('steel',(22.08,-20.412,z),(15.62,2.017,.577))
    n=g.n(40,16,8)
    for i in range(3):
        x=17.115+5.003*i
        p=V((x,-21.23,0))
        g.turn('jacket',p,Z,[(.675,1.017),(2.305,1.017),(3.122,1.793),(13.947,1.793),(14.822,1.239),(15.293,.651)] if g.mid else
                [(.675,1.543),(14.499,1.543),(15.293,.558)],n)
        g.rod('steel',p+Z*14.75,p+Z*17.598,.442,g.n(20,9,5))
        if g.mid:
            for h in (3.54,7.737,9.16,13.256):
                g.ring('steel',p+Z*h,1.885,.13,.215,n)
            g.route('jacket',[(x,-21.199,12.83),(x,-17.41,12.83),(x,-17.41,3.22),
                              (x,-21.35,3.22)],.293,g.n(14,8,5),.77)
            g.route('jacket',[(x,-21.411,8.87),(x,-24.139,8.87),(x,-24.139,4.099),
                              (x,-21.115,4.099)],.32,g.n(16,8,5),.734)
            _valve(g,V((x,-23.437,8.87)),Y,'red' if i==0 else 'teal')
        if g.hi:
            for j in range(7):
                g.ring('aluminium',p+Z*(4.097+j*1.466),1.819,.105,.049,n)
    barrel=1.346 if g.mid else 1.406
    g.turn('jacket',(22.12,-21.23,17.922),X,[(-7.53,.407),(-7.063,1.099),(-6.337,barrel),
           (6.337,barrel),(7.063,1.099),(7.53,.407)],n)
    for x in (16.13,27.65):
        B('slate',(x,-21.23,16.602),(1.06,2.324,1.127))
    g.route('jacket',[(26.,-21.23,17.922),(26.,-12.646,17.922),
                       (26.,-12.646,9.183),(26.,-10.915,9.183)],.61,g.n(26,10,6),1.32)
    if g.mid:
        for x in (16.66,20.37,23.868,27.28):
            g.ring('steel',(x,-21.23,17.922),1.406,.152,.138,n,X)
        for y in (-19.04,-17.322,-14.616):
            g.rod('steel',(26,y,17.922),(26,y+.193,17.922),.729)


def _flange(g,c,axis,r):
    if not g.hi:
        return
    u=Z.cross(axis).normalized() if abs(axis.z)<.9 else X
    v=axis.cross(u)
    g.turn('steel',c,axis,[(-.14,r*1.10),(-.118,r*1.38),(-.016,r*1.38),
                           (0,r*1.21),(.016,r*1.38),(.118,r*1.38),(.14,r*1.1)],18)
    g.rod('slate',c-axis*.013,c+axis*.013,r*1.298,18)
    for i in range(8):
        a=tau*i/8+.187
        p=c+(cos(a)*u+sin(a)*v)*(r*1.221)
        g.rod('zinc',p-axis*.166,p+axis*.18,.072*r,6)


def _roofwalk(g,c,idx):
    B=g.box
    s=1 if idx==0 else -1
    # Start on the outer stair landing, then bypass the crown vent.
    p=c+V((s*11.91,-10.321,14.841))
    q=c+V((s*2.16,-1.876,16.126))
    end=c+V((s*2.16,7.178,15.999))
    B('slate',q,(1.736,1.712,.191),.026)
    for a,b in ((p,q),(q,end)):
        along=(b-a).normalized()
        side=Z.cross(along).normalized()
        g.bar('steel',a,b,1.288,.17)
        if g.hi:
            for i in range(1,26):
                pt=a.lerp(b,i/26)+Z*.086
                g.bar('zinc',pt-side*.632,pt+side*.632,.049,.035)
            for i in range(5):
                v=a.lerp(b,(i+.36)/5)
                g.bar('slate',v-Z*.356,v-Z*.052,.424,.219)
        for d in (-1,1):
            h=side*.605*d
            _fence(g,a+h+Z*.074,b+h+Z*.074,2.224,1.046)
    for a,b in ((-5.,-3.17),(-2.113,2.113),(3.17,5.)):
        _fence(g,c+V((a,11.823,16.013)),c+V((b,11.823,16.013)))
    if not g.hi:
        return
    for x in (-2.63,2.63):
        for y in (5.865,10.724):
            _flange(g,c+V((x,y+5.5,16.677)),Y,.342 if x<0 else .286)
        B('steel',c+V((x,11.74,16.244)),(1.209,.864,.481),.036)
        for z in (10.055,13.865):
            p=c+V((x,17.296,z))
            B('steel',p-Y*.862,(.634,1.735,.174),.027)
            B('slate',p-Y*1.597,(.814,.325,.686),.071)
            g.rod('aluminium',p-Z*.133,p+Z*.139,.411)
            g.bar('slate',p-Y*1.666-Z*1.002,p-Y*.196,.119)
        # Motor isolator and conduit, tied to the service deck.
        p=c+V((x+.894,8.798,16.046))
        g.route('rubber',[p+X*.59,p+X*.59+Z*1.218,p+X*.27+Z*1.746,p-X*.32+Z*1.746],.049,8)
        B('ivory',p+X*.571+Z*.993,(.379,.234,.436),.037)
        B('slate',p+X*.571-Y*.118+Z*1.019,(.292,.032,.231))
        g.rod('green',p+X*.571-Y*.118+Z*1.036,p+X*.571-Y*.178+Z*1.036,.062,8)
    for a in (0.,pi,-pi*.5):
        pt=c+_az(a)*10.58+Z*15.58
        for j in range(10):
            q=pt+_az(j*tau/10)*.727
            g.rod('steel',q-Z*.093,q+Z*.064,.039,6)
        g.route('steel',[pt-X*.23,pt-X*.23+Z*.14,pt+X*.23+Z*.14,pt+X*.23],.042,9,.069)
    for j in range(6):
        p=c+_az(tau*j/6)*1.012+Z*16.474
        g.rod('steel',p,p+Z*.12,.065,6)
    g.turn('jacket',c,Z,[(16.446,.628),(16.695,.625),(16.762,.941),(16.966,.963),(17.22,.319)],32)
    g.rod('grille',c+Z*16.529,c+Z*16.71,.71,28)
    # Side access covers above the foundation, independent of the top-pump headers.
    for a in ((-2.17,-1.092) if not idx else (-.956,-2.061)):
        d=_az(a)
        p=c+15.917*d+Z*2.356
        g.turn('jacket',p,d,[(-.091,.996),(.21,.974),(.307,.758),(.54,.758)],32)
        _flange(g,p+d*.51,d,.688)
        g.rod('slate',p+d*.561,p+d*.674,.739,32)
        g.rod('aluminium',p+d*.643,p+d*.699,.638,32)
        for j in range(2):
            q=p+d*.655+Z*(j-.5)*.519
            t=Z.cross(d)*.253
            g.route('steel',[q-t,q+d*.19-t,q+d*.19+t,q+t],.044,8,.056)


def _supply(g):
    """Small plant-side circulation skid, low insulated return, supports."""
    B=g.box
    # Walkable space above grade between the tanks; the bend comes down
    # beyond the spiral stair envelopes. Separate hot and cold circuits.
    for j in range(2):
        x=-25.741+1.824*j
        y=-24.538-2.263*j
        z=1.591+.31*j
        z0=4.882+j*.269
        colour=('red','teal')[j]
        r=.285-.042*j
        points=[(x,13.913+2.242*j,7.754+j*.827),(x,13.913+2.242*j,z0),
                (x,-21.52,z0),(x,y,z0),(x,y,z), (11.08+1.516*j,y,z),
                (11.08+1.516*j,-22.939-1.135*j,z),(17.166,-22.939-1.135*j,z)]
        # The last riser lands on a nozzle of the first exchange vessel.
        points.extend([(17.166,-22.939-1.135*j,3.174+j*.916),
                       (17.166,-21.25,3.174+j*.916)])
        g.route('jacket',points,r,g.n(18,8,5),.628)
        if g.mid:
            for q in (-20.21,-13.67,-5.46,2.371,7.66):
                g.rod(colour,(x,q,z0),(x,q+.213,z0),r+.031)
            for q in (-20.742,-14.761,4.654,9.446):
                g.rod(colour,(q,y,z),(q+.218,y,z),r+.031)
            for u in (-16.78,-3.89):
                _valve(g,V((u,y,z)),X,colour)
                for s in (-1,1):
                    _flange(g,V((u+s*.611,y,z)),X,r)
            for q in (-21.212,-12.774,2.687,9.832):
                _flange(g,V((q,y,z)),X,r)
            _flange(g,V((x,y,3.439)),Z,r)
        # Two independent vertical pump bases, outlets aligned with headers.
        p=V((-10.704+2.844*j,y,z))
        B('concrete',(p.x,p.y,.387),(2.422,2.043,.774),.083)
        B('slate',(p.x,p.y,1.023),(1.54,1.286,.633),.042)
        B('steel',(p.x,p.y,(1.123+z)*.5),(.753,.83,z-.754),.04)
        if not g.mid:
            g.rod('enamel',p-Z*.532,p+Z*2.403,.561,7)
            continue
        n=g.n(30,10,7)
        g.turn('enamel',p,Z,[(-.464,.498),(-.392,.708),(-.072,.76),
              (.242,.726),(.462,.449),(.617,.471)],n)
        g.turn('steel',p,Z,[(.52,.504),(.652,.52),(.703,.321),(.994,.321),(1.094,.492)],n)
        g.turn('teal',p,Z,[(1.031,.531),(1.217,.537),(1.272,.449),
              (2.124,.449),(2.187,.529),(2.383,.529),(2.447,.381)],n)
        g.rod('grille',p+Z*2.426,p+Z*2.463,.369,n)
        for s in (-1,1):
            _flange(g,p+X*.928*s,X,r)
        B('slate',p-Y*.476+Z*1.667,(.461,.27,.504),.034)
        if g.hi:
            for t in range(18):
                a=_az(t*tau/18)
                B('enamel',p+a*.458+Z*1.693,(.119,.059,.816),0,(a,Z.cross(a),Z))
            for t in range(12):
                a=_az(t*tau/12)
                g.rod('steel',p+a*.638-Z*.464,p+a*.638-Z*.304,.046,6)
            # Gauge body, bezel, blank dial and angled indicator.
            q=p+1.626*X+Z*.987
            g.rod('steel',q-Z*.866,q,.066)
            g.rod('slate',q+Y*.125,q-Y*.062,.271,28)
            g.rod('ivory',q-Y*.057,q-Y*.086,.207,26)
            g.bar('red',q-Y*.086,q-Y*.086+X*.107+Z*.111,.028)
            g.rod('slate',q-Y*.085,q-Y*.107,.042,10)
            g.route('steel',[p-1.526*X,p-1.526*X+Z*.742,p-1.23*X+Z*.742,
                             p-1.23*X-Y*.818+Z*.742,p-1.23*X-Y*.818-Z*.11,p-Y*.644-Z*.11],.083,10,.151)
    for i in range(6):
        y=-20.922+6.407*i
        B('concrete',(-24.83,y,.324),(3.679,1.094,.648),.066)
        for x in (-26.301,-23.346):
            B('slate',(x,y,2.596),(.276,.279,4.284))
            if g.mid:
                g.bar('steel',(x,y,3.186),((x-24.824)*.5,y,4.533),.16)
        B('steel',(-24.824,y,4.417),(3.622,.361,.547))
        B('steel',(-23.917,y,4.848),(.664,.371,.405))
    for x in (-23.23,-18.672,-13.688,-5.21,.27,5.672,10.12):
        B('concrete',(x,-25.65,.524),(.838,3.665,1.048),.055)
        B('slate',(x,-25.665,1.153),(.549,3.48,.475))
        B('steel',(x,-26.797,1.51),(.507,.806,.516))
        if g.hi:
            for j in range(2):
                y=-24.538-2.263*j
                z=1.591+.31*j
                g.rod('steel',(x-.146,y,z),(x+.146,y,z),.33-j*.038,20)
                for s in (-1,1):
                    B('steel',(x,y+s*.314,z-.19),(.239,.074,.414))
    if g.mid:
        # Fine-bore take-off and drain return to the adjacent service frame.
        for i in range(2):
            y=-24.538-2.263*i
            z=1.591+i*.31
            g.route('zinc',[(-19.356,y,z),(-19.356,y-.646,z),
                    (-19.356,y-.646,z+.588),(-14.932,y-.646,z+.588),
                    (-14.932,y-.646,z),(-14.932,y,z)],.096,g.n(12,6,5),.22)
            x=-16.542
            g.rod('steel',(x,y-.646,z+.561),(x,y-.646,z+.86),.109)
            g.rod('yellow',(x,y-.646,z+.799),(x,y-.646,z+.897),.22)


def _chiller(g):
    B=g.box
    # Lower distribution and condensate headers connecting both fan banks.
    g.rod('jacket',(23.627,-8.766,14.155),(59.542,-8.766,14.155),.514,g.n(28,12,6))
    for x in (27.25,36.75,46.25,55.75):
        B('slate',(x,-8.766,13.661),(.582,1.573,.66))
        if g.mid:
            for d in (-2.28,2.28):
                a=x+d
                g.route('jacket',[(a,-8.766,14.155),(a,-7.111,13.832),(a,-6.57,13.832)],.263,g.n(20,8,6))
                g.rod('jacket',(a,3.994,13.832),(a,5.092,13.832),.261,g.n(16,8,5))
                g.rod('slate',(a,4.108,13.832),(a,4.491,13.832),.353)
                _flange(g,V((a,-7.446,13.897)),Y,.262)
                if g.hi:
                    g.rod('steel',(a-.194,-8.766,14.155),(a+.201,-8.766,14.155),.563,24)
            _flange(g,V((x+.851,-8.766,14.155)),X,.525)
    for x in (31.95,50.92):
        g.route('jacket',[(x,-8.766,14.155),(x,-10.245,14.155),(x,-10.245,12.6)],.56,g.n(22,9,6),.673)
        B('slate',(x,-10.253,13.507),(1.733,1.662,.242),.064)
    if g.hi:
        for i in range(4):
            for j in range(2):
                o=V((27.25+9.5*i,-1.5+12.07*j,17.53))
                # Deck tie-downs, reduction case, fan bridge, gearbox cover.
                for a in (-.469,.469):
                    B('steel',o+X*a+Z*1.184,(.116,9.821,.138))
                for s in (-1,1):
                    B('zinc',o+Y*s*4.811+Z*1.131,(1.179,.471,.209),.019)
                    B('slate',o+Y*s*4.89+Z*.577,(1.327,.127,1.077))
                    for j2 in range(7):
                        B('enamel',o+V((s*.59,(j2-3)*.156,1.45)),(.081,.069,.34))
                g.rod('slate',o+Z*1.602,o+Z*1.797,.365,20)
                for q in range(8):
                    a=_az(q*tau/8)*.735
                    g.rod('steel',o+a+Z*.89,o+a+Z*1.043,.077,6)
                for q in range(16):
                    a=_az(q*tau/16)*4.14
                    g.rod('steel',o+a+Z*1.104,o+a+Z*1.194,.052,6)
    # Annex roof extraction units. Pairs of rectangular exhaust silencers.
    for x in (36.181,52.41):
        B('slate',(x,-15.925,7.727),(6.791,4.063,.548),.087)
        B('ivory',(x,-15.925,8.756),(6.316,3.78,1.617),.094)
        B('steel',(x,-15.925,9.527),(6.536,3.966,.197),.047)
        B('grille',(x,-17.835,8.71),(5.759,.218,1.195),.019)
        if g.mid:
            for t in range(8):
                B('zinc',(x,-17.943,8.231+t*.137),(5.782,.128,.058))
            for u in (-2.935,0.,2.935):
                B('slate',(x+u,-17.937,8.707),(.124,.243,1.347))
            for u in (-1.368,1.368):
                B('zinc',(x+u,-12.281,8.633),(1.917,3.869,1.083),.115)
                if g.hi:
                    for t in range(3):
                        B('steel',(x+u,-11.756-t*.976,8.633),(2.017,.149,1.179),.025)
                    for t in range(7):
                        B('aluminium',(x+u,-12.912+(t-3)*.158,9.169),(1.776,.059,.068))
    for x in (32.98,39.719,45.708,51.786,58.526):
        B('slate',(x,-21.938,2.37),(.358,.647,4.691),.04)
        if g.mid:
            B('slate',(x,-22.277,3.586),(.577,.463,.205),.039)
            B('light',(x,-22.331,3.449),(.498,.305,.104),.026)
            for a in (-1,1):
                p=V((x+a*.309,-23.111,0))
                B('slate',p+Z*.085,(.353,.35,.17),.023)
                g.rod('yellow',p+Z*.13,p+Z*1.183,.129)
                g.rod('black',p+Z*.671,p+Z*.838,.137)
                if g.hi:
                    g.rod('black',p+Z*.998,p+Z*1.114,.135)
                    for t in (-1,1):
                        g.rod('zinc',p+X*.129*t-Y*.117+Z*.112,p+X*.129*t-Y*.117+Z*.21,.028,6)
    for x in (22.38,60.473):
        for y in (-10.651,22.752):
            k=-1 if x<40. else 1
            u=21.497 if k<0 else 61.644
            g.rod('zinc',(u,y,.269),(u,y,13.294),.187,g.n(16,8,6))
            B('slate',(u,y,13.185),(.459,.641,.488),.053)
            if g.mid:
                for z in (1.01,4.01,7.418,10.452,12.682):
                    B('slate',(u-.126*k,y,z),(.594,.149,.122))
                    g.rod('steel',(u,y,z-.112),(u,y,z+.112),.206,16)
            g.rod('zinc',(u,y,.554),(u+.312*k,y,.195),.194,12)
    for x in (24.51,58.68):
        if g.mid:
            g.rod('steel',(x,23.811,.134),(x,23.811,13.282),.151)
            for h in (1.379,5.32,8.936,12.646):
                B('slate',(x,23.649,h),(.162,.485,.102))
            B('slate',(x,23.728,13.326),(.431,.492,.498),.029)


def _access(g):
    """Two parallel flights per exchanger level with intermediate landings."""
    B=g.box
    B('concrete',(30.813,-22.858,.324),(2.761,7.841,.648),.043)
    for x in (29.882,32.067):
        for y in (-26.403,-19.571):
            B('slate',(x,y,8.523),(.194,.205,15.972))
    floors=(.73,5.995,11.705,16.433)
    for k,h in enumerate(floors):
        B('zinc',(30.819,-25.703,h-.082),(2.671,1.504,.167))
        if g.mid and k:
            _fence(g,(29.56,-26.435,h),(32.116,-26.435,h),1.3)
        if k==3:
            break
        dz=.5*(floors[k+1]-h)
        B('steel',(30.819,-19.986,h+dz-.11),(2.654,1.377,.23))
        if g.mid:
            _fence(g,(29.612,-19.337,h+dz),(32.122,-19.337,h+dz),1.4)
        for j in (0,1):
            x=30.371+1.133*j
            a=V((x,-25.075 if not j else -20.577,h+j*dz))
            b=V((x,-20.577 if not j else -25.075,h+(j+1)*dz))
            if g.hi:
                n=round(dz/.16)
                for i in range(n):
                    q=a.lerp(b,(i+.5)/n)+Z*(dz*.5/n-.049)
                    B('zinc',q,(1.024,4.72/n,.098))
                    if not i or i==n-1:
                        B('yellow',q+Z*.051,(1.028,.066,.04))
                for d in (-.457,.457):
                    g.bar('slate',a+X*d,b+X*d,.127,.231)
            else:
                g.bar('steel',a,b,1.047,.217)
            for d in (-.466,.466):
                _fence(g,a+X*d,b+X*d,1.797,1.02)
    if not g.mid:
        return
    # Gland boxes and pipe collars along the gallery. Light stanchions
    # are represented by luminaires only; the scene owns the lights.
    for i in range(11):
        x=-48.4+6.39*i
        for j in (0,1):
            if i==0 or (j==1 and i==1) or (i==10 and not j):
                continue
            y=13.913+2.242*j
            z=7.754+j*.827
            B('slate',(x,y,z-.317),(.513,.864,.184))
            if g.hi:
                g.rod('steel',(x-.162,y,z),(x+.162,y,z),.416-.061*j,18)
                for s in (-1,1):
                    B('zinc',(x,y+s*(.358-j*.04),z-.186),(.226,.073,.423))
                if i in (1,4,8):
                    _flange(g,V((x+1.429,y,z)),X,.342 if not j else .286)
        if i%2==0:
            B('slate',(x,15.442,8.981),(.137,.145,3.236))
            B('slate',(x,15.223,10.554),(.548,.728,.18),.038)
            B('light',(x,15.135,10.45),(.472,.531,.078))
    for y in (-25.645,-15.445):
        for x in (14.621,19.628,24.631,29.635):
            for z in (5.286,10.972,15.622):
                B('slate',(x,y-.269,z),(.611,.158,.697))
                if g.hi:
                    for u in (-.205,.205):
                        for v in (-.215,.215):
                            g.rod('zinc',(x+u,y-.299,z+v),(x+u,y-.409,z+v),.053,6)
    if g.hi:
        for x in (17.115,22.118,27.121):
            _flange(g,V((x,-24.139,7.19)),Z,.32)
            _flange(g,V((x,-24.139,5.132)),Z,.32)
            _flange(g,V((x,-17.41,8.896)),Z,.293)
            for h in (5.902,11.645,16.342):
                for i in range(11):
                    B('steel',(x+(i-5)*.457,-25.797,h+.126),(.091,1.841,.052))
        for i in range(4):
            for j in range(3):
                q=V((16.13+i*3.76,-21.23,19.19))
                if j==0:
                    g.rod('steel',q,q+Z*.129,.175,16)
                else:
                    B('slate',q+Y*((j-1.5)*.535),(.851,.072,.173))


def build(root,mat,lod=0):
    """Link this LOD in the caller's collection. The island is static."""
    if lod not in (0,1,2):
        raise ValueError('Expected LOD 0, 1 or 2')
    g=_Kit(lod)
    for i in range(2):
        _tank(g,i)
    _gallery(g)
    _exchange(g)
    _hall(g)
    _supply(g)
    _chiller(g)
    _access(g)
    return g.done(root,mat)
