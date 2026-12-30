using System;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using Object = UnityEngine.Object;

namespace CarTwin.Runtime
{
    // One field per active woodland. Only the high tiers allocate or dispatch.
    // World anchoring keeps the main view, reflection and shadow cameras in sync.
    internal sealed class GroveWind : IDisposable
    {
        const int Size = 192;
        const GraphicsFormat Format = GraphicsFormat.R16G16B16A16_SFloat;
        const string KernelName = "CanopyWind";
        static readonly int Field = Shader.PropertyToID("_GroveWindField");
        static readonly int Ready = Shader.PropertyToID("_GroveWindReady");
        static readonly int Output = Shader.PropertyToID("_CanopyOutput");
        static readonly int Vehicle = Shader.PropertyToID("_CanopyVehicle");
        static readonly int Facing = Shader.PropertyToID("_CanopyFacing");

        ComputeShader solver;
        RenderTexture field;
        int kernel;
        bool active, failed, disposed, reportedGPU, reportedCPU;

        public bool Enabled { get; set; } = true;

        public GroveWind()
        {
            try { BindAnalytic(); }
            catch (Exception e) { Fail(e.Message); }
        }

        void BindAnalytic()
        {
            // A valid sampled texture is required even when the shader branch
            // skips its lookup. Unbind a UAV before releasing its storage.
            Shader.SetGlobalFloat(Ready, 0);
            Shader.SetGlobalTexture(Field, Texture2D.grayTexture);
            active = false;
        }

        void ReportCPU(string reason)
        {
            if (reportedCPU) return;
            reportedCPU = true;
            Debug.Log("[Grove2] analytic wind | " + reason);
        }

        bool Initialize()
        {
            if (!SystemInfo.supportsComputeShaders ||
                !SystemInfo.IsFormatSupported(Format, FormatUsage.LoadStore) ||
                !SystemInfo.IsFormatSupported(Format, FormatUsage.Sample) ||
                !SystemInfo.IsFormatSupported(Format, FormatUsage.Linear))
                return Fail("filtered half4 storage unavailable");

            var source = Resources.Load<ComputeShader>("Autumn/CanopyWind");
            if (!source || !source.HasKernel(KernelName))
                return Fail("missing CanopyWind kernel");
            solver = Object.Instantiate(source);
            kernel = solver.FindKernel(KernelName);
            if (kernel < 0 || !solver.IsSupported(kernel))
                return Fail("unsupported CanopyWind kernel");

            var desc = new RenderTextureDescriptor(Size, Size, Format, 0)
            {
                enableRandomWrite = true, msaaSamples = 1, mipCount = 1,
                useMipMap = false, autoGenerateMips = false
            };
            field = new RenderTexture(desc)
            {
                name = "Autumn | world-space wind XZ",
                filterMode = FilterMode.Bilinear, wrapMode = TextureWrapMode.Clamp
            };
            if (!field.Create() || field.graphicsFormat != Format)
                return Fail("cannot allocate half4 wind field");
            solver.SetTexture(kernel, Output, field);
            return true;
        }

        public void Tick(Vector3 position, Quaternion rotation, float speedKmh, int tier)
        {
            if (disposed || failed) return;
            try
            {
                if (!Enabled || tier < 2)
                {
                    if (active) BindAnalytic();
                    ReportCPU(Enabled ? "quality tier" : "disabled");
                    return;
                }
                if (!field && !Initialize()) return;
                if (!field.IsCreated() || !solver)
                {
                    Fail("lost wind resources");
                    return;
                }
                Vector3 f = rotation * Vector3.forward;
                float inv = 1 / Mathf.Sqrt(Mathf.Max(1e-5f, f.x*f.x + f.z*f.z));
                float speed = Mathf.Clamp01(Mathf.Abs(speedKmh) / 44f);
                solver.SetVector(Vehicle, new Vector4(position.x, position.z, speed, Time.time));
                solver.SetVector(Facing, new Vector4(f.x*inv, f.z*inv, 320f / Size, Size));
                solver.Dispatch(kernel, Size / 8, Size / 8, 1);
                if (active) return;
                Shader.SetGlobalTexture(Field, field);
                Shader.SetGlobalFloat(Ready, 1);
                active = true;
                if (!reportedGPU)
                {
                    Debug.Log("[Grove2] GPU wind | 192x192 RGBA16F");
                    reportedGPU = true;
                }
            }
            catch (Exception e) { Fail(e.Message); }
        }

        bool Fail(string reason)
        {
            failed = true;
            Release();
            ReportCPU(reason);
            return false;
        }

        void Release()
        {
            try { BindAnalytic(); } catch (Exception) { active = false; }
            // The device may have been lost. Try each cleanup independently.
            try { if (solver) Object.Destroy(solver); } catch (Exception) { }
            try { if (field) field.Release(); } catch (Exception) { }
            try { if (field) Object.Destroy(field); } catch (Exception) { }
            solver = null;
            field = null;
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed = true;
            Release();
        }
    }
}
