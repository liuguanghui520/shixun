#if UNITY_EDITOR
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.LowLevel;
using CarTwin.Runtime;
using Object = UnityEngine.Object;

// Isolated batch editor only. Play the existing scene and observe its actual
// camera at the end of the render loop. Never save scenes or alter a Player.
public static class CinemaReview
{
    const string Session="CarTwin.Cinema.Review";
    const BindingFlags Fields=BindingFlags.Instance|BindingFlags.Public|BindingFlags.NonPublic;
    [Serializable] public sealed class Plan
    {
        public int width=960, height=540;
        public Take[] takes;
    }
    [Serializable] public sealed class Take
    {
        public string name, shot, vehicle="CAR_002", repair="wide", rs="normal";
        public int phase=1, tier=3, frames=10, variant=-1;
        public float sun, orbit, pitch, zoom=1, ev, power=1, metres, time=13.5f, arm, pan, tilt;
        public bool aa=true, facilities=true, lamps=true, guide=true, brush, pair, ldr, control;
        public bool grade=true, resolve=true, qualityAA=true, dither=true;
        public bool split=false;
        public bool contacts=true;
        public bool closeFocus=false;
        public bool glintMove=false;
        public int width=0,height=0; // 0,0 inherits the manifest resolution
    }
    [Serializable] sealed class Evidence
    {
        public Take take;
        public string editor, api, gpu, pipeline, mode, cameraAA, tonemap, canvas, job, model;
        public Vector3 position, euler, vehiclePosition;
        public Vector4 sun, frame, shadow;
        public float exposure, nearClip, farClip, fov, metres, gi, renderScale;
        public int width, height, cascades, beams, rendered, msaa, manual, actualTier, phase;
        public bool hdr, post, linear, guideVisible, filmPlaying;
        public float filmTime;
        public float glintTime;
        public bool glintSelected,glintPlaying;
        public int filmShot;
        public bool grade, resolve, qualityAA, dither, split;
        public Vector4 mirrorOrigin, mirrorStats;
        public bool closeFocus;
        public float focusStart, focusEnd, focusRadius;
        public bool depthRequested;
        public int depthWidth, depthHeight;
        public float postExposure;
        public int passes, format, passesThisTake, passesInRequest;
    }
    static Plan plan;
    static string output;
    static Camera camera;
    static RenderTexture target, linear, srgb;
    static int pairedAt=-1, firstRequest=-1, originalAt=-1, lastRequestFrame=-1;
    static bool requesting;
    static int regularAt=-1, passesBefore, passesRequested;
    static CarBridge bridge;
    static int current, finishedFrames, lastFrame=-1, manual, waitFrame;
    static bool ending, subbed;
    static double deadline, progress;
    static string fault;

    static void Check(bool ok,string message)
    {
        if(!ok)throw new InvalidOperationException(message);
    }
    static object Get(object obj,string key)
    {
        Type type=obj.GetType();
        FieldInfo field=type.GetField(key,Fields);
        if(field!=null)return field.GetValue(obj);
        PropertyInfo prop=type.GetProperty(key,Fields);
        if(prop!=null)return prop.GetValue(obj);
        throw new MissingMemberException(type.FullName,key);
    }
    static void Put(string field,float value)
    {
        typeof(CarBridge).GetField(field,Fields).SetValue(bridge,value);
    }
    static string Json(FormattableString s)=>FormattableString.Invariant(s);
    static string Bit(bool b)=>b?"true":"false";

