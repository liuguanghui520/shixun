Shader "CarTwin/DashboardFleetWorld"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        Pass
        {
            Cull Off
            ZWrite On
            ZTest LEqual
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            struct Vertex
            {
                float3 position:POSITION;
                float3 normal:NORMAL;
                half4 color:COLOR;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };
            struct Pixel { float4 position:SV_POSITION; half3 color:TEXCOORD0; };

            Pixel vert(Vertex v)
            {
                UNITY_SETUP_INSTANCE_ID(v);
                Pixel o;
                o.position = TransformObjectToHClip(v.position);
                Light sun = GetMainLight();
                half light = saturate(dot(sun.direction, TransformObjectToWorldNormal(v.normal)));
                o.color = v.color.rgb * (.42h + .64h * light * saturate(sun.color + .22h));
                return o;
            }

            half4 frag(Pixel i):SV_Target
            {
                return half4(i.color,1);
            }
            ENDHLSL
        }
    }
}
