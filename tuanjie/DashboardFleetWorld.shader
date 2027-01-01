Shader "CarTwin/DashboardFleetWorld"
{
    Properties
    {
        _FleetTint("Marker color", Color) = (1,1,1,1)
        [Enum(UnityEngine.Rendering.CompareFunction)] _FleetDepth("Depth Test", Float) = 4
        [Toggle] _FleetWriteDepth("Write Depth", Float) = 1
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
        Pass
        {
            Cull Off
            ZWrite [_FleetWriteDepth]
            ZTest [_FleetDepth]
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #pragma multi_compile_instancing
            #pragma multi_compile_local _ FLEET_MARKER
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _FleetTint;
            CBUFFER_END

            struct Vertex
            {
                float3 position:POSITION;
                float3 normal:NORMAL;
                half4 color:COLOR;
                float2 uv:TEXCOORD0;
                UNITY_VERTEX_INPUT_INSTANCE_ID
            };
            struct Pixel { float4 position:SV_POSITION; half3 color:TEXCOORD0; float2 uv:TEXCOORD1; };

            Pixel vert(Vertex v)
            {
                UNITY_SETUP_INSTANCE_ID(v);
                Pixel o;
                o.position = TransformObjectToHClip(v.position);
                o.uv = v.uv * 2 - 1;
#if defined(FLEET_MARKER)
                float4 tip = TransformObjectToHClip(float3(0,0,1));
                float2 aspect = float2(_ScreenParams.x / _ScreenParams.y, 1);
                float2 delta = (tip.xy * o.position.w - o.position.xy * tip.w) * aspect;
                float2 heading = dot(delta,delta) > 1e-10 ? normalize(delta) : float2(0,1);
                float2 offset = float2(heading.y,-heading.x) * o.uv.x + heading * o.uv.y;
                o.position.xy += offset / aspect * .019f * o.position.w;
                o.color = _FleetTint.rgb;
#else
                Light sun = GetMainLight();
                half light = saturate(dot(sun.direction, TransformObjectToWorldNormal(v.normal)));
                o.color = v.color.rgb * (.42h + .64h * light * saturate(sun.color + .22h));
#endif
                return o;
            }

            half4 frag(Pixel i):SV_Target
            {
#if defined(FLEET_MARKER)
                float arrow = max(abs(i.uv.x) - (.56f - .56f * i.uv.y), -.76f - i.uv.y);
                clip(-arrow);
                return half4(lerp(i.color, half3(.025,.06,.08), smoothstep(-.22,-.09,arrow)),1);
#else
                return half4(i.color,1);
#endif
            }
            ENDHLSL
        }
    }
}