    public static void Run()
    {
        Check(Application.isBatchMode && !EditorApplication.isPlayingOrWillChangePlaymode,
            "Only start CinemaReview in a fresh batch editor.");
        string path=Environment.GetEnvironmentVariable("CAR_CINEMA_PLAN");
        string root=Path.GetFullPath(Path.Combine(Application.dataPath,"../../../.cache/cinema/review"));
        Check(Directory.GetParent(Application.dataPath).Name=="CarTwinCinema" &&
              !string.IsNullOrEmpty(path) && Path.GetFullPath(path).StartsWith(root+Path.DirectorySeparatorChar,
              StringComparison.OrdinalIgnoreCase) && File.Exists(path),"Unexpected review project or manifest.");
        Check(SystemInfo.graphicsDeviceType==GraphicsDeviceType.Direct3D11,"D3D11 context unavailable");
        Check(QualitySettings.activeColorSpace==ColorSpace.Linear,"Linear color is required");
        Debug.Log("[Cinema] Editor "+Application.unityVersion+" / "+SystemInfo.graphicsDeviceType+" / "+SystemInfo.graphicsDeviceName);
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
        Check(plan.takes!=null && plan.takes.Length>0 && plan.width>=320 && plan.height>=180 &&
              plan.width<=2048 && plan.height<=1152,"Invalid small proof settings");
        deadline=EditorApplication.timeSinceStartup+210;
        Application.logMessageReceived-=Observe;
        Application.logMessageReceived+=Observe;
        EditorApplication.update-=Step;
        EditorApplication.update+=Step;
    }
    static void Observe(string text,string trace,LogType kind)
    {
        if(ending || fault!=null)return;
        if(kind==LogType.Exception || kind==LogType.Assert || kind==LogType.Error ||
           text.Contains("Shader error in") || text.Contains("Falling back to hemispherical fill"))
            fault=text+"\n"+trace;
    }
    static void Done(int exit,string note)
    {
        if(ending)return;
        ending=true;
        EditorApplication.update-=Step;
        Application.logMessageReceived-=Observe;
        SessionState.EraseString(Session);
        Shader.SetGlobalFloat("_CinemaContactOff",0f);
        CinemaFilmReview.CloseFocus=false;
        if(subbed)RenderPipelineManager.endCameraRendering-=Rendered;
        if(camera!=null)camera.targetTexture=null;
        foreach(var buf in new[]{linear,srgb})if(buf!=null){buf.Release();Object.Destroy(buf);}
        if(exit!=0)Debug.LogError("[Cinema] FAIL "+note);
        else Debug.Log("[Cinema] PASS "+note);
        EditorApplication.Exit(exit);
    }
    static void Rendered(ScriptableRenderContext context,Camera c)
    {
        if(requesting || c!=camera || c.targetTexture!=target || Time.frameCount<=waitFrame || lastFrame==Time.frameCount)return;
        ++finishedFrames;
        lastFrame=Time.frameCount;
        progress=EditorApplication.timeSinceStartup;
    }
    static void Buffers(Take t)
    {
        int w=t.width, h=t.height;
        if(w==0 && h==0){w=plan.width;h=plan.height;}
        Check(w>=320 && h>=180 && w<=2048 && h<=1152,"Unexpected frame size");
        if(linear!=null && linear.width==w && linear.height==h)return;
        // Only switch between settled shots. Keep at most one pair of surfaces.
        camera.targetTexture=null;
        foreach(var buf in new[]{linear,srgb})if(buf!=null){buf.Release();Object.Destroy(buf);}
        srgb=new RenderTexture(w,h,24,RenderTextureFormat.ARGB32,RenderTextureReadWrite.sRGB)
            {name="Cinema review | final sRGB", antiAliasing=1, useMipMap=false, autoGenerateMips=false};
        linear=new RenderTexture(w,h,24,RenderTextureFormat.ARGBHalf,RenderTextureReadWrite.Linear)
            {name="Cinema review | HDR linear", antiAliasing=1, useMipMap=false, autoGenerateMips=false};
        Check(srgb.Create() && linear.Create(),"RenderTexture unavailable");
        camera.aspect=(float)w/h;
    }
    static void Setup()
    {
        Check(GraphicsSettings.currentRenderPipeline is UniversalRenderPipelineAsset,"Expected URP");
        camera=(Camera)Get(bridge,"view");
        var shaderAsync=typeof(ShaderUtil).GetProperty("allowAsyncCompilation",BindingFlags.Static|BindingFlags.Public);
        if(shaderAsync!=null && shaderAsync.CanWrite)shaderAsync.SetValue(null,false);
        Time.captureDeltaTime=1f/30;
        Application.runInBackground=true;
        Application.targetFrameRate=30;
        QualitySettings.vSyncCount=0;
        Buffers(plan.takes[0]);
        target=linear;
        camera.targetTexture=target;
        camera.enabled=true;
        RenderPipelineManager.endCameraRendering+=Rendered;
        // The production screenshot hook runs at the end of LateUpdate.
        // Sample its two destinations after the same batch of DrawMesh calls.
        PlayerLoopSystem loop=PlayerLoop.GetCurrentPlayerLoop();
        int k=Array.FindIndex(loop.subSystemList,b=>b.type==typeof(UnityEngine.PlayerLoop.PreLateUpdate));
        Check(k>=0,"PreLateUpdate unavailable");
        var tail=new PlayerLoopSystem{type=typeof(CinemaReview),updateDelegate=PairedRequest};
        loop.subSystemList[k].subSystemList=loop.subSystemList[k].subSystemList.Concat(new[]{tail}).ToArray();
        PlayerLoop.SetPlayerLoop(loop);
        subbed=true;
        Debug.Log("[Cinema] Play mode ready / "+target.graphicsFormat+" / "+camera.aspect);
        Begin();
    }

