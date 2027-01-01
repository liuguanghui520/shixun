using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace CarTwin.Runtime
{
    // Reflect the vehicle only. A second, reduced-resolution view below the deck
    // avoids screen-edge holes, feedback from the floor and sky/telemetry reflections.
    internal sealed class DeckReflection : IDisposable
    {
        const int VehicleLayer=28, InteriorDetailLayer=29;
        readonly Camera source, mirror;
        readonly Renderer receiver;
        readonly Material finish;
        readonly UniversalRenderPipeline.SingleCameraRequest request=new UniversalRenderPipeline.SingleCameraRequest();
        RenderTexture texture;
        Vector3 lastPosition;
        Quaternion lastRotation;
        float lastAspect, lastFov, updateUntil, nextWheelFrame;
        bool active, failed, dirty=true, awake, halfBuffer;
        int lastWidth, lightRevision;
        float opacity;
        bool blurred;
        public DeckReflection(Transform root,Transform vehicle,Camera source)
        {
            this.source=source;
            foreach(var part in vehicle.GetComponentsInChildren<Renderer>(true))
                if(part.gameObject.layer!=InteriorDetailLayer)
                    part.gameObject.layer=VehicleLayer;
            mirror=Geometry.Node("Deck reflection camera",root,Vector3.zero).gameObject.AddComponent<Camera>();
            mirror.enabled=false;
            mirror.clearFlags=CameraClearFlags.SolidColor;
            mirror.backgroundColor=Color.clear;
            mirror.allowHDR=mirror.allowMSAA=mirror.useOcclusionCulling=false;
            mirror.cullingMask=1<<VehicleLayer;
            var data=mirror.GetUniversalAdditionalCameraData();
            data.renderShadows=false;
            data.renderPostProcessing=false;
            data.requiresColorOption=data.requiresDepthOption=CameraOverrideOption.Off;
            finish=new Material(Resources.Load<Material>("CarDeckMirror")) {name="Polished deck film"};
            var g=new Geometry();
            g.Grid(finish,1,1,(u,v)=>new Vector3((u-.5f)*6.76f,.0012f,(v-.5f)*6.76f),Vector3.up);
            receiver=g.Bake("Vehicle reflection",root).GetComponent<MeshRenderer>();
            receiver.enabled=false;
            receiver.receiveShadows=false;
        }

        public void Set(bool enabled,bool night,float strength,bool contactBlur=true)
        {
            bool next=enabled && strength>.001f && !failed;
            bool stage=Studio.AwakeView==source;
            float weight=Mathf.Clamp01(strength*(stage ? .32f : night ? .37f : .26f));
            if(stage && awake && next==active && blurred==contactBlur && weight==opacity)
                return;
            active=next;
            awake=stage;
            opacity=weight;
            blurred=contactBlur;
            // At sill height even the reflected lower door falls well outside
            // the old 3.38 m display disc. Keep the film in front of the glass.
            receiver.transform.localScale=awake ? new Vector3(4,1,4) : Vector3.one;
            finish.renderQueue=awake ? (int)RenderQueue.Transparent-100 : (int)RenderQueue.Transparent;
            finish.SetFloat("_Stage",awake ? 2f : 0f);
            receiver.enabled=false;
            dirty=true;
            finish.SetFloat("_Opacity",opacity);
            finish.SetFloat("_ContactBlur",contactBlur?1f:0f);
            if(!active) ReleaseTexture();
        }

        public void Changed(bool animated)
        {
            dirty=true;
            if(animated) updateUntil=Time.unscaledTime+.95f;
        }

        public void Refresh(bool moving)
        {
            int lighting=Studio.PrepareCapture(source);
            if(lightRevision!=lighting)
            {
                lightRevision=lighting;
                dirty=true;
            }
            if(!active || failed || RenderPipelineManager.currentPipeline==null) return;
            var t=source.transform;
            float now=Time.unscaledTime;
            bool moved=(t.position-lastPosition).sqrMagnitude>(awake ? 1e-9f : 1e-6f) ||
                (awake ? !t.rotation.Equals(lastRotation) : Quaternion.Angle(t.rotation,lastRotation)>.02f) ||
                Mathf.Abs(lastAspect-source.aspect)>.0001f || Mathf.Abs(lastFov-source.fieldOfView)>.0001f;
            if(!dirty && !moved && lastWidth==source.pixelWidth && now>updateUntil &&
               (!moving || now<nextWheelFrame)) return;
            try
            {
                int w=awake ? Mathf.Clamp(source.pixelWidth*2/3,320,1440) : Mathf.Clamp(source.pixelWidth/2,320,1024);
                int h=Mathf.Clamp(Mathf.RoundToInt(w/source.aspect),160,awake ? 1440 : 1024);
                bool hdr=awake && source.allowHDR && SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf);
                if(!texture || texture.width!=w || texture.height!=h || halfBuffer!=hdr || texture.useMipMap!=awake)
                {
                    ReleaseTexture();
                    halfBuffer=hdr;
                    mirror.allowHDR=hdr;
                    // Prefilter once in the same target instead of spreading
                    // isolated copies of the running lights over the deck.
                    var desc=new RenderTextureDescriptor(w,h,hdr ? RenderTextureFormat.ARGBHalf : RenderTextureFormat.ARGB32,16) {
                        useMipMap=awake,autoGenerateMips=awake,mipCount=awake ? 5 : 1,
                        msaaSamples=1
                    };
                    texture=new RenderTexture(desc) {
                        name="Car reflection buffer",filterMode=awake ? FilterMode.Trilinear : FilterMode.Bilinear,
                        wrapMode=TextureWrapMode.Clamp
                    };
                    if(!texture.Create()) throw new InvalidOperationException("No reflection render target");
                    finish.SetTexture("_MirrorTex",texture);
                    request.destination=texture;
                }
                Vector3 Flip(Vector3 p) => new Vector3(p.x,-p.y,p.z);
                // Reflecting the up vector a second time restores handedness. Undo
                // the vertical flip in the receiving shader, never modify global culling.
                mirror.transform.SetPositionAndRotation(Flip(t.position),Quaternion.LookRotation(Flip(t.forward),-Flip(t.up)));
                mirror.aspect=source.aspect;
                mirror.fieldOfView=source.fieldOfView;
                mirror.nearClipPlane=source.nearClipPlane;
                mirror.farClipPlane=source.farClipPlane;
                RenderPipeline.SubmitRenderRequest(mirror,request);
                receiver.enabled=true;
                dirty=false;
                lastWidth=source.pixelWidth;
                lastPosition=t.position;
                lastRotation=t.rotation;
                lastAspect=source.aspect;
                lastFov=source.fieldOfView;
                nextWheelFrame=now+.08f;
            }
            catch(Exception e)
            {
                failed=true;
                receiver.enabled=false;
                ReleaseTexture();
                Debug.LogWarning("Deck reflection unavailable: "+e.Message);
            }
        }

        void ReleaseTexture()
        {
            if(!texture) return;
            request.destination=null;
            finish.SetTexture("_MirrorTex",null);
            texture.Release();
            UnityEngine.Object.Destroy(texture);
            texture=null;
        }
        public void Dispose()
        {
            ReleaseTexture();
            UnityEngine.Object.Destroy(finish);
        }
    }
}
