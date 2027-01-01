using System;
using UnityEngine;
using UnityEngine.Scripting;
using System.Runtime.InteropServices;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime {
 public sealed partial class CarBridge {
    [Serializable] sealed class SunRequest { public int phase=-1; public float power=1; public bool facilities=true; }
    float beamPower=1; bool plantLighting=true;
    int requestedSky=1, appliedSky=-1;
#if UNITY_WEBGL && !UNITY_EDITOR
    [DllImport("__Internal")] static extern void CarTwinOptics(int phase,int shadows,int planar,float power,int beams,int facilities);
    void ReportOptics(){
        if(Site==null || currentShot!=0)return;
        CarTwinOptics(SkyPhase,Mathf.RoundToInt(Shader.GetGlobalVector("_HSControl").x),
            Shader.GetGlobalVector("_HeliosMirrorOrigin").w>.001f?1:0,beamPower,Site.BeamCount,plantLighting?1:0);
    }
#endif
    bool VisualNight => Site!=null ? SkyPhase==2 : state.night;
    int SkyPhase => state.night ? 2 :
        (state.source=="local" || state.source=="sim") ? requestedSky : 0;

    [Preserve] public void SetHelios(string json) {
        if(string.IsNullOrWhiteSpace(json) || json.Length>128)return;
        var value=new SunRequest();
        try { JsonUtility.FromJsonOverwrite(json,value); }
        catch(ArgumentException) { return; }
        if (value.phase<0 || value.phase>3)return;
        if(float.IsNaN(value.power)||float.IsInfinity(value.power))return;
        beamPower=Clamp(value.power,0f,3f);plantLighting=value.facilities;
        if(glintSelected && requestedSky!=value.phase)StopGlint();
        requestedSky=value.phase;
        ApplySun();
    }
    // Lighting presets never modify the real vehicle snapshot or publish a command.
    void ApplySun(){
        int next=Site!=null?SkyPhase:-1;
        if(next==appliedSky || picture==null)return;
        appliedSky=next;
        // Phase 3 is an internal, read-only daylight reference. Keep the legacy
        // atmosphere, grade and glass under the same tracked sun, swap only visibility.
        Shader.SetGlobalFloat("_HeliosReference",next==3?1:0);
        Shader.SetGlobalFloat("_HeliosActive",next<0||next==3?0:1);
        studio.SolarMood(next==3?-1:next);
        picture.SetTime(VisualNight);
        track?.Lighting(VisualNight);
        if(next>=0) Debug.Log("[Helios] Lighting "+next+" sun "+(-RenderSettings.sun.transform.forward).ToString("F3"));
        probe?.Invalidate();
    }
 }

 internal sealed class HeliosStation : IDisposable {
    static readonly int SunId=Shader.PropertyToID("_HeliosSun");
    static readonly int FrameId=Shader.PropertyToID("_HeliosFrame");
    readonly Texture2D nav;
    readonly HeliosShadow shade;
    readonly HeliosEnv reflection;
    readonly HeliosFlux receiver;
    readonly HeliosMirror mirror;
    readonly SolarPark park;
    Vector4 appliedSun,appliedFrame;
    int appliedFlags,lastFrame=-2;
    public HeliosStation(Vector3[] centres,SolarPark owner){
        park=owner;
        var bytes=Resources.Load<TextAsset>("Works/HeliosSky");
        if(!bytes)throw new InvalidOperationException("Helios radiance");
        try{
            var sky=bytes.GetData<byte>();
            if(sky.Length!=256*256*8)throw new InvalidOperationException("Helios radiance");
            nav=new Texture2D(256,256,TextureFormat.RGBAHalf,false,true){
                 name="Sky view | spectral scattering",filterMode=FilterMode.Bilinear,wrapMode=TextureWrapMode.Clamp};
            nav.LoadRawTextureData(sky);nav.Apply(false,true);
            Shader.SetGlobalTexture("_HeliosAtmosphere",nav);
        }finally{Resources.UnloadAsset(bytes);}
        shade=new HeliosShadow();
        reflection=new HeliosEnv();
        receiver=new HeliosFlux(centres);
        mirror=new HeliosMirror();
    }
    // Borrow the station's already uploaded mesh and finish. ElectricalWorks
    // owns their lifetime even when a reflection target has to be recreated.
    internal void MirrorTower(Mesh tower,Material surface)=>mirror.SetTower(tower,surface);
    public void Frame(int phase,PictureOptions q,string mode){
        if(phase==3)phase=0;
        Vector3 sun=-RenderSettings.sun.transform.forward;
        var light=new Vector4(sun.x,sun.y,sun.z,phase==2?0:1);
        var frame=new Vector4(phase,q.tier,q.shadows?1:0,q.reflections?q.reflectionStrength:0);
        int flags=park.BayFlags;
        // Station-only uniforms and tables have no eye or clock dependency.
        // Exact comparisons preserve tiny solar changes. A gap or same-tick
        // re-entry replays the binding; Reflect still runs in LateUpdate.
        int tick=Time.frameCount;
        if(lastFrame==tick-1 && flags==appliedFlags && light.Equals(appliedSun) && frame.Equals(appliedFrame)){
            lastFrame=tick;
            return;
        }
        Shader.SetGlobalVector(SunId,light);
        Shader.SetGlobalVector(FrameId,frame);
        shade.Frame(sun,phase,q.tier,q.shadows,flags);
        receiver.Frame(sun,phase,q.tier,flags);
        appliedSun=light;appliedFrame=frame;appliedFlags=flags;lastFrame=tick;
    }
    public void Reflect(Camera view,Matrix4x4 plate,PictureOptions q,string mode){
        mirror.Frame(view,plate,
                     q.tier,mode,q.reflections && q.reflectionStrength>0 && Shader.GetGlobalFloat("_HeliosReference")<.5f);
    }
    public void Dispose(){
        mirror.Dispose(); receiver.Dispose();shade.Dispose(); reflection.Dispose();
        Shader.SetGlobalTexture("_HeliosAtmosphere",null);
        Shader.SetGlobalFloat("_HeliosActive",0);
        Shader.SetGlobalFloat("_HeliosReference",0);
        UnityEngine.Object.Destroy(nav);
    }
 }
}
