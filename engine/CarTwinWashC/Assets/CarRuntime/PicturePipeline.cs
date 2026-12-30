using System;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    [Serializable]
    internal sealed class PictureOptions
    {
        public int tier = 1;
        public bool reflections = true, shadows = true, coating = true, bloom = true, aa = true;
        public bool hdrEnv = true, ao = true, microDetail = true, contactBlur = true, dynamics = true;
        public float exposure, reflectionStrength = 1, lightAngle;

        public bool Validate()
        {
            if (!Finite(exposure) || !Finite(reflectionStrength) || !Finite(lightAngle)) return false;
            tier = Clamp(tier,0,3);
            exposure = Clamp(exposure,-1,1);
            reflectionStrength = Clamp(reflectionStrength,0,2);
            lightAngle = Clamp(lightAngle,-180,180);
            return true;
        }
        static bool Finite(float n) => !float.IsNaN(n) && !float.IsInfinity(n);
    }

    // Local presentation settings never travel through the vehicle command API.
    internal sealed class PicturePipeline
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void CarTwinQuality(string json);
#endif
        readonly Camera camera;
        readonly UniversalAdditionalCameraData cameraData;
        readonly Studio studio;
        readonly DeckReflection mirror;
        readonly Bloom bloom;
        readonly Tonemapping tone;
        readonly ColorAdjustments colors;
        readonly DepthOfField focus;
        readonly VolumeProfile profile;
        readonly CinemaFilm film;
        readonly bool hdrAvailable;
        PictureOptions options = new PictureOptions();
        bool night;
        public bool Dynamics => options.dynamics;
        public int Tier => options.tier;
        public PictureOptions Settings => options;
        // Read-only diagnostics. No extra GPU readback, strings or per-frame collections.
        internal bool FilmGrade => film.Grading;
        internal bool FilmSplit => film.Split;
        internal bool FilmQualityAA => cameraData.fxaaQualityMode;
        internal bool FilmDither => cameraData.dithering;
        internal bool FilmResolve => film.Filtering;
        bool closeFocused;
        bool? lensCapable;
        internal bool FilmCloseFocus => closeFocused && focus.active;
        internal float FilmFocusStart => FilmCloseFocus ? focus.gaussianStart.value : 0f;
        internal float FilmFocusEnd => FilmCloseFocus ? focus.gaussianEnd.value : 0f;
        internal float FilmFocusRadius => FilmCloseFocus ? focus.gaussianMaxRadius.value : 0f;
        internal int FilmPasses => film.Passes;
        internal int FilmHDRFormat => film.LastFormat;
        internal float FilmPhotographicEV => colors.postExposure.value-(film.Grading ? CinemaFilmTone.ShaperEV : 0);
        public bool LocalReflections => options.reflections && options.reflectionStrength>0 && options.hdrEnv;
        readonly PictureOptions cinema=new PictureOptions {tier=2, aa=true, exposure=.06f, reflectionStrength=1.12f};
        int shot;
        float baseExposure;
        public void Aperture(float visibility)
        {
            // Fade before tone mapping. Dim all surfaces, including the ground reflection.
            float iris=Clamp01(visibility);
            colors.postExposure.Override(baseExposure + Log(Max(1f/65536,iris*iris),2));
        }
        public Vector3 FocusTarget {get;set;}
        public void FocusPlate()
        {
            if(!focus.active || closeFocused) return;
            float distance=Vector3.Distance(camera.transform.position,FocusTarget);
            focus.gaussianStart.Override(distance+.27f);
            focus.gaussianEnd.Override(distance+3.4f);
        }
        // Called only after the final camera transform and dolly distance have
        // been applied. Seeking and a fresh shot at the same time are identical.
        internal void RepairLens(bool repair,string mode,float seconds,Vector3 socket)
        {
            if(shot!=0) return;
            if(repair && options.tier==3 && film.Grading && camera.allowHDR &&
                cameraData.renderPostProcessing && !camera.allowMSAA &&
                cameraData.requiresDepthOption==CameraOverrideOption.On &&
                !camera.orthographic && camera.cameraType==CameraType.Game &&
                cameraData.renderType==CameraRenderType.Base &&
                cameraData.scriptableRenderer is UniversalRenderer &&
                CinemaFilmFocus.Enabled && CinemaFilmFocus.Plan(mode,seconds,socket-camera.transform.position,
                    camera.transform.forward,camera.fieldOfView,out var lens))
            {
                if(!lensCapable.HasValue) lensCapable=CinemaFilmFocus.Supported();
                if(lensCapable.Value){
                    focus.gaussianStart.Override(lens.x);
                    focus.gaussianEnd.Override(lens.y);
                    focus.gaussianMaxRadius.Override(lens.z);
                    focus.active=true;
                    closeFocused=true;
                    return;
                }
            }
            if(closeFocused){
                closeFocused=false;
                focus.active=false;
                focus.gaussianMaxRadius.Override(.83f);
            }
        }
        public void SetShot(int index,float phase)
        {
            shot=index;
            studio.SetAwake(index,phase);
            Apply();
        }

        public PicturePipeline(Transform root, Camera view, Studio scene, DeckReflection deck)
        {
            mirror = deck;
            camera = view;
            studio = scene;
            hdrAvailable = SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf) ||
                           SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.RGB111110Float);
            cameraData = camera.GetUniversalAdditionalCameraData();
            cameraData.renderPostProcessing = true;
            cameraData.requiresColorOption = CameraOverrideOption.Off;
            cameraData.requiresDepthOption = CameraOverrideOption.Off;
            var volume = Geometry.Node("Car colour grade",root,Vector3.zero).gameObject.AddComponent<Volume>();
            volume.isGlobal = true;
            volume.priority = 10;
            profile = ScriptableObject.CreateInstance<VolumeProfile>();
            volume.sharedProfile = profile;
            bloom = profile.Add<Bloom>(false);
            tone = profile.Add<Tonemapping>(false);
            colors = profile.Add<ColorAdjustments>(false);
            focus = profile.Add<DepthOfField>(false);
            film = new CinemaFilm(profile,view,cameraData);
            focus.mode.Override(DepthOfFieldMode.Gaussian);
            focus.gaussianMaxRadius.Override(.83f);
            focus.highQualitySampling.Override(true);
            bloom.clamp.Override(6f);
            SetTime(false);
        }

        public void SetTime(bool value)
        {
            night = value;
            studio.Lighting(value);
            Apply();
        }

        public void SetOutdoor(bool field,bool autumn=false)
        {
            studio.SetOutdoor(field,autumn);
            Apply();
        }

        public void Configure(PictureOptions next)
        {
            options = next;
            Apply();
#if UNITY_WEBGL && !UNITY_EDITOR
            CarTwinQuality(JsonUtility.ToJson(options));
#endif
        }

        void Apply()
        {
            var q = shot>0?cinema:options;
            studio.SetQuality(q.tier,q.shadows,q.reflections,q.reflectionStrength,q.lightAngle);
            mirror.Set(!studio.Outdoor && q.tier>=2 && q.reflections,night,q.reflectionStrength,q.contactBlur);
            closeFocused=false;
            focus.gaussianMaxRadius.Override(.83f);
            focus.active=shot==3 && options.tier>=2;
            cameraData.requiresDepthOption=(focus.active || (shot==0 && studio.Outdoor && !studio.Woodland))?CameraOverrideOption.On:CameraOverrideOption.Off;
            FocusPlate();
            var cube = RenderSettings.customReflectionTexture;
            float angle = q.lightAngle * Deg2Rad;
            float scale = q.reflections && cube ? q.reflectionStrength : 0;
            Shader.SetGlobalTexture("_CarStudioEnvironment",cube);
            Shader.SetGlobalVector("_CarLightFrame",new Vector4(Cos(angle),Sin(angle),scale,q.coating ? 1:0));
            Shader.SetGlobalVector("_CarLighting",new Vector4(night?1:0,q.tier==0?0:1,cube ? Max(1,cube.mipmapCount-1) : 6,studio.Outdoor?1:0));
            Shader.SetGlobalVector("_CarQualityFlags",new Vector4((q.aa || q.tier >= 2) ? 1f : 0f,q.ao ? 1f : 0f,q.hdrEnv ? 1f : 0f,q.microDetail ? 1f : 0f));
            bool station=studio.Mood>=0 && shot==0 && studio.Outdoor && !studio.Woodland;
            camera.allowHDR = hdrAvailable && (q.tier>0 || q.bloom || CinemaFilm.WantsHDR(station));
            // In WebGL the browser already downsamples the supersampled backing
            // buffer. Avoid an additional multi-sample HDR resolve at every frame.
            camera.allowMSAA = false;
            cameraData.renderShadows = q.shadows;
            cameraData.antialiasing = q.aa ? AntialiasingMode.FastApproximateAntialiasing : AntialiasingMode.None;
            tone.mode.Override(camera.allowHDR ? TonemappingMode.ACES : TonemappingMode.None);
            bloom.intensity.Override(q.bloom ? (night ? .36f : .14f) : 0);
            bloom.threshold.Override(camera.allowHDR ? (night ? .99f : 1.14f) : .91f);
            bloom.scatter.Override(night ? .68f : .55f);
            bloom.maxIterations.Override(q.tier >= 2 ? 4 : 3);
            bloom.highQualityFiltering.Override(q.tier>=3);
            colors.postExposure.Override(q.exposure + (camera.allowHDR ? (night?.19f:-.23f) : -.06f));
            colors.saturation.Override(camera.allowHDR ? -4f : 0);
            colors.contrast.Override(night ? 4f : 2f);
            if(shot==0 && studio.Woodland && !night)
            {
                colors.postExposure.Override(q.exposure-.09f);
                colors.saturation.Override(1.25f);
                colors.contrast.Override(3.0f);
                bloom.intensity.Override(q.bloom?.105f:0);
                bloom.threshold.Override(1.24f);
            }
            if(shot>0)
            {
                bloom.intensity.Override(.075f);
                bloom.threshold.Override(1.42f);
                colors.postExposure.Override(shot==3?-.05f:.03f);
                colors.saturation.Override(-3f);
                colors.contrast.Override(5f);
            }
            if(station){
                bool warm=studio.Mood==1;
                bloom.intensity.Override(q.bloom?(night?.21f:warm?.115f:.09f):0);
                bloom.threshold.Override(night?.93f:1.34f);
                colors.postExposure.Override(q.exposure+(night?.64f:warm?-.025f:-.17f));
                colors.saturation.Override(warm?3f:1.5f);
                colors.contrast.Override(night?3f:6f);
            }
            film.Apply(q,station,camera.allowHDR,night,studio.Mood==1,cameraData,tone,colors,bloom);
            baseExposure=colors.postExposure.value;
        }

        public void Dispose()
        {
            film.Dispose();
            Shader.SetGlobalTexture("_CarStudioEnvironment",null);
            Shader.SetGlobalVector("_CarLightFrame",Vector4.zero);
            Shader.SetGlobalVector("_CarLighting",Vector4.zero);
            Shader.SetGlobalVector("_CarQualityFlags",Vector4.zero);
            foreach (var component in profile.components) UnityEngine.Object.Destroy(component);
            UnityEngine.Object.Destroy(profile);
        }
    }
}
