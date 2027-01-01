using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace CarTwin.Runtime
{
    // Six overlapping frusta. Capture one per visit and reproject each one from
    // its own world-space origin. No readback, face copies, or recursive vehicle passes.
    internal sealed class GroveProbe : IDisposable
    {
        static readonly Vector3[] Axes={Vector3.right,Vector3.left,Vector3.forward,Vector3.back,Vector3.up,Vector3.down};
        static readonly int[] Order={0,1,4,2,3,5};
        static readonly int Grade=Shader.PropertyToID("_GroveFilm");
        static readonly int Weight=Shader.PropertyToID("_GroveBlend");
        readonly int[] images=new int[6], positions=new int[6];
        readonly RenderTexture[] faces=new RenderTexture[6];
        readonly Camera probe;
        readonly UniversalRenderPipeline.SingleCameraRequest request=new UniversalRenderPipeline.SingleCameraRequest();
        int serial,size;
        bool failed,night;
        float ramp, next;

        public GroveProbe(Transform root)
        {
            probe=Geometry.Node("Canopy radiance • interleaved",root,Vector3.zero).gameObject.AddComponent<Camera>();
            probe.enabled=false;
            probe.cullingMask=1; // Forest, terrain and sky. Exclude HUD and all rigid bodies.
            probe.allowMSAA=probe.useOcclusionCulling=false;
            probe.clearFlags=CameraClearFlags.SolidColor;
            probe.backgroundColor=Color.black;
            probe.fieldOfView=96;
            probe.aspect=1;
            probe.nearClipPlane=.31f;
            probe.farClipPlane=1300;
            var data=probe.GetUniversalAdditionalCameraData();
            data.renderShadows=data.renderPostProcessing=false;
            data.requiresColorOption=data.requiresDepthOption=CameraOverrideOption.Off;
            for(int f=0;f<6;f++)
            {
                images[f]=Shader.PropertyToID("_GroveFace"+f);
                positions[f]=Shader.PropertyToID("_GroveEye"+f);
            }
        }

        void Allocate(int width)
        {
            Release();
            bool hdr=SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf);
            probe.allowHDR=hdr;
            for(int f=0;f<6;f++)
            {
                var desc=new RenderTextureDescriptor(width,width,hdr?RenderTextureFormat.ARGBHalf:RenderTextureFormat.ARGB32,16) {
                    msaaSamples=1,useMipMap=true,mipCount=6,autoGenerateMips=true
                };
                var rt=faces[f]=new RenderTexture(desc) {
                    name="Autumn reflection "+f,filterMode=FilterMode.Trilinear,wrapMode=TextureWrapMode.Clamp
                };
                if(!rt.Create()) throw new InvalidOperationException("Missing grove probe target");
                Shader.SetGlobalTexture(images[f],rt);
            }
            size=width;
        }

        public void Invalidate(){ serial=0; ramp=0;next=0; Shader.SetGlobalFloat(Weight,0); }
        public void Tick(Vector3 subject,int tier,bool lightsOut,bool render,bool solar=false)
        {
            probe.cullingMask=solar?1|(1<<26):1;
            var grade=new Vector4(tier,0,lightsOut?1:0,0);
            Shader.SetGlobalVector(Grade,grade);
            if(failed || !render || tier<2 || RenderPipelineManager.currentPipeline==null)
            {
                if(size>0) Release();
                return;
            }
            try
            {
                int width=tier>=3?256:128;
                if(size!=width) Allocate(width);
                if(night!=lightsOut) { night=lightsOut; serial=0; ramp=0; }
                if(serial>=6)
                {
                    ramp=Mathf.MoveTowards(ramp,1,Time.unscaledDeltaTime*4);
                    Shader.SetGlobalFloat(Weight,ramp);
                    if(Time.unscaledTime<next) return;
                }
                else Shader.SetGlobalFloat(Weight,0);
                int f=Order[serial%6];
                var centre=subject+new Vector3(0,1.08f,.0f);
                probe.transform.SetPositionAndRotation(centre,
                    Quaternion.LookRotation(Axes[f],f==4?Vector3.back:f==5?Vector3.forward:Vector3.up));
                request.destination=faces[f];
                Shader.SetGlobalVector(Grade,new Vector4(tier,1,lightsOut?1:0,0));
                if(solar)Shader.SetGlobalFloat("_HeliosCapture",1);
                RenderPipeline.SubmitRenderRequest(probe,request);
                Shader.SetGlobalVector(positions[f],new Vector4(centre.x,centre.y,centre.z,1));
                ++serial;
                next=Time.unscaledTime+(tier>=3?.010f:.019f);
                if(serial==6) Debug.Log("[Autumn] Local reflection 6 x "+width+" ready");
            }
            catch(Exception e)
            {
                Release();
                failed=true;
                Debug.LogWarning("[Autumn] Local reflection fallback: "+e.Message);
            }
            finally { Shader.SetGlobalFloat("_HeliosCapture",0); Shader.SetGlobalVector(Grade,grade); }
        }

        void Release()
        {
            Shader.SetGlobalFloat(Weight,0);
            serial=size=0;
            ramp=0;
            request.destination=null;
            for(int f=0;f<6;f++)
            {
                Shader.SetGlobalTexture(images[f],null);
                if(!faces[f]) continue;
                faces[f].Release();
                UnityEngine.Object.Destroy(faces[f]);
                faces[f]=null;
            }
        }
        public void Dispose()
        {
            Release();
            Shader.SetGlobalVector(Grade,Vector4.zero);
            if(probe) UnityEngine.Object.Destroy(probe.gameObject);
        }
    }
}
