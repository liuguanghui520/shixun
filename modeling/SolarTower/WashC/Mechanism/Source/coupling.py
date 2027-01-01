"""Mount, swivel supply, stage-end and packed PBR checks on the delivered WCM1."""
from audit_c import *
from PIL import Image
def count(a,b):
    h=hit(a,b)
    assert h is not None,'open joint'
    return h[0]
def triangle(group,side,pose):
    v,t,_=group
    # Only the two brass outlets, isolated by their original UV tile.
    uv=G['Turntable'][0]
    faces=uv[t].mean(1)
    return v,t[(faces[:,0]*side>0)&(faces[:,6]>.75)&(faces[:,7]>.25)&(faces[:,7]<.5)],None
def kitcheck():
    stowed=shape((0,0,0))
    v,t,_=geo(159)
    frame=world(158,1,armSample(1))
    j=pos(inv(frame)@world(159,1,armSample(1)),v)
    jaw=count(stowed['Saddle'],(j,t,None))
    base=count(stowed['Saddle'],stowed['Stage0'])
    n=sum(len(x[0]) for x in stowed.values())
    nt=sum(len(x[1]) for x in stowed.values())
    v,t,_=geo(157)
    poses=[(j*.1,0,0) for j in range(11)]
    poses.extend((1,j*.05,s) for j in range(21) for s in [0,.5,1])
    states=[]
    for pose in poses:
        moves=kit(*pose)
        m=moves['Turntable']
        S=shape(pose)
        q=S['Chain']
        old=(pos(m,v),t,None)
        counts=[count(triangle(S['Turntable'],side,pose),old) for side in [-1,1]]
        result=[count(S['Stage4'],S['Hose']),count(S['Carriage'],S['Hose'])]
        # Reject intersections away from the eight end brackets, including the
        # opposite leg passing a bracket as adjacent stages overtake one another.
        nc=[]
        for level in range(5):
            key='Stage'+str(level)
            z0=moves[key][2,3]-.49
            w=hit(S[key],q)
            assert w is not None and w[1][2]>z0-.004 and w[2][2]<z0+.022,(pose,key,w,z0)
            nc.append(w[0])
        dz=m[2,3]
        dy=m[1,3]
        states.append(dict(pose=pose,outlets=counts,glands=result,chainTerminal=nc,
              housingOverlap=.951-.018+.12-.855+dy/3,ramOverlap=.24-.018+dy/3,
              guideOverlap=1.782-abs(dz/4)))
    return dict(points=n,triangles=nt,mesh=hashlib.sha256(WCM.read_bytes()).hexdigest(),
        frameToJaws=jaw,frameToRail=base,minHousingOverlap=min(q['housingOverlap'] for q in states),
        minRamOverlap=min(q['ramOverlap'] for q in states),minGuideOverlap=min(q['guideOverlap'] for q in states),
        units='m',sampleCt=len(states),observations=states)
def maps():
    loc=BASE/'PBR'; path=ROOT/'engine/CarTwinWashC/Assets/Resources/WashC/Mechanism'
    sha={}
    for n in ['Normal','BaseColor','Surface','ORM']:
        raw=(loc/(n+'.png')).read_bytes()
        if n!='ORM':
            alt=(path/('Guide'+('Color' if n=='BaseColor' else n)+'.bytes')).read_bytes()
            assert alt==raw
        sha[n]=hashlib.sha256(raw).hexdigest()
        with Image.open(loc/(n+'.png')) as img:assert img.size==(1024,1024)
    a=np.asarray(Image.open(loc/'ORM.png'))
    b=np.asarray(Image.open(loc/'Surface.png'))
    assert np.array_equal(a[:,:,[2,0,1]],b[:,:,:3]) and np.array_equal(255-a[:,:,1],b[:,:,3])
    mat=(path/'GuideCoat.mat').read_text(encoding='utf8')
    for s in ('_NORMALMAP','_OCCLUSIONMAP','_METALLICSPECGLOSSMAP'):
        assert s in mat
    return sha
if __name__=='__main__':
    out=kitcheck()
    out['textures']=maps()
    loc=CACHE if '--candidate' in sys.argv else BASE/'QA'
    (loc/'coupling.json').write_text(json.dumps(out,indent=2),encoding='utf8')
    del out['observations']
    print(out)
