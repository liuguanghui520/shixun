#ifndef CAR_CINEMA_GROUND_CONTACT
#define CAR_CINEMA_GROUND_CONTACT
// Ground only. World x,z and all footprint lengths are metres.
// Reuse Studio.Vehicle's half-track and tread data, including asymmetric axles.
float4 _PVAxles, _PVBody;
float _CinemaContactOff;
#ifndef CAR_HELIOS_MIRROR_INCLUDED
float _HeliosMirrorPass;
#endif

// An existing contact map multiplies the whole surface later. Solve for the
// residual in indirect light only. Already-dark roots receive no extra loss.
float CCGResidual(float desiredLoss,float knownVisibility,float maxLoss)
{
    float v=saturate(knownVisibility);
    return min(maxLoss,max(0.,desiredLoss+v-1.)/max(.055,v));
}

float CCGTyres(float2 localXZ,float4 axle,float2 radius,float footprint)
{
    float2 centre=localXZ.y>0. ? axle.xy : axle.zw;
    float2 d=abs(float2(abs(localXZ.x)-centre.x,localXZ.y-centre.y));
    UNITY_BRANCH if(any(d>radius*2.4))return 0.;
    // Width measured within 12 mm of the floor. A rounded shoulder provides
    // support when the trilinear contact texture loses contrast at low angles.
    float blur=min(.43*footprint,radius.x*.64);
    float2 q=d/(radius+blur);
    float r=dot(q,q);
    float taper=1.-smoothstep(.9,2.4,footprint/radius.x);
    return (.59*exp2(-1.43*r)+.29*exp2(-.49*r))*taper*radius.x/(radius.x+blur*.52);
}

float CCGEscort(float2 p,float4 pose,float2 sizeM,float footprint)
{
    float2 rel=p-pose.xy;
    UNITY_BRANCH if(any(sizeM<.05) || dot(rel,rel)>sizeM.y*sizeM.y)return 0.;
    float2 q=float2(dot(rel,float2(pose.w,-pose.z)),dot(rel,pose.zw));
    // SaltConvoy gives full vehicle length. Folded bodies use the same axles
    // and tread widths as the hero vehicle, irrespective of front box length.
    if(sizeM.y>6.)return CCGTyres(q,float4(.91,1.96,.91,-1.94),float2(.1496,.1168),footprint);
    if(sizeM.y<1.4)return CCGTyres(q,float4(.283,.256,.283,-.256),float2(.054,.0602),footprint);
    return CCGTyres(q,float4(.7675,1.6675,.775,-1.4175),float2(.115,.0938),footprint);
}

float CCGBase(float2 p,float2 centre,float2 halfM,float bevel)
{
    float2 d=abs(p-centre)-halfM+bevel;
    return length(max(d,0.))+min(max(d.x,d.y),0.)-bevel;
}

