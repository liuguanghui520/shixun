# Project surface tools adapted from the 992 workflow.
import bpy, math, sys, os, json
from pathlib import Path
from math import sin, cos, sqrt, pi, exp, radians, atan2
from mathutils import Vector, Matrix
from collections import defaultdict
V=Vector
def mix(a,b,t):return a+(b-a)*t
def cl(t):return min(1,max(0,t))
def smooth(t):t=cl(t);return t*t*(3-2*t)
def rng(a,b,n):return [mix(a,b,i/n) for i in range(n+1)]
def bump(x,s):return exp(-((x/s)**2))
def profile(*keys):
    # Monotonic C1 cubic, for continuous automotive section transitions.
    xs,ys=zip(*keys)
    slopes=[(b-a)/(v-u) for a,b,u,v in zip(ys,ys[1:],xs,xs[1:])]
    d=[slopes[0]]+[2*a*b/(a+b) if a*b>0 else 0 for a,b in zip(slopes,slopes[1:])]+[slopes[-1]]
    from bisect import bisect_right
    def f(t):
        i=max(0,min(len(xs)-2,bisect_right(xs,t)-1))
        dx=xs[i+1]-xs[i];u=cl((t-xs[i])/dx)
        return mix(ys[i],ys[i+1],u*u*(3-2*u))+dx*u*(1-u)*(d[i]*(1-u)-d[i+1]*u)
    return f

def mat(name,rgb,metal=.0,rough=.36,coat=.0,em=0,alpha=1):
    if name in bpy.data.materials:return bpy.data.materials[name]
    m=bpy.data.materials.new(name);m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF')
    if isinstance(rgb,str):
        rgb=tuple((int(rgb[i:i+2],16)/255)**2.2 for i in (0,2,4))
    bs.inputs['Base Color'].default_value=(*rgb,1)
    bs.inputs['Metallic'].default_value=metal
    bs.inputs['Roughness'].default_value=rough
    bs.inputs['Coat Weight'].default_value=coat
    bs.inputs['Coat Roughness'].default_value=.109
    bs.inputs['Alpha'].default_value=alpha
    if alpha<1:m.surface_render_method='BLENDED';m.use_transparency_overlap=False
    if em:
        bs.inputs['Emission Color'].default_value=(*rgb,1)
        bs.inputs['Emission Strength'].default_value=em
    m.diffuse_color=(*rgb,alpha);m.metallic=metal;m.roughness=rough
    return m
def empty(name,loc=(0,0,0),parent=None):
    ob=bpy.data.objects.new(name,None)
    bpy.context.collection.objects.link(ob);ob.parent=parent;ob.location=loc
    ob.empty_display_type='PLAIN_AXES';ob.empty_display_size=.065
    return ob
body=None
batch={}
def mesh(name,m,pts,fs,p=None,uv=None,flat=False):
    p=p or body
    key=(name,m,p)
    vs,faces,uvs,shade,blocks=batch.setdefault(key,([],[],[],[],[]))
    n=len(vs); b=len(blocks)
    vs.extend(tuple(v) for v in pts)
    if uv is None:uv=[(v[0],v[2]) for v in pts]
    uvs.extend((x,y,b) for x,y in uv)
    blocks.append(len(pts))
    for f in fs:
        faces.append(tuple(n+i for i in f));shade.append(not flat)
