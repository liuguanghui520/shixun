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

// One normal Play session. Only the production bridge drives the mechanism,
// H00000, camera and effects. No seek, transform override or saved scene.
public static class WashCReview
{
    const BindingFlags Fields=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
    const string Session="CarTwin.WashC.Review.v1";
    [Serializable] class Plan { public int width=960,height=540; public Take[] takes=Array.Empty<Take>(); }
    [Serializable] class Take {
        public string name="",phase="",camera="manual",op="";
        public float at=0,orbit=0,pitch=0,zoom=1;
        public int settle=4;
        public bool paused=false;
    }
    // This tiny subset is used for scheduling only. The unmodified, full
    // WashCProof JSON is retained separately for every actual simulation frame.
    [Serializable] class Tick {
        public string phase="",vehicleId="",trialMode="";
        public bool glintAfter=false;
        public float phaseT=0,armActual=0;
        public bool paused=false,manualReady=false,brush=false;
    }
    [Serializable] class Pose {
        public int frame,cycle;
        public float delta,clock;
        public string take,after;
        public Vector3 root,roller,axis,glass,normal;
        public Quaternion rotation,rollerRotation;
        public Quaternion spindle;
        public float pressure,mistClock;
        public bool pressed;
        public Vector3[] wheels;
        public Quaternion[] spin;
    }
    [Serializable] class Sample {
        public string editor,api,gpu,pipeline,model,mode,format,aa;
        public int width,height,tier,phase,passes,frame;
        public bool linear,hdr,post,guide,resolve,grade,split;
        public float fov,ev,gi,scale,near,far;
        public Vector3 eye;
        public Quaternion rotation;
        public Vector4 sun,lighting,mirrorOrigin,mirrorStats;
        public string coatShader,pileShader,sprayShader,maskFormat;
        public string[] pileMaterials;
        public int maskCells,washedCells,wetCells,parts;
        public bool guideMapsBound,maskBound,sprayLayer;
    }
    static Plan plan;
    static int next,cycle,age,seen=-1,initial,doneFrames;
    static string output,fault;
    static bool ending,attached,finished;
    static double deadline;
    static PlayerLoopSystem prior;
    static CarBridge bridge;
    static Camera view;
    static Transform root,roller;
    static Transform[] wheels;
    static RenderTexture linear,srgb;
    static StreamWriter trace;
    static MethodInfo state,command;
    static object site,picture,effects,unit;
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
    static void Put(string field,float value) { typeof(CarBridge).GetField(field,Fields).SetValue(bridge,value); }
    static void Send(string payload) { command.Invoke(bridge,new object[]{payload}); }
    static string FileAt(string name) { return Path.Combine(output,name); }

    public static void Run()
    {
        Check(Application.isBatchMode && !EditorApplication.isPlayingOrWillChangePlaymode,
            "A fresh batch editor is required");
        string path=Environment.GetEnvironmentVariable("CAR_WASHC_PLAN");
        string dir=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../.cache/washC/editor"));
        Check(Directory.GetParent(Application.dataPath).Name=="CarTwinWashC" && !string.IsNullOrEmpty(path)
            && Path.GetFullPath(path).StartsWith(dir+Path.DirectorySeparatorChar,StringComparison.OrdinalIgnoreCase)
            && Path.GetFileName(path)=="plan.json" && File.Exists(path),"Unexpected project or plan");
        Check(!File.Exists(Path.Combine(Path.GetDirectoryName(path),"trace.jsonl")),"Already sampled");
        Check(SystemInfo.graphicsDeviceType==GraphicsDeviceType.Direct3D11,"D3D11 unavailable");
        Check(QualitySettings.activeColorSpace==ColorSpace.Linear,"Linear color required");
        Check(typeof(CarBridge).GetMethod("WashCProof",Fields)!=null && typeof(CarBridge).GetMethod("SetWashC",Fields)!=null,
            "Missing WashC bridge");
        EditorSceneManager.OpenScene("Assets/Start.unity",OpenSceneMode.Single);
        SessionState.SetString(Session,path);
        Resume();
        EditorApplication.EnterPlaymode();
    }

