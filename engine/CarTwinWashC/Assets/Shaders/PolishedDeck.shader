Shader "CarTwin/PolishedDeck"
{
    Properties
    {
        _MirrorTex ("Reflected vehicle", 2D) = "black" {}
        _Opacity ("Reflection weight", Range(0,1)) = .25
        _ContactBlur ("Contact hardening blur", Float) = 1
        [HideInInspector] _Stage ("0 disc, 1 satin base, 2 satin film", Float) = 0
        [HideInInspector] _DeckWrite ("Depth write", Float) = 0
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent" }
        Pass
        {
            Name "DeckReflection"
            Tags { "LightMode"="SRPDefaultUnlit" }
            Blend One OneMinusSrcAlpha
            ZWrite [_DeckWrite] Cull Back
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #pragma target 3.0
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            TEXTURE2D(_MirrorTex); SAMPLER(sampler_MirrorTex);
            float4 _PVAxles, _PVBody;
            float4 _AwakeSatin; // shot, practical floor light, reserved
            CBUFFER_START(UnityPerMaterial)
                float4 _MirrorTex_TexelSize;
                half _Opacity;
                half _ContactBlur;
                half _Stage;
                half _DeckWrite;
            CBUFFER_END
            struct Output {
                float4 positionCS : SV_POSITION;
                float4 uv : TEXCOORD0;
                float3 world : TEXCOORD1;
            };
            Output Vert(float3 positionOS : POSITION)
            {
                Output o;
                o.world=TransformObjectToWorld(positionOS);
                o.positionCS=TransformWorldToHClip(o.world);
                o.uv=ComputeScreenPos(o.positionCS);
                return o;
            }
            // Model-specific knuckle centres in metres. Front and rear contact
            // patches are wider and the axles are not symmetrical about z=0.
            float2 AxleDistance(float2 p)
            {
                float2 axle=p.y>0.0 ? _PVAxles.xy : _PVAxles.zw;
                return abs(float2(abs(p.x),p.y)-axle);
            }

            half4 Satin(float3 pos)
            {
                float2 p=pos.xz;
                float2 wheel=AxleDistance(p);
                float2 tyre=wheel/_PVBody.zw;
                float patch=exp2(-1.56*(tyre.x*tyre.x*tyre.x*tyre.x+tyre.y*tyre.y));
                float skirt=exp2(-dot(wheel,wheel)*.119/(_PVBody.w*_PVBody.w));
                float2 chassis=p/_PVBody.xy;
                chassis*=chassis;
                float body=chassis.x*chassis.x+chassis.y*chassis.y*chassis.y;
                float ambient=(1.0-.89*exp2(-1.14*body))*(1.0-.52*skirt)*(1.0-.96*patch);
                Light key=GetMainLight(TransformWorldToShadowCoord(pos));
                // Very broad pools on brushed graphite. The soft pools overlap
                // without a central outline, stage markings or a horizon seam.
                float2 cool=(p-float2(.96,-.58))*float2(.284,.218);
                float2 silk=(p-float2(-1.32,.92))*float2(.49,.295);
                float3 irradiance=float3(.007,.008,.010)
                    +float3(.028,.033,.041)*exp2(-dot(cool,cool))
                    +float3(.027,.025,.022)*exp2(-dot(silk,silk));
                float3 value=irradiance*ambient*lerp(.52,1.0,key.shadowAttenuation)*_AwakeSatin.y;
                float coverage=1.0-smoothstep(5.6,14.0,length(p));
                return half4(value*coverage,coverage);
            }

            half4 SatinFilm(float3 world,float2 uv,float NoV,float r)
            {
                float2 p=world.xz;
                float2 wheel=AxleDistance(p);
                float camRun=max(.15,length(_WorldSpaceCameraPos.xz-p));
                float d=length(max(abs(p)-float2(.88,2.19),0.0));
                float lift=d*max(.01,_WorldSpaceCameraPos.y)/camRun;
                // The underbody masks the far wheel arcs. Seen from the plate,
                // almost all the film falls in this deep occlusion zone.
                float side=smoothstep(.8,1.16,abs(p.x)/_PVBody.x);
                float end=smoothstep(.77,1.05,abs(p.y)/_PVBody.y);
                float outside=max(side,end);
                bool closeup=_AwakeSatin.x>2.5;
                float occlusion=closeup ? .006+.15*smoothstep(.82,1.06,p.y/_PVBody.y) : .035+.965*outside;
                float contact=smoothstep(.4,3.49,length(wheel)/_PVBody.w);
                float fade=(1.-smoothstep(7.1,12.4,r))*(1.-smoothstep(.034,.55,lift));
                float fresnel=.16+.84*pow(1.-NoV,3.);
                float weight=_Opacity*fade*fresnel*occlusion*_AwakeSatin.y;
                if(weight<.0002) return 0;

                // Trilinear filtering integrates the fine tread pattern and
                // avoids scattering distinct copies of the DRLs like sparse
                // mip-zero disk taps do. Keep the lobe longer along the floor.
                float blur=.78+1.22*contact+min(8.5,21.*lift)+(closeup ? 2.7 : 0.);
                float size=clamp(_MirrorTex_TexelSize.w/720.,.55,1.8);
                float lod=clamp(log2(max(1.,blur*size)),0.,3.65);
                if(_ContactBlur<.5h) lod=.55;
                float2 delta=float2(0.,abs(_MirrorTex_TexelSize.y)*exp2(lod)*.83);
                half4 reflected=SAMPLE_TEXTURE2D_LOD(_MirrorTex,sampler_MirrorTex,uv,lod)*.375h;
                reflected+=SAMPLE_TEXTURE2D_LOD(_MirrorTex,sampler_MirrorTex,uv+delta,lod)*.25h;
                reflected+=SAMPLE_TEXTURE2D_LOD(_MirrorTex,sampler_MirrorTex,uv-delta,lod)*.25h;
                reflected+=SAMPLE_TEXTURE2D_LOD(_MirrorTex,sampler_MirrorTex,uv+2.*delta,lod)*.0625h;
                reflected+=SAMPLE_TEXTURE2D_LOD(_MirrorTex,sampler_MirrorTex,uv-2.*delta,lod)*.0625h;
                half peak=max(reflected.r,max(reflected.g,reflected.b));
                reflected.rgb/=1.h+.58h*peak;
                return reflected*weight;
            }

            half4 Frag(Output i) : SV_Target
            {
                if(_Stage>.5h && _Stage<1.5h) return Satin(i.world);
                float2 uv=i.uv.xy/i.uv.w;
                uv.y=1.0-uv.y;
                float r=length(i.world.xz);
                float fade=1.0-smoothstep(2.61,3.35,r);
                float NoV=saturate(GetWorldSpaceNormalizeViewDir(i.world).y);
                float fresnel=.25+.75*pow(1.0-NoV,2.0);
                if(_Stage>1.5h) return SatinFilm(i.world,uv,NoV,r);
                // Premultiplied blur over a transparent clear colour.
                half4 sample0;
                if (_ContactBlur > 0.5h)
                {
                    // Mip-0 9-tap Vogel golden-angle disk contact-hardening blur.
                    float2 p = abs(i.world.xz);
                    float dTyre = length(AxleDistance(i.world.xz));
                    float2 dBox = max(p - _PVBody.xy*.88, 0.0);
                    float contactDist = min(dTyre, length(dBox) + 0.08);
                    float radius = lerp(0.15, 5.2, saturate(contactDist * 1.15));
                    float2 stepUV = _MirrorTex_TexelSize.xy * radius * float2(1.0, 1.35);
                    sample0  = SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv, 0) * .20h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + stepUV * float2(-0.184,  0.169), 0) * .10h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + stepUV * float2( 0.038, -0.431), 0) * .10h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + stepUV * float2( 0.340,  0.444), 0) * .10h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + stepUV * float2(-0.651, -0.115), 0) * .10h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + stepUV * float2( 0.633, -0.402), 0) * .10h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + stepUV * float2(-0.220,  0.799), 0) * .10h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + stepUV * float2(-0.467, -0.771), 0) * .10h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + stepUV * float2( 0.918,  0.307), 0) * .10h;
                }
                else
                {
                    float2 d = _MirrorTex_TexelSize.xy * float2(.8, 1.7);
                    sample0 = SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv, 0) * .32h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + d, 0) * .17h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv - d, 0) * .17h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + d * float2(-1, 1), 0) * .17h;
                    sample0 += SAMPLE_TEXTURE2D_LOD(_MirrorTex, sampler_MirrorTex, uv + d * float2(1, -1), 0) * .17h;
                }
                return sample0 * (_Opacity*fade*fresnel);
            }
            ENDHLSL
        }
    }
}
