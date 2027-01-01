#if UNITY_EDITOR
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.LowLevel;
using CarTwin.Runtime;
using Object = UnityEngine.Object;

// Observe real Update and LateUpdate. Do not seek, rewrite poses or reset the
// fleet. Primary images always use the application's lens. Inspection views
// have separate metadata and restore the live camera before yielding the frame.
public static class DriveDReview
{
    const BindingFlags Fields=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
    const string Session="CarTwin.DriveD.Review.1";
    const int Width=800,Height=450;
    const string Wash="CAR_001",Pickup="CAR_002",Rover="CAR_003";
    [Serializable] class Car {public string vehicleId="";public float x=0,z=0,yaw=0,speed=0;}
    [Serializable] class Proof {
        public string vehicleId="",mode="",reason="",phase="";
        public float speed=0,progress=0;
        public int frameCount=0;
        public bool canInteract=false,paused=false;
        public Car[] cars=Array.Empty<Car>();
    }
    [Serializable] class Work { public float progress=0,phaseT=0;public bool contact=false; }
    [Serializable] class Service {public float time=0;public bool engaged=false,reset=false;}
    [Serializable] class Pose {
        public int frame,flags;
        public double clock;
        public string stage,owner,site;
        public float delta,rootYaw;
        public Vector3 root,eye,left,right,n1,n2,shadow1,shadow2;
        public Vector4 controls,mirror;
        public Quaternion camera;
        public float fov;
        public Vector3[] wheels;
        public Quaternion[] spin;
        public bool escort1,escort2,escort3;
    }
    [Serializable] class Sample {
        public string api,editor,gpu,format,vehicle,mode,stage,lens;
        public Vector3 eye;
        public Quaternion rotation;
        public float fov;
        public int width,height,frame,passes,tier;
        public bool hdr,post,resolve,grade;
        public float ev;
    }
    static int age,seen=-1,initial,sequence,shots;
    static string output,fault,current,stage;
    static bool ending,attached,finished,wantsW;
    static double deadline,stageSeconds,totalSeconds;
    static PlayerLoopSystem prior;
    static CarBridge bridge;
    static Camera view;
    static Transform root;
    static Transform[] wheels;
    static RenderTexture linear,srgb;
    static StreamWriter trace;
    static object site,picture;
    static readonly System.Collections.Generic.HashSet<string> taken=new System.Collections.Generic.HashSet<string>();
    static void Check(bool ok,string message) { if(!ok)throw new InvalidOperationException(message); }