    [InitializeOnLoadMethod] static void Resume()
    {
        string path=SessionState.GetString(Session,"");
        if(!Application.isBatchMode || string.IsNullOrEmpty(path))return;
        output=Path.GetDirectoryName(path);
        plan=JsonUtility.FromJson<Plan>(File.ReadAllText(path));
        Check(plan.width>=320 && plan.width<=1152 && plan.height>=180 && plan.height<=648 &&
            plan.takes.Length>0 && plan.takes.Length<=36,"Small review only");
        foreach(var t in plan.takes)
            Check(System.Text.RegularExpressions.Regex.IsMatch(t.name,@"^[a-z0-9-]+$") &&
              new[]{"auto","manual","wide","rotate","contact","follow","top","reflect"}.Contains(t.camera)
              && new[]{"","start","pause","resume","stop","reset"}.Contains(t.op),"Unexpected take");
        deadline=EditorApplication.timeSinceStartup+480;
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
        if(code!=0)Debug.LogError("[WashCReview] FAIL "+note);
        else Debug.Log("[WashCReview] PASS "+note);
        EditorApplication.Exit(code);
    }
    static void Step()
    {
        if(ending)return;
        try {
            if(fault!=null)throw new InvalidOperationException(fault);
            if(finished){Exit(0,next+" shots");return;}
            Check(EditorApplication.timeSinceStartup<deadline,"Editor or controller timed out at take "+next);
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
        state=typeof(CarBridge).GetMethod("WashCProof",Fields);
        command=typeof(CarBridge).GetMethod("SetWashC",Fields);
        var shaderAsync=typeof(ShaderUtil).GetProperty("allowAsyncCompilation",BindingFlags.Static|BindingFlags.Public);
        if(shaderAsync!=null && shaderAsync.CanWrite)shaderAsync.SetValue(null,false);
        Time.captureDeltaTime=1f/24;
        Application.runInBackground=true;
        Application.targetFrameRate=24;
        QualitySettings.vSyncCount=0;
        int w=plan.width,h=plan.height;
        linear=new RenderTexture(w,h,24,RenderTextureFormat.ARGBHalf,RenderTextureReadWrite.Linear)
            {name="WashC review HDR",antiAliasing=1,useMipMap=false,autoGenerateMips=false};
        srgb=new RenderTexture(w,h,0,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB)
            {name="WashC review sRGB",antiAliasing=1,useMipMap=false,autoGenerateMips=false};
        Check(linear.Create() && srgb.Create(),"Render target unavailable");
        view.aspect=(float)w/h;
        view.targetTexture=linear;
        view.enabled=true;
        CinemaFilmReview.Grade=CinemaFilmReview.Resolve=CinemaFilmReview.QualityAA=CinemaFilmReview.Dither=true;
        CinemaFilmReview.Split=true;
        CinemaFilmReview.CloseFocus=true;
        Shader.SetGlobalFloat("_CinemaContactOff",0f);
        bridge.SetStation("{\"view\":\"normal\",\"guide\":true}");
        bridge.SetPresentation("1");
        bridge.ApplyQuality("{\"tier\":3,\"aa\":true,\"shadows\":true,\"bloom\":true,\"coating\":true,\"reflections\":true,\"reflectionStrength\":1,\"microDetail\":true,\"lightAngle\":0,\"exposure\":0}");
        bridge.ApplyState("{\"seq\":1,\"source\":\"sim\",\"vehicleId\":\"CAR_001\",\"online\":true,\"speed\":0,\"engine\":true,\"headlight\":true,\"view\":\"orbit\",\"night\":false,\"battery\":72,\"temperature\":25}");
        bridge.SetHelios("{\"phase\":1,\"power\":1,\"facilities\":true}");
        bridge.SetField("{\"field\":true,\"tour\":false,\"aerial\":false,\"autumn\":false}");
        bridge.SetStation("{\"view\":\"work\",\"guide\":false}");
        site=Get(bridge,"Site");picture=Get(bridge,"picture");
        Check((string)Get(site,"Mode")=="work","Station not ready");
        root=(Transform)Get(bridge,"vehicleRoot");
        var vehicle=Get(bridge,"vehicle");
        effects=Get(site,"Wash");
        unit=Get(vehicle,"washTool");
        Check(unit!=null && effects!=null,"Missing WashC rig or glass effects");
        roller=(Transform)Get(vehicle,"roller");
        var rig=(Transform)Get(vehicle,"rig");
        var nodes=rig.GetComponentsInChildren<Transform>(true);
        wheels=new[]{"FL","FR","RL","RR"}.Select(side=>nodes.First(t=>t.name=="Wheel_"+side)).ToArray();
        trace=new StreamWriter(new FileStream(FileAt("trace.jsonl"),FileMode.CreateNew,FileAccess.Write,FileShare.Read),
            new UTF8Encoding(false));
        Send("{\"op\":\"settings\",\"loop\":false,\"spray\":true,\"rate\":1}");
        SelectView();
        prior=PlayerLoop.GetCurrentPlayerLoop();
        var loop=PlayerLoop.GetCurrentPlayerLoop();
        int k=Array.FindIndex(loop.subSystemList,b=>b.type==typeof(UnityEngine.PlayerLoop.PreLateUpdate));
        Check(k>=0,"PreLateUpdate unavailable");
        var end=new PlayerLoopSystem{type=typeof(WashCReview),updateDelegate=ObserveFrame};
        loop.subSystemList[k].subSystemList=loop.subSystemList[k].subSystemList.Concat(new[]{end}).ToArray();
        initial=Time.frameCount;
        PlayerLoop.SetPlayerLoop(loop);
        attached=true;
        Debug.Log("[WashCReview] CAR_001 H00000 ready");
    }
    static void SelectView()
    {
        age=0;
        var t=plan.takes[next];
        Send("{\"op\":\"camera\",\"camera\":\""+t.camera+"\"}");
        // The same sweep, lift and dolly used by the original work orbit (H07/H08).
        Put("sweep",t.orbit);Put("lift",t.pitch);Put("scale",t.zoom);
    }

    static void ObserveFrame()
    {
        if(!attached || ending || finished || fault!=null || Time.frameCount<=initial ||
            seen==Time.frameCount)return;
        try {
            seen=Time.frameCount;
            var raw=(string)state.Invoke(bridge,null);
            var q=JsonUtility.FromJson<Tick>(raw);
            Check(q.vehicleId=="CAR_001" && (string)Get(site,"Mode")=="work","Work scene lost");
            var t=plan.takes[next];
            doneFrames=q.phase=="done"?doneFrames+1:0;
            bool trigger=++age>=t.settle && q.phase==t.phase && q.phaseT>=t.at && q.paused==t.paused;
            if(t.phase=="done")trigger &= doneFrames>=t.settle &&
                ((q.glintAfter && q.trialMode=="glint") || doneFrames>=72);
            if(t.op=="start" || t.phase=="idle" || t.phase=="done")
                trigger &= q.manualReady && q.armActual<=.00001f && !q.brush;
            if((t.phase=="up" || t.phase=="down") && !t.paused && q.phase==t.phase && q.phaseT>t.at+.05f)
                throw new InvalidOperationException("Missed sweep sample "+t.name);
            Check(age<2200,"Stage not reached: "+t.name+" at "+q.phase);
            var panel=((Matrix4x4[])Get(site,"poses"))[0];
            var measure=new Pose {
                frame=seen,cycle=cycle,clock=Time.unscaledTime,delta=Time.unscaledDeltaTime,
                root=root.position,rotation=root.rotation,roller=roller.position,
                axis=roller.forward,rollerRotation=roller.rotation,
                spindle=roller.localRotation,pressure=(float)Get(effects,"pressure"),
                mistClock=(float)Get(effects,"clock"),pressed=(bool)Get(effects,"pressed"),
                glass=panel.MultiplyPoint3x4(Vector3.up*3.85f),
                normal=panel.MultiplyVector(Vector3.up).normalized,
                wheels=Array.ConvertAll(wheels,p=>p.position),spin=Array.ConvertAll(wheels,p=>p.localRotation),
                take=trigger?t.name:"",after=trigger?t.op:""
            };
            trace.WriteLine("{\"scene\":"+JsonUtility.ToJson(measure)+",\"proof\":"+raw+"}");
            if(!trigger)return;
            trace.Flush();
            Capture(t);
            if(t.op!=""){
                Send("{\"op\":\""+t.op+"\"}");
                if(t.op=="start")cycle++;
            }
            if(++next==plan.takes.Length){finished=true;return;}
            SelectView();
        } catch(Exception ex){fault=ex.ToString();}
    }

    static void Capture(Take take)
    {
        int count=CinemaFilmReview.Passes;
        var previous=view.targetTexture;
        try {
            view.targetTexture=null;
            var request=new UniversalRenderPipeline.SingleCameraRequest{destination=linear};
            Check(RenderPipeline.SupportsRenderRequest(view,request),"No URP single camera request");
            RenderPipeline.SubmitRenderRequest(view,request);
        } finally {view.targetTexture=previous;}
        var urp=(UniversalRenderPipelineAsset)GraphicsSettings.currentRenderPipeline;
        var extra=view.GetUniversalAdditionalCameraData();
        var sample=new Sample {
            frame=Time.frameCount,editor=Application.unityVersion,api=SystemInfo.graphicsDeviceType.ToString(),
            gpu=SystemInfo.graphicsDeviceName,pipeline=urp.name,model=(string)Get(bridge,"modelName"),
            mode=(string)Get(site,"Mode"),phase=(int)Get(site,"Phase"),tier=(int)Get(picture,"Tier"),
            guide=((GameObject)Get(site,"path")).activeSelf,
            aa=extra.antialiasing.ToString(),format=linear.graphicsFormat.ToString(),
            post=extra.renderPostProcessing,hdr=view.allowHDR,linear=QualitySettings.activeColorSpace==ColorSpace.Linear,
            width=linear.width,height=linear.height,eye=view.transform.position,rotation=view.transform.rotation,
            fov=view.fieldOfView,near=view.nearClipPlane,far=view.farClipPlane,scale=urp.renderScale,
            ev=(float)Get(picture,"FilmPhotographicEV"),grade=(bool)Get(picture,"FilmGrade"),
            resolve=(bool)Get(picture,"FilmResolve"),split=(bool)Get(picture,"FilmSplit"),
            passes=CinemaFilmReview.Passes-count,gi=Shader.GetGlobalFloat("_SolsticeGIReady"),
            sun=Shader.GetGlobalVector("_HeliosSun"),lighting=Shader.GetGlobalVector("_HeliosFrame"),
            mirrorOrigin=Shader.GetGlobalVector("_HeliosMirrorOrigin"),mirrorStats=Shader.GetGlobalVector("_CinemaMirrorStats")
        };
        var coat=(Material)Get(unit,"coat");
        sample.coatShader=coat.shader.name;
        sample.guideMapsBound=coat.GetTexture("_BaseMap") && coat.GetTexture("_BumpMap") &&
            coat.GetTexture("_MetallicGlossMap") && coat.GetTexture("_OcclusionMap");
        sample.parts=((Transform[])Get(unit,"node")).Count(t=>t && t.gameObject.activeInHierarchy);
        var mask=(Texture2D)Get(effects,"mask");
        sample.maskBound=mask==Shader.GetGlobalTexture("_WashCMap");
        sample.maskFormat=mask.format.ToString();
        var pixelsR8=mask.GetRawTextureData();
        sample.maskCells=pixelsR8.Length;
        foreach(byte b in pixelsR8){if(b>=128)sample.washedCells++;if(b>128)sample.wetCells++;}
        var fibers=roller.GetComponentsInChildren<Renderer>(true)
            .SelectMany(r=>r.sharedMaterials)
            .Where(m=>m && m.name.StartsWith("PV10_Pile",StringComparison.Ordinal)
                && m.shader.name=="CarTwin/WashCPile").ToArray();
        sample.pileMaterials=fibers.Select(m=>m.name).Distinct().OrderBy(n=>n).ToArray();
        if(fibers.Length>0)sample.pileShader=fibers[0].shader.name;
        var mist=(Material)Get(effects,"mist");
        sample.sprayLayer=(view.cullingMask & (1<<25))!=0;
        if(mist && (Mesh)Get(effects,"sprayMesh"))sample.sprayShader=mist.shader.name;
        string stem=FileAt(take.name);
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
        Debug.Log("[WashCReview] "+take.name+" frame "+seen+" passes "+sample.passes);
    }
}
#endif
