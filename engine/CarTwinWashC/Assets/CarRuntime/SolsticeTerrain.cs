using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using Object = UnityEngine.Object;

namespace CarTwin.Runtime
{
    // Uniform grids nested on exact metre coordinates. A single diagonal rule
    // applies at every level, including all the cells under loose stones.
    internal sealed class SolsticeTerrain : IDisposable
    {
        sealed class Grid
        {
            public int cells;
            public float x,z,step;
            public float[] h;
            public float EndX => x+step*cells;
            public float EndZ => z+step*cells;
        }
        readonly List<Grid> levels=new List<Grid>();
        readonly List<Mesh> meshes=new List<Mesh>();
        readonly Transform land;
        readonly Material ground;
        static readonly int CloudField = Shader.PropertyToID("_CinemaAirNoise");
        readonly Texture skyGrain;
        Texture2DArray grain;

        // The fine inner survey and the outer 8 m grid have different
        // origins. Visit only affected vertices in the active tiles. A full
        // support cell around each pad keeps either triangle at grade.
        static void Grade(Grid g,float cx,float cz,float rx,float rz)
        {
            float support=g.step,blend=Mathf.Max(3.125f,1.5f*g.step);
            float reach=support+blend;
            int left=Math.Max(0,Mathf.FloorToInt((cx-rx-reach-g.x)/g.step));
            int right=Math.Min(g.cells,Mathf.CeilToInt((cx+rx+reach-g.x)/g.step));
            int south=Math.Max(0,Mathf.FloorToInt((cz-rz-reach-g.z)/g.step));
            int north=Math.Min(g.cells,Mathf.CeilToInt((cz+rz+reach-g.z)/g.step));
            for(int j=south;j<=north;j++)
            for(int i=left;i<=right;i++)
            {
                int k=j*(g.cells+1)+i;
                if(g.h[k]==0f)continue;
                float dx=Mathf.Abs(g.x+i*g.step-cx)-rx;
                float dz=Mathf.Abs(g.z+j*g.step-cz)-rz;
                float d=Mathf.Max(dx,dz);
                if(d>=reach)continue;
                float t=Mathf.Max(0f,(d-support)/blend);
                g.h[k]=t==0f ? 0f : g.h[k]*(t*t*(3f-2f*t));
            }
        }
        static void GradeBays(Grid g)
        {
            if(g.step>8f)return;
            Grade(g,DriveDSite.Spare.x,DriveDSite.Spare.z,.76f,.76f);
            Grade(g,8f,-351f,34f,14f);
            Grade(g,0f,-343f,7.5f,23f);
        }
        public SolsticeTerrain(Transform root,Material pavement,Vector3[] centres)
        {
            ground=pavement;
            land=new GameObject("Solstice | graded fan and folded ranges").transform;
            land.SetParent(root,false);
            var data=Resources.Load<TextAsset>("Works/Land34Height");
            if(!data)throw new InvalidDataException("Missing Land34Height");
            try
            {
                var bytes=data.bytes;
                using(var r=new BinaryReader(new MemoryStream(bytes,false)))
                {
                    if(r.ReadUInt32()!=0x34334c53 || r.ReadInt32()!=centres.Length)
                        throw new InvalidDataException("Different mirror survey for Land34Height");
                    int count=r.ReadInt32();
                    for(int i=0;i<count;i++)
                    {
                        var g=new Grid{x=r.ReadSingle(),z=r.ReadSingle(),step=r.ReadSingle(),cells=r.ReadInt32()};
                        int size=g.cells+1;
                        g.h=new float[size*size];
                        Buffer.BlockCopy(bytes,(int)r.BaseStream.Position,g.h,0,g.h.Length*4);
                        r.BaseStream.Position+=g.h.Length*4;
                        GradeBays(g);
                        levels.Add(g);
                    }
                }
            }
            finally { Resources.UnloadAsset(data); }
            var tex=Resources.Load<TextAsset>("Works/Land34Chip");
            if(!tex)throw new InvalidDataException("Missing Land34Chip");
            try
            {
                const int side=1024,layerBytes=side*side*4;
                var raw=tex.bytes;
                if(raw.Length!=layerBytes*2)throw new InvalidDataException("Invalid Cinema landscape array");
                grain=new Texture2DArray(side,side,2,TextureFormat.RGBA32,true,true) {
                    wrapMode=TextureWrapMode.Repeat, filterMode=FilterMode.Trilinear,
                    anisoLevel=4, name="Cinema | clasts and alluvial fans" };
                // SetPixelData accepts a byte offset into this shared array.
                // Avoid an extra decoded copy of either layer on WebAssembly.
                grain.SetPixelData(raw,0,0,0);
                grain.SetPixelData(raw,0,1,layerBytes);
                grain.Apply(true,true);
                ground.SetTexture("_LandChip",grain);
            }
            finally { Resources.UnloadAsset(tex); }
            Grid inner=null;
            foreach(var g in levels)
            {
                int n=g.cells;
                if(inner==null) Strip(g,0,0,n,n);
                else
                {
                    int x0=Mathf.RoundToInt((inner.x-g.x)/g.step);
                    int z0=Mathf.RoundToInt((inner.z-g.z)/g.step);
                    int x1=Mathf.RoundToInt((inner.EndX-g.x)/g.step);
                    int z1=Mathf.RoundToInt((inner.EndZ-g.z)/g.step);
                    Strip(g,0,0,n,z0);
                    Strip(g,0,z1,n,n);
                    Strip(g,0,z0,x0,z1);
                    Strip(g,x1,z0,n,z1);
                }
                inner=g;
            }
            // TestField owns the repeating field used by StationSky. The silver
            // material just borrows its texture, with no CPU copy or re-upload.
            skyGrain=ground.GetTexture("_NoiseTex");
            if(skyGrain) Shader.SetGlobalTexture(CloudField,skyGrain);
        }
        public float Height(float x,float z)
        {
            foreach(var g in levels)
            {
                if(x<g.x || z<g.z || x>g.EndX || z>g.EndZ)continue;
                float u=(x-g.x)/g.step,v=(z-g.z)/g.step;
                int i=Math.Min(g.cells-1,(int)u), j=Math.Min(g.cells-1,(int)v);
                int s=g.cells+1, k=j*s+i; u-=i;v-=j;
                float[] h=g.h;
                if(u+v<=1f)return h[k]*(1f-u-v)+h[k+1]*u+h[k+s]*v;
                return h[k+s+1]*(u+v-1f)+h[k+s]*(1f-u)+h[k+1]*(1f-v);
            }
            return 0f;
        }
        void Strip(Grid g,int x0,int z0,int x1,int z1)
        {
            // The outer relief is static and inexpensive to shade. Larger
            // tiles here avoid paying extra draw calls for distant mountains.
            int pitch=g.step>=16?160:112;
            for(int b=z0;b<z1;b+=pitch)
                for(int a=x0;a<x1;a+=pitch)
                    Tile(g,a,b,Math.Min(pitch,x1-a),Math.Min(pitch,z1-b));
        }
        void Tile(Grid g,int x0,int z0,int width,int depth)
        {
            int s=g.cells+1;
            bool flat=true;
            for(int z=z0;flat && z<=z0+depth;z++)
                for(int k=z*s+x0, end=k+width;k<=end;k++)
                    if(g.h[k]!=0){flat=false;break;}
            int nx=flat?1:width, nz=flat?1:depth;
            var pos=new Vector3[(nx+1)*(nz+1)];
            var normal=new Vector3[pos.Length];
            var index=new int[nx*nz*6];
            int t=0;
            for(int j=0;j<=nz;j++)
            for(int i=0;i<=nx;i++)
            {
                int x=x0+(flat?i*width:i),z=z0+(flat?j*depth:j);
                int k=z*s+x,m=j*(nx+1)+i;
                pos[m]=new Vector3(g.x+x*g.step,g.h[k],g.z+z*g.step);
                if(flat) normal[m]=Vector3.up;
                else if(x==0||z==0||x==g.cells||z==g.cells)
                {
                    // Fine-to-coarse boundaries lie on the coarse diagonal.
                    // Read the two outer slopes for coherent lighting there.
                    float wx=pos[m].x,wz=pos[m].z,d=g.step;
                    normal[m]=new Vector3(Height(wx-d,wz)-Height(wx+d,wz),2*d,
                                          Height(wx,wz-d)-Height(wx,wz+d)).normalized;
                }
                else normal[m]=new Vector3(g.h[k-1]-g.h[k+1],2*g.step,g.h[k-s]-g.h[k+s]).normalized;
                if(i==nx||j==nz)continue;
                index[t++]=m;index[t++]=m+nx+1;index[t++]=m+1;
                index[t++]=m+nx+1;index[t++]=m+nx+2;index[t++]=m+1;
            }
            var mesh=new Mesh {name="Land34 "+meshes.Count,vertices=pos,normals=normal,triangles=index};
            mesh.UploadMeshData(true);
            meshes.Add(mesh);
            var tile=new GameObject(mesh.name,typeof(MeshFilter),typeof(MeshRenderer));
            tile.transform.SetParent(land,false);
            tile.GetComponent<MeshFilter>().sharedMesh=mesh;
            var renderer=tile.GetComponent<MeshRenderer>();
            renderer.sharedMaterial=ground;
            renderer.shadowCastingMode=ShadowCastingMode.Off;
            renderer.receiveShadows=true;
            renderer.lightProbeUsage=LightProbeUsage.Off;
            renderer.reflectionProbeUsage=ReflectionProbeUsage.Off;
        }
        // MeshRenderers are independently culled per camera (also in captures).
        // No per-frame switching of shared geometry, so scattered roots stay attached.
        public void Draw(Camera view,int tier) { }
        public void Dispose()
        {
            if(skyGrain && Shader.GetGlobalTexture(CloudField)==skyGrain)
                Shader.SetGlobalTexture(CloudField,(Texture)null);
            land.gameObject.SetActive(false);
            Object.Destroy(land.gameObject);
            foreach(var m in meshes) Object.Destroy(m);
            if(grain)Object.Destroy(grain);
            meshes.Clear();
            levels.Clear();
        }
    }
}
