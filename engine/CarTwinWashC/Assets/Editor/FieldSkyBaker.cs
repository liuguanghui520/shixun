using System;
using System.Threading.Tasks;
using UnityEditor;
using UnityEngine;
using static UnityEngine.Mathf;

// All work happens in the editor. The glass, paint and background sample the
// same pair of mipmapped RGBAHalf linear HDR textures. The sky pass adds the sharp solar disc.
public static class FieldSkyBaker
{
    const string Revision = "Mesa-3-HDR";
    const int Columns = 3072, Rows = 112, Steps = 72;
    const float RowScale = 600f;
    static readonly Vector3 Sun = new Vector3(.578856f, .173648f, -.796726f);
    static readonly ParallelOptions Workers = new ParallelOptions { MaxDegreeOfParallelism = 4 };

    public static void Bake() => Build(false);

    [MenuItem("Car/Rebuild field skies")]
    public static void Rebuild() => Build(true);

    static void Build(bool force)
    {
        if (!AssetDatabase.IsValidFolder("Assets/Resources"))
            AssetDatabase.CreateFolder("Assets", "Resources");
        Horizon horizon = null;
        for (int index = 0; index < 2; ++index)
        {
            bool night = index != 0;
            int size = night ? 256 : 512;
            string id = night ? "FieldNight" : "FieldDay";
            string path = "Assets/Resources/" + id + ".cubemap";
            string label = id + "-" + Revision;
            var existing = AssetDatabase.LoadAssetAtPath<Cubemap>(path);
            if (!force && existing && existing.name == label && existing.width == size &&
                existing.format == TextureFormat.RGBAHalf && existing.mipmapCount > 1) continue;
            if (horizon == null) horizon = new Horizon();
            var cube = new Cubemap(size, TextureFormat.RGBAHalf, true) {
                name = label, wrapMode = TextureWrapMode.Clamp, filterMode = FilterMode.Trilinear
            };
            var pixels = new Color[size * size];
            for (int face = 0; face < 6; ++face)
            {
                int side = face;
                // Only managed arithmetic on workers. Keep Unity object access on the editor thread.
                Parallel.For(0, size, Workers, y => {
                    float v = (y + .5f) * (2f / size) - 1;
                    for (int x = 0; x < size; ++x)
                    {
                        float u = (x + .5f) * (2f / size) - 1;
                        var ray = Direction(side, u, v);
                        pixels[y * size + x] = Shade(ray / Sqrt(ray.sqrMagnitude), night, horizon);
                    }
                });
                cube.SetPixels(pixels, (CubemapFace)face, 0);
            }
            // The serialized .cubemap must still have its CPU pixels at save time.
            cube.Apply(true, false);
            if (existing)
            {
                EditorUtility.CopySerialized(cube, existing);
                existing.name = label;
                EditorUtility.SetDirty(existing);
                UnityEngine.Object.DestroyImmediate(cube);
            }
            else AssetDatabase.CreateAsset(cube, path);
            Debug.Log("[Car] Baked " + label + " at " + size + " px/face");
        }
        AssetDatabase.SaveAssets();
    }

    static Vector3 Direction(int face, float u, float v)
    {
        switch (face)
        {
            case 0: return new Vector3(1,-v,-u);
            case 1: return new Vector3(-1,-v,u);
            case 2: return new Vector3(u,1,v);
            case 3: return new Vector3(u,-1,-v);
            case 4: return new Vector3(u,-v,1);
            default: return new Vector3(-u,-v,-1);
        }
    }

    // Palette and mixing in sRGB byte units, then converted to linear HDR with
    // solar Mie halo and sunlit cloud silver-lining radiance above 1.0.
    static Vector3 RGB(float r, float g, float b) => new Vector3(r, g, b);
    static float ToLinear(float srgb)
    {
        float v = Max(0f, srgb);
        return v <= 0.04045f ? v * (1f / 12.92f) : Pow((v + 0.055f) * (1f / 1.055f), 2.4f);
    }
    static float Smooth(float t) { t = Clamp01(t); return t * t * (3 - 2 * t); }
    static float Hash(int x, int y)
    {
        unchecked
        {
            uint h = (uint)x * 0x9e3779b9u + (uint)y * 0x85ebca6bu;
            h = (h ^ (h >> 16)) * 0x7feb352du;
            h = (h ^ (h >> 15)) * 0x846ca68bu;
            return (h ^ (h >> 16)) * (1f / 4294967296f);
        }
    }

