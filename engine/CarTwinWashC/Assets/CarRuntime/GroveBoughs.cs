using System.Collections.Generic;
using UnityEngine;
using static UnityEngine.Mathf;
using V = UnityEngine.Vector3;

namespace CarTwin.Runtime
{
    // Low, sunlit branch silhouettes. Build once per family, then instance
    // the pair of meshes. Local +Z is outwards, the socket is at (0,0,0).
    internal static class GroveBoughs
    {
        // Maple, silver birch, copper beech. No scene or shared random state.
        public static Mesh[] Build(int family)
        {
            if ((uint)family > 2) throw new System.ArgumentOutOfRangeException(nameof(family));
            return new Generator(family).Grow();
        }

        sealed class Surface
        {
            readonly List<V> xyz=new List<V>(), normals=new List<V>();
            readonly List<Color32> rgba=new List<Color32>();
            readonly List<Vector2> uv=new List<Vector2>();
            readonly List<int> indices=new List<int>();
            public int Count => xyz.Count;

            public void Add(V p,V n,Color c,float u,float v)
            {
                xyz.Add(p); normals.Add(n); rgba.Add(c); uv.Add(new Vector2(u,v));
            }

            public void Face(int a,int b,int c,bool blade=false)
            {
                indices.Add(a); indices.Add(b); indices.Add(c);
                if (!blade) return;
                V n=V.Cross(xyz[b]-xyz[a],xyz[c]-xyz[a]);
                normals[a]+=n; normals[b]+=n; normals[c]+=n;
            }

            public Mesh Bake(string name)
            {
                for(int i=0;i<normals.Count;i++)
                {
                    V v=normals[i];
                    normals[i]=v/Max(v.magnitude,1e-12f);
                }
                var mesh=new Mesh { name=name };
                mesh.SetVertices(xyz);
                mesh.SetNormals(normals);
                mesh.SetColors(rgba);
                mesh.SetUVs(0,uv);
                mesh.SetTriangles(indices,0);
                mesh.UploadMeshData(true);
                return mesh;
            }
        }

        // Sugar maple lobes and teeth, half perimeter ordered about the
        // petiole fan. Local x is in units of blade length, y follows the rib.
        static readonly Vector2[] Maple={
            new Vector2(0,0),new Vector2(.225f,.027f),new Vector2(.307f,.092f),
            new Vector2(.525f,.129f),new Vector2(.453f,.212f),new Vector2(.562f,.294f),
            new Vector2(.226f,.292f),new Vector2(.536f,.547f),new Vector2(.498f,.71f),
            new Vector2(.164f,.446f),new Vector2(.205f,.725f),new Vector2(.099f,.672f),
            new Vector2(0,1)
        };

        sealed class Generator
        {
            readonly int family;
            readonly Surface wood=new Surface(), leaves=new Surface();
            readonly V[] ring=new V[8];
            uint seed;
            bool Birch => family==1;
            bool Palm => family==0;
            float R(float a,float b)
            {
                seed^=seed<<13; seed^=seed>>17; seed^=seed<<5;
                return a+(b-a)*((seed>>8)*(1f/16777216f));
            }

            public Generator(int kind)
            {
                family=kind;
                seed=(uint)(kind+7)*0x12378abU;
            }

            // Minimal rotation along the centreline keeps the bark grain
            // continuous even where the birch tips fall almost vertically.
            void Axis(V[] path,float radius,float tip,int sides)
            {
                var baseTone=Birch ? new Color(.162f,.119f,.088f,0)
                          : Palm ? new Color(.096f,.057f,.035f,0)
                                 : new Color(.105f,.082f,.059f,0);
                V side=V.right;
                for(int i=0;i<path.Length;i++)
                {
                    float t=i/(float)(path.Length-1);
                    V tangent=(path[Min(i+1,path.Length-1)]-path[Max(0,i-1)]).normalized;
                    if (i==0 && Abs(V.Dot(tangent,side))>.9f) side=V.forward;
                    V up=V.Cross(tangent,side).normalized;
                    side=V.Cross(up,tangent);
                    float r=Lerp(tip,radius,Pow(1-t,.77f));
                    if(i==0) r*=1.24f;
                    int first=wood.Count;
                    for(int k=0;k<sides;k++)
                    {
                        float angle=k*(2*PI/sides);
                        if(i==0) ring[k]=new V(Cos(angle),Sin(angle),R(.93f,1.07f));
                        V normal=side*ring[k].x+up*ring[k].y;
                        var tone=baseTone*((.76f+.24f*normal.y)*R(.86f,1.13f));
                        wood.Add(path[i]+normal*(r*ring[k].z),normal,tone,k/(float)sides,t);
                        if(i==0) continue;
                        int a=first+k,b=first+(k+1)%sides;
                        wood.Face(a-sides,b-sides,b);
                        wood.Face(a-sides,b,a);
                    }
                }
            }

