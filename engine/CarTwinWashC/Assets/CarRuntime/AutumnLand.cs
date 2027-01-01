using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // Coordinates and elevations in metres. The crown of the road stays on the
    // original driving plane, including the transitions between straights and arcs.
    internal sealed class AutumnLand
    {
        public readonly Material Road;
        readonly Material sky, rock;
        readonly Mesh ground, horizon, dome;
        readonly Texture2D minerals;
        readonly GroveSoil soil;

        public AutumnLand(Transform parent, Texture2D grain, Texture2D contact)
        {
            Material Surface(string name)
            {
                var material = new Material(Resources.Load<Material>(name));
                material.SetTexture("_NoiseTex", grain);
                return material;
            }

            Road = Surface("AutumnRoad");
            soil = new GroveSoil(Road);
            minerals = MineralBed();
            Road.SetTexture("_RoadStone", minerals);
            Road.SetTexture("_Contact", contact);
            Road.SetVector("_Course", new Vector4(TestField.Radius, TestField.Half, 0, 0));
            sky = Surface("AutumnSky");
            rock = Surface("AutumnMountain");

            // Dense spacing through the shoulders and ditches; let the grid
            // expand progressively at the foothills, without T-junctions.
            var field = new Geometry();
            field.Grid(Road, 180, 330, (u,v) => {
                float x = Axis(180*u-90, 66);
                float z = Axis(330*v-165, 141);
                return new Vector3(x, Bed.Sample[RoundToInt(330*v)*181+RoundToInt(180*u)], z);
            }, Vector3.up);
            var bed = field.Bake("Asphalt, drainage swales and meadow", parent);
            bed.GetComponent<MeshRenderer>().receiveShadows = true;
            ground = bed.GetComponent<MeshFilter>().sharedMesh;

            // A connected 3D watershed around the valley. At any bearing all
            // three ridges have both a windward and a leeward slope.
            var range = new Geometry();
            range.Grid(rock, 540, 116, Mountain, Vector3.up, true);
            horizon = range.Bake("Acer valley | folded ridgelines", parent).GetComponent<MeshFilter>().sharedMesh;
            var air = new Geometry();
            air.Box(sky, Vector3.zero, Vector3.one*1100);
            dome = air.Bake("Amber sky", parent).GetComponent<MeshFilter>().sharedMesh;
        }

        // One repeatable, linear mip chain. R = mineral tone, GB = downhill
        // slopes in texture space, A = exposed stone. No Unity random state.
        static Texture2D MineralBed()
        {
            const int n = 512, mask = n-1;
            var pixels = new Color32[n*n];
            var height = new float[n*n];
            uint seed = 0xa91b734du;
            float Next()
            {
                seed ^= seed << 13;
                seed ^= seed >> 17;
                seed ^= seed << 5;
                return (seed >> 8) * (1f/16777216f);
            }

            // Compacted fines between angular chips. Wrap the splats and the
            // central differences across both seams before generating mips.
            for (int i=0; i<pixels.Length; ++i)
            {
                float sand = Next();
                pixels[i] = new Color32((byte)(79+42*sand),128,128,0);
                height[i] = .11f*sand;
            }
            for (int j=0; j<14600; ++j)
            {
                float x=Next()*n, z=Next()*n, size=Next();
                float a=.96f+3.12f*size*size, b=a*(.46f+.51f*Next());
                float angle=Next()*Geometry.Tau;
                float c=Cos(angle), s=Sin(angle);
                float tilt=(Next()-.5f)*.48f, skew=.08f+.55f*Next();
                float crest=.44f+.51f*Next(), tone=85f+143f*Next();
                int r=(int)a+1;
                for (int y=(int)z-r; y<=(int)z+r; ++y)
                for (int k=(int)x-r; k<=(int)x+r; ++k)
                {
                    float u=((k-x)*c+(y-z)*s)/a;
                    float v=((y-z)*c-(k-x)*s)/b;
                    float q=u*u+v*v+skew*Abs(u*v);
                    if (q>=1f) continue;
                    int idx=(y&mask)*n+(k&mask);
                    float edge=Min(1f,2.24f*(1f-q));
                    float level=edge*crest*(1f-.29f*q+tilt*u);
                    if (level<=height[idx]) continue;
                    height[idx]=level;
                    pixels[idx].r=(byte)Lerp(pixels[idx].r,tone,edge*.90f);
                    pixels[idx].a=(byte)(255f*edge);
                }
            }
            for (int y=0; y<n; ++y)
            for (int x=0; x<n; ++x)
            {
                int i=y*n+x;
                float dx=height[y*n+((x-1)&mask)]-height[y*n+((x+1)&mask)];
                float dz=height[((y-1)&mask)*n+x]-height[((y+1)&mask)*n+x];
                pixels[i].g=(byte)(128f+124f*dx);
                pixels[i].b=(byte)(128f+124f*dz);
            }
            var texture = new Texture2D(n,n,TextureFormat.RGBA32,true,true) {
                name="Autumn | mineral relief", wrapMode=TextureWrapMode.Repeat,
                filterMode=FilterMode.Trilinear, anisoLevel=4
            };
            texture.SetPixels32(pixels);
            texture.Apply(true,true);
            return texture;
        }

        static float Axis(float i, float limit)
        {
            float outward = Max(0, Abs(i)-limit);
            return i*.8f + Sign(i)*.196f*outward*outward;
        }

        static float Ease(float low, float high, float x)
        {
            float t = Clamp01((x-low)/(high-low));
            return t*t*(3-2*t);
        }

        // Keep the original 181 x 331 grid, including the stretched outer cells.
        // Both planting and moving leaves query the very triangles Geometry.Grid
        // emits (diagonal from x1,z0 to x0,z1). Heights are cached once per domain.
        static class Bed
        {
            public static readonly float[] X = Cuts(180,66), Z = Cuts(330,141);
            public static readonly float[] Sample = Surface();

            static float[] Cuts(int n, int limit)
            {
                var p=new float[n+1];
                for(int i=0;i<=n;i++) p[i]=Axis(n*((float)i/n)-n*.5f,limit);
                return p;
            }

            static float[] Surface()
            {
                var y=new float[X.Length*Z.Length];
                for(int j=0;j<Z.Length;j++)
                    for(int i=0;i<X.Length;i++) y[j*X.Length+i]=Relief(X[i],Z[j]);
                return y;
            }

            public static int Cell(float[] a, int limit, float value, out float u)
            {
                int k;
                if (Abs(value)<limit*.8f)
                    k=FloorToInt(value*1.25f)+(a.Length>>1);
                else
                {
                    k=System.Array.BinarySearch(a,value);
                    if(k<0) k=(~k)-1;
                    k=Clamp(k,0,a.Length-2);
                }
                // Recover the neighbouring cell at a rounded grid boundary.
                if (value<a[k] && k>0) --k;
                else if (value>a[k+1] && k<a.Length-2) ++k;
                u=Clamp01((value-a[k])/(a[k+1]-a[k]));
                return k;
            }
        }

        public static float Height(float x, float z)
        {
            int i=Bed.Cell(Bed.X,66,x,out float u);
            int j=Bed.Cell(Bed.Z,141,z,out float v);
            int k=i+181*j;
            var y=Bed.Sample;
            if (u+v<=1f)
                return y[k]+u*(y[k+1]-y[k])+v*(y[k+181]-y[k]);
            return y[k+182]+(1-u)*(y[k+181]-y[k+182])+(1-v)*(y[k+1]-y[k+182]);
        }

        static float Relief(float x, float z)
        {
            float end=Max(0,Abs(z)-TestField.Half);
            float lane=Sqrt(x*x+end*end)-TestField.Radius;
            float d=Abs(lane);
            if(d<=4.16f) return 0;
            float ditch = -.045f*Ease(4.16f,5.25f,d)
                          -(.16f+.038f*Sin(.23f*z+.15f*x))*Ease(5.1f,6.1f,d);
            // Preserve all triangles touching the asphalt, including diagonals.
            if(d<=5.30f) return ditch;

            float drift=PerlinNoise(18.4f+x*.058f,49.3f+z*.063f)-.5f;
            float warp=PerlinNoise(72.7f-x*.029f,23.1f+z*.035f)-.5f;
            float bench=PerlinNoise(43.8f+.128f*x+.63f*warp,87.4f+.119f*z+.7f*drift)-.5f;
            float fine=PerlinNoise(130.1f+.35f*x,112.3f+.32f*z)-.5f;
            float broad=PerlinNoise(11.3f+.026f*x,32.6f+.026f*z);
            float hills=PerlinNoise(62.4f+.0105f*x,41.6f+.0105f*z);

            // Wavering thalweg and an intermittent gravel berm. The fine layer
            // is measured in centimetres, small enough to support root plates.
            float cross=d-.83f*drift-.48f*warp;
            float channel=-.068f-(.159f+.125f*warp)*Peak((cross-6.05f)/1.39f)
                          +.047f*bench+.035f*fine;
            float swale=Lerp(ditch,channel,Ease(5.30f,6.12f,d));
            float hummock=.112f*bench+.055f*fine+.28f*drift;
            float lip=.12f*Peak((cross-7.93f-.56f*bench)/1.64f)*(.72f+warp);
            float bank=Ease(7,17,cross+2.2f*warp);
            float deep=Ease(13,37,cross+3.7f*drift);
            float rise=bank*((.52f+2.26f*broad)*(.41f+.66f*hills)-.41f);
            rise+=deep*(.43f+2.61f*hills+.54f*broad);
            rise+=bank*(.57f*warp+.34f*bench);

            // Two shallow east-facing windows at chainages 70 and 108 m.
            // Keep a wooded spur between the windows and close the far end.
            float east=Ease(41,49,x)*(1-Ease(45,75,Abs(z)));
            float window=Max(1-Ease(7,17,Abs(z-16)),1-Ease(10,20,Abs(z+22)));
            float shelf=Peak((z+2+6*drift)/12)*Peak((d-17)/12);
            rise=Lerp(rise,.27f*rise+.55f*shelf-.59f*deep-.26f*window*bank,east);
            rise-=east*window*(.21f*bank+.75f*deep);

            // A pair of eroded terraces across the old forest bend. Vary both
            // the crest and the saddle so there is no concentric contour band.
            float old=(1-Ease(-15,16,x))*(1-Ease(-66,-46,z));
            float spur=cross+4.9f*warp+1.8f*drift+.053f*(x+z);
            float outer=lane>0?1f:.58f;
            rise+=old*outer*((.61f+.62f*broad)*Peak((spur-10.4f)/4.37f)
                           +1.37f*Peak((spur-23.3f)/7.1f)-.38f*Peak((spur-16.2f)/3.8f));
            rise+=Ease(7,18,d)*(.33f+.58f*old)*Max(0,Abs(bench)-.13f);
            float y=hummock+lip+rise-15*Ease(126,170,Sqrt(x*x+z*z));
            return Lerp(swale,y,Ease(6.03f,8.46f,cross));
        }

        static float Peak(float x)
        {
            float a = Max(0,1-x*x);
            return a*a;
        }

        static Vector3 Mountain(float u,float v)
        {
            float a = u*Geometry.Tau;
            float r = 108+355*v+152*v*v;
            float x = r*Sin(a), z = r*Cos(a);
            float n = PerlinNoise(14+x*.007f, 59+z*.007f);
            float broad = PerlinNoise(17+x*.0145f, 73+z*.0145f);
            float facet = Abs(PerlinNoise(29+x*.032f, 34+z*.032f)-.51f);
            float grit = PerlinNoise(64+x*.078f, 62+z*.078f)-.5f;
            float mass = 1.3f*n+.78f*broad-.68f*facet+.27f*grit;
            float saddle = 27*Sin(3*a+.75f)+9*Cos(5*a-.3f);
            float near = Peak((r-212-saddle*.68f)/75);
            float mid = Peak((r-332+saddle)/109);
            float far = Peak((r-491-1.4f*saddle)/142);
            float east = Ease(.28f,.92f,Sin(a));
            float h = 4+13*n + 6*broad - 6*facet + 2*grit;
            h += near*(1-.57f*east)*(8+20*mass);
            // A lower saddle along the return straight keeps a band of sky
            // above the backlit trees and separates the distant ridges.
            float pass=.5f+.5f*Cos(2*a-.48f);
            h += mid*(22+38*mass)*(1-.36f*pass);
            h += far*(52+78*mass)*(1-.48f*pass);
            return new Vector3(x,Lerp(-6,h,Ease(111,179,r)),z);
        }

        public void Dispose()
        {
            Object.Destroy(ground);
            Object.Destroy(horizon);
            Object.Destroy(dome);
            Object.Destroy(Road);
            Object.Destroy(minerals);
            soil.Dispose();
            Object.Destroy(sky);
            Object.Destroy(rock);
        }
    }
}
