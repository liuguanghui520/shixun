#ifndef CAR_HELIOS_AIR_INCLUDED
#define CAR_HELIOS_AIR_INCLUDED
// Linear HDR sky irradiance, field reflection and aerial perspective share
// a single solar vector. The LUT is indexed by *relative* azimuth.
float4 _HeliosSun, _HeliosFrame;
float _HeliosCapture, _HeliosActive, _HeliosReference;
TEXTURE2D(_HeliosAtmosphere); SAMPLER(sampler_HeliosAtmosphere);

float HeliosGold(){return saturate(1.-abs(_HeliosFrame.x-1.));}
float3 HeliosSolarRGB(){return lerp(float3(1.,.918,.778),float3(1.,.666,.33),HeliosGold());}
float3 HeliosSky(float3 unitRay)
{
    float up=saturate(unitRay.y);
    float c=dot(unitRay.xz,_HeliosSun.xz)
          *rsqrt(max(1e-9,dot(unitRay.xz,unitRay.xz)*dot(_HeliosSun.xz,_HeliosSun.xz)));
    float2 coord=float2(acos(clamp(c,-1.,1.))*.31830988618,sqrt(asin(up)*.6366197724));
    float2 uv=(coord*float2(255.,127.)+float2(.5,128.*HeliosGold()+.5))/256.;
    float3 sky=SAMPLE_TEXTURE2D_LOD(_HeliosAtmosphere,sampler_HeliosAtmosphere,uv,0.).rgb;
    // Divide Mie-dominated shallow paths from the much cleaner dry zenith.
    // These small exposure corrections apply to mirrors and direct sky alike.
    float mu=saturate(dot(unitRay,_HeliosSun.xyz));
    float rim=mu*mu*mu*mu;
    float gold=HeliosGold();
    float high=smoothstep(.018,.58,up);
    sky*=lerp(float3(.94,1.025,1.115),float3(.94,1.014,1.063),high);
    float facing=mu*rim;
    float blueGrey=gold*high*(1.-.85*facing);
    sky=lerp(sky,dot(sky,float3(.2126,.7152,.0722)).xxx,.071+.012*high+.138*blueGrey);
    // Forward aerosol scattering is confined to the western sky. The
    // opposed azimuth keeps the blue-grey colour of the clear air above.
    float slant=gold*(.21+.79*rim)*exp(-up*2.35);
    sky*=1.+slant*float3(.155,-.066,-.227);
    sky+=float3(.483,.173,.034)*slant+float3(.012,.021,.034)*blueGrey;
    float3 dusk=lerp(float3(.051,.079,.132),float3(.0021,.0052,.017),1.-exp(-up*6.78));
    dusk+=float3(.018,.022,.048)*rim;
    return lerp(dusk,sky,_HeliosSun.w);
}
float3 HeliosLand(float3 unitRay)
{
    float low=saturate(-unitRay.y);
    float3 sunlit=lerp(float3(.35,.284,.216),float3(.294,.175,.098),HeliosGold());
    return lerp(float3(.019,.023,.036),sunlit,_HeliosSun.w)*(.82+.34*low);
}
float3 HeliosHorizon(float3 ray)
{
    float mu=saturate(dot(ray,_HeliosSun.xyz));
    float glow=mu*mu*mu;
    // Broad dust response and a restrained forward aureole. The visible
    // solar disc belongs to StationSky, never to the reflected environment.
    float3 noon=lerp(float3(.439,.529,.648),float3(.704,.683,.62),glow);
    float3 amber=lerp(float3(.37,.389,.458),float3(.848,.561,.333),glow);
    float3 tint=lerp(noon,amber,HeliosGold())+HeliosSolarRGB()*(.31*glow*glow*glow);
    return lerp(float3(.025,.042,.081),tint,_HeliosSun.w);
}
// Density integrated between two altitudes. A secant in the exponential
// remains well-conditioned for very flat rays by using a local expansion.
float CinemaAirColumn(float delta)
{
    return delta<.015 ? 1.-delta*(.5-.1666667*delta)
                      : (1.-exp(-delta))/max(delta,.0001);
}
// Scattering over a shadowed valley is dimmer and bluer than an unobstructed
// sky path. Forward scatter is evaluated with the same rotating solar vector.
float3 CinemaRangeAir(float3 ray)
{
    float gold=HeliosGold();
    float forward=saturate(dot(ray,_HeliosSun.xyz));
    forward*=forward;
    forward*=forward;
    float3 noon=lerp(float3(.318,.416,.567),float3(.615,.628,.642),forward);
    float3 west=lerp(float3(.242,.294,.404),float3(.686,.408,.197),forward);
    return lerp(float3(.019,.031,.064),lerp(noon,west,gold),_HeliosSun.w);
}
float3 CinemaAirPath(float3 color,float3 world,float rock)
{
    float3 dir=world-_WorldSpaceCameraPos;
    float d=max(.01,length(dir));
    float3 ray=dir/d;
    float y=max(0.,world.y),eye=max(0.,_WorldSpaceCameraPos.y);
    float base=min(y,eye),span=abs(y-eye);
    float dust=exp(-base/207.)*CinemaAirColumn(span/207.);
    float free=exp(-base/1210.)*CinemaAirColumn(span/1210.);
    float gold=HeliosGold();
    float3 rayleigh=float3(.000011,.000022,.000042)*exp(-(base+.5*span)/8000.);
    float3 extinction=rayleigh+float3(.97,1.,1.04)
             *(free*lerp(.000045,.000069,gold)+dust*lerp(.000084,.000122,gold));
    // Preserve local contrast on the observer and the maintenance assembly.
    float3 T=exp(-extinction*max(0.,d-7.));
    float3 ambient=HeliosHorizon(ray);
    UNITY_BRANCH if(rock>.0)
    {
        float weight=smoothstep(1460.,2450.,length(world.xz))*rock;
        float valley=exp(-y*.0062);
        ambient=lerp(ambient,CinemaRangeAir(ray)*(.87+.13*valley),weight);
        T*=exp(-weight*max(d-1430.,0.)*(.000026+valley*.000048));
    }
    return lerp(ambient,color,T);
}
float3 HeliosHaze(float3 color,float3 world)
{
    return CinemaAirPath(color,world,0.);
}
// Directional sky and sandstone fill, independently attenuated from sunlight.
float3 HeliosDiffuse(float3 N)
{
    float up=saturate(N.y*.5+.5);
    float3 blue=lerp(float3(.407,.537,.736),float3(.317,.391,.567),HeliosGold());
    float3 sand=lerp(float3(.241,.183,.129),float3(.215,.128,.077),HeliosGold());
    return lerp(float3(.058,.081,.142)*(.45+.55*up),lerp(sand,blue,up),_HeliosSun.w);
}
// The distal bajada joins the analytic sky several kilometres past the
// last mirrors. Both programs evaluate this limiting value on the same ray.
float3 CinemaAirBasin(float3 ray)
{
    float3 soil=lerp(float3(.26,.228,.203),float3(.26,.183,.137),HeliosGold());
    soil=lerp(float3(.012,.018,.035),soil,_HeliosSun.w);
    return lerp(soil,CinemaRangeAir(ray),.684);
}
// The moving vehicle can pass through the tower's long shadow even when
// the caster is outside all camera cascades. Analytic tapered-shaft test,
// avoiding a second copy of the field's depth atlas in the automotive pass.
float HeliosShaft(float3 world)
{
    if(_HeliosActive<.5 || _HeliosSun.w<.5 || _HeliosFrame.z<.5)return 1.;
    float2 axis=_HeliosSun.xz;
    float d=-dot(world.xz,axis)/max(.01,dot(axis,axis));
    float z=world.y+d*_HeliosSun.y;
    float r=12.5-4.95*saturate(z/195.);
    float penumbra=.05+max(0.,d)*.00465;
    float b=length(world.xz+d*axis);
    float cover=step(.1,d)*(1.-smoothstep(r-penumbra,r+penumbra,b));
    return 1.-.94*cover*(1.-smoothstep(194.,197.,z));
}
#endif
