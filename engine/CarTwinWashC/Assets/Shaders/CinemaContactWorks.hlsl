#ifndef CAR_CINEMA_WORKS_CONTACT
#define CAR_CINEMA_WORKS_CONTACT
#include "DriveDBay.hlsl"
float _CinemaContactOff;

// The face of the 18.8 mm rotor is 10 mm in front of the pivot. The
// 2.0 x 11.2 mm bit enters a recessed mouth and seats at -6 mm. Work
// entirely in the pivot frame. The rotor's Unity rotation is -tip.w.
float CCWLock(float3 w,float3 n,float4 tip,float pitchM)
{
    float3 q=(w-DDSocket)*1000.;
    float3 endMM=tip.xyz*1000.;
    UNITY_BRANCH if(any(abs(q.xy)>14.) || q.z< -19. || q.z> -5.6 ||
                    endMM.z< -30. || endMM.z> -4. || any(abs(endMM.xy)>4.))return 0.;
    float engagement=1.-smoothstep(0.,16.,max(0.,-endMM.z-10.));
    engagement*=1.-smoothstep(.36,3.4,length(endMM.xy));
    float sn,cs;
    sincos(radians(tip.w),sn,cs);
    float2 delta=q.xy-endMM.xy;
    float2 local=abs(float2(cs*delta.x-sn*delta.y,sn*delta.x+cs*delta.y));
    float2 d=local-float2(1.,5.6);
    float edge=length(max(0.,d))+min(max(d.x,d.y),0.);
    float pixelMM=min(1.4,1000.*pitchM);
    float gap=max(0.,edge)/(.86+pixelMM*.42);
    float face=exp2(-.92*gap*gap)*(1.-smoothstep(.16,1.58,abs(q.z+10.)));
    face*=smoothstep(.32,.88,-n.z);
    float inset=(1.-smoothstep(.38,1.27,abs(edge)))*(1.-smoothstep(1.22,5.32,abs(q.z+10.)));
    inset*=1.-smoothstep(.17,.91,abs(n.z));
    return engagement*max(.29*face,.18*inset)/(1.+.47*pixelMM);
}

// Only diffuse irradiance and the environmental lobe can change here.
// The caller retains its material AO, direct light, glazing and all signals.
void CinemaContactWorks(float3 w,float3 n,float role,float dist,float pitchM,float ao,
                        float focus,float4 tip,inout float3 diffuse,inout float3 indirect)
{
    UNITY_BRANCH if(_CinemaContactOff>.5 || _HeliosFrame.y<2.5 || _HeliosFrame.z<.5 ||
        _HeliosReference>.5 || _HeliosActive<.5 || _HeliosCapture>.5 || _HeliosMirrorPass>.5)return;
    float amount=0.;
    // Only the exposed vertical side of actual concrete feet. At a typical
    // pipe gallery view the floor effect is separately integrated in ground.
    UNITY_BRANCH if(role==3. && dist<132. && abs(w.y)<.31 &&
                    w.x> -61. && w.x<18.7 && w.z>49. && w.z<95.3){
        float y=max(0.,w.y)/(.088+pitchM*.42);
        amount=.237*exp2(-1.42*y*y)*(1.-smoothstep(.24,.67,abs(n.y)));
        amount*=(1.-smoothstep(82.,132.,dist))/(1.+pitchM*4.2);
    }
    UNITY_BRANCH if(focus>.001 && dist<3.2 && role>=12. && role<17. && pitchM<.0014)
        amount=CCWLock(w,n,tip,pitchM)*focus*(1.-smoothstep(1.25,3.2,dist))*
               (1.-smoothstep(.00058,.0014,pitchM));
    // The mesh AO is already multiplied later. Keep occluded crevices intact.
    amount*=smoothstep(.29,.87,ao);
    diffuse*=1.-amount;
    indirect*=1.-amount*.72;
}
#endif
