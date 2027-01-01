#ifndef CINEMA_PLANT_LIGHTS
#define CINEMA_PLANT_LIGHTS
// Site accessories are a reversible presentation layer. All lengths in metres.
// Colour, markings and local contact share one mip-filtered linear survey sheet.
TEXTURE2D(_CinemaPlantCoverage); SAMPLER(sampler_CinemaPlantCoverage);
float _CinemaPlantReady;
#include "CinemaPlantMark.hlsl"
float3 SLCourt(float2 p,float3 old,float2 dp,float grit)
{
    UNITY_BRANCH if(_SolsticeLamp.y<.5 || _CinemaPlantReady<.5 || any(abs(p)>112.)) return old;
    // Packed site masks, matching the office, island and switchyard dimensions.
    float2 uv,edge;
    float density;
    if(p.y>38. && abs(p.x)<69.){
        density=10.;
        uv=(p-float2(-69.,38.))*density+float2(4.,4.);
        edge=float2(69.-abs(p.x),min(p.y-38.,107.-p.y));
    }else if(p.x< -43. && p.x> -99. && p.y<16. && p.y> -74.){
        density=9.;
        uv=(p-float2(-99.,-74.))*density+float2(4.,715.);
        edge=float2(28.,45.)-abs(p-float2(-71.,-29.));
    }else if(abs(p.x)<31. && p.y<38. && p.y> -30.){
        density=9.;
        uv=(p-float2(-31.,-30.))*density+float2(518.,715.);
        edge=float2(31.,34.)-abs(p-float2(0.,4.));
    }else if(abs(p.x-85.)<28. && abs(p.y+25.)<42.){
        density=7.9;
        uv=(p-float2(57.,-67.))*density+float2(1086.,715.);
        edge=float2(28.,42.)-abs(p-float2(85.,-25.));
    }else return old;
    float footprint=max(dp.x,dp.y);
    float lod=clamp(log2(max(1.,footprint*density*1.28)),0.,5.);
    float4 m=SAMPLE_TEXTURE2D_LOD(_CinemaPlantCoverage,sampler_CinemaPlantCoverage,uv/1536.,lod);
    // R contact / erosion, G off-white paint, B ochre paint, A pigmented wear course.
    float3 c=old*lerp(1.,float3(.343,.540,.573),m.a);
    // Small wear patches at the inspection feet on the existing amber ring.
    // Here only the alpha channel is repurposed. The contact mask is intact.
    if(p.x> -65. && p.x<14. && p.y>50. && p.y<67.){
        float ochre=saturate(2.07*(old.r-old.b-.119));
        c=lerp(old,float3(.364,.312,.234)*(1.+.29*grit),ochre*m.a);
    }
    float sharp=1.-smoothstep(.079,.189,footprint);
    UNITY_BRANCH if(sharp>.001 && _SolsticeLamp.z>.5){
        float dust=clamp(.81*grit,-.19,.17);
        float radius=max(.001,.0022+dust*.006);
        float2 f=max(radius,dp*.84);
        float2 worn=SLNearPaint(p+float2(.019,-.023)*dust,f,m.gb);
        m.gb=lerp(m.gb,worn,sharp);
    }
    // A few road-worn patches at the service thresholds, not a solid emissive white.
    float grain=clamp(grit*1.22+1.,.6,1.2);
    float wear=clamp(.887+grit*.76,.48,.98);
    UNITY_BRANCH if(max(m.g,m.b)>.001){
        float crossing=0.;
        if(p.y< -18. && p.y> -24. && p.x< -69.){
            float wheel=abs(SLPeriod(p.x+79.35,5.85))-.907;
            crossing=SLStroke(wheel,.172,dp.x+.134);
        }else if(p.y>46. && p.y<55. && p.x>33.){
            float x=p.x<39.635?36.58:p.x<45.73?42.69:p.x<52.09?48.77:55.41;
            crossing=SLStroke(abs(p.x-x)-.921,.164,dp.x+.082);
        }
        float fleck=SLPeriod(p.x*2.91+p.y*1.14,.91)*grit;
        wear*=1.-(.043+.32*crossing)*(.75+grain*.25)+.28*fleck;
        wear*=1.-.22*saturate(.6-8.*grit)*(1.-smoothstep(.03,.21,footprint));
    }
    float3 lacquer=lerp(old,float3(.674,.663,.575)*grain,.88);
    c=lerp(c,lacquer,saturate(m.g*wear));
    c=lerp(c,lerp(old,float3(.752,.34,.053)*grain,.91),saturate(m.b*wear));
    // Dry expansion joints and a narrow wash of wind-blown aggregate
    // immediately around the two corner downpipe aprons. No wet specular.
    if(p.x< -49. && p.x> -74. && abs(p.y+51.)<9.8 && footprint<.121){
        float2 q=abs(p+float2(61.,51.))-float2(9.5,6.);
        float nearWall=max(q.x,q.y);
        float2 f=dp+.003;
        float lateral=SLStroke(SLPeriod(p.y+51.,1.491),.009,f.y)*SLStroke(q.x-.706,.632,f.x)*step(q.y,.28);
        float sill=SLStroke(SLPeriod(p.x+70.464,.788),.007,f.x)*SLStroke(q.y-1.464,1.328,f.y)*step(q.x,.174);
        float separation=SLStroke(nearWall-.445,.01,footprint+.003);
        float2 drain=float2(q.x-.554,abs(p.y+51.016)-5.525);
        float dry=exp2(-dot(drain,drain)*4.34)*saturate(.681+grit*2.1);
        c*=1.-.407*max(max(lateral,sill),separation)*(1.-smoothstep(.055,.121,footprint));
        c=lerp(c,c*float3(1.237,1.083,.903),dry*.73);
    }
    c*=1.-.69*m.r;
    float fade=smoothstep(.05,.65+footprint*3.,min(edge.x,edge.y));
    return lerp(old,c,fade*(1.-smoothstep(1.9,5.3,footprint)));
}
// Two insulated headers and the grated access deck are absent from the
// inherited static bake. Trace only their distant ground footprint. At short
// range the real mesh casts, including brackets and open sections.
float SLCorridorSun(float3 w,float3 L,float nearWeight,float px)
{
#ifdef CAR_HELIOS_AIR_INCLUDED
    if(_HeliosFrame.z<.5)return 1.;
#endif
    UNITY_BRANCH if(_SolsticeLamp.y<.5 || _SolsticeLamp.x>.5 || L.y<.05 || nearWeight>.999 || w.y>.75) return 1.;
    float2 slope=L.xz/L.y;
    float2 mid=w.xz+slope*(7.45-w.y);
    if(abs(mid.x-2.)>5.+abs(slope.x)*1.7 || abs(mid.y-32.)>24.+abs(slope.y)*1.7)return 1.;
    float blur=clamp(.064+px,.065,1.02);
    float spread=sqrt(1.+slope.x*slope.x);
    float2 fields=abs(mid.x-float2(1.08,2.12))-float2(.36,.32)*spread;
    fields=max(fields,max(float2(12.17,12.06)-mid.y,mid.y-float2(52.46,50.199)));
    float pipe=1.-smoothstep(-blur,blur,min(fields.x,fields.y));
    float2 walk=w.xz+slope*(6.965-w.y);
    float deck=1.-smoothstep(-blur,blur,max(abs(walk.x-3.26)-.63,abs(walk.y-30.94)-18.99));
    float2 loop=mid+1.35*slope;
    float loopSd=max(min(abs(loop.x-1.08),abs(loop.x-2.12))-.34*spread,abs(loop.y-24.8)-1.08);
    float elbow=1.-smoothstep(-blur,blur,loopSd);
    pipe*=.99-.91*smoothstep(.96-blur,.96+blur,1.9-abs(mid.y-24.8));
    return 1.-max(max(pipe,elbow*.84),deck*.78)*(1.-nearWeight)*.92;
}
float SLInside(float x,float radius,float aa)
{
    return 1.-smoothstep(radius-aa,radius+aa,abs(x));
}
#include "CinemaPlantRoom.hlsl"
// A facade group looks into one continuous space across its mullions. Depth
// is measured from the original glazing plane, never from the camera.
float3 SLGlazing(float3 w,float3 N,float3 V,float3 sky,float3 inherited,float distanceM)
{
    UNITY_BRANCH if(_SolsticeLamp.y<.5 || abs(N.y)>.56 || w.y>14.) return inherited;
    bool office=all(abs(w.xz-float2(-61.,-51.))<float2(10.,6.5));
    bool hall=all(abs(w.xz-float2(41.5,77.))<float2(21.,24.5));
    bool transit=all(abs(w.xz-float2(-82.,-12.))<float2(12.5,5.5)) ||
                 all(abs(w.xz-float2(-53.,4.))<float2(7.,7.5));
    bool south=abs(w.x)<15.72 && w.z< -12. && w.z> -17.;
    if(!office && !hall && !transit && !south)return inherited;
    float night=_SolsticeLamp.x;
    float face=saturate(dot(V,N));
    float fresnel=pow(1.-face,5.);
    bool front=abs(N.z)>abs(N.x);
    float axis=front?w.x:w.z;
    float rayFront=front?abs(V.z):abs(V.x);
    float2 d=-float2(front?V.x:V.z,V.y)/max(.095,rayFront);
    float pixel=clamp(distanceM/(max(100.,abs(UNITY_MATRIX_P._m11)*.5*_ScaledScreenParams.y)*max(.22,face)),.001,.48);
    // Laminated office glass has a smooth broad environmental wash. The
    // reflected field below the skyline is attenuated, never a second sky.
    float3 bounceRay=reflect(-V,N);
    float heightRay=lerp(bounceRay.y,-V.y,office?.84:.47);
    float horizon=smoothstep(-.46,.51,heightRay);
    float3 ground=lerp(float3(.181,.159,.127),float3(.022,.032,.048),night);
    float3 vault=lerp(float3(.311,.435,.523),float3(.036,.056,.096),night);
    float3 gloss=lerp(ground,vault,horizon);
    float3 reflected=(gloss+min(sky,float3(1.58,1.71,1.83))*(office?.21:.53))*
        float3(.751,.911,1.)*(.272+.60*fresnel);
    float3 ambient=0.;
    float compensation=1.;
    if(office){
        // All front panes are backed by solid geometry in the source shell.
        // Restore only the reflected and transmitted light of the glass (AO 61/255).
        compensation=4.06;
        float x=w.x+61.;
        bool entry=front && w.z< -56. && x> -4.98 && x<.78;
        bool floorTwo=w.y>4.;
        float center=0.,span=0.,id=0.;
        if(front && w.z< -56.){
            bool west=x< -4.98;
            center=entry?-2.1:west?-7.24:(x>7.59&&!floorTwo?8.456:floorTwo?5.163:4.32);
            span=entry?5.53:west?4.15:(x>7.59&&!floorTwo?1.74:floorTwo?8.59:6.34);
            id=entry?2.:west?1.:3.;
            axis=x;
        }else if(front){
            center=-56.96;span=7.48;id=4.;
        }else{
            center=w.z< -51.?-53.62:-48.38;span=4.93;
            id=(w.z< -51.?5.:6.)+(w.x< -61.?0.:2.);
        }
        float bottom=floorTwo?4.04:.286;
        float height=floorTwo?1.39:3.348;
        float depth=floorTwo?2.4:(entry?4.03:3.81);
        float2 origin=float2(axis-center,w.y-bottom);
        float2 extent=float2(.5*span,height);
        float3 eye=float3(origin,entry?max(.0,w.z+57.258):.0);
        float3 direction=float3(-V.x,-V.y,abs(V.z));
        if(!front)direction=float3(-V.z,-V.y,abs(V.x));
        float3 room=float3(extent,depth);
        bool joint=!floorTwo && !entry && ((front && w.z< -56.) || (!front && w.z< -51.));
        if(joint){
            // Both sides share a world-space box. Its southern and western
            // or eastern extents pass through the outer glazing surfaces.
            bool westRoom=x< -4.98;
            id=westRoom?1.:3.;
            float left=westRoom?-9.6465:.781;
            float right=westRoom?-4.984:9.6465;
            room=float3((right-left)*.5,height,6.1465);
            eye=float3(x-.5*(left+right),w.y-bottom,w.z+57.1465);
            direction=-V;
        }
        ambient=SLControlRoom(eye,direction,room,id,floorTwo,pixel,night,origin+d*.153,extent.x);
        UNITY_BRANCH if(pixel<.11 && distanceM<110.){
            float3 axisN=front?float3(0.,0.,sign(N.z)):float3(sign(N.x),0.,0.);
            float3 ray=reflect(-V,normalize(lerp(axisN,N,.103)));
            float3 skyFill=min(sky,float3(1.38,1.52,1.63));
            float3 luminous=lerp(ground,vault,smoothstep(-.123,.254,ray.y));
            luminous+=skyFill*(.045+.415*smoothstep(-.072,.327,ray.y));
            float3 field=SLOutside(w,ray,luminous,pixel*1.192,night,front);
            float3 reflectedNear=field*float3(.771,.919,.987)*(.324+.614*fresnel);
            float fade=(1.-smoothstep(.064,.11,pixel))*(1.-smoothstep(71.,110.,distanceM));
            reflected=lerp(reflected,reflectedNear,fade);
        }
        float2 sill=abs(origin-float2(0.,1.84));
        float ledge=smoothstep(.006,.158,min(extent.x-sill.x,min(origin.y,height-origin.y)));
        // Correct for the existing occlusion byte only on the glazing.
        // A canopy shadows entry glass and reflects its soffit.
        float cover=entry?(1.-smoothstep(1.51,3.105,w.y)):.0;
        reflected*=lerp(.568,.936,ledge)*(entry?.636:.98);
        // Etched low edge of the clerestory. It disperses the sharp horizon
        // while retaining the same sky / ground ratio at oblique angles.
        if(floorTwo){
            float frost=1.-smoothstep(.387-pixel,.439+pixel,origin.y);
            float3 satin=gloss*float3(.221,.271,.298)+ambient*.108;
            reflected=lerp(reflected,satin,.242*frost*(1.-fresnel));
        }
        reflected+=float3(.038,.026,.013)*(1.-cover)*night*(entry?1.:.0);
        ambient*=lerp(.714,1.,ledge)*(floorTwo?.494:1.057);
        ambient*=1.-(entry?.32:.083)*smoothstep(2.788,3.204,w.y)*(floorTwo?0.:1.);
    }else{
        float bayWidth=hall?2.117:2.58;
        float zone=floor(axis/bayWidth);
        float code=frac((zone+37.)*.41421);
        float bay=abs(frac(axis/bayWidth+.5)-.5);
        float rib=SLInside(abs(frac((axis+1.23*d.x)/bayWidth+.5)-.5),.034,pixel/bayWidth);
        float beam=SLInside(abs(frac((w.y+1.23*d.y)*.543+.5)-.5),.04,pixel*.54);
        float occupancy=smoothstep(.07,.45,code);
        float3 tint=lerp(float3(1.,.59,.25),float3(.70,.85,1.),smoothstep(.82,.985,code));
        float le=(.13+.59*occupancy)*(.58+min(bay,.3));
        le*=hall&&w.y<3.?.57:1.;
        ambient=lerp(float3(.055,.073,.081),le*tint,night)*(1.-.71*max(rib,beam));
        compensation=hall?1.49:2.24;
    }
    float3 combined=reflected+ambient*(1.-fresnel);
    return lerp(combined*compensation,inherited,smoothstep(186.,390.,distanceM));
}
#endif