    static float Noise(float x, float y)
    {
        int i = (int)Math.Floor(x), j = (int)Math.Floor(y);
        float a = Smooth(x - i), b = Smooth(y - j);
        float p = Hash(i,j), q = Hash(i,j + 1);
        return (p + (Hash(i + 1,j) - p) * a) * (1 - b) +
               (q + (Hash(i + 1,j + 1) - q) * a) * b;
    }

    static float Fractal(float x, float y)
    {
        float f = 0, amplitude = .5f;
        for (int i = 0; i < 5; ++i)
        {
            f += amplitude * Noise(x,y);
            float u = x;
            x = 1.63f * u + 1.23f * y + 9.42f;
            y = 1.63f * y - 1.23f * u + 4.78f;
            amplitude *= .51f;
        }
        return f;
    }

    // A polar height field, rasterized near to far along each bearing. At each
    // elevation keep the first ridge hit, its sun-facing slope and air depth.
    // The same terrain silhouettes and normals then work for day and night.
    sealed class Horizon
    {
        readonly Vector3[] samples = new Vector3[Columns * Rows];
        public Horizon()
        {
            float[] levels = new float[Columns * Steps];
            int[] visible = new int[Columns];
            for (int layer = 0; layer < 3; ++layer)
            {
                int band = layer;
                Parallel.For(0, Columns, Workers, col => {
                    float angle = 2 * PI * col / Columns;
                    float x = Sin(angle), z = Cos(angle);
                    float offset = 23.7f * band + 15.8f;
                    float crest = .5f + .24f * (Noise(x * 3, z * 3 + offset) - .5f);
                    float peak = .039f + band * .054f;
                    for (int j = 0; j < Steps; ++j)
                    {
                        float t = j / (Steps - 1f);
                        float r = (1 + .62f * t) * (4.1f + band * .51f);
                        float a = x * r + offset, b = z * r - offset;
                        float mass = Fractal(a,b);
                        float strata = 1 - Abs(2 * Fractal(a * 2.8f + mass, b * 2.8f) - 1);
                        float profile = Max(0, 1 - Abs(t - crest) * 1.96f);
                        levels[col * Steps + j] = peak * profile *
                            (.034f + 1.01f * mass + .145f * strata * strata);
                    }
                });
                Parallel.For(0, Columns, Workers, col => {
                    int k = col * Steps;
                    int left = ((col + Columns - 1) % Columns) * Steps;
                    int right = ((col + 1) % Columns) * Steps;
                    int row = visible[col];
                    float angle = 2 * PI * col / Columns;
                    float radial = Sun.x * Sin(angle) + Sun.z * Cos(angle);
                    float tangent = Sun.x * Cos(angle) - Sun.z * Sin(angle);
                    for (int j = 1; j < Steps - 1; ++j)
                    {
                        float height = levels[k + j];
                        if (height * RowScale < row) continue;
                        float radius = 1 + .62f * j / (Steps - 1);
                        float dr = height + radius * (levels[k+j+1] - levels[k+j-1]) * (Steps - 1) / 1.24f;
                        float dx = (levels[right+j] - levels[left+j]) * Columns / (4 * PI);
                        float diffuse = Clamp01((Sun.y - dx * tangent - dr * radial) / Sqrt(1 + dr * dr + dx * dx));
                        float rough = .84f + .16f * Hash(col / 2, j);
                        var sample = new Vector3((.11f + .18f * dx / Sqrt(1 + dx * dx) + .64f * diffuse) * rough,
                                                 band + .3f * j / Steps, 1);
                        while (row < Rows && row <= height * RowScale)
                            samples[col * Rows + row++] = sample;
                    }
                    visible[col] = row;
                });
            }
        }

        public Vector3 Sample(Vector3 d)
        {
            float x = Atan2(d.x,d.z) * (Columns / (2 * PI)) + Columns;
            int i = (int)x, a = (i % Columns) * Rows, b = ((i + 1) % Columns) * Rows;
            float y = Max(0,d.y * RowScale);
            int j = (int)y;
            return Vector3.Lerp(Vector3.Lerp(samples[a+j],samples[b+j],x-i),
                                Vector3.Lerp(samples[a+j+1],samples[b+j+1],x-i),y-j);
        }
    }