    static void Begin()
    {
        Take t=plan.takes[current];
        Buffers(t);
        target=t.ldr?srgb:linear;
        camera.targetTexture=target;
        Check(t.name==Path.GetFileName(t.name) && !string.IsNullOrEmpty(t.name),"Invalid take name");
        Debug.Log("[Cinema] Begin "+t.name);
        CinemaFilmReview.Grade=t.grade;
        CinemaFilmReview.Split=t.split;
        CinemaFilmReview.CloseFocus=t.closeFocus;
        Shader.SetGlobalFloat("_CinemaContactOff",t.contacts ? 0f : 1f);
        CinemaFilmReview.Resolve=t.resolve;
        CinemaFilmReview.QualityAA=t.qualityAA;
        CinemaFilmReview.Dither=t.dither;
        passesBefore=CinemaFilmReview.Passes;
        passesRequested=0;
        bridge.SetStation("{\"view\":\"normal\",\"guide\":true}");
        bridge.SetPresentation("1");
        typeof(CarBridge).GetField("cinemaVariant",Fields).SetValue(bridge,t.variant);
        bridge.ApplyQuality(Json($"{{\"tier\":{t.tier},\"aa\":{Bit(t.aa)},\"shadows\":{Bit(t.tier>0)},\"bloom\":{Bit(t.tier>0)},\"microDetail\":{Bit(t.tier>0)},\"lightAngle\":{t.sun},\"exposure\":{t.ev}}}"));
        bridge.ApplyState(Json($"{{\"seq\":{current+1},\"source\":\"sim\",\"vehicleId\":\"{t.vehicle}\",\"online\":true,\"speed\":0,\"engine\":true,\"headlight\":{Bit(t.lamps)},\"view\":\"orbit\",\"night\":false,\"battery\":72,\"temperature\":25}}"));
        bridge.SetHelios(Json($"{{\"phase\":{t.phase},\"power\":{t.power},\"facilities\":{Bit(t.facilities)}}}"));
        bridge.SetField("{\"field\":true,\"tour\":false,\"aerial\":false,\"autumn\":false}");
        if(t.shot!="film")bridge.SetStation(Json($"{{\"view\":\"{t.shot}\",\"guide\":{Bit(t.guide)}}}"));
        bridge.SetRS(Json($"{{\"vehicleId\":\"{t.vehicle}\",\"camera\":\"{t.rs}\",\"arm\":{t.arm},\"brush\":{Bit(t.brush)},\"pan\":{t.pan},\"tilt\":{t.tilt}}}"));
        if(t.shot=="film"){
            bridge.SetStation("{\"view\":\"film\"}");
            bridge.SetCinema(Json($"{{\"op\":\"seek\",\"time\":{t.time}}}"));
        }
        if(t.shot=="repair"){
            bridge.SetRepair(Json($"{{\"op\":\"seek\",\"time\":{t.time}}}"));
            bridge.SetRepair(Json($"{{\"op\":\"camera\",\"camera\":\"{t.repair}\"}}"));
        } else if(t.shot!="work"){
            var route=Get(bridge,"track");
            route.GetType().GetMethod("SeekForReview",Fields).Invoke(route,new object[]{t.metres});
        }
        if(t.glintMove){
            Check(t.shot=="glint" && t.time>=0 && t.time<=8,"Invalid glint proof");
            bridge.SetCinema(Json($"{{\"op\":\"glintSeek\",\"time\":{t.time}}}"));
        }else if(t.shot=="normal"){
            Put("yaw",-52+t.orbit);Put("desiredYaw",-52+t.orbit);
            Put("pitch",6.5f+t.pitch);Put("desiredPitch",6.5f+t.pitch);
            Put("zoom",t.zoom);Put("desiredZoom",t.zoom);
        }else{
            Put("sweep",t.orbit);Put("lift",t.pitch);Put("scale",t.zoom);
        }
        Check((string)Get(Get(bridge,"Site"),"Mode")==t.shot,"Camera selection rejected: "+t.shot);
        finishedFrames=0;
        manual=0;
        waitFrame=Time.frameCount+1;
        progress=EditorApplication.timeSinceStartup;
        deadline=progress+175;
    }

