"""Assemble the Cinema SC34 scatter pack, keeping the inherited field and mineral map."""
import os
for k in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","OMP_NUM_THREADS"): os.environ[k]="1"
import hashlib, json, math, random, struct
from pathlib import Path
import numpy as np
from scipy.spatial import ConvexHull, HalfspaceIntersection

root=Path(__file__).resolve().parents[1]
sin,cos,pi=math.sin,math.cos,math.pi
Y=np.array((0.,1.,0.))
def polar(a):return np.array([cos(a),0,sin(a)])
def unit(v):return v/max(np.linalg.norm(v),1e-14)
def tone(rgb):return np.array(rgb,dtype=float)/255.
def halves(a):
    # A positive support distance on every face puts the origin strictly inside.
    h=np.asarray(a)
    v=HalfspaceIntersection(h,np.zeros(3)).intersections
    return v,ConvexHull(v)

def abrade(faces,seed,amount,lower):
    # Limit each cut by the closest unrelated vertex. Opposite faces keep
    # their original direction. Second-order bevels soften the ridgeline.
    v,_=halves(faces)
    d=np.asarray(faces)
    s=v@d[:,:3].T+d[:,3]
    mask=np.abs(s)<1e-7
    contacts=mask.astype(int).T@mask
    new=[]
    for i,j in np.argwhere(np.triu(contacts>=2,1)):
        ridge=mask[:,i]&mask[:,j]
        if np.max(v[ridge,1])<lower:continue
        rnd=random.Random(seed+i*113+j)
        k=rnd.uniform(.31,.69)
        plane=d[i]*k+d[j]*(1.-k)
        margin=-np.max((v[~ridge]@plane[:3])+plane[3])
        plane[3]+=min(amount*rnd.uniform(.42,1.24),.39*margin)
        if margin>2.75e-3:new.append(plane)
    return [*faces,*new]

