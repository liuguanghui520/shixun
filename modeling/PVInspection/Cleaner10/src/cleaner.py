"""High-clearance implement carrier with double-curved glazed cab, front tool frame and articulated washer."""
from parts import *
import parts, cockpit

def build(root):
    parts.body=root
    doors={k:empty('Door_'+k,(s*1.027,1.924,1.50),root) for k,s in [('FL',-1),('FR',1)]}
    cockpit.build(root,doors)
    cab(doors);bonnet();flush()
    if '--cab' not in sys.argv:
        import axles
        axles.build(root)
    if '--dry' not in sys.argv:
        import wash
        prior=set(bpy.context.scene.objects)
        wash.build(empty('WashSystem',parent=root))
        animate(wash,[o for o in bpy.context.scene.objects if o not in prior])
    empty('AxleDatum',(0,.010,0),root)
def animate(wash,items):
    scene=bpy.context.scene;scene.render.fps=25;scene.frame_start=1;scene.frame_end=101
    # Identify the driven nodes before baking. Static subassemblies remain instanced.
    def set_u(u):wash.pose(min(1,u/.84),2*pi*max(0,(u-.84)/.16));bpy.context.view_layer.update()
    set_u(0)
    ref={ob:ob.matrix_basis.copy() for ob in items};moving=set()
    for t in [.23,.51,.77,.9,1]:
        set_u(t)
        for ob,ma in ref.items():
            if ob.matrix_basis!=ma:moving.add(ob)
    print('Moving equipment',len(moving))
    for i in range(101):
        set_u(i/100)
        for ob in moving:
            for name in ('location','rotation_quaternion' if ob.rotation_mode=='QUATERNION' else 'rotation_euler','scale'):
                ob.keyframe_insert(data_path=name,frame=i+1)
    for ob in moving:
        for curve in ob.animation_data.action.fcurves:
            for pt in curve.keyframe_points:pt.interpolation='LINEAR'
    scene.frame_set(1);set_u(0)
