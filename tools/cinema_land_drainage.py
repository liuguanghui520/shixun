"""Planform sediment transport on the bajada outside the Cinema grade.

All coordinates are metres east and north of the receiver. Control vertices
identify a mountain pass, the old valley direction and a pinch/apron. Only
the slowly varying channel envelope is prescribed. Independent flood events
take different distributaries through a shared terrain potential. They can
rejoin, fork again, abandon an earlier lobe or fade before the next bed.
The result is material, never an additional displacement or a camera layer.
"""
import numpy as np
import cv2
from scipy.interpolate import CubicSpline

# Mouth half spread (m), sediment yield, a sweep of the valley in map space.
# Several systems enter from the oblique piedmont and meet short tributaries.
# End points may continue across the grade. Work at the station erased those
# branches, so no flow is displayed within it or over the main approach.
DRAINAGES = (
    (164, 1.04, [(-2820,1130),(-2230,920),(-1904,466),(-1584,120),(-1358,-424),(-1016,-856),(-632,-1079),(144,-1276)]),
    ( 73, .68, [(-2800,-449),(-2061,-344),(-1652,-378),(-1364,-470),(-870,-796)]),
    (116, .87, [(-2490,1680),(-2042,1412),(-1750,977),(-1423,719),(-943,524),(-402,482)]),
    (177, .92, [(-1640,2830),(-1392,2424),(-1406,1965),(-1222,1592),(-867,1378),(-561,948),(-403,620)]),
    ( 83, .56, [(-2676,1444),(-1989,1579),(-1440,1549),(-924,1379),(-554,1127)]),
    (205,1.06, [(1360,3115),(1245,2687),(900,2190),(519,1828),(411,1355),(-53,846),(-441,541)]),
    (136, .67, [(-1207,2478),(-741,2163),(-565,1854),(-178,1514),(497,1303),(783,958)]),
    (149, .95, [(2568,2356),(2154,1913),(1702,1425),(1314,1135),(865,940),(443,659)]),
    (101, .72, [(2674,903),(2450,767),(2150,756),(1860,701),(1553,777),(1135,1045),(743,1024)]),
    (210,1.07, [(3234,138),(2487,119),(2054,316),(1541,271),(1175,-56),(952,-349),(429,-557)]),
    (105, .64, [(2546,-992),(2161,-763),(1832,-630),(1562,-718),(1052,-676),(804,-698)]),
    (172,1.03, [(1836,-2691),(1741,-2281),(1588,-1852),(1199,-1549),(881,-1120),(521,-925),(-159,-828)]),
    (114, .83, [(-675,-2954),(-334,-2376),(-141,-2071),(480,-1687),(791,-1215),(964,-899)]),
    (143, .65, [(-2360,-2160),(-1710,-1870),(-1468,-1559),(-1279,-1124),(-956,-974),(-713,-865)]),
    ( 64, .54, [(-1647,-2161),(-1197,-1859),(-824,-1616),(-588,-1343),(-361,-1215),(-84,-1188)]),
)

def grade(a,b,x):
    s=np.clip((x-a)/(b-a),0,1)
    return s*s*(3.-2.*s)

def soften(x,r):
    return cv2.GaussianBlur(x,(0,0),r)

def route(route_id,width,yield_,points,top,ancient,recent):
    # A smooth median line is only the gross lateral boundary of the valley.
    # Foothill slopes locally move the routing envelope to the lowest saddle.
    seed=np.random.default_rng(3121+route_id*253)
    knots=np.array(points)
    distance=np.r_[0,np.cumsum(np.linalg.norm(np.diff(knots,axis=0),axis=1))]
    along=np.linspace(0,distance[-1],int(distance[-1]/4.)+2)
    t=along/distance[-1]
    curve=CubicSpline(distance,knots,bc_type='natural')
    xy=curve(along)
    tangent=curve(along,nu=1)
    axis=tangent[:,::-1]*[-1.,1.]
    axis/=np.maximum(.12,np.linalg.norm(axis,axis=1))[:,None]
    cross=np.arange(-400,404,4,dtype='f')
    uv=(xy[:,None,:]+axis[:,None,:]*cross[None,:,None])/8.+768.
    relief=cv2.remap(top,uv[...,0].astype('f'),uv[...,1].astype('f'),cv2.INTER_LINEAR)
    bank=cv2.GaussianBlur(relief,(0,0),4.)
    bed=np.clip(-.16*np.gradient(bank,axis=1),-.58,.58)
    n=len(t)
    # Bifurcate and erode towards troughs elongated along the flow direction.
    # Coarse, medium and fine deflections are correlated within one catchment.
    def eddies(length,breadth):
        z=seed.standard_normal((int(distance[-1]/length)+2,int(800/breadth)+2))
        z=cv2.resize(z,(len(cross),n),interpolation=cv2.INTER_CUBIC)
        d=np.gradient(z,axis=1)
        return d/max(.001,d.std())
    direction=bed+.157*eddies(175,73)+.21*eddies(78,28)+.187*eddies(24,16)
    spread=width*(.139+1.11*grade(.015,.69,t))*(1.+.21*np.interp(t,np.linspace(0,1,7),seed.normal(size=7)))
    count=192
    for fresh in [False,True]:
        # Older gravel outwash survives on either side of the active braid.
        # Large events spread out across the interfluves. The later river
        # occupies narrower strands with still wider spacing between them.
        initial=seed.normal(size=count)
        branches=seed.choice(5,size=count)
        shifts=seed.uniform(-.88,.88,(7,5))
        if fresh:
            shifts*=.69
            initial*=.54
        shifts=CubicSpline(np.linspace(0,1,len(shifts)),shifts,bc_type='natural')(t)
        target=(shifts[:,branches]+initial[None,:]*(.32 if fresh else .574))*spread[:,None]
        potential=direction+(.136 if fresh else .164)*eddies(100,39)
        walk=seed.normal(size=target.shape)*(.188 if fresh else .387)
        path=np.empty_like(walk)
        path[0]=initial*9.
        span=68. if fresh else 116.
        for k in range(1,n):
            p=path[k-1]
            u=np.clip(p*.25+100,0,199.99)
            j=u.astype(np.intp)
            v=potential[k]
            crossVel=v[j]+(v[j+1]-v[j])*(u-j)
            steering=np.clip((target[k]-p)/span,-.54,.54)
            path[k]=p+4.*(steering+crossVel+walk[k])
        xy1=xy[:,None,:]+axis[:,None,:]*path[...,None]
        ij=(xy1*.25+1024.5).astype(np.int32)
        # Individual small distributaries peter out among darker gravel bars.
        fades=seed.uniform(.593,1.258,count)
        weight=grade(.005,.212,t[:,None])*(1.-grade(fades-.25,fades,t[:,None]))
        weight*=1.+np.minimum(1.9,t[:,None]*width*.016)
        weight*=yield_*(.5+seed.random(count))
        # A routing edit must never wrap negative array indices onto the
        # opposite rim of the survey.
        assert np.min(ij)>=0 and np.max(ij)<2048 and np.isfinite(weight).all()
        accum=recent if fresh else ancient
        np.add.at(accum,(ij[...,1],ij[...,0]),weight.astype('f'))

