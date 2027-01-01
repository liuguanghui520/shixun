"""Parametric double-cab pickup. Metres, forward +Y, up +Z. No auxiliary equipment."""
import parts
from parts import *
import pv_wheels,pv_cabin

def build(root,partial=False):
    parts.body=root
    doors={key:empty('Door_'+key,(s*.916,1.046 if i=='F' else -.081,.72),root) for s,lr in [(-1,'L'),(1,'R')] for i in 'FR' for key in [i+lr]}
    pv_wheels.build(root)
    pv_cabin.build(root,doors)
    if not partial:
        import pv_rig
        pv_rig.build(root)
    shell(root,doors)
    face(root)
    chassis()
    flush()
    for ob in root.children:ob.location.y-=.0325
    empty('AxleDatum',(0,.125,0),root)

def belt(y):return 1.193+.06*smooth((.51-y)/1.25)
def roof(y):return 1.814-.028*(y+.12)**2-.061*smooth((-y-.61)/.20)-.60*max(y-.301,0)**1.24
waist=profile((.47,.795),(.51,.845),(.57,.866),(.64,.885),(.676,.883),(.731,.876),(.915,.895),(1.066,.903),(1.128,.908),(1.16,.901),(1.202,.871),(1.25,.849),(1.51,.787),(1.708,.738),(1.79,.701),(1.85,.611))
def side(y,z):
    return waist(z)-.029*smooth((-y-.634)/.218)-.012*smooth((y-.9)/.23)+.009*bump(z-1.124+.013*y,.021)-.010*bump(z-.71+.034*y,.043)