aqua=mat('Fleet_Cyan','059EA8',.38,.265,.23)
slate=mat('Cab_Graphite','263440',.38,.288,.31)
reflect=mat('Road_Reflective','E9F3EA',.27,.265,.1,.26)
led=mat('Warning_LED','FFA119',.07,.242,.46,1.6)
def cab(doors):
    box('Cab sole',dark,(0,1.423,1.378),(1.984,1.697,.098),.042)
    box('Firewall',rub,(0,2.216,1.567),(1.93,.075,.376),.034)
    box('Dashboard shelf',slate,(0,2.27,1.754),(1.946,.269,.049),.021)
    box('Rear wall',white,(0,.602,1.717),(1.985,.103,.746),.044)
    box('Rear trim',liner,(0,.65,1.737),(1.792,.055,.627),.024)
    box('Cab glass',sideglass,(0,.607,2.413),(1.57,.016,.682),.008)
    box('Rear rail',white,(0,.605,2.757),(1.974,.105,.093),.042)
    box('Rear frame',rub,(0,.583,2.095),(1.586,.038,.056))
    for x in (-.777,-.296,.296,.777):box('Sliding frame',rub,(x,.604,2.412),(.046,.057,.658),.019)
    box('Header',white,(0,1.274,2.831),(1.98,1.446,.141),.069,steps=5)
    box('Liner',liner,(0,1.257,2.793),(1.899,1.354,.039),.017)
    for x in [-.727,-.435,0,.435,.727]:
        box('Roof channel',white,(x,1.235,2.897),(.124,1.128,.046),.023)
    def front(x,t):
        return (x*(.973-.042*t),mix(2.381,1.937,t)+(.093-.067*t)*(1-x*x),1.735+1.063*t+.008*(1-x*x))
    grid('Panoramic glass',glass,rng(-1,1,36),16,front,flip=True)
    for t in [0,1]:
        line('Windshield seal',rub,[front(u,t) for u in rng(-1,1,32)],.026,n=10)
    line('Cab visor',ink,[V(front(u,1))+V((0,.054,.005-.04*(1-u*u))) for u in rng(-1,1,40)],.051,n=12)
    for u in [-.63,0,.63]:
        arm=V(front(u-.206,.007))
        pts=[V(front(u+.277*k,.083+.04*k))+V((0,.015,.009)) for k in rng(-1,1,15)]
        line('Blade',rub,pts,.014)
        line('Wiper',dark,[arm,arm+V((.045,.023,.036)),pts[7]+V((0,.015,.012)),pts[7]],.013)
        tube('Wiper bolt',gun,arm,arm+V((0,.04,.02)),.024,n=12)
    for s,k in [(-1,'FL'),(1,'FR')]:
        p=doors[k]
        box('Cab return',white,(s*.897,.633,2.377),(.189,.16,.807),.036)
        box('C pillar',white,(s*.972,.652,2.073),(.066,.154,1.418),.031)
        box('Inner pillar',liner,(s*.924,.692,2.013),(.073,.083,1.312),.031)
        box('Lower return',white,(s*.982,1.412,1.414),(.087,1.506,.169),.031)
        box('Running stripe',slate,(s*1.024,1.36,1.384),(.007,1.443,.042))
        pts=[V(front(s,t)) for t in rng(0,1,16)]
        line('Front rubber',rub,pts,.044,n=12)
        line('A pillar',white,[q+V((s*.022,-.024,0)) for q in pts],.05,n=12)
        box('Hinge post',white,(s*.97,1.978,2.093),(.07,.095,1.356),.029)
        box('Cab chin',white,(s*.965,2.175,1.57),(.107,.426,.359),.048)
        def tri(y,z):return (s*(.992-.043*(z-1.74)),y,z)
        decal('Corner window',sideglass,[(1.998,1.724),(2.364,1.724),(1.998,2.614)],tri,edge=.02,edgemat=rub,curved=False,flip=s<0)
        box('Door metal',white,(s*.981,1.328,1.684),(.087,1.186,.355),.035,p,steps=4)
        box('Lower cut',rub,(s*.939,1.325,1.668),(.057,1.189,.328),.024,p)
        box('Shoulder',aqua,(s*1.025,1.328,1.535),(.003,1.145,.026),.001,p)
        mark('Fleet number',slate,'10',(s*1.026,1.691,1.66),.201,p,s*pi/2)
        mark('Unit',slate,'SOLAR     /     SERVICE',(s*1.026,1.255,1.632),.039,p,s*pi/2)
        for y in (.778,1.876):
            box('Sash',white,(s*.99,y-.017,2.277),(.07,.078,.919),.027,p)
            box('Window seal',rub,(s*.977,y+(.049 if y<1 else -.049),2.301),(.065,.034,.951),.013,p)
        box('Door crown',white,(s*.985,1.303,2.723),(.079,1.106,.09),.034,p)
        box('Top seal',rub,(s*.982,1.328,2.678),(.065,1.053,.038),.018,p)
        box('Main window',sideglass,(s*.99,1.328,2.258),(.009,1.024,.832),.004,p)
        line('Belt rubber',rub,[(s*1.007,.786,1.852),(s*1.007,1.883,1.852)],.016,p)
        box('Sliding window',rub,(s*.991,1.495,2.26),(.03,.022,.83),.009,p)
        box('Grip well',dark,(s*1.028,.904,1.716),(.016,.22,.077),.007,p)
        box('Grip',gun,(s*1.053,.904,1.717),(.043,.189,.037),.017,p)
        for y in (.824,.984):box('Grip base',ink,(s*1.038,y,1.717),(.046,.026,.04),.012,p)
        for z in (1.504,1.79):
            box('Door hinges',gun,(s*1.018,1.925,z),(.028,.109,.045),.008)
            tube('Pin',chrome,(s*1.034,1.925,z-.03),(s*1.034,1.925,z+.03),.011,n=12)
        # Fixed forward mirrors and wide-angle pods 
        line('Mirror rail',dark,spline([(s*.959,2.014,2.616),(s*1.035,2.142,2.612),(s*1.268,2.207,2.58),(s*1.308,2.224,2.471),(s*1.308,2.224,1.916),(s*1.284,2.235,1.86),(s*1.139,2.258,1.815),(s*1.003,2.28,1.818)],5,False),.018,n=9)
        for z,h in [(2.355,.351),(2.066,.18)]:
            box('Wide angle mirror',dark,(s*1.246,2.193,z),(.2,.129,h),.058)
            box('Mirror inset',mirror,(s*1.246,2.131,z),(.179,.024,h-.024),.012)
            box('Mirror back',slate,(s*1.246,2.254,z),(.152,.016,h-.064),.008)
        for z in (1.823,2.637):box('Mirror joint',dark,(s*.992,2.27 if z<2 else 2.004,z),(.094,.11,.116),.034)
        x=s*.796
        box('Beacon plinth',rub,(x,1.692,2.903),(.202,.208,.06),.029)
        tube('Beacon',gun,(x,1.692,2.928),(x,1.692,2.96),.076)
        tube('Beacon',amber,(x,1.692,2.955),(x,1.692,3.082),.071)
        for j in range(5):tube('Beacon Fresnel rings',led,(x,1.692,2.97+j*.019),(x,1.692,2.977+j*.019),.072,n=24)
        blob('Beacon dome',amber,(x,1.692,3.079),(.071,.071,.016))
        for y in (.712,1.551):box('Roof cleat',gun,(s*.868,y,2.91),(.082,.127,.046),.011)
        line('Roof rail',slate,[(s*.868,.712,2.916),(s*.868,.782,2.961),(s*.868,1.483,2.961),(s*.868,1.551,2.916)],.016)


