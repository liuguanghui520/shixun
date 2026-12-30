using System;
using System.IO;
using UnityEngine;
using UnityEngine.Rendering;
using Object=UnityEngine.Object;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime {
 // Surface samples are rooted in SolsticeTerrain's triangle interpolation.
 // Map cells are deterministic. Only a rolling window around the eye is resident.
 internal sealed class SolsticeScatter:IDisposable {
    // Draw for the whole frame so the review and final-frame RT also see
    // the scatter. The probe (0/26) and mirror (0/28/29) exclude layer 25.
    const int MainLayer=25;
    const int Cell=12,Window=25,Clip=132,Capacity=384;
    const int N=36;
    const float Gap=1.56f;
    readonly SolsticeTerrain terrain;
    readonly Vector3[] poles;
    readonly int[] heads=new int[257*257],links;
    readonly Plane[] planes=new Plane[6];
    readonly Tile[] cache=new Tile[Window*Window];
    readonly Mesh[] shapes=new Mesh[N*3];
    readonly Matrix4x4[][] batches=new Matrix4x4[N*3][];
    readonly int[] counts=new int[N*3];
    readonly Material finish,dust;
    readonly Texture2D mineral;
    bool disposed;
    public string Vehicle="CAR_002";
    public int Calls {get;private set;}
    public int Instances {get;private set;}

    sealed class Tile {
        public int x,z,count;
        public readonly Clast[] items=new Clast[196];
    }
    struct Clast {
        public int id;
        public byte lod;
        public Vector3 origin;
        public float size,limit;
        public Matrix4x4 world;
    }
    struct Seed {
        uint state;
        public Seed(int x,int z) { state=unchecked((uint)(0x5e2a7419^(x*73856093)^(z*19349663)))|1u; Next(); }
        public float Next() {
            state^=state<<13;state^=state>>17;state^=state<<5;
            return (state>>8)*(1f/16777216);
        }
    }
    static int Bin(float x)=>Clamp(FloorToInt(x*.125f)+128,0,256);
    bool NearStem(float x,float z,float m) {
        for(int v=Bin(z-m);v<=Bin(z+m);v++)
        for(int u=Bin(x-m);u<=Bin(x+m);u++)
        for(int j=heads[u+v*257]-1;j>=0;j=links[j]-1){
            float dx=x-poles[j].x,dz=z-poles[j].z;
            if(dx*dx+dz*dz<m*m)return true;
        }
        return false;
    }
    static float Verge(float x,float z) {
        // Exact seven-metre returns shared by all five roads & eight spokes.
        float r=Sqrt(x*x+z*z);
        float ring=r<266.75f?Abs(r-180)-8:
            Abs(r-(r<445?350:r<645?540:r<870?750:990))-4.5f;
        float a=Min(Abs(x),Abs(z)),b=Max(Abs(x),Abs(z));
        float lane=Min(a,(b-a)*.70710678f)-5;
        float i=Min(0,ring-7),j=Min(0,lane-7);
        return Min(r-139,7-Sqrt(i*i+j*j)+Max(0,Min(lane,ring)-7));
    }
    static Mesh Read(BinaryReader r,int index){
        int n=r.ReadInt32(),c=r.ReadInt32();
        if(n<3||n>=65536||c<=0||c%3!=0||c>200000)throw new InvalidDataException("SC34 count");
        var positions=new Vector3[n];var normals=new Vector3[n];
        var colors=new Color32[n];var indices=new int[c];
        for(int i=0;i<n;i++)positions[i]=new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
        for(int i=0;i<n;i++)normals[i]=new Vector3(r.ReadSingle(),r.ReadSingle(),r.ReadSingle());
        for(int i=0;i<n;i++)colors[i]=new Color32(r.ReadByte(),r.ReadByte(),r.ReadByte(),r.ReadByte());
        for(int i=0;i<c;i++)indices[i]=r.ReadUInt16();
        var m=new Mesh{name="Gobi "+index/3+" / "+index%3,vertices=positions,normals=normals,colors32=colors,triangles=indices};
        Bounds box=m.bounds;box.Expand(.16f);m.bounds=box;m.UploadMeshData(true);
        return m;
    }
    public SolsticeScatter(Transform root,Vector3[] centres,SolsticeTerrain terrain) {
        this.terrain=terrain;poles=centres;links=new int[centres.Length];
        for(int i=0;i<poles.Length;i++){
            int b=Bin(poles[i].x)+257*Bin(poles[i].z);
            links[i]=heads[b];heads[b]=i+1;
        }
        var material=Resources.Load<Material>("SolsticeScatter");
        var file=Resources.Load<TextAsset>("Works/Scatter34");
        if(!material||!file||!SystemInfo.supportsInstancing){
            if(file)Resources.UnloadAsset(file);
            Debug.LogWarning("[Solstice] Terrain cover unavailable");
            return;
        }
        try{
            finish=new Material(material){enableInstancing=true};
            using(var s=new MemoryStream(file.bytes))
            using(var r=new BinaryReader(s)){
                if(r.ReadUInt32()!=0x34334353u)throw new InvalidDataException("SC34 header");
                mineral=new Texture2D(1024,1024,TextureFormat.RGBA32,true,true){
                    name="Aeolian sandstone XY + roughness and mineral layers",wrapMode=TextureWrapMode.Repeat,
                    filterMode=FilterMode.Trilinear,anisoLevel=4};
                mineral.SetPixelData(r.ReadBytes(4194304),0);
                mineral.Apply(true,true);
                finish.SetTexture("_Mineral",mineral);
                for(int i=0;i<N*3;i++){
                    shapes[i]=Read(r,i);
                    batches[i]=new Matrix4x4[Capacity];
                }
                if(s.Position!=s.Length)throw new InvalidDataException("SC34 length");
            }
            var dm=Resources.Load<Material>("SolsticeDust");
            if(dm){dust=new Material(dm);InitDust();}
        }catch(Exception ex){
            Dispose();Debug.LogWarning("[Solstice] Terrain cover: "+ex.Message);
        }finally{Resources.UnloadAsset(file);}
    }
    void Place(Tile tile,float x,float z,int id,float size,float angle,float margin,float fall) {
        if(tile.count>=tile.items.Length)return;
        bool organic=id>=21;
        float extent=size*(organic?1.22f:.71f);
        if(margin<.32f+extent || NearStem(x,z,Gap+extent))return;
        // Reject after SeedCell has drawn every attribute so adjacent cells
        // retain their sequence. No vegetation on the swept parking arcs.
        if(x>=-27f-extent && x<=43f+extent && z<=-319f+extent && z>=-367f-extent &&
           DriveDSite.Apron(x,z)<=extent)return;
        float y=terrain.Height(x,z);
        float d=Max(.055f,size*.29f);
        float sx=(terrain.Height(x-d,z)-terrain.Height(x+d,z))/(2*d);
        float sz=(terrain.Height(x,z-d)-terrain.Height(x,z+d))/(2*d);
        if(sx*sx+sz*sz>.62f)return;
        // Tall plants stay upright. Broad scree follows both derivatives.
        float follow=organic?.36f:1f;
        Quaternion q=Quaternion.FromToRotation(Vector3.up,new Vector3(sx*follow,1,sz*follow))*Quaternion.AngleAxis(angle,Vector3.up);
        Vector3 p=new Vector3(x,y,z);
        float reach=Clamp(size*(organic?216:154)*fall,5.2f,Clip);
        tile.items[tile.count++]=new Clast{id=id,lod=2,origin=p,size=size,limit=reach,
            world=Matrix4x4.TRS(p,q,Vector3.one*size)};
    }
    void SeedCell(Tile tile,int u,int v){
        tile.x=u;tile.z=v;tile.count=0;
        float x0=u*Cell,z0=v*Cell;
        var rng=new Seed(u,v);
        float ax=Abs(x0+6),az=Abs(z0+186);
        float south=Clamp01((131-ax)/28)*Clamp01((129-az)/26);
        float broad=Clamp01((310-Sqrt(x0*x0+z0*z0))/95);
        float activity=.55f+.24f*Sin(x0*.157f+z0*.168f)+.21f*Cos(z0*.45f-x0*.085f);
        int groups=RoundToInt((8+8*activity)*(1+.4f*broad+.55f*south));
        for(int g=0;g<groups;g++){
            float a=x0+Cell*rng.Next(),b=z0+Cell*rng.Next();
            float edge=Verge(a,b);
            if(edge< -1.9f)continue;
            float wind=.5f+.5f*Sin((a*.68f+b*.73f)*.21f+1.8f*Cos(b*.19f));
            float shade=.21f+.52f*wind+.27f*activity;
            float random=rng.Next();
            bool vegetation=random<(.125f+.24f*shade)*Clamp01((edge-.33f)*.85f);
            int count=vegetation?2+(int)(3*rng.Next()):4+(int)(4*rng.Next());
            for(int k=0;k<count;k++){
                float r1=rng.Next(),r2=rng.Next();
                float parallel=(r1-.5f)*(k==0?0:4.7f);
                float across=(r2-.5f)*(k==0?0:1.66f);
                float x=a+parallel*.68f-across*.73f,z=b+parallel*.73f+across*.68f;
                float margin=Verge(x,z);
                if(margin<.32f)continue;
                float rnd=rng.Next(),ang=360*rng.Next(),size;int id;
                if(vegetation) {
                    if(k==0 && rng.Next()<.42f){
                        id=27+(int)(rng.Next()*9);
                        size=(.32f+.58f*rnd)*(.72f+.53f*shade);
                    }else{
                        id=21+(int)(rng.Next()*6);
                        size=(.175f+.39f*rnd)*(.62f+.56f*shade);
                    }
                }else {
                    // Clustered gravel sheds toward the wind. Local desert
                    // pavement is mostly flat chips, with occasional boulders.
                    bool chip=k>0?rng.Next()<.69f:rng.Next()<.26f;
                    id=chip?10+(int)(rng.Next()*11):(int)(rng.Next()*10);
                    if(k==0){
                        size=(.126f+.37f*rnd*rnd)*(.62f+.62f*shade);
                        if(rnd>.967f&&margin>5)size*=1.89f;
                    }else size=.027f+.124f*rnd*rnd;
                    size*=.69f+.31f*Clamp01(margin*.7f);
                    if(chip)ang=36+82*r2;
                }
                Place(tile,x,z,id,size,ang,margin,.84f+.32f*rng.Next());
            }
        }
        // A continuous band of small aggregate along traffic edges. Keep
        // irregular spacing, independent of the broad habitat cell pattern.
        if(Abs(Verge(x0+6,z0+6))>10)return;
        for(int i=0;i<151;i++){
            float x=x0+rng.Next()*Cell,z=z0+rng.Next()*Cell;
            float m=Verge(x,z);
            if(m<.33f||m>2.7f||m>.9f+2*rng.Next())continue;
            float h=rng.Next();
            Place(tile,x,z,(int)(rng.Next()*21),.03f+.101f*h*h,rng.Next()*360,m,.9f);
        }
    }
    void Flush(int b,Camera view,bool shaded){
        int count=counts[b];if(count==0)return;
        var cast=(shaded&&b%3<2)?ShadowCastingMode.On:ShadowCastingMode.Off;
        Graphics.DrawMeshInstanced(shapes[b],0,finish,batches[b],count,null,cast,true,MainLayer,null,LightProbeUsage.Off);
        counts[b]=0;Calls++;
    }
    public void Draw(Camera view,int phase,int tier,Vector3 vehicle,Quaternion rotation,float kmh,string mode){
        Instances=Calls=0;
        if(disposed||!finish||!view)return;
        DustFrame(view,phase,tier,vehicle,rotation,kmh,mode);
        Vector3 eye=view.transform.position;
        float f=tier==0?.49f:tier==1?.68f:tier==2?.86f:1f;
        float limit=Clip*f;
        if(eye.y>limit+13||Abs(eye.x)>1180||Abs(eye.z)>1180)return;
        GeometryUtility.CalculateFrustumPlanes(view,planes);
        int x0=FloorToInt(eye.x/Cell),z0=FloorToInt(eye.z/Cell);
        int radius=CeilToInt(limit/Cell)+1;
        bool shaded=phase!=2&&tier>0;
        for(int v=z0-radius;v<=z0+radius;v++)
        for(int u=x0-radius;u<=x0+radius;u++){
            Vector3 c=new Vector3(u*Cell+6,1,v*Cell+6);
            if(Abs(c.x)>1060||Abs(c.z)>1060)continue;
            Bounds box=new Bounds(c,new Vector3(19,21,19));
            float d2=box.SqrDistance(eye);
            if(d2>limit*limit||!GeometryUtility.TestPlanesAABB(planes,box))continue;
            int key=(u+2500)%Window+Window*((v+2500)%Window);
            Tile tile=cache[key]??(cache[key]=new Tile());
            if(tile.x!=u||tile.z!=v)SeedCell(tile,u,v);
            for(int i=0;i<tile.count;i++){
                ref Clast o=ref tile.items[i];
                float cutoff=o.limit*f;
                float ds=(o.origin-eye).sqrMagnitude;
                if(ds>cutoff*cutoff)continue;
                float size=o.size;
                float d=Sqrt(ds);
                float near=size*(o.id>=27?9:22)*f*(o.lod==0?1.17f:1);
                float mid=size*(o.id>=27?31:61)*f*(o.lod<=1?1.17f:1);
                int lod=d<near&&tier>0?0:d<mid?1:2;
                o.lod=(byte)lod;
                // Thin out at the visibility boundary. All growth is from
                // the root so no specimen drops through a slope.
                Matrix4x4 m=o.world;
                if(d>cutoff*.77f){
                    float shrink=Clamp01((cutoff-d)/(.23f*cutoff));
                    if(shrink<.06f)continue;
                    shrink=shrink*shrink*(3-2*shrink);
                    for(int j=0;j<3;j++){m[j,0]*=shrink;m[j,1]*=shrink;m[j,2]*=shrink;}
                }
                int index=o.id*3+lod;
                batches[index][counts[index]++]=m;Instances++;
                if(counts[index]==Capacity)Flush(index,view,shaded);
            }
        }
        for(int b=0;b<counts.Length;b++)Flush(b,view,shaded);
    }
    const int Puffs=44;
    Mesh wake;
    readonly Vector4[] history=new Vector4[Puffs],drift=new Vector4[Puffs];
    Vector3 last; string lastVehicle;
    float next;int cursor;
    static readonly int Trail=Shader.PropertyToID("_DustHistory"),Motion=Shader.PropertyToID("_DustMotion");
    void InitDust(){
        wake=new Mesh{name="Wheel wake | drifting fines"};
        Vector3[] v=new Vector3[Puffs*4];int[] indices=new int[Puffs*6];
        for(int i=0;i<Puffs;i++){
            int k=i*4;
            v[k]=new Vector3(-1,-1,i);v[k+1]=new Vector3(-1,1,i);
            v[k+2]=new Vector3(1,1,i);v[k+3]=new Vector3(1,-1,i);
            indices[i*6]=indices[i*6+3]=k;indices[i*6+1]=k+1;
            indices[i*6+2]=indices[i*6+4]=k+2;indices[i*6+5]=k+3;
            history[i].w=-100;
        }
        wake.vertices=v;wake.triangles=indices;
        wake.bounds=new Bounds(Vector3.zero,new Vector3(48,12,48));wake.UploadMeshData(true);
    }
    void DustFrame(Camera view,int phase,int tier,Vector3 p,Quaternion rotation,float speed,string mode){
        if(!dust)return;
        float now=Time.time;
        if(lastVehicle!=Vehicle||(last-p).sqrMagnitude>64||mode=="repair"||mode=="work"){
            for(int i=0;i<Puffs;i++)history[i].w=-100;
            next=now;lastVehicle=Vehicle;
        }
        last=p;
        if(tier==0 || phase==2 || mode=="repair" || mode=="work" || (view.transform.position-p).sqrMagnitude>4900)return;
        if(speed>4.5f&&now>=next){
            bool truck=Vehicle=="CAR_001",bot=Vehicle=="CAR_003";
            float half=bot?.283f:truck?.91f:.796f;
            float rear=bot?.256f:truck?1.94f:1.53f;
            for(int j=-1;j<=1;j+=2){
                float dot=SmoothStep(0,1,InverseLerp(4.5f,46,speed));
                Vector3 q=p+rotation*new Vector3(j*half,0,-rear-.06f);
                history[cursor]=new Vector4(q.x,.086f,q.z,now);
                var impulse=rotation*new Vector3(j*(.26f+.36f*dot),0,.36f*dot);
                drift[cursor]=new Vector4(impulse.x,impulse.z,dot,j);
                cursor=(cursor+1)%Puffs;
            }
            next=now+Clamp(.53f/(speed*.27778f),.041f,.115f);
        }
        if(now-history[(cursor+Puffs-1)%Puffs].w>1.12f)return;
        dust.SetVectorArray(Trail,history);dust.SetVectorArray(Motion,drift);
        Graphics.DrawMesh(wake,Matrix4x4.Translate(p),dust,MainLayer,null,0,null,ShadowCastingMode.Off,false,null,LightProbeUsage.Off);
        Calls++;
    }
    public void Dispose(){
        if(disposed)return;disposed=true;
        foreach(Mesh m in shapes)if(m)Object.Destroy(m);
        if(mineral)Object.Destroy(mineral);
        if(finish)Object.Destroy(finish);
        if(dust)Object.Destroy(dust);
        if(wake)Object.Destroy(wake);
    }
 }
}
