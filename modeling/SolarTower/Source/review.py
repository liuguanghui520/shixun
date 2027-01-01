"""Independent checks of saved three-view cameras, material library, exports and release meshes."""
from pathlib import Path
import bpy, sys, hashlib, json, struct, math
import numpy as np
S=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(S/'Source'))
import surfaces
D=S.parents[1]/'engine/CarTwinSalt/Assets/Resources/Works'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
report={}
for file in ('Materials/SolarTower_PBR','Models/heliostat','Models/tower','Models/island','Models/Site'):
    path=S/(file+'.blend')
    bpy.ops.wm.open_mainfile(filepath=str(path),load_ui=False)
    cams=[o.name for o in bpy.context.scene.objects if o.type=='CAMERA' and o.data.type=='ORTHO']
    used=[i for i in bpy.data.images if i.source=='FILE']
    assert all(i.packed_file for i in used),(file,[i.name for i in used if not i.packed_file])
    if file.startswith('Materials'):
        assert len([m for m in bpy.data.materials if m.asset_data])==len(surfaces.specs()) and len(used)==18
    elif file!='Models/Site':
        assert len(cams)==4
    report[file]=dict(cameras=cams,maps=len(used),sha256=sha(path))
    print(file,len(used),'textures',len(cams),'orthos')
for file in ('base','dish','island','tower'):
    raw=(D/(file+'.bytes')).read_bytes()
    assert raw[:4]==b'PVA3'
    start=4
    count=[]
    for j in range(3):
        n,k,*box=struct.unpack_from('<II6f',raw,start);start+=32
        pts=np.frombuffer(raw,'<f4',n*10,start).reshape(-1,10)
        attrs=np.frombuffer(raw,'u1',n*40,start).reshape(-1,40)
        if file=='dish':assert 10 in attrs[:,38]
        if file=='tower':assert 11 in attrs[:,38]
        assert np.isfinite(pts[:,[0,1,2,3,4,5,7,8]]).all()
        assert np.max(abs(np.linalg.norm(pts[:,3:6],axis=1)-1))<.002
        assert np.allclose(np.min(pts[:,:3],axis=0),box[:3]) and np.allclose(np.max(pts[:,:3],axis=0),box[3:])
        start+=n*40
        indices=np.frombuffer(raw,'<u4',k,start)
        assert indices.max()<n and not k%3
        start+=k*4
        count.append(k//3)
    assert start==len(raw)
    report[file]=dict(triangles=count,sha256=sha(D/(file+'.bytes')))
    print(file,count)
for path in (S/'Export').glob('*.glb'):
    b=path.read_bytes()
    assert struct.unpack_from('<4sII',b)==(b'glTF',2,len(b))
    j=json.loads(b[20:20+struct.unpack_from('<I',b,12)[0]])
    assert all('uri' not in i for i in j.get('images',[])+j['buffers'])
    report[path.name]=dict(materials=len(j['materials']),meshes=len(j['meshes']),sha256=sha(path))
h=(D/'HeliostatPlan.bytes').read_bytes()
magic,n=struct.unpack_from('<II',h)
assert n==25594 and magic==0x43535031 and h[8+n*8:]==(S/'Materials/Textures/SiteVisibility.png').read_bytes()
pts=np.frombuffer(h,'<f4',n*2,8).reshape((-1,2))
expected=np.loadtxt(S/'Reports/mirrors.csv',delimiter=',',skiprows=1)[:,1:3]
assert np.max(np.abs(expected-pts))<.00005
sun=np.array([.69,1.,-1.04])
sun/=np.linalg.norm(sun)
d=np.column_stack([-pts[:,0],np.full(n,228.5),-pts[:,1]])
d/=np.linalg.norm(d,axis=1)[:,None]
normal=sun+d;normal/=np.linalg.norm(normal,axis=1)[:,None]
r=2*(normal@sun)[:,None]*normal-sun
assert np.max(np.abs(r-d))<1e-9
report['field']=dict(count=n,maxBisectorResidual=float(np.max(np.abs(r-d))),sha256=sha(D/'HeliostatPlan.bytes'))
(S/'Reports/verification.json').write_text(json.dumps(report,indent=2),'utf8')
print('PASS',n)
