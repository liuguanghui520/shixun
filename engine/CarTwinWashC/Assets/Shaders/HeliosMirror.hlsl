#ifndef CAR_HELIOS_MIRROR_INCLUDED
#define CAR_HELIOS_MIRROR_INCLUDED

// Requires HeliosAir and HeliosEnv. All quantities are linear radiance;
// WorksPBR applies the camera-to-mirror aerial perspective exactly once.
#include "CinemaAirCloud.hlsl"
#include "WashCSurface.hlsl"
TEXTURE2D(_HeliosMirrorMap);
SAMPLER(sampler_HeliosMirrorMap);
float4 _HeliosMirrorOrigin;  // xyz front centre of H00000, w active/fade
float4 _HeliosMirrorRight;   // xyz unit vector, w inverse padded width
float4 _HeliosMirrorUp;      // xyz unit vector, w inverse padded height
float4 _HeliosMirrorCrop;    // off-axis aperture centre in metres, z = L0 tower
float _HeliosMirrorPass;

float HMSilverHash(float2 p)
{
    p=frac(p*float2(.1031,.0973));
    p+=dot(p,p.yx+19.19);
    return frac((p.x+p.y)*p.x);
}

// Convolve a 0.53 degree solar disc with a soft edge in angular space.
// Integral of the radial smoothstep footprint / pi is
// .30*(lo^2+hi^2)+.40*lo*hi. Preserve its energy as the pixel cone grows.
float HMSolarDisc(float3 ray, float pixelRad, float areaPx, float soil)
{
    const float radius=.00465;
    float3 delta=ray-_HeliosSun.xyz;
    float d2=dot(delta,delta);
    UNITY_BRANCH if (d2>.0049) return 0.;
    // Unresolved sheet slope becomes a slightly wider specular footprint.
    // Keep the integral of the disk fixed while changing the filter.
    float sigma=.00212+.00143*soil;
    float blur=sqrt(sigma*sigma+.58*pixelRad*pixelRad);
    float lo=max(0.,radius-blur), hi=radius+blur;
    float solid=.30*(lo*lo+hi*hi)+.40*lo*hi;
    float disk=(1.-smoothstep(lo,hi,sqrt(d2)))*(radius*radius/solid);
    float spread=.00011+.33*pixelRad*pixelRad;
    float scatter=.0000025*exp2(-1.44*d2/spread)/spread;
    // When even the whole reflector occupies less than a pixel, prevent
    // a single intermittent sample from receiving a resolved disc's peak.
    return (disk+scatter)*smoothstep(.045,1.62,areaPx);
}

// Near the horizon the inner ring has scene-geometry probe hits.
// Extend the silhouettes of the two tanks and the turbine hall outside
// the probe volume. The cylinders have a 16 m radius and 15 m jackets.
float3 HMPlant(float3 color, float3 world, float3 ray, float pixelRad)
{
    float outer=smoothstep(254.,396.,length(world.xz));
    UNITY_BRANCH if (outer>.001 && abs(ray.y)<.145)
    {
        float2 toIsland=float2(-43.5,71.5)-world.xz;
        float2 unitDir=ray.xz*rsqrt(max(.001,dot(ray.xz,ray.xz)));
        float2 across=float2(-unitDir.y,unitDir.x);
        float3 d=dot(toIsland,unitDir)+unitDir.x*float3(0.,37.5,85.)
                                    +unitDir.y*float3(0.,0.,11.5);
        float3 side=dot(toIsland,across)+across.x*float3(0.,37.5,85.)
                                       +across.y*float3(0.,0.,11.5);
        float3 width=float3(16.,16.,dot(abs(across),float2(19.8,17.5)));
        float3 py=world.y+d*ray.y*rsqrt(max(.001,dot(ray.xz,ray.xz)));
        float3 aa=max(.6,d*pixelRad*.9);
        float3 margin=min(width-abs(side),min(py,float3(15.6,15.6,13.45)-py));
        float3 hits=smoothstep(-aa,aa,margin)*step(1.,d);
        float mask=max(max(hits.x,hits.y),hits.z);
        float stripe=saturate(.52+(side.x*hits.x+side.y*hits.y)*.027);
        float3 finish=lerp(float3(.15,.17,.20),float3(.51,.49,.435),stripe);
        finish=lerp(finish,float3(.32,.334,.33),hits.z);
        finish=lerp(float3(.021,.03,.046),finish,_HeliosSun.w);
        color=lerp(color,finish,mask*outer*.91);
    }
    return color;
}

