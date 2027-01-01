Shader "CarTwin/DashboardMirrorMarker"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent+12" "RenderType"="Transparent" }
        Pass
        {
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            ZTest Always
            Cull Off
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Color.hlsl"

            float _DashboardMarkerSize;
            struct Vertex { float3 position:POSITION; float2 corner:TEXCOORD0; half4 tint:COLOR; };
            struct Pixel { float4 position:SV_POSITION; float2 corner:TEXCOORD0; half3 tint:TEXCOORD1; };

            Pixel vert(Vertex v)
            {
                Pixel o;
                o.position = TransformObjectToHClip(v.position);
                float aspectScale = _ScreenParams.y / _ScreenParams.x;
                o.position.xy += v.corner * float2(aspectScale, 1) * _DashboardMarkerSize * o.position.w;
                o.corner = v.corner;
                o.tint = SRGBToLinear(v.tint.rgb);
                return o;
            }

            half4 frag(Pixel i):SV_Target
            {
                float distance = abs(i.corner.x) + abs(i.corner.y);
                half3 fill = lerp(half3(.02,.04,.05), half3(.78,.87,.88), 1 - smoothstep(.77,.86,distance));
                fill = lerp(fill, i.tint, 1 - smoothstep(.51,.64,distance));
                return half4(fill, 1 - smoothstep(.89,1,distance));
            }
            ENDHLSL
        }
    }
}
