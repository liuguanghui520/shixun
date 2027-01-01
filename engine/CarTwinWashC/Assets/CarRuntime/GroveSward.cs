using System.Collections.Generic;
using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed partial class AutumnForest
    {
        // Close grass follows the exact footprint, tip, inertial weights and
        // colour of its cheaper distance model. Fan out secondary tillers at the
        // root instead of doubling the width of individual blades.
        Species NearSward(List<Vector3> source,List<Color32> palette,Material parent)
        {
            var positions=new List<Vector3>();
            var normal=new List<Vector3>();
            var indices=new List<int>();
            var colors=new List<Color32>();
            var rng=new System.Random(82146);
            float Rand()=> (float)rng.NextDouble();
            void Ribbon(Vector3 root,Vector3 tip,Vector3 span,Color tint,int seg)
            {
                float twist=(Rand()-.5f)*109f;
                float curl=tip.y*(.14f+.44f*Rand());
                Vector3 drift=new Vector3(-.043f,0,.013f)*(Rand()-.5f);
                int first=positions.Count;
                for(int i=0;i<=seg;i++)
                {
                    float t=i/(float)seg;
                    Vector3 bend=new Vector3(tip.x,0,tip.z);
                    Vector3 centre=root+bend*(t*t)+drift*(t*(1-t)*4)+Vector3.up*(tip.y*t+curl*t*(1-t));
                    Vector3 side=Quaternion.Euler(0,twist*t*t,0)*span;
                    Vector3 axis=bend*(2*t)+drift*(4-8*t)+Vector3.up*(tip.y+curl*(1-2*t));
                    Vector3 face=Vector3.Cross(side,axis).normalized;
                    if(face.y<0) face=-face;
                    side*=1-t*(.38f+.62f*t);
                    Color albedo=tint*Lerp(.23f,1.08f,Sqrt(t));
                    albedo.a=.88f*t*t;
                    int j=first+2*i;
                    positions.Add(centre-side);
                    normal.Add((face+Vector3.up*.77f+side.normalized*.31f).normalized);
                    colors.Add(albedo);
                    if(i>0)
                    {
                        indices.Add(j-2);indices.Add(j-1);indices.Add(j);
                    }
                    if(i==seg) continue;
                    positions.Add(centre+side);
                    normal.Add((face+Vector3.up*.77f-side.normalized*.31f).normalized);
                    colors.Add(albedo);
                    if(i>0)
                    {
                        indices.Add(j);indices.Add(j-1);indices.Add(j+1);
                    }
                }
            }
            for(int j=0;j<source.Count;j+=5)
            {
                Vector3 basePos=(source[j]+source[j+1])*.5f;
                Vector3 half=(source[j+1]-source[j])*.5f;
                Vector3 end=source[j+4]-basePos;
                Color c=palette[j+4];
                Ribbon(basePos,end,half*.49f,c,5);
                float angle=Rand()*164-82;
                Quaternion roll=Quaternion.Euler(0,angle,0);
                Ribbon(basePos,roll*end*(.55f+.37f*Rand()),roll*half*.32f,c*.89f,4);
                if(j%3==0) Ribbon(basePos,Quaternion.Inverse(roll)*end*.69f,half*.27f,c*.79f,3);
            }
            var mesh=new Mesh {name="Verge | twisted meadow tillers"};
            mesh.SetVertices(positions);
            mesh.SetNormals(normal);
            mesh.SetColors(colors);
            mesh.SetTriangles(indices,0);
            mesh.UploadMeshData(true);
            var close=new Species {lightweight=true,canCast=false,local=mesh.bounds};
            close.parts.Add(new Part {mesh=mesh,surface=new Material(parent){enableInstancing=true}});
            return close;
        }
    }
}
