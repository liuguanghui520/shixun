#ifndef CAR_AUTUMN_AIR
#define CAR_AUTUMN_AIR
#ifndef CAR_GROVE_FILM
#define CAR_GROVE_FILM
float4 _GroveFilm;
#endif
TEXTURE2D(_AutumnCrownMap); SAMPLER(sampler_AutumnCrownMap);
TEXTURE2D(_GroveLayers); SAMPLER(sampler_GroveLayers);
TEXTURE2D(_GroveIrradiance); SAMPLER(sampler_GroveIrradiance);
TEXTURE2D(_GroveSkySH); SAMPLER(sampler_GroveSkySH);
TEXTURE2D(_GroveLightAtlas); SAMPLER(sampler_GroveLightAtlas);
float _SunAtlasValid;
float4 _SunAtlasSlope;
float4 _GroveStudy;

// Linear coverage at four absolute world heights. Each plane is intersected
// along the same light ray, even on the raised banks outside the straight.
static const float4 GrovePlanes=float4(3.,7.,11.,15.);

float GroveMapWeight(float2 xz)
{
    return 1.-smoothstep(148.,160.,max(abs(xz.x),abs(xz.y)));
}

float4 GroveColumn(float2 atZero,float2 slope,float h,float mip,float tier)
{
    float2 uv=atZero*(1./320.)+.5;
    // Atlas covers the drivable ring. Outside it, and during sun rotation,
    // project one coarse sample along the actual light ray.
    float2 v=abs(atZero)-_SunAtlasSlope.zw;
    float2 err=slope-_SunAtlasSlope.xy;
    float4 cover=SAMPLE_TEXTURE2D_LOD(_GroveLightAtlas,sampler_GroveLightAtlas,uv,mip);
    if (_SunAtlasValid<.5 || max(v.x,v.y)>0. || dot(err,err)>.0002)
        cover=SAMPLE_TEXTURE2D_LOD(_GroveLayers,sampler_GroveLayers,uv+slope*(max(9.,h)/320.),mip);
    // A receiver within a slab sees only its remaining thickness above it.
    return cover*smoothstep(-1.75,1.75,GrovePlanes-h);
}

float GroveTransmission(float4 cover)
{
    // Neighbouring slices of one tree are correlated. Keep a strong first
    // interception and a smaller incremental depth for overlapping crowns.
    float peak=max(max(cover.r,cover.g),max(cover.b,cover.a));
    float depth=1.72*peak+dot(cover,float4(.82,1.02,1.16,.91));
    return .073+.927*exp2(-depth);
}

float GroveShadowWeight(float distanceM)
{
#if defined(MAIN_LIGHT_CALCULATE_SHADOWS)
    // URP fade = saturate(z * d^2 + w). Derive the end of the active
    // camera's shadow range rather than baking in a fixed chase distance.
    if(_MainLightShadowParams.z<=0.) return 0.;
    float ratio2=distanceM*distanceM*_MainLightShadowParams.z/max(1.,1.-_MainLightShadowParams.w);
    return 1.-smoothstep(.27,.86,ratio2);
#else
    return 0.;
#endif
}

half GroveSun(float3 world,float3 towardSun,half rawShadow,float distanceM)
{
    half live=saturate(rawShadow);
    if(_GroveFilm.z>.5 || towardSun.y<=.02 || _GroveStudy.x>.5) return live;
    bool probe=_GroveFilm.y>.5;
    float weight=probe?0.:GroveShadowWeight(distanceM);
    UNITY_BRANCH if(weight>=1.) return live;
    float edge=GroveMapWeight(world.xz);
    if(world.y>=16.75 || edge<=0.) return lerp(1.h,live,weight);
    float2 slope=towardSun.xz/max(.165,towardSun.y);
    float mip=.32+1.36*smoothstep(24.,146.,distanceM);
    float4 cover=GroveColumn(world.xz-world.y*slope,slope,world.y,mip,probe?-1.:_GroveFilm.x);
    float through=GroveTransmission(cover*edge);
    // This replaces the real-time visibility as cascades run out. It is
    // already the complete direct-light factor, including the near shadow.
    return half(lerp(through,live,weight));
}

