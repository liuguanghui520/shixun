Shader "CarTwin/Panel12"
{
    Properties
    {
        [MainTexture] [NoScaleOffset] _BaseMap("Laminate / sRGB", 2D) = "white" {}
        [NoScaleOffset] _DetailTex("AO / roughness / metal / linear", 2D) = "white" {}
        [NoScaleOffset] _NormalTex("OpenGL RGB / linear", 2D) = "gray" {}
        _Dust("Settled dust", Range(0,1)) = 0
        _Hot("Inspection highlight", Range(0,1)) = 0
        _Night("Night mix", Range(0,1)) = 0
        _SkyTint("Sky radiance", Color) = (0.5,0.67,0.89,1)
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" "RenderPipeline"="UniversalPipeline" "Queue"="Geometry" }
        Cull Back
        ZWrite On

        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        CBUFFER_START(UnityPerMaterial)
            float4 _SkyTint;
            float _Night;
            float _Dust;
            float _Hot;
        CBUFFER_END
        #if defined(UNITY_INSTANCING_ENABLED)
            UNITY_INSTANCING_BUFFER_START(PV12Modules)
                UNITY_DEFINE_INSTANCED_PROP(float, _Dust)
                UNITY_DEFINE_INSTANCED_PROP(float, _Hot)
            UNITY_INSTANCING_BUFFER_END(PV12Modules)
            #define PV12_READ(k) UNITY_ACCESS_INSTANCED_PROP(PV12Modules,k)
        #else
            #define PV12_READ(k) k
        #endif
        ENDHLSL

        Pass
        {
            Name "PanelForward"
            Tags { "LightMode"="UniversalForwardOnly" }
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex PanelVS
            #pragma fragment PanelPS
            #pragma multi_compile_instancing
            #pragma multi_compile_fog
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE _MAIN_LIGHT_SHADOWS_SCREEN
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/BRDF.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/GlobalIllumination.hlsl"

            TEXTURE2D(_BaseMap);   SAMPLER(sampler_BaseMap);
            TEXTURE2D(_DetailTex); SAMPLER(sampler_DetailTex);
            TEXTURE2D(_NormalTex); SAMPLER(sampler_NormalTex);

            struct VertexIn
            {
                float3 positionOS : POSITION;
                float3 normalOS : NORMAL;
                float2 uv : TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };
            struct ToPixel
            {
                float4 clip : SV_POSITION;
                float3 world : TEXCOORD0;
                float2 uv : TEXCOORD1;
                half3 normalWS : TEXCOORD2;
                half fog : TEXCOORD3;
                UNITY_VERTEX_INPUT_INSTANCE_ID
                UNITY_VERTEX_OUTPUT_STEREO
            };

            ToPixel PanelVS(VertexIn v)
            {
                ToPixel o = (ToPixel)0;
                UNITY_SETUP_INSTANCE_ID(v);
                UNITY_TRANSFER_INSTANCE_ID(v,o);
                UNITY_INITIALIZE_VERTEX_OUTPUT_STEREO(o);
                o.world = TransformObjectToWorld(v.positionOS);
                o.clip = TransformWorldToHClip(o.world);
                o.normalWS = TransformObjectToWorldNormal(v.normalOS);
                o.uv = v.uv;
                o.fog = ComputeFogFactor(o.clip.z);
                return o;
            }

            float S12Fifth(float a)
            {
                float b = a*a;
                return b*b*a;
            }
            float S12Hash(float2 p)
            {
                float3 q = frac(p.xyx*float3(.1031,.1030,.0973));
                q += dot(q,q.yzx+33.33);
                return frac((q.x+q.y)*q.z);
            }
            float S12Field(float2 p)
            {
                float2 a = floor(p), f = frac(p);
                f = f*f*(3.0-2.0*f);
                return lerp(lerp(S12Hash(a),S12Hash(a+float2(1,0)),f.x),
                            lerp(S12Hash(a+float2(0,1)),S12Hash(a+1.0),f.x),f.y);
            }
            // The gradient and grains are in panel space. A fixed per-module
            // offset breaks repetition even when the batch shares one mesh.
            float DustFilm(float2 uv,float pix,float phase)
            {
                float2 m = uv*float2(1.110,2.254);
                float2 p = m + phase*float2(1.6,3.4);
                float clouds = S12Field(p*float2(6.8,4.4));
                float run = S12Field(p*float2(63,3.8)+clouds*.73);
                float edge = min(m.x,1.11-m.x);
                float settled = exp2(-max(0.,m.y-.009*run)*(35.-15.*clouds));
                float veil = .108+.139*clouds+.072*run+.34*settled+.156*exp2(-edge*97.);
                float grains = 1.-smoothstep(.00075,.0032,pix);
                UNITY_BRANCH if(grains>0.)
                {
                    float speck = S12Hash(floor(p*420.));
                    veil += grains*(.23*smoothstep(.91,.998,speck)+.048*(speck-.5));
                }
                return saturate(veil);
            }

            float3 PanelPSColor(ToPixel i)
            {
                float2 uv = i.uv;
                float2 dx = ddx(uv), dy = ddy(uv);
                float3 px = ddx(i.world), py = ddy(i.world);
                float pix = max(length(px),length(py));
                // UV-derived tangent frame works with meshes that omit tangents.
                // Normalize in float to keep a distant grazing panel stable.
                float signUV = (dx.x*dy.y-dx.y*dy.x<0.) ? -1. : 1.;
                float3 T = SafeNormalize(px*dy.y-py*dx.y)*signUV;
                float3 B = SafeNormalize(py*dx.x-px*dy.x)*signUV;
                float3 Ng = SafeNormalize(float3(i.normalWS));
                float3 V = GetWorldSpaceNormalizeViewDir(i.world);
                float ndv = saturate(dot(Ng,V));

                // Use a common footprint for all three maps. Slightly widen
                // the filter on shallow views of the subpixel bus ribbons.
                float aa = 1.045 + .36*(1.-ndv)*(1.-ndv);
                float2 ax = dx*aa, ay = dy*aa;
                float3 base = SAMPLE_TEXTURE2D_GRAD(_BaseMap,sampler_BaseMap,uv,ax,ay).rgb;
                float3 orm = saturate(SAMPLE_TEXTURE2D_GRAD(_DetailTex,sampler_DetailTex,uv,ax,ay).rgb);
                float3 ts = SAMPLE_TEXTURE2D_GRAD(_NormalTex,sampler_NormalTex,uv,ax,ay).xyz*2.-1.;
                float3 N = SafeNormalize(Ng*max(.4,ts.z)+ts.x*T+ts.y*B);
                float3 nx = ddx(N), ny = ddy(N);
                float variance = min(.07,.38*(dot(nx,nx)+dot(ny,ny)));
                float rough = clamp(sqrt(orm.g*orm.g+variance),.15,.9);
                float dust = saturate(PV12_READ(_Dust));
                float hot = saturate(PV12_READ(_Hot));
                float night = saturate(_Night);
                float film = 0.;
                float2 upright = float2(uv.x, B.y<0.? 1.-uv.y:uv.y);
                UNITY_BRANCH if (dust>.0001)
                {
                    float2 centre = i.world.xz + T.xz*((.5-uv.x)*1.110) + B.xz*((.5-uv.y)*2.254);
                    film = dust*DustFilm(upright,pix,S12Hash(floor(centre*2.+.211)));
                    rough = lerp(rough,.855,film);
                    N = SafeNormalize(lerp(N,Ng,film));
                }

                float nv = max(.001,saturate(dot(N,V)));
                Light sun = GetMainLight(TransformWorldToShadowCoord(i.world),i.world,half4(1,1,1,1));
                float3 L = sun.direction;
                float nl = saturate(dot(N,L));
                float3 H = SafeNormalize(V+L);
                float nh = saturate(dot(N,H));
                float vh = saturate(dot(V,H));
                // Keep a low cool floor even when the site switches to a
                // dark sky. Actual shadows and the light colour remain live.
                float3 dusk = lerp(float3(1.,1.,1.),float3(.52,.65,.83),night);
                float3 direct = sun.color*sun.shadowAttenuation*sun.distanceAttenuation*dusk;
                float3 hemi = max(0.,SampleSH(N))*dusk;
                float3 sky = max(0.,_SkyTint.rgb)*lerp(1.,.062,night);
                float3 R = reflect(-V,N);
                float2 screen = GetNormalizedScreenSpaceUV(i.clip);
                float3 probe = max(0.,GlossyEnvironmentReflection(R,i.world,rough,1.,screen));
                float skyWeight = smoothstep(-.065,.43,R.y);
                float3 env = .72*probe*dusk + sky*(.044+.24*skyWeight);
                // Combined AR glass + silicon. The buried metallic wires keep
                // a glass Fresnel layer instead of reflecting like bare chrome.
                float metal = saturate(orm.b)*(1.-film);
                float grazing = (1.-nv)*(1.-nv);
                float3 albedo = base*lerp(float3(1,1,1),float3(.73,1.04,1.32),grazing);
                albedo = lerp(albedo,float3(.336,.262,.166),film);
                float3 f0 = lerp(float3(.027,.031,.039),max(base,.055),.52*metal);
                float3 fresnel = f0+(max(1.-rough,f0)-f0)*S12Fifth(1.-nv);
                float3 bounce = (.031+.085*sky+hemi)*orm.r;
                float3 color = albedo*(1.-.57*metal)*(1.-fresnel)*(bounce+.86*nl*direct);
                color += env*fresnel*orm.r*(1.-.53*film);

                // Isotropic GGX with correlated Smith masking. Compress only
                // the sun glint, preserving dark cell and contact contrast.
                float a2 = max(.001,rough*rough*rough*rough);
                float d = 1.+nh*nh*(a2-1.);
                float gV = nl*sqrt(a2+(1.-a2)*nv*nv);
                float gL = nv*sqrt(a2+(1.-a2)*nl*nl);
                float vis = .5/max(.0001,gV+gL);
                float3 Fs = f0+(1.-f0)*S12Fifth(1.-vh);
                float3 glint = direct*nl*Fs*vis*(a2/max(1.e-7,PI*d*d));
                color += glint/(1.+1.6*max(glint.r,max(glint.g,glint.b)));
                UNITY_BRANCH if (hot>.0001)
                {
                    // Local inspection marker at one lower half-cell. This
                    // false-colour cue is illustrative, not a temperature map.
                    float2 q = (upright*float2(1110.,2254.)-float2(647.,795.5))/float2(91.,45.5);
                    float2 e = q-float2(.19,-.09);
                    float h = exp2(-dot(e,e)*4.6);
                    float mask = 1.-smoothstep(.88,1.05+min(.15,pix*3.),max(abs(q.x),abs(q.y)));
                    float3 heat = lerp(float3(.62,.033,.004),float3(1.25,.66,.079),h);
                    color = lerp(color,heat,hot*mask*(.32+.64*h));
                }
                return color;
            }

            half4 PanelPS(ToPixel i) : SV_Target
            {
                UNITY_SETUP_INSTANCE_ID(i);
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(i);
                return half4(MixFog(PanelPSColor(i),i.fog),1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode"="ShadowCaster" }
            ColorMask 0
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex ShadowPassVertex
            #pragma fragment ShadowPassFragment
            #pragma multi_compile_instancing
            #pragma multi_compile_vertex _ _CASTING_PUNCTUAL_LIGHT_SHADOW
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/CommonMaterial.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/Shaders/ShadowCasterPass.hlsl"
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode"="DepthOnly" }
            ColorMask R
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex DepthOnlyVertex
            #pragma fragment DepthOnlyFragment
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/Shaders/DepthOnlyPass.hlsl"
            ENDHLSL
        }
    }
    FallBack Off
}
