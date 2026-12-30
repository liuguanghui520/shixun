using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace CarTwin.Runtime
{
    // The aperture is the image plane. A single off-axis frustum through its
    // four corners replaces a screen-sized camera and a separate oblique cut.
    internal sealed class HeliosMirror : IDisposable
    {
        const float HalfWidth = 3.03f, HalfHeight = 2.525f; // 1% filtering guard
        const int SizeX = 480, SizeY = 400;
        // 26: distant batches / sky / guide. 27: HUD. Only local geometry,
        // the vehicle and interior are allowed into the aperture.
        const int LocalLayers = 1 | (1 << 28) | (1 << 29);
        const int TowerLayer = 24;
        static readonly int Crop = Shader.PropertyToID("_HeliosMirrorCrop");
        static readonly int Stats = Shader.PropertyToID("_CinemaMirrorStats");
        static readonly int Image = Shader.PropertyToID("_HeliosMirrorMap");
        static readonly int Aperture = Shader.PropertyToID("_HeliosMirrorOrigin");
        static readonly int Across = Shader.PropertyToID("_HeliosMirrorRight");
        static readonly int Vertical = Shader.PropertyToID("_HeliosMirrorUp");
        static readonly int Capturing = Shader.PropertyToID("_HeliosMirrorPass");
        static readonly int Probe = Shader.PropertyToID("_HeliosCapture");
        static readonly int Sun = Shader.PropertyToID("_HeliosSun");
        readonly UniversalRenderPipeline.SingleCameraRequest request =
            new UniversalRenderPipeline.SingleCameraRequest();
        readonly Vector4[] a = new Vector4[12], b = new Vector4[12];
        Camera mirror;
        RenderTexture image;
        bool busy, failed, disposed, valid, large, towerFailed;
        readonly float[] ranges=new float[32];
        Mesh tower;
        Material towerMaterial;
        MeshRenderer proxy;
        MeshFilter filter;
        // Aperture bounds in metres, not screen-space texture coordinates.
        Vector4 viewport, lastCrop;
        Matrix4x4 clipVP;
        Vector3 clipCenter,clipRight,clipUp;
        float clipArea;
        bool hasClip;
        Vector4 boundAperture;
        int boundFrame=-2;
        int actualDraws;
        Vector3 lastEye, lastCenter, lastRight, lastNormal;
        Vector4 lastSun;
        string lastMode;
        float refreshAt, releaseAt;
        int submitted = -1;

        public HeliosMirror() { Unbind(); }

        // Mesh and material remain owned by ElectricalWorks. The temporary
        // renderer participates only in this camera's synchronous URP request.
        internal void SetTower(Mesh model,Material surface)
        {
            if(disposed || (tower==model && towerMaterial==surface))return;
            if(proxy)proxy.enabled=false;
            tower=model;
            towerMaterial=surface;
            if(filter)filter.sharedMesh=model;
            if(proxy)proxy.sharedMaterial=surface;
            towerFailed=false;
            Skip(false);
        }

        void PrepareTower()
        {
            if(proxy)return;
            var go=new GameObject("H00000 | borrowed tower") {
                hideFlags=HideFlags.HideAndDontSave, layer=TowerLayer };
            go.SetActive(false);
            try
            {
                filter=go.AddComponent<MeshFilter>();
                filter.sharedMesh=tower;
                proxy=go.AddComponent<MeshRenderer>();
                proxy.enabled=false;
                proxy.sharedMaterial=towerMaterial;
                proxy.shadowCastingMode=ShadowCastingMode.Off;
                proxy.receiveShadows=false;
                proxy.lightProbeUsage=LightProbeUsage.Off;
                proxy.reflectionProbeUsage=ReflectionProbeUsage.Off;
                proxy.allowOcclusionWhenDynamic=false;
                proxy.motionVectorGenerationMode=MotionVectorGenerationMode.ForceNoMotion;
                go.SetActive(true);
            }
            catch
            {
                UnityEngine.Object.Destroy(go);
                proxy=null;filter=null;
                throw;
            }
        }

        // Homogeneous clipping includes mirrors crossing the edge of the
        // viewport, and the case where every corner lies outside it.
        static float DistanceToEdge(Vector4 v, int edge)
        {
            return v.w + ((edge & 1) == 0 ? v[edge >> 1] : -v[edge >> 1]);
        }

        float VisibleFraction(Camera view, Vector3 center, Vector3 right, Vector3 up)
        {
            Matrix4x4 vp = view.projectionMatrix * view.worldToCameraMatrix;
            // Reuse projection math only, never the decision to refresh a
            // reflection. viewport is written exclusively by ClipAperture.
            if(hasClip && vp.Equals(clipVP) && center.Equals(clipCenter) &&
               right.Equals(clipRight) && up.Equals(clipUp))return clipArea;
            clipArea=ClipAperture(vp,center,right,up);
            clipVP=vp;clipCenter=center;clipRight=right;clipUp=up;hasClip=true;
            return clipArea;
        }

        float ClipAperture(Matrix4x4 vp, Vector3 center, Vector3 right, Vector3 up)
        {
            Vector4 c = vp * new Vector4(center.x,center.y,center.z,1);
            Vector4 dx = vp * new Vector4(right.x,right.y,right.z,0) * 3f;
            Vector4 dy = vp * new Vector4(up.x,up.y,up.z,0) * 2.5f;
            a[0]=c-dx-dy; a[1]=c+dx-dy; a[2]=c+dx+dy; a[3]=c-dx+dy;
            Vector4[] src=a, dst=b;
            int count=4;
            for (int edge=0; edge<6; ++edge)
            {
                int n=0;
                Vector4 p=src[count-1];
                float d=DistanceToEdge(p,edge);
                for (int i=0; i<count; ++i)
                {
                    Vector4 q=src[i];
                    float e=DistanceToEdge(q,edge);
                    if ((d>=0)!=(e>=0)) dst[n++]=p+(q-p)*(d/(d-e));
                    if (e>=0) dst[n++]=q;
                    p=q; d=e;
                }
                if (n<3) return 0;
                var swap=src; src=dst; dst=swap; count=n;
            }
            float twice=0;
            Vector4 prev=src[count-1];
            for (int i=0; i<count; ++i)
            {
                Vector4 curr=src[i];
                twice+=(prev.x*curr.y-prev.y*curr.x)/Mathf.Max(1e-8f,prev.w*curr.w);
                prev=curr;
            }
            float fraction=Mathf.Clamp01(Mathf.Abs(twice)*.125f);
            if(fraction>.08f)
            {
                Matrix4x4 inverse=vp.inverse;
                viewport=new Vector4(3f,2.5f,-3f,-2.5f);
                for(int j=0;j<count;++j)
                {
                    Vector4 pos=inverse*src[j];
                    Vector3 q=new Vector3(pos.x,pos.y,pos.z)/Mathf.Max(.00001f,pos.w)-center;
                    float x=Vector3.Dot(q,right), y=Vector3.Dot(q,up);
                    viewport.x=Mathf.Min(viewport.x,x);viewport.y=Mathf.Min(viewport.y,y);
                    viewport.z=Mathf.Max(viewport.z,x);viewport.w=Mathf.Max(viewport.w,y);
                }
            }
            return fraction;
        }

        bool ContainsTower(Vector3 eye, Vector3 normal, Vector3 right, Vector3 up,
                           float x, float y, float h, float area)
        {
            if(!tower || !towerMaterial || towerFailed || area<.09f ||
               !SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf))
                return false;
            // Project the swept crown envelope from the reflected eye onto
            // the clipped physical aperture. This remains valid under yaw,
            // pitch and lens changes, including when no corner is on screen.
            for(int i=0;i<7;i++)
            {
                Vector3 q=new Vector3(0,195+8*i,0)-eye;
                float d=Vector3.Dot(q,normal);
                if(d<=h+12f)continue;
                float sx=Vector3.Dot(q,right)/d,sy=Vector3.Dot(q,up)/d;
                float cx=x+sx*h,cy=y+sy*h;
                float dx=cx-Mathf.Clamp(cx,viewport.x,viewport.z);
                float dy=cy-Mathf.Clamp(cy,viewport.y,viewport.w);
                float r=11.7f*h/(d-11.7f);
                if(dx*dx+dy*dy<r*r*(1f+sx*sx+sy*sy))return true;
            }
            return false;
        }

        void Prepare(bool deep)
        {
            if (!mirror)
            {
                var go=new GameObject("H00000 | reflected aperture") {hideFlags=HideFlags.HideAndDontSave};
                mirror=go.AddComponent<Camera>();
                mirror.enabled=false;
                mirror.clearFlags=CameraClearFlags.SolidColor;
                mirror.backgroundColor=Color.clear;
                mirror.allowMSAA=mirror.allowDynamicResolution=mirror.useOcclusionCulling=false;
                mirror.stereoTargetEye=StereoTargetEyeMask.None;
                var data=mirror.GetUniversalAdditionalCameraData();
                data.renderShadows=data.renderPostProcessing=false;
                data.requiresColorOption=data.requiresDepthOption=CameraOverrideOption.Off;
            }
            if(deep)PrepareTower();
            if (image && image.IsCreated() && large==deep) return;
            Release();
            large=deep;
            bool hdr=SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf);
            mirror.allowHDR=hdr;
            int scale=deep ? 2 : 1;
            var desc=new RenderTextureDescriptor(SizeX*scale,SizeY*scale,
                hdr ? RenderTextureFormat.ARGBHalf : RenderTextureFormat.ARGB32,deep?24:16)
                {msaaSamples=1,useMipMap=false,autoGenerateMips=false};
            image=new RenderTexture(desc) {
                name="H00000 | local reflection", filterMode=FilterMode.Bilinear,
                wrapMode=TextureWrapMode.Clamp, hideFlags=HideFlags.HideAndDontSave
            };
            if (!image.Create()) throw new InvalidOperationException("Planar target creation failed");
            request.destination=image;
        }

        void Unbind()
        {
            boundFrame=-2;
            Shader.SetGlobalVector(Aperture,Vector4.zero);
            Shader.SetGlobalVector(Crop,Vector4.zero);
            Shader.SetGlobalVector(Stats,new Vector4(0,0,0,actualDraws));
            Shader.SetGlobalTexture(Image,Texture2D.blackTexture);
        }

        void Skip(bool release)
        {
            if (image && (release || Time.unscaledTime>releaseAt))
            {
                Release();
                return;
            }
            if (valid) Unbind();
            valid=false;
        }

        public void Frame(Camera view, Matrix4x4 pose, int tier, string mode, bool reflections)
        {
            if (disposed || busy || failed) return;
            if (!view || !reflections || tier<3 || view.orthographic ||
                RenderPipelineManager.currentPipeline==null)
            {
                Skip(true);
                return;
            }
            if (Shader.GetGlobalFloat(Probe)>.5f) { Skip(false); return; }

            // The repair mesh is submitted using the upright stem, even if
            // the tracker still holds a previous sun-following rotation.
            bool parked=mode=="repair";
            Vector3 center=parked ? pose.MultiplyPoint3x4(Vector3.up*3.5f)+Vector3.up*.35f
                                  : pose.MultiplyPoint3x4(Vector3.up*3.85f);
            Vector3 normal=parked ? Vector3.up : pose.MultiplyVector(Vector3.up).normalized;
            Vector3 right=parked ? Vector3.right : pose.MultiplyVector(Vector3.right).normalized;
            Vector3 up=Vector3.Cross(normal,right).normalized;
            Vector3 eye=view.transform.position;
            Vector3 relative=eye-center;
            float h=Vector3.Dot(relative,normal);
            float dist=relative.magnitude;
            if (h<=.45f || dist>40f || h<dist*.105f || up.sqrMagnitude<.9f)
            {
                Skip(false);
                return;
            }
            float fraction=VisibleFraction(view,center,right,up);
            float fade=Mathf.SmoothStep(0,1,Mathf.InverseLerp(.0075f,.036f,fraction)) *
                       Mathf.SmoothStep(0,1,Mathf.InverseLerp(.105f,.26f,h/dist)) *
                       Mathf.SmoothStep(0,1,Mathf.InverseLerp(.45f,1.15f,h));
            if (fade<.008f) { Skip(false); return; }

            float now=Time.unscaledTime;
            Vector4 sun=Shader.GetGlobalVector(Sun);
            Vector3 virtualEye=eye-2f*h*normal;
            float x=Vector3.Dot(relative,right), y=Vector3.Dot(relative,up);
            bool deep=(mode=="glint" || mode=="film") && sun.w>.5f &&
                ContainsTower(virtualEye,normal,right,up,x,y,h,fraction);
            Vector4 rect=new Vector4(-HalfWidth,-HalfHeight,HalfWidth,HalfHeight);
            if(deep)
            {
                // Supersample the visible part of the glass instead of filling
                // the target with unobservable sky on a tightly framed lens.
                rect.x=Mathf.Max(rect.x,viewport.x-.053f);
                rect.y=Mathf.Max(rect.y,viewport.y-.053f);
                rect.z=Mathf.Min(rect.z,viewport.z+.053f);
                rect.w=Mathf.Min(rect.w,viewport.w+.053f);
            }
            bool changed=!valid || !image || !image.IsCreated() || mode!=lastMode || deep!=large ||
                         (rect-lastCrop).sqrMagnitude>1e-8f ||
                         (eye-lastEye).sqrMagnitude>1e-7f || (center-lastCenter).sqrMagnitude>1e-8f ||
                         (normal-lastNormal).sqrMagnitude>1e-10f || (right-lastRight).sqrMagnitude>1e-10f ||
                         (sun-lastSun).sqrMagnitude>1e-9f;
            if ((changed || now>=refreshAt) && submitted!=Time.frameCount)
            {
                busy=true;
                submitted=Time.frameCount;
                float priorPass=Shader.GetGlobalFloat(Capturing);
                try
                {
                    // Even a dynamically untaken texture sample can create a
                    // WebGPU read/write hazard. Remove the binding before SRP.
                    Unbind();
                    Prepare(deep);
                    // right x up == normal. The eye is reflected, the basis is
                    // proper, so no global culling change or second UV flip.
                    mirror.transform.SetPositionAndRotation(virtualEye,Quaternion.LookRotation(normal,up));
                    float near=h+.022f, k=near/h;
                    float localFar=h+Mathf.Min(26f,Mathf.Min(5.5f*h,36f*h/dist));
                    float far=localFar;
                    if(deep)
                    {
                        // An upper bound for dot(P - reflectedEye, normal)
                        // over the 0..247 m tower including its ground plinth.
                        far=Mathf.Max(localFar,-Vector3.Dot(virtualEye,normal)
                            +247f*Mathf.Max(0,normal.y)+22f);
                    }
                    mirror.nearClipPlane=near;
                    mirror.farClipPlane=far;
                    mirror.cullingMask=(view.cullingMask & LocalLayers) | (deep ? 1<<TowerLayer : 0);
                    ranges[0]=ranges[28]=ranges[29]=deep?localFar:0;
                    mirror.layerCullSpherical=false;
                    mirror.layerCullDistances=ranges;
                    mirror.aspect=(float)SizeX/SizeY;
                    mirror.projectionMatrix=Matrix4x4.Frustum(
                        (rect.x-x)*k,(rect.z-x)*k,(rect.y-y)*k,(rect.w-y)*k,near,far);
                    Shader.SetGlobalFloat(Capturing,1);
                    try
                    {
                        if(deep)proxy.enabled=true;
                        RenderPipeline.SubmitRenderRequest(mirror,request);
                    }
                    finally { if(deep && proxy)proxy.enabled=false; }
                    if(deep)++actualDraws;
                    lastEye=eye; lastCenter=center; lastNormal=normal; lastRight=right;
                    lastSun=sun; lastMode=mode; lastCrop=rect;
                    refreshAt=now+(deep ? .32f : (mode=="work" || parked ? .041f : .082f));
                    Shader.SetGlobalVector(Across,new Vector4(right.x,right.y,right.z,1f/(rect.z-rect.x)));
                    Shader.SetGlobalVector(Vertical,new Vector4(up.x,up.y,up.z,1f/(rect.w-rect.y)));
                    Shader.SetGlobalVector(Crop,new Vector4(.5f*(rect.x+rect.z),.5f*(rect.y+rect.w),deep?1:0,0));
                    Shader.SetGlobalTexture(Image,image);
                    valid=true;
                }
                catch (Exception e)
                {
                    if(deep)towerFailed=true;
                    else failed=true;
                    Release();
                    Debug.LogWarning("[Helios] Using probe reflection instead of H00000: "+e.Message);
                    return;
                }
                finally
                {
                    Shader.SetGlobalFloat(Capturing,priorPass);
                    busy=false;
                }
            }
            if (valid && image && image.IsCreated() && (!changed || (eye==lastEye &&
                normal==lastNormal && center==lastCenter && rect==lastCrop && deep==large)))
            {
                // Every submission/resize unbinds first. Only a continuously
                // bound target can retain dimensions and the draw counter.
                int tick=Time.frameCount;
                var origin=new Vector4(center.x,center.y,center.z,fade);
                if(boundFrame!=tick-1 || !origin.Equals(boundAperture))
                {
                    Shader.SetGlobalVector(Aperture,origin);
                    Shader.SetGlobalVector(Stats,new Vector4(large?1:0,image.width,image.height,actualDraws));
                    boundAperture=origin;
                }
                boundFrame=tick;
                releaseAt=now+1.5f;
            }
            else Skip(false);
        }

        void Release()
        {
            valid=false;
            Unbind();
            request.destination=null;
            if (mirror) mirror.targetTexture=null;
            if (!image) return;
            image.Release();
            UnityEngine.Object.Destroy(image);
            image=null;
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed=true;
            actualDraws=0;
            Release();
            if(proxy)
            {
                proxy.enabled=false;
                proxy.sharedMaterial=null;
                if(filter)filter.sharedMesh=null;
                UnityEngine.Object.Destroy(proxy.gameObject);
            }
            tower=null;
            towerMaterial=null;
            if (mirror) UnityEngine.Object.Destroy(mirror.gameObject);
        }
    }
}
