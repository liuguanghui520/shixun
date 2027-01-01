Shader "CarTwin/StationGuide" {
Properties { _Length("Distance",Float)=260 _Night("Night",Float)=0 }
SubShader { Tags {"RenderPipeline"="UniversalPipeline" "Queue"="Transparent" "RenderType"="Transparent"}
Pass { Blend SrcAlpha OneMinusSrcAlpha ZWrite Off Cull Off Offset -2,-2
HLSLPROGRAM
#pragma vertex vert
#pragma fragment frag
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
float _Length,_Night;
struct V{float4 p:SV_POSITION;float2 uv:TEXCOORD0;};
V vert(float3 p:POSITION,float2 uv:TEXCOORD0){V o;o.p=TransformObjectToHClip(p);o.uv=uv;return o;}
half4 frag(V i):SV_Target{
 float y=abs(i.uv.y-.5)*2, d=i.uv.x*_Length-_Time.y*3.1;
 float a=max(.012,fwidth(y)),s=1-smoothstep(.09,.09+a,y);
 float pulse=(1-smoothstep(.07,.31,abs(frac((d+.4*y)/4.)-.5)))*(1-smoothstep(.45,.78,y));
 float3 traceColor=lerp(float3(.02,.48,.74),float3(.40,1.75,2.12),s*.8+pulse*.2);
 return half4(traceColor,(saturate(.37*(1-y)+.70*s+.65*pulse))*.95);
}
ENDHLSL
} } }