def flush():
    bpy.context.view_layer.update()
    for (name,m,p),(vs,faces,uvs,shade,blocks) in batch.items():
        me=bpy.data.meshes.new(name)
        inv=p.matrix_world.inverted()
        me.from_pydata([inv@V(q) for q in vs],[],faces)
        me.materials.append(m);me.update()
        for poly,s in zip(me.polygons,shade):poly.use_smooth=s
        uv=me.uv_layers.new(name='UV0')
        side=math.ceil(sqrt(len(blocks)))
        for l in me.loops:
            x,y,b=uvs[l.vertex_index]
            uv.data[l.index].uv=((b%side+.01+.98*x)/side,(b//side+.01+.98*y)/side)
        ob=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(ob);ob.parent=p
    batch.clear()
def grid(name,m,U,T,fn,p=None,flip=False,flat=False):
    if type(U)==int:U=rng(0,1,U)
    if type(T)==int:T=rng(0,1,T)
    w=len(T);fs=[];vs=[];uv=[]
    for i,u in enumerate(U):
        for j,t in enumerate(T):
            vs.append(fn(u,t));uv.append((i/(len(U)-1),j/(w-1)))
            if i*j:
                k=i*w+j;f=(k-w-1,k-1,k,k-w);fs.append(f[::-1] if flip else f)
    mesh(name,m,vs,fs,p,uv,flat)
def line(name,m,pts,r=.003,p=None,n=6,closed=False):
    a=[V(q) for q in pts]
    if closed and (a[0]-a[-1]).length<.000001:a.pop()
    if len(a)<2:return
    u=None;frames=[]
    for i,q in enumerate(a):
        d=(a[(i+1)%len(a) if closed else min(i+1,len(a)-1)]-a[i-1 if closed else max(i-1,0)]).normalized()
        if u is None or abs(u.dot(d))>.99:u=d.orthogonal().normalized()
        u=(u-d*u.dot(d)).normalized();v=d.cross(u)
        frames.append((u,v))
    def vert(i,t):
        u,v=frames[i];return a[i]+r*(u*cos(2*pi*t)+v*sin(2*pi*t))
    grid(name,m,list(range(len(a)))+([0] if closed else []),n,vert,p,True)
    if not closed and r>=.008:
        for i in (0,len(a)-1):poly(name,m,[vert(i,j/n) for j in range(n)],p,i==0)
def blob(name,m,center,scale,p=None,n=24,k=12,rot=0):
    def pt(a,b):
        t=2*pi*a;q=(b-.5)*pi*.9999
        x=scale[0]*cos(t)*cos(q);y=scale[1]*sin(t)*cos(q);z=scale[2]*sin(q)
        return (center[0]+x,center[1]+y*cos(rot)-z*sin(rot),center[2]+z*cos(rot)+y*sin(rot))
    grid(name,m,n,k,pt,p)
def poly(name,m,pts,p=None,flip=False):
    vs=[V(a) for a in pts];c=sum(vs,V())/len(vs)
    fs=[(len(vs),i,(i+1)%len(vs)) for i in range(len(vs))]
    uv=[(.5+.49*cos(i*2*pi/len(vs)),.5+.49*sin(i*2*pi/len(vs))) for i in range(len(vs))]+[(.5,.5)]
    mesh(name,m,vs+[c],[f[::-1] if flip else f for f in fs],p,uv,True)
def fill(name,m,coords,p=None,flip=False):
    # Ribbon between ordered cross-sections
    grid(name,m,list(range(len(coords))),[0,1],lambda i,j:coords[i][j],p,flip)
def spline(points,k=6,closed=True):
    vs=[V(a) for a in points];N=len(vs);out=[]
    for i in range(N if closed else N-1):
        a,b,c,d=[vs[j%N if closed else min(N-1,max(0,j))] for j in (i-1,i,i+1,i+2)]
        for j in range(k):
            t=j/k;out.append(b+.5*t*((c-a)+t*((2*a-5*b+4*c-d)+t*(3*(b-c)+d-a))))
    if not closed:out.append(vs[-1])
    return out
def decal(name,m,coords,wrap,p=None,edge=0,edgemat=None,curved=True,flip=False):
    import mathutils.geometry as geom
    path=spline(coords) if curved else [V(a) for a in coords]
    path=[V((q.x,q.y,0)) for q in path]
    face=geom.tessellate_polygon([path])
    if face and not isinstance(face[0][0],int):face=[[path.index(q) for q in tri] for tri in face]
    verts=[wrap(q.x,q.y) for q in path]
    # Subdivide each triangle to follow compound panel curvature.
    vx=[];fs=[];uv=[]
    for ids in face:
        a,b,c=[path[i] for i in ids]
        cross=(b-a).cross(c-a).z
        if (cross<0)!=flip:b,c=c,b
        div=max(1,min(8,math.ceil(max((a-b).length,(b-c).length,(c-a).length)/.10)))
        start=len(vx)
        for i in range(div+1):
            for j in range(div+1-i):
                q=a+(b-a)*(i/div)+(c-a)*(j/div);vx.append(wrap(q.x,q.y));uv.append((i/div,j/div))
                idx=len(vx)-1
                if i:
                    l=idx-(div+2-i)
                    fs.append((l,idx,l+1))
                    if j:fs.append((l,idx-1,idx))
    mesh(name,m,vx,fs,p,uv)
    if edge:line(name+' outline',edgemat,verts,edge,p,closed=True)


def box(name,m,c,sz,b=.004,p=None,rot=(0,0,0),steps=3):
    from mathutils import Euler
    R=Euler(rot).to_matrix()
    a,h,t=[v*.5 for v in sz]
    b=min(b,min(a,h,t)*.96)
    # fillet patches sampled on a rounded cuboid
    dims=[a,h,t]
    for i in range(3):
        j,k=(i+1)%3,(i+2)%3
        def marks(r):
            return [(-r+b)-b*math.tan(pi/4*s/steps) for s in range(steps,-1,-1)]+[(r-b)+b*math.tan(pi/4*s/steps) for s in range(steps+1)] if b>0 else [-r,r]
        for sign in [-1,1]:
            def pt(u,v):
                x=V();x[i]=sign*dims[i];x[j]=u;x[k]=v
                q=V([min(d-b,max(b-d,w)) for d,w in zip(dims,x)])
                return V(c)+R@(q+(x-q).normalized()*b)
            grid(name,m,marks(dims[j]),marks(dims[k]),pt,p,sign<0)

def tube(name,m,a,b,r,p=None,n=20,cap=True):
    a=V(a);b=V(b);d=(b-a).normalized();u=d.orthogonal().normalized();v=d.cross(u)
    rings=[[origin+r*(u*cos(t)+v*sin(t)) for t in rng(0,2*pi,n)[:-1]] for origin in (a,b)]
    grid(name,m,list(range(n))+[0],[0,1],lambda i,j:rings[j][i],p)
    if cap:
        poly(name,m,rings[0],p,True);poly(name,m,rings[1],p)
def mark(name,m,words,c,size,p=None,angle=pi,weight=.00055,wide=1):
    f=bpy.data.curves.new(name,'FONT');f.body=words;f.align_x='CENTER';f.align_y='CENTER';f.size=size;f.space_character=1.15
    f.extrude=weight;f.resolution_u=5
    o=bpy.data.objects.new(name,f);bpy.context.collection.objects.link(o)
    bpy.context.view_layer.update()
    R=Matrix.Rotation(angle,3,'Z')@Matrix.Rotation(pi/2,3,'X')
    geo=o.to_mesh()
    mesh(name,m,[V(c)+R@V((v.co.x*wide,v.co.y,v.co.z)) for v in geo.vertices],[tuple(f.vertices) for f in geo.polygons],p,flat=True)
    o.to_mesh_clear();bpy.data.objects.remove(o,do_unlink=True);bpy.data.curves.remove(f)

def paints():
    global white,rub,dark,slot,chrome,gun,glass,sideglass,lens,light,amber,mirror,liner,ink
    white=mat('Paint_PearlWhite','F1F2EE',.15,.245,.62)
    rub=mat('Rubber_Seals','12151B',.03,.55)
    dark=mat('Trim_Satin','222831',.21,.34,.16)
    slot=mat('Intake_Shadow','07090B',.04,.65)
    chrome=mat('Reflector_Chrome','D8DDDF',.91,.166,.33)
    gun=mat('Graphite_Alloy','5A636C',.7,.29,.14)
    glass=mat('Glass_Laminated','223843',.23,.087,.66,alpha=.32)
    sideglass=mat('Glass_Side','203543',.16,.093,.65,alpha=.39)
    lens=mat('Lens_Crystal','7997AB',.30,.069,.86,alpha=.17)
    light=mat('Light_Head_On','DAF3FF',.17,.157,.32,2.45)
    amber=mat('Amber_Marker','FF800A',.18,.21,.37,.38)
    mirror=mat('Silver_Mirror','ABBFCB',.95,.071,.32)
    liner=mat('Liner_Inside','595B5F',.0,.82)
    ink=mat('Piano_Graphite','101417',.34,.18,.52)

