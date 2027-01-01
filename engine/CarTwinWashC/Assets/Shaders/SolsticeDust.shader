Shader "CarTwin/SolsticeDust" {
 SubShader {
    Tags { "Queue"="Transparent-30" "RenderPipeline"="UniversalPipeline" "RenderType"="Transparent" }
    Pass {
        Tags { "LightMode"="UniversalForward" }
        Cull Off ZWrite Off ZTest LEqual Blend SrcAlpha OneMinusSrcAlpha
        HLSLPROGRAM
        #pragma target 3.5
        #pragma vertex DustVert
        #pragma fragment DustFrag
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        #include "HeliosAir.hlsl"
        float4 _DustHistory[44], _DustMotion[44];
        struct DustPixel {float4 pos:SV_POSITION; float4 seed:TEXCOORD0;float4 tint:TEXCOORD1;};
        DustPixel DustVert(float3 p:POSITION) {
            int index=(int)round(p.z);
            float4 birth=_DustHistory[index], impulse=_DustMotion[index];
            float t=_Time.y-birth.w;
            float a=saturate(t);
            float seed=frac(p.z*.618034+birth.w*.31);
            float rise=a*(1.-.47*a);
            float size=.106+rise*(.90+.30*seed+.17*impulse.z);
            float3 center=birth.xyz;
            center.xz+=a*a*float2(.54,.31)+impulse.xy*rise;
            center.y+=rise*(.62+.21*seed);
            float3 w=center+size*(UNITY_MATRIX_V[0].xyz*p.x+UNITY_MATRIX_V[1].xyz*p.y*.59);
            float3 view=GetWorldSpaceNormalizeViewDir(center);
            float glare=pow(saturate(-dot(view,_HeliosSun.xyz)),7.);
            float fade=smoothstep(0.,.11,t)*(1.-smoothstep(.29,.99,t));
            float opacity=fade*impulse.z*(.068+.022*seed);
            DustPixel o;
            o.pos=TransformWorldToHClip(w);
            if(t<0.||t>=1.)o.pos=float4(-2.,0.,0.,1.);
            o.seed=float4(p.xy,seed*51.,rise*impulse.w);
            o.tint=float4(HeliosSolarRGB()*float3(.42,.369,.288)*(.91+glare*.88),opacity);
            return o;
        }
        float FineHash(float2 uv) {
            float3 a=frac(uv.xyx*float3(.1031,.103,.0973));
            a+=dot(a,a.yzx+33.33);
            return frac((a.x+a.y)*a.z);
        }
        float FineNoise(float2 p) {
            float2 f=frac(p), u=f*f*(3.-2.*f), i=floor(p);
            return lerp(lerp(FineHash(i),FineHash(i+float2(1,0)),u.x),
                        lerp(FineHash(i+float2(0,1)),FineHash(i+1.),u.x),u.y);
        }
        half4 DustFrag(DustPixel i):SV_Target {
            float radius=dot(i.seed.xy,i.seed.xy);
            float2 c=i.seed.xy*1.92+i.seed.z+float2(i.seed.w,-abs(i.seed.w));
            float f=FineNoise(c)*.7+FineNoise(c*2.77)*.30;
            float edge=1.-smoothstep(.04,1.,radius);
            return half4(i.tint.rgb,i.tint.a*edge*edge*(.36+1.25*f));
        }
        ENDHLSL
    }
 }
 Fallback Off
}
