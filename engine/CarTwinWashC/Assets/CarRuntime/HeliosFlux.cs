using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime {
    // Relative illumination for the cylindrical absorber. The input is the
    // unculled field in metres. These are display weights, never watts or K.
    internal sealed class HeliosFlux {
        const int Sectors = 24 * 6, Rings = 9, Rows = 49, Spread = 20;
        const float AimY = 232f, PivotY = 3.50f, Radius = 9f;
        const float Pitch = 2f * PI / Sectors;
        const float Reference = 25594f / Sectors * .64f;
        static readonly int MapId = Shader.PropertyToID("_HeliosFluxMap");
        readonly Texture2D map;
        readonly Color32[] pixels = new Color32[Sectors * Rows];
        // xyz = first moment of (mirror -> aim), w = projected collection.
        readonly Vector4[] bins = new Vector4[Sectors * Rings];
        readonly float[] lateral = new float[Rings * (Spread + 1)];
        readonly float[] vertical = new float[Rings * Rows];
        readonly float[] towardsGround = new float[Rings];
        readonly float[] beams = new float[Rings * Sectors];
        readonly float[] incidence = new float[Sectors];
        readonly float[] rows = new float[Rows * Sectors];
        readonly int trialBin, repairBin;
        readonly Vector4 trialRay, repairRay;
        Vector3 previousSun;
        int previousPhase = -1;
        int parked=-1;
        bool disposed;

        public HeliosFlux(Vector3[] centres) {
            // Read the shared centres once without copying or modifying them.
            // Bearing zero is -Z, increasing towards +X, as in tower01._panels.
            trialBin = repairBin = -1;
            for (int i = 0; i < centres.Length; ++i) {
                Vector3 p = centres[i];
                float range = Sqrt(p.x * p.x + p.z * p.z);
                if (range < Radius) continue;
                float rise = AimY - (p.y + PivotY);
                float length = Sqrt(range * range + rise * rise);
                int sector = FloorToInt(Atan2(p.x, -p.z) / Pitch + .5f);
                if (sector < 0) sector += Sectors;
                int ring = Clamp((int)(range * .01f) - 1, 0, Rings - 1);
                int bin = ring * Sectors + sector;
                // Grazing arrivals illuminate a wider strip. Longer paths
                // lose contrast in the dusty near-ground air.
                float w = (range / length) / (1f + .00019f * length);
                float k = w / length;
                var ray = new Vector4(-p.x * k, rise * k, -p.z * k, w);
                if (i == DriveDSite.WashId) { trialBin = bin; trialRay = ray; }
                else if (i == DriveDSite.RepairId) { repairBin = bin; repairRay = ray; }
                else bins[bin] += ray;
            }
            for (int j = 0; j < Rings; ++j) Footprint(j, 150f + j * 100f);
            map = new Texture2D(Sectors, Rows, TextureFormat.RGBA32, false, true) {
                name = "Helios | receiver relative irradiance",
                wrapModeU = TextureWrapMode.Repeat, wrapModeV = TextureWrapMode.Clamp,
                anisoLevel = 0, filterMode = FilterMode.Bilinear
            };
        }

        // Project the target axis onto the facing panel. The nearest mirrors'
        // footprints overlap the lower header; keep only the intercepted lobe.
        internal static float PanelCentre(float range) {
            float drop=8.95f*(AimY-PivotY)/Max(25f,range);
            float clipped=Max(0f,drop-5.8f);
            return AimY-Min(drop,5.8f)-2.1f*clipped/(2.1f+clipped);
        }

        // A separable, slant-dependent footprint shared with the illuminated air.
        void Footprint(int j, float range) {
            float rise = AimY - PivotY;
            float length = Sqrt(range * range + rise * rise);
            towardsGround[j] = rise / length;
            float sx = .76f + .0021f * length;
            float sy = 1.93f + .00196f * length + .45f * (length / range - 1f);
            int start = j * (Spread + 1);
            float sum = 0;
            for (int t = 0; t <= Spread; ++t) {
                float a = t * Pitch, x = Radius * a / sx;
                float v = Exp(-.5f * x * x) * Cos(a);
                lateral[start + t] = v;
                sum += t == 0 ? v : v * 2;
            }
            for (int t = 0; t <= Spread; ++t) lateral[start + t] /= sum;
            float centre=PanelCentre(range)-AimY;
            for (int y = 0; y < Rows; ++y) {
                float h = 18f * y / (Rows - 1) - 9f;
                float v = (h - centre) / sy;
                float broad = (h - .37f*centre - 1.22f) / (sy * 1.24f);
                vertical[j * Rows + y] = (.76f * Exp(-.5f * v * v)
                    + .24f * Exp(-.5f * broad * broad)) * (3.65f / sy);
            }
        }

        // For a bisector normal n, dot(n,sun) = sqrt((1+dot(aim,sun))/2).
        // Evaluate on each narrow bin's weighted mean. The two service mirrors remain exact.
        static float Intercept(Vector4 bin, Vector3 sun) {
            float d = bin.x * sun.x + bin.y * sun.y + bin.z * sun.z;
            return Sqrt(Max(0f, .5f * bin.w * (bin.w + d)));
        }

        public void Frame(Vector3 sun, int phase, int tier, int flags) {
            if (disposed) return;
            int excluded = flags & (DriveDSite.West | DriveDSite.East);
            bool night = phase == 2 || sun.y <= 0f;
            if (night) {
                if (previousPhase == 2) return;
                previousPhase = 2;
                System.Array.Clear(pixels, 0, pixels.Length);
            } else {
                sun.Normalize();
                bool changed = previousPhase != phase || (sun - previousSun).sqrMagnitude > .000001f;
                if (!changed && excluded == parked) return;
                if (changed) {
                    previousSun = sun;
                    previousPhase = phase;
                    for (int i = 0; i < bins.Length; ++i) beams[i] = Intercept(bins[i], sun);
                }
                parked = excluded;
                // Reset both totals before adding either ray, even for a shared sector.
                if (trialBin >= 0) beams[trialBin]=Intercept(bins[trialBin],previousSun);
                if (repairBin >= 0) beams[repairBin]=Intercept(bins[repairBin],previousSun);
                if (trialBin >= 0 && (parked & DriveDSite.West)==0) beams[trialBin]+=Intercept(trialRay,previousSun);
                if (repairBin >= 0 && (parked & DriveDSite.East)==0) beams[repairBin]+=Intercept(repairRay,previousSun);
                Resolve(previousSun.y);
            }
            // Tier changes only affect the shader. Camera motion and all
            // ordinary station shots leave the buffer and binding untouched.
            map.SetPixels32(pixels);
            map.Apply(false, false);
            Shader.SetGlobalTexture(MapId, map);
        }

        void Resolve(float sunHeight) {
            System.Array.Clear(rows, 0, rows.Length);
            float gain = SmoothStep(0f, 1f, sunHeight / .22f)
                * (.78f + .22f * Clamp01(sunHeight / .65f)) / Reference;
            for (int x = 0; x < Sectors; ++x) {
                float total = 0, slope = 0;
                for (int j = 0; j < Rings; ++j) {
                    int row = j * Sectors, w = j * (Spread + 1);
                    float power = beams[row + x] * lateral[w];
                    for (int t = 1; t <= Spread; ++t) {
                        int l = x - t, r = x + t;
                        if (l < 0) l += Sectors;
                        if (r >= Sectors) r -= Sectors;
                        power += (beams[row + l] + beams[row + r]) * lateral[w + t];
                    }
                    total += power;
                    slope += power * towardsGround[j];
                    power *= gain;
                    for (int y = 0; y < Rows; ++y)
                        rows[y * Sectors + x] += vertical[j * Rows + y] * power;
                }
                incidence[x] = slope / Max(.00001f, total);
            }
            // R:G is UNorm16 split across two linear bytes. Its decode is
            // linear under bilinear filtering even through a byte carry.
            // B is the mean downward slope. A integrates the visible arc for
            // the glare sprite so the dim side of the tower gets less bloom.
            int mid = (Rows / 2 - 7) * Sectors;
            for (int x = 0; x < Sectors; ++x) {
                float visible = 0;
                for (int k = -30; k <= 30; k += 6)
                    visible += (36 - Abs(k)) * rows[mid + (x + k + Sectors) % Sectors];
                byte glow = (byte)RoundToInt(255f * Clamp01(visible / (216f * 1.55f)));
                byte slope = (byte)RoundToInt(255f * Clamp01(incidence[x]));
                for (int p = x; p < pixels.Length; p += Sectors) {
                    int v = RoundToInt(65535f * Clamp01(.5f * rows[p]));
                    pixels[p] = new Color32((byte)(v >> 8), (byte)(v & 255), slope, glow);
                }
            }
        }

        public void Dispose() {
            if (disposed) return;
            disposed = true;
            if (Shader.GetGlobalTexture(MapId) == map) Shader.SetGlobalTexture(MapId, Texture2D.blackTexture);
            Object.Destroy(map);
        }
    }
}
