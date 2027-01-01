using UnityEngine;

namespace CarTwin.Runtime
{
    // Owned by the park. Only the current light's atlas and ground layers are
    // resident. A change of solar azimuth never reprojects a stale light map.
    internal sealed class HeliosShadow
    {
        static readonly Vector3 Day = new Vector3(.69f, 1f, -1.04f).normalized;
        static readonly Vector3 Gold = new Vector3(-.97f, .42f, -.20f).normalized;
        static readonly int Control = Shader.PropertyToID("_HSControl");
        static readonly int BasisU = Shader.PropertyToID("_HSBasisU");
        static readonly int BasisV = Shader.PropertyToID("_HSBasisV");
        static readonly int Trial = Shader.PropertyToID("_HSTrial");
        static readonly int Repair = Shader.PropertyToID("_HSRepair");
        static readonly int Depth = Shader.PropertyToID("_HSDepth");
        static readonly int Inner = Shader.PropertyToID("_HSInner");
        static readonly int Field = Shader.PropertyToID("_HSField");
        static readonly int Cells = Shader.PropertyToID("_HSCells");

        Texture2D depth, inner, field, cells;
        int loaded = -1, failed;
        bool disposed;

        public HeliosShadow() { Shader.SetGlobalVector(Control, Vector4.zero); }

        // Plain linear RGBA bytes. No sRGB conversion, mip chain or compression
        // is legal on an indirection table or the two-byte height channel.
        static void Decode(Texture2D target, string suffix, bool discard)
        {
            var data = Resources.Load<TextAsset>("Works/HeliosShadow" + suffix);
            if (!data) throw new System.IO.FileNotFoundException("Missing resource " + suffix);
            try
            {
                if (!target.LoadImage(data.bytes, false))
                    throw new System.IO.InvalidDataException("PNG decode " + suffix);
                // A WebGPU build may decode PNG to ARGB32. The storage byte
                // order is unspecified. Read logical channels before using an
                // RGBA transport pixel as four consecutive R8 texels.
                if (target.format != TextureFormat.RGBA32) {
                    int w=target.width, h=target.height;
                    Color32[] logical=target.GetPixels32();
                    if (!target.Reinitialize(w,h,TextureFormat.RGBA32,false))
                        throw new System.IO.InvalidDataException("RGBA reset " + suffix);
                    target.SetPixels32(logical);
                }
                if (discard) target.Apply(false,true);
            }
            finally { Resources.UnloadAsset(data); }
        }

        static Texture2D Table(string suffix, FilterMode filter)
        {
            var tex = new Texture2D(2, 2, TextureFormat.RGBA32, false, true)
            {
                name = "HeliosShadow" + suffix, filterMode = filter, wrapMode = TextureWrapMode.Clamp
            };
            try { Decode(tex, suffix, true); return tex; }
            catch { Object.Destroy(tex); throw; }
        }

        // PVA3 L1 reprojection, 4x4 subpixel samples, Unity row order.
        // DriveD/Site/projection.py verifies every removed pixel against the
        // original atlas. Gold rows overlap a few samples from H02267.
        static readonly int[] DayCuts={
            2080,2083,2080,2105,2079,2105,2073,2105,2073,2103,2072,2106,
            2072,2106,2071,2106,2071,2105,2070,2105,2070,2104,2070,2104,
            2069,2103,2069,2103,2069,2102,2090,2102};
        static readonly int[] GoldCuts={
            2083,2107,2081,2108,2081,2129,2085,2130,2086,2127,2086,2128,
            2087,2129,2088,2129,2088,2130,2089,2131,2090,2131,2111,2132,
            2124,2132};
        static readonly byte[] H2267={
            4,64,128,128,64, 5,128,255,255,239,191, 6,32,128,128,96,64,239,
            1,80, 1,175, 2,32,239, 1,112, 1,191, 1,32};

        // Mutate only decoded staging memory, before R8 mip generation.
        static void ExcludeBays(Texture2D staging,bool gold)
        {
            var bytes=staging.GetRawTextureData<byte>();
            var spans=gold?GoldCuts:DayCuts;
            int row=gold?1371:1372,tail=0;
            for(int i=0;i<spans.Length;i+=2,row++)
            {
                int end=row*4096+spans[i+1];
                for(int k=row*4096+spans[i];k<end;k++)bytes[k]=0;
                if(gold && row>=1375)
                {
                    int n=H2267[tail++];
                    for(int k=end-n;k<end;k++)bytes[k]=H2267[tail++];
                }
            }
        }

