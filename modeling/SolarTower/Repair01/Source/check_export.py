"""Read only, offline. From Car: D:/MiniConda/envs/cv_hw1/python.exe -B modeling/SolarTower/Repair01/Source/check_export.py"""
import os
import sys
import io
import json
import struct
import hashlib
from pathlib import Path
from functools import lru_cache

sys.dont_write_bytecode = True
for var in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[var] = '2'
import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
DIR = ROOT / 'modeling/SolarTower/Repair01'
sys.path.insert(0, str(DIR / 'Source'))
import motion

def test(condition, why):
    if not condition:
        raise ValueError(why)

def digest(b):
    return hashlib.sha256(b).hexdigest()

class Glb:
    def __init__(self, path):
        self.data = path.read_bytes()
        magic,ver,total,size,kind = struct.unpack_from('<4sIII4s', self.data)
        test((magic,ver,total,kind)==(b'glTF',2,len(self.data),b'JSON'), 'GLB header')
        self.g = json.loads(self.data[20:20+size])
        bsz,tag = struct.unpack_from('<I4s',self.data,20+size)
        self.bin = memoryview(self.data)[28+size:]
        test(tag==b'BIN\0' and bsz==len(self.bin) and len(self.g['buffers'])==1, 'GLB bin')
        buf = self.g['buffers'][0]
        test('uri' not in buf and 0<=bsz-buf['byteLength']<=3, 'External or truncated binary')

    def view(self, index):
        v=self.g['bufferViews'][index]
        p=v.get('byteOffset',0)
        test(v['buffer']==0 and 0<=p and p+v['byteLength']<=len(self.bin), 'view out of range')
        return self.bin[p:p+v['byteLength']]

    def channel(self, index):
        a=self.g['accessors'][index]
        test(a['componentType']==5126 and 'sparse' not in a,'Unexpected motion data type')
        n={'SCALAR':1,'VEC3':3,'VEC4':4}[a['type']]
        v=self.g['bufferViews'][a['bufferView']]
        x=np.ndarray((a['count'],n),'<f4',self.view(a['bufferView']),a.get('byteOffset',0),
                     strides=(v.get('byteStride',4*n),4)).astype('d')
        test(np.isfinite(x).all(),'Invalid motion float')
        if n==1:
            for k,fn in [('min',x.min),('max',x.max)]:
                test(abs(a[k][0]-fn())<2e-6,'Time accessor '+k)
        return x

def textures(model):
    g=model.g
    pickup=Glb(ROOT/'modeling/PVInspection/Pickup02/model/Pickup02.glb')
    originals={i['name']:digest(pickup.view(i['bufferView'])) for i in pickup.g['images']}
    for base in (DIR,DIR.parent):
        for p in (base/'Materials/Textures').glob('*.png'):
            originals[p.stem]=digest(p.read_bytes())
    embedded={}
    for i in g['images']:
        name=i['name']
        test('uri' not in i and i['mimeType']=='image/png',name+' external or wrong format')
        raw=model.view(i['bufferView'])
        test(digest(raw)==originals[name] and name not in embedded,name+' mismatched source or duplicate')
        with Image.open(io.BytesIO(raw)) as img:
            test(img.format=='PNG',name+' wrong signature')
            img.verify()
        with Image.open(io.BytesIO(raw)) as img:
            img.load()
            embedded[name]=dict(sha256=originals[name],pixels=img.size)
    used=set()
    for m in g['materials']:
        for group in (m,m.get('pbrMetallicRoughness',{})):
            for k,suf in [('normalTexture','Normal'),('occlusionTexture','ORM'),
                          ('baseColorTexture','BaseColor'),('metallicRoughnessTexture','ORM')]:
                if k not in group: continue
                idx=g['textures'][group[k]['index']]['source']
                name=g['images'][idx]['name']
                test(name.endswith('_'+suf),m['name']+' '+k+' '+name)
                used.add(name)
    required={p.stem for p in (DIR/'Materials/Textures').glob('*.png')}
    test(required<=used and used==set(embedded), 'Unused or missing PBR sources')
    test(len(used)>=29 and len(required)>=15, 'Incomplete library')
    return embedded

def matrix(q):
    x,y,z,w=np.moveaxis(q,-1,0)
    return np.stack([1-2*y*y-2*z*z,2*x*y-2*z*w,2*x*z+2*y*w,
                     2*x*y+2*z*w,1-2*x*x-2*z*z,2*y*z-2*x*w,
                     2*x*z-2*y*w,2*y*z+2*x*w,1-2*x*x-2*y*y],-1).reshape(-1,3,3)

def angular(actual, expected):
    tr=np.sum(actual*expected,axis=(1,2))
    return np.rad2deg(np.arccos(np.clip((tr-1)*.5,-1,1)))