// First wall, rather than closest point on the tower axis: looking up
// from the service ring shifts the apparent receiver by several metres.
float3 HMTower(float3 color, float3 world, float3 ray, float pixelRad)
{
    float h2=max(1e-7,dot(ray.xz,ray.xz));
    float axisT=-dot(world.xz,ray.xz)/h2;
    float miss=abs(world.x*ray.z-world.z*ray.x)*rsqrt(h2);
    UNITY_BRANCH if (axisT>0. && miss<17. && ray.y>-.055)
    {
        float y=world.y+axisT*ray.y;
        float shaft=12.5-4.95*saturate(y/195.);
        float r=lerp(shaft,9.,smoothstep(190.,202.,y));
        float firstT=max(0.,axisT-sqrt(max(0.,r*r-miss*miss)/h2));
        float3 hit=world+firstT*ray;
        y=hit.y;
        // The first pass used the radius at the axis crossing. Correct the
        // apparent width on the actual wall, most visible in oblique closeups.
        float radiusY=lerp(12.5-4.95*saturate(y/195.),9.,smoothstep(190.,202.,y));
        firstT=max(0.,axisT-sqrt(max(0.,radiusY*radiusY-miss*miss)/h2));
        hit=world+firstT*ray;
        y=hit.y;
        float aa=clamp(firstT*sqrt(.00000265+.83*pixelRad*pixelRad),.14,5.);
        float aaY=min(6.,aa*rsqrt(h2));
        float receiver=smoothstep(223.-aaY,223.+aaY,y)*(1.-smoothstep(241.-aaY,241.+aaY,y));
        float upper=smoothstep(194.8-aaY,194.8+aaY,y);
        float neck=upper*(1.-smoothstep(219.6-aaY,219.6+aaY,y));
        float roof=smoothstep(242.96-aaY,242.96+aaY,y);
        float cap=smoothstep(244.1-aaY,244.1+aaY,y);
        r=lerp(12.5-4.95*saturate(y/195.),10.18,upper);
        r=lerp(lerp(r,9.,receiver),lerp(5.1,.13,cap),roof);
        float contour=1.-smoothstep(r-aa,r+aa,miss);
        float heightMask=smoothstep(-aaY,aaY,y)*(1.-smoothstep(247.-aaY,247.+aaY,y));
        float2 side=hit.xz*rsqrt(max(.0001,dot(hit.xz,hit.xz)));
        float nl=saturate(dot(side,_HeliosSun.xz));
        float sideSky=.5+.5*dot(side,float2(-_HeliosSun.z,_HeliosSun.x));
        float ground=1.-.69*saturate(y/195.);
        float3 concrete=float3(.078,.093,.127)+(.70+.3*sideSky)*
            (float3(.074,.052,.036)*ground+float3(.024,.035,.058)*sideSky);
        concrete+=nl*HeliosSolarRGB()*.62;
        // Only the broadest exposure variation survives transport through
        // the cover plate. Do not draw repeated grooves on the reflection.
        float detail=1.-smoothstep(.44,1.56,aaY);
        float deck=abs(frac((y-195.6)/6.2+.5)-.5)*6.2;
        concrete*=1.+detail*(.021*sin(.157*y+5.*side.y)+.012*sin(11.*side.x+.088*y));
        float3 mast=lerp(float3(.021,.029,.045),concrete,_HeliosSun.w);
        mast*=1.-neck*(.48+.32*(1.-smoothstep(.14,.42+aaY,deck))*detail);
        // Use the actual sun-dependent absorber map for the second path.
        // The distant mirror sees a filtered source instead of a white column.
        float hot=0.;
        UNITY_BRANCH if (receiver>.0005 && _HeliosSun.w>.5)
        {
            float4 field=HeliosFluxSample(HeliosFluxBearing(side),y);
            hot=dot(field.rg,float2(512.,2.)/257.);
            hot=lerp(hot,.68*field.a,smoothstep(2.,8.,aaY));
        }
        float3 glow=float3(.047,.038,.028)+float3(1.,.827,.57)*hot*(.58+1.44*sqrt(max(0.,hot)));
        mast=lerp(mast,lerp(float3(.009,.012,.017),glow,_HeliosSun.w),receiver);
        // Only the second leg (mirror to tower) is attenuated here.
        color=lerp(color,mast,contour*heightMask*exp2(-firstT*.00036));
    }
    return color;
}