class Geometry:
    def __init__(self):self.xyz=[];self.col=[];self.norm=[];self.tri=[]
    def vertex(self,p,n,color,kind):
        self.xyz.append(p);self.col.append((*color,kind));self.norm.append(n)
    def rock(self,index,lod):
        # A wedge of tilted bedding bounded by intersecting fracture planes.
        # All three LODs start with exactly the same asymmetric block.
        rnd=random.Random(70125+index);u=rnd.uniform
        shale=index>=10
        width=u(.62,.96)
        thickness=u(.085,.196) if shale else u(.218,.478)
        rake=u(-.39,.39)
        ridge=u(-.41,.36)
        cut=u(-.18,.23)
        if index==6:
            width,thickness,rake,ridge,cut=.789,.383,.342,-.240,.21
        faces=[]
        count=6+index%3
        for j in range(count):
            a=2*pi*(j+u(-.217,.217))/count+index*.683
            faces.append([cos(a),u(-.19,.51),sin(a),-u(.72,1.0)])
        a=1.44*index+.296
        facets=polar(a)
        root_cut=u(-.71,-.56)
        faces.extend([[-rake,1,-ridge,-.693],
                      [-rake+.89*facets[0],1.,-ridge+.89*facets[2],-.693-cut],
                      [rake*.37,-1,ridge*.15,root_cut],
                      [-.69*facets[0],-.71,-.69*facets[2],-.742]])
        if lod<=1:faces=abrade(faces,16448+index,.116,-.19)
        if lod==0:faces=abrade(faces,74291+index,.029,-.094)
        verts,hull=halves(faces)
        x,y,z=verts.T
        # Keep the same principal axes across all levels. Restrict every
        # sloping orientation to the existing 0.71-radius placement envelope.
        vv=verts.copy()
        vv[:,0]*=.5
        vv[:,2]*=width*.5
        vv[:,1]*=thickness
        if index==6:
            vv[:,1]+=.021
            vv[:,2]*=1.092
        aspect=np.max(np.linalg.norm(vv[:,[0,2]],axis=1))
        vv[:,[0,2]]*=min(1.,.621/aspect)
        vv*=min(1.,.695/np.linalg.norm(vv,axis=1).max())
        tris=hull.simplices.copy()
        signs=np.einsum('ij,ij->i',np.cross(verts[tris[:,1]]-verts[tris[:,0]],verts[tris[:,2]]-verts[tris[:,0]]),hull.equations[:,:3])
        tris[signs<0]=tris[signs<0,::-1]
        n=np.cross(vv[tris[:,1]]-vv[tris[:,0]],vv[tris[:,2]]-vv[tris[:,0]])
        vertex=np.zeros_like(vv)
        for j in range(3):np.add.at(vertex,tris[:,j],n)
        n/=np.linalg.norm(n,axis=1)[:,None]
        vertex/=np.maximum(1.e-12,np.linalg.norm(vertex,axis=1))[:,None]
        palette=((104,92,83),(126,113,99),(140,113,90),(96,91,85),
                 (152,135,110),(116,109,99),(128,103,83),(119,113,103),
                 (148,127,108),(102,89,79),(137,122,100))
        pigment=tone(palette[index%len(palette)])
        for tri,normal in zip(tris,n):
            start=len(self.xyz)
            # Keep planes broad. Weathering follows real face direction.
            varnish=.938+.076*normal[1]+.092*np.dot(normal,facets)
            for j in tri:
                p=vv[j]
                salt=math.sin(z[j]*2.8+x[j]*2.09+index)*.055
                lift=np.clip(y[j]+.19,0.,1.)
                shade=(.75+.37*lift)*(varnish+salt)
                vn=unit(.78*normal+.22*vertex[j])
                self.vertex(p,vn,pigment*shade,0.)
            self.tri.append([start,start+1,start+2])
    def twig(self,p,b,r,a,lod,color):
        u=unit(b-p);right=unit(np.cross(polar(a+pi/2),u));up=np.cross(u,right)
        g=(6,4,3)[lod];start=len(self.xyz)
        for i in range(g):
            v=right*cos(i*2*pi/g)+up*sin(i*2*pi/g)
            self.vertex(p+v*r,v,.77*color,.25)
            self.vertex(b+v*r*.61,v,color,.25)
        for i in range(g):
            s=start+2*i;t=start+2*((i+1)%g)
            self.tri.extend(((s,t,s+1),(t,t+1,s+1)))
        # Split at cut ends to keep radial tangents off the end grain.
        caps=len(self.xyz)
        for i in range(g):
            self.vertex(self.xyz[start+2*i],-u,.77*color,.25)
            self.vertex(self.xyz[start+2*i+1],u,color,.25)
        for j in range(1,g-1):
            s=caps+2*j
            self.tri.extend(((caps,s+2,s),(caps+1,s+1,s+3)))
    def frond(self,path,width,dyes,a,kind,turn):
        # A tapered and twisted strip. Unequal section distances avoid the
        # symmetric lozenge silhouette of the previous mobile foliage.
        base=len(self.xyz)
        longAxis=unit(path[-1]-path[0])
        up=unit(np.cross(polar(a+pi*.5),longAxis))
        for i,p in enumerate(path):
            t=unit(path[min(i+1,len(path)-1)]-path[max(i-1,0)])
            side=unit(np.cross(longAxis,up))
            theta=turn*i/max(1,len(path)-1)
            k=side*cos(theta)+up*sin(theta)
            n=unit(np.cross(k,t))
            self.vertex(p-k*width[i],unit(n-.18*k),dyes[i]*.966,kind)
            self.vertex(p+k*width[i],unit(n+.18*k),dyes[i],kind)
            if i:
                s=base+2*i
                self.tri.extend(((s-2,s-1,s),(s,s-1,s+1)))
    def grass(self,index,lod):
        palette=[(158,133,87),(142,119,80),(132,128,88),(171,143,96),(144,128,81),(158,148,114)]
        base=tone(palette[index-21])
        lean=polar(index*1.97)*(.078+(index%4)*.037)
        for j in range([116,46,13][lod]):
            rnd=random.Random(73911+index*733+j);u=rnd.uniform
            a=j*2.399963+u(-.43,.43);d=polar(a)
            head=j<12 and j%3!=1
            spread=u(.04,.206) if head else u(.11,.475)
            h=u(.53,.79) if head else u(.337,.74)*(1.-.57*spread)
            root=d*u(.002,.114)-Y*.104
            w=u(.0034,.0117)*[1.,1.39,2.08][lod]
            dye=base*u(.68,1.16)
            curl=polar(a+pi*.5)*u(-.074,.082)
            sag=u(.21,.48)*spread
            path=[];dyes=[];width=[]
            for t in np.linspace(0.,1.,[6,4,3][lod]):
                p=root+(lean+d*spread)*t*t+curl*math.sin(t*pi)
                p+=Y*((h+.107)*t-sag*t**3)
                path.append(p);dyes.append(dye*(.38+.77*t**.64))
                width.append(w*(1.-.96*t**1.5))
            self.frond(path,width,dyes,a,1.,u(-.37,.48))
            if head and lod<2:
                tip=path[-1]
                axis=unit(path[-1]-path[-2])
                for k in range([4,1][lod]):
                    b=tip+(path[-2]-tip)*(.07+.152*k)
                    e=b+axis*u(.047,.092)+polar(a+k*2.4)*u(.013,.044)
                    self.frond([b,b*.65+e*.35,e],[.002,.0084,.0006],
                               [dye*.76,dye*1.17,dye*1.38],a+2.4*k,.81,.31)
    def bush(self,index,lod):
        dead=index>=33
        # Several low branching habits. Sage, beach-straw and spent flower
        # tips share a weathered stem, not a single saturated yellow leaf.
        sage=tone([(125,128,91),(150,134,83),(109,117,83),(131,116,78),(143,143,101),
                   (164,132,80),(102,93,74),(101,86,68),(112,93,74)][index-27])
        stem=tone((109,85,61) if not dead else (116,101,81))
        habit=random.Random(index*1339+19)
        drift=polar(habit.uniform(0.,6.28))*habit.uniform(.04,.155)
        height=habit.uniform(.91,1.16)
        if index==28:height=1.046
        # Every axis and endpoint shares a branch seed across all levels.
        for k in range([6,5,4][lod] if not dead else [5,4,3][lod]):
            rng=random.Random(78251+index*517+k);u=rng.uniform
            a=k*2.4+.471*index+u(-.34,.34)
            root=polar(a)*u(.006,.053)-.128*Y
            radial=polar(a)
            side=polar(a+pi*.5)
            foot=root+.035*radial+Y*u(.148,.207)
            crotch=foot+radial*u(.047,.132)+Y*height*u(.078,.242)+drift*.16
            if lod==0:
                self.twig(root,foot,.022,a,lod,stem*.87)
                self.twig(foot,crotch,.0142,a,lod,stem)
            else:self.twig(root,crotch,.020,a,lod,stem*.91)
            for j in range([3,3,2][lod]):
                rng=random.Random(66713+index*1481+k*181+j);u=rng.uniform
                f=a+u(-.87,.87)
                d=polar(f)
                low=j==2
                h=height*(u(.047,.135) if low else u(.132,.344))
                length=u(.096,.237) if low else u(.083,.192)
                joint=crotch+d*length*.52+side*u(-.048,.048)+Y*h*.52
                end=crotch+d*length+drift*.39+Y*h
                if lod==0:
                    self.twig(crotch,joint,.0112,f,lod,stem)
                    self.twig(joint,end,.0075,f,lod,stem*1.09)
                else:self.twig(crotch,end,.0105,f,lod,stem)
                tips=[5,3,2][lod] if not dead else [5,4,2][lod]
                for m in range(tips):
                    rnd=random.Random(31801+index*2371+k*239+j*17+m);v=rnd.uniform
                    t=(.98,.44,.70,.24,.85)[m]
                    if not lod:
                        bud=lerp(crotch,joint,2*t) if t<.5 else lerp(joint,end,2*t-1)
                    else:bud=lerp(crotch,end,t)
                    az=f+2.4*m+v(-.73,.73)
                    direction=polar(az)
                    reach=v(.061,.168)
                    b=bud+(drift*.54+d*.023+direction*reach)+Y*v(.013,.174)
                    b[1]+=height*(.021 if low else .046)
                    endDye=stem*v(.98,1.21)
                    if not lod or dead:self.twig(bud,b,.0047,az,lod,endDye)
                    else:
                        self.frond([bud,b],[.0062,.0027],[stem,endDye],az,.25,0.)
                    if dead:continue
                    if m and v(0,1)<.116:continue
                    dye=sage*v(.72,1.16)
                    seedHead=(index in (28,30,32) and m<2 and v(0.,1.)<.49)
                    leafCount=[7,4,3][lod]
                    for hidx in range(leafCount):
                        # Uneven internodes, curled blades, sparse dry heads.
                        turn=az+2.39996*hidx+v(-.52,.48)
                        high=hidx==0
                        t=(.91,.36,.61,.18,.77,.066,.49)[hidx]+v(-.051,.066)
                        stemPoint=bud+(b-bud)*t
                        lean=polar(turn)*v(.068,.119)+d*.019+drift*.064
                        spring=v(.044,.107) if high else v(-.018,.089)
                        if seedHead and high:spring+=.035
                        apex=stemPoint+lean+Y*spring
                        mid=lerp(stemPoint,apex,.36)+Y*v(.004,.013)
                        w=v(.0063,.0138)*[1.,1.51,2.27][lod]
                        color=dye*v(.80,1.18)
                        if seedHead and high:color=tone((178,148,94))*v(.83,1.10)
                        if lod==0 or (lod==1 and high):
                            ps=[stemPoint,mid,lerp(mid,apex,.57)+.004*Y,apex]
                            widths=[.24*w,w,.67*w,.043*w]
                            levels=[.65,.99,1.09,1.19]
                        elif lod==1:
                            ps=[stemPoint,mid,apex];widths=[.32*w,w,.109*w];levels=[.65,.97,1.17]
                        else:
                            ps=[stemPoint,apex];widths=[.91*w,.211*w];levels=[.74,1.154]
                        self.frond(ps,widths,[l*color for l in levels],turn,.90,v(-.32,.41))
                    if lod==0 and seedHead:
                        # Tapering dry bracts attach to the same twig apex.
                        for arm in range(3):
                            g=az+2.26*arm;at=lerp(bud,b,.78+.09*arm)
                            self.frond([at,at+.024*Y+polar(g)*.023,at+.045*Y+polar(g)*.035],
                                [.001,.006,.0007],[dye*.8,dye*1.38,dye*1.08],g,.90,.25)

    def encode(self):
        p=np.array(self.xyz,dtype='<f4');n=np.array(self.norm,dtype='<f4')
        c=np.round(np.clip(self.col,0,1)*255).astype('u1')
        tri=np.asarray(self.tri,dtype='<u2')
        assert np.max(tri)<len(p)<65536 and np.isfinite(n).all()
        ar=np.linalg.norm(np.cross(p[tri[:,1]]-p[tri[:,0]],p[tri[:,2]]-p[tri[:,0]]),axis=1)
        assert ar.min()>1e-11 and np.min(np.linalg.norm(n,axis=1))>.999
        return struct.pack('<ii',len(p),tri.size)+p.tobytes()+n.tobytes()+c.tobytes()+tri.tobytes()

