#ifndef CARTWIN_AWAKE_LIGHTING_INCLUDED
#define CARTWIN_AWAKE_LIGHTING_INCLUDED

// Scene globals. Kept out of Properties and UnityPerMaterial so one change
// updates both the camera and the reflected-deck render.
float _AwakeShot;
float _AwakeSweep;
float4 _AwakeFleet;

bool AwakeShotEnabled()
{
    return _AwakeShot == 1.0 || _AwakeShot == 2.0 || _AwakeShot == 3.0;
}

float AwakeHash(float3 p)
{
    float3 q = frac(p * float3(.1031, .11369, .13787));
    q += dot(q, q.yzx + 19.19);
    return frac((q.x + q.z) * q.y);
}

// Compact tetrahedral interpolation. The physical field is shared across UV
// cuts and separate doors. No time seed and no camera/pixel-space anchoring.
float AwakeTexture(float3 p)
{
    float3 b = floor(p);
    float3 f = frac(p);
    float3 s = step(f.yzx, f);
    float3 hi = s * (1.0 - s.zxy);
    float3 lo = 1.0 - (1.0 - s) * s.zxy;
    float top = max(max(f.x, f.y), f.z);
    float bottom = min(min(f.x, f.y), f.z);
    float mid = f.x + f.y + f.z - top - bottom;
    float4 w = float4(1.0 - top, top - mid, mid - bottom, bottom);
    return dot(w, float4(AwakeHash(b), AwakeHash(b + hi), AwakeHash(b + lo),
                         AwakeHash(b + 1.0))) - .5;
}

float AwakePanel(float2 delta, float2 extents, float feather)
{
    float2 d = abs(delta) - extents;
    float sdf = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
    return 1.0 - smoothstep(-feather, feather, sdf);
}

// Finite world-space diffusion frames. Analytic intersection avoids faceting
// and follows changing surface normals on the doors, hood and laminated glass.
float3 AwakeBoxes(float3 p, float3 ray, float roughness)
{
    if (_AwakeFleet.w > .01) p /= _AwakeFleet.w;
    float spread = .052 + .61 * roughness * roughness;
    float side = ray.x >= 0.0 ? 1.0 : -1.0;
    float t = (3.52 - p.x * side) / max(abs(ray.x), .045);
    float2 yz = p.yz + ray.yz * t;
    float bank = AwakePanel(float2(yz.y, yz.x - 1.66 - .061 * yz.y),
                            float2(3.20, .175), spread + .064);
    float edge = AwakePanel(float2(yz.y - .26, yz.x - .49 + .032 * yz.y),
                            float2(2.43, .041), spread);

    t = (3.67 - p.y) / max(ray.y, .045);
    float2 xz = p.xz + ray.xz * t;
    float ceiling = AwakePanel(float2(xz.x + 1.06 - .108 * xz.y, xz.y - .11),
                                float2(.37, 3.36), spread + .115);
    float returnStrip = AwakePanel(float2(xz.x - 1.46 + .062 * xz.y, xz.y + .21),
                                    float2(.125, 2.94), spread + .045);

    t = (4.41 - p.z) / max(ray.z, .045);
    float2 xy = p.xy + ray.xy * t;
    float kicker = AwakePanel(float2(abs(xy.x + .115 * xy.y) - 1.77, xy.y - 1.18),
                               float2(.125, .83), spread + .038);
    ceiling *= smoothstep(.05, .21, ray.y);
    returnStrip *= smoothstep(.05, .21, ray.y);
    kicker *= smoothstep(.05, .21, ray.z);
    float cool = max(max(ceiling, kicker * .89), bank * .91);
    float warm = max(returnStrip, edge * .38);
    return (float3(1.78, 2.04, 2.33) * cool + float3(1.83, 1.55, 1.19) * warm)
           / (1.0 + 3.2 * roughness * roughness);
}

// Compress the specular lobe independently of the pigment. A continuous
// first derivative at the knee avoids an edge when a panel slides past it.
float3 AwakeShoulder(float3 radiance, float knee, float span)
{
    float peak = max(radiance.r, max(radiance.g, radiance.b));
    float excess = max(peak - knee, 0.0);
    return radiance * ((knee + span * excess / (span + excess)) / max(peak, knee));
}

// Tilted front rail in metres, 48 cm ahead of the registration plate.
// From +Z looking at the car, image-right is world -X. Return diffuse
// footprint and reflected source independently for each surface finish.
float2 AwakeRail(float3 p, float3 n, float3 reflection, float roughness)
{
    if (_AwakeShot != 3.0 || _AwakeSweep < 0.0 || _AwakeSweep > 1.0)
        return float2(0.0, 0.0);
    // Uniform scaling preserves world-space incidence and reflection angles.
    if (_AwakeFleet.z > .01)
        p = (p - float3(0.0, _AwakeFleet.xy)) / _AwakeFleet.z + float3(0.0, .269, 2.243);
    float centerX = (.5 - _AwakeSweep) * 1.03;
    float3 center = float3(centerX, .269, 2.723);
    float3 along = float3(-.438, .899, 0.0);
    float3 across = float3(.899, .438, 0.0);
    float3 q = p - center;
    float height = dot(q, along);
    float3 toLamp = along * clamp(height, -.335, .335) - q;
    float rangeSq = max(dot(toLamp, toLamp), .001);
    float facing = saturate(dot(n, toLamp * rsqrt(rangeSq)));
    // Shutters clear the grille before the disabled state. No wrapping or
    // dependence on camera coordinates, elapsed time or the colour buffer.
    float shutter = smoothstep(0.0, .082, min(_AwakeSweep, 1.0 - _AwakeSweep));
    float front = smoothstep(1.73, 2.145, p.z) * shutter;
    float falloff = .269 / (.04 + rangeSq);

    // A louvred source produces a bright ribbon and a broad skirt. Depth
    // defocus grows on surfaces recessed behind the plate, e.g. grille bars.
    float offset = dot(q, across);
    float width = .023 + .019 * roughness + .095 * max(0.0, -q.z - .48);
    float x = offset / width;
    float pool = .76 * exp2(-1.24*x*x) + .24 * exp2(-155.0*offset*offset);
    pool *= facing * falloff * (1.0 - smoothstep(.31, .43, abs(height)));

    // The specular core slides with the actual half-vector. A bevel and a
    // curved lip can therefore catch it before or after the diffuse ribbon.
    float3 hit = q + reflection * (-q.z / max(.065, reflection.z));
    float2 local = float2(dot(hit, across), dot(hit, along));
    float blur = .012 + .053 * roughness;
    float shape = AwakePanel(local, float2(.021, .335), blur);
    shape *= .65 + .35 * exp2(-2200.0 * local.x * local.x);
    shape *= smoothstep(.07, .36, reflection.z) * (1.0 - .47 * roughness);
    return front * float2(pool, shape * min(1.0, falloff));
}

// Only the narrow machined surround on the front of the stationary RS.
// Other parts in the same Graphite_Alloy batch are outside this volume.
float AwakeRim(float3 p)
{
    float2 d = abs(p.xy - float2(0.0, .269)) - float2(.212, .048);
    float edge = length(max(d, 0.0)) + min(max(d.x, d.y), 0.0);
    float ring = smoothstep(.0051, .0060, edge) * (1.0 - smoothstep(.0122, .0133, edge));
    return ring * step(2.2335, p.z) * step(p.z, 2.2446);
}

#endif