def testclip(model):
    g=model.g
    nodes=g['nodes']
    names={n['name']:i for i,n in enumerate(nodes)}
    parent={}
    for i,n in enumerate(nodes):
        for c in n.get('children',[]):
            test(c not in parent,'Multi-parent node')
            parent[c]=i
    test(len(g['animations'])==1,'Expected one clip')
    clip=g['animations'][0]
    wheels=['Wheel_'+a for a in ('FL','FR','RL','RR')]
    arm=['Arm | '+k for k in motion.groups[:7]]
    truck='P01 | Truck'
    cap='Confirm | Amber'
    rotor='Slot | Y'
    required={(name,'rotation') for name in wheels+arm[1:]+[rotor]} | {(name,'translation') for name in (truck,cap)}
    channels={}
    t=np.arange(2881)/120
    keys=np.arange(577)/24
    offset=None
    for c in clip['channels']:
        sampler=clip['samplers'][c['sampler']]
        target=c['target']
        key=nodes[target['node']]['name'],target['path']
        test(key not in channels and sampler.get('interpolation','LINEAR')=='LINEAR',str(key))
        times=model.channel(sampler['input'])[:,0]
        data=model.channel(sampler['output'])
        if offset is None: offset=float(times[0])
        test(len(times)==len(data)==577 and np.max(abs(times-offset-keys))<2e-6,'Unexpected key times '+str(key))
        lo=np.clip(np.searchsorted(times,t+offset)-1,0,len(times)-2)
        weight=((t+offset-times[lo])/(times[lo+1]-times[lo])).clip(0,1)[:,None]
        a,b=data[lo],data[lo+1]
        if key[1]=='rotation':
            test(abs(np.linalg.norm(data,axis=1)-1).max()<2e-6, 'Invalid quaternion')
            data/=np.linalg.norm(data,axis=1,keepdims=True)
            a,b=data[lo],data[lo+1]
            dot=(a*b).sum(1,keepdims=True)
            b=np.where(dot<0,-b,b)
            theta=np.arccos(abs(dot).clip(0,1))
            value=(a*(1-weight)*np.sinc(theta*(1-weight)/np.pi)+b*weight*np.sinc(theta*weight/np.pi))/np.sinc(theta/np.pi)
        else:
            value=a*(1-weight)+b*weight
        channels[key]=value
    test(required==set(channels),'Unexpected or missing channels '+str(required^set(channels)))
    test(abs(offset)<1e-6,'Bad start offset')
    B=np.array([[1,0,0,0],[0,0,1,0],[0,-1,0,0],[0,0,0,1]])  # authored Z up to glTF Y up
    @lru_cache(None)
    def world(i):
        n=nodes[i]
        def prop(key,default):
            return channels.get((n['name'],key),np.array(n.get(key,default)))
        test('matrix' not in n and np.allclose(prop('scale',[1]*3),1),'Unexpected TRS')
        m=np.zeros((len(t),4,4))
        m[:,:3,:3]=matrix(prop('rotation',[0,0,0,1]))
        m[:,:3,3]=prop('translation',[0]*3)
        m[:,3,3]=1
        if i in parent:return world(parent[i])@m
        test(i in g['scenes'][g['scene']]['nodes'],'Unlinked '+n['name'])
        return m
    def read(name):
        return B.T@world(names[name])@B
    def child(name,par):
        test(parent[names[name]]==names[par],name+' not a child of '+par)
    for name,par in zip(arm,[truck]+arm[:-1]):child(name,par)
    for name in ['R01_Tool','R01_Scan']:child(name,arm[-1])
    child('R01_Rotor',rotor)
    child(rotor,'E5 | Upper')
    child(cap,'E5 | Upper')
    for name,material,color in [(cap,'R01_Standby',0),('R01_Status','R01_green',1)]:
        mesh=g['meshes'][nodes[names[name]]['mesh']]
        assignments={g['materials'][primitive['material']]['name']:g['materials'][primitive['material']]
                     for primitive in mesh['primitives']}
        factor=assignments[material]['emissiveFactor']
        test(np.argmax(factor)==color and factor[color]>.5, 'Indicator emission '+material)
    test(np.max(abs(read(truck)[::5,1,3]+np.array([motion.travel(x) for x in keys])))<2e-6,'Truck path')
    distance=8.4+read(truck)[:,1,3]
    test(np.min(np.diff(distance))>=-1e-6,'Truck reversed')
    wheelstats={}
    for name in wheels:
        child(name,'Knuckle_'+name[-2:])
        child('Tyre_'+name[-2:],name)
        w=read('Tyre_'+name[-2:])
        angles=np.unwrap(np.arctan2(w[:,2,1],w[:,1,1]))
        error=np.max(abs(.38815*angles+distance))*1000
        maxstep=np.max(np.diff(angles))
        test(np.max(abs(w[:,0,0]-1))<1e-6 and np.max(abs(w[:,2,3]-.38815))<2e-6,'Wheel axis '+name)
        test(maxstep<5e-6 and error<.01,'Wheel reversed or slipping '+name+' '+str((error,maxstep)))
        wheelstats[name]=dict(turns=angles[-1]/(2*np.pi),maxSlipMM=error,positiveStepRadians=maxstep)
    q=np.stack([motion.pose(x) for x in t])
    wanted=[motion.fk(row) for row in q]
    expected={}
    for k in motion.groups[:7]+['Tool','Rotor']:
        a=np.stack([f[k] for f in wanted])
        if k!='Rotor': a[:,1,3]-=[motion.travel(x) for x in t]
        expected[k]=a
    actual={k:read('Arm | '+k) for k in motion.groups[:7]}
    actual['Tool']=read('R01_Tool')
    actual['Rotor']=read('R01_Rotor')
    stats={}
    for k,a in actual.items():
        e=expected[k]
        p=np.linalg.norm(a[:,:3,3]-e[:,:3,3],axis=1)*1000
        r=angular(a[:,:3,:3],e[:,:3,:3])
        stats[k]=dict(maxKeyMM=p[::5].max(),maxKeyDeg=r[::5].max(),maxInterpMM=p.max(),maxInterpDeg=r.max())
        test(p[::5].max()<.01 and r[::5].max()<.001,'FK divergence '+k+' '+str(stats[k]))
    tool,lock=actual['Tool'],actual['Rotor']
    tip=(tool@[.19,0,0,1])[:,:3]
    goal=(lock@[0,-.006,0,1])[:,:3]
    test(np.max(abs(goal-motion.tip))<2e-6,'Rotor origin or axis reversed')
    gap=np.linalg.norm(tip-goal,axis=1)*1000
    tipIdeal=(expected['Tool']@[.19,0,0,1])[:,:3]
    tipDelta=np.linalg.norm(tip-tipIdeal,axis=1)*1000
    roll=angular(tool[:,:3,:3],lock[:,:3,:3]@motion.rz(np.pi/2))
    seated=(t>=14.4)&(t<=16.35)
    test(gap[seated].max()<.15 and roll[seated].max()<.03,'Tool contact or axis mismatch')
    angle=np.rad2deg(np.unwrap(np.arctan2(-lock[:,1,2],lock[:,2,2])))
    test(np.min(np.diff(angle))>=-1e-5 and abs(angle[-1]-90)<.001,'Lock direction')
    amber=read(cap)[:,0,3]-lock[:,0,3]
    test(np.all(amber[t<=16.08]<0) and np.all(amber[t>=16.13]>0),'Indicator state')
    picks=[0,.5,4.65,4.8,6.9,9.5,12.2,13.5,14.4,14.95,15.55,16.1,16.25,16.35,17.35,19.2,22,23.4,24]
    samples=[]
    for second in picks:
        i=round(second*120)
        samples.append(dict(t=second,sourcePoseDeg=q[i].round(5).tolist(),truckY=distance[i]-8.4,tipXYZ=tip[i].tolist(),
                            distanceToSeatMM=gap[i],errorVsSourceTipMM=tipDelta[i],
                            alignmentDeg=roll[i],lockDeg=angle[i],amberXmm=amber[i]*1000))
    return dict(clip=clip.get('name'),channels=sorted(channels),start=offset,end=offset+24,duration=24,keys=577,
                interpolatedHz=120,wheels=wheelstats,worldMatrices=stats,contactSamples=int(seated.sum()),
                contactMaxMM=gap[seated].max(),contactMaxAxisDeg=roll[seated].max(),
                tipKeyMaxMM=tipDelta[::5].max(),tipInterpMaxMM=tipDelta.max(),
                tipInterpMaxAt=float(t[tipDelta.argmax()]),samples=samples)

if __name__=='__main__':
    path=DIR/'Export/PickupRepair.glb'
    model=Glb(path)
    checks=dict(file=path.name,sha256=digest(model.data),byteLength=len(model.data),
                sourceSHA256=digest(Path(motion.__file__).read_bytes()),nodes=len(model.g['nodes']))
    checks.update(testclip(model))
    checks['images']=textures(model)
    test(digest(path.read_bytes())==checks['sha256'],'GLB changed mid-test')
    (DIR/'Reports/GLB.json').write_text(json.dumps(checks,ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASS',checks['sha256'],len(checks['images']),'embedded PNGs')
    print('clip',checks['start'],checks['end'],'s, contact',checks['contactMaxMM'],'mm',checks['contactMaxAxisDeg'],'deg')
    print(checks['wheels']['Wheel_FL'],checks['worldMatrices']['Tool'])