def shell(root,doors):
    # Raked windscreen, integrated cowl, cross-pressed roof and inner headlining
    def ws(u,t):
        return (u*mix(.825,.667,t),mix(1.175,.415,t)+(.070-.039*t)*(1-u*u),mix(1.214,1.774,t)+.028*(1-u*u))
    grid('Laminated windshield',glass,rng(-1,1,32),16,ws,flip=True)
    line('Mirror stem',dark,[(0,.544,1.692),(0,.596,1.692)],.014,n=10)
    box('Mirror foot',ink,(0,.596,1.692),(.069,.018,.06),.008,rot=(-.937,0,0))
    for t in (0,1):line('Windshield frit',rub,[ws(u,t) for u in rng(-1,1,50)],.017,n=8)
    grid('Dashboard cowl',dark,rng(-1,1,30),5,lambda u,t:V(ws(u,0))+V((-u*.049*t,-.162*t,-.032*t)))
    for x0,x1 in [(-.69,-.08),(-.031,.57)]:
        path=[V(ws(mix(x0,x1,k),.076+.048*k))+V((0,.008,.009)) for k in rng(0,1,19)]
        line('Flex wipers',rub,path,.009)
        line('Wiper arms',dark,[ws(x1,.01),path[11]+V((0,.012,.013)),path[9]],.009)
    def crown(u,t):
        y=mix(-.803+.042*u*u,.445-.03*u*u,t)
        return (u*(.697-.026*abs(2*t-1)**3),y,1.847-.044*u*u-.053*u**12-.056*(2*t-1)**6+.005*sum(bump(abs(u)-a,.045) for a in (.23,.46,.696))*sin(pi*t))
    grid('Crown press',white,rng(-1,1,84),28,crown)
    grid('Roof liner',liner,rng(-1,1,15),12,lambda u,t:V(crown(u,t))-V((0,0,.07)),flip=True)
    box('Reading light',dark,(0,.26,1.753),(.307,.14,.056),.025)
    box('Diffuser',chrome,(0,.26,1.724),(.14,.071,.005))
    box('Rear bulkhead',white,(0,-.804,.888),(1.63,.070,.744),.034)
    box('Rear trim',liner,(0,-.772,.911),(1.45,.036,.656),.012)
    def rear(u,t):return (u*mix(.72,.631,t),-.828+.047*t+.019*u*u,1.237+.525*t+.017*(1-u*u))
    grid('Cab rear glazing',sideglass,rng(-1,1,20),8,rear)
    for t in (0,1):line('Rear seal',rub,[rear(u,t) for u in rng(-1,1,24)],.021)
    for i in range(9):line('Demister',gun,[rear(u,.12+.093*i) for u in rng(-.96,.96,16)],.00045,n=4)
    box('Stop lamp',rub,(0,-.799,1.794),(.324,.058,.039),.018)
    box('Rear lamp insert',mat('Light_Tail_On','EB2317',.2,.22,.3,1.25),(0,-.828,1.794),(.285,.009,.022))
    blob('Roof cap',white,(0,-.554,1.838),(.041,.10,.027))
    # floor sill, door structures and window frames
    box('Firewall',dark,(0,1.13,.835),(1.65,.101,.61),.043)
    box('Cab floor',rub,(0,.15,.552),(1.579,1.918,.072),.01)
    for s,l in [(-1,'L'),(1,'R')]:
        grid('C pillar return',white,8,16,lambda u,t:V(rear(s,t)).lerp(V((s*side(-.744,1.237+.51*t),-.758,1.237+.51*t)),u)+V((s*.035*sin(pi*u),-.039*sin(pi*u),0)),flip=s<0)
        line('Rear seal',rub,[rear(s,t) for t in rng(0,1,24)],.018)
        # A-pillar inner & outer skins
        pillar=[V(ws(s,t)) for t in rng(0,1,24)]
        line('A pillar weatherstrip',rub,pillar,.043,n=12)
        outer=[q+V((s*.016,-.031,.013)) for q in pillar]
        line('A pillar',white,[(s*.84,1.214,1.163)]+outer+[(s*.681,.318,1.787)],.042,n=16)
        blob('A pillar foot',white,(s*.828,1.161,1.184),(.048,.090,.053))
        blob('Roof knuckle',white,(s*.678,.384,1.781),(.046,.068,.050))
        fill('Header',white,[(ws(s*u,1),crown(s*u,1)) for u in rng(0,1,25)],flip=s<0)
        line('Rain gutter',rub,[crown(s*.899,t) for t in rng(0,1,32)],.009,n=8)
        line('Roof frame',white,[V(crown(s,t))+V((-s*.019,0,.032)) for t in rng(0,1,32)],.035,n=12)
        line('B post',dark,[(s*(side(-.07,z)-.084),-.07,z) for z in rng(.533,1.75,24)],.049,n=10)
        box('Rocker',white,(s*.808,.135,.478),(.118,1.906,.079),.027)
        box('Sill trim',rub,(s*.834,.135,.511),(.033,1.863,.014))
        box('Step board',dark,(s*.84,.109,.387),(.173,2.089,.056),.022)
        for i in range(5):box('Anti-slip',gun if i==0 else rub,(s*(.906-.024*i),.109,.415),(.012,1.973,.006),.002,steps=1)
        for y in [-.655,.0,.90]:box('Step frame',dark,(s*.685,y,.377),(.316,.043,.045))
        for lo,hi,top in [(-.817,-.735,1.747),(1.069,1.135,1.222)]:
            grid('Corners',white,rng(lo,hi,6),27,lambda y,t:(s*side(y,mix(.495,top,t)),y,mix(.495,top,t)),flip=s<0)
        for front,lo,hi in [(False,-.735,-.075),(True,-.068,1.068)]:
            p=doors[('F' if front else 'R')+l]
            def rim(y):return min(roof(y),1.764-.013*(y+.18)**2,2.005-.73*y)
            def panel(y,z,d=0):return (s*(side(y,z)+d),y,z)
            def foot(y):return .523+.041*smooth((lo+.076-y)/.076)+.03*smooth((y-hi+.076)/.076)
            grid('Stamped door',white,rng(lo,hi,31),39,lambda y,t:panel(y,mix(foot(y),belt(y),t)),p,s<0)
            grid('Door inside',dark,rng(lo,hi,12),7,lambda y,t:(s*.804,y,mix(foot(y),belt(y),t)),p,s>0)
            for y in (lo,hi):
                seq=rng(foot(y),belt(y),19)
                fill('Jamb',white,[(panel(y,z),(s*.804,y,z)) for z in seq],p,(y==lo)==(s>0))
                line('Shut lines',rub,[panel(y,z,-.001) for z in seq],.0033,p)
            for f in [foot,belt]:
                yy=rng(lo,hi,35)
                fill('Door return',white,[(panel(y,f(y)),(s*.804,y,f(y))) for y in yy],p,(f==foot)==(s<0))
                line('Belt seal' if f==belt else 'Door gap',rub,[panel(y,f(y)) for y in yy],.012 if f==belt else .003,p)
            # Front and rear side light edge joins the inner windshield bar
            stop=1.054 if front else hi
            def wm(y,q):
                z=mix(belt(y),rim(y),q)
                return panel(y,z,-.006)
            grid('Side window',sideglass,rng(lo,stop,34),16,wm,p,s<0)
            for y0,y1,m in [(lo,lo+(.049 if front else .082),ink if front else white),(stop-(.05 if front else .044),stop,white if front else ink)]:
                grid('Sash',m,rng(y0,y1,6),17,lambda y,t:V(wm(y,t))+V((s*.0085,0,0)),p,s<0)
                line('Side seal',rub,[wm(y1 if y0==lo else y0,t) for t in rng(0,1,20)],.012,p,n=8)
            if not front:line('Quarter light',dark,[wm(-.559,t) for t in rng(0,1,16)],.015,p,n=8)
            line('Door sash',white,[wm(y,1) for y in rng(lo,stop,42)],.026,p,n=9)
            line('Upper seal',rub,[panel(y,rim(y)-.026) for y in rng(lo,stop,38)],.008,p)
            y=lo+.159;z=1.078-.033*y;x=s*side(y,z)
            blob('Pull pocket',gun,(x,y,z),(.006,.108,.032),p)
            box('Door handle',chrome,(x+s*.016,y,z),(.033,.182,.033),.013,p)
            box('Handle trim',ink,(x+s*.0325,y-.049,z),(.005,.005,.027),.002,p)
            if front:
                decal('Mirror pedestal',dark,[(.792,1.208),(.808,1.356),(.945,1.288),(1.017,1.201)],lambda y,z:panel(y,z,.008),p,.005,rub,flip=s<0)
                line('Mirror arm',dark,[(s*.84,.868,1.244),(s*.95,.817,1.263),(s*.987,.788,1.315)],.033,p,n=12)
                blob('Mirror lower',dark,(s*1.000,.788,1.324),(.134,.078,.085),p,32,18)
                blob('Mirror cap',white,(s*1.001,.804,1.353),(.132,.072,.069),p,32,16)
                blob('Mirror glass',mirror,(s*1.004,.744,1.33),(.115,.037,.066),p,28,12)
                line('Repeater',lens,[(s*(1.00+.129*sin(a)),.806+.075*cos(a),1.324+.006*sin(a)) for a in rng(.0,1.64,17)],.009,p)