// Diffuse irradiance only. The caller supplies its own albedo and local AO.
half3 GroveBounce(float3 world,half3 n,half night)
{
    float darkness=saturate(max(night,_GroveFilm.z));
    half up=saturate(.53h+.47h*n.y);
    half3 moon=lerp(half3(.017,.018,.031),half3(.05,.080,.15),up);
    UNITY_BRANCH if(darkness>=.999) return moon;
    if(_GroveStudy.y>.5) return lerp(half3(.189,.134,.086),half3(.453,.567,.724),up);
    float4 field=SAMPLE_TEXTURE2D_LOD(_GroveIrradiance,sampler_GroveIrradiance,world.xz/320.+.5,0.);
    float bank=GroveMapWeight(world.xz)*(1.-smoothstep(2.,16.5,world.y));
    float view=lerp(1.,clamp(field.a,.2,1.),bank);
    if(_GroveFilm.x>.5)
    {
        float2 st=clamp(world.xz/320.+.5,.00390625,.99609375);
        float height=clamp(.2*world.y,0.,3.);
        float low=min(floor(height),2.);
        float2 uv=float2(st.x,(st.y+low)*.25);
        float4 a=SAMPLE_TEXTURE2D_LOD(_GroveSkySH,sampler_GroveSkySH,uv,0.);
        float4 b=SAMPLE_TEXTURE2D_LOD(_GroveSkySH,sampler_GroveSkySH,uv+float2(0,.25),0.);
        float4 moments=lerp(a,b,height-low);
        float visible=saturate(moments.a+dot(float3(n),(moments.rgb-.50196078)*2.)*(.72+.28*saturate(n.y)));
        view=lerp(view,visible,.91*GroveMapWeight(world.xz)*(1.-smoothstep(14.,16.5,world.y)));
    }
    half3 sky=half3(.439,.556,.737)*(.22+.78*view);
    half3 floorLight=half3(.189,.134,.086)*(.43+.57*view);
    half3 bounce=field.rgb*(.23*bank*(1.-.54*up));
    return lerp(lerp(floorLight,sky,up)+bounce,moon,darkness);
}

// Shared inscattered radiance. Only a compact aureole warms the blue air.
float3 GroveHorizon(float3 ray,float3 sun,float night)
{
    float alignment=saturate(dot(ray,sun));
    float f2=alignment*alignment;
    float elevation=smoothstep(0.,.47,ray.y);
    float3 day=lerp(float3(.332,.421,.535),float3(.138,.282,.491),elevation);
    day+=float3(.158,.107,.044)*f2*f2*f2*(1.-.36*elevation);
    return lerp(day,float3(.023,.034,.065),night);
}

float GroveHaze(float d,float h,float night)
{
    // Low extinction inside the stand. Optical depth grows faster through
    // the valley than it does on the way up to a distant summit.
    float path=max(0.,d-14.)*smoothstep(14.,36.,d);
    float extinction=(.00198+.00068*smoothstep(60.,295.,d))
                    *(1.-.21*smoothstep(9.,128.,h));
    float opticalDepth=lerp(path*extinction,.005*max(0.,d-23.),night);
    return 1.-exp2(-1.442695*opticalDepth);
}

float GroveVisibility(float3 p,float footprint)
{
#if defined(MAIN_LIGHT_CALCULATE_SHADOWS) && !defined(_MAIN_LIGHT_SHADOWS_SCREEN)
    float4 sc=TransformWorldToShadowCoord(p);
    float visibility=SAMPLE_TEXTURE2D_SHADOW(_MainLightShadowmapTexture,sampler_LinearClampCompare,sc.xyz);
    float trust=BEYOND_SHADOW_FAR(sc) ? 0. : (1.-GetMainLightShadowFade(p));
    return lerp(footprint,visibility,trust*.32);
#else
    return footprint;
#endif
}