def bonnet():
    def zhood(y,u):
        return 1.729-.097*(y-2.18)-.224*smooth((y-2.609)/.291)-.081*u*u-.063*u**12+.052*bump(abs(u)-.72,.113)
    def stop(u):return 2.953-.15*u**4
    def hood(u,t):
        y=mix(2.196,stop(u),t)
        return 1.087*u,y,zhood(y,u)
    grid('Bulldog hood',white,rng(-1,1,64),29,hood)
    grid('Front bulkhead',white,rng(-1,1,44),8,lambda u,t:(u*1.087,stop(u),mix(1.122,zhood(stop(u),u),t)),flip=True)
    box('Engine bay',slot,(0,2.185,1.114),(1.172,1.178,.56),.099)
    line('Hood reveal',rub,[hood(u,1) for u in rng(-1,1,60)],.006)
    box('Cab shield',slate,(0,2.925,1.199),(1.329,.156,.459),.073)
    # Horizontal vanes over a die-cut wire screen
    box('Radiator',slot,(0,3.003,1.231),(1.193,.041,.342),.019)
    for i in range(36):
        x=(i-17.5)*.032
        box('Fins',dark,(x,3.023,1.233),(.009,.011,.298),.002,steps=1)
    for z,w in [(1.103,.58),(1.212,.57),(1.321,.538)]:
        box('Slats',gun,(0,3.035,z),(w*2,.053,.034),.014)
        box('Extruded edge',chrome,(0,3.061,z+.012),(w*1.93,.005,.006),.002,steps=1)
    box('Heavy bumper',slate,(0,2.89,.839),(2.288,.329,.541),.08,steps=5)
    box('Push frame',dark,(0,3.015,.82),(1.078,.13,.448),.047)
    for x in (-.381,.381):
        box('Mount',gun,(x,2.923,.834),(.152,.298,.621),.025)
        for z in [.61,.87,1.047]:tube('Clevis',chrome,(x,3.062,z),(x,3.08,z),.036,n=6)
    for s in (-1,1):
        def f(y):return max(.625,min(1.344,1.35-1.81*(y-1.96)**2))
        def low(y):return .646+sqrt(max(0,.719**2-(y-1.96)**2))
        def arches(y):return max(f(y),low(y))
        # A single-piece flared fender that terminates above the treaded steps 
        def flare(u):
            y=1.96+.756*cos(u)
            z=.602+.764*sin(u)
            return y,z
        th=rng(.055,pi-.055,70)
        grid('Wheel well',rub,rng(.582,1.145,4),th,lambda x,a:(s*x,*flare(a)),flip=s>0)
        for h,m in [(.005,dark),(.068,slate)]:
            grid('Wheel arch',m,th,4,lambda a,u:(s*(1.132+.018*sin(pi*u)),1.96+(.756+h+.063*u)*cos(a),.602+(.764+h+.063*u)*sin(a)),flip=s>0)
        line('Arch lip',gun,[(s*1.144,1.96+.823*cos(a),.602+.834*sin(a)) for a in th],.009)
        grid('Wing fairing',white,rng(1.946,2.8,40),8,lambda y,t:(s*1.087,y,mix(max(1.13,arches(y)),zhood(y,s),t)),flip=s<0)
        box('Wing deck',white,(s*.817,1.963,1.403),(.541,1.352,.117),.043)
        for i in range(4):
            x=.709+i*.088
            line('Cast edge',white,[(s*x,y,zhood(y,x/1.087)+.001) for y in rng(2.281,2.621,16)],.008)
        box('Side blade',dark,(s*1.091,2.53,1.443),(.016,.249,.087),.008)
        box('Indicator',amber,(s*1.101,2.536,1.448),(.009,.166,.039))
        for j in range(4):
            y=2.297+j*.058
            line('Slotted louvers',slate,[(s*1.087,y,1.547),(s*1.087,y+.038,1.5)],.008)
        line('Fender welt',rub,[(s*1.087,y,zhood(y,1)) for y in rng(2.201,2.795,28)],.006)
        for u in (.42,.51,.60):
            line('Inlet',slot,[(s*(.12+t*.408),mix(2.196,stop(.5),u),zhood(mix(2.196,stop(.5),u),(.12+t*.408)/1.087)) for t in rng(0,1,16)],.013)
        # Bumper pods with independent light sources behind clear covers
        box('Lamp gasket',rub,(s*.897,3.033,.874),(.431,.079,.232),.036)
        box('Lamp basin',ink,(s*.897,3.058,.874),(.406,.033,.206),.016)
        for x in [.813,.971]:
            for r,m,y in [(.076,chrome,3.074),(.062,gun,3.075),(.05,ink,3.076),(.034,light,3.077)]:
                tube('Projectors',m,(s*x,3.071,.874),(s*x,y,.874),r,n=22)
        box('Lamp lens',lens,(s*.893,3.078,.874),(.381,.004,.188),.002)
        box('Bumper marker',amber,(s*1.076,3.074,.874),(.029,.009,.163))
        box('Side work light',dark,(s*1.041,2.304,2.203),(.133,.14,.146),.04)
        tube('Work light',chrome,(s*1.041,2.374,2.203),(s*1.041,2.401,2.203),.063,n=24)
        tube('Work light',light,(s*1.041,2.401,2.203),(s*1.041,2.405,2.203),.052,n=24)
        line('Work bracket',dark,[(s*.976,2.216,2.202),(s*1.041,2.26,2.202)],.023)
        for z in (.643,1.048):
            box('Caution',aqua,(s*.920,3.046,z),(.262,.011,.026),.005)

