using UnityEngine;
using UnityEngine.Experimental.Rendering;
using static UnityEngine.Mathf;
using static CarTwin.Runtime.Studio;

namespace CarTwin.Runtime
{
    // Uses 256px RGBAHalf linear HDR cubemaps when supported so softbox strips
    // carry real radiance above 1.0 over deep black flags. Falls back to sRGB bytes.
    internal sealed class StudioEnvironment
    {
        const int Size=256;
        public readonly Cubemap Day, Night;
        Cubemap awake, portrait;
        public Cubemap ForShot(int shot)
        {
            if(!awake)
            {
                // Warm both arrangements on entrance. No allocation on the
                // transition to the close-up or on subsequent timeline samples.
                awake=BuildAwake(Size,false);
                portrait=BuildAwake(Size/2,true);
            }
            return shot==3 ? portrait : awake;
        }

        static Cubemap BuildAwake(int size,bool close)
        {
            bool hdr=SystemInfo.SupportsTextureFormat(TextureFormat.RGBAHalf);
            var map=NewMap(close ? "Awakening / flagged portrait" : "Awakening / suspended diffusion",hdr,size);
            var light=hdr ? new Color[size*size] : null;
            var packed=hdr ? null : new Color32[size*size];
            for(int face=0;face<6;face++)
            {
                for(int j=0;j<size;j++)
                for(int i=0;i<size;i++)
                {
                    Vector3 d=Direction(face,(i+.5f)*(2f/size)-1,(j+.5f)*(2f/size)-1);
                    Color c=close ? PortraitRadiance(d) : AwakeRadiance(d);
                    if(hdr) light[j*size+i]=c;
                    else packed[j*size+i]=c.gamma;
                }
                if(hdr) map.SetPixels(light,(CubemapFace)face,0);
                else map.SetPixelData(packed,0,(CubemapFace)face);
            }
            map.Apply(true,true);
            return map;
        }

        // The near-axial camera sees the rear bank across both the bonnet
        // and the windscreen. Replace that bank with negative fill and keep
        // two deliberately off-axis, narrow sources for the fender shoulders.
        static Color PortraitRadiance(Vector3 d)
        {
            float h=d.y/Sqrt(d.sqrMagnitude);
            float baseLight=.011f+.038f*Clamp01(h)+.019f*Clamp01(-h*2f);
            float silk=0, edge=0;
            if(d.y>.28f)
            {
                float x=d.x/d.y, z=d.z/d.y;
                silk=.73f*Panel(x+.88f+.09f*z,z-.13f,.142f,1.16f,.194f);
                edge=1.16f*Panel(x-.97f+.05f*z,z+.05f,.064f,1.04f,.089f);
            }
            if(Abs(d.x)>.36f)
            {
                float u=d.z/Abs(d.x), v=d.y/Abs(d.x);
                edge+=.94f*Panel(u-.15f,v-.225f,.92f,.046f,.076f);
                silk+=.29f*Panel(u,v+.12f,.97f,.084f,.117f);
            }
            return new Color(.97f*baseLight+silk+.78f*edge,
                baseLight+.931f*silk+.90f*edge,1.08f*baseLight+.86f*silk+edge,1);
        }

        // Project finite, feathered sources onto cube rays. Widths are in
        // emitter-plane units, so edges stay continuous across all six faces.
        static Color AwakeRadiance(Vector3 d)
        {
            float x=.996195f*d.x+.087156f*d.z, z=.996195f*d.z-.087156f*d.x, y=d.y;
            float h=y/Sqrt(d.sqrMagnitude);
            float top=Clamp01(h), low=Clamp01(-h*2.4f);
            float white=0, blue=0, warm=0;
            if(y>.24f)
            {
                float u=x/y, v=z/y;
                // Offset silk overhead, with a black gap and a narrow trailing
                // return. This shapes the hood without filling every roof normal.
                white=1.63f*Panel(u+.59f,v-.18f,.295f,1.57f,.275f)
                     +.38f*Panel(u+.61f,v+.12f,.50f,1.66f,.49f);
                blue=2.62f*Panel(u-.64f,v+.12f,.088f,1.83f,.09f)
                    +.90f*Panel(u-.86f,v+.14f,.042f,1.65f,.068f);
            }
            if(Abs(x)>.25f)
            {
                float u=z/Abs(x), v=y/Abs(x);
                // The elevated strip follows the shoulder. A dim low card
                // catches the sill and rim edge while keeping the wheels dark.
                float rail=Panel(u+.13f,v-.34f-.025f*u,1.88f,.067f,.073f);
                float silk=Panel(u-.24f,v-.55f,1.62f,.23f,.32f);
                float bounce=Panel(u-.15f,v+.24f,1.46f,.068f,.115f);
                if(x<0) warm+=1.98f*rail+.46f*silk;
                else blue+=2.61f*rail+.77f*silk;
                white+=.45f*bounce;
            }
            if(Abs(z)>.25f)
            {
                float u=x/Abs(z), v=y/Abs(z);
                if(z<0)
                {
                    blue+=1.38f*Panel(u-.23f,v-.29f,1.03f,.048f,.084f);
                    white+=.49f*Panel(u-.57f,v-.61f,.71f,.18f,.32f);
                }
                else
                {
                    // Keep a dark lens port on the front axis. The plate's
                    // moving highlight belongs to the independent sweep light.
                    warm+=1.54f*Panel(u+.38f,v-.61f,.77f,.116f,.17f);
                    blue+=1.88f*Panel(u-.79f,v-.35f,.057f,.38f,.085f);
                }
            }
            float room=.009f+.066f*top+.031f*low;
            return new Color(room*.88f+white*.96f+warm+blue*.75f,
                room*.98f+white*.98f+warm*.936f+blue*.88f,
                room*1.18f+white+warm*.842f+blue,1);
        }