def lerp(x,y,k):return x+(y-x)*k

def main(directory=root,prior=root):
    # The first 4 MiB are the existing, project-owned linear sandstone map.
    # Retain the byte layout and all material channels of the original loader.
    old=prior/'engine/CarTwinSolstice/Assets/Resources/Works/Scatter34.bytes'
    out=directory/'engine/CarTwinCinema/Assets/Resources/Works/Scatter34.bytes'
    catalog=directory/'modeling/SolarTower/Cinema/Landscape/Scatter.json'
    with old.open('rb') as f:data=bytearray(f.read(4+4194304))
    assert data[:4]==b'SC34' and len(data)==4+4194304
    records=[]
    for idx in range(36):
        sizes=[]
        for lod in range(3):
            g=Geometry()
            if idx<21:g.rock(idx,lod)
            elif idx<27:g.grass(idx,lod)
            else:g.bush(idx,lod)
            p=np.array(g.xyz)
            radius=np.max(np.linalg.norm(p,axis=1))
            assert radius<(.71 if idx<21 else 1.22),(idx,lod,radius)
            data.extend(g.encode())
            sizes.append(len(g.tri))
        records.append(dict(id=idx,triangles=sizes))
    info=dict(sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),
              triangles=np.sum([x['triangles'] for x in records],axis=0).tolist(),meshes=records)
    print(info['sha256'],info['bytes'],info['triangles'])
    out.parent.mkdir(exist_ok=True,parents=True)
    catalog.parent.mkdir(exist_ok=True,parents=True)
    catalog.write_text(json.dumps(info,indent=2)+'\n',encoding='utf-8')
    out.write_bytes(data)
if __name__=='__main__':main()
