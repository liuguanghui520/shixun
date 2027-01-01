using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed partial class AutumnForest
    {
        // Static, sky-only visibility moments. At each world-space probe,
        // A = mean(T), RGB decodes to M = 2 mean(T * (direction - .5 Y)).
        // Thus A+M.y is the cosine-weighted visibility looking straight up,
        // while M.xz points towards openings. No sun or ground bounce here.
        Texture2D BakeSkySH()
        {
            const int width=128, azimuths=12, rays=2*azimuths;
            const int half=N/2, pad=56, stride=half+1+2*pad;
            const float texels=half/320f;
            var pixels=new Color32[width*width*4];
            var filtered=new Color32[stride*stride];

            // At 1.25 m spacing, each tap averages a 2.5 m footprint. Odd
            // texels coincide with output centres. The 70 m open border also
            // covers the lowest elevation ray to the 15 m slab.
            for(int z=0;z<=half;z++) for(int x=0;x<=half;x++)
            {
                int r=0,g=0,b=0,a=0;
                for(int v=Max(0,2*z-2);v<Min(N,2*z+2);v++)
                for(int u=Max(0,2*x-2);u<Min(N,2*x+2);u++)
                {
                    Color32 c=layers[v*N+u];
                    r+=c.r; g+=c.g; b+=c.b; a+=c.a;
                }
                filtered[(z+pad)*stride+x+pad]=new Color32(
                    (byte)((r+8)>>4),(byte)((g+8)>>4),(byte)((b+8)>>4),(byte)((a+8)>>4));
            }

            var moment=new Vector3[rays];
            var tap=new int[4*rays];
            var opacity=new float[4];
            for(int k=0;k<4;k++)
            {
                // Equal solid angle weights. Two-point Gauss quadrature on
                // mu = sin(elevation). Centre each 30° sector to preserve
                // mirror symmetry along both axes of the density grid.
                // Gather a partial slab from its remaining vertical midpoint.
                for(int i=0;i<rays;i++)
                {
                    float mu=.5f+(i<azimuths?-.288675135f:.288675135f);
                    float phi=(i%azimuths+.5f)*2*PI/azimuths;
                    float radius=Sqrt(1-mu*mu);
                    float dx=radius*Cos(phi), dz=radius*Sin(phi);
                    moment[i]=new Vector3(dx,mu-.5f,dz)*(-2f/rays);
                    for(int level=k;level<4;level++)
                    {
                        float gap=3+4*level-5*k;
                        opacity[level]=Smooth(-1.75f,1.75f,gap)*(1f/255);
                        float distance=Max(gap,(gap+1.75f)*.5f)*texels/mu;
                        tap[4*i+level]=RoundToInt(dx*distance)+stride*RoundToInt(dz*distance);
                    }
                }

                for(int z=0;z<width;z++) for(int x=0;x<width;x++)
                {
                    int centre=(pad+2*z+1)*stride+(pad+2*x+1);
                    float sky=0, mx=0, my=0, mz=0;
                    for(int i=0;i<rays;i++)
                    {
                        int j=i*4;
                        float t=1-opacity[3]*filtered[centre+tap[j+3]].a;
                        if(k<3) t*=1-opacity[2]*filtered[centre+tap[j+2]].b;
                        if(k<2) t*=1-opacity[1]*filtered[centre+tap[j+1]].g;
                        if(k<1) t*=1-opacity[0]*filtered[centre+tap[j]].r;
                        // Integrate lost sky, so open space is exactly neutral.
                        float lost=1-t;
                        sky+=t;
                        mx+=lost*moment[i].x;
                        my+=lost*moment[i].y;
                        mz+=lost*moment[i].z;
                    }
                    pixels[(k*width+z)*width+x]=new Color32(
                        Byte(.5f+.5f*mx),Byte(.5f+.5f*my),Byte(.5f+.5f*mz),Byte(sky/rays));
                }
            }
            var atlas=new Texture2D(width,width*4,TextureFormat.RGBA32,false,true)
            {
                name="_GroveSkySH",filterMode=FilterMode.Bilinear,wrapMode=TextureWrapMode.Clamp
            };
            atlas.SetPixels32(pixels);
            atlas.Apply(false,true);
            return atlas;
        }
    }
}
