#ifndef CAR_HELIOS_ENV_INCLUDED
#define CAR_HELIOS_ENV_INCLUDED
// Scene hits only: the horizon, land and open sky remain live. Each preset
// stores six probes across the plant and eight around the inner service road.
TEXTURE2D_ARRAY(_HeliosLocalEnv);
SAMPLER(sampler_HeliosLocalEnv);
float _HeliosEnvReady;

float4 HeliosReadProbe(float2 uv, float layer, float lod)
{
    float4 p = SAMPLE_TEXTURE2D_ARRAY_LOD(_HeliosLocalEnv, sampler_HeliosLocalEnv, uv, layer, lod);
    // RGB = coverage * sqrt(radiance/4). Decode to premultiplied linear
    // radiance after trilinear sampling so uncovered texels cannot darken edges.
    return float4(4.0 * p.rgb * p.rgb / max(p.a,.00392), p.a);
}

float3 HeliosEnv(float3 world, float3 ray, float roughness)
{
    float r = saturate(roughness);
    float horizon = .022 + .67 * r * r;
    float3 background = lerp(HeliosLand(ray), HeliosSky(ray), smoothstep(-horizon,horizon,ray.y));
    float radius = length(world.xz);
    // Above parapets and outside the inner field, retain the analytic horizon.
    float locality = _HeliosEnvReady * (1.0 - smoothstep(9.,39.,world.y))
        * (1.0 - smoothstep(209.,393.,radius));
    UNITY_BRANCH if (locality <= .001) return background;
    float2 uv = .5 + float2(atan2(ray.x,ray.z + 1e-8) * .1591549431,
                            asin(clamp(ray.y,-1.,1.)) * .3183098862);
    float startLayer = 14.0 * clamp(floor(_HeliosFrame.x + .5),0.,2.);
    float lod = 5.0 * r;
    float outer = smoothstep(107.,164.,radius);
    float4 core = 0., ring = 0.;
    UNITY_BRANCH if (outer < 1.)
    {
        float t = world.x < 0. ? smoothstep(-64.,0.,world.x) : smoothstep(0.,70.,world.x);
        float layer = startLayer + (world.x < 0. ? 0. : 1.);
        float2 zLimits = lerp(float2(-30.,36.),
            world.x < 0. ? float2(-63.,40.) : float2(-22.,45.), world.x < 0. ? 1.-t : t);
        float z = smoothstep(zLimits.x,zLimits.y,world.z);
        float4 south = lerp(HeliosReadProbe(uv,layer,lod),HeliosReadProbe(uv,layer+1.,lod),t);
        float4 north = lerp(HeliosReadProbe(uv,layer+3.,lod),HeliosReadProbe(uv,layer+4.,lod),t);
        core = lerp(south,north,z);
    }
    UNITY_BRANCH if (outer > 0.)
    {
        float s = frac(atan2(world.x,-world.z + 1e-8) * .1591549431) * 8.;
        float a = min(7.,floor(s));
        float b = a < 7. ? a+1. : 0.;
        // Rotate both samples into the same radial frame. The tower stays
        // registered between azimuths; the inspection probe is 3.07 deg east.
        float2 uvA = uv + float2((s-a)*.125 - (a==0. ? .008536 : 0.),0.);
        float2 uvB = uv + float2((s-a-1.)*.125 - (b==0. ? .008536 : 0.),0.);
        ring = lerp(HeliosReadProbe(uvA,startLayer+6.+a,lod),HeliosReadProbe(uvB,startLayer+6.+b,lod),
                    smoothstep(0.,1.,s-a));
    }
    float4 hit = lerp(core,ring,outer) * locality;
    return background * (1.-hit.a) + hit.rgb;
}
#endif