    static object Get(object obj,string key)
    {
        Type type=obj.GetType();
        FieldInfo field=type.GetField(key,Fields);
        if(field!=null)return field.GetValue(obj);
        PropertyInfo prop=type.GetProperty(key,Fields);
        if(prop!=null)return prop.GetValue(obj);
        throw new MissingMemberException(type.FullName,key);
    }
    static string FileAt(string name)=>Path.Combine(output,name);
    public static void Run()
    {
        Check(Application.isBatchMode && !EditorApplication.isPlayingOrWillChangePlaymode,"Fresh batch only");
        var dir=Environment.GetEnvironmentVariable("CAR_DRIVED_QA");
        string path=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../.cache/driveD/QA"));
        Check(Directory.GetParent(Application.dataPath).Name=="CarTwinWashC" && !string.IsNullOrEmpty(dir) &&
              string.Equals(Directory.GetParent(dir).FullName,path,StringComparison.OrdinalIgnoreCase)
              && Directory.Exists(dir) && File.Exists(Path.Combine(dir,"preflight.json"))
              && !File.Exists(Path.Combine(dir,"trace.jsonl")),"Unexpected path");
        Check(SystemInfo.graphicsDeviceType==GraphicsDeviceType.Direct3D11,"D3D11 required");
        Check(QualitySettings.activeColorSpace==ColorSpace.Linear,"Linear target required");
        EditorSceneManager.OpenScene("Assets/Start.unity",OpenSceneMode.Single);
        SessionState.SetString(Session,dir);
        Resume();
        EditorApplication.EnterPlaymode();
    }
    [InitializeOnLoadMethod] static void Resume()
    {
        output=SessionState.GetString(Session,"");
        if(!Application.isBatchMode || string.IsNullOrEmpty(output))return;
        deadline=EditorApplication.timeSinceStartup+900;
        Application.logMessageReceived-=Observe;
        Application.logMessageReceived+=Observe;
        EditorApplication.update-=Step;
        EditorApplication.update+=Step;
    }
    static void Observe(string s,string stack,LogType kind)
    {
        if(ending || fault!=null)return;
        if(kind==LogType.Exception || kind==LogType.Assert || kind==LogType.Error ||
           s.Contains("Shader error in") || s.Contains("Falling back to hemispherical fill"))fault=s+"\n"+stack;
    }
    static void Exit(int code,string note)
    {
        if(ending)return;
        ending=true;
        EditorApplication.update-=Step;
        Application.logMessageReceived-=Observe;
        SessionState.EraseString(Session);
        if(attached)PlayerLoop.SetPlayerLoop(prior);
        trace?.Dispose();
        if(view!=null)view.targetTexture=null;
        foreach(var buf in new[]{linear,srgb})if(buf!=null){buf.Release();Object.Destroy(buf);}
        if(code!=0)Debug.LogError("[DriveDReview] FAIL "+note);
        else Debug.Log("[DriveDReview] PASS "+note);
        EditorApplication.Exit(code);
    }
    static void Step()
    {
        if(ending)return;
        try {
            if(fault!=null)throw new InvalidOperationException(fault);
            if(finished){Exit(0,shots+" shots");return;}
            Check(EditorApplication.timeSinceStartup<deadline,"Timeout "+stage);
            if(!EditorApplication.isPlaying || EditorApplication.isCompiling)return;
            EditorApplication.QueuePlayerLoopUpdate();
            if(attached || Time.frameCount<2)return;
            bridge=Object.FindObjectOfType<CarBridge>();
            if(bridge!=null)Setup();
        } catch(Exception ex){Exit(2,ex.ToString());}
    }
    static void Setup()
    {
        Check(GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset,"Expected URP");
        view=(Camera)Get(bridge,"view");
        var shaderAsync=typeof(ShaderUtil).GetProperty("allowAsyncCompilation",BindingFlags.Static|BindingFlags.Public);
        if(shaderAsync!=null && shaderAsync.CanWrite)shaderAsync.SetValue(null,false);
        Application.runInBackground=true;
        // Never use a fixed video clock as an estimate for the application's
        // unscaled delta. The inspector just requests a lower render cadence.
        Application.targetFrameRate=20;
        QualitySettings.vSyncCount=0;
        int w=Width,h=Height;
        linear=new RenderTexture(w,h,24,RenderTextureFormat.ARGBHalf,RenderTextureReadWrite.Linear)
            {name="DriveD review HDR",antiAliasing=1,useMipMap=false,autoGenerateMips=false};
        srgb=new RenderTexture(w,h,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB)
            {name="DriveD review sRGB",antiAliasing=1,useMipMap=false,autoGenerateMips=false};
        Check(linear.Create() && srgb.Create(),"Render target unavailable");
        view.aspect=(float)w/h;
        view.targetTexture=linear;
        view.enabled=true;
        CinemaFilmReview.Grade=CinemaFilmReview.Resolve=CinemaFilmReview.QualityAA=CinemaFilmReview.Dither=true;
        CinemaFilmReview.Split=true;
        CinemaFilmReview.CloseFocus=true;
        Shader.SetGlobalFloat("_CinemaContactOff",0f);
        bridge.SetPresentation("0");
        bridge.ApplyQuality("{\"tier\":3,\"aa\":true,\"shadows\":true,\"bloom\":true,\"coating\":true,\"reflections\":true,\"reflectionStrength\":1,\"microDetail\":true,\"lightAngle\":0,\"exposure\":0}");
        trace=new StreamWriter(new FileStream(FileAt("trace.jsonl"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),
            new UTF8Encoding(false));
        Select(Rover,true);
        root=(Transform)Get(bridge,"vehicleRoot");
        site=Get(bridge,"Site");
        picture=Get(bridge,"picture");
        SetStage("rover");
        prior=PlayerLoop.GetCurrentPlayerLoop();
        var loop=PlayerLoop.GetCurrentPlayerLoop();
        Insert(ref loop,typeof(UnityEngine.PlayerLoop.Update),BeforeUpdate,true);
        Insert(ref loop,typeof(UnityEngine.PlayerLoop.PreLateUpdate),ObserveFrame,false);
        initial=Time.frameCount;
        PlayerLoop.SetPlayerLoop(loop);
        attached=true;
        Debug.Log("[DriveDReview] Session started");
    }
    static void Insert(ref PlayerLoopSystem loop,Type phase,PlayerLoopSystem.UpdateFunction fn,bool first)
    {
        int k=Array.FindIndex(loop.subSystemList,p=>p.type==phase);
        Check(k>=0,phase.Name);
        var priorSteps=loop.subSystemList[k].subSystemList;
        var hook=new[]{new PlayerLoopSystem{type=typeof(DriveDReview),updateDelegate=fn}};
        loop.subSystemList[k].subSystemList=(first?hook.Concat(priorSteps):priorSteps.Concat(hook)).ToArray();
    }

    static void Select(string id,bool first=false)
    {
        if(!first)Command("stop");
        current=id;
        bridge.ApplyState("{\"seq\":"+(++sequence)+",\"source\":\"sim\",\"vehicleId\":\""+id+"\",\"online\":true,\"engine\":true,\"headlight\":true,\"speed\":0,\"night\":false,\"battery\":72,\"temperature\":25,\"view\":\"orbit\"}");
        if(first){
            bridge.SetField("{\"field\":true,\"autumn\":false,\"intro\":false,\"tour\":false,\"aerial\":false}");
            bridge.SetStation("{\"view\":\"normal\",\"guide\":true}");
            bridge.SetHelios("{\"phase\":1,\"power\":1,\"facilities\":true}");
        }
        bridge.SetRS("{\"vehicleId\":\""+id+"\",\"camera\":\"normal\"}");
        Command("select");
        var rig=(Transform)Get(Get(bridge,"vehicle"),"rig");
        var nodes=rig.GetComponentsInChildren<Transform>(true);
        wheels=new[]{"FL","FR","RL","RR"}.Select(side=>nodes.First(t=>t.name=="Wheel_"+side)).ToArray();
    }
    static void Command(string op,string fields="")
    {
        var raw="{\"vehicleId\":\""+current+"\",\"op\":\""+op+"\""+fields+"}";
        trace.WriteLine("{\"at\":"+Time.frameCount+",\"sent\":"+raw+"}");
        bridge.SetDriveD(raw);
    }
    static void Keys(bool drive)
    {
        Command("keys",",\"w\":"+(drive?"true":"false")+",\"a\":false,\"s\":false,\"d\":false,\"brake\":"+(drive?"false":"true"));
    }
    static void BeforeUpdate()
    {
        if(!attached || ending || finished || fault!=null || !wantsW)return;
        try {Keys(true);} catch(Exception ex){ fault=ex.ToString(); }
    }
    static void SetStage(string next)
    {
        stage=next;age=0;stageSeconds=0;
        trace.Flush();
        Debug.Log("[DriveDReview] "+Time.frameCount+" "+next);
    }
    static void Orbit(float yaw,float pitch,float zoom)
    {
        // Isolated alternate angle, equivalent to the allowed orbit controls.
        typeof(CarBridge).GetField("desiredYaw",Fields).SetValue(bridge,yaw);
        typeof(CarBridge).GetField("desiredPitch",Fields).SetValue(bridge,pitch);
        typeof(CarBridge).GetField("desiredZoom",Fields).SetValue(bridge,zoom);
    }
    static bool Shown(string name)
    {
        var t=Get(Get(bridge,"track"),"convoy");
        foreach(var escort in (Array)Get(t,"fleet"))
            if(escort!=null && (string)Get(escort,"id")==name)return ((GameObject)Get(escort,"go")).activeInHierarchy;
        return false;
    }
    static void ObserveFrame()
    {
        if(!attached || ending || finished || fault!=null || Time.frameCount<=initial || seen==Time.frameCount)return;
        try {
            seen=Time.frameCount;
            string raw=bridge.DriveDProof(), wash=bridge.WashCProof(), repair=JsonUtility.ToJson(Get(bridge,"job"));
            var d=JsonUtility.FromJson<Proof>(raw);
            var w=JsonUtility.FromJson<Work>(wash);
            var r=JsonUtility.FromJson<Service>(repair);
            Check(d.vehicleId==current && d.frameCount==seen,"Mismatched controller "+raw);
            var matrices=(Matrix4x4[])Get(site,"poses");
            var west=matrices[0];
            var east=matrices[2266];
            var obs=new Pose{
                frame=seen,owner=current,clock=Time.realtimeSinceStartupAsDouble,delta=Time.unscaledDeltaTime,
                root=root.position,rootYaw=root.eulerAngles.y,stage=stage,site=(string)Get(site,"Mode"),
                eye=view.transform.position,camera=view.transform.rotation,fov=view.fieldOfView,
                flags=(int)Get(site,"BayFlags"),left=west.MultiplyPoint3x4(Vector3.up*3.50f),
                right=east.MultiplyPoint3x4(Vector3.up*3.50f),n1=west.MultiplyVector(Vector3.up),n2=east.MultiplyVector(Vector3.up),
                shadow1=Shader.GetGlobalVector("_HSTrial"),shadow2=Shader.GetGlobalVector("_HSRepair"),
                controls=Shader.GetGlobalVector("_HSControl"),mirror=Shader.GetGlobalVector("_CinemaMirrorStats"),
                wheels=Array.ConvertAll(wheels,p=>p.position),spin=Array.ConvertAll(wheels,p=>p.localRotation),
                escort1=Shown(Wash),escort2=Shown(Pickup),escort3=Shown(Rover)
            };
            trace.WriteLine("{\"drive\":"+raw+",\"wash\":"+wash+",\"repair\":"+repair+",\"scene\":"+JsonUtility.ToJson(obs)+"}");
            if(seen%40==0)trace.Flush();
            age++;
            double step=Mathf.Min(.1f,Time.unscaledDeltaTime);
            stageSeconds+=step;
            totalSeconds+=step;
            Check(stageSeconds<145 && totalSeconds<485,"Simulation time exceeded "+stage+" "+raw);
            bool truck=current==Wash;
            string code=truck?"wash":"repair";
            switch(stage)
            {
                case "rover":
                    if(age==10){Shot("01-rover");Command("interact");}
                    if(age>=13){Check(!d.canInteract && d.mode=="manual","Rover interaction");Select(Pickup);SetStage("pickup");}
                    break;
                case "pickup":
                    if(age>=10){Shot("02-pickup");Select(Wash);SetStage("truck");}
                    break;
                case "truck":
                    if(age>=10){Shot("03-truck");Orbit(1,3,2.15f);SetStage("entrance");}
                    break;
                case "entrance":
                    if(stageSeconds>.85){
                        Inspect("gate-front",new Vector3(0,5,-47),new Vector3(0,1.7f,-24),42);
                        Orbit(-180,14,1);SetStage("gate-return");
                    }
                    break;
                case "gate-return":
                    if(stageSeconds>.85){SetStage("road");wantsW=true;}
                    break;
                case "road":
                    if(root.position.z<=-175f)Shot(code+"-ring");
                    if(root.position.z<=-320f)Shot(code+"-approach");
                    if(root.position.z<=-349.75f){wantsW=false;Keys(false);SetStage("brake");}
                    if(stageSeconds>2 && d.speed==0)throw new InvalidOperationException("Blocked route "+raw);
                    break;
                case "brake":
                    if(age<4)break;
                    Shot(code+"-junction");
                    Check(d.canInteract && d.speed==0,"Not ready at crossing "+raw);
                    if(truck){Orbit(13,21,2.15f);SetStage("bays");}
                    else {Command("interact");SetStage("align");}
                    break;
                case "bays":
                    if(stageSeconds>.8){
                        Inspect("both-bays",new Vector3(20,8,-370),new Vector3(21,2,-342),37);
                        SetStage("bays-near");
                    }
                    break;
                case "bays-near":
                    if(stageSeconds>.25){
                        Inspect("bay-markers",new Vector3(22,10,-358),new Vector3(22,2,-342),46);
                        Orbit(-180,14,1);SetStage("restore");
                    }
                    break;
                case "restore":
                    if(stageSeconds>.85){Command("interact");SetStage("align");}
                    break;
                case "align":
                    if(d.mode==code){SetStage(code);break;}
                    if(age>3 && d.mode!="align"){Shot(code+"-error");throw new InvalidOperationException("Not aligning "+raw);}
                    if(d.progress>=.50f)Shot(code+"-align");
                    if(d.progress>=.78f)Shot(code+"-align-late");
                    break;
                case "wash":
                    if(d.phase=="up" && w.phaseT>=.33f && !taken.Contains("left-stroke")){
                        Shot("left-stroke"); Command("pause",",\"active\":true");SetStage("frozen");break;
                    }
                    if(d.phase=="shift" && w.phaseT>=.50f)Shot("change-side");
                    if(d.phase=="down" && w.phaseT>=.67f)Shot("right-stroke");
                    if(d.phase=="done" && w.progress>.995f)Shot("clean");
                    if(d.mode=="manual")SetStage("clean-return");
                    break;
                case "frozen":
                    Check(d.paused,"Pause did not hold");
                    if(age>=5 && stageSeconds>.25){Command("pause",",\"active\":false");SetStage("wash");}
                    break;
                case "clean-return":
                    if(age>=9){Shot("clean-parked");Select(Pickup);SetStage("second");}
                    break;
                case "second":
                    if(age>=10){Shot("pickup-ready");SetStage("road");wantsW=true;}
                    break;
                case "repair":
                    if(r.time>=1.4f)Shot("rolling");
                    if(r.time>=14.90f && r.engaged)Shot("insert");
                    if(r.time>=16.22f && r.engaged && r.reset)Shot("confirmed");
                    if(r.time>=23.3f)Shot("stowed");
                    if(d.mode=="manual")SetStage("repair-return");
                    break;
                case "repair-return":
                    if(age==8){Shot("parked");Orbit(-88,22,2.18f);}
                    if(age>8 && stageSeconds>1.35){
                        Inspect("both-cars",new Vector3(20,11,-363),new Vector3(20,1.8f,-345),44);
                        Command("off");SetStage("exit");
                    }
                    break;
                case "exit":
                    if(age>=4){Check(d.mode=="off","Off command missing");finished=true;}
                    break;
            }
        } catch(Exception ex){fault=ex.ToString();}
    }
    static void Inspect(string name,Vector3 eye, Vector3 look, float angle)
    {
        var pos=view.transform.position;
        var rot=view.transform.rotation;
        float fov=view.fieldOfView;
        try {
            view.transform.SetPositionAndRotation(eye,Quaternion.LookRotation(look-eye));
            view.fieldOfView=angle;
            Shot(name,true);
        } finally {
            view.transform.SetPositionAndRotation(pos,rot);
            view.fieldOfView=fov;
        }
    }
    static void Shot(string name, bool inspection=false)
    {
        if(!taken.Add(name))return;
        shots++;
        trace.WriteLine("{\"at\":"+Time.frameCount+",\"shot\":\""+name+"\"}");
        trace.Flush();
        int count=CinemaFilmReview.Passes;
        var previous=view.targetTexture;
        try {
            view.targetTexture=null;
            var request=new UniversalRenderPipeline.SingleCameraRequest{destination=linear};
            Check(RenderPipeline.SupportsRenderRequest(view,request),"No URP single camera request");
            RenderPipeline.SubmitRenderRequest(view,request);
        } finally {view.targetTexture=previous;}
        var sample=new Sample {api=SystemInfo.graphicsDeviceType.ToString(),editor=Application.unityVersion,
            gpu=SystemInfo.graphicsDeviceName,format=linear.graphicsFormat.ToString(),vehicle=current,
            lens=inspection?"inspection":"live",eye=view.transform.position,
            rotation=view.transform.rotation,fov=view.fieldOfView,
            mode=(string)Get(site,"Mode"),stage=stage,width=linear.width,height=linear.height,frame=Time.frameCount,
            passes=CinemaFilmReview.Passes-count,tier=(int)Get(picture,"Tier"),hdr=view.allowHDR,
            post=view.GetUniversalAdditionalCameraData().renderPostProcessing,
            resolve=(bool)Get(picture,"FilmResolve"),grade=(bool)Get(picture,"FilmGrade"),
            ev=(float)Get(picture,"FilmPhotographicEV")};
        string stem=FileAt(name);
        Check(!File.Exists(stem+".png") && !File.Exists(stem+".json"),"Output already exists");
        File.WriteAllText(stem+".json",JsonUtility.ToJson(sample,true),new UTF8Encoding(false));
        var active=RenderTexture.active;
        bool oldGamma=GL.sRGBWrite;
        var pixels=new Texture2D(linear.width,linear.height,TextureFormat.RGB24,false,false);
        try {
            GL.sRGBWrite=true;
            Graphics.Blit(linear,srgb);
            GL.sRGBWrite=oldGamma;
            RenderTexture.active=srgb;
            pixels.ReadPixels(new Rect(0,0,srgb.width,srgb.height),0,0,false);
            pixels.Apply(false,false);
            var bytes=pixels.EncodeToPNG();
            Check(bytes!=null && bytes.Length>2000,"Empty image");
            File.WriteAllBytes(stem+".png",bytes);
        } finally { GL.sRGBWrite=oldGamma;RenderTexture.active=active;Object.Destroy(pixels); }
        Debug.Log("[DriveDReview] "+name+" frame "+seen+" passes "+sample.passes);
    }
}
#endif
