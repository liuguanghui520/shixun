"""Generate the single-tower optical field and the matching ground shadow atlas.
Python 3 + numpy + Pillow. All plant coordinates are metres east / north.
"""
from pathlib import Path
from math import sin, cos, pi, asin, hypot, floor
import struct, csv, json, hashlib
S=Path(__file__).resolve().parents[1]
OUT=S.parents[1]/'engine/CarTwinSalt/Assets/Resources/Works'
SAMPLE=(9.6,-166.65)
TARGET=25594
def design():
    # Leave a dedicated mirror by the maintenance turnout on the inner ring.
    bands=[(148.,158.,2),(198.,338.,15),(362.,528.,18),(552.,738.,20),(762.,978.,23)]
    rows=[]
    for a,b,n in bands:
        for j in range(n):
            r=a+j*(b-a)/(n-1)
            gap=asin(9.55/r)
            for octant in range(8):
                rows.append((r,gap,octant,r*(pi/4-2*gap)))
    total=sum(x[3] for x in rows)
    yield (*SAMPLE,0,-1)
    u=0
    for i,(r,gap,octant,arc) in enumerate(rows):
        v=u+arc*(TARGET-1)/total
        count=round(v)-round(u);u=v
        for j in range(count):
            theta=pi*.25*octant+gap+(j+(.31 if (i//8)%2 else .69))*arc/count/r
            yield (r*cos(theta),r*sin(theta),i//8+1,octant)
def check(rows):
    assert len(rows)==TARGET
    spacing=99.;bins={}; edge=1e9
    for x,z,*_ in rows:
        r=hypot(x,z)
        start=min(abs(x),abs(z),abs(abs(x)-abs(z))*.70710678)-5
        margin=min(abs(r-180)-8,start,r-139,*[abs(r-q)-4.5 for q in [350,540,750,990]])
        edge=min(edge,margin)
        ix,iz=floor(x/12),floor(z/12)
        for dx in [-1,0,1]:
            for dz in [-1,0,1]:
                for a,b in bins.get((ix+dx,iz+dz),[]):spacing=min(spacing,hypot(x-a,z-b))
        bins.setdefault((ix,iz),[]).append((x,z))
    assert spacing>8.15 and edge>4.05,(spacing,edge)
    return dict(count=len(rows),minimumCentreDistance=spacing,minimumPivotToRoadEdge=edge,
                sweptRadiusBudget=4.05,inspectionArea=sum(abs(x)<=100 and abs(z+180)<=100 for x,z,*etc in rows))
def build():
    import numpy as np
    from PIL import Image,ImageDraw,ImageFilter
    rows=list(design()); stats=check(rows)
    data=np.array([r[:2] for r in rows],'<f4')
    (S/'Reports/field.json').write_text(json.dumps(stats,indent=2),'utf8')
    with (S/'Reports/mirrors.csv').open('w',newline='') as f:
        w=csv.writer(f);w.writerow(('id','east_m','north_m','ring','sector'))
        for i,(x,y,k,g) in enumerate(rows):w.writerow([i,round(x,5),round(y,5),k,g])
    N=4096
    ao=Image.new('L',(N,N));shade=ao.copy()
    a,b=ImageDraw.Draw(ao),ImageDraw.Draw(shade)
    def uv(x,z):return ((x+1024)*2,(1024-z)*2)
    sun=np.array([.69,-1.04,1.])
    sun/=np.linalg.norm(sun)
    norm=np.stack([-data[:,0],-data[:,1],np.full(len(data),228.5)],axis=-1)
    norm=norm/np.linalg.norm(norm,axis=1)[:,None]+sun
    norm/=np.linalg.norm(norm,axis=1)[:,None]
    across=np.stack([-norm[:,1],norm[:,0],np.zeros(len(data))],axis=-1)
    across/=np.linalg.norm(across,axis=1)[:,None]
    along=np.cross(norm,across)
    center=np.stack([data[:,0],data[:,1],np.full(len(data),3.50)],axis=-1)+norm*.35
    corners=np.stack([center+3*i*across+2.5*j*along for i,j in [(1,1),(1,-1),(-1,-1),(-1,1)]],1)
    shadow=corners[:,:,:2]-corners[:,:,2:3]*sun[:2]/sun[2]
    for (x,z,k,g),quad in zip(rows,shadow.tolist()):
        t,y=uv(x,z)
        a.ellipse((t-6,y-4,t+6,y+4),82);a.ellipse((t-2,y-2,t+2,y+2),255)
        b.polygon([uv(*v) for v in quad],237)
        b.line([uv(x,z),uv(x-2.41,z+3.64)],fill=198,width=1)
    buildings=[(0,0,30,30,4),(-61,-51,19,12,6),(-82,-12,24,10,5),(-53,4,13,14,5),
        (86,-22,38,75,2),(0,77,126,64,1)]
    for x,z,dx,dz,h in buildings:
        a.rectangle([uv(x-dx/2,z+dz/2),uv(x+dx/2,z-dz/2)],fill=133)
        b.rectangle([uv(x-dx/2-h*.69,z+dz/2+h*1.04),uv(x+dx/2,z-dz/2)],fill=200 if h>2 else 46)
    b.line([uv(0,0),uv(-.69*238,1.04*238)],width=36,fill=240)
    packed=Image.merge('RGB',(ao.filter(ImageFilter.GaussianBlur(1.55)),shade.filter(ImageFilter.GaussianBlur(.76)),Image.new('L',ao.size)))
    dest=S/'Materials/Textures/SiteVisibility.png'
    packed.save(dest)
    (OUT/'HeliostatPlan.bytes').write_bytes(struct.pack('<II',0x43535031,len(rows))+data.tobytes()+dest.read_bytes())
    pieces=[]
    def place(name,near,mid,*pins):
        pieces.append(dict(name=name,near=near,middle=mid,far=12000,points=[dict(x=x,z=z) for x,z in pins]))
    place('tower',222,900,(0,0))
    place('island',146,620,(0,77))
    place('office',43,200,(-61,-51))
    place('garage',48,200,(-82,-12))
    place('store',38,166,(-53,4))
    place('yard',67,285,(86,-22))
    place('main',33,185,(77.5,-29),(94.5,-29))
    place('bay',36,178,*[(86+j*9,-6) for j in (-1.5,-.5,.5,1.5)])
    layout=json.dumps(dict(pieces=pieces),indent=2)
    (OUT/'Layout.json').write_text(layout,'utf8')
    (S/'Reports/Layout.json').write_text(layout,'utf8')
    print(stats)
if __name__=='__main__':build()