// The broad footprint supplies the surrounding stand, never the beam
// itself. A gap in a crown can glow, an open meadow cannot tint the frame.
float GroveStand(float2 projected)
{
    float4 field=SAMPLE_TEXTURE2D_LOD(_GroveLayers,sampler_GroveLayers,projected/320.+.5,3.84);
    float peak=max(max(field.r,field.g),max(field.b,field.a));
    return smoothstep(.018,.22,peak);
}

half3 AutumnAir(float3 surface,float3 towardSun,float night)
{
    float3 origin=_WorldSpaceCameraPos.xyz;
    UNITY_BRANCH if(_GroveFilm.y>.5 || _GroveStudy.z>.5 || max(night,_GroveFilm.z)>.5 || origin.y>=18. || towardSun.y<=.02) return 0;
    float3 segment=surface-origin;
    float d=length(segment);
    if(d<=1.25) return 0;
    float3 ray=segment/d;
    float overhead=1.-smoothstep(.58,.97,-ray.y);
    if(overhead<=0.) return 0;
    float quality=_GroveFilm.x;
    int steps=quality>2.5 ? 7 : quality>1.5 ? 4 : quality>.5 ? 3 : 2;
    float reach=quality>1.5 ? 31. : 23.;
    float stop=min(d,reach);
    if(ray.y>.001) stop=min(stop,(14.-origin.y)/ray.y);
    if(stop<=1.25) return 0;

    float2 slope=towardSun.xz/max(.165,towardSun.y);
    float2 base=origin.xz-origin.y*slope;
    float2 du=ray.xz-ray.y*slope;
    float stretch=length(du);
    float windPhase=_Time.y*1.42+dot(base+9.*slope,float2(-.47,-.28));
    float windRate=dot(du,float2(-.47,-.28));
    float layerTier=quality>2.5 ? 1. : quality>.5 ? 0. : -1.;
    float start=1.25;
    float integral=0.;
    // Fixed near-to-far boundaries. An intervening leaf only truncates the
    // last segment, so it cannot shift all the samples in front of it.
    [loop] for(int j=0;j<steps;j++)
    {
        float t=(j+1.)/steps;
        float finish=1.25+(reach-1.25)*t*(.57+.43*t);
        float width=min(finish,stop)-start;
        float s=start+.5*width;
        float3 p=origin+ray*s;
        float2 wind=float2(.073,.033)*sin(windPhase+windRate*s);
        float2 projected=base+du*s-wind;
        float mip=clamp(log2(max(1.,stretch*(finish-start)*.36)),.22,2.42);
        float4 layer=GroveColumn(projected,slope,p.y,mip,layerTier);
        float lit=GroveTransmission(layer);
        if(quality>1.5) lit=GroveVisibility(p,lit);
        float stand=GroveStand(projected+9.*slope);
        float window=smoothstep(.24,.84,lit)*stand;
        float density=smoothstep(-1.12,.76,p.y)*(1.-smoothstep(5.7,13.8,p.y));
        integral+=width*exp2(-.049*s)*density*window;
        start=finish;
        if(start>=stop) break;
    }
    float alignment=clamp(dot(ray,towardSun),-1.,1.);
    float f=rsqrt(1.+4.8*(1.-alignment));
    float phase=.139+.079*alignment+.91*f*f*f;
    float gain=overhead*(1.-smoothstep(10.5,18.,origin.y))*smoothstep(1.25,4.6,d);
    float energy=integral*phase*gain*lerp(.018,.047,saturate(quality*.52));
    float3 tint=lerp(float3(1.,.84,.62),saturate(_MainLightColor.rgb/max(.1,_MainLightColor.r)),.66);
    return half3(tint*(energy/(1.+4.2*energy))*saturate(.51*_MainLightColor.r));
}
#endif
