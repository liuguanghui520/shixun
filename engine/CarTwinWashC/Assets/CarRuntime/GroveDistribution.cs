using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed partial class AutumnForest
    {
        void AddGeometry()
        {
            var template=Resources.Load<Material>("AutumnFlora");
            void Register(string label,Mesh[] data,int first,int count,float reach,bool settle,bool shadow)
            {
                var group=new Species {range=reach,canCast=shadow,settle=settle,lightweight=true};
                for(int j=first;j<first+count;j++)
                {
                    Mesh mesh=data[j];
                    bool cluster=label.StartsWith("crown");
                    var surface=new Material(template){name=label+" | "+j,enableInstancing=true};
                    surface.SetTexture("_MainTex",Texture2D.whiteTexture);
                    surface.SetFloat("_Kind",j==0?0:2);
                    surface.SetFloat("_SurfaceClass",cluster && j==1?4:0);
                    group.parts.Add(new Part {mesh=mesh,surface=surface});
                    if(j==first) group.local=mesh.bounds;
                    else group.local.Encapsulate(mesh.bounds);
                }
                library.Add(label,group);
            }
            Mesh[] humus=GroveLitter.Build();
            Register("scatter",humus,0,1,20,true,false);
            Register("bracken",humus,1,1,35,true,false);
            Register("hazel",humus,2,1,64,false,true);
            for(int i=0;i<3;i++) Register("crown"+i,GroveBoughs.Build(i),0,2,31,false,true);
            foreach(string name in library.Keys)
                if(name.StartsWith("gravel-") || name.StartsWith("twig-") || name.StartsWith("sward-"))
                {
                    library[name].settle=true;
                    library[name].canCast=false;
                }
        }
        static float Outlook(Vector3 p) => p.x>42 ? Window(62-p.z) : 0;
        void GrowUnderstorey()
        {
            random=new System.Random(3411709);
            int grouped=0, boughs=0, hummocks=0;
            // A clump shares moisture and parent canopy. Several heights grow
            // along its sunlit edge; the shadiest pockets carry woody debris.
            foreach(TreeBase tree in stands)
            {
                Vector3 p=tree.p;
                float verge=RoadOffset(p);
                if(verge>50) continue;
                float hill=Outlook(p);
                bool prime=p.x>15 && Abs(p.z)<78;
                var h=habitat[CellID(p.x,p.z)];
                float wet=h.g/255f;
                int ring=verge<16?(prime?3:2):0;
                for(int k=0;k<ring;k++)
                {
                    float yaw=Pick(-24,24)+k*(360f/ring)+p.x*32+p.z*12;
                    float level=Max(3.2f,p.y+tree.scale*(tree.family==1?4.7f:3.95f))+k*Pick(.66f,1.21f);
                    Vector3 basePoint=new Vector3(p.x,level,p.z);
                    float scale=Clamp(tree.scale*Pick(.63f,1.10f),.55f,1.28f);
                    if(RoadOffset(p+Quaternion.Euler(0,yaw,0)*Vector3.forward*(4.1f*scale))<5.4f)
                        basePoint.y=Max(5.4f,basePoint.y);
                    var group=library["crown"+tree.family];
                    var m=Matrix4x4.TRS(basePoint,Quaternion.Euler(Pick(-8,4),yaw,Pick(-17,17)),Vector3.one*scale);
                    group.sites.Add(new Site {matrix=m,bounds=new Bounds(m.MultiplyPoint3x4(group.local.center),new Vector3(6,3,6)*scale),rank=Pick()});
                    boughs++;
                }
                int groups=verge<24?(prime?3:2):1;
                for(int j=0;j<groups;j++)
                {
                    float bearing=Pick(0,Geometry.Tau);
                    Vector3 axis=new Vector3(Cos(bearing),0,Sin(bearing));
                    Vector3 q=p+axis*Pick(1.2f,4.45f);
                    if(RoadOffset(q)<6.85f) continue;
                    float open=Outlook(q);
                    float vigor=Pick(.53f,1.24f)*(1-.59f*open);
                    bool low=Pick()<.20f+open*.44f;
                    if(!low)
                    {
                        Place("hazel",q,vigor,Pick(0,360));
                        grouped++;
                        if(Pick()<.44f) Place("hazel",q+axis*.92f,vigor*.66f,Pick(0,360));
                        if(verge>12 && verge<39 && Pick()<(prime?.26f:.14f) && hill<.45f)
                            Place("sapling",q+axis*.57f,Pick(1.25f,2.16f),Pick(0,360));
                    }
                    if(verge>28) continue;
                    int ferns=1+(wet>.5f?1:0)+(low?1:0);
                    for(int k=0;k<ferns;k++)
                    {
                        var loc=q+new Vector3(Pick(-1.18f,1.18f),0,Pick(-1.18f,1.18f));
                        Place("bracken",loc,Pick(.56f,1.32f)*(.73f+.48f*wet),Pick(0,360));
                    }
                    if(verge<17)
                    {
                        Place("scatter",p+axis*Pick(.66f,1.87f),Pick(.75f,1.42f),Pick(0,360));
                        hummocks++;
                        if(Pick()<.35f) Place("scatter",q,Pick(.66f,1.16f),Pick(0,360));
                    }
                }
            }
            random=new System.Random(440912);
            // Debris follows the shallow drainage band in long, broken windrows.
            for(int side=-1;side<=1;side+=2)
            for(float s=0;s<TestField.Lap;s+=Pick(1.4f,4.7f))
            {
                var origin=TestField.Point(s,out float yaw,out _);
                var facing=Quaternion.Euler(0,yaw,0);
                bool close=origin.x>27 && Abs(origin.z)<73;
                int n=close?4:2;
                float strip=Pick(4.79f,6.52f);
                for(int k=0;k<n;k++)
                {
                    float x=strip+Pick(-.23f,.43f);
                    var q=origin+facing*new Vector3(side*x,0,Pick(-1.85f,1.85f));
                    if(RoadOffset(q)<4.4f) continue;
                    Place("scatter",q,Pick(.54f,1.15f),Pick(0,360));
                    hummocks++;
                }
                if(Pick()<.50f)
                    Place("bracken",origin+facing*new Vector3(side*Pick(5.45f,7.8f),0,0),Pick(.45f,.94f),Pick(0,360));
            }
            // Continuous understory beyond the shoulder. Vary scale with a
            // slow, repeatable nutrient field so clumps end at irregular edges.
            for(int j=0;j<3000;j++)
            {
                var q=new Vector3(Pick(-98,98),0,Pick(-145,145));
                float offset=RoadOffset(q);
                if(offset<10 || offset>44) continue;
                float mask=PerlinNoise(70+q.x*.108f,104+q.z*.092f);
                if(mask<.36f || Outlook(q)>.65f) continue;
                float scale=Pick(.66f,1.61f)*(mask+.51f);
                Place("hazel",q,scale,Pick(0,360));
                if(mask>.56f) Place("hazel",q+Vector3.right*Pick(.9f,2.7f),scale*.74f,Pick(0,360));
                grouped++;
            }
            Debug.Log("[Grove2] "+stands.Count+" trunks, "+grouped+" thickets, "+hummocks+" drifts, "+boughs+" leafy boughs");
        }
    }
}
