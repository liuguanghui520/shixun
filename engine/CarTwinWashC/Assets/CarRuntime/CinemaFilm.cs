using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace CarTwin.Runtime
{
#if UNITY_EDITOR
    // The isolated review harness sets these before applying the shot's quality.
    public static class CinemaFilmReview
    {
        public static bool Grade=true, Resolve=true, QualityAA=true, Dither=true, Split=false;
        public static bool CloseFocus=false;
        public static int Passes { get; internal set; }
    }
#endif

    internal sealed class CinemaFilm : IDisposable
    {
        readonly ColorLookup lookup;
        readonly CinemaFilmResolve resolve;
        Texture2D strip, gold;
        bool warned;
        internal bool Grading => lookup.contribution.value>0;
        internal bool Split => Grading && gold && lookup.texture.value==gold;
        internal bool Filtering => resolve.Active;
        internal int Passes => resolve.Passes;
        internal int LastFormat => resolve.LastFormat;

        public CinemaFilm(VolumeProfile profile,Camera camera,UniversalAdditionalCameraData data)
        {
            lookup=profile.Add<ColorLookup>(false);
            resolve=new CinemaFilmResolve(camera,data);
        }

        static bool UseGrade
        {
            get
            {
#if UNITY_EDITOR
                return CinemaFilmReview.Grade;
#else
                return true;
#endif
            }
        }

        public static bool WantsHDR(bool station) => station && UseGrade;

        static bool UseSplit
        {
            get
            {
#if UNITY_EDITOR
                return CinemaFilmReview.Split;
#else
                return true;
#endif
            }
        }

        bool Available(bool split)
        {
            if (warned) return false;
            try
            {
                var asset=UniversalRenderPipeline.asset;
                if (asset==null || !asset.supportsHDR || asset.useFastSRGBLinearConversion ||
                    asset.colorGradingMode!=ColorGradingMode.LowDynamicRange ||
                    QualitySettings.activeColorSpace!=ColorSpace.Linear ||
                    !SystemInfo.SupportsTextureFormat(TextureFormat.RGBAHalf))
                    throw new NotSupportedException("Expected linear HDR buffers and URP LDR grading with precise sRGB");
                Texture2D selected=split ? gold : strip;
                if (!selected)
                {
                    int n=asset.colorGradingLutSize;
                    if (n!=32) throw new NotSupportedException("Expected the calibrated 32-point LUT");
                    selected=new Texture2D(n*n,n,TextureFormat.RGBAHalf,false,true)
                    {
                        name=split ? "Cinema | gold to SDR" : "Cinema | scene to SDR",
                        wrapMode=TextureWrapMode.Clamp,
                        filterMode=FilterMode.Bilinear, anisoLevel=0
                    };
                    if (split) gold=selected; else strip=selected;
                    selected.SetPixels(CinemaFilmTone.Bake(n,split));
                    selected.Apply(false,true);
                }
                if (lookup.texture.value!=selected) lookup.texture.Override(selected);
                if (!lookup.ValidateLUT()) throw new InvalidOperationException("Invalid URP grading LUT");
                return true;
            }
            catch (Exception ex)
            {
                warned=true;
                Debug.LogWarning("[Cinema] Retaining original colour grade. "+ex.Message);
                return false;
            }
        }

        public void Apply(PictureOptions q,bool station,bool hdr,bool night,bool warm,
            UniversalAdditionalCameraData data,Tonemapping tone,ColorAdjustments colors,Bloom bloom)
        {
            bool fine=station && hdr && q.tier>=2;
            bool edge=fine && q.aa;
            bool dither=fine, quality=edge, suppress=edge;
#if UNITY_EDITOR
            dither &= CinemaFilmReview.Dither;
            quality &= CinemaFilmReview.QualityAA;
            suppress &= CinemaFilmReview.Resolve;
#endif
            data.fxaaQualityMode=quality;
            data.fxaaContrastThreshold=quality ? .155f : .125f;
            data.fxaaMinContrastThreshold=quality ? (night ? .009f : .016f) : .012f;
            data.dithering=dither;
            resolve.Set(suppress,q.tier);

            bool active=station && hdr && UseGrade && Available(q.tier==3 && warm && !night && UseSplit);
            lookup.contribution.Override(active ? 1f : 0f);
            if (!active) return;
            // Include the inverse scaling inside the film LUT. Only q.exposure
            // and this fixed phase bias change the photographic exposure.
            float bias=night ? .46f : warm ? .015f : -.14f;
            colors.postExposure.Override(q.exposure+bias+CinemaFilmTone.ShaperEV);
            colors.saturation.Override(0);
            colors.contrast.Override(0);
            tone.mode.Override(TonemappingMode.Neutral);
            // URP extracts bloom in unexposed linear scene light.
            bloom.intensity.Override(q.bloom ? (night ? .134f : warm ? .078f : .066f) : 0);
            bloom.threshold.Override(night ? 1.00f : 1.25f);
            bloom.scatter.Override(night ? .61f : .53f);
        }

        public void Dispose()
        {
            resolve.Dispose();
            lookup.texture.Override(null);
            if (strip) UnityEngine.Object.Destroy(strip);
            if (gold) UnityEngine.Object.Destroy(gold);
            strip=null;
            gold=null;
        }
    }
}