    static void ReadImage(RenderTexture source,string path,bool raw)
    {
        var previous=RenderTexture.active;
        bool initial=GL.sRGBWrite;
        var tex=new Texture2D(source.width,source.height,TextureFormat.RGB24,false,false);
        try {
            if(source==linear){
                if(raw){
                    var halfData=new Texture2D(source.width,source.height,TextureFormat.RGBAHalf,false,true);
                    try {
                        RenderTexture.active=source;
                        halfData.ReadPixels(new Rect(0,0,source.width,source.height),0,0,false);
                        File.WriteAllBytes(path+".rgba16f",halfData.GetRawTextureData());
                    } finally { Object.Destroy(halfData); }
                }
                GL.sRGBWrite=true;
                Graphics.Blit(source,srgb);
                GL.sRGBWrite=initial;
            }
            RenderTexture.active=srgb;
            tex.ReadPixels(new Rect(0,0,srgb.width,srgb.height),0,0,false);
            tex.Apply(false,false);
            var bytes=tex.EncodeToPNG();
            Check(bytes!=null && bytes.Length>2000,"Empty frame "+path);
            File.WriteAllBytes(path+".png",bytes);
        } finally { GL.sRGBWrite=initial;RenderTexture.active=previous;Object.Destroy(tex); }
    }
    static void PairedRequest()
    {
        if(ending || current>=plan.takes.Length || originalAt==current || fault!=null ||
           lastRequestFrame==Time.frameCount || Time.frameCount<=waitFrame)return;
        Take take=plan.takes[current];
        bool extra=take.pair && pairedAt!=current;
        if(finishedFrames<take.frames-(extra?4:1))return;
        // Preserve the last ordinary frame before any extra camera request.
        // Each destination receives a new frame with the same held pose.
        bool high=extra?firstRequest==current:!take.ldr;
        if(extra && high && finishedFrames<take.frames-2)return;
        if(!extra)originalAt=current;
        else if(high)pairedAt=current;
        else firstRequest=current;
        lastRequestFrame=Time.frameCount;
        string stem=Path.Combine(output,plan.takes[current].name);
        var prev=camera.targetTexture;
        try {
            if(take.control && regularAt!=current){
                ReadImage(target,stem+"-regular-before",false);
                regularAt=current;
            }
            requesting=true;
            RenderTexture buf=high?linear:srgb;
            {
                camera.targetTexture=null;
                var request=new UniversalRenderPipeline.SingleCameraRequest {destination=buf};
                Check(RenderPipeline.SupportsRenderRequest(camera,request),"Missing URP camera request support");
                int count=CinemaFilmReview.Passes;
                RenderPipeline.SubmitRenderRequest(camera,request);
                if(!extra)passesRequested=CinemaFilmReview.Passes-count;
                string suffix=extra?(buf==srgb?"-request-ldr":"-request-half"):"";
                ReadImage(buf,stem+suffix,high && take.pair);
            }
        } catch(Exception e) {fault=e.ToString();}
        finally {camera.targetTexture=prev;requesting=false;}
    }
    static void Save()
    {
        var take=plan.takes[current];
        var site=Get(bridge,"Site");
        var data=camera.GetUniversalAdditionalCameraData();
        var picture=Get(bridge,"picture");
        var urp=(UniversalRenderPipelineAsset)GraphicsSettings.currentRenderPipeline;
        // Some renderers release their transient depth before the editor
        // callback. Zero dimensions mean no live binding was observable.
        var depth=Shader.GetGlobalTexture("_CameraDepthTexture");
        var evidence=new Evidence {
            take=take, editor=Application.unityVersion, api=SystemInfo.graphicsDeviceType.ToString(),
            gpu=SystemInfo.graphicsDeviceName, pipeline=urp.name, cascades=urp.shadowCascadeCount,
            cameraAA=data.antialiasing.ToString(), hdr=camera.allowHDR, post=data.renderPostProcessing,
            canvas=target.graphicsFormat.ToString(), linear=QualitySettings.activeColorSpace==ColorSpace.Linear,
            width=target.width, height=target.height, msaa=target.antiAliasing, renderScale=urp.renderScale,
            fov=camera.fieldOfView, nearClip=camera.nearClipPlane, farClip=camera.farClipPlane,
            position=camera.transform.position, euler=camera.transform.eulerAngles,
            vehiclePosition=((Transform)Get(bridge,"vehicleRoot")).position, model=(string)Get(bridge,"modelName"),
            metres=(float)Get(Get(bridge,"track"),"Metres"), mode=(string)Get(site,"Mode"),
            guideVisible=((GameObject)Get(site,"path")).activeSelf,
            filmTime=take.shot=="film"?(float)(double)Get(bridge,"cinemaTime"):0,
            filmShot=take.shot=="film"?(int)Get(bridge,"cinemaLastCut"):0,
            filmPlaying=take.shot=="film" && (bool)Get(bridge,"cinemaRunning"),
            glintTime=take.glintMove?(float)(double)Get(bridge,"cinemaTime"):0,
            glintSelected=(bool)Get(bridge,"glintSelected"),
            glintPlaying=take.shot=="glint" && (bool)Get(bridge,"cinemaRunning"),
            beams=(int)Get(site,"BeamCount"), phase=(int)Get(site,"Phase"),
            exposure=(float)Get(picture,"FilmPhotographicEV"),
            postExposure=((ColorAdjustments)Get(picture,"colors")).postExposure.value,
            grade=(bool)Get(picture,"FilmGrade"), qualityAA=(bool)Get(picture,"FilmQualityAA"),
            split=(bool)Get(picture,"FilmSplit"), mirrorOrigin=Shader.GetGlobalVector("_HeliosMirrorOrigin"),
            mirrorStats=Shader.GetGlobalVector("_CinemaMirrorStats"),
            closeFocus=(bool)Get(picture,"FilmCloseFocus"),focusStart=(float)Get(picture,"FilmFocusStart"),
            focusEnd=(float)Get(picture,"FilmFocusEnd"),focusRadius=(float)Get(picture,"FilmFocusRadius"),
            depthRequested=data.requiresDepthTexture,
            depthWidth=depth?depth.width:0, depthHeight=depth?depth.height:0,
            dither=(bool)Get(picture,"FilmDither"), resolve=(bool)Get(picture,"FilmResolve"),
            format=(int)Get(picture,"FilmHDRFormat"), passes=(int)Get(picture,"FilmPasses"),
            passesThisTake=CinemaFilmReview.Passes-passesBefore, passesInRequest=passesRequested,
            tonemap=((Tonemapping)Get(picture,"tone")).mode.value.ToString(),
            actualTier=(int)Get(picture,"Tier"), rendered=finishedFrames, manual=manual,
            gi=Shader.GetGlobalFloat("_SolsticeGIReady"), sun=Shader.GetGlobalVector("_HeliosSun"),
            frame=Shader.GetGlobalVector("_HeliosFrame"), shadow=Shader.GetGlobalVector("_HSControl"),
            job=take.shot=="repair"?JsonUtility.ToJson(Get(bridge,"job")):null
        };
        Check(evidence.mode==take.shot && evidence.phase==take.phase && evidence.actualTier==take.tier &&
            evidence.post && evidence.linear && evidence.gi>.5f && camera.targetTexture==target &&
            (data.antialiasing==AntialiasingMode.FastApproximateAntialiasing)==take.aa,
            "Unexpected active state: "+JsonUtility.ToJson(evidence));
        if(take.shot=="repair")
            Check(Mathf.Abs((float)Get(Get(bridge,"job"),"time")-take.time)<.001f,"Repair time drifted");
        Check(evidence.guideVisible==(take.shot!="film" && take.guide),"Unexpected guide state");
        Check(evidence.glintSelected==take.glintMove && !evidence.glintPlaying &&
              (!take.glintMove || Mathf.Abs(evidence.glintTime-take.time)<.001f),
              "Glint seek rejected, stale or drifting");
        Check(!evidence.closeFocus || (take.closeFocus && take.shot=="repair" && take.tier==3 &&
              evidence.focusStart>0 && evidence.focusEnd>evidence.focusStart && evidence.focusRadius>0),
              "Unexpected close focus");
        Check((Shader.GetGlobalFloat("_CinemaContactOff")<.5f)==take.contacts,
            "Contact override changed during capture");
        if(take.shot=="film")
            Check(!evidence.filmPlaying && evidence.filmShot>=1 && evidence.filmShot<=6 &&
                Mathf.Abs(evidence.filmTime-take.time)<.001f,"Film seek rejected or drifted");
        Check(!take.pair || pairedAt==current,"Camera pair not sampled");
        string path=Path.Combine(output,take.name);
        Check(originalAt==current && File.Exists(path+".png"),"No explicit review frame "+take.name);
        if(take.control){
            Check(regularAt==current,"No ordinary frame before request");
            ReadImage(target,path+"-regular-after",false);
        }
        File.WriteAllText(path+".json",JsonUtility.ToJson(evidence,true));
        bool split=take.split && take.grade && evidence.hdr && take.phase==1 && take.tier==3;
        if(evidence.grade!=take.grade || evidence.split!=split ||
           evidence.resolve!=(take.resolve && take.aa && take.tier>=2) ||
           evidence.qualityAA!=(take.qualityAA && take.aa && take.tier>=2) ||
           evidence.dither!=(take.dither && take.tier>=2) ||
           evidence.passesInRequest!=(evidence.resolve?1:0) ||
           (evidence.resolve && evidence.format<0))
            Debug.LogWarning("[Cinema] Review pipeline mismatch, check "+take.name+".json");
        Debug.Log("[Cinema] Saved "+take.name+", "+evidence.beams+" beams, "+
            evidence.exposure+" EV, "+evidence.cameraAA+", "+evidence.passesThisTake+
            " filter passes, "+passesRequested+" during request, format "+evidence.format+".");
    }

    static void Step()
    {
        if(ending)return;
        try {
            double now=EditorApplication.timeSinceStartup;
            Check(now<deadline,"Timed out entering Play mode or acquiring a rendered frame.");
            if(!EditorApplication.isPlaying || EditorApplication.isCompiling)return;
            if(fault!=null)throw new InvalidOperationException(fault);
            EditorApplication.QueuePlayerLoopUpdate();
            if(camera==null){
                bridge=Object.FindObjectOfType<CarBridge>();
                if(bridge==null || Time.frameCount<2)return;
                Setup();
                return;
            }
            if(finishedFrames<plan.takes[current].frames || originalAt!=current){
                // D3D11 batch editors can omit the Game view. In that case
                // force this camera through the same URP path, not a preview shader.
                if(Time.frameCount>waitFrame && lastFrame!=Time.frameCount &&
                   (manual>0 || now-progress>2.5)){
                    manual++;
                    camera.Render();
                }
                return;
            }
            Save();
            if(++current==plan.takes.Length)Done(0,current+" frames at "+output);
            else Begin();
        } catch(Exception ex) {Done(2,ex.ToString());}
    }
}
#endif
