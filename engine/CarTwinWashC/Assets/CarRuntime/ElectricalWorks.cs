using Unity.Collections;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Scripting;
using System.IO;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
 // Static groups keep one Mesh per prototype and LOD, with no per-frame material copies.
 internal sealed class ElectricalWorks {
    [System.Serializable,Preserve] sealed class Blueprint { public Design[] pieces=null; }
    [System.Serializable,Preserve] internal sealed class Design {
        public string name="";
        public float near=0,middle=0,far=0;
        public Anchor[] points=null;
    }
    [System.Serializable,Preserve] internal sealed class Anchor { public float x=0,z=0; }
    internal sealed class Batch {
        public readonly Design plan;
        public readonly Mesh[] models=new Mesh[3];
        readonly Matrix4x4[][] visible=new Matrix4x4[3][];
        readonly int[] counts=new int[3];
        readonly int[] prev;
        readonly Bounds[] worldBounds;
        readonly Matrix4x4[] transforms;
        readonly bool extended,alwaysInView;
        const MeshUpdateFlags UploadFlags=MeshUpdateFlags.DontRecalculateBounds;
        static readonly VertexAttributeDescriptor[] Layout={
            new VertexAttributeDescriptor(VertexAttribute.Position),
            new VertexAttributeDescriptor(VertexAttribute.Normal),
            new VertexAttributeDescriptor(VertexAttribute.Color,VertexAttributeFormat.UNorm8,4),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord0,VertexAttributeFormat.Float32,2),
            new VertexAttributeDescriptor(VertexAttribute.TexCoord1,VertexAttributeFormat.UNorm8,4)
        };
        public Batch(Design design){
            plan=design;
            prev=new int[plan.points.Length];
            var data=Resources.Load<TextAsset>("Works/"+design.name);
            if(!data)throw new InvalidDataException("Missing electrical asset "+design.name);
            try {
                // Yard lettering replaces indices and appends vertices. It must
                // keep its writable copy, unlike the immutable prototype packs.
                if(plan.name=="yard"){
                    using(var r=new BinaryReader(new MemoryStream(data.bytes,false))){
                        if(r.ReadUInt32()!=0x33415650u)throw new InvalidDataException("Invalid Works mesh signature");
                        var sign=new CinemaPlantSign();
                        for(int i=0;i<3;i++)models[i]=Read(r,plan.name+" L"+i,sign,i);
                        if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("Trailing bytes "+design.name);
                    }
                }else{
                    var pack=new Packed(data,0x33415650u);
                    for(int i=0;i<3;i++)models[i]=pack.Read(plan.name+" L"+i);
                    pack.End(design.name);
                }
            }catch{
                foreach(var model in models)if(model)Object.Destroy(model);
                throw;
            }finally{Resources.UnloadAsset(data);}
            for(int i=0;i<3;i++)visible[i]=new Matrix4x4[prev.Length];
            extended=plan.name=="island" || plan.name=="garage" || plan.name=="office" || plan.name=="store";
            alwaysInView=plan.name=="yard" || plan.name=="apron";
            var local=models[0].bounds;
            worldBounds=new Bounds[prev.Length];
            transforms=new Matrix4x4[prev.Length];
            for(int i=0;i<prev.Length;i++){
                prev[i]=2;
                var pin=plan.points[i];
                var p=new Vector3(pin.x,0,pin.z);
                worldBounds[i]=local;
                worldBounds[i].center+=p;
                transforms[i]=Matrix4x4.Translate(p);
            }
        }
        static void CheckCounts(int n,int ic,string title){
            if(n<3 || n>5000000 || ic<3 || ic>12000000 || ic%3!=0)throw new InvalidDataException(title);
        }
        // PVA3 and ARM1 are four-byte aligned. The two views alias the
        // TextAsset, never own it. Upload each range synchronously before
        // Resources.UnloadAsset. No pointer, job or mesh keeps the views.
        internal struct Packed {
            readonly NativeArray<uint> words;
            readonly NativeArray<float> values;
            int next;
            internal Packed(TextAsset asset,uint signature){
                if(!asset)throw new InvalidDataException("Missing Works mesh pack");
                var bytes=asset.GetData<byte>();
                if(!System.BitConverter.IsLittleEndian || bytes.Length<4 || (bytes.Length&3)!=0)
                    throw new InvalidDataException("Invalid Works mesh packing");
                words=bytes.Reinterpret<uint>(1);
                values=bytes.Reinterpret<float>(1);
                next=1;
                if(words[0]!=signature)throw new InvalidDataException("Invalid Works mesh signature");
            }
            internal Mesh Read(string title){
                int p=next;
                if(words.Length-p<8)throw new EndOfStreamException(title);
                int n=(int)words[p],ic=(int)words[p+1];
                CheckCounts(n,ic,title);
                var min=new Vector3(values[p+2],values[p+3],values[p+4]);
                var max=new Vector3(values[p+5],values[p+6],values[p+7]);
                p+=8;
                // 40 bytes per vertex, one UInt32 per index. Both API
                // offsets and counts below are in source elements (words).
                int vertexWords=n*10;
                if(words.Length-p<vertexWords+ic)throw new EndOfStreamException(title);
                var mesh=new Mesh{name=title};
                try{
                    mesh.SetVertexBufferParams(n,Layout);
                    mesh.SetVertexBufferData(words,p,0,vertexWords,0,UploadFlags);
                    mesh.SetIndexBufferParams(ic,IndexFormat.UInt32);
                    mesh.SetIndexBufferData(words,p+vertexWords,0,ic,UploadFlags);
                    Finish(mesh,min,max,n,ic);
                    next=p+vertexWords+ic;
                    return mesh;
                }catch{Object.Destroy(mesh);throw;}
            }
            internal void End(string title){
                if(next!=words.Length)throw new InvalidDataException("Trailing bytes "+title);
            }
        }
        static void Finish(Mesh mesh,Vector3 min,Vector3 max,int n,int ic){
            mesh.subMeshCount=1;
            var bounds=new Bounds((min+max)*.5f,max-min+Vector3.one*.02f);
            mesh.SetSubMesh(0,new SubMeshDescriptor(0,ic){firstVertex=0,vertexCount=n,bounds=bounds},UploadFlags);
            mesh.bounds=bounds;
            mesh.UploadMeshData(true);
        }
        static Vector3 V(BinaryReader r)=>new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
        // Variable-length, potentially unaligned fixture stream and patched yard.
        internal static Mesh Read(BinaryReader r,string title,CinemaPlantSign sign=null,int lod=0){
            int n=r.ReadInt32(),ic=r.ReadInt32();
            CheckCounts(n,ic,title);
            Vector3 min=V(r),max=V(r);
            byte[] v,faces;
            if(sign!=null)sign.Patch(r,lod,ref n,ref ic,out v,out faces);
            else {
                v=r.ReadBytes(n*40);
                faces=r.ReadBytes(ic*4);
                if(v.Length!=n*40||faces.Length!=ic*4)throw new EndOfStreamException(title);
            }
            var mesh=new Mesh{name=title};
            try{
                mesh.SetVertexBufferParams(n,Layout);
                mesh.SetVertexBufferData(v,0,0,v.Length,0,UploadFlags);
                mesh.SetIndexBufferParams(ic,IndexFormat.UInt32);
                mesh.SetIndexBufferData(faces,0,0,faces.Length,UploadFlags);
                Finish(mesh,min,max,n,ic);
                return mesh;
            }catch{Object.Destroy(mesh);throw;}
        }
        public int Draw(Material surface,Vector3 eye,Plane[] planes,int tier,string shot,bool instanced,ref int instances){
            int calls=0;
            for(int i=0;i<3;i++)counts[i]=0;
            float factor=.61f+.13f*Clamp(tier,0,3);
            for(int i=0;i<prev.Length;i++){
                var bounds=worldBounds[i];
                // Include the visible end of a long shed / dual-tank island in
                // the near-detail budget even when its centre is much farther.
                float d=extended?Sqrt(bounds.SqrDistance(eye)):Vector3.Distance(eye,bounds.center);
                if(d>plan.far)continue;
                // Keep neighbours just off screen for shadows, cull distant groups.
                if(!alwaysInView && d>44 && !GeometryUtility.TestPlanesAABB(planes,bounds))continue;
                bool featured=shot==plan.name && (i==0 || d<16);
                int level=(featured || d<plan.near*factor*(prev[i]==0?1.12f:1f))?0:
                    (d<plan.middle*factor*(prev[i]<2?1.12f:1f)?1:2);
                prev[i]=level;visible[level][counts[level]++]=transforms[i];instances++;
            }
            for(int l=0;l<3;l++){
                if(counts[l]==0)continue;
                if(instanced){
                    Graphics.DrawMeshInstanced(models[l],0,surface,visible[l],counts[l],null,
                      l==2?ShadowCastingMode.Off:ShadowCastingMode.On,true,0,null,LightProbeUsage.Off);
                    calls++;
                }else{
                    for(int i=0;i<counts[l];i++)Graphics.DrawMesh(models[l],visible[l][i],surface,0);
                    calls+=counts[l];
                }
            }
            return calls;
        }
    }
    static readonly string[] Bases={"coat","zinc","metal","concrete","grille","wood","pearl","anodized","nitrile","brush","satin"};
    readonly Material finish;
    internal Material Surface => finish;
    // Borrowed for the reflected view only. Batch owns this mesh and its lifetime.
    readonly Mesh towerHero;
    internal Mesh TowerHero => towerHero ? towerHero : null;
    readonly Texture2DArray paint,detail,orm;
    readonly Batch[] batches;
    public int Instances {get;private set;}
    public int Calls {get;private set;}
    Texture2DArray Sheet(string suffix,string slot,bool linear){
        var dest=new Texture2DArray(1024,1024,Bases.Length,TextureFormat.RGBA32,true,linear){
            name="Works "+suffix,wrapMode=TextureWrapMode.Repeat,filterMode=FilterMode.Trilinear,anisoLevel=4};
        var image=new Texture2D(2,2,TextureFormat.RGBA32,false,linear);
        for(int i=0;i<Bases.Length;i++){
            var asset=Resources.Load<TextAsset>("Works/"+Bases[i]+"_"+suffix);
            if(!asset || !image.LoadImage(asset.bytes,false) || image.width!=1024 || image.height!=1024)
               throw new InvalidDataException("Works texture "+Bases[i]+" "+suffix);
            if(image.format==TextureFormat.RGBA32)dest.SetPixelData(image.GetRawTextureData<byte>(),0,i);
            else dest.SetPixels32(image.GetPixels32(),i);
            Resources.UnloadAsset(asset);
        }
        Object.Destroy(image);dest.Apply(true,true);
        finish.SetTexture(slot,dest);
        return dest;
    }
    public ElectricalWorks(){
        finish=new Material(Resources.Load<Material>("WorksPBR")){enableInstancing=true};
        paint=Sheet("BaseColor","_Coat",false);
        detail=Sheet("Normal","_Etch",true);
        orm=Sheet("ORM","_Packed",true);
        var layout=Resources.Load<TextAsset>("Works/Layout");
        var plans=JsonUtility.FromJson<Blueprint>(layout.text).pieces;
        Resources.UnloadAsset(layout);
        batches=new Batch[plans.Length];
        for(int i=0;i<plans.Length;i++){
            var group=batches[i]=new Batch(plans[i]);
            if(group.plan.name=="tower")towerHero=group.models[0];
        }
        Debug.Log("[Works03] loaded "+plans.Length+" industrial groups");
    }
    public void Lighting(bool dark)=>finish.SetFloat("_Night",dark?1:0);
    public void Draw(Vector3 eye,Plane[] planes,int tier,string shot){
        int instances=0,calls=0;
        bool instanced=SystemInfo.supportsInstancing;
        foreach(var group in batches)calls+=group.Draw(finish,eye,planes,tier,shot,instanced,ref instances);
        Instances=instances;Calls=calls;
    }
    public void Dispose(){
        foreach(var group in batches)foreach(var model in group.models)Object.Destroy(model);
        Object.Destroy(paint);Object.Destroy(orm);Object.Destroy(detail);Object.Destroy(finish);
    }
 }
}
