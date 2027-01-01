#ifndef CINEMA_AIR_CLOUD_INCLUDED
#define CINEMA_AIR_CLOUD_INCLUDED

// Both paths intersect the same world-space layer. The sky material owns its
// _NoiseTex binding. The mirror sees the *same* linear, repeating data via an
// alias, so a change of camera or quality never reseeds the cloud field.
#if defined(CINEMA_AIR_CAMERA)
float4 CinemaIceField(float2 p) { return Field(p); }
#else
TEXTURE2D(_CinemaAirNoise); SAMPLER(sampler_CinemaAirNoise);
float4 CinemaIceField(float2 p)
{
    return SAMPLE_TEXTURE2D_LOD(_CinemaAirNoise,sampler_CinemaAirNoise,p/512.,0.);
}
#endif

// Intersection with the underside of a thin high cloud deck. Curl
// occurs before detail sampling and drift is in world metres.
float CinemaIceCover(float3 origin,float3 ray,float aa,out float light)
{
    float altitude=max(0.,7160.-origin.y);
    float d=altitude/max(ray.y,.046);
    float2 xz=origin.xz+d*ray.xz+float2(-7.9,2.65)*_Time.y;
    float2 q=float2(dot(xz,float2(.818,.575)),dot(xz,float2(-.575,.818)))*.000098;
    float4 slow=CinemaIceField(q*1.64+float2(101.,-34.));
    float2 warp=q+.232*(slow.yz-.5);
    float4 broad=CinemaIceField(warp*float2(3.5,5.8));
    float2 curl=warp+.082*(broad.ag-.5);
    float4 clump=CinemaIceField(curl*float2(9.4,15.2));
    float4 rim=CinemaIceField(curl*float2(23.,41.)+.47*clump.br);
    float wisp=.36*slow.r+.258*broad.x+.201*clump.y+.151*rim.z+.015;
    float bright=.34*clump.g+.24*broad.b+.42*rim.g;
#if defined(CINEMA_AIR_CAMERA)
    UNITY_BRANCH if(_CarQualityFlags.w>.5)
    {
        float4 grain=CinemaIceField(curl*float2(59.,108.)+.77*rim.gr);
        float clarity=1.-smoothstep(24.,132.,d*aa);
        wisp+=.079*(grain.a-.5)*clarity;
        bright+=.27*(grain.b-.5)*clarity;
    }
#endif
    float edge=smoothstep(.562,.743,wisp);
    float thickness=saturate(.516*edge+.112*smoothstep(.64,.93,broad.a));
    light=saturate(.77*bright+.28*edge);
    return thickness*smoothstep(.033,.19,ray.y)*smoothstep(250.,1090.,altitude)
        *(1.-smoothstep(96.,272.,d*aa));
}

// All radiances are scene-linear, before the solar disk, glare and grading.
float3 CinemaAirClear(float3 col,float up,float facing,float gold,float night,out float warmAir)
{
    float clearSide=(1.-facing)*(1.-night)*smoothstep(.02,.395,up);
    col*=1.-lerp(float3(.18,.12,.044),float3(.062,.091,.044),gold)*clearSide;
    float forward=Pow4(facing);
    warmAir=gold*(1.-night)*(.46*facing+.54*forward);
    col+=warmAir*float3(.138,.044,.009)*exp(-1.61*up);
    return col;
}

float3 CinemaIceColor(float3 col,float3 source,float facing,float gold,float night,
                      float warmAir,float brightness,float cover)
{
    float3 neutral=lerp(float3(.493,.564,.654),float3(1.24,1.29,1.32),brightness);
    float3 warm=lerp(float3(.273,.264,.323),float3(1.24,.813,.538),brightness);
    float3 cloud=lerp(neutral,warm,gold)+source*facing*(.30+.27*brightness);
    cloud+=warmAir*float3(.217,.108,.05)*(1.-brightness);
    cloud=lerp(cloud,float3(.024,.041,.075)*(.82+.42*brightness),night);
    col=lerp(col,cloud,cover*(.55+.22*facing));
    return col;
}

#if !defined(CINEMA_AIR_CAMERA)
// Called only for the silver face. At low elevation the environment lookup
// already includes the station and horizon, so match its sky blend exactly.
// Distant and unresolved dishes pay no cloud texture reads. No second sun.
float3 CinemaAirMirror(float3 env,float3 world,float3 ray,float pixelRad,float distanceM,float resolved)
{
    UNITY_BRANCH if (_HeliosFrame.y<1.5 || _HeliosSun.w<.5 || _HeliosCapture>.5 ||
                     _HeliosReference>.5 || ray.y<=.13 || distanceM>=164. || resolved<=.28)
        return env;
    float weight=(1.-smoothstep(76.,164.,distanceM))*smoothstep(.28,.96,resolved)
                 *smoothstep(.13,.245,ray.y);
    float facing=Pow4(saturate(dot(ray,_HeliosSun.xyz)));
    float gold=HeliosGold(),warmAir;
    float3 col=CinemaAirClear(env,ray.y,facing,gold,0.,warmAir);
    float brightness;
    float cover=CinemaIceCover(world,ray,max(.000115,pixelRad*.78),brightness);
    col=CinemaIceColor(col,HeliosSolarRGB(),facing,gold,0.,warmAir,brightness,cover);
    return lerp(env,col,weight);
}
#endif

#endif