float4 HMApertureSample(float2 uv)
{
    float4 a=SAMPLE_TEXTURE2D_LOD(_HeliosMirrorMap,sampler_HeliosMirrorMap,uv,0.);
    // Some HDR intermediate formats discard alpha on the final blit.
    // The physical tower is lit and has a positive black floor; the clear
    // colour has exactly zero RGB. Preserve genuine MSAA/filtered coverage.
    a.a=min(a.a,saturate(2048.*max(a.r,max(a.g,a.b))));
    return a;
}

float3 HMPlanar(float3 world,float3 ray,float pixelRad,float3 background,float footprint,inout float sunVis)
{
    float3 q=world-_HeliosMirrorOrigin.xyz;
    bool onGlass=_HeliosMirrorOrigin.w>0. && dot(q,q)<15.35 &&
                 abs(dot(q,cross(_HeliosMirrorRight.xyz,_HeliosMirrorUp.xyz)))<.025;
    // The cutouts in the actual catwalks must look through to the live sky.
    // Never leave an analytic cylinder (or a duplicated receiver) behind L0.
    bool deep=onGlass && _HeliosMirrorCrop.z>.5;
    UNITY_BRANCH if (!deep) background=HMTower(background,world,ray,pixelRad);
    UNITY_BRANCH if (onGlass)
    {
        float2 scale=float2(_HeliosMirrorRight.w,_HeliosMirrorUp.w);
        float2 uv=.5+(float2(dot(q,_HeliosMirrorRight.xyz),dot(q,_HeliosMirrorUp.xyz))-
            _HeliosMirrorCrop.xy)*scale;
        // Cleared transparent black is the sky. Bilinear coverage already
        // premultiplies silhouette pixels, so do not attenuate rgb twice.
        float4 local;
        UNITY_BRANCH if (deep || footprint>.014)
        {
            float2 d=float2(.5/480.,.5/400.)*min(2.2,footprint*72.);
            if(deep) d=clamp(.287*footprint*scale,.415/float2(960.,800.),1.16/float2(960.,800.));
            local=HMApertureSample(uv-d)+HMApertureSample(uv+d);
            local+=HMApertureSample(uv+float2(d.x,-d.y));
            local+=HMApertureSample(uv+float2(-d.x,d.y));
            local*=.25;
        }
        else local=HMApertureSample(uv);
        sunVis*=1.-saturate(local.a)*_HeliosMirrorOrigin.w;
        background+=_HeliosMirrorOrigin.w*(local.rgb-saturate(local.a)*background);
    }
    return background;
}

