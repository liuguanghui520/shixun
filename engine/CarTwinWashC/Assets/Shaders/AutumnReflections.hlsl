#ifndef CAR_AUTUMN_REFLECTIONS
#define CAR_AUTUMN_REFLECTIONS
TEXTURE2D(_AutumnCrownMap); SAMPLER(sampler_AutumnCrownMap);
float _AutumnActive, _AutumnNight;
float _GroveBlend;
TEXTURE2D(_GroveFace0); SAMPLER(sampler_GroveFace0);
TEXTURE2D(_GroveFace1);
TEXTURE2D(_GroveFace2);
TEXTURE2D(_GroveFace3);
TEXTURE2D(_GroveFace4);
TEXTURE2D(_GroveFace5);
float4 _GroveEye0, _GroveEye1, _GroveEye2, _GroveEye3, _GroveEye4, _GroveEye5;

// Each capture subtends 96 degrees. Reproject a finite reflection hit into
// its tilted camera and feather the three-degree overscan into the crown model.
float2 GroveUV(float3 q, float z)
{
    return .5 + .450202*q.xy/max(.1,z);
}
half3 LocalCanopy(half3 prior,float3 p,float3 d,float rough)
{
    if(_GroveBlend<=.001) return prior;
    float t= d.y<-.12 ? min(12.,max(.4,p.y)/(-d.y)) : lerp(13.5,9.,saturate(d.y));
    float3 hitPos=p+d*t, q, ad=abs(d);
    float2 uv;
    half3 reflected;
    float lod=clamp(.35+rough*6.2,0,5);
    if (ad.x>=max(ad.y,ad.z))
    {
        if(d.x>0) {
            q=hitPos-_GroveEye0.xyz; uv=GroveUV(float3(-q.z,q.y,0),q.x);
            reflected=SAMPLE_TEXTURE2D_LOD(_GroveFace0,sampler_GroveFace0,uv,lod).rgb;
        } else {
            q=hitPos-_GroveEye1.xyz; uv=GroveUV(q.zyx,-q.x);
            reflected=SAMPLE_TEXTURE2D_LOD(_GroveFace1,sampler_GroveFace0,uv,lod).rgb;
        }
    }
    else if(ad.z>ad.y)
    {
        if(d.z>0) {
            q=hitPos-_GroveEye2.xyz; uv=GroveUV(q,q.z);
            reflected=SAMPLE_TEXTURE2D_LOD(_GroveFace2,sampler_GroveFace0,uv,lod).rgb;
        } else {
            q=hitPos-_GroveEye3.xyz; uv=GroveUV(float3(-q.x,q.y,0),-q.z);
            reflected=SAMPLE_TEXTURE2D_LOD(_GroveFace3,sampler_GroveFace0,uv,lod).rgb;
        }
    }
    else
    {
        if(d.y>0) {
            q=hitPos-_GroveEye4.xyz; uv=GroveUV(float3(q.x,-q.z,0),q.y);
            reflected=SAMPLE_TEXTURE2D_LOD(_GroveFace4,sampler_GroveFace0,uv,lod).rgb;
        } else {
            q=hitPos-_GroveEye5.xyz; uv=GroveUV(q.xzy,-q.y);
            reflected=SAMPLE_TEXTURE2D_LOD(_GroveFace5,sampler_GroveFace0,uv,lod).rgb;
        }
    }
    float2 edge=abs(uv-.5);
    float valid=1.-smoothstep(.435,.499,max(edge.x,edge.y));
    float dominance=max(max(ad.x,ad.y),ad.z);
    float other=ad.x+ad.y+ad.z-min(min(ad.x,ad.y),ad.z)-dominance;
    valid*=smoothstep(0.,.11,dominance-other);
    half3 radiance=reflected*(1.04h+.22h*saturate(d.y));
    return lerp(prior,min(radiance,5.2h),valid*_GroveBlend*lerp(.85,.58,saturate(rough*1.8)));
}

// Approximate parallax in the moving paint and windows. The two samples
// intersect the lower boughs and crown layer of the planted canopy in metres.
half3 AutumnReflection(half3 environment,float3 pos,float3 ray,float rough)
{
    if (_AutumnActive < .5) return environment;
    if (ray.y <= -.12) return LocalCanopy(environment,pos,ray,rough);
    float slope=max(.14,ray.y);
    float2 lo=(pos.xz+ray.xz*(6.2-pos.y)/slope)/320+.5;
    float2 hi=(pos.xz+ray.xz*(11.8-pos.y)/slope)/320+.5;
    float mip=rough*5;
    half4 a=SAMPLE_TEXTURE2D_LOD(_AutumnCrownMap,sampler_AutumnCrownMap,lo,mip);
    half4 b=SAMPLE_TEXTURE2D_LOD(_AutumnCrownMap,sampler_AutumnCrownMap,hi,mip+.35);
    half3 low=a.rgb*(.65h+.55h*saturate(ray.y));
    half3 high=b.rgb*1.9h;
    half3 grove=lerp(high,low,a.a);
    float coverage=smoothstep(-.12,.12,ray.y)*saturate(a.a+(1-a.a)*b.a);
    half3 prior=lerp(environment,grove*lerp(1.0h,.083h,_AutumnNight),coverage*.94h);
    return LocalCanopy(prior,pos,ray,rough);
}
#endif
