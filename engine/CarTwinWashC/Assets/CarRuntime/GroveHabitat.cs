using System.Collections.Generic;
using System.IO;
using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed partial class AutumnForest
    {
        readonly List<Texture2D> details=new List<Texture2D>();
        readonly HashSet<int> corrected=new HashSet<int>();
        readonly List<TreeBase> stands=new List<TreeBase>();
        readonly Color32[] layers=new Color32[N*N], habitat=new Color32[N*N];
        Texture2D layerMap,irradianceMap,habitatMap;
        struct TreeBase { public Vector3 p; public float scale; public int family; }
        static byte Byte(float x)=>(byte)Clamp(RoundToInt(x*255),0,255);
        const float Density=N/320f;
        static float Smooth(float a,float b,float x)
        {
            float t=Clamp01((x-a)/(b-a));
            return t*t*(3-2*t);
        }
        static float Window(float s) => Max(1-Smooth(6,17,Abs(s-40)),1-Smooth(7,19,Abs(s-83)));
        static float RoadOffset(Vector3 p)
        {
            float e=Max(0,Abs(p.z)-TestField.Half);
            return Abs(Sqrt(p.x*p.x+e*e)-TestField.Radius);
        }
        static int CellID(float x,float z)=>Clamp((int)(N*.5f+x*Density),0,N-1)
                                             +N*Clamp((int)(N*.5f+z*Density),0,N-1);
        static Texture2D Decode(BinaryReader input,bool linear)
        {
            var tex=new Texture2D(2,2,TextureFormat.RGBA32,true,linear) {
                filterMode=FilterMode.Trilinear,wrapMode=TextureWrapMode.Repeat,anisoLevel=4
            };
            if(!tex.LoadImage(input.ReadBytes(Size(input,24<<20)),linear))
                throw new InvalidDataException("Invalid grove texture");
            return tex;
        }

        // Work per tile before dropping the CPU copy. Re-map only coverage,
        // leaving colour and the separate optical thickness channel intact.
        static void PreserveCoverage(Texture2D t)
        {
            if(t.format!=TextureFormat.RGBA32 || t.mipmapCount<2) return;
            const int cutoff=97;
            var bins=new int[256];
            var source=t.GetPixels32(0);
            int cols=8, rows=t.width==t.height?8:4;
            for(int y=0;y<rows;y++) for(int x=0;x<cols;x++)
            {
                int sw=t.width/cols, sh=t.height/rows, solid=0;
                for(int j=y*sh;j<(y+1)*sh;j++) for(int i=x*sw;i<(x+1)*sw;i++)
                    if(source[j*t.width+i].a>=cutoff) solid++;
                if(solid==0) continue;
                float fraction=solid/(float)(sw*sh);
                for(int level=1;level<t.mipmapCount;level++)
                {
                    int w=sw>>level,h=sh>>level,stride=t.width>>level;
                    if(w<4 || h<4) break;
                    var px=t.GetPixelData<Color32>(level);
                    System.Array.Clear(bins,0,256);
                    for(int j=y*h;j<(y+1)*h;j++) for(int i=x*w;i<(x+1)*w;i++) bins[px[j*stride+i].a]++;
                    int target=RoundToInt(fraction*w*h),k=255;
                    for(;k>1 && target>bins[k];--k) target-=bins[k];
                    float factor=Clamp((float)cutoff/k,.77f,1.75f);
                    for(int j=y*h;j<(y+1)*h;j++) for(int i=x*w;i<(x+1)*w;i++)
                    {
                        int id=j*stride+i;
                        Color32 rgba=px[id];
                        rgba.a=(byte)Min(255,RoundToInt(rgba.a*factor));
                        px[id]=rgba;
                    }
                }
            }
        }
        static void StampSamples(Species species,Vector3[] xyz)
        {
            // Both intersecting sprays share a centre. One aggregate per three
            // shoots keeps startup bounded; positions still follow the actual crown.
            var samples=new Vector3[xyz.Length/24];
            for(int i=0;i<samples.Length;i++)
            {
                int k=i*24;
                samples[i]=(xyz[k]+xyz[k+1]+xyz[k+2]+xyz[k+3])*.25f;
            }
            species.shoots=samples;
        }

        static byte Cover(byte a,int opacity)=>(byte)(a+((255-a)*opacity>>8));
        void RecordTree(string name,Species s,Matrix4x4 m,Vector3 p,float scale)
        {
            int family=name=="copper"?2:name=="silver" || name=="twins"?1:0;
            stands.Add(new TreeBase {p=p,scale=scale,family=family});
            float gx=p.x*Density+(N-1)*.5f,gz=p.z*Density+(N-1)*.5f;
            for(int z=Max(0,(int)gz-5);z<=Min(N-1,(int)gz+5);z++)
            for(int x=Max(0,(int)gx-5);x<=Min(N-1,(int)gx+5);x++)
            {
                float r2=((x-gx)*(x-gx)+(z-gz)*(z-gz))/(scale*scale);
                int id=z*N+x;
                habitat[id].r=(byte)Max(habitat[id].r,Byte(1/(1+.65f*r2)));
            }
            if(s.shoots==null) return;
            int alpha=Clamp(RoundToInt(37*scale*scale),20,62);
            foreach(Vector3 v in s.shoots)
            {
                Vector3 q=m.MultiplyPoint3x4(v);
                int id=CellID(q.x,q.z);
                if(q.y<5) layers[id].r=Cover(layers[id].r,alpha);
                else if(q.y<9) layers[id].g=Cover(layers[id].g,alpha);
                else if(q.y<13) layers[id].b=Cover(layers[id].b,alpha);
                else layers[id].a=Cover(layers[id].a,alpha);
            }
        }
        static Texture2D FieldMap(string name,Color32[] pixels)
        {
            var map=new Texture2D(N,N,TextureFormat.RGBA32,true,true)
                {name=name,wrapMode=TextureWrapMode.Clamp,filterMode=FilterMode.Trilinear};
            map.SetPixels32(pixels);
            map.Apply(true,true);
            Shader.SetGlobalTexture(name,map);
            return map;
        }
        static float Block(Color32 c)
        {
            const float f=1/255f;
            return 1-(1-c.r*f)*(1-c.g*f)*(1-c.b*f)*(1-c.a*f);
        }

        // Stratified sky visibility and low-frequency colour bleed are stored
        // separately from directional sun visibility. No direct light is baked.
        void BakeHabitat()
        {
            var irradiance=new Color32[N*N];
            var cover=new float[N*N];
            for(int i=0;i<cover.Length;i++)
                cover[i]=.77f*Block(layers[i])+.23f*(crowns[i].a/255f);
            int[] offsets={0,2,-2,2*N,-2*N,5*N+5,-5*N+5,5*N-5,-5*N-5,11,-11,N*11,-N*11};
            for(int j=0;j<N;j++) for(int i=0;i<N;i++)
            {
                int id=j*N+i;
                float x=(i+.5f-N*.5f)/Density, z=(j+.5f-N*.5f)/Density;
                float dens=0;
                if(i>=12 && i<N-12 && j>=12 && j<N-12)
                    foreach(int k in offsets) dens+=cover[id+k];
                dens/=offsets.Length;
                float root=habitat[id].r/255f;
                float moisture=.19f+.71f*PerlinNoise(x*.073f+110,z*.073f+71)
                               +.32f*dens-.17f*Clamp01(AutumnLand.Height(x,z)/2);
                float mottled=PerlinNoise(19+x*.24f,190+z*.24f);
                float litter=Clamp01(.08f+dens*.83f+root*.38f+(mottled-.44f)*.97f);
                float meadow=Clamp01(1-dens*1.04f+.68f*(PerlinNoise(130+x*.11f,z*.11f+162)-.52f)-.48f*root);
                habitat[id]=new Color32(Byte(root),Byte(moisture),Byte(litter),Byte(meadow));
                float sky=Clamp(1-dens*.87f-root*.28f,.2f,1);
                float amber=(.035f+.18f*litter+.44f*dens)*(.7f+sky*.3f);
                irradiance[id]=new Color32(Byte(amber),Byte(amber*(.51f+meadow*.26f)),Byte(.148f*amber),Byte(sky));
            }
            habitatMap=FieldMap("_GroveHabitat",habitat);
            layerMap=FieldMap("_GroveLayers",layers);
            irradianceMap=FieldMap("_GroveIrradiance",irradiance);
            skySH=BakeSkySH();
            Shader.SetGlobalTexture(skySH.name,skySH);
            Debug.Log("[Grove2] 65536 sky probes, four heights, 24 directions");
        }

        void DisposeGrove()
        {
            foreach(var tex in details) if(tex) Object.Destroy(tex);
            Shader.SetGlobalFloat("_SunAtlasValid",0);
            foreach(var tex in new[]{layerMap,habitatMap,irradianceMap,skySH,lightAtlas}) if(tex)
            {
                Shader.SetGlobalTexture(tex.name,null);
                Object.Destroy(tex);
            }
        }
    }
}