float3 HeliosSilver(float3 world, float3 N, float3 V, float2 uv, float visibility, float distanceM)
{
    float3 ray=reflect(-V,N);
    float ndv=saturate(dot(N,V));
    float strength=clamp(_HeliosFrame.w,0.,2.);
    // Never sample one live reflector from another. This also keeps the
    // vehicle's incremental cubemap free of previous-camera planar images.
    UNITY_BRANCH if (_HeliosMirrorPass>.5 || _HeliosCapture>.5)
    {
        float3 simple=lerp(HeliosLand(ray),HeliosSky(ray),smoothstep(-.045,.045,ray.y));
        return simple*float3(.83,.894,.922);
    }

    // No derivatives inside a material-dependent branch. Estimate angular
    // pixel width directly from the active projection and scaled RT height.
    float pixelRad=clamp(2./max(1.,abs(UNITY_MATRIX_P._m11)*_ScaledScreenParams.y),.00001,.045);
    float px=max(.0001,pixelRad*distanceM);
    float areaPx=30.*ndv/(px*px);
    float footprint=px/max(.105,ndv);
    float2 facet=4.*uv;
    float2 id=clamp(floor(facet),0.,3.);
    float2 f=abs(frac(facet+.5)-.5)*float2(1.5,1.25);
    float nearest=min(f.x,f.y);
    float2 p=abs(uv-.5);
    float rim=min((.5-p.x)*6.,(.5-p.y)*5.);
    float resolved=1.-smoothstep(.055,.39,footprint);
    float bevel=(1.-smoothstep(.003,.014+footprint*.61,nearest))*resolved*saturate(.022/footprint);
    float lip=(1.-smoothstep(.004,.019+footprint*.67,rim))*resolved*saturate(.033/footprint);
    // Integrated slit with finite coverage. The near mesh keeps physical
    // openings. The mid mesh closes them over the same 5.5-14.5 mm band
    // as the vertex coverage adjustment. Far meshes only carry this term.
    float width=max(.006,footprint*.77);
    float slit=(1.-smoothstep(.0,width+.004,nearest))*min(1.,.008/(.004+width));
    float covered=max(smoothstep(.0055,.0145,px),smoothstep(48.,73.,distanceM));
    float joints=slit*covered*resolved;
    float structure=(1.-.076*bevel)*(1.-.16*lip)*(1.-.58*joints);
    float3 passive=lerp(float3(.029,.04,.059),float3(.32,.398,.48),_HeliosSun.w)
                  *(.73+.27*ndv);
    // The entire H00000 face lies inside R=3.92 m. Nearest neighbours are
    // outside by design. A small branch prevents work on the 25,593 others.
    float3 fromBay=world-_WashCPlate.xyz;
    bool pilot=_WashCPlate.w>.5 && dot(fromBay,fromBay)<15.9;
    bool bayPose=dot(N,float3(0.,.68,-.73321206))>.999999;
    pilot=pilot && (bayPose || _WashCPlate.w>1.5);
    UNITY_BRANCH if (strength<.001 && !pilot) return passive*structure;
    // Recover a constant mirror identifier from the tracker's level axis.
    // This keeps variation stable while the camera moves over a 4 x 4 grid.
    float3 right=float3(-N.z,0.,N.x);
    right=dot(right,right)<1e-8 ? float3(1.,0.,0.) : right*rsqrt(max(1e-8,dot(right,right)));
    float3 along=cross(right,N);
    WCGlass glass=(WCGlass)0;
    UNITY_BRANCH if(pilot)
    {
        float2 plateUV=bayPose?float2(fromBay.x,dot(fromBay,float3(0.,.73321206,.68)))/float2(6.,5.)+.5:uv;
        glass=WCSample(plateUV,footprint);
        if(strength<.001)return WCFinish(passive,glass,N,V,right,along,visibility,footprint,0.,ndv)*structure;
    }
    // Subtract the 350 mm mechanical offset as well. Even the sub-millimetre
    // variation on each facet stays tied to its pedestal through a sun change.
    float3 centre=world+(0.5-uv.x)*6.*right+(0.5-uv.y)*5.*along-.35*N;
    float2 seed=floor(centre.xz+.5);
    float soil=HMSilverHash(seed);
    float variation=HMSilverHash(seed+id*float2(13.,31.))-.5;
    float film=.013+.039*soil+.017*variation*resolved;
    float3 stainColor=lerp(float3(.029,.033,.047),float3(.54,.425,.295),_HeliosSun.w);
    float3 frontRay=ray;
    UNITY_BRANCH if (resolved>.001)
    {
        float2 tile=2.*(facet-id)-1.;
        float2 trim=float2(variation,HMSilverHash(seed.yx+id.yx*float2(29.,11.))-.5);
        float2 bow=tile*(1.-.54*tile.yx*tile.yx)*(.00085+.00048*soil);
        float2 slope=(.00192*trim+bow)*resolved;
        float3 bent=normalize(N+slope.x*right+slope.y*along);
        ray=reflect(-V,bent);
        float phase=dot(uv,float2(13.,17.))+soil*9.;
        float wash=sin(phase+1.6*sin(uv.y*8.))+sin(uv.x*42.+cos(uv.y*27.+soil));
        float settle=(1.-smoothstep(.003,.034+footprint,f.y))*saturate(.041/footprint);
        film+=resolved*(.0061*wash+.019*bevel+.024*lip+.022*settle);
    }
    film*=1.-.82*glass.clean;
    float rough=.036+.46*film+.059*bevel+.035*saturate(footprint*.85)+glass.dust*.28;
    // At altitude a blended ring probe would place the same receiver at
    // several different bearings. Resolve tall silhouettes in world space
    // and limit the local probes to the plant and neighbour horizon band.
    float3 env;
    UNITY_BRANCH if (ray.y>=.245) env=HeliosSky(ray);
    else
    {
        env=HeliosEnv(world,ray,rough);
        UNITY_BRANCH if (ray.y>.13) env=lerp(env,HeliosSky(ray),smoothstep(.13,.245,ray.y));
    }
    env=CinemaAirMirror(env,world,ray,pixelRad,distanceM,resolved);
    // Broad circumsolar haze and reflected dust along the optical path
    // soften saturated zenith blue on the exposed mirrors.
    float3 aerosol=lerp(float3(.64,.73,.81),float3(.82,.706,.563),HeliosGold());
    float powder=(.052+.064*soil+.026*variation*resolved)*smoothstep(.09,.54,ray.y);
    env=lerp(env,aerosol,powder*_HeliosSun.w);
    env=HMPlant(env,world,ray,pixelRad);
    env=HMPlanar(world,ray,pixelRad,env,footprint,visibility);

    // Two passes through a low-iron cover. At grazing incidence the front
    // interface takes over; repeated internal returns form a geometric sum.
    float incidence=1.-ndv;
    float f0=.041+.959*incidence*incidence*incidence*incidence*incidence;
    float travel=rsqrt(.566+.434*ndv*ndv);
    float3 silver=float3(.962,.965,.966)*exp2(-float3(.077,.032,.024)*travel);
    silver*=1.-float3(.22,.092,.12)*bevel;
    float3 back=(1.-f0)*(1.-f0)*silver/max(.024,1.-f0*silver);
    float3 spec=env*(back+f0);
    // Retain the slope of the measured sky response in each individual
    // pane. At glancing angles the front dielectric sees the clean sky
    // before the slightly warmer, dusty path through the backing.
    float skyPath=smoothstep(.055,.39,ray.y)*_HeliosSun.w;
    float altitude=smoothstep(.14,.91,ray.y);
    float3 coating=lerp(float3(1.035,1.014,.983),float3(.928,.987,1.068),altitude);
    spec*=lerp(1.,coating,skyPath*(.43+.49*incidence));
    float solar=saturate(dot(frontRay,_HeliosSun.xyz));
    float forward=rcp(1.+39.*(1.-solar));
    float glaze=forward*forward*(.044+.153*incidence)*(.44+.56*visibility);
    spec+=glaze*skyPath*HeliosSolarRGB()*resolved;
    // A deep silver return and a separate front-interface reflection on
    // the polished perimeter. Different bevels see different sky directions
    // even on the same tilted dish. Never move or rotate the tracked rays.
    UNITY_BRANCH if(bevel+lip>.00015)
    {
        float2 signFace=sign(frac(facet)-.5);
        float3 tangent=f.x<f.y ? signFace.x*right : signFace.y*along;
        float3 rolled=normalize(N+.46*tangent);
        float3 ringRay=reflect(-V,rolled);
        float3 edgeLight=lerp(HeliosLand(ringRay),HeliosSky(ringRay),
                              smoothstep(-.31,.23,ringRay.y));
        float3 trim=lerp(float3(.037,.055,.083),float3(.475,.52,.56),_HeliosSun.w);
        float fresnel=.19+.53*incidence*incidence;
        float3 silverLip=edgeLight*float3(.72,.87,.91)+trim*(.48+fresnel);
        spec=lerp(spec,silverLip,saturate(.33*bevel+.66*lip));
    }
    float sun=HMSolarDisc(ray,pixelRad,areaPx,soil);
    float coverSun=sun;
    UNITY_BRANCH if(sun>.0001 && resolved>.001)
        coverSun=HMSolarDisc(frontRay,pixelRad,areaPx,.13);
    float gleam=(.068*bevel+.037*lip)*pow(saturate(dot(frontRay,_HeliosSun.xyz)),13.);
    spec+=HeliosSolarRGB()*_HeliosSun.w*saturate(visibility)
         *((sun*back+coverSun*f0)*10.85+gleam);
    // Low-amplitude angular bloom in the cover glass. A shallow reflected
    // ray reads a longer dusty path than the clean zenith above the site.
    float grazing=incidence*incidence;
    float scatter=saturate(.036+.14*grazing+.16*film)*
                  (.31+.69*(1.-smoothstep(.08,.92,ray.y)))*resolved;
    float3 tint=lerp(float3(.042,.064,.105),float3(.614,.663,.694),_HeliosSun.w);
    float3 result=lerp(spec,stainColor,clamp(film,.0,.19));
    result+=scatter*tint*(.68+.32*visibility);
    UNITY_BRANCH if(pilot) result=WCFinish(result,glass,N,V,right,along,visibility,footprint,strength,ndv);
    return max(0.,(result*strength+passive*saturate(1.-strength))*structure);
}
#endif