def face(root):
    def end(x):return 2.602-.218*(abs(x)/.873)**3.8
    def fz(x,y):
        r=abs(x)/.873
        return 1.254-.075*(y-1.13)-.061*smooth((y-2.14)/.46)-.044*r*r-.066*r**12+.046*bump(r-.76,.139)+.018*bump(r-.54,.039)-.008*bump(r-.434,.062)
    def fwd(x,z,d=0):
        return (x,end(x)+d+.055*bump(z-.631,.179)-.039*smooth((z-.932)/.227),z)
    def hp(u,t):
        x=.873*u;y=mix(1.116,end(x)-.029,t)
        return x,y,fz(x,y)
    grid('Bonnet pressing',white,rng(-1,1,103),41,hp)
    def edge(u,t):
        x,y,z=hp(u,1)
        return V((x,y,z)).lerp(V(fwd(x,.927)),t)+V((0,.026*sin(pi*t),.012*sin(pi*t)))
    grid('Bonnet nose',white,rng(-1,1,84),12,edge)
    grid('Apron',white,rng(-.873,.873,92),30,lambda x,t:fwd(x,mix(.408+.065*(x/.87)**2,.928,t)),flip=True)
    line('Hood seam',rub,[hp(u,1) for u in rng(-1,1,94)],.0038)
    grid('Lower edge',dark,rng(-.873,.873,44),6,lambda x,t:(x,end(x)-.23*t+.013,.409+.068*(x/.87)**2-.036*sin(t*pi)),flip=True)
    for s in (-1,1):
        line('Hood seam',rub,[hp(s*(.627+.108*t),t) for t in rng(0,1,46)],.0035)
        def lower(y):return max(.487,.38815+sqrt(max(0,.465**2-(y-1.70)**2)))
        def wing(y,z):
            r=math.hypot(y-1.70,z-.38815)
            return s*(.873+.021*bump(z-1.054,.14)*smooth((2.39-y)/.286)+.044*bump(r-.529,.096)-.033*bump(z-.478,.095))
        def outer(y,t):
            z=mix(lower(y),fz(s*.873,y),t)
            return (wing(y,z),y,z)
        grid('Front fender',white,rng(1.085,end(.873)-.029,138),30,outer,flip=s<0)
        fill('Bumper corner',white,[(outer(end(.873)-.029,t),fwd(.873*s,mix(.473,.927,t))) for t in rng(0,1,36)],flip=s<0)
        poly('Fender corner',white,[outer(end(.873)-.029,1)]+[edge(s,t) for t in rng(.001,1,15)],flip=s>0)
        fill('Bonnet fold',white,[(hp(s,u),V(hp(s,u))+V((s*.003,0,-.039))) for u in rng(0,1,41)],flip=s>0)
        angles=rng(.199,pi-.199,70)
        def eyebrow(a,r):
            y=1.70+r*cos(a);z=.38815+r*sin(a)
            return (s*(.9275-.007*((r-.474)/.023)**2),y,z)
        grid('Flare trim',dark,angles,rng(.452,.50,6),eyebrow,flip=s>0)
        fill('Arch pinch',white,[(eyebrow(a,.5),(s*.899,1.70+.524*cos(a),.38815+.524*sin(a))) for a in angles],flip=s>0)
        fill('Wheelhouse',rub,[(eyebrow(a,.452),(s*.504,1.70+.452*cos(a),.38815+.452*sin(a))) for a in angles],flip=s<0)
        box('Mud apron',rub,(s*.775,1.235,.397),(.286,.023,.244),.011,rot=(-.12,0,0))
        # grille, side intakes and layered lamp reflectors
        def patch(name,m,coords,d,e=.004,edgecol=rub,p=None):
            decal(name,m,coords,lambda x,z:fwd(x*s,z,d),p,e,edgecol,flip=s>0)
        def strip(name,m,coords,d,r):
            line(name,m,[fwd(q.x*s,q.y,d) for q in spline(coords,6,False)],r,n=8)
        patch('Fog surround',dark,[(.568,.638),(.641,.788),(.723,.808),(.825,.823),(.822,.572),(.789,.529),(.649,.516)],.013,.009,dark)
        patch('Fog bezel',slot,[(.675,.641),(.715,.728),(.793,.759),(.794,.622),(.764,.584),(.705,.59)],.028)
        strip('Lower wing trim',chrome,[(.587,.659),(.642,.556),(.704,.543),(.801,.558),(.826,.627)],.027,.009)
        for i in range(3):strip('Air blade',gun,[(.624+.01*i,.69+.027*i),(.687+.01*i,.702+.027*i),(.791,.72+.027*i)],.023,.0035)
        def optic(x,z,r,d):
            normal=V((s*.83*(x/.85)**2.8,1,.012)).normalized()
            c=V(fwd(x*s,z,d))
            for j,(m,a,b,w) in enumerate([(ink,-.018,.002,1.07),(chrome,.002,.007,.962),(gun,.007,.009,.824),(slot,.009,.011,.679),(lens,.011,.013,.575),(light,.013,.014,.313)]):
                tube('Optic barrel',m,c+a*normal,c+b*normal,r*w,n=32)
        optic(.747,.659,.047,.035)
        bezel=[(.408,.950),(.478,1.016),(.644,1.019),(.835,.986),(.837,.891),(.795,.854),(.63,.84),(.508,.855)]
        patch('Headlamp housing',ink,bezel,.041,.009,gun)
        for x,z,r in [(.578,.936,.064),(.719,.927,.055)]:optic(x,z,r,.058)
        for i in range(4):
            a=.786+.012*i
            strip('Turn prism',amber,[(a,.88),(a+.001,.948)],.059,.0044)
        strip('LED guide',light,[(.449,.967),(.532,.996),(.685,.993),(.808,.967)],.067,.0076)
        strip('Chrome underline',chrome,[(.47,.944),(.525,.872),(.681,.859),(.795,.869)],.064,.0095)
        patch('Light lens',lens,bezel,.076,.003,chrome)
    # Wide hexagonal grille with individual vent openings
    mask=[(-.469,.554),(-.552,.642),(-.492,.818),(-.403,.985),(-.312,1.023),(.312,1.023),(.403,.985),(.492,.818),(.552,.642),(.469,.554),(.261,.546),(-.261,.546)]
    def mouth(x,z,d):
        return fwd(x,z,d+.023*smooth((z-.918)/.082))
    decal('Intake',slot,mask,lambda x,z:mouth(x,z,.013),edge=.029,edgemat=gun,flip=True)
    line('Radiator frame',chrome,[mouth(q.x,q.y,.039) for q in spline(mask)],.008,n=8,closed=True)
    for i in range(9):
        z=.588+i*.048
        for j in range(-10,11):
            x=(j-.5*(i%2))*.054
            if abs(x)>.489-.43*max(0,z-.675):continue
            line('Louver cells',dark,[mouth(x+.03*cos(a),z+.029*sin(a),.024) for a in rng(pi/6,pi/6+2*pi,6)[:-1]],.0031,n=4,closed=True)
    for z,w in [(.746,.483),(.82,.458),(.96,.392)]:
        line('Intake vanes',gun,[fwd(x,z,.044) for x in rng(-w,w,36)],.008)
    for s in (-1,1):line('Brushed bridge',chrome,[fwd(s*x,.942+.029*x,.056) for x in rng(.085,.432,18)],.015,n=9)
    blob('Centre badge',ink,(0,2.658,.914),(.129,.021,.077),n=36)
    line('Centre bezel',chrome,[(.119*cos(t),2.676,.914+.068*sin(t)) for t in rng(0,2*pi,48)[:-1]],.006,n=8,closed=True)
    mark('Nose lettering',chrome,'4 X 4',(0,2.682,.916),.055)
    box('Skid plate',gun,(0,2.579,.447),(.995,.129,.088),.035)
    for x in rng(-.346,.346,6):box('Skid vents',slot,(x,2.643,.453),(.089,.01,.029),.005,steps=2)
    box('Bumper plate',rub,(0,2.6715,.647),(.467,.039,.151),.008)
    box('Enamel',ink,(0,2.6915,.647),(.452,.005,.137),.002)
    mark('Registration',white,'PV  02',(0,2.6944,.648),.121,weight=.0006,wide=1.25)
    for s in (-1,1):tube('Plate bolts',chrome,(.206*s,2.693,.625),(.206*s,2.695,.625),.005,n=8)

