#if UNITY_WEBGL && !UNITY_EDITOR
using System;
using System.Globalization;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace CarTwin.Runtime
{
    // One readback in flight. A replacement can queue while a cancelled readback drains.
    internal sealed class WebGpuCapture
    {
        [DllImport("__Internal")] static extern int CarTwinCaptureBegin(double id,out int width,out int height);
        [DllImport("__Internal")] static extern void CarTwinCaptureCancel();
        [DllImport("__Internal")] static extern void CarTwinCapture(double id,byte[] rgba,int bytes,int pitch,int bgra,string error);

        Frame queued, active;
        int lastWidth, lastHeight;

        internal void Request(string value)
        {
            // Preserve identifiers above Int32, including Date.now(), exactly in JS.
            if (string.IsNullOrEmpty(value) || value.Length>16 ||
                !long.TryParse(value,NumberStyles.None,CultureInfo.InvariantCulture,out long id) ||
                id<=0 || id>9007199254740991L) return;
            if (CarTwinCaptureBegin(id,out int width,out int height)==0) return;
            if (active!=null) active.Cancelled=true;
            queued=new Frame(id,width,height);
        }

        internal void Cancel()
        {
            queued=null;
            if (active!=null) active.Cancelled=true;
            CarTwinCaptureCancel();
        }

        internal void Tick(Camera camera)
        {
            // A click immediately after entering presentation can arrive one frame
            // before Screen catches up with the host canvas. Do not change the
            // swap buffer or use a stale projection while waiting for that resize.
            int width=Screen.width, height=Screen.height;
            bool stable=lastWidth==width && lastHeight==height;
            lastWidth=width;
            lastHeight=height;
            if (queued!=null && queued.Expired()) queued=null;
            if (active!=null)
            {
                active.Poll();
                if (!active.Finished) return;
                active=null;
            }
            if (queued==null || !stable || !queued.Matches(width,height)) return;
            active=queued;
            queued=null;
            active.Start(camera);
        }

        sealed class Frame
        {
            const double Timeout=8;
            readonly double id, deadline;
            readonly int width,height;
            RenderTexture target;
            AsyncGPUReadbackRequest readback;
            public bool Cancelled;
            public bool Finished { get; private set; }

            internal Frame(long requestId,int w,int h)
            {
                id=requestId;
                width=w;
                height=h;
                deadline=Time.realtimeSinceStartupAsDouble+Timeout;
            }

            internal bool Matches(int w,int h) => w==width && h==height;

            internal bool Expired()
            {
                if (Time.realtimeSinceStartupAsDouble<deadline) return false;
                Fail("Capture timed out waiting for canvas or previous readback");
                return true;
            }

            void Render(Camera camera)
            {
                // URP 14 inherits an offscreen target's *format* for the scene
                // buffers as well. Direct rendering to sRGB8 would clip highlights
                // before bloom, exposure and tone mapping, even with allowHDR.
                var previousTarget=camera.targetTexture;
                var previousActive=RenderTexture.active;
                bool previousWrite=GL.sRGBWrite;
                RenderTexture linear=null;
                try
                {
                    if (camera.allowHDR)
                    {
                        var format=SystemInfo.SupportsRenderTextureFormat(RenderTextureFormat.ARGBHalf)
                            ? RenderTextureFormat.ARGBHalf : RenderTextureFormat.RGB111110Float;
                        linear=RenderTexture.GetTemporary(width,height,24,format,RenderTextureReadWrite.Linear,1);
                        if (!linear || (!linear.IsCreated() && !linear.Create()) ||
                            (linear.graphicsFormat!=GraphicsFormat.R16G16B16A16_SFloat &&
                             linear.graphicsFormat!=GraphicsFormat.B10G11R11_UFloatPack32))
                            throw new InvalidOperationException("Cannot allocate HDR capture texture");
                    }
                    var request=new UniversalRenderPipeline.SingleCameraRequest { destination=linear ? linear : target };
                    RenderPipeline.SubmitRenderRequest(camera,request);
                    if (linear)
                    {
                        // Already graded by the original camera. Encode for PNG
                        // exactly once, matching the normal sRGB swap texture.
                        GL.sRGBWrite=true;
                        Graphics.Blit(linear,target);
                    }
                }
                finally
                {
                    if (camera.targetTexture!=previousTarget) camera.targetTexture=previousTarget;
                    RenderTexture.active=previousActive;
                    GL.sRGBWrite=previousWrite;
                    if (linear) RenderTexture.ReleaseTemporary(linear);
                }
            }

            internal void Start(Camera camera)
            {
                try
                {
                    if (Time.realtimeSinceStartupAsDouble>=deadline) throw new TimeoutException();
                    if (!SystemInfo.supportsAsyncGPUReadback)
                        throw new NotSupportedException("Asynchronous GPU readback unavailable");
                    if (width<1 || height<1 || (long)width*height>8294400 ||
                        width>SystemInfo.maxTextureSize || height>SystemInfo.maxTextureSize)
                        throw new ArgumentOutOfRangeException("Capture dimensions");

                    // Match the canvas at request time. Read the stored sRGB bytes directly,
                    // without a second linear-to-sRGB conversion or a multisample resolve.
                    target=RenderTexture.GetTemporary(width,height,camera.allowHDR ? 0 : 24,RenderTextureFormat.ARGB32,
                        RenderTextureReadWrite.sRGB,1);
                    // The temporary pool can return a descriptor with deferred allocation.
                    if (!target || (!target.IsCreated() && !target.Create()))
                        throw new InvalidOperationException("Cannot allocate capture texture");
                    if (target.graphicsFormat!=GraphicsFormat.R8G8B8A8_SRGB &&
                        target.graphicsFormat!=GraphicsFormat.B8G8R8A8_SRGB)
                        throw new InvalidOperationException("Unsupported capture format "+target.graphicsFormat);

                    Render(camera);
                    // The completion callback retains only this frame. It owns the target
                    // even if the bridge is destroyed before the readback finishes.
                    readback=AsyncGPUReadback.Request(target,0,Complete);
                }
                catch(Exception ex)
                {
                    Finished=true;
                    Release();
                    Fail(ex.Message);
                }
            }

            internal void Poll()
            {
                if (Finished) return;
                if (!Cancelled && Time.realtimeSinceStartupAsDouble>=deadline) Fail("GPU readback timed out");
                try
                {
                    // Tuanjie WebGPU requires non-blocking updates across player frames.
                    if (!readback.done && !readback.hasError) readback.Update();
                    if (!Finished && (readback.done || readback.hasError)) Complete(readback);
                }
                catch(Exception ex)
                {
                    // Suppress output but keep ownership with the registered completion callback.
                    Fail(ex.Message);
                }
            }

            void Complete(AsyncGPUReadbackRequest result)
            {
                if (Finished) return;
                Finished=true;
                try
                {
                    if (Cancelled) return;
                    if (Time.realtimeSinceStartupAsDouble>=deadline) throw new TimeoutException();
                    if (result.hasError || !result.done || result.width!=width || result.height!=height)
                        throw new InvalidOperationException("GPU readback failed or changed size");
                    var pixels=result.GetData<byte>();
                    if (pixels.Length%height!=0 || pixels.Length/height<width*4)
                        throw new InvalidOperationException("Incomplete GPU capture");
                    // The request owns pixels for this frame only. The plug-in copies rows
                    // into its own ImageData before asynchronous browser PNG encoding.
                    CarTwinCapture(id,pixels.ToArray(),pixels.Length,pixels.Length/height,
                        target.graphicsFormat==GraphicsFormat.B8G8R8A8_SRGB ? 1 : 0,string.Empty);
                }
                catch(Exception ex) { Fail(ex.Message); }
                finally { Release(); }
            }

            void Fail(string reason)
            {
                if (Cancelled) return;
                Cancelled=true;
                Debug.LogWarning("Frame capture failed: "+reason);
                CarTwinCapture(id,Array.Empty<byte>(),0,0,0,reason);
            }

            void Release()
            {
                if (target) RenderTexture.ReleaseTemporary(target);
                target=null;
            }
        }
    }
}
#endif