            // Stem joins the twig and the midrib exactly. Both endpoints
            // stay fixed while the unsupported part of the blade flutters.
            void Blade(V node,V along,float twist,float sun)
            {
                V side=V.Cross(V.up,along).normalized;
                V across=side*Cos(twist)+V.Cross(along,side)*Sin(twist);
                V up=V.Cross(along,across);
                float length=Palm?R(.090f,.143f):Birch?R(.061f,.087f):R(.077f,.119f);
                float width=R(.85f,1.1f);
                float stem=length*(Palm?.385f:Birch?.28f:.145f);
                V root=node+along*stem;
                int o=wood.Count;
                Color stalk=new Color(.237f,.087f,.012f,0);
                V strip=across*(Palm?.00112f:.00079f);
                wood.Add(node-strip,up,stalk,0,0);
                wood.Add(node+strip,up,stalk,1,0);
                wood.Add(root-.68f*strip,up,stalk,0,1);
                wood.Add(root+.68f*strip,up,stalk,1,1);
                wood.Face(o,o+2,o+3); wood.Face(o,o+3,o+1);

                float maturity=R(0,1);
                var amber=Palm?new Color(.595f,.107f,.012f,0):
                          Birch?new Color(.431f,.202f,.021f,0):new Color(.354f,.067f,.011f,0);
                var gold=Palm?new Color(.642f,.315f,.017f,0):
                         Birch?new Color(.601f,.352f,.027f,0):new Color(.595f,.216f,.028f,0);
                Color pigment=Color.Lerp(amber,gold,maturity)*(sun*R(.91f,1.055f));
                float fold=R(-.105f,.31f), bend=R(-.235f,.032f), torsion=R(-.28f,.28f);
                float flutter=R(.18f,.35f), skew=R(-.065f,.065f);
                void Vertex(float x,float t,float vein)
                {
                    float edge=Abs(x);
                    float lift=t*t*bend+edge*fold+x*t*torsion+vein;
                    V p=root+length*(along*t+across*(x*width+t*t*skew)+up*lift);
                    float weight=Clamp01(t+.54f*edge);
                    Color c=pigment*(.885f+.10f*t+.12f*edge+vein*2.4f);
                    c.a=weight*flutter;
                    leaves.Add(p,V.zero,c,.5f+x*(Palm?.88f:1.12f),t);
                }
                int start=leaves.Count;
                if(Palm)
                {
                    Vertex(0,.20f,.027f);
                    int half=Maple.Length-1;
                    for(int j=0;j<half*2;j++)
                    {
                        int k=Min(j,half*2-j);
                        var q=Maple[k];
                        Vertex(j<=half?q.x:-q.x,q.y,k==3||k==8?.023f:0);
                    }
                    for(int j=0;j<half*2;j++)
                        leaves.Face(start,start+1+(j+1)%(half*2),start+1+j,true);
                }
                else
                {
                    // Toothed deltoid birch and longer undulating beech.
                    int cuts=Birch?5:6;
                    Vertex(0,0,0);
                    for(int j=1;j<cuts;j++)
                    {
                        float t=j/(float)cuts;
                        float w=Birch?.321f*Pow(Sin(t*PI),.60f)*(1.45f-t):
                                       .304f*Pow(Sin(t*PI),.77f);
                        float tooth=(j%2==0?1:-1)*(Birch?.022f:.009f);
                        w+=tooth;
                        int i=leaves.Count;
                        Vertex(-w,t+tooth,.001f);
                        Vertex(0,t,.018f);
                        Vertex(w,t-tooth,-.004f);
                        if(j==1)
                        {
                            leaves.Face(start,i,i+1,true);
                            leaves.Face(start,i+1,i+2,true);
                        }
                        else for(int h=i;h<=i+1;h++)
                        {
                            leaves.Face(h-3,h,h+1,true);
                            leaves.Face(h-3,h+1,h-2,true);
                        }
                    }
                    int end=leaves.Count;
                    Vertex(0,1,0);
                    leaves.Face(end-3,end,end-2,true);
                    leaves.Face(end-2,end,end-1,true);
                }
            }