def chassis():
    box('Powertrain',slot,(0,1.813,.777),(.91,1.23,.646),.081)
    box('Engine shield',rub,(0,1.75,.402),(.914,1.37,.116),.035)
    box('Fuel tank',dark,(-.035,-.578,.415),(.845,.913,.26),.082)
    for y in (1.70,-1.385):
        tube('Axle',dark,(-.709,y,.388),(.709,y,.388),.071)
        blob('Differential',gun,(0,y,.386),(.141,.162,.133))
        for s in (-1,1):
            tube('Damper',dark,(s*.375,y,.399),(s*.474,y+.115,.706),.037)
            line('Coils',gun,[(s*.403+.083*sin(t),y+.056+.083*cos(t),.422+.006*t) for t in rng(0,42,109)],.011)
    tube('Prop shaft',gun,(0,-1.385,.392),(0,1.70,.403),.049)
    for s in (-1,1):
        box('Ladder frame',dark,(s*.405,-.049,.457),(.096,4.842,.139),.016)
        for i in range(4):line('Rear springs',gun,[(s*.548,-1.385+t,.328+i*.012+.28*t*t) for t in rng(-.555,.555,16)],.011)
    for y in (-2.32,-1.92,-.91,-.114,.78,1.95):
        box('Cross brace',slot,(0,y,.49),(.911,.089,.070),.009)
    tube('Spare',rub,(0,-1.974,.322),(0,-1.974,.56),.365,n=40)
    tube('Spare',gun,(0,-1.974,.306),(0,-1.974,.324),.219,n=34)
    line('Tailpipe',gun,spline([(.35,.98,.365),(.35,-.95,.33),(.36,-1.41,.53),(.528,-1.928,.344),(.614,-2.444,.312)],6,False),.033,n=12)
    tube('Tip',chrome,(.598,-2.342,.32),(.628,-2.507,.31),.041)
    tube('Outlet',slot,(.628,-2.507,.31),(.628,-2.509,.31),.037)

