// Stand-alone arithmetic harness for cinema_optics.py. Compile the actual
// SolsticeVolume.cs and HeliosFlux.cs, substituting data sinks for Unity calls.
// No engine, graphics context, project assemblies or binary assets are written.
using System;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Collections.Generic;
using System.Text.Json;
using CarTwin.Runtime;
using UnityEngine;
using static System.MathF;

namespace UnityEngine.Rendering {public enum ShadowCastingMode{Off} public enum LightProbeUsage{Off}}
namespace UnityEngine {
    public static class Mathf {
        public const float PI=MathF.PI;
        public static float Sqrt(float a)=>MathF.Sqrt(a);
        public static float Atan2(float x,float y)=>MathF.Atan2(x,y);
        public static float Cos(float a)=>MathF.Cos(a);
        public static float Exp(float a)=>MathF.Exp(a);
        public static float Max(float a,float b)=>MathF.Max(a,b);
        public static int Max(int a,int b)=>Math.Max(a,b);
        public static int Min(int a,int b)=>Math.Min(a,b);
        public static float Min(float a,float b)=>MathF.Min(a,b);
        public static int Clamp(int a,int l,int h)=>Math.Clamp(a,l,h);
        public static float Clamp01(float a)=>Math.Clamp(a,0,1);
        public static int Abs(int a)=>Math.Abs(a);
        public static int RoundToInt(float a)=>(int)MathF.Round(a);
        public static int FloorToInt(float a)=>(int)MathF.Floor(a);
        public static float SmoothStep(float l,float h,float a){a=Clamp01(a);return l+(h-l)*a*a*(3-2*a);}
        public static float InverseLerp(float l,float h,float a)=>Clamp01((a-l)/(h-l));
        public static float MoveTowards(float a,float b,float k)=>a+Math.Clamp(b-a,-k,k);
    }
    public struct Vector3 {
        public float x,y,z;
        public Vector3(float x,float y,float z){this.x=x;this.y=y;this.z=z;}
        public static Vector3 up=>new Vector3(0,1,0);
        public static Vector3 operator +(Vector3 a,Vector3 b)=>new Vector3(a.x+b.x,a.y+b.y,a.z+b.z);
        public static Vector3 operator -(Vector3 a,Vector3 b)=>new Vector3(a.x-b.x,a.y-b.y,a.z-b.z);
        public static Vector3 operator *(Vector3 a,float b)=>new Vector3(a.x*b,a.y*b,a.z*b);
        public static Vector3 operator /(Vector3 a,float b)=>new Vector3(a.x/b,a.y/b,a.z/b);
        public static float Dot(Vector3 a,Vector3 b)=>a.x*b.x+a.y*b.y+a.z*b.z;
        public static Vector3 Cross(Vector3 a,Vector3 b)=>new Vector3(a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x);
        public float sqrMagnitude=>Dot(this,this);
        public float magnitude=>MathF.Sqrt(sqrMagnitude);
        public Vector3 normalized=>this/magnitude;
        public void Normalize(){this=normalized;}
    }
    public struct Vector4 {
        public float x,y,z,w;
        public Vector4(float x,float y,float z,float w){this.x=x;this.y=y;this.z=z;this.w=w;}
        public static Vector4 operator +(Vector4 a,Vector4 b)=>new Vector4(a.x+b.x,a.y+b.y,a.z+b.z,a.w+b.w);
    }
    public class Object{public static void Destroy(object instance){}}
    public class Time{public static float unscaledDeltaTime=1f/60f;}
    public class Material {public Material(Material parent){}}
    public class MaterialPropertyBlock {
        public float weight;
        public void SetFloat(string key,float value){if(key=="_Partition") weight=value;}
    }
    public class Camera {
        public Camera transform=>this;
        public Vector3 position,forward=new Vector3(0,0,1);
        public static bool operator !(Camera camera)=>camera==null;
    }
    public class Resources {public static T Load<T>(string id)=>default;}
    public struct Matrix4x4 {public static Matrix4x4 identity=>default;}
    public static class Graphics {
        public static float total;
        public static int draws;
        public static void DrawMesh(Mesh m, Matrix4x4 t, Material mat,int layer, Camera c, int sub,
            MaterialPropertyBlock props,params object[] tail){
            if(layer!=25||c!=null)throw new Exception("Layer/camera contract");
            total+=props.weight;draws++;
        }
    }
    public class Mesh {
        public string name;
        public int vertexCount=>pts.Length;
        public Vector3[] pts,tips;
        public Vector4[] paths,shape;
        public int[] triangles;
        public void SetVertices(Vector3[] a)=>pts=a;
        public void SetTriangles(int[] a,int i,bool b)=>triangles=a;
        public void SetUVs(int i,Vector3[] a)=>tips=a;
        public void SetUVs(int i,Vector4[] a){if(i==0)paths=a;else shape=a;}
        public void UploadMeshData(bool b){}
    }
    public enum TextureFormat{RGBA32}
    public enum TextureWrapMode{Repeat,Clamp}
    public enum FilterMode{Bilinear}
    public class Texture2D {
        public string name;
        public TextureWrapMode wrapModeU,wrapModeV;
        public FilterMode filterMode;
        public int anisoLevel;
        public static Texture2D blackTexture;
        public Color32[] pixels;
        public Texture2D(params object[] args){}
        public void SetPixels32(Color32[] data)=>pixels=data;
        public void Apply(bool mips,bool ro){}
    }
    public struct Color32 {
        public readonly byte r,g,b,a;
        public Color32(byte r,byte g,byte b,byte a){this.r=r;this.g=g;this.b=b;this.a=a;}
    }
    public static class Shader {
        public static Texture2D image;
        public static int PropertyToID(string id)=>1;
        public static Texture2D GetGlobalTexture(int id)=>image;
        public static void SetGlobalTexture(int id,Texture2D t)=>image=t;
    }
}