        public StudioEnvironment()
        {
            bool hdr=SystemInfo.SupportsTextureFormat(TextureFormat.RGBAHalf);
            Day=NewMap("Softboxes / day",hdr);
            Night=NewMap("Softboxes / night",hdr);
            if (hdr)
            {
                var daylight=new Color[Size*Size];
                var moonlight=new Color[Size*Size];
                for (int face=0;face<6;face++)
                {
                    for (int j=0;j<Size;j++)
                    for (int i=0;i<Size;i++)
                    {
                        float u=(i+.5f)*(2f/Size)-1;
                        float v=(j+.5f)*(2f/Size)-1;
                        Vector3 ray=Direction(face,u,v);
                        ShadeHdr(ray,out daylight[j*Size+i],out moonlight[j*Size+i]);
                    }
                    Day.SetPixels(daylight,(CubemapFace)face,0);
                    Night.SetPixels(moonlight,(CubemapFace)face,0);
                }
            }
            else
            {
                var daylight=new Color32[Size*Size];
                var moonlight=new Color32[Size*Size];
                for (int face=0;face<6;face++)
                {
                    for (int j=0;j<Size;j++)
                    for (int i=0;i<Size;i++)
                    {
                        float u=(i+.5f)*(2f/Size)-1;
                        float v=(j+.5f)*(2f/Size)-1;
                        Vector3 ray=Direction(face,u,v);
                        Shade(ray,out daylight[j*Size+i],out moonlight[j*Size+i]);
                    }
                    Day.SetPixelData(daylight,0,(CubemapFace)face);
                    Night.SetPixelData(moonlight,0,(CubemapFace)face);
                }
            }
            // Generate the full 256..1 mip chains once and release CPU copies.
            Day.Apply(true,true);
            Night.Apply(true,true);
        }

        static Cubemap NewMap(string label,bool hdr,int size=Size) =>
            hdr ? new Cubemap(size,TextureFormat.RGBAHalf,true) {
                name=label,filterMode=FilterMode.Trilinear,wrapMode=TextureWrapMode.Clamp
            } : new Cubemap(size,GraphicsFormat.R8G8B8A8_SRGB,TextureCreationFlags.MipChain) {
                name=label,filterMode=FilterMode.Trilinear,wrapMode=TextureWrapMode.Clamp
            };

        static Vector3 Direction(int face,float u,float v)
        {
            switch(face)
            {
                case 0: return new Vector3(1,-v,-u);
                case 1: return new Vector3(-1,-v,u);
                case 2: return new Vector3(u,1,v);
                case 3: return new Vector3(u,-1,-v);
                case 4: return new Vector3(u,-v,1);
                default: return new Vector3(-u,-v,-1);
            }
        }

        // A rectangular source with a feathered edge in the emitter's own plane.
        // Projecting the ray onto a plane makes the strip curve over the fenders
        // and converge in the distance, without discontinuities at cube edges.
        static float Panel(float x,float y,float halfWidth,float halfHeight,float feather)
        {
            float distance=Min(halfWidth-Abs(x),halfHeight-Abs(y));
            float t=Clamp01(distance/feather+.5f);
            return t*t*(3-2*t);
        }

