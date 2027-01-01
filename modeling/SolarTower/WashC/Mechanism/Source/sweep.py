"""Discrete clearance audit using original Cleaner10 triangles. Dimensions in metres."""
import audit_c as ac
from audit_c import *
from scipy.spatial import ConvexHull
import itertools
QA=BASE/'QA'
if '--candidate' in sys.argv:QA=CACHE
QA.mkdir(exist_ok=True)
S=shape((0,0,0)); candidates={}; bounds={}
def hull0(v):
    return v[ConvexHull(v,qhull_options='QJ').vertices]
for i,(_,_,mi,*_) in enumerate(nodes):
    if mi<0 or i==155:continue
    v,t,_=geo(i)
    candidates[i]=(v,t,None);bounds[i]=hull0(v)
def box(v): return (v.min(0),v.max(0))
def dist(a,b):
    d=np.maximum(a[0]-b[1],b[0]-a[1])
    return np.linalg.norm(d.clip(min=0))
def reduce_s(s): return {k:box(v[0]) for k,v in s.items()}
def allhits(n,item,s,g,name,result):
    h=hit(item,s[g])
    if h: result.setdefault(n+'/'+g,[name,h])
def check():
    result={};first={};ss=reduce_s(S)
    res={'mesh':mesh_test(),'sha256':hashlib.sha256(WCM.read_bytes()).hexdigest()}
    n=0;ranges={};saved=[];mmin=np.inf;minimumGlass=1e6
    skip={(157,'Turntable'),(159,'Saddle')}
    for mode in ('auto','manual','ordinary'):
        spacing=2 if '--full' in sys.argv else 10
        for k in range(0,201,spacing):
            arm=k/200.;mods=armSample(arm,mode)
            mats={}; frame=world(158,arm,mods,mats)
            # New parts are stationary relative to the old coupling during the lift.
            for i,b in bounds.items():
                if i in (157,159,161,154) and k and i in (157,159):continue
                R=inv(frame)@world(i,arm,mods,mats)
                a=box(pos(R,b))
                if a[0][0]>.25 or a[1][0]<-.72 or a[0][1]>1.32 or a[1][1]<.61 or a[0][2]>.92 or a[1][2]<-.92:continue
                for g,h in ss.items():
                    if (i,g) in skip:continue
                    margin=dist(a,h)
                    if margin>0: continue
                    ma=(nameOf[i],g,tuple(R.round(5).ravel()))
                    if ma in saved:continue
                    saved.append(ma)
                    v,t,_=candidates[i]
                    allhits(nameOf[i],(pos(R,v),t,None),S,g,[mode,arm],first)
            for i in (143,144,145,146,171,175,178):
                p=world(i,arm,mods,mats)
                a=box(pos(inv(frame)@p,bounds[i]))
                d=min(dist(a,q) for q in ss.values())
                ranges[nameOf[i]]=min(d,ranges.get(nameOf[i],99))
            if mode!='ordinary':
                ref=Unity@frame if mode=='auto' else frame
                for g,q in S.items():
                    low=pos(ref,q[0])[:,1].min()
                    minimumGlass=min(minimumGlass,low)
            n+=1
        print(mode,'stage',n,'hits',first,flush=True)
    res.update(dict(newVsOld=first,armStates=n,stowedAabb=ranges))
    rr=0; offsets=[];hard=99;tip=99;dmin=99;maxErr=0;overlap=99
    # Contacts are only accepted for the central bolted saddle, truss clamp, bearings and hose plugs.
    poses=[]
    step=1 if '--full' in sys.argv else 5
    for k in range(0,101,step):poses.extend([(k*.01,0,0),(1,k*.01,0),(1,k*.01,1),(1,0,k*.01),(1,1,k*.01)])
    frame=world(158,1,armSample(1));ref=Unity@frame
    old={}
    for i in [153,154,159,161,165]:
        v,t,_=candidates[i];p=inv(frame)@world(i,1,armSample(1))
        old[i]=pos(p,v),t,None
    for pose in sorted(set(poses)):
        k=kit(*pose);new=shape(pose);h=k['Turntable']
        overlap=min(overlap,1.782-abs(k['Stage4'][2,3])/4)
        v,t,_=candidates[157];old[157]=pos(h,v),t,None
        for g,w in new.items():
            if g not in ('Saddle','Stage0'):
                for i,p in old.items():
                    if (i,g) in skip:continue
                    if dist(box(w[0]),box(p[0]))<1e-9:
                        allhits(nameOf[i],p,new,g,pose,result)
            # Complete revolution of the cylinder is bounded by its outer radius
            gap=pos(inv(h),w[0])[:,1].min()-.500002
            tip=min(gap,tip)
            low=pos(ref,w[0])[:,1].min()
            minimumGlass=min(minimumGlass,low)
        sf=pos(ref,old[157][0])[:,1].min();hard=min(hard,sf)
        if pose[0]==1:
            actual=ref@h
            if pose[2]==1:
                goal=np.array([-1.45,.496,5*pose[1]-2.5])
                maxErr=max(maxErr,np.linalg.norm(goal-actual[:3,3]))
                offsets.append([*pose,*actual[:3,3],*actual[:3,2]])
        for g,j in itertools.combinations(new,2):
            if {g,j}=={'Saddle','Stage0'} or g.startswith('Stage') and j.startswith('Stage'):continue
            if (g.startswith('Stage') and j=='Chain') or (j.startswith('Stage') and g=='Chain'):continue
            if {g,j} in [{'Ram3','Carriage'},{'Stage4','Hose'},{'Carriage','Hose'}]:continue
            if dist(box(new[g][0]),box(new[j][0]))<1e-9:allhits(g,new[g],new,j,pose,result)
        rr+=1
        if rr==1 or rr%50==0:print('moving',rr,result,flush=True)
    res.update(dict(movingStates=rr,unintendedHits=result,lowerBoundNewPartsToGlass=minimumGlass,hardSprayToGlass=hard,
        lowerBoundToPile=tip,railOverlap=overlap,maxCentreError=maxErr,
        note='intended rigid saddle, jaws/truss seat, rod end, pipe and drag-chain entry joints, adjoining raceway contact omitted'))
    print('done',first,result,'margins',minimumGlass,hard,tip,overlap,maxErr,flush=True)
    np.savetxt((QA if '--full' in sys.argv else CACHE)/'travel.csv',np.array(offsets),header='turn,lift,seat,u,n,v,axis_u,axis_n,axis_v',comments='',delimiter=',')
    (QA if '--full' in sys.argv else CACHE).joinpath('collision.json').write_text(json.dumps(res,indent=2),encoding='utf8')
if __name__=='__main__':check()