def survey(h,macro):
    recent=np.zeros((2048,2048),dtype='f')
    ancient=np.zeros_like(recent)
    for i,args in enumerate(DRAINAGES):
        route(i,*args,h,ancient,recent)
    # 4 m routing grid. Center samples on the original 8 m survey points.
    rng=np.random.default_rng(667)
    def warped(scale):
        n=max(2,round(8192/scale))
        return cv2.resize(rng.standard_normal((n,n),dtype='f'),(1024,1024),interpolation=cv2.INTER_CUBIC)
    z0,x0=np.indices((1024,1024),dtype='f')*2.
    def uv(a):
        return a+4.12*warped(138)+1.98*warped(61)+.78*warped(23)
    u,v=uv(x0),uv(z0)
    young=cv2.remap(soften(recent,.91),u,v,cv2.INTER_LINEAR)
    old=cv2.remap(soften(ancient,1.26),u,v,cv2.INTER_LINEAR)
    y=1.-np.exp(-.102*young)
    o=1.-np.exp(-.130*old)
    active=soften(y,3.1)
    rim=soften(o,4.4)
    silt=soften(o,15.)
    coarse=soften(o,1.48)
    grains=warped(256)*.52+warped(111)*.36+warped(47)*.21
    erosion=warped(191)*.56+warped(69)*.37+warped(23)*.21
    pale=grade(-.96,.70,erosion)
    oldBar=grade(-1.24,.64,grains)
    parent=warped(739)*.57+warped(358)*.43+warped(125)*.14
    vent=grade(-.83,.57,warped(61)*.42+warped(27)*.29+grains*.42)
    oxide=grade(-.475,.362,parent)
    # Remove the continuous dark halo of the depositional front. Evaporite
    # accumulation can turn a lens pale even inside mostly dark gravel.
    spread=.73+.37*vent+.123*erosion
    bands=.042*(warped(89)*.48+warped(37)*.38)
    bars=(.281+.121*pale)*y-.138*active
    bars-=(.139+.097*oldBar)*o-.109*coarse
    bars+=(.289*oxide-.207)*rim+.066*silt
    delta=bars*spread+bands
    # Carry some momentum down the broadest abandoned channels. Sediment
    # settling is discontinuous, with sand pockets separated by low bluffs.
    body=soften(y+.89*o,5.3)
    delta+=.103*(vent-.47)*grade(.16,.46,body)
    delta-=.051*grade(.43,.69,body)*grade(-.23,.39,grains)
    delta=.311*np.tanh(delta/.312)
    elev=h[256:1280,256:1280]
    z,x=np.indices(elev.shape,dtype='f')*8.-4096.
    # No effect in the plant. A broad apron follows the old road bed.
    mask=grade(1032.,1108.,np.hypot(x,z))*grade(9.,40.,np.abs(x)+np.maximum(z,0.))
    mask*=1.-grade(13.,65.,elev)
    settled=macro.copy()
    m=macro[...,2].astype('f')/255.
    assert np.isfinite(delta).all()
    # Outwash armour above very shallow channel holes. Effects remain
    # sub-metre relief; centreline coordinates and the triangle grid are fixed.
    micro=soften((.7*coarse-.46*o-.94*y+.27*active)*mask,.91)
    nz,nx=np.gradient(micro)
    for i,g in enumerate((nx,nz)):
        slope=macro[...,i].astype('f')+g*(-.36*255./8.*1.36)*mask
        settled[...,i]=np.rint(np.clip(slope,0.,255.)).astype('u1')
    settled[...,2]=np.rint(255.*np.clip(m+mask*delta,0.,1.)).astype('u1')
    assert np.array_equal(settled[mask==0],macro[mask==0])
    return settled