        static void RigWeights(Vector3 d,out float h,out float warm,out float cool,out float flag)
        {
            // A small fixed skew keeps the overhead rig off the vehicle centreline.
            // The user-controlled light angle is applied separately in the shader.
            float x=.985f*d.x+.174f*d.z, y=d.y, z=.985f*d.z-.174f*d.x;
            h=y/Sqrt(d.sqrMagnitude);
            warm=0; cool=0; flag=0;
            if (y>.28f)
            {
                // Parallel overhead diffusion frames and a thin separate rim strip.
                float sx=x/y, sz=z/y;
                warm=Panel(sx+.53f,sz-.18f,.225f,1.53f,.078f);
                cool=Max(Panel(sx-.696f,sz+.30f,.104f,1.70f,.054f),
                         .78f*Panel(sx-.946f,sz+.30f,.037f,1.63f,.045f));
                flag=Panel(sx+.015f,sz,.155f,1.56f,.12f);
            }
            if (Abs(x)>.29f)
            {
                // Side softboxes, above and just below the belt line. The lower,
                // dimmer floor bounce gives sloped doors a readable lower edge.
                float u=z/Abs(x), v=y/Abs(x);
                float strip=Panel(u+.21f,v-.30f,1.80f,.087f,.060f);
                float lip=Panel(u-.04f,v+.205f,1.70f,.034f,.054f);
                float column=Panel(u+.99f,v-.57f,.104f,.343f,.060f);
                if (x<0) warm=Max(warm,strip*.94f);
                else cool=Max(cool,strip*.91f);
                cool=Max(cool,Max(.66f*column,.38f*lip));
            }
            if (Abs(z)>.36f)
            {
                float u=x/Abs(z), v=y/Abs(z);
                // The horizontal rear bank profiles the sloping windscreen.
                if (z<0) cool=Max(cool,Panel(u-.23f,v-.59f,1.32f,.073f,.064f));
                else warm=Max(warm,.78f*Panel(u+.04f,v-.41f,1.28f,.067f,.082f));
                float kicker=Panel(Abs(u)-.83f,v-.45f,.060f,.426f,.063f);
                cool=Max(cool,kicker*.84f);
            }
        }

        static void ShadeHdr(Vector3 d,out Color day,out Color night)
        {
            RigWeights(d,out float h,out float warm,out float cool,out float flag);
            float sky=Clamp01((h-.025f)*1.33f);
            float ground=Clamp01((-h-.025f)*2.8f);
            Color a=Color.Lerp(Rgb(0x17202d),Rgb(0x7c8b9e),sky);
            Color b=Color.Lerp(Rgb(0x050911),Rgb(0x263b57),sky);
            a=Color.Lerp(a,Rgb(0x657181),ground).linear;
            b=Color.Lerp(b,Rgb(0x142034),ground).linear;
            if (flag>0)
            {
                a=Color.Lerp(a,new Color(.019f,.022f,.026f,1f),flag);
                b=Color.Lerp(b,new Color(.005f,.006f,.009f,1f),flag);
            }
            a=Color.Lerp(a,new Color(3.6f,3.25f,2.85f,1f),warm);
            b=Color.Lerp(b,new Color(2.2f,2.55f,3.2f,1f),warm);
            day=Color.Lerp(a,new Color(2.25f,2.75f,3.1f,1f),cool);
            night=Color.Lerp(b,new Color(1.15f,1.95f,2.4f,1f),cool);
            day.a=1f;
            night.a=1f;
        }

        static void Shade(Vector3 d,out Color32 day,out Color32 night)
        {
            RigWeights(d,out float h,out float warm,out float cool,out float flag);
            float sky=Clamp01((h-.025f)*1.33f);
            float ground=Clamp01((-h-.025f)*2.8f);
            Color a=Color.Lerp(Rgb(0x17202d),Rgb(0x7c8b9e),sky);
            Color b=Color.Lerp(Rgb(0x050911),Rgb(0x263b57),sky);
            a=Color.Lerp(a,Rgb(0x657181),ground);
            b=Color.Lerp(b,Rgb(0x142034),ground);
            if (flag>0)
            {
                a=Color.Lerp(a,Rgb(0x293440),flag);
                b=Color.Lerp(b,Rgb(0x0a111e),flag);
            }
            a=Color.Lerp(a,Rgb(0xfff5e9),warm);
            b=Color.Lerp(b,Rgb(0xe1edff),warm);
            day=Color.Lerp(a,Rgb(0xd7eeff),cool);
            night=Color.Lerp(b,Rgb(0x91d5ff),cool);
        }
    }
}
