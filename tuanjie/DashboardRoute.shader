Shader "CarTwin/DashboardRoute"
{
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent+8" "RenderType"="Transparent" }
        Pass
        {
            Blend SrcAlpha OneMinusSrcAlpha
            ZWrite Off
            Cull Off
            Offset -3, -3
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex vert
            #pragma fragment frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"

            float _RouteWidth, _RouteProgress, _RouteMarker;
            half4 _RouteTint;
            struct Vertex { float3 p:POSITION; float2 uv:TEXCOORD0; float2 side:TEXCOORD1; };
            struct Pixel { float4 p:SV_POSITION; float2 uv:TEXCOORD0; };

            Pixel vert(Vertex v)
            {
                Pixel o;
                o.p=TransformObjectToHClip(v.p+float3(v.side.x,0,v.side.y)*_RouteWidth*(1-_RouteMarker));
                o.uv=v.uv;
                return o;
            }

            half4 frag(Pixel i):SV_Target
            {
                half3 border=half3(.035,.075,.12);
                if(_RouteMarker>.5)
                {
                    float radius=length(i.uv*2-1);
                    float alpha=1-smoothstep(.86,1,radius);
                    float rim=smoothstep(.40,.54,radius)*(1-smoothstep(.69,.83,radius));
                    float core=1-smoothstep(.14,.26,radius);
                    return half4(lerp(border,_RouteTint.rgb,max(core,rim)),alpha*max(.24,max(rim,core)));
                }
                float edge=abs(i.uv.y*2-1);
                float done=step(i.uv.x,_RouteProgress);
                half3 ink=lerp(half3(.10,1.02,.77),half3(.60,.73,.84),done);
                return half4(lerp(ink,border,smoothstep(.63,.88,edge)),(1-smoothstep(.89,1,edge))*.95);
            }
            ENDHLSL
        }
    }
}