        static Texture2D Ground(Texture2D staging, string suffix, int size)
        {
            // One PNG pixel transports four consecutive single-channel samples.
            // Reinterpret the bytes in-place, then generate coverage mips in R8.
            Decode(staging, suffix, false);
            if (staging.width * 4 != size || staging.height != size)
                throw new System.IO.InvalidDataException("Shadow dimensions " + suffix);
            var tex = new Texture2D(size, size, TextureFormat.R8, true, true)
            {
                name = "HeliosShadow" + suffix, filterMode = FilterMode.Trilinear,
                wrapMode = TextureWrapMode.Clamp, anisoLevel = 1
            };
            try
            {
                if(size==4096)ExcludeBays(staging,suffix=="GoldField");
                tex.SetPixelData(staging.GetRawTextureData<byte>(), 0);
                tex.Apply(true, true);
                return tex;
            }
            catch { Object.Destroy(tex); throw; }
        }

        static void Drop(int id, ref Texture2D tex)
        {
            Shader.SetGlobalTexture(id, Texture2D.blackTexture);
            if (tex) Object.Destroy(tex);
            tex = null;
        }

        void ClearLight()
        {
            Shader.SetGlobalVector(Control, Vector4.zero);
            Drop(Depth, ref depth);
            Drop(Inner, ref inner);
            Drop(Field, ref field);
            loaded = -1;
        }

        bool SetLight(int phase, Vector3 sun)
        {
            if (loaded == phase) return true;
            if ((failed & (1 << phase)) != 0) return false;
            ClearLight();
            string prefix = phase == 0 ? "Day" : "Gold";
            Texture2D staging = null;
            try
            {
                if (!SystemInfo.SupportsTextureFormat(TextureFormat.R8))
                    throw new System.NotSupportedException("R8");
                // Keep one temporary RGBA transport texture, smaller decode last.
                staging = new Texture2D(2, 2, TextureFormat.RGBA32, false, true);
                field = Ground(staging, prefix + "Field", 4096);
                inner = Ground(staging, prefix + "Inner", 3072);
                depth = Table(prefix + "Depth", FilterMode.Bilinear);
                if (depth.width != 3328 || depth.height % 104 != 0)
                    throw new System.IO.InvalidDataException(prefix);
                Vector3 u = new Vector3(-sun.z, 0, sun.x).normalized;
                Shader.SetGlobalVector(BasisU, u);
                Shader.SetGlobalVector(BasisV, Vector3.Cross(sun, u));
                Shader.SetGlobalTexture(Depth, depth);
                Shader.SetGlobalTexture(Inner, inner);
                Shader.SetGlobalTexture(Field, field);
                loaded = phase;
                Debug.Log("[Helios] Shadow field ready "+prefix+" "+depth.width+"x"+depth.height);
                return true;
            }
            catch (System.Exception e)
            {
                ClearLight();
                failed |= 1 << phase;
                Debug.LogWarning("HeliosShadow " + prefix + " using analytic visibility: " + e.Message);
                return false;
            }
            finally { if (staging) Object.Destroy(staging); }
        }

        void EnsureCells()
        {
            if (cells || (failed & 4) != 0) return;
            try
            {
                cells = Table("Cells", FilterMode.Point);
                if (cells.width != 512 || cells.height != 512)
                    throw new System.IO.InvalidDataException("Cells");
                Shader.SetGlobalTexture(Cells, cells);
            }
            catch (System.Exception e)
            {
                Drop(Cells, ref cells);
                failed |= 4;
                Debug.LogWarning("HeliosShadow mirror lookup unavailable: " + e.Message);
            }
        }

        public void Frame(Vector3 sun, int phase, int tier, bool shadows, int flags)
        {
            if (disposed) return;
            sun.Normalize();
            // Keep the two sky-occlusion normals live even without direct shadows.
            Shader.SetGlobalVector(Trial, DriveDSite.Normal(DriveDSite.WashId,flags,DriveDSite.Wash,sun,phase==2));
            Shader.SetGlobalVector(Repair, DriveDSite.Normal(DriveDSite.RepairId,flags,DriveDSite.Repair,sun,phase==2));
            if (!shadows || phase < 0 || phase > 1 || sun.y < .01f)
            {
                Shader.SetGlobalVector(Control, Vector4.zero);
                return;
            }
            Vector3 preset = phase == 0 ? Day : Gold;
            if ((sun - preset).sqrMagnitude < 1e-8f && SetLight(phase, preset))
            {
                Shader.SetGlobalVector(Control, new Vector4(1, 0, 1f / depth.width, 1f / depth.height));
                return;
            }
            EnsureCells();
            Shader.SetGlobalVector(Control, new Vector4(2, cells ? 1 : 0, 0, 0));
        }

        public void Dispose()
        {
            if (disposed) return;
            disposed = true;
            ClearLight();
            Drop(Cells, ref cells);
        }
    }
}
