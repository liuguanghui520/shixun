"""Drive E source probes. Run from the project root after loading Use-CarPaths."""
import ctypes as c
from datetime import datetime
from pathlib import Path
import sys,os,json,hashlib,subprocess,re
here=Path(__file__).resolve().parent
root=here.parents[4]
web=root/'web/wash-c'
runtime=root/'engine/CarTwinWashC/Assets/CarRuntime'
stage=root/'.cache/driveE/R1/tests'
assert root.drive.upper()=='D:' and Path.cwd()==root and Path(os.environ['CAR_PROJECT_ROOT'])==root
assert stage.resolve()==stage
stage.mkdir(parents=True,exist_ok=True)
data=Path(os.environ.get('TUANJIE_DATA','D:/TuanJie/2022.3.62t20/Editor/Data'))
mono=data/'MonoBleedingEdge'
managed=data/'Managed/UnityEngine'
env=dict(os.environ,TEMP=str(stage),TMP=str(stage),TMPDIR=str(stage),MONO_PATH=str(managed),
         DOTNET_CLI_HOME=str(stage),DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_PROCESSOR_COUNT='1',
         PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',NODE_DISABLE_COMPILE_CACHE='1',UV_THREADPOOL_SIZE='1')
def stamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')
def mem():
    v=(c.c_size_t*14)()
    if not c.windll.psapi.GetPerformanceInfo(c.byref(v),c.sizeof(v)):raise OSError('GetPerformanceInfo')
    return [round(i*v[10]/2**20,1) for i in (v[5],v[2]-v[1])]
def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()
def save(name,data):
    (stage/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def call(label,cmd,cwd=stage):
    mb=mem()
    light=label=='offline' or label.endswith('.js')
    ram,commit,peakLimit=(1280,1280,150) if light else (2048,3072,600)
    if not light and '--link-tail' in sys.argv:ram,commit,peakLimit=2048,2048,250
    if not light and '--low' in sys.argv:ram,commit,peakLimit=1536,2048,120 if label=='compile' else 80
    if label.startswith(('scene','driveE')):peakLimit=260
    if mb[0]<ram or mb[1]<commit:
        print('HOLD',stamp(),mb,flush=True)
        raise SystemExit(75)
    record={'begin':stamp(),'memoryMiB':mb}
    print(label,record,flush=True)
    with (stage/(label+'.log')).open('wb') as log:
        proc=subprocess.Popen(list(map(str,cmd)),cwd=cwd,env=env,stdout=log,stderr=subprocess.STDOUT)
        peak=0
        while True:
            counters=(c.c_size_t*12)()
            counters[0]=c.sizeof(counters)
            if c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(int(proc._handle)),c.byref(counters),c.sizeof(counters)):
                peak=max(peak,counters[1],counters[8])
            try:
                status=proc.wait(.10)
                break
            except subprocess.TimeoutExpired:
                m=mem()
                if m[0]<ram or m[1]<commit or peak>=peakLimit*2**20:
                    proc.terminate();proc.wait()
                    print('HOLD',stamp(),m,peak,flush=True)
                    raise SystemExit(75)
    output=(stage/(label+'.log')).read_text(encoding='utf-8-sig',errors='replace')
    record.update(end=stamp(),returncode=status,peakMiB=round(peak/2**20,2),
                  logSHA256=sha(stage/(label+'.log')))
    if label.endswith('.js'):
        record.update({k:int(v) for k,v in re.findall(r'^# (tests|pass|fail|skipped|cancelled) (\d+)',output,re.M)})
        record['failed']=re.findall(r'^not ok \d+ - (.*)',output,re.M)
    if label=='offline':
        record['cases']=re.search(r'Ran \d+ tests',output)[0] if 'Ran ' in output else ''
    save(label+'.json',record)
    print(record,flush=True)
    if status:
        print(output[-1450:],flush=True)
    return status
def patch(text,was,now):
    assert text.count(was)==1,was
    return text.replace(was,now)
def offline():
    orig=root/'tools/wash_c/test_offline.py'
    # Preserve original __file__, namespace, negative cases and socket audit hooks.
    text=patch(orig.read_text(encoding='utf8'),'.cache/driveD/03/tmp','.cache/driveE/R1/tests/fixtures')
    (stage/'offline.py').write_text('__file__='+repr(str(orig))+'\nexec(compile('+repr(text)+',__file__,"exec"))',encoding='utf8')
    return call('offline',[root/'.venv/Scripts/python.exe','-I','-B','offline.py','-v'])
def webcheck(files):
    failed=0
    for f in files:
        cmd=['node','--max-old-space-size=128','--test','--test-isolation=none','--test-concurrency=1',
             '--test-reporter=tap']
        if f in ('scene.test.js','E'):
            cmd[1:2]=['--max-old-space-size=162','--max-semi-space-size=2','--optimize-for-size','--lite-mode']
        if f=='scene.test.js':
            for i,pattern in enumerate(('^[A-Fa-f]','^[G-Qg-q]','^[R-Zr-z]')):
                failed+=call('scene'+str(i)+'.test.js',cmd+['--test-name-pattern='+pattern,'tests/'+f],web)
            continue
        if f=='E':
            cmd+=['--test-name-pattern=^(?:Drive [DE] |Merged preview |Wide prep pure mode|Bed prep in pure mode)','--import',(here/'driveE.mjs').as_uri(),'tests/scene.test.js']
            f='driveE.test.js'
        else:
            cmd+=['tests/'+f]
        failed+=call(f,cmd,web)
    return failed
def engine():
    for lock in (root/'.cache/washC/delivery/building.lock',runtime.parents[1]/'Temp/TuanjieLockfile',
                 runtime.parents[1]/'Temp/UnityLockfile'):
        if lock.exists() and '--link-tail' not in sys.argv:
            print('HOLD',stamp(),lock.name)
            return 75
    prior=root/'modeling/SolarTower/DriveD/Integration'
    text=(prior/'TestBridge.cs').read_text(encoding='utf8').replace('Stand','SolarPark')
    i=text.index('    static class ServiceRig')
    j=text.index('    sealed class Actor')
    text=text[:i]+text[j:]
    for was,now in [
        ('Keys("b");Step(dt);','Keys("b");Keys();Until(()=>Car.Pose.speed==0,"park truck before switch",1200,dt);'),
        ('for(int k=0;Car.Pose.z>-349 && k*dt<120;k++)','''
            float decel=id=="CAR_001"?4.6f:5.8f;
            float brakeAt=-349+(id=="CAR_001"?40*40:54*54)/(2*decel*3.6f*3.6f);
            for(int k=0;Car.Pose.z>brakeAt && k*dt<120;k++)'''),
        ('Check(Car.Pose.z<=-349,"straight approach blocked ', 'Check(Car.Pose.z<=brakeAt,"straight approach blocked '),
        ('Keys("b");Keys();Step(dt);','''
            Keys("b");Keys();
            for(int k=0;Car.Pose.speed>0 && k*dt<5;k++){
                float expected=Max(0,Car.Pose.speed-dt*decel*3.6f);
                Step(dt);
                Check(Abs(Car.Pose.speed-expected)<.001f,"wrong braking after release");
                if(Car.Pose.speed>5)Check(!DriveDCanUse(DriveDRange(out _,out _)),"moving interaction");
            }
            Check(Car.Pose.speed==0 && Car.Pose.z<=-348.95f && Car.Pose.z>=-351,"stop at approach");'''),
        ('Keys("b");Step();Check(!Car.Patrol && Car.Pose.speed==0,"brake override");', '''
            float v=Car.Pose.speed;
            Keys("b");Keys();
            Check(!Car.Patrol,"brake takes over before next frame");
            for(int i=0;i<100 && v>0;i++)
            {
                Step();
                float expected=Max(0,v-.05f*4.6f*3.6f);
                Check(Abs(Car.Pose.speed-expected)<.001f,"braking rate");
                v=Car.Pose.speed;
            }
            Check(!Car.Patrol && Car.Pose.speed==0,"brake override");'''),
        ('internal SolarPark Wash=>this;', 'internal SolarPark Wash=>this; internal readonly ServiceRig Arm=new ServiceRig(); internal float Progress;'),
        ('internal void Reset(){}','internal void Reset(){Progress=0;}'),
        ('internal float time;', 'internal float time,angle,errorMM;internal bool engaged,reset;'),
        ('vehicle.ArmActual=washing.Current.arm;', 'vehicle.ArmActual=washing.Current.arm;\n                FeedWash();'),
        ('track.eulerAngles=new Vector3(0,-90,0);','track.eulerAngles=new Vector3(0,-90,0);\n                FeedRig();'),
        ('            Traffic();','            DriveETests();\n            Traffic();')]:
        text=patch(text,was,now)
    (stage/'Bridge.cs').write_text(text,encoding='utf8')
    rig=(runtime/'ServiceRig.cs').read_text(encoding='utf8')
    rig=rig[:rig.index('    static readonly int Signals')]+rig[rig.index('    public static readonly Vector3 Socket'):]
    rig=rig[:rig.index('    public ServiceRig(Material')]+rig[rig.index('    public static float Ease'):]
    rig=rig[:rig.index('    public int Draw(')]+' }\n}\n'
    rig=rig.replace('Transform body','Matrix4x4 body').replace('body.localToWorldMatrix','body')
    rig=rig.replace('Matrix4x4.TRS','TRS').replace('Quaternion.AngleAxis','AA')
    rig='\n'.join(x for x in rig.splitlines() if 'surface.SetVector' not in x and 'Unity.Collections' not in x)
    (stage/'Rig.cs').write_text(rig,encoding='utf8')
    retainer=(runtime/'DriveERetainer.cs').read_text(encoding='utf8')
    retainer=retainer[:retainer.index('        int DrawRetainer')].replace('Quaternion.AngleAxis','AA')+' }\n}\n'
    (stage/'Retainer.cs').write_text(retainer,encoding='utf8')
    sources=[runtime/(name+'.cs') for name in ('DriveDBridge','DriveDFleet','DriveDVehicle','DriveDJob',
        'DriveDAlign','DriveDPath','DriveDPathBounds','DriveDPathCrossing','DriveDMotion','DriveDPatrol',
        'DriveDSite','WashCControl','DriveETasks','DriveENavigation')]
    sources.extend([stage/'Bridge.cs',stage/'Rig.cs',stage/'Retainer.cs',prior/'Traffic.cs',here/'DriveETests.cs'])
    motion=runtime.parent/'Resources/Works/ServiceMotion.bytes'
    inputs=sources+[motion,runtime/'ServiceRig.cs',runtime/'DriveERetainer.cs',prior/'TestBridge.cs',here/'run.py']
    hashes={str(p.relative_to(root)):sha(p) for p in inputs}
    status=call('compile',[data/'NetCoreRuntime/dotnet.exe',data/'DotNetSdkRoslyn/csc.dll',
         '/nologo','/noconfig','/nostdlib','/parallel-','/langversion:9','/define:UNITY_EDITOR',
         '/nowarn:0649,0414,0169','/out:bridge.exe','/target:exe',f'/r:{managed}/UnityEngine.CoreModule.dll',
         *[f'/r:{mono}/lib/mono/4.8-api/{x}.dll' for x in
           ['mscorlib','System','System.Core','Facades/netstandard']],*sources])
    if status:return status
    status=call('bridge',[mono/'bin/mono.exe','bridge.exe',motion])
    assert hashes=={str(p.relative_to(root)):sha(p) for p in inputs}
    save('inputs.json',hashes)
    return status
if __name__=='__main__':
    op=sys.argv[1]
    if op=='engine':sys.exit(engine())
    if op=='offline':sys.exit(offline())
    if op=='web':sys.exit(webcheck(sys.argv[2:] or [p.name for p in sorted((web/'tests').glob('*.test.js'))]))
    if op=='memory':print(stamp(),mem())