float CCGIsland(float2 p,float footprint)
{
    // island.bytes at XZ (0,77). The base courses project farther than the
    // insulated tanks. Use the concrete outside radius, not the cladding.
    float2 delta=p-float2(p.x< -24.75 ? -43.5 : -6.,71.5);
    float sd=length(delta)-16.482;
    UNITY_BRANCH if(p.y<54.2 && p.x<11.5 && p.x> -24.5){
        float x=p.x< -9.449 ?
               (p.x< -16.18 ? (p.x< -20.951 ? -23.23 : -18.672) : -13.688) :
               (p.x<2.971 ? (p.x< -2.47 ? -5.21 : .27) : (p.x<7.896 ? 5.672 : 10.12));
        sd=min(sd,CCGBase(p,float2(x,51.35),float2(.419,1.8325),.055));
        float2 pump=p.x< -9.282 ? float2(-10.704,52.462) : float2(-7.86,50.199);
        sd=min(sd,CCGBase(p,pump,float2(1.211,1.0215),.083));
    }
    UNITY_BRANCH if(abs(p.x+24.83)<2.7){
        float z=56.078+6.407*clamp(floor((p.y-56.078)/6.407+.5),0.,5.);
        sd=min(sd,CCGBase(p,float2(-24.83,z),float2(1.8395,.547),.066));
    }
    UNITY_BRANCH if(p.y>88.9){
        float x=-48.4+6.39*clamp(floor((p.x+48.4)/6.39+.5),0.,10.);
        sd=min(sd,CCGBase(p,float2(x,p.y>92.03 ? 93.896 : 90.164),float2(.5365,.5455),.06));
    }
    UNITY_BRANCH if(p.x>12.35 && p.x<18.66){
        float z=57.24+5.74*clamp(floor((p.y-57.24)/5.74+.5),0.,5.);
        sd=min(sd,CCGBase(p,float2(p.x>15.51 ? 17.376 : 13.644,z),float2(.5365,.5455),.06));
    }
    // Optional service gallery feet are removed with the facility layer.
    #if defined(CINEMA_PLANT_LIGHTS)
    UNITY_BRANCH if(_SolsticeLamp.y>.5 && p.y<49. && p.x> -1.4 && p.x<5.2)
        sd=min(sd,CCGBase(p,float2(p.x<1.92 ? .03 : 3.81,p.y<43.75 ? 40. : 47.5),
                         float2(.478,.4925),.047));
    #endif
    UNITY_BRANCH if(sd< -.19 || sd>.62)return 0.;
    float d=max(sd,0.);
    float blur=footprint*.45;
    float q=d/(.102+blur), r=d/(.242+blur);
    float target=(.326*exp2(-1.28*q*q)+.161*exp2(-1.16*r*r))/(1.+blur*2.2);
    target*=1.-smoothstep(.36,.62,abs(sd));
    float known=1.;
    #if defined(CINEMA_PLANT_LIGHTS)
    // Subtract precisely the R-channel loss used by SLCourt. The atlas and
    // its mip footprint are sampled only within the narrow foundation bands.
    UNITY_BRANCH if(_SolsticeLamp.y>.5 && _CinemaPlantReady>.5){
        float lod=clamp(log2(max(1.,footprint*12.8)),0.,5.);
        float2 uv=((p-float2(-69.,38.))*10.+4.)/1536.;
        float mask=SAMPLE_TEXTURE2D_LOD(_CinemaPlantCoverage,sampler_CinemaPlantCoverage,uv,lod).r;
        known=1.-.69*mask;
    }
    #endif
    return CCGResidual(target,known,.27);
}

float CinemaContactGround(float2 p,float2 localXZ,float2 dp,float distanceM,half contact)
{
    UNITY_BRANCH if(_CinemaContactOff>.5 || _HeliosFrame.y<2.5 || _HeliosFrame.z<.5 ||
        _HeliosReference>.5 || _HeliosActive<.5 || _HeliosCapture>.5 || _HeliosMirrorPass>.5 ||
        distanceM>=132.)return 1.;
    float footprint=max(dp.x,dp.y);
    UNITY_BRANCH if(footprint>=.55)return 1.;
    float loss=0.;
    UNITY_BRANCH if(p.x> -61. && p.x<18.7 && p.y>38.6 && p.y<95.3)
        loss=CCGIsland(p,footprint)*(1.-smoothstep(82.,132.,distanceM))*(1.-smoothstep(.24,.55,footprint));
    UNITY_BRANCH if(distanceM<46. && footprint<.36 && contact>.08h){
        float tread=0.;
        UNITY_BRANCH if(all(_PVBody>.001) && all(abs(localXZ)<_PVBody.xy+.32)){
            float2 radius=_PVBody.y>2.9 ? float2(.1496,.1168) :
                         (_PVBody.y<1. ? float2(.054,.0602) : float2(.115,.0938));
            tread=CCGTyres(localXZ,_PVAxles,radius,footprint);
        }
        tread=max(tread,CCGEscort(p,_EscortA,_EscortSize.xy,footprint));
        tread=max(tread,CCGEscort(p,_EscortB,_EscortSize.zw,footprint));
        loss=max(loss,CCGResidual(tread,contact,.31)*(1.-smoothstep(27.,46.,distanceM)));
    }
    return 1.-loss;
}
#endif
