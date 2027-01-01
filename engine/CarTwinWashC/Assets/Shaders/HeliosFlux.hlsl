#ifndef CAR_HELIOS_FLUX_INCLUDED
#define CAR_HELIOS_FLUX_INCLUDED

// HeliosAir.hlsl precedes this include. World XZ is east/north.
// Map columns start at the centre of the south panel; U is periodic.
TEXTURE2D(_HeliosFluxMap);
SAMPLER(sampler_HeliosFluxMap);

float HeliosFluxBearing(float2 xz)
{
    return atan2(xz.x, -xz.y) * .15915494309;
}

float4 HeliosFluxSample(float turns, float heightM)
{
    // Linear RGB bytes, centres on both end elevations (223, 241).
    float2 st = float2(turns + .5/144., (saturate((heightM-223.)/18.)*48. + .5)/49.);
    return SAMPLE_TEXTURE2D_LOD(_HeliosFluxMap, sampler_HeliosFluxMap, st, 0.);
}

float3 HeliosReceiver(float3 world, float3 N, float3 V, float2 uv, float distanceM)
{
    // Use tower01's actual polygon chords, not the discontinuous cylinder UVs.
    // Radius 9, 41 mm panel breaks, 56 tubes per chord at 41.223 mm pitch.
    float turns = HeliosFluxBearing(world.xz);
    float panel = floor(24.*turns+.5);
    float s, c;
    sincos(panel * .2617993878, s, c);
    float2 outward = float2(s,-c);
    float across = dot(world.xz, float2(c,s));
    float look = saturate(dot(V.xz,outward));
    float front = saturate(dot(N.xz,outward));
    float h = world.y-232.;

    // Perspective footprint, independent of mesh derivatives and valid in a
    // divergent material branch. Fade fine contrast before it can alias.
    float viewportM = 2.*distanceM / max(.001,abs(UNITY_MATRIX_P._m11));
    float pixelM = viewportM / max(1.,_ScaledScreenParams.y);
    float dxM = pixelM / max(.12,look);
    float tubeMix = (1.-smoothstep(.009,.024,dxM)) * saturate(_HeliosFrame.y);
    // Measure angular distance to the same 24 panel boundaries on the
    // tube crests, seats and LOD returns. Projected tube positions alone
    // differ at a groove, causing individual sections of a slit to vanish.
    float jointM=(.5-abs(24.*turns-panel))*2.35591;
    float sigma=sqrt(.00112+.245*dxM*dxM);
    float side=exp2(-.72134752*jointM*jointM/(sigma*sigma));
    float joint=1.-.91*side*saturate(.055/sigma);
    float endM = 9.-abs(h);
    float collar = smoothstep(-.08,.32+min(.36,pixelM),endM);
    float lip = smoothstep(.04,1.75,endM);

    // A tiny moving perturbation of the illumination only. Mesh boundaries,
    // physical tube pitch and the dark seats of the headers never move.
    float shimmer = 0.;
    if (_HeliosFrame.y >= 2. && _HeliosCapture < .5 && distanceM < 200.) {
        float flow = h*2.05 - _Time.y*1.32;
        float phase = dot(world.xz,float2(2.17,1.78));
        shimmer = sin(flow + 1.7*sin(phase + .63*flow))
                * sin(phase*1.74 - .47*flow) * (1.-smoothstep(82.,200.,distanceM));
    }
    float4 sampleFlux = HeliosFluxSample(turns,world.y+.048*shimmer);
    float energy = dot(sampleFlux.rg,float2(512.,2.)/257.) * _HeliosSun.w;
    float tube = 1.;
    if (tubeMix > 0.) {
        // The true tube crests are half a pitch away from the chord origin.
        float cycle = across / .041222705;
        float crown = .5-.5*cos(6.28318531*cycle);
        float seat = smoothstep(.002,.219,crown);
        float roll = .107 + .63*seat + .29*sqrt(saturate(crown)) + .146*front*seat;
        float channel = floor(cycle+28.);
        float oxide = .033*sin(channel*2.31+panel*.67) + .019*cos(channel*.73+h*.18);
        tube = lerp(1.,roll*(1.+oxide),tubeMix);
    }
    // Eight groups of seven tubes per chord. Resolve the group returns as
    // individual cylinders become subpixel; carry their average to distance.
    float group=across/.28855894;
    float endcap=abs(frac(group+.5)-.5);
    float f=1.-smoothstep(.063,.16,dxM);
    float groove=(1.-smoothstep(.017,.096+.86*dxM/.28855894,endcap))
        *saturate(.036/max(.003,dxM));
    float grouping=.011+.055*sin(group*1.65+panel*1.78)-.47*groove;
    tube*=1.+grouping*f;
    float resolved=1.-smoothstep(.36,1.15,dxM);
    float panelReturn=.102*sin(panel*2.03)+.046*cos(4.31*panel+.31*h);
    tube*=1.+panelReturn*resolved;
    float facing = .64 + .36*smoothstep(.04,.85,look);
    float incidence = saturate(dot(N.xz,outward)-N.y*sampleFlux.b);
    float surface = lerp(1.,.76+.24*incidence,tubeMix);
    float body = joint * collar * (.50+.50*lip) * facing * surface * tube;
    float3 coatN = lerp(float3(outward.x,0.,outward.y),N,tubeMix);
    float3 shell = float3(.032,.039,.046) * (1.04-.52*tubeMix*(1.-front)+.21*saturate(dot(coatN,_HeliosSun.xyz)));
    shell *= (.46+.54*joint) * (.62+.38*collar);
    // The emissive centre is ivory; the falloff warms before the graphite
    // becomes visible. A small projected source gets more headroom than
    // a close-up, without filling the whole absorber with clipped white.
    // Base gain depends on apparent size, never on the capture resolution.
    float small = smoothstep(70.,445.,viewportM);
    // Narrow intercept inside the true broad footprint. Each panel has a
    // different incidence and a slightly different hydraulic return. The
    // hot centre follows these variations rather than a uniform white band.
    float band=h+5.95*sampleFlux.b+.26*sin(panel*1.31)+.18*shimmer;
    float core=exp2(-.455*band*band);
    float hot=max(0.,energy*(1.+.019*shimmer));
    // Preserve radiance above 1.0. Compress in scalar HDR before tint, and
    // before the physical slot mask so dark grooves survive intense sunlight.
    float luminance = hot*(.27+1.56*sqrt(hot)) + .295*smoothstep(.15,.84,hot);
    float profile=lerp(.789+.33*core,.995,small);
    float rawPower=luminance*(1.30+.99*small)*profile;
    float shoulder=max(0.,rawPower-2.49);
    float power=body*(min(rawPower,2.49)+3.22*shoulder/(3.22+shoulder));
    float colour=smoothstep(.14,1.25,hot+.06*small);
    float3 tint=lerp(float3(1.,.479,.183),float3(1.,.847,.576),colour);
    tint=lerp(tint,float3(1.,.927,.761),.72*core*colour);
    tint*=lerp(float3(1.,1.,1.),float3(1.,.974,.912),HeliosGold());
    return shell + tint*power;
}
#endif
