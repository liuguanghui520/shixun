using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace CarTwin.Runtime
{
    // Enqueue only for this camera, including its SingleCameraRequest. The
    // station has a single forward base camera and a single-sampled HDR stack.
    internal sealed class CinemaFilmResolve : ScriptableRenderPass, IDisposable
    {
        const string Label="Cinema | isolated highlights";
        readonly Camera source;
        readonly UniversalAdditionalCameraData data;
        Material material;
        bool subscribed, failed;
        int pending;
        internal bool Active => subscribed && !failed;
        internal int Passes { get; private set; }
        internal int LastFormat { get; private set; }=-1;

        public CinemaFilmResolve(Camera source,UniversalAdditionalCameraData data)
        {
            this.source=source;
            this.data=data;
            renderPassEvent=RenderPassEvent.BeforeRenderingPostProcessing-1;
        }

        void Stop()
        {
            if (subscribed) RenderPipelineManager.beginCameraRendering-=Begin;
            subscribed=false;
            pending=0;
            LastFormat=-1;
        }

        void Unsupported(string reason)
        {
            Stop();
            if (failed) return;
            failed=true;
            Debug.LogWarning("[Cinema] Spatial highlight filter skipped. "+reason);
        }

        public void Set(bool active,int tier)
        {
            LastFormat=-1;
            if (!active || failed) { Stop(); return; }
            if (!material)
            {
                var shader=Shader.Find("CarTwin/CinemaFilmResolve");
                if (!shader || !shader.isSupported || shader.passCount==0)
                {
                    Unsupported("Shader missing or unsupported");
                    return;
                }
                material=new Material(shader){ name=Label, hideFlags=HideFlags.HideAndDontSave };
            }
            material.SetFloat("_FilmStrength",tier>=3 ? 1 : .78f);
            if (subscribed) return;
            subscribed=true;
            RenderPipelineManager.beginCameraRendering+=Begin;
        }

        void Begin(ScriptableRenderContext context,Camera camera)
        {
            if (camera!=source || !camera || !data || !data.renderPostProcessing) return;
            if (!(data.scriptableRenderer is UniversalRenderer renderer) || data.renderType!=CameraRenderType.Base)
            {
                Unsupported("Expected the station's Universal base renderer");
                return;
            }
            if (++pending>3)
            {
                Unsupported("Renderer did not execute the pass");
                return;
            }
            renderer.EnqueuePass(this);
        }

        public override void Execute(ScriptableRenderContext context,ref RenderingData frame)
        {
            pending=0;
            ref var view=ref frame.cameraData;
            if (!subscribed || !material || view.camera!=source || !view.postProcessEnabled ||
                !view.isHdrEnabled || view.isPreviewCamera || view.isSceneViewCamera) return;
            var desc=view.cameraTargetDescriptor;
            var sourceColour=view.renderer.cameraColorTargetHandle;
            if (desc.msaaSamples!=1 || desc.dimension!=TextureDimension.Tex2D ||
                sourceColour==null || !sourceColour.rt)
            {
                Unsupported("Expected a single-sampled intermediate 2D colour target");
                return;
            }
            if (desc.width<3 || desc.height<3) return;
            // The URP 14 overload uses the existing front/back colour handles,
            // then swaps them. No extra RTHandle or camera depth copy.
            var cmd=CommandBufferPool.Get(Label);
            try
            {
                Blit(cmd,ref frame,material);
                context.ExecuteCommandBuffer(cmd);
                LastFormat=(int)desc.graphicsFormat;
                ++Passes;
#if UNITY_EDITOR
                ++CinemaFilmReview.Passes;
#endif
            }
            finally { CommandBufferPool.Release(cmd); }
        }

        public void Dispose()
        {
            Stop();
            if (material) UnityEngine.Object.Destroy(material);
            material=null;
        }
    }
}