class VerifyOptics {
    static object Member(object o,string name)=>o.GetType().GetField(name,BindingFlags.Instance|BindingFlags.NonPublic|BindingFlags.Public).GetValue(o);
    static void Check(bool test,string message){if(!test)throw new Exception(message);}
    static object ReadMesh(Mesh mesh,object tree,Vector3[] points,int budget,HashSet<int> previous){
        var order=(int[])Member(tree,"order");
        var cells=(Array)Member(tree,"cells");
        var ids=new HashSet<int>();
        var covered=new HashSet<int>();
        Check(mesh.vertexCount==8*budget && mesh.triangles.Length==36*budget,"prism count");
        float minHeight=999,maxHeight=0,maxMiss=0,minRadius=999,maxRadius=0;
        var populations=new List<int>();
        var outsidePanel=new List<int>();
        var chords=new List<float[]>();
        for(int k=0;k<budget;k++){
            object cell=cells.GetValue(k);
            int id=(int)Member(cell,"winner"),n=(int)Member(cell,"count"),first=(int)Member(cell,"begin");
            populations.Add(n);
            bool correct=false;
            for(int j=first;j<first+n;j++){
                Check(order[j]>0 && covered.Add(order[j]),"duplicate or trial mirror");
                correct|=id==order[j];
            }
            Check(n>0 && ids.Add(id) && correct,"representative");
            int v=8*k;
            var tip=mesh.tips[v];var d=mesh.paths[v];var s=mesh.shape[v];
            var dir=new Vector3(d.x,d.y,d.z);
            float length=(3.5f-tip.y)/dir.y;
            Check(MathF.Abs(dir.magnitude-1)<.00001f && d.w>0 && d.w<=length+.001f,"axis");
            var miss=(tip+dir*length-(points[id]+Vector3.up*3.5f)).magnitude;
            maxMiss=Max(maxMiss,miss);
            Check(miss<.002f && s.x>0 && s.z>0,$"source {id} miss={miss},sigma={s.x},mass={s.z}");
            if(!(tip.y>=223f && tip.y<=241f))outsidePanel.Add(id);
            minHeight=Min(minHeight,tip.y);maxHeight=Max(maxHeight,tip.y);
            minRadius=Min(minRadius,s.x);maxRadius=Max(maxRadius,s.x);
            Vector3 centre=tip+dir*(d.w*.5f);
            var edges=new HashSet<(int,int)>();
            for(int j=k*36;j<k*36+36;j+=3){
                int a=mesh.triangles[j],b=mesh.triangles[j+1],c=mesh.triangles[j+2];
                Check(edges.Add((a,b))&&edges.Add((b,c))&&edges.Add((c,a)),"duplicate face");
                var normal=Vector3.Cross(mesh.pts[b]-mesh.pts[a],mesh.pts[c]-mesh.pts[a]);
                Check(Vector3.Dot(normal,mesh.pts[a]-centre)>0,"backface winding");
            }
            Check(edges.All(e=>edges.Contains((e.Item2,e.Item1))),"open prism");
            chords.Add(new[]{tip.x,tip.y,tip.z,d.x,d.y,d.z,d.w,s.x,s.y,s.z,s.w});
        }
        Check(covered.Count==points.Length-1 && previous.IsSubsetOf(ids),"nested partition");
        int inherited=previous.Count;
        previous.UnionWith(ids);
        return new {samples=budget,total=covered.Count,inherited,smallest=populations.Min(),largest=populations.Max(),
            minHeight,maxHeight,maxMiss,minRadius,maxRadius,outsidePanel,chords};
    }
    static void Main(string[] args){
        using var r=new BinaryReader(File.OpenRead(args[0]));
        Check(r.ReadInt32()==0x43535031,"plan magic");
        var p=new Vector3[r.ReadInt32()];
        for(int i=0;i<p.Length;i++)p[i]=new Vector3(r.ReadSingle(),0,r.ReadSingle());
        var tree=Activator.CreateInstance(typeof(SolsticeVolume).GetNestedType("Partition",BindingFlags.NonPublic),new object[]{p});
        var counts=new List<object>();
        var ids=new HashSet<int>();
        foreach(int limit in new[]{84,208,428}){
            var mesh=(Mesh)tree.GetType().GetMethod("Refine").Invoke(tree,new object[]{limit});
            counts.Add(ReadMesh(mesh,tree,p,limit,ids));
        }
        var flux=new HeliosFlux(p);
        var peaks=new List<float>();
        foreach(int phase in new[]{0,1,2,0}){
            var sun=phase==1?new Vector3(-.97f,.42f,-.20f):new Vector3(.69f,1f,-1.04f);
            flux.Frame(sun,phase,3,"normal");
            float max=Shader.image.pixels.Max(c=>(c.r*256+c.g)*2f/65535);
            Check(phase==2?max==0:max>.6f&&max<2f,"flux range");
            peaks.Add(max);
        }
        flux.Dispose();
        var camera=new Camera();
        using var volume=new SolsticeVolume(p);
        float err=0;
        for(int step=0;step<754;step++){
            camera.position=new Vector3(0,232,-60-1.6f*step);
            Graphics.total=0;Graphics.draws=0;
            volume.Draw(camera,3,0,1);
            err=Max(err,Abs(Graphics.total-1));
            Check(err<=.00011f && Graphics.draws>=1 && Graphics.draws<=2,"LOD weight sum");
        }
        volume.Draw(camera,3,2,1);
        Check(volume.Active==0,"night");
        volume.Draw(camera,3,1,0);
        Check(volume.Active==0,"zero slider");
        Console.WriteLine(JsonSerializer.Serialize(new{heliostats=p.Length,counts,peaks,maxBlendError=err}));
    }
}
