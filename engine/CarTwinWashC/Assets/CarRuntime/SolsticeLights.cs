using UnityEngine;
using UnityEngine.Rendering;
using System.IO;
using static UnityEngine.Mathf;
using Object=UnityEngine.Object;
namespace CarTwin.Runtime {
 // This optional layer never touches existing site transforms or service state.
 internal sealed class SolsticeLights : System.IDisposable {
    static readonly int State=Shader.PropertyToID("_SolsticeLamp");
    static readonly int Mask=Shader.PropertyToID("_CinemaPlantCoverage");
    static readonly int Ready=Shader.PropertyToID("_CinemaPlantReady");
    readonly Plane[] planes=new Plane[6];
    readonly Texture2D court;
    readonly Material surface,aura;
    readonly Family[] families;
    bool disposed;
    public int DrawCalls{get;private set;}
    public int Instances{get;private set;}
    internal sealed class Family {
        internal readonly Mesh[] mesh=new Mesh[4];
        internal readonly Matrix4x4[][] batches=new Matrix4x4[4][];
        internal readonly int[] counts=new int[4];
        internal readonly Matrix4x4[] transforms;
        internal readonly Bounds[] bounds;
        internal readonly int[] previous;
        internal readonly float close,middle,reach;
        internal readonly bool task;
        public Family(BinaryReader r) {
            var id=r.ReadString();
            task=id=="task";
            close=r.ReadSingle();middle=r.ReadSingle();reach=r.ReadSingle();
            int n=r.ReadInt32();
            if(n<1||n>500)throw new InvalidDataException("Fixture count "+n);
            transforms=new Matrix4x4[n];bounds=new Bounds[n];previous=new int[n];
            for(int k=0;k<4;k++) {
                batches[k]=new Matrix4x4[n];
                if(r.ReadByte()==0)continue;
                mesh[k]=ElectricalWorks.Batch.Read(r,"Fixture 34 | "+id+"."+k);
            }
            for(int j=0;j<n;j++){
                var p=new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
                if(task)p+=DriveDSite.RepairOffset;
                var q=Quaternion.AngleAxis(r.ReadSingle(),Vector3.up);
                transforms[j]=Matrix4x4.TRS(p,q,Vector3.one);
                var b=mesh[0].bounds;
                float c=Abs((q*Vector3.forward).z),s=Abs((q*Vector3.forward).x);
                Vector3 lengths=b.size;
                bounds[j]=new Bounds(q*b.center+p,new Vector3(
                    lengths.x*c+lengths.z*s+2,lengths.y+2,lengths.x*s+lengths.z*c+2));
                previous[j]=2;
            }
        }
    }
    public SolsticeLights(Transform root) {
        Shader.SetGlobalVector(State,Vector4.zero);
        Shader.SetGlobalFloat(Ready,0f);
        var src=Resources.Load<Material>("SolsticeFixture");
        var data=Resources.Load<TextAsset>("Works/Fixture34");
        if(!src||!data){ Debug.LogWarning("[Solstice] Missing fixture library");return; }
        surface=new Material(src){enableInstancing=true};
        aura=new Material(src){enableInstancing=true,renderQueue=3015};
        aura.SetFloat("_ZW",0);aura.SetFloat("_Aura",1);
        try {
            using(var r=new BinaryReader(new MemoryStream(data.bytes))) {
                if(r.ReadUInt32()!=0x34334653)throw new InvalidDataException("Fixture signature");
                families=new Family[r.ReadInt32()];
                for(int j=0;j<families.Length;j++)families[j]=new Family(r);
                if(r.BaseStream.Position!=r.BaseStream.Length)throw new InvalidDataException("Fixture tail");
            }
        }finally{Resources.UnloadAsset(data);}
        var mask=Resources.Load<TextAsset>("Works/CinemaPlantCourt");
        if(mask) {
            court=new Texture2D(2,2,TextureFormat.RGBA32,true,true){
               name="Cinema | forecourt coverage",wrapMode=TextureWrapMode.Clamp,
               filterMode=FilterMode.Trilinear,anisoLevel=2};
            try {
                if(court.LoadImage(mask.bytes,true) && court.width==1536 && court.height==1536){
                    Shader.SetGlobalTexture(Mask,court);
                    Shader.SetGlobalFloat(Ready,1f);
                }else Debug.LogWarning("[Cinema] Forecourt mask unavailable");
            }finally{Resources.UnloadAsset(mask);}
        }
    }
    public void Draw(Camera view,int phase,int tier,string mode,bool enabled) {
        if(disposed)return;
        DrawCalls=Instances=0;
        bool on=enabled&&phase!=3&&families!=null;
        bool dark=on&&phase==2;
        bool service=mode=="repair";
        Shader.SetGlobalVector(State,new Vector4(dark?1:0,on?1:0,tier,service?1:0));
        if(!on)return;
        var eye=view.transform.position;
        GeometryUtility.CalculateFrustumPlanes(view,planes);
        foreach(var f in families) {
            if(f.task&&!service)continue;
            var d=f.counts; d[0]=d[1]=d[2]=d[3]=0;
            float q=.68f+.127f*tier;
            for(int j=0;j<f.transforms.Length;j++) {
                Bounds b=f.bounds[j];
                float distance2=b.SqrDistance(eye);
                if(distance2>f.reach*f.reach && (!dark || !f.mesh[3] || distance2>3100f*3100f))continue;
                if(distance2>484f && !GeometryUtility.TestPlanesAABB(planes,b))continue;
                float m=Sqrt(distance2);
                int l=m<f.close*q*(f.previous[j]==0?1.16f:1)?0:m<f.middle*q*(f.previous[j]<2?1.16f:1)?1:2;
                f.previous[j]=l;
                if(m<f.reach&&f.mesh[l])f.batches[l][d[l]++]=f.transforms[j];
                if(dark&&f.mesh[3]&&m<3100)f.batches[3][d[3]++]=f.transforms[j];
            }
            for(int k=0;k<4;k++) if(d[k]>0) {
                var mat=k==3?aura:surface;
                Instances+=d[k];
                int layer=k==3?26:0;
                var shadows=k<2?ShadowCastingMode.On:ShadowCastingMode.Off;
                if(SystemInfo.supportsInstancing) {
                    Graphics.DrawMeshInstanced(f.mesh[k],0,mat,f.batches[k],d[k],null,shadows,k<3,layer,null,LightProbeUsage.Off);
                    DrawCalls++;
                }else for(int j=0;j<d[k];j++){
                    Graphics.DrawMesh(f.mesh[k],f.batches[k][j],mat,layer,null,0,null,shadows,k<3,null,LightProbeUsage.Off);
                    DrawCalls++;
                }
            }
        }
    }
    public void Dispose(){
        if(disposed)return;
        disposed=true;
        Shader.SetGlobalVector(State,Vector4.zero);
        Shader.SetGlobalFloat(Ready,0f);
        Shader.SetGlobalTexture(Mask,null);
        if(court)Object.Destroy(court);
        if(families!=null)foreach(var f in families)foreach(var m in f.mesh)if(m)Object.Destroy(m);
        if(surface)Object.Destroy(surface);
        if(aura)Object.Destroy(aura);
    }
 }
}
