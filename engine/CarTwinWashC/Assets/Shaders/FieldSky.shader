Shader "CarTwin/FieldSky"
{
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
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURECUBE(_CarStudioEnvironment); SAMPLER(sampler_CarStudioEnvironment);
            float4 _CarLightFrame, _CarLighting, _CarQualityFlags;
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
                ray.xz=float2(dot(ray.xz,float2(_CarLightFrame.x,-_CarLightFrame.y)),
                              dot(ray.xz,_CarLightFrame.yx));
                half3 col=SAMPLE_TEXTURECUBE_LOD(_CarStudioEnvironment,sampler_CarStudioEnvironment,ray,0).rgb;
                bool hdrEnabled=_CarQualityFlags.z > 0.5;
                if (!hdrEnabled) col=min(col,1.0h);
                float d=length(ray-float3(.57886,.17365,-.79673));
                float disc=1-smoothstep(.005,.0067,d);
                float glow=exp(-d*75.0)+.24*exp(-d*15.0);
                half3 source=lerp(half3(1.0,.73,.46),half3(.36,.6,1.0),_CarLighting.x);
                half discScale=hdrEnabled ? lerp(6.0h,2.8h,_CarLighting.x) : lerp(1.5h,.9h,_CarLighting.x);
                half glowScale=hdrEnabled ? lerp(1.5h,.23h,_CarLighting.x) : lerp(.35h,.08h,_CarLighting.x);
                col+=source*(disc*discScale+glow*glowScale);
                return half4(col,1);
            }
            ENDHLSL
        }
    }
}
