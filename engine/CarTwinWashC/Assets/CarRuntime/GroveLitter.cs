using System.Collections.Generic;
using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // Three reusable, two-sided, texture-free ground layers. Y-up, metres;
    // colour is linear albedo and alpha is the shared AutumnFlora wind weight.
    internal static class GroveLitter
    {
        public static Mesh[] Build()
        {
            return new[] {
                new Patch(803, 0).Windrow(),
                new Patch(619, .82f).Bracken(),
                new Patch(937, 2.16f).Coppice()
            };
        }

        sealed class Patch
        {
            readonly System.Random random;
            readonly float bendHeight;
            readonly List<Vector3> pos = new List<Vector3>(4096);
            readonly List<Vector3> normals = new List<Vector3>(4096);
            readonly List<Color32> colours = new List<Color32>(4096);
            readonly List<Vector2> uv = new List<Vector2>(4096);
            readonly List<int> faces = new List<int>(9000);
            static readonly Vector3 up = Vector3.up;
            const float Turn = 2 * PI;
            const float Spiral = 2.39996323f;

            public Patch(int seed, float height)
            {
                random = new System.Random(seed);
                bendHeight = height;
            }

            float R(float min=0, float max=1) => min + (float)random.NextDouble() * (max-min);
            static Vector3 Radial(float angle) => new Vector3(Sin(angle), 0, Cos(angle));
            int Point(Vector3 p, Vector3 n, Color colour, float u, float v)
            {
                // A height-continuous bend keeps the side shoots on the parent cane.
                colour.a = bendHeight == 0 ? 0 : Clamp01((p.y-.035f)/bendHeight);
                pos.Add(p);
                normals.Add(n.normalized);
                colours.Add(colour);
                uv.Add(new Vector2(u,v));
                return pos.Count-1;
            }

            void Tri(int a, int b, int c)
            {
                faces.Add(a); faces.Add(b); faces.Add(c);
            }

            Mesh Finish(string label)
            {
                var mesh = new Mesh { name = "Grove | " + label };
                mesh.SetVertices(pos);
                mesh.SetNormals(normals);
                mesh.SetColors(colours);
                mesh.SetUVs(0,uv);
                mesh.SetTriangles(faces,0,true);
                mesh.UploadMeshData(true);
                return mesh;
            }

            // A tapered beam, also used for pinna stems. Extend the ends slightly
            // into adjacent joints. The continuous surface normals soften facets.
            void Cane(Vector3 start, Vector3 end, float ra, float rb, Color colour, int sides=3)
            {
                var axis = (end-start).normalized;
                var x = Vector3.Cross(axis, Abs(axis.y)>.85f ? Vector3.right : up).normalized;
                var y = Vector3.Cross(axis,x);
                int first = pos.Count;
                for(int i=0;i<sides;i++)
                {
                    float t = (float)i/sides;
                    var n = x*Cos(Turn*t)+y*Sin(Turn*t);
                    var c = colour*(.88f+.19f*n.y);
                    Point(start-axis*(.3f*ra)+n*ra,n,c*.85f,t,0);
                    Point(end+axis*(.3f*rb)+n*rb,n,c*1.1f,t,1);
                    int a = first+i*2, b = first+((i+1)%sides)*2;
                    Tri(a,b,a+1); Tri(a+1,b,b+1);
                }
            }

            // Outline runs from the sinus up the left edge. The right half is
            // reflected about the bent midrib. Use convex and lobed species.
            static readonly Vector2[] maple = {
                new Vector2(-.41f,.09f), new Vector2(-.32f,.27f),
                new Vector2(-.58f,.47f), new Vector2(-.39f,.53f),
                new Vector2(-.45f,.68f), new Vector2(-.23f,.60f),
                new Vector2(-.21f,.88f), new Vector2(-.095f,.73f)
            };
            static readonly Vector2[] birch = {
                new Vector2(-.18f,.092f), new Vector2(-.31f,.31f),
                new Vector2(-.27f,.565f), new Vector2(-.14f,.79f)
            };

            void Husk(Vector3 p, float length, Color c, bool lobed)
            {
                var rim = lobed ? maple : birch;
                var along = Radial(R(0,Turn));
                var across = Vector3.Cross(up,along);
                float cup=R(.21f,.62f), lift=R(.08f,.48f), roll=R(-.24f,.24f);
                int hub=Point(p,up,c*1.14f,.5f,.4f);
                var basePoint=p-.4f*length*along+up*(length*.16f*lift);
                int first=Point(basePoint,up+.8f*lift*along,c*.81f,.5f,0);
                for(int j=0;j<2*rim.Length+1;j++)
                {
                    bool apex=j==rim.Length;
                    var q=apex ? Vector2.up : rim[j<rim.Length ? j : 2*rim.Length-j];
                    float x=q.x*(j>rim.Length ? -1+roll*.35f : 1);
                    float z=q.y-.4f;
                    float h=x*x*cup+z*z*lift+roll*x*z;
                    var n=up-across*(2*x*cup+roll*z)-along*(2*z*lift+roll*x);
                    int k=Point(p+length*(along*z+across*x+up*h),n,c*R(.62f,1.16f),x*.82f+.5f,q.y);
                    Tri(hub,k-1,k);
                }
                Tri(hub,pos.Count-1,first);
                var stalk=basePoint-(lobed ? .28f : .16f)*length*along;
                stalk.y=p.y+.001f;
                int left=Point(stalk-.0012f*across,up,c*.68f,.45f,0);
                int right=Point(stalk+.0012f*across,up,c*.68f,.55f,0);
                Tri(left,first,right);
            }

            // Hazel nuts with a lighter husk and a tapered dark end.
            void Nut(Vector3 p, float r)
            {
                var axis=Radial(R(0,Turn));
                var cross=Vector3.Cross(axis,up);
                var seed=new Color(.235f,.074f,.013f)*R(.8f,1.25f);
                int a=Point(p-1.26f*r*axis,-axis,seed*.41f,.5f,0);
                int b=Point(p+1.48f*r*axis,axis,seed*1.6f,.5f,1);
                for(int i=0;i<6;i++)
                {
                    float u=i/6f;
                    var n=up*Cos(Turn*u)+cross*Sin(Turn*u);
                    Point(p+r*(n-.52f*axis),n-.46f*axis,seed*.73f,u,.32f);
                    Point(p+r*(.95f*n+.28f*axis),n+.37f*axis,seed*1.12f,u,.61f);
                    int k=b+1+2*i, m=b+1+2*((i+1)%6);
                    Tri(a,m,k); Tri(k,m,k+1); Tri(k+1,m,m+1); Tri(k+1,m+1,b);
                }
            }

            public Mesh Windrow()
            {
                var damp = new Color(.095f,.031f,.009f);
                var russet = new Color(.42f,.112f,.014f);
                var ochre = new Color(.66f,.302f,.028f);
                for(int i=0;i<135;i++)
                {
                    float a=R(0,Turn), r=Pow(R(),.71f);
                    var p=Radial(a)*(.54f*r);
                    p.z*=.74f+.12f*Cos(3*a);
                    float layer=(1-r)*(i/135f);
                    p.y=layer*.025f;
                    bool big=R()<.47f;
                    var colour=Color.Lerp(damp,R()<.60f ? russet : ochre,R(.12f,1));
                    Husk(p,big ? R(.093f,.158f) : R(.067f,.108f),colour*(.58f+.59f*layer),big);
                }
                for(int i=0;i<5;i++)
                {
                    var p=Radial(i*Spiral)*R(.07f,.32f);
                    p.y=.008f;
                    float a=R(0,Turn);
                    var c=new Color(.134f,.073f,.034f)*R(.63f,1.3f);
                    for(int j=0;j<3;j++)
                    {
                        var tip=p+Radial(a+R(-.3f,.3f))*R(.047f,.109f);
                        tip.y=j==2 ? .003f : R(.017f,.032f);
                        Cane(p,tip,.006f-.0015f*j,.0046f-.0015f*j,c,4);
                        if(j==1) Cane(p,p+Radial(a+.69f)*.085f+.014f*up,.003f,.001f,c);
                        p=tip;
                    }
                }
                for(int i=0;i<6;i++)
                {
                    float r=R(.010f,.016f);
                    Nut(Radial(i*Spiral)*R(.17f,.40f)+up*(r+.004f),r);
                }
                return Finish("Curled leaves, hazelnuts and fallen twigs");
            }

            // Folded seven-point sheet for narrow pinnae or broad hazel leaves.
            // The width and tip curl vary independently of the frond's arch.
            void Blade(Vector3 p, Vector3 ray, float width, Color c, bool narrow)
            {
                var axis=ray.normalized;
                var lateral=Vector3.Cross(up,axis).normalized;
                var n=Vector3.Cross(axis,lateral);
                lateral=(lateral+n*R(-.55f,.55f)).normalized;
                n=Vector3.Cross(axis,lateral);
                float cup=R(.13f,.37f)*width;
                float curl=R(.17f,.58f)*width;
                float center=narrow ? .36f : .44f;
                int root=Point(p,n-.16f*axis,c*.59f,.5f,0);
                int rib=Point(p+ray*center+n*(.24f*curl),n,c*1.12f,.5f,center);
                int tip=Point(p+ray-n*curl,n+.35f*axis,c*1.16f,.5f,1);
                for(int side=-1;side<=1;side+=2)
                {
                    var across=lateral*side;
                    float t=R(.21f,.34f);
                    int a=Point(p+ray*t+across*width+n*cup,n-.49f*across,c*.76f,.5f+.5f*side,t);
                    t=R(.59f,.75f);
                    int b=Point(p+ray*t+across*(width*(narrow ? .59f : .82f))+n*(cup-.21f*curl),
                        n-.53f*across+.24f*axis,c*R(.84f,1.09f),.5f+.39f*side,t);
                    if(side<0) { Tri(root,a,rib); Tri(rib,a,b); Tri(rib,b,tip); }
                    else { Tri(root,rib,a); Tri(rib,b,a); Tri(rib,tip,b); }
                }
            }

            void Frond(Vector3 root, float angle, float size, Color tint)
            {
                var side=Radial(angle+PI*.5f);
                var radial=Radial(angle);
                float reach=R(.42f,.745f)*size;
                float rise=(.97f*size-.55f*reach)*R(.75f,1.15f);
                float turn=R(-.14f,.14f)*size;
                var p=root;
                for(int i=1;i<=9;i++)
                {
                    float t=i/9f;
                    var next=root+radial*(reach*t*(.23f+.77f*t))+side*(turn*t*t)
                             +up*(rise*t*(2.16f-1.46f*t));
                    var joint=next-p;
                    Cane(p,next,.0052f-.004f*t,.0048f-.004f*t,tint*(.51f+.33f*t));
                    if(i>=2)
                    {
                        float length=size*(.049f+.105f*Sin((t-.02f)*PI));
                        for(int s=-1;s<=1;s+=2)
                        {
                            var dir=(side*s*(1.18f-.59f*t)+joint.normalized*(.23f+.61f*t)+up*R(-.24f,.30f)).normalized;
                            Blade(p+joint*(s==1 ? .51f : .29f),dir*(length*R(.82f,1.08f)),length*.157f,
                                tint*(.55f+.58f*t)*R(.77f,1.13f),true);
                        }
                    }
                    if(i==9) Blade(next,joint.normalized*(size*.079f),size*.012f,tint*1.1f,true);
                    p=next;
                }
            }

            void Spray(Vector3 basePoint, float bearing, float size, Color c)
            {
                var plane=Radial(bearing);
                var p=basePoint;
                float climb=R(.15f,.76f);
                for(int j=0;j<3;j++)
                {
                    var d=Radial(bearing+R(-.27f,.27f));
                    var segment=size*(d*.128f+up*(climb-.27f*j)*.158f);
                    Cane(p,p+segment,(.0075f-.0021f*j)*size,(.0055f-.0021f*j)*size,
                        new Color(.158f,.064f,.019f));
                    for(int i=0;i<3;i++)
                    {
                        float a=bearing+((j+i)%2==0 ? 1 : -1)*R(.69f,1.67f);
                        var dir=(Radial(a)+up*R(-.77f,.49f)).normalized;
                        float len=R(.104f,.195f)*size;
                        Blade(p+segment*(.17f+.306f*i),dir*len,len*R(.31f,.405f),c*R(.64f,1.11f),false);
                    }
                    p+=segment;
                }
                Blade(p,(plane+up*(climb-.22f))*.151f*size,.052f*size,c*1.13f,false);
            }

            public Mesh Bracken()
            {
                var green=new Color(.102f,.134f,.021f);
                var gold=new Color(.424f,.256f,.028f);
                for(int i=0;i<12;i++)
                {
                    var root=new Vector3(i<7 ? -.12f : .315f,-.036f,i<7 ? .078f : -.22f);
                    float angle=i*Spiral+R(-.18f,.18f);
                    Frond(root,angle,i<7 ? R(.86f,1.16f) : R(.60f,.86f),
                        Color.Lerp(green,gold,R(.04f,.84f))*R(.83f,1.09f));
                }
                for(int i=0;i<3;i++)
                {
                    float bearing=i*Spiral;
                    var root=new Vector3(-.29f,-.055f,-.29f);
                    var head=root+Radial(bearing)*.189f+up*R(.44f,.75f);
                    Cane(root,head,.009f,.0038f,new Color(.11f,.046f,.017f),4);
                    var c=Color.Lerp(new Color(.31f,.058f,.014f),new Color(.54f,.18f,.017f),R());
                    Spray(head,bearing,.62f,c);
                    Spray(Vector3.Lerp(root,head,.68f),bearing+2.62f,.58f,c*.79f);
                }
                return Finish("Bracken fans and copper shoots");
            }

            public Mesh Coppice()
            {
                var shade=new Color(.132f,.047f,.015f);
                var copper=new Color(.425f,.081f,.018f);
                var apricot=new Color(.59f,.208f,.035f);
                for(int i=0;i<6;i++)
                {
                    float angle=i*Spiral+R(-.23f,.23f);
                    var p=Radial(angle)*R(.025f,.143f)-up*.101f;
                    float height=i==0 ? 2.07f : R(1.07f,1.93f);
                    float spread=i==0 ? .16f : R(.34f,.57f);
                    var hue=Color.Lerp(copper,apricot,R(.02f,.77f));
                    for(int j=0;j<5;j++)
                    {
                        float t=(j+1)/5f;
                        float reach=spread*(.138f+.15f*t);
                        var tip=p+up*(height*.2f)+Radial(angle+R(-.61f,.61f))*reach;
                        float width=.029f-.0048f*j;
                        Cane(p,tip,width,width-.0048f,new Color(.094f,.053f,.029f)*(.47f+.6f*t),4);
                        var c=Color.Lerp(shade,hue,t)*R(.84f,1.07f);
                        float a=angle+(j%2==0 ? -1 : 1)*R(.21f,1.71f);
                        Spray(j==4 ? tip : Vector3.Lerp(p,tip,.81f),a,R(.8f,1.14f),c);
                        p=tip;
                    }
                }
                return Finish("Hazel coppice, amber tips");
            }
        }
    }
}
