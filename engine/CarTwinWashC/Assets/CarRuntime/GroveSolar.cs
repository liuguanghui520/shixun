using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed partial class AutumnForest
    {
        Texture2D skySH,lightAtlas;
        readonly Color32[] projected=new Color32[N*N];
        Vector2 lastSun;
        float refreshAfter;

        // In the light's sheared coordinates, all four canopy slices at the same
        // XZ project to one texel. Only rebuild when the rig moves. A moving
        // direction uses the unprojected planes until the next atlas is ready.
        void UpdateSun()
        {
            Light key=RenderSettings.sun;
            if(!key) {Shader.SetGlobalFloat("_SunAtlasValid",0);return;}
            Vector3 l=-key.transform.forward;
            if(l.y<=.02f){Shader.SetGlobalFloat("_SunAtlasValid",0);return;}
            Vector2 slope=new Vector2(l.x,l.z)/Max(.165f,l.y);
            if(lightAtlas && (lastSun-slope).sqrMagnitude<.0001f)
            {Shader.SetGlobalFloat("_SunAtlasValid",1);return;}
            if(Time.unscaledTime<refreshAfter) {Shader.SetGlobalFloat("_SunAtlasValid",0);return;}
            lastSun=slope;
            refreshAfter=Time.unscaledTime+.18f;
            // Distinct per-channel integer offsets. Bilinear interpolation and
            // the footprint mip then soften the subcell quantization.
            int Offset(float h)=>RoundToInt(Density*slope.x*h)+N*RoundToInt(Density*slope.y*h);
            int a=Offset(3),b=Offset(7),c=Offset(11),d=Offset(15);
            int bx=1+CeilToInt(Abs(slope.x)*15*Density),bz=1+CeilToInt(Abs(slope.y)*15*Density);
            System.Array.Clear(projected,0,projected.Length);
            for(int z=bz;z<N-bz;z++)
            for(int i=z*N+bx;i<(z+1)*N-bx;i++)
                projected[i]=new Color32(layers[i+a].r,layers[i+b].g,layers[i+c].b,layers[i+d].a);
            if(!lightAtlas)
            {
                lightAtlas=new Texture2D(N,N,TextureFormat.RGBA32,true,true) {
                    name="_GroveLightAtlas",wrapMode=TextureWrapMode.Clamp, filterMode=FilterMode.Trilinear};
                Shader.SetGlobalTexture(lightAtlas.name,lightAtlas);
            }
            lightAtlas.SetPixels32(projected);
            lightAtlas.Apply(true,false);
            Shader.SetGlobalVector("_SunAtlasSlope",new Vector4(slope.x,slope.y,
                (N*.5f-bx-3)/Density,(N*.5f-bz-3)/Density));
            Shader.SetGlobalFloat("_SunAtlasValid",1);
        }
    }
}
