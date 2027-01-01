Shader "CarTwin/StationMetal" {
Properties {
_Back("Double glass",2D)="white"{}
_Rear("Rear ORM",2D)="white"{}
_Metal("Galvanised sheet",2D)="white"{}
_Grain("Spangle",2D)="gray"{}
_Brush("Aluminium",2D)="gray"{}
 _Night("Night",Float)=0 }
SubShader { Tags{"RenderPipeline"="UniversalPipeline" "RenderType"="Opaque"}
Pass { Tags{"LightMode"="UniversalForward"} Cull Off
HLSLPROGRAM
#pragma target 3.5
#pragma vertex vert
#pragma fragment frag
#pragma multi_compile_instancing
#pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
#pragma multi_compile_fragment _ _SHADOWS_SOFT
#include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
struct In{float3 p:POSITION;float3 n:NORMAL;float4 c:COLOR;float2 uv:TEXCOORD0; UNITY_VERTEX_INPUT_INSTANCE_ID };
struct Out{float4 p:SV_POSITION;float3 w:TEXCOORD0;float3 n:TEXCOORD1;float4 c:COLOR;float2 uv:TEXCOORD2;};
float _Night;
TEXTURE2D(_Back); SAMPLER(sampler_Back);
TEXTURE2D(_Rear); TEXTURE2D(_Metal); TEXTURE2D(_Grain); TEXTURE2D(_Brush);
SAMPLER(sampler_Metal);
Out vert(In i){ UNITY_SETUP_INSTANCE_ID(i);Out o;o.w=TransformObjectToWorld(i.p);o.p=TransformWorldToHClip(o.w);o.n=TransformObjectToWorldNormal(i.n);o.c=i.c;o.uv=i.uv;return o;}
half4 frag(Out i):SV_Target{
 float3 N=normalize(i.n),V=GetWorldSpaceNormalizeViewDir(i.w);
 float dist=distance(i.w,_WorldSpaceCameraPos);
 Light key=GetMainLight(TransformWorldToShadowCoord(i.w));
 float3 H=SafeNormalize(key.direction+V);
 float m=saturate(i.c.a);
 float3 base=i.c.rgb*i.c.rgb;
 if(dist<54.){
   if(m>.037 && m<.053){
       float3 laminate=SAMPLE_TEXTURE2D(_Back,sampler_Back,i.uv).rgb;
       float3 orm=SAMPLE_TEXTURE2D(_Rear,sampler_Back,i.uv).rgb;
       base=laminate*orm.r*1.68+float3(.009,.014,.021);
       m=orm.b;
   } else if(m>.72 && m<.9){
       float2 xy=i.uv;
       float3 plate=SAMPLE_TEXTURE2D(_Metal,sampler_Metal,xy).rgb;
       float3 grain=SAMPLE_TEXTURE2D(_Grain,sampler_Metal,xy).rgb;
       float3 rail=SAMPLE_TEXTURE2D(_Brush,sampler_Metal,xy).rgb;
       base=lerp(plate,rail,step(.713,i.c.r));
       N=normalize(N+(grain-.5)*float3(.17,.13,.0));
   }
 }
 float3 sky=lerp(float3(.42,.32,.24),float3(.50,.64,.79),N.y*.5+.5);
 float3 R=reflect(-V,N);
 float fres=pow(1-saturate(dot(V,N)),5);
 float lam=saturate(dot(key.direction,N)) * key.shadowAttenuation;
 float spec=pow(saturate(dot(N,H)),lerp(12,118,m))*lam;
 float ao=lerp(.38,1,saturate(i.w.y*.78+.12));
 float3 c=(sky*(.7-.33*m)+(.12+.39*m)*(R.y*.5+.5)*float3(.88,.92,1.05))*base*ao;
 c+=fres*float3(.2,.26,.32)*(.3+m)*ao;
 c*=lerp(1,.19,_Night);
 c+=key.color*(base*lam*(.8-.48*m)+spec*(.09+1.65*m));
 return half4(lerp(c,lerp(float3(.59,.53,.448),float3(.038,.068,.126),_Night),1-exp(-dist*.00064)),1);
}
ENDHLSL
}
UsePass "Universal Render Pipeline/Lit/ShadowCaster"
} }
