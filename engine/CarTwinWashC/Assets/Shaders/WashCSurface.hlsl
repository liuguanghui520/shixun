#ifndef CAR_WASHC_SURFACE_INCLUDED
#define CAR_WASHC_SURFACE_INCLUDED
// A single linear R8 map, addressed only at the pilot pivot. Specular radiance
// is the existing live aperture/sky result, never an image replacement.
TEXTURE2D(_WashCMap);
SAMPLER(sampler_WashCMap);
float4 _WashCPlate;
float _WashCTime;
float4 _DriveENip; // u,v, measured compression (m), signed tangential motion
float _WashCWater;
float WCHash(float2 c)
{
    float3 q=frac(c.xyx*float3(.1013,.0812,.1037));
    q+=dot(q,q.yzx+27.97);
    return frac((q.x+q.y)*q.z);
}
float WCNoise(float2 p)
{
    float2 i=floor(p), b=frac(p);
    b=b*b*(3.-2.*b);
    return lerp(lerp(WCHash(i),WCHash(i+float2(1.,0.)),b.x),
                lerp(WCHash(i+float2(0.,1.)),WCHash(i+1.),b.x),b.y);
}
// These quantities affect roughness prior to prefiltered environment lookup.
struct WCGlass { float dust, water, clean, wet, soil; float2 p; };
WCGlass WCSample(float2 uv,float footprint)
{
    float mark=SAMPLE_TEXTURE2D_LOD(_WashCMap,sampler_WashCMap,uv,0.).r;
    float2 p=uv*float2(6.,5.);
    float fade=1.-smoothstep(.008,.035,footprint);
    float drift=WCNoise(p*float2(4.1,2.8)+.9);
    float fleck=lerp(.5,WCNoise(43.*p),fade);
    // Each of the sixteen panes catches fines at the bottom seal and the
    // leeward edge. Keep the distribution tied to that pane while tracking.
    float2 pane=frac(4.*uv)*float2(1.5,1.25);
    float edge=1.-smoothstep(.004,.058+footprint,pane.y);
    float rim=1.-smoothstep(.002,.027+footprint,min(pane.x,1.5-pane.x));
    float sheltered=(.25*edge+.119*rim+.29*edge*rim)*(.61+.57*drift)
                    *(1.-smoothstep(.015,.075,footprint));
    float cloud=WCNoise(p*float2(1.61,2.53)+float2(1.8,.8));
    float fall=WCNoise(p*float2(16.2,2.7)+drift*.57);
    float compact=.173+.51*drift+.19*fleck+sheltered+.31*fall+.29*cloud;
    WCGlass g;
    g.p=p;
    g.clean=smoothstep(.035,.49,mark);
    g.soil=compact*(1.-smoothstep(.08,.28,footprint));
    g.dust=g.soil*(1.-g.clean);
    g.water=saturate((mark*255.-128.)/127.);
    g.wet=g.water*g.water*(3.-2.*g.water);
    return g;
}
// Independent, sparsely occupied cells with a gravity-aligned tail. The
// horizontal warp and column-dependent phase decorrelate adjacent beads.
float WCBead(float2 uv,float gate,out float2 tilt)
{
    float2 cell=floor(uv);
    float h=WCHash(cell+31.13);
    float2 r=float2(WCHash(cell),WCHash(cell-47.31));
    float2 q=frac(uv)-.5-(r-.5)*.65;
    float active=smoothstep(gate,gate+.19,h);
    float radius=.040+.098*WCHash(cell.yx+11.);
    q.y*=.83-.14*saturate(q.y*18.);
    float shape=dot(q,q)/(radius*radius);
    float profile=active*(1.-smoothstep(.16,1.,shape));
    tilt=profile*q/radius;
    return profile;
}
float3 WCFinish(float3 mirror,WCGlass g,float3 N,float3 V,float3 right,float3 along,
                float visibility,float footprint,float strength,float ndv)
{
    float nl=saturate(dot(N,_HeliosSun.xyz));
    float3 direct=HeliosSolarRGB()*(_HeliosSun.w*saturate(visibility)*nl);
    float3 diffuse=lerp(float3(.034,.043,.075),float3(.37,.45,.56),_HeliosSun.w)+.62*direct;
    // Fine dry mineral layer. Longer paths through a dusty cover scatter
    // more, while the air-to-glass first return survives at a grazing eye.
    float loss=1.-exp2(-g.dust*(1.38+.49*(1.-ndv)));
    float3 dirt=diffuse*float3(.62,.484,.344)*(.77+.32*g.dust);
    float3 result=lerp(mirror,dirt,loss*(.62+.38*ndv));
    // A short uphill characteristic transports only *appearance*. Time
    // since each wet stamp is encoded in R8; never sign a new clean cell for
    // run-off or bridge a real pane joint. One additional explicit lookup
    // at most, on the near wet pilot alone. No history texture or pass.
    float drain=0.;
    float2 p=g.p;
    UNITY_BRANCH if(_WashCTime>0. && footprint<.048 && _HeliosFrame.y>1.5 &&
                    _HeliosCapture<.5 && along.y>.10)
    {
        float channel=WCNoise(float2(p.x*19.7+.25*sin(6.2*p.y),floor(p.y*.8)+.39));
        float rise=.045+.178*channel;
        float inside=1.25*(1.-frac(p.y*.8));
        float2 upUV=float2(p.x/6.,(p.y+min(rise,max(0.,inside-.009)))/5.);
        float wet=saturate((255.*SAMPLE_TEXTURE2D_LOD(_WashCMap,sampler_WashCMap,upUV,0.).r-128.)/127.);
        float age=(1.-wet)*18.;
        float travel=rise/max(.04,.21*along.y);
        float arrival=smoothstep(0.,.29,age-travel)*(1.-smoothstep(.85,4.8,age-travel));
        drain=arrival*wet*smoothstep(.23,.81,channel)*smoothstep(rise,rise+.024,inside)
              *(1.-smoothstep(.018,.048,footprint));
    }
    UNITY_BRANCH if((g.wet>.0001 || drain>.0001) && footprint<.13)
    {
        // +v climbs the mirror; positive phase transports film towards -v.
        // Gravity-driven rivulets move and evaporate independently of PWM.
        float phase=_WashCTime*.51;
        float tide=WCNoise(float2(p.x*8.1,p.y*4.7+phase));
        float stream=WCNoise(float2(p.x*27.+.21*sin(p.y*5.2)+.46*tide,p.y*3.7+phase));
        float ribbon=WCNoise(float2(p.x*11.3-tide,p.y*1.77+phase*.41));
        float flow=smoothstep(.27,.85,.67*stream+.33*ribbon);
        float fall=flow*max(g.wet,drain);
        float nearWeight=1.-smoothstep(.002,.012,footprint);
        float lens=0.;
        float2 shape=0.;
        UNITY_BRANCH if(nearWeight>.001)
        {
            float2 cells=p*float2(18.3,10.7);
            cells.x+=.9*tide+.13*sin(19.*p.y);
            cells.y+=WCHash(float2(floor(cells.x),27.))*.85+phase*.97+.59*ribbon;
            float2 a,b;
            float first=WCBead(cells,.53,a);
            // Fine drops pin to the original glass. Their population
            // retreats as the film dries, rather than all drifting forever.
            float pinned=smoothstep(.015,.33,g.water)*(1.-smoothstep(.0011,.0048,footprint));
            float second=WCBead(p*float2(46.1,38.7),.74-.24*pinned,b)*pinned;
            float mobile=smoothstep(.31,.89,g.water);
            lens=(first*mobile+.83*second)*nearWeight;
            shape=nearWeight*(a*mobile+.71*b*pinned);
        }
        float weight=saturate(g.wet*(.53+.33*stream)+.37*lens)*(1.-smoothstep(.04,.13,footprint));
        float3 surface=normalize(N+right*(fall*.063+shape.x*.48)+along*(fall*.033+shape.y*.54));
        float3 hh=SafeNormalize(_HeliosSun.xyz+V);
        float nh=saturate(dot(surface,hh)),i=1.-saturate(dot(surface,V));
        float fresnel=.0204+.9796*i*i*i*i*i;
        float hot=pow(nh,lerp(108.,256.,nearWeight))*(.48+2.20*lens);
        float3 wetLight=diffuse*(.16+.38*fall+.19*lens);
        float3 clearFilm=mirror*float3(.891,.957,1.013)*(.945+.064*ribbon-.076*fall)+wetLight*fresnel;
        clearFilm+=saturate(strength)*direct*(hot+(.073+.14*fall)*lens);
        // Water is an interface over the cleaned reflection, not emissive.
        result=lerp(result,clearFilm,weight*g.clean);
        // A narrow suspension of loosened grit follows the actual jet and
        // freshly stamped film. It darkens and thins out down the local slope.
        float2 offset=abs(p-float2(3.,2.5)-_DriveENip.xy);
        float chord=sqrt(max(0.,_DriveENip.z*(1.-_DriveENip.z)));
        float nearBrush=(1.-smoothstep(1.54,1.61,offset.x))*
                        (1.-smoothstep(chord,chord+.086,offset.y));
        float source=_WashCWater*nearBrush*smoothstep(.0002,.0035,_DriveENip.z);
        float grit=g.clean*g.water*smoothstep(.70,.995,g.water)*(.18+.37*source);
        float pool=drain*(.38+.62*flow);
        float amount=saturate((grit+pool*.51)*g.soil)*(1.-smoothstep(.025,.095,footprint));
        float3 slurry=diffuse*float3(.265,.178,.097)*(.86+.28*ribbon)+mirror*(.16+.25*fresnel);
        result=lerp(result,slurry,amount);
    }
    return max(0.,result);
}
#endif
