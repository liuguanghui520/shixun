"""Create a compact inspection snapshot without altering the vehicle."""
from audit_c import *
from collections import OrderedDict
finishes=ROOT/'engine/CarTwinCinema/Assets/PVFinishes/Cleaner10'
def read(k):
    p=finishes/(k+'.mat')
    if not p.is_file(): return [.28,.32,.34,.36,.06]
    txt=p.read_text(encoding='utf8')
    cm=re.search(r'_BaseColor: {r: (.*?), g: (.*?), b: (.*?),',txt)
    rgb=[float(i) for i in cm.groups()] if cm else [.14,.19,.23]
    def get(name,default):
        q=re.search(name+r': ([\d\.\-]+)',txt)
        return float(q.group(1)) if q else default
    return [*rgb,max(.14,1-get('_Smoothness',.52)),get('_Metallic',0)]
def snapshot(label,u,pose):
    data={};manifest={};colors={}; mods=armSample(u)
    ref=world(158,u,mods);H=inv(ref)
    def put(n,p,t,mat,uv=None):
        if isinstance(mat,str):mat=[mat]*len(t)
        keys=list(OrderedDict.fromkeys(mat))
        idx={k:i for i,k in enumerate(keys)}
        for key in keys:
            if key not in colors:colors[key]=read(key)
        data[n+'_v']=np.asarray(p[:,[0,2,1]],np.float32);data[n+'_t']=np.asarray(t[:,[0,2,1]],np.int32)
        data[n+'_m']=np.asarray([idx[k] for k in mat],np.int32)
        if uv is not None:data[n+'_uv']=np.asarray(uv,np.float32)
        manifest[n]=keys
    M=kit(*pose)
    for n,(p,t,_) in shape(pose).items():
        uv=G['Link' if n=='Chain' else 'Flex' if n=='Hose' else n][0][:,6:]
        put('WC_'+n,p,t,'Atlas',np.tile(uv,(len(p)//len(uv),1)))
    for i in (153,154,155,157,159,161,165,147,148,150,151,169,171):
        b,t,tags=geo(i)
        m=H@world(i,u,mods)
        if i in (155,157):m=M['Turntable']@m
        put(nameOf[i],pos(m,b),t,tags)
    if u==1:
        pts,tri,attr=dish[0]
        lbl=['Glass' if i==249 else 'Rail' for i in attr[tri[:,0],36]]
        put('Mirror',pos(H@inv(Unity),pts),tri,lbl)
    data['all']=np.array(json.dumps([manifest,colors]))
    np.savez(CACHE/(label+'.npz'),**data)
snapshot('rise',1.,(1.,.66,0))
snapshot('park',0.,(0.,0.,0.))

