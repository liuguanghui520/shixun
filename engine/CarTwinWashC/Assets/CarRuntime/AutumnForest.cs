using System.Collections.Generic;
using System.IO;
using System.Text;
using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // Each species owns one set of shared local meshes. Only matrices enter the
    // per-frame visible lists. World units and stationing match TestField.Point.
    internal sealed partial class AutumnForest
    {
        sealed class Part
        {
            public Mesh mesh;
            public Material surface;
        }

        struct Site
        {
            public Matrix4x4 matrix;
            public Bounds bounds;
            public float rank;
            public byte lastLod;
        }

        sealed class Species
        {
            public readonly List<Site> sites=new List<Site>();
            public readonly List<Part> parts=new List<Part>();
            public Species mid,distant,close;
            public int visible;
            public readonly Matrix4x4[] batch=new Matrix4x4[256];
            public readonly List<Cell> cells=new List<Cell>();
            public Bounds local;
            public bool tree,canCast=true;
            public Vector3[] shoots;
            public bool settle,lightweight;
            public float range;
        }

        readonly Dictionary<string,Species> library=new Dictionary<string,Species>();
        readonly List<Texture2D> maps=new List<Texture2D>();
        readonly Plane[] planes=new Plane[6];
        sealed class Cell
        {
            public Bounds bounds;
            public readonly List<Site> sites=new List<Site>();
        }
        readonly Dictionary<string,List<string>> variants=new Dictionary<string,List<string>>();
        static readonly string[] Trees={"maple","spire","arch","silver","twins","copper"};
        System.Random random=new System.Random(204911);
        public int DrawCalls {get;private set;}
        public int InstanceCount {get;private set;}
        const int N=512;
        Color32[] crowns=new Color32[N*N];
        Texture2D canopy;
        float Pick(float a=0,float b=1) => a+(float)random.NextDouble()*(b-a);

        public AutumnForest()
        {
            var bytes=Resources.Load<TextAsset>("Autumn/Flora");
            if(!bytes) throw new InvalidDataException("Missing Autumn/Flora");
            using(var input=new BinaryReader(new MemoryStream(bytes.bytes,false))) Read(input);
            Resources.UnloadAsset(bytes);
            foreach(var key in Trees)
            {
                Species full=library[key];
                full.mid=library[key+"@1"];
                full.distant=library[key+"@2"];
                full.distant.canCast=false;
            }
            AddGeometry();
            Plant();
            BakeHabitat();
            GrowUnderstorey();
            Meadow();
            Partition();
            canopy=new Texture2D(N,N,TextureFormat.RGBA32,true,true) {
                name="Autumn | crown radiance and coverage",wrapMode=TextureWrapMode.Clamp,
                filterMode=FilterMode.Trilinear
            };
            canopy.SetPixels32(crowns);
            canopy.Apply(true,true);
            crowns=null;
            Shader.SetGlobalTexture("_AutumnCrownMap",canopy);
        }

        static int Size(BinaryReader input,int max)
        {
            int n=input.ReadInt32();
            if(n<0 || n>max) throw new InvalidDataException("Invalid flora count: "+n);
            return n;
        }

        void Read(BinaryReader input)
        {
            int tag=input.ReadInt32();
            bool paired=tag==0x41555433;
            if(!paired && tag!=0x41555432) throw new InvalidDataException("Invalid autumn pack");
            int count=Size(input,128);
            for(int i=0;i<count;i++)
            {
                maps.Add(Decode(input,false));
                details.Add(paired?Decode(input,true):null);
            }
            Debug.Log("[Grove2] AUT"+(paired?3:2)+" texture pairs "+count);
            var template=Resources.Load<Material>("AutumnFlora");
            int models=Size(input,64);
            for(int i=0;i<models;i++)
            {
                string name=Encoding.ASCII.GetString(input.ReadBytes(Size(input,80)));
                var species=new Species();
                library.Add(name,species);
                string family=name.Split('-')[0];
                if(family!=name)
                {
                    if(!variants.TryGetValue(family,out var choices))
                        variants.Add(family,choices=new List<string>());
                    choices.Add(name);
                }
                int parts=Size(input,32);
                for(int j=0;j<parts;j++)
                {
                    int texture=input.ReadInt32(), kind=Size(input,2);
                    if(texture < -1 || texture>=count) throw new InvalidDataException("Invalid texture index");
                    int nv=Size(input,65535), ni=Size(input,1500000);
                    var low=new Vector3(input.ReadSingle(),input.ReadSingle(),input.ReadSingle());
                    var unit=new Vector3(input.ReadSingle(),input.ReadSingle(),input.ReadSingle());
                    var xyz=new Vector3[nv]; var normals=new Vector3[nv];
                    var uv=new Vector2[nv]; var colors=new Color32[nv];
                    for(int k=0;k<nv;k++)
                    {
                        xyz[k]=low+new Vector3(input.ReadUInt16()*unit.x,input.ReadUInt16()*unit.y,input.ReadUInt16()*unit.z);
                        float x=(input.ReadByte()-128)/127f, y=(input.ReadByte()-128)/127f;
                        float z=1-Abs(x)-Abs(y);
                        normals[k]=new Vector3(x-Sign(x)*Max(-z,0),y-Sign(y)*Max(-z,0),z).normalized;
                        colors[k]=new Color32(input.ReadByte(),input.ReadByte(),input.ReadByte(),input.ReadByte());
                        if(texture>=0) uv[k]=new Vector2(input.ReadSingle(),input.ReadSingle());
                    }
                    int[] triangles=new int[ni];
                    for(int k=0;k<ni;k++) triangles[k]=input.ReadUInt16();
                    var mesh=new Mesh { name="Golden Autumn | "+name,
                        indexFormat=nv>65535?IndexFormat.UInt32:IndexFormat.UInt16 };
                    mesh.vertices=xyz;
                    mesh.normals=normals;
                    mesh.uv=uv;
                    mesh.colors32=colors;
                    mesh.triangles=triangles;
                    if(kind==1 && !name.Contains("@"))
                    {
                        StampSamples(species,xyz);
                        if(texture>=0 && corrected.Add(texture)) PreserveCoverage(maps[texture]);
                    }
                    if(texture>=0 && details[texture]!=null && !name.Contains("@"))
                        mesh.RecalculateTangents();
                    mesh.RecalculateBounds();
                    if(j==0) species.local=mesh.bounds;
                    else species.local.Encapsulate(mesh.bounds);
                    mesh.UploadMeshData(true);
                    var surface=new Material(template) {name=name+" | "+kind,enableInstancing=true};
                    surface.SetTexture("_MainTex",texture<0?Texture2D.whiteTexture:maps[texture]);
                    surface.SetFloat("_Kind",kind);
                    surface.SetFloat("_Cutoff",.38f);
                    if(texture>=0 && details[texture]!=null && !name.Contains("@"))
                    {
                        surface.SetTexture("_MicroMap",details[texture]);
                        surface.SetFloat("_SurfaceClass",kind==1?2:kind==2?3:1);
                    }
                    species.tree|=kind==1;
                    species.parts.Add(new Part {mesh=mesh,surface=surface});
                }
                species.range=species.tree?218:family=="gold"?27:family=="sward"||family=="twig"||family=="gravel"?18:
                    family=="bush"||family=="sapling"?40:31;
            }
            for(int t=0;t<maps.Count;t++) if(maps[t].isReadable) maps[t].Apply(false,true);
            if(input.BaseStream.Position!=input.BaseStream.Length) throw new InvalidDataException("Trailing flora bytes");
        }

        // Top-down irradiance footprint of the same planted trees. Projected
        // at several heights by the coat/glass shaders, never used as scenery.
        void Crown(string name,Vector3 p,float radius)
        {
            const float rho=N/320f;
            float x0=N*.5f+p.x*rho,z0=N*.5f+p.z*rho,r=radius*rho;
            float value=Pick(.62f,1);
            Color c=(name=="copper"?new Color(.79f,.19f,.033f):name=="silver"||name=="twins"?
                new Color(.96f,.61f,.107f):new Color(.98f,.42f,.033f))*value;
            for(int z=Max(0,FloorToInt(z0-r));z<=Min(N-1,CeilToInt(z0+r));z++)
            for(int x=Max(0,FloorToInt(x0-r));x<=Min(N-1,CeilToInt(x0+r));x++)
            {
                float d=Vector2.Distance(new Vector2(x,z),new Vector2(x0,z0))/r;
                float coverage=Clamp01((1-d)*3.4f+Pick(-.35f,.19f));
                if(coverage*255<=crowns[x+N*z].a) continue;
                Color col=c*Pick(.29f,1.0f);
                col.a=coverage;
                crowns[x+N*z]=col;
            }
        }

        void Place(string name, Vector3 p, float scale,float yaw)
        {
            if(variants.TryGetValue(name,out var choices)) name=choices[random.Next(choices.Count)];
            if(!library.TryGetValue(name,out var s)) return;
            p.y=AutumnLand.Height(p.x,p.z);
            if(s.tree) p.y-=.075f;
            float w=scale*Pick(.83f,1.19f);
            Quaternion rotation=Quaternion.Euler(s.tree?Pick(-4,4):0,yaw,s.tree?Pick(-4,4):0);
            if(s.settle)
            {
                Vector3 slope=new Vector3(AutumnLand.Height(p.x-.5f,p.z)-AutumnLand.Height(p.x+.5f,p.z),
                    1,AutumnLand.Height(p.x,p.z-.5f)-AutumnLand.Height(p.x,p.z+.5f));
                rotation=Quaternion.FromToRotation(Vector3.up,slope.normalized)*rotation;
            }
            var m=Matrix4x4.TRS(p,rotation,new Vector3(w,scale,scale*Pick(.88f,1.14f)));
            var size=s.local.size;
            float width=Max(size.x,size.z)*Max(scale,w)*1.45f+.35f;
            var bounds=new Bounds(m.MultiplyPoint3x4(s.local.center),new Vector3(width,size.y*scale+.55f,width));
            s.sites.Add(new Site {matrix=m,bounds=bounds,rank=Pick()});
            if(s.tree)
            {
                Crown(name,bounds.center,Max(size.x,size.z)*w*.55f);
                RecordTree(name,s,m,p,scale);
            }
        }

        void Plant()
        {
            const float lap=TestField.Lap;
            var trunks=new List<Vector3>();
            // The valley opens east of the return straight. Break up the
            // enclosed side into irregular stands, with clear sight lines.
            for(int row=0;row<6;row++)
            for(int side=-1;side<=1;side+=2)
            {
                if(side==1 && row>=3) continue;
                for(float s=Pick(0,6);s<lap;s+=Pick(5.5f,11.3f)+row*.45f)
                {
                    var centre=TestField.Point(s,out float yaw,out _);
                    var right=Quaternion.Euler(0,yaw,0)*Vector3.right;
                    float half=s-lap*.5f;
                    bool meadow=half>34 && half<99 && side<0;
                    bool old=half>=124;
                    if(side<0 && half>0 && half<124)
                    {
                        float window=Window(half);
                        if(Pick()<window*(row==0?.99f:.86f)) continue;
                    }
                    if(row==0 && ((s>102 && s<126) || (s>166 && s<189)) && side<0) continue;
                    float offset=Pick(6.9f,10.6f)+row*Pick(6.4f,9.2f);
                    if(side>0 && offset>34) continue;
                    var pos=centre+right*(offset*side);
                    bool close=false;
                    foreach(var a in trunks) if((a-pos).sqrMagnitude<30){close=true;break;}
                    if(close) continue;
                    trunks.Add(pos);
                    float t=Pick();
                    string species=meadow?(t<.71f?"silver":"copper"):old?
                        (t<.54f?"copper":t<.69f?"silver":"maple"):
                        (t<.60f?"maple":t<.88f?"silver":"copper");
                    if(species=="maple" && row==0 && Pick()<.44f) species="arch";
                    else if(species=="maple" && Pick()<.46f) species="spire";
                    else if(species=="silver" && Pick()<.42f) species="twins";
                    float direction=species=="arch"?yaw+(side>0?180:0)+Pick(-26,26):Pick(0,360);
                    Place(species,pos,Pick(.78f,1.16f)*(row>2?1.13f:1),direction);
                }
            }
            // Expand through the valley, with mixed glades and a protected
            // view across the pasture. Keep all new trunks off the road.
            for(int attempt=0;attempt<8200 && trunks.Count<1120;attempt++)
            {
                float x=Pick(-147,147),z=Pick(-149,149);
                if(x*x+z*z>142*142) continue;
                float end=Max(0,Abs(z)-TestField.Half);
                float d=Abs(Sqrt(x*x+end*end)-TestField.Radius);
                if(d<12) continue;
                float clearing=PerlinNoise(x*.037f+62,z*.037f+28);
                if(clearing<.29f || (x>45 && x<102 && Window(62-z)>.28f)) continue;
                var p=new Vector3(x,0,z);
                float clearance=clearing<.42f?51:26;
                bool crowded=false;
                foreach(var a in trunks) if((a-p).sqrMagnitude<clearance){crowded=true;break;}
                if(crowded) continue;
                trunks.Add(p);
                float phase=PerlinNoise(10+x*.032f,30+z*.032f);
                string name=phase<.32f?(Pick()<.55f?"silver":"twins"):phase>.64f?"copper":
                    Trees[random.Next(Trees.Length)];
                Place(name,p,Pick(.68f,1.27f)*(clearing+.55f),Pick(0,360));
            }
            // Isolated birch groups frame the open meadow instead of blocking it.
            foreach(float z in new float[] {46,-1,-46})
            {
                float x=Pick(55,69);
                Place("silver",new Vector3(x,0,z),Pick(.78f,1.1f),Pick(0,360));
                Place("silver",new Vector3(x+4,0,z+3.5f),Pick(.62f,.84f),Pick(0,360));
                Place("copper",new Vector3(x+9,0,z-7),Pick(.72f,1.21f),Pick(0,360));
            }
            random=new System.Random(205317);
            for(int side=-1;side<=1;side+=2)
            for(float s=0;s<lap;s+=Pick(1.05f,2.9f))
            {
                var origin=TestField.Point(s,out float yaw,out _);
                var along=Quaternion.Euler(0,yaw,0);
                bool meadow=side<0 && s>lap*.5f && s<lap*.5f+124;
                void Patch(string what,float inner,float outer,float lo,float hi)
                {
                    var p=origin+along*new Vector3(side*Pick(inner,outer),0,Pick(-1.7f,1.7f));
                    Place(what,p,Pick(lo,hi),Pick(0,360));
                }
                Patch("sward",4.63f,6.45f,.74f,1.65f);
                if(Pick()<.5f) Patch("gravel",4.68f,5.66f,.44f,.96f);
                int tufts=meadow?6:Pick()<.6f?4:1;
                for(int i=0;i<tufts;i++) Patch("gold",5.08f,meadow?15.8f:8.55f,.35f,meadow?1.37f:.96f);
                if(Pick()<.28f) Patch("rock",6.0f,11.65f,.37f,1.42f);
                if(meadow && Window(s-lap*.5f)>.56f)
                {
                    if(Pick()<.45f) Patch("fern",6.3f,12,.53f,.84f);
                    if(Pick()<.42f) Patch("bush",10.25f,16.05f,.45f,.82f);
                    continue;
                }
                if(Pick()<.63f) Patch("bush",7.3f,14.55f,.73f,2.1f);
                if(Pick()<.52f) Patch("fern",5.85f,9.22f,.55f,1.39f);
                if(Pick()<.36f) Patch("sapling",7.08f,13.2f,.79f,1.75f);
                if(Pick()<.19f) Patch("stump",6.6f,11,.56f,1.36f);
                if(Pick()<.10f) Patch("log",7.57f,12.8f,.6f,1.09f);
                if(Pick()<.25f) Patch("twig",5.45f,8,.54f,1.06f);
            }
            Debug.Log("[Autumn] 6 trees x 3 LOD, "+(library.Count-18)+" understory variants, "+(trunks.Count+9)+" trees");
        }

        // Broad beds of bent ribbon grass fill the spaces between the much
        // finer seed heads. Taper the mesh at the tips, anchor its roots.
        void Meadow()
        {
            var species=new Species {range=55,lightweight=true,canCast=false,settle=true};
            var vertices=new List<Vector3>();
            var normals=new List<Vector3>();
            var colors=new List<Color32>();
            var triangles=new List<int>();
            for(int n=0;n<155;n++)
            {
                float theta=Pick(0,Geometry.Tau);
                float r=Pick(.025f,.91f);
                var root=new Vector3(Cos(theta)*r,-.049f,Sin(theta)*r);
                var side=Quaternion.Euler(0,Pick(0,360),0)*Vector3.right;
                var tip=root*.315f+Vector3.up*Pick(.16f,.46f)+new Vector3(-.1f,0,.04f);
                var normal=(Vector3.Cross(side,tip).normalized+Vector3.up*1.04f).normalized;
                var blade=side*Pick(.005f,.018f);
                Color tint=Color.Lerp(new Color(.105f,.115f,.026f),new Color(.69f,.423f,.109f),Pick());
                int first=vertices.Count;
                void Add(Vector3 p,float factor,float bend)
                {
                    vertices.Add(p);
                    normals.Add(normal);
                    Color c=tint*factor;
                    c.a=bend;
                    colors.Add(c);
                }
                Add(root-blade,.25f,0);
                Add(root+blade,.25f,0);
                var mid=root+new Vector3(tip.x*.22f,tip.y*.56f,tip.z*.22f);
                Add(mid-.64f*blade,.78f,.29f);
                Add(mid+.64f*blade,.78f,.29f);
                Add(root+tip,1.24f,.88f);
                triangles.AddRange(new int[]{first,first+1,first+2,first+2,first+1,first+3,first+2,first+3,first+4});
            }
            var blades=new Mesh {name="Meadow | wind bent grasses"};
            blades.SetVertices(vertices);
            blades.SetNormals(normals);
            blades.SetColors(colors);
            blades.SetTriangles(triangles,0);
            species.local=blades.bounds;
            blades.UploadMeshData(true);
            var surface=new Material(Resources.Load<Material>("AutumnFlora")) {enableInstancing=true};
            surface.SetTexture("_MainTex",Texture2D.whiteTexture);
            surface.SetFloat("_Kind",2);
            species.parts.Add(new Part {mesh=blades,surface=surface});
            library.Add("meadow",species);
            species.close=NearSward(vertices,colors,surface);
            library.Add("meadow-fine",species.close);
            for(int side=-1;side<=1;side+=2)
            for(float s=0;s<TestField.Lap;s+=Pick(.47f,1.02f))
            {
                var p=TestField.Point(s,out float yaw,out _);
                var facing=Quaternion.Euler(0,yaw,0);
                bool open=side<0 && s>TestField.Lap*.5f+23 && s<TestField.Lap*.5f+112;
                int patches=open?11:4;
                float roll=.83f+.23f*Sin(s*.31f)+.16f*Sin(s*1.03f);
                for(int k=0;k<patches;k++)
                {
                    float off=k==0?Pick(5.28f,6.08f):Pick(6.25f,open?24f:11.4f);
                    float scale=k==0?Pick(.35f,.7f):Pick(.54f,1.5f)*roll;
                    Place("meadow",p+facing*new Vector3(side*off,0,Pick(-1,1)),scale,Pick(0,360));
                }
            }
        }

        // CPU-side blocks reject whole rows of off-camera undergrowth. The
        // meshes stay resident, so neither camera changes nor high speed cause IO.
        void Partition()
        {
            int sites=0,cells=0;
            var blocks=new Dictionary<Vector2Int,Cell>();
            foreach(var s in library.Values)
            {
                blocks.Clear();
                foreach(var site in s.sites)
                {
                    Vector3 p=site.bounds.center;
                    var key=new Vector2Int(FloorToInt(p.x/19),FloorToInt(p.z/19));
                    if(!blocks.TryGetValue(key,out var cell))
                    {
                        cell=new Cell {bounds=site.bounds};
                        blocks.Add(key,cell);
                        s.cells.Add(cell);
                        cells++;
                    }
                    cell.bounds.Encapsulate(site.bounds);
                    cell.sites.Add(site);
                    sites++;
                }
                s.sites.Clear();
            }
            Debug.Log("[Autumn] "+sites+" placements, "+cells+" spatial batches");
        }

        public void Draw(Camera cam,int tier,bool bare)
        {
            UpdateSun();
            DrawCalls=InstanceCount=0;
            float project=Clamp(.394f/Tan(cam.fieldOfView*.5f*Deg2Rad),.62f,1.48f);
            GeometryUtility.CalculateFrustumPlanes(cam,planes);
            var eye=cam.transform.position;
            float extent=tier==0?.58f:tier==1?.78f:tier==2?.94f:1.08f;
            float full=(tier==0?18:tier==1?26:tier==2?32:37)*project;
            float middle=(tier==0?44:tier==1?61:tier==2?79:91)*project;
            foreach(var s in library.Values) s.visible=0;
            foreach(var species in library.Values)
            {
                if(bare && species.lightweight) continue;
                float reach=species.range*extent;
                if(!species.tree && !species.lightweight && tier<2) reach*=.83f;
                float near=species.tree?25:4;
                foreach(var cell in species.cells)
                {
                    float nearest=cell.bounds.SqrDistance(eye);
                    if(nearest>reach*reach*1.26f || (nearest>near*near &&
                       !GeometryUtility.TestPlanesAABB(planes,cell.bounds))) continue;
                    for(int i=0;i<cell.sites.Count;i++)
                    {
                        var site=cell.sites[i];
                        float distance=(site.bounds.center-eye).sqrMagnitude;
                        float rank=.78f+.34f*site.rank;
                        float limit=reach*rank;
                        if(distance>limit*limit || (distance>near*near &&
                           !GeometryUtility.TestPlanesAABB(planes,site.bounds))) continue;
                        var render=species;
                        if(species.close!=null && tier>0)
                        {
                            float nearDistance=(tier==1?8:tier==2?11:14)*rank;
                            byte level=distance<nearDistance*nearDistance*(site.lastLod==1?1.12f:.94f)?(byte)1:(byte)2;
                            if(level!=site.lastLod){site.lastLod=level;cell.sites[i]=site;}
                            if(level==1) render=species.close;
                        }
                        if(species.tree)
                        {
                            float scale=Clamp(site.bounds.size.y/15f,.71f,1.31f);
                            float d=distance/(rank*rank*scale*scale);
                            // Keep a band of hysteresis on both boundaries. A slow
                            // pan cannot alternate whole crowns on adjacent frames.
                            float midGate=middle*middle*(site.lastLod==3?.87f:1.09f);
                            float highGate=full*full*(site.lastLod==1?1.13f:.92f);
                            byte lod=(byte)(d>midGate?3:d>highGate?2:1);
                            if(lod!=site.lastLod) {site.lastLod=lod;cell.sites[i]=site;}
                            if(lod==3) render=species.distant;
                            else if(lod==2) render=species.mid;
                        }
                        render.batch[render.visible++]=site.matrix;
                        if(render.visible==render.batch.Length) Submit(render);
                    }
                }
            }
            foreach(var s in library.Values) if(s.visible>0) Submit(s);
        }

        void Submit(Species species)
        {
            int count=species.visible;
            species.visible=0;
            var instances=species.batch;
            InstanceCount+=count;
            DrawCalls+=species.parts.Count*(SystemInfo.supportsInstancing?1:count);
            foreach(var p in species.parts)
            {
                if(SystemInfo.supportsInstancing)
                    Graphics.DrawMeshInstanced(p.mesh,0,p.surface,instances,count,null,
                        species.canCast ? ShadowCastingMode.On : ShadowCastingMode.Off,
                        true,species.tree?0:28,null,LightProbeUsage.Off);
                else
                    for(int j=0;j<count;j++) Graphics.DrawMesh(p.mesh,instances[j],p.surface,species.tree?0:28);
            }
        }

        public void Dispose()
        {
            Shader.SetGlobalTexture("_AutumnCrownMap",null);
            Object.Destroy(canopy);
            DisposeGrove();
            foreach(var map in maps) Object.Destroy(map);
            foreach(var species in library.Values)
            foreach(var part in species.parts) { Object.Destroy(part.mesh); Object.Destroy(part.surface); }
        }
    }
}
