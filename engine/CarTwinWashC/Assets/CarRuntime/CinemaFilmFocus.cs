using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Experimental.Rendering;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // Gaussian far-only approximation. No focus history, custom targets,
    // temporal smoothing, depth reads from script or postprocessing shader.
    internal static class CinemaFilmFocus
    {
        internal static bool Enabled
        {
            get
            {
#if UNITY_EDITOR
                return CinemaFilmReview.CloseFocus;
#else
                return true;
#endif
            }
        }

        internal static bool Supported()
        {
            // URP requires an MRT prefilter and a filterable CoC target. Avoid
            // the 8-bit fallback on devices with limited depth/format support.
            var shader=Shader.Find("Hidden/Universal Render Pipeline/GaussianDepthOfField");
            const FormatUsage need=FormatUsage.Linear | FormatUsage.Render;
            bool ok=shader && shader.isSupported && shader.passCount>=5 &&
                SystemInfo.graphicsShaderLevel>=35 && SystemInfo.supportedRenderTargetCount>=2 &&
                SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.Depth) &&
                (SystemInfo.IsFormatSupported(GraphicsFormat.R16_UNorm,need) ||
                 SystemInfo.IsFormatSupported(GraphicsFormat.R16_SFloat,need));
            if(!ok)Debug.LogWarning("[Cinema] Close focus skipped. Depth copy, filtered CoC and MRT required.");
            return ok;
        }

        static float Ramp(float a,float b,float t)
        {
            float x=Clamp01((t-a)/(b-a));
            return x*x*(3f-2f*x);
        }

        internal static bool Plan(string mode,float time,Vector3 delta,Vector3 forward,
            float verticalFov,out Vector3 result)
        {
            result=default;
            if((mode!="auto" && mode!="tool") || !(time>=9.55f && time<17.94f) ||
                !(verticalFov>=18 && verticalFov<=60))return false;
            float distance=Vector3.Dot(forward,delta);
            if(!(distance>.045f && distance<1.36f))return false;
            float strength=1-Ramp(.85f,1.36f,distance);
            if(mode=="tool")strength*=Ramp(9.55f,10.17f,time)*(1-Ramp(17.37f,17.94f,time));
            if(!(strength>.00025f))return false;
            // Support function along the view axis. Union of the full cabinet
            // including the warning, lock and indicators, and swept J4 through
            // the camera cover. Bounds measured from ServiceRig + ServiceMotion.
            Vector3 d=new Vector3(Abs(forward.x),Abs(forward.y),Abs(forward.z));
            float door=Vector3.Dot(forward,new Vector3(-.139f,-.145f,.085f))+
                       Vector3.Dot(d,new Vector3(.196f,.235f,.103f));
            float wrist=Vector3.Dot(forward,new Vector3(.005f,-.016f,-.342f))+
                        Vector3.Dot(d,new Vector3(.163f,.181f,.352f));
            float start=distance+Max(door,wrist)+.055f;
            // 36 mm horizontal gate cropped to 16:9. A thin-lens far disc at
            // f/22 gives a scale bound only. The protected interval is larger
            // than optical DOF. Radius is in URP's half-resolution convention.
            float f=.010125f/Tan(.5f*verticalFov*Deg2Rad);
            float plane=Max(f+.025f,Lerp(distance,start,.30f));
            float radius=Clamp(135f*f*f/(.02025f*22f*(plane-f)),.51f,.84f);
            // The admitted range widens continuously as the viewer backs off.
            // Move the transition past the far clip before turning it off.
            float range=(.34f+1.22f*start)/(strength*strength);
            float fade=1f-Ramp(0f,.017f,strength);
            float near=start+7600f*fade;
            result=new Vector3(near,near+Min(20000f,range),Lerp(.50f,radius,strength));
            return true;
        }
    }
}
