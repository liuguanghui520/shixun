#ifndef CAR_HELIOS_DUST_INCLUDED
#define CAR_HELIOS_DUST_INCLUDED

// Test along the light to estimate blocker distance on receivers. No
// texture-gather on the depth format: works with web comparison samplers.
float HeliosCompare(float3 pos)
{
#if defined(MAIN_LIGHT_CALCULATE_SHADOWS) && !defined(_MAIN_LIGHT_SHADOWS_SCREEN)
    float4 sc=TransformWorldToShadowCoord(pos);
    if(BEYOND_SHADOW_FAR(sc))return 1.;
    return SAMPLE_TEXTURE2D_SHADOW(_MainLightShadowmapTexture,sampler_LinearClampCompare,sc.xyz);
#else
    return 1.;
#endif
}

float HeliosContact(float3 world,float dist,float raw)
{
    UNITY_BRANCH if(_HeliosFrame.y<2.5 || _HeliosCapture>.5 || _HeliosFrame.z<.5 ||
        dist>33. || _HeliosSun.w<.5 || raw>.999 || raw<.07)return raw;
    float3 lightDir=_HeliosSun.xyz;
    float3 org=world+float3(0,.003,0);
    float nearHit=1.-HeliosCompare(org+lightDir*.48);
    float farHit=1.-HeliosCompare(org+lightDir*2.45);
    float radius=.008+nearHit*.009+farHit*.025;
    float2 axis=normalize(lightDir.xz);
    float2 along=axis*radius/max(.35,lightDir.y);
    float2 side=float2(-axis.y,axis.x)*radius;
    float mean=0.;
    [unroll] for(int n=0;n<8;n++){
        float theta=2.399963*(float)n;
        float2 d=(cos(theta)*along+sin(theta)*side)*sqrt((n+.5)*.125);
        mean+=HeliosCompare(org+float3(d.x,.0,d.y));
    }
    return lerp(raw,.06+.94*mean*.125,.53*(1.-smoothstep(18.,33.,dist)));
}

// Single-scattering in the first tens of metres. A visibility integral
// modulates forward scatter; sky and probe captures are excluded.
float3 HeliosDust(float3 col,float3 world)
{
    float3 path=world-_WorldSpaceCameraPos;
    float rangeM=length(path);
    float3 ray=path/max(rangeM,.001);
    float mu=saturate(dot(ray,_HeliosSun.xyz));
    UNITY_BRANCH if(_HeliosCapture>.5 || _HeliosFrame.y<1.5 || _HeliosFrame.z<.5 ||
        _HeliosSun.w<.5 || _WorldSpaceCameraPos.y>48. || mu<.46 || rangeM<3.)return col;
    float dist=min(38.,rangeM);
    float visibility=0.;
    int steps=_HeliosFrame.y>2.5?8:4;
    [loop] for(int j=0;j<steps;j++){
        float u=(j+.5)/steps;
        float3 p=_WorldSpaceCameraPos+ray*dist*u;
        float beam=lerp(HeliosCompare(p),1.,smoothstep(13.,36.,dist*u));
        visibility+=beam*exp(-max(0.,p.y)*.062);
    }
    float phase=smoothstep(.46,1.,mu)*(.078+.65*pow(mu,12.));
    return col+HeliosSolarRGB()*visibility/steps*phase*dist*.0085*(.62+.38*HeliosGold());
}
#endif