            void Spray(V origin,V heading,float sun)
            {
                int count=Palm?4:8;
                float span=Palm?R(.335f,.537f):R(.339f,.492f);
                float drop=Birch?R(.56f,1.03f):R(.12f,.51f);
                var twig=new V[count+1];
                twig[0]=origin;
                V across=V.Cross(V.up,heading).normalized;
                for(int i=1;i<=count;i++)
                {
                    float t=i/(float)count;
                    V axis=(heading+across*R(-.12f,.12f)-V.up*(drop*t)).normalized;
                    twig[i]=twig[i-1]+axis*(span/count);
                    int leavesAtNode=Palm?2:1;
                    for(int j=0;j<leavesAtNode;j++)
                    {
                        float side=(i+j)%2==0?1:-1;
                        V dir=axis*(R(.31f,.77f)+.18f*t)+side*across*R(.61f,1.05f);
                        dir.y+=R(-.32f,.42f)+(Palm?(i%2==0?.19f:-.19f):0);
                        Blade(twig[i],dir.normalized,R(-.93f,.93f),sun*(.83f+.17f*t));
                    }
                }
                Axis(twig,.0035f,.0008f,3);
            }

            public Mesh[] Grow()
            {
                var main=new V[13];
                for(int i=1;i<main.Length;i++)
                {
                    float t=i/12f;
                    float height=(Birch?2.45f:2.12f)*t-(Birch?2.36f:1.70f)*t*t;
                    main[i]=new V(.137f*Sin(t*7)+R(-.042f,.042f),height+R(-.058f,.058f),t*(Birch?2.81f:2.99f));
                }
                Axis(main,.044f,.008f,8);
                int[] forks={2,3,4,6,7,8,9,11,12};
                for(int k=0;k<forks.Length;k++)
                {
                    int index=forks[k];
                    float side=k%2==0?1:-1, t=index/12f;
                    float spread=R(.68f,1.27f)*(1-.56f*t*t);
                    V extension=new V(side*spread,R(.20f,.86f),R(.45f,.97f)*(1-.48f*t));
                    if(index==12) extension.x*=.32f;
                    float sag=Birch?R(.49f,1.18f):R(.17f,.77f);
                    var branch=new V[7];
                    branch[0]=main[index];
                    for(int i=1;i<branch.Length;i++)
                    {
                        float f=i/6f;
                        branch[i]=branch[0]+extension*f-V.up*(sag*f*f)
                            +new V(R(-.037f,.037f),R(-.051f,.051f),R(-.03f,.03f));
                    }
                    Axis(branch,.018f-.007f*t,.0024f,5);
                    V direction=new V(extension.x,0,extension.z).normalized;
                    V lateral=V.Cross(V.up,direction);
                    for(int i=Birch?2:3;i<=6;i++)
                    {
                        float fork=i==6?R(-.33f,.33f):(i%2==0?1:-1)*R(.63f,1.19f);
                        V heading=direction*R(.45f,1)+lateral*fork+V.up*R(-.24f,.47f);
                        Spray(branch[i],heading.normalized,R(.78f,.96f)+.05f*t);
                    }
                }
                string name="Golden Autumn | "+(Palm?"Maple":Birch?"Birch":"Beech");
                return new[]{wood.Bake(name+" branch"),leaves.Bake(name+" blades")};
            }
        }
    }
}
