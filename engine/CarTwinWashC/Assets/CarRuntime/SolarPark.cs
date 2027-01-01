using UnityEngine;
using UnityEngine.Rendering;
using System.Collections.Generic;
using System.IO;
using static UnityEngine.Mathf;
namespace CarTwin.Runtime {
 internal sealed class SolarPark {
    readonly ElectricalWorks works;
    public readonly HeliosStation Optics;
    readonly SolsticeGI gi;
    readonly SolsticeFinish finishes;
    readonly SolsticeLights lights;
    readonly SolsticeVolume volume;
    readonly SolsticeTerrain terrain;
    readonly SolsticeScatter scatter;
    public int Phase;
    public float Power=1;
    public bool Facilities=true;
    public int BeamCount => volume.Active;
    public void Reflect(PictureOptions options) {
        // One planar target. Keep the explicit work / glint views on the west
        // mirror. In free driving devote it to the closer front-facing bay.
        int id=DriveDSite.WashId;
        if(Mode=="repair") id=DriveDSite.RepairId;
        else if(DriveDStations && Mode=="normal"){
            Vector3 eye=view.transform.position;
            Vector3 e=eye-DriveDSite.Repair-Axle,w=eye-DriveDSite.Wash-Axle;
            if(e.sqrMagnitude<w.sqrMagnitude && Vector3.Dot(e,poses[DriveDSite.RepairId].MultiplyVector(Vector3.up))>.8f)
                id=DriveDSite.RepairId;
        }
        Optics.Reflect(view,poses[id],options,TrialMode);
    }
    public readonly ServiceRig Arm;
    internal readonly WashCEffects Wash;
    readonly Camera view;
    readonly Material strip,halo;
    readonly GameObject path;
    readonly DriveDBayGuide routeGuide;
    readonly Texture2D mask;
    readonly Plane[] planes=new Plane[6];
    readonly Mesh[,] meshes=new Mesh[3,2];
    const int Capacity=480;
    readonly Matrix4x4[][] buckets=new Matrix4x4[6][];
    readonly int[] count=new int[3];
    readonly Matrix4x4[] poses,stems;
    readonly Vector3[] centres;
    readonly byte[] last;
    readonly Mesh glow;
    readonly List<Tile> tiles=new List<Tile>();
    static readonly Vector3 Aim=new Vector3(0,232,0);
    static readonly Vector3 Axle=Vector3.up*3.50f;
    public static readonly Vector3 Trial=DriveDSite.Wash;
    internal bool DriveDStations;
    internal bool FlowFVisual;
    internal bool DriveDRepairClearance;
    internal int BayFlags {
        get {
            bool level=DriveDRepairClearance || Mode=="repair";
            bool face=DriveDStations && TrialMode!="glint";
            return (face || TrialMode=="work" ? DriveDSite.West : 0) |
                   (level ? DriveDSite.East|DriveDSite.Level : face ? DriveDSite.East : 0);
        }
    }
    internal int MirrorCount => centres.Length;
    internal Vector3 MirrorCentre(int index) => centres[index];
    public int Instances,Calls;
    public string Mode="normal",Vehicle="CAR_002";
    // Only the selected heliostat waits for the physical arm to clear.
    // User camera, navigation and the rest of the field remain independent.
    internal bool WashClearance,WashGlint;
    internal string TrialMode => WashGlint && Mode=="work" && !WashClearance ? "glint" :
        Mode=="work" || WashClearance ?
        (Vehicle=="CAR_001" ? "work" : "normal") : Mode;
    public StationRoute Route=>null;
    public bool Guide=true;
    bool dark,ready;
    Vector3 previousSun;
    int previousFlags=-1;
    class Tile { public Bounds bounds; public List<int> ids=new List<int>(128); }
    public SolarPark(Transform site,Camera camera,Material ground) {
        view=camera;
        works=new ElectricalWorks();Arm=new ServiceRig(works.Surface);
        var data=Resources.Load<TextAsset>("Works/HeliostatPlan");
        using(var mem=new MemoryStream(data.bytes))
        using(var r=new BinaryReader(mem)) {
            if(r.ReadInt32()!=0x43535031)throw new InvalidDataException("Missing CSP1 field");
            int n=r.ReadInt32();centres=new Vector3[n];poses=new Matrix4x4[n];stems=new Matrix4x4[n];last=new byte[n];
            var bins=new Dictionary<int,Tile>();
            for(int j=0;j<n;j++) {
                var p=DriveDSite.Position(j,new Vector3(r.ReadSingle(),0,r.ReadSingle()));
                centres[j]=p;stems[j]=Matrix4x4.Translate(p);last[j]=2;
                int x=FloorToInt(p.x/96),z=FloorToInt(p.z/96);
                int key=x+z*48;
                if(!bins.TryGetValue(key,out Tile tile)){
                    tile=new Tile{bounds=new Bounds(new Vector3((x+.5f)*96,3.5f,(z+.5f)*96),new Vector3(107,12,107))};
                    bins.Add(key,tile);tiles.Add(tile);
                }
                tile.ids.Add(j);
            }
            mask=new Texture2D(2,2,TextureFormat.RGBA32,true,true){wrapMode=TextureWrapMode.Clamp,filterMode=FilterMode.Trilinear};
            if(!mask.LoadImage(r.ReadBytes((int)(mem.Length-mem.Position)),true))throw new InvalidDataException("Visibility atlas");
            ground.SetTexture("_FarmPlan",mask);
        }
        Resources.UnloadAsset(data);
        Optics=new HeliosStation(centres,this);
        Optics.MirrorTower(works.TowerHero,works.Surface);
        gi=new SolsticeGI();
        finishes=new SolsticeFinish();
        terrain=new SolsticeTerrain(site,ground,centres);
        lights=new SolsticeLights(site);
        scatter=new SolsticeScatter(site,centres,terrain);
        volume=new SolsticeVolume(centres);
        for(int j=0;j<2;j++){
            string name=j==0?"base":"dish";
            data=Resources.Load<TextAsset>("Works/"+name);
            if(!data)throw new InvalidDataException("Missing Works mesh "+name);
            try{
                var pack=new ElectricalWorks.Batch.Packed(data,0x33415650u);
                for(int k=0;k<3;k++)meshes[k,j]=pack.Read(name+k);
                pack.End(name);
            }catch{
                foreach(var mesh in meshes)if(mesh)Object.Destroy(mesh);
                throw;
            }finally{Resources.UnloadAsset(data);}
        }
        for(int k=0;k<6;k++)buckets[k]=new Matrix4x4[Capacity];
        strip=new Material(Resources.Load<Material>("StationGuide"));
        var g=new Geometry();
        g.Grid(strip,1800,1,(u,v)=>{
            float theta=u*2*PI,radius=180+(v-.5f)*.56f;
            return new Vector3(-Sin(theta)*radius,.014f,-Cos(theta)*radius);
        },Vector3.up);
        path=g.Bake("Ring 01 | local route",site).gameObject;
        path.layer=26;
        routeGuide=new DriveDBayGuide(path,strip);
        strip.SetFloat("_Length",360*PI);
        halo=new Material(Resources.Load<Material>("SaltHalo"));
        glow=new Mesh{name="Solar receiver glare"};
        glow.vertices=new[]{new Vector3(-1,-1,0),new Vector3(1,-1,0),new Vector3(1,1,0),new Vector3(-1,1,0)};
        glow.triangles=new[]{0,1,2,2,3,0};
        glow.bounds=new Bounds(Vector3.zero,Vector3.one*160);
        Wash=new WashCEffects();
        Debug.Log("[CSP] heliostats "+poses.Length+" / groups "+tiles.Count);
    }
    public void Lighting(bool night) {
        dark=night;ready=false;works.Lighting(night);strip.SetFloat("_Night",night?1:0);
    }
    // The mirror normal bisects incoming sunlight (toward sun) and the direction to the receiver.
    void Orient(){
        Vector3 sun=RenderSettings.sun?-RenderSettings.sun.transform.forward:new Vector3(.69f,1,-1.04f).normalized;
        bool moved=!ready||(sun-previousSun).sqrMagnitude>.000001f;
        int flags=BayFlags;
        if(!moved&&previousFlags==flags)return;
        int limit=moved?poses.Length:2;
        for(int j=0;j<limit;j++){
            int i=moved?j:(j==0?DriveDSite.WashId:DriveDSite.RepairId);
            var pivot=centres[i]+Axle;
            var n=DriveDSite.Normal(i,flags,centres[i],sun,dark);
            Quaternion q;
            // Use projected horizontal bearing to keep the transverse axis level.
            Vector3 right=new Vector3(-n.z,0,n.x);
            q=right.sqrMagnitude<1e-9f?Quaternion.identity:Quaternion.LookRotation(Vector3.Cross(right,n),n);
            poses[i]=Matrix4x4.TRS(pivot-q*Axle,q,Vector3.one);
        }
        previousFlags=flags;previousSun=sun;ready=true;
    }
    void Flush(int level,bool instanced) {
        int n=count[level];if(n<1)return;
        for(int part=0;part<2;part++){
            var b=buckets[level*2+part];var mesh=meshes[level,part];
            if(instanced)
                Graphics.DrawMeshInstanced(mesh,0,works.Surface,b,n,null,level==2?ShadowCastingMode.Off:ShadowCastingMode.On,true,level==2?26:0,null,LightProbeUsage.Off);
            else for(int i=0;i<n;i++)Graphics.DrawMesh(mesh,b[i],works.Surface,level==2?26:0);
            Calls++;
        }
        count[level]=0;
    }
    // Fill the existing level-2 buffers in exactly the normal iteration
    // order. Keep the hysteresis history in sync for the return trip.
    void QueueFar(List<int> ids,bool instanced){
        var baseBatch=buckets[4];
        var dishBatch=buckets[5];
        int size=ids.Count,k=0;
        while(k<size){
            int j=count[2],end=Min(Capacity,j+size-k);
            for(;j<end;j++){
                int id=ids[k++];
                last[id]=2;
                baseBatch[j]=stems[id];
                dishBatch[j]=poses[id];
            }
            count[2]=end;
            if(end==Capacity)Flush(2,instanced);
        }
        Instances+=size;
    }
    public void Draw(int tier,Transform vehicle,float kmh){
        bool displayGuide=Guide && !FlowFVisual && (DriveDStations ? Mode=="normal" : Mode!="film");
        routeGuide.Show(DriveDStations,displayGuide,Vehicle);
        Orient();Instances=Calls=0;
        terrain.Draw(view,tier);
        scatter.Vehicle=Vehicle;
        scatter.Draw(view,Phase,tier,vehicle.position,vehicle.rotation,kmh,Mode);
        lights.Draw(view,Phase,tier,Mode,Facilities);
        volume.Draw(view,tier,Phase,Power);
        Instances+=scatter.Instances+lights.Instances;
        Calls+=scatter.Calls+lights.DrawCalls+(volume.Active>0?1:0);
        var eye=view.transform.position;
        GeometryUtility.CalculateFrustumPlanes(view,planes);
        bool instanced=SystemInfo.supportsInstancing;
        float nd=6.2f+tier*1.35f,md=30+tier*14;
        float near2=nd*nd,mid2=md*md,far2=mid2*1.5f;
        bool macro=Mode=="detail"||Mode=="back"||Mode=="work"||Mode=="glint";
        int special=Mode=="repair" || FlowFVisual ? DriveDSite.RepairId:macro?DriveDSite.WashId:-1;
        foreach(var group in tiles){
            float lower2=group.bounds.SqrDistance(eye);
            if(lower2>1600 && !GeometryUtility.TestPlanesAABB(planes,group.bounds))continue;
            // The 107 m box encloses the axles of its 96 m cell. Outside
            // 1.5*mid² even the 1.18*mid² return band and 24 m bays are
            // beyond range. Preserve every forced dish in the ordinary loop.
            // IDs are appended in ascending order. A range hit is conservative.
            var ids=group.ids;
            if(lower2>far2 && (special<ids[0] || special>ids[ids.Count-1])){
                QueueFar(ids,instanced);
                continue;
            }
            bool far=lower2>far2&&!macro;
            foreach(int i in group.ids){
                if(i==DriveDSite.RepairId && (Mode=="repair" || FlowFVisual)){
                    Graphics.DrawMesh(meshes[0,1],poses[i],works.Surface,0,null,0,null,
                        ShadowCastingMode.On,true,null,LightProbeUsage.Off);
                    Instances++;Calls++;continue;
                }
                int l=2;
                if(!far) {
                    float d=(eye-centres[i]-Axle).sqrMagnitude;
                    bool bay=i==DriveDSite.WashId || i==DriveDSite.RepairId;
                    l=(i==DriveDSite.WashId&&macro)||(bay&&DriveDStations&&d<24f*24f)||
                        d<near2*(last[i]==0?1.18f:1)?0:d<mid2*(last[i]<2?1.18f:1)?1:2;
                }
                last[i]=(byte)l;
                int j=count[l]++;
                buckets[2*l][j]=stems[i];buckets[2*l+1][j]=poses[i];
                if(count[l]==Capacity)Flush(l,instanced);
                Instances++;
            }
        }
        for(int j=0;j<3;j++)Flush(j,instanced);
        works.Draw(eye,planes,tier,Mode);Instances+=works.Instances;Calls+=works.Calls;
        if(!dark){
            Vector3 v=eye-Aim;
            if(v.sqrMagnitude>225){
                Graphics.DrawMesh(glow,Matrix4x4.TRS(Aim+v.normalized*11,Quaternion.LookRotation(v),Vector3.one),halo,0,null,0,null,ShadowCastingMode.Off,false,null,LightProbeUsage.Off);
                Calls++;
            }
        }
    }
    public void Dispose(){
        routeGuide.Dispose();
        if(path)Object.Destroy(path.GetComponent<MeshFilter>().sharedMesh);
        foreach(var mesh in meshes)if(mesh)Object.Destroy(mesh);
        Object.Destroy(glow);Object.Destroy(halo);Object.Destroy(mask);Object.Destroy(strip);Arm.Dispose();works.Dispose();Optics.Dispose();
        Wash?.Dispose();
        volume.Dispose();scatter.Dispose();lights.Dispose();terrain.Dispose();finishes.Dispose();gi.Dispose();
    }
 }
}

