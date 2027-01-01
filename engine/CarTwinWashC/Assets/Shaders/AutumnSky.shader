Shader "CarTwin/AutumnSky"
{
    Properties { _NoiseTex("Cloud density",2D)="gray" {} }
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry+480" "RenderPipeline"="UniversalPipeline" }
        Pass
        {
            Cull Off ZWrite Off ZTest LEqual
            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex SkyVertex
            #pragma fragment SkyFragment
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #include "AutumnAir.hlsl"
            TEXTURE2D(_NoiseTex); SAMPLER(sampler_NoiseTex);
            float _AutumnNight;
            float4 _CarQualityFlags;
            struct Vertex { float4 position : POSITION; };
            struct Pixel { float4 position : SV_POSITION; float3 ray : TEXCOORD0; };
            Pixel SkyVertex(Vertex v)
            {
                Pixel o;
                o.ray=v.position.xyz;
                o.position=TransformWorldToHClip(_WorldSpaceCameraPos+o.ray);
                o.position.z=UNITY_RAW_FAR_CLIP_VALUE*o.position.w;
                return o;
            }
            half4 SkyFragment(Pixel i) : SV_Target
            {
                float3 ray=normalize(i.ray);
                float3 lightDir=SafeNormalize(_MainLightPosition.xyz);
                float night=saturate(max(_AutumnNight,_GroveFilm.z));
                float up=saturate(ray.y);
                float chord=length(ray-lightDir);
                float facing=saturate(dot(lightDir,ray));
                float3 zenith=lerp(float3(.041,.157,.365),float3(.004,.008,.03),night);
                float3 horizon=GroveHorizon(ray,lightDir,night);
                float3 colour=lerp(zenith,horizon,exp2(-up*3.94));
                float3 source=lerp(float3(1.,.794,.527),float3(.46,.689,1.),night);
                float lit=lerp(1.,.16,night);
                float forward=facing*facing;
                forward*=forward;
                colour+=source*(.064*forward+.117*forward*forward)*lit;

                // Project the view onto a high, slowly advecting sheet.
                // A broad warp bends the thin cirrus streaks across the sky.
                float2 q=ray.xz/(.135+up)+_WorldSpaceCameraPos.xz*.00052+_Time.y*float2(.00125,-.00047);
                float2 p=float2(dot(q,float2(.63,.43)),dot(q,float2(-.81,1.39)));
                float4 broad=SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,p*.0034,0.);
                float vapor=.5+.55*(broad.r-.5);
                float lining=broad.b;
                UNITY_BRANCH if(_GroveFilm.y<.5)
                {
                    p+=.123*(broad.gb-.5);
                    float4 trail=SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,p*.0077,0.);
                    vapor+=.264*(trail.g-.5);
                    lining=.52*broad.b+.48*trail.r;
                    if(_GroveFilm.x>.5)
                    {
                        float4 curl=SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,p*.0181,0.);
                        vapor+=.132*(curl.b-.5);
                        if(_GroveFilm.x>1.5)
                        {
                            float2 streak=p*float2(.0237,.0615);
                            vapor+=.061*(SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,streak,0.).r-.5);
                        }
                    }
                }
                float cirrus=smoothstep(.558,.81,vapor)*smoothstep(.055,.245,up);
                float3 cloud=lerp(float3(.492,.585,.694),float3(.045,.068,.119),night);
                float edge=4.*cirrus*(1.-cirrus);
                cloud+=source*(.065+.52*forward+.36*edge*lining)*lit;
                colour=lerp(colour,cloud,cirrus*.51);

                // Keep the direct disc compact. Its surrounding shoulder carries
                // most of the warm hue, leaving blue sky between tree crowns.
                float disc=1.-smoothstep(.0041,.0059,chord);
                float aureole=.28*exp(-chord*10.8)+1.08*exp(-chord*52.);
                colour+=source*(aureole+disc*4.25)*lerp(1.,.34,night)*(1.-.81*cirrus);
                colour+=AutumnAir(_WorldSpaceCameraPos.xyz+ray*34.,lightDir,night);
                if (_CarQualityFlags.z<.5) colour=min(colour,1.0);
                return half4(colour,1);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