    static Color Shade(Vector3 d, bool night, Horizon horizon)
    {
        float h = d.y;
        float scatter = Max(0, Vector3.Dot(d, Sun));
        float glow = scatter * scatter;
        glow *= glow;
        float nearSun = glow * glow * glow;
        var haze = night ? Vector3.Lerp(RGB(98,126,161), RGB(139,159,187),glow)
                         : Vector3.Lerp(RGB(204,218,227), RGB(255,218,172),glow);
        var zenith = night ? RGB(12,25,55) : RGB(51,112,168);
        var sky = Vector3.Lerp(haze, zenith, 1 - Exp(-Max(0,h) * (night ? 6.4f : 3.4f)));
        sky = Vector3.Lerp(sky, night ? RGB(172,198,232) : RGB(255,236,198), nearSun * (.28f + .46f * nearSun));

        Vector3 cloudBoost = Vector3.zero;
        if (h > .045f)
        {
            // Two wind-sheared cloud scales on a high horizontal plane.
            float scale = 1.55f / (h + .065f);
            float x = (d.x + .42f * d.z) * scale;
            float z = (d.z - .42f * d.x) * scale;
            float fold = Noise(x * .66f, z * .72f) - .5f;
            float mass = Fractal(x * .66f + 1.7f, z * 1.8f + fold * 2);
            float strands = Fractal(x * 1.55f, z * 5.6f + fold * 4 + mass);
            float density = Smooth((.71f * mass + .29f * strands - .49f) * 3.9f);
            float cloud = density * Smooth((h - .045f) * 7) * (.80f - .35f * h);
            var lit = night ? RGB(131,154,187) : Vector3.Lerp(RGB(246,250,255),RGB(255,226,186),glow);
            var shade = night ? RGB(52,66,97) : RGB(155,172,191);
            sky = Vector3.Lerp(sky, Vector3.Lerp(lit,shade,density * .46f), cloud);
            if (!night)
            {
                float silverEdge = cloud * (1f - density * .55f) * (.25f + .75f * glow);
                cloudBoost = Vector3.Lerp(new Vector3(.55f,.62f,.72f), new Vector3(.88f,.68f,.42f), glow) * (silverEdge * 1.15f);
            }
            if (night)
            {
                // Stereographic projection avoids pole pinching and face seams.
                float s = 284 / (1 + h);
                float u = d.x * s, v = d.z * s;
                int a = (int)Math.Floor(u), b = (int)Math.Floor(v);
                float star = Hash(a,b);
                if (star > .993f)
                {
                    float distance = (u-a-.5f)*(u-a-.5f) + (v-b-.5f)*(v-b-.5f);
                    sky += RGB(148,166,183) * (Smooth((star-.993f)*150) * Exp(-distance * 14) *
                           Smooth((h-.11f)*4) * (1-cloud));
                }
            }
        }

        float airMask = 1f;
        if (h < (Rows - 1.01f) / RowScale)
        {
            var sample = horizon.Sample(d);
            if (sample.z > .0001f)
            {
                float depth = sample.y / sample.z;
                float light = Smooth(.21f + sample.x / sample.z);
                var dark = night ? RGB(19,30,48) : RGB(67,78,99);
                var bright = night ? RGB(58,80,104) : RGB(174,131,99);
                float mist = .13f + .198f * depth + .36f * Exp(-Max(h,0) * 43) + .14f * glow;
                sky = Vector3.Lerp(sky, Vector3.Lerp(Vector3.Lerp(dark,bright,light),haze,mist), sample.z);
                airMask *= 1f - Clamp01(sample.z);
            }
            var earth = night ? RGB(56,72,88) : RGB(189,162,132);
            var apron = night ? RGB(31,42,58) : RGB(119,127,135);
            float groundMask = Smooth((.002f - h) * 115);
            sky = Vector3.Lerp(sky, Vector3.Lerp(earth,apron,Smooth(-h * 3.7f)), groundMask);
            airMask *= 1f - groundMask;
        }
        Vector3 lin = new Vector3(
            ToLinear(Clamp01(sky.x * (1f / 255f))),
            ToLinear(Clamp01(sky.y * (1f / 255f))),
            ToLinear(Clamp01(sky.z * (1f / 255f))));
        if (!night && cloudBoost.sqrMagnitude > 0f)
        {
            float maxBase = Max(lin.x, Max(lin.y, lin.z));
            float headroom = Max(0f, 1.75f - maxBase);
            float peakBoost = Max(cloudBoost.x, Max(cloudBoost.y, cloudBoost.z));
            float scale = peakBoost > headroom ? headroom / peakBoost : 1f;
            lin += cloudBoost * (scale * airMask);
        }
        lin += (night ? new Vector3(.56f,.72f,1f) * .65f : new Vector3(1f,.78f,.50f) * 2.4f) * (nearSun * airMask);
        return new Color(Max(0f, lin.x), Max(0f, lin.y), Max(0f, lin.z), 1f);
    }
}
