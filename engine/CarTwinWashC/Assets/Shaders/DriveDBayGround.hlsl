#ifndef CAR_DRIVE_D_GROUND
#define CAR_DRIVE_D_GROUND
#include "DriveDBay.hlsl"

// The original FarmPlan.r contains two blurred concentric ellipses per
// surveyed foundation. Relocate only those texels in effect, with a smooth
// footprint like the original. No second 4096 texture or extra texture fetch.
float DDGroundPlan(float2 p,float baked,float px)
{
    UNITY_BRANCH if(p.x<3. || p.x>68. || p.y< -348. || p.y> -149.)return baked;
    bool outer=p.y< -250.;
    bool east=p.x>22.;
    float2 q=p-(outer?(east?DDOldEast:DDOldWest):DDOldFirst);
    float2 b=p-(outer?(east?DDRepair.xz:DDWash.xz):DDSpare.xz);
    float removed=1.-smoothstep(3.75,5.25,length(q*float2(1.,1.15)));
    float blur=min(px,.8);
    float plate=1.-smoothstep(1.28-blur,4.92+blur,length(b*float2(1.,1.46)));
    float base=1.-smoothstep(.16,2.46+blur,length(b));
    float ao=.322*plate+.54*base;
    return max(baked*(1.-removed),ao/(1.+.42*px*px));
}

float DDLine(float d,float halfWidth,float px)
{
    return (1.-smoothstep(halfWidth-px,halfWidth+px,abs(d)))*saturate(halfWidth/px*1.5);
}

float DDBadge(float2 p,bool wash,float px)
{
    if(wash)
    {
        // Tapered drop with a cutout glint, flanked by ripple marks.
        float drop=max(abs(p.x)+.57*p.y-.378,p.y-.66);
        drop=p.y<.075?length(p-float2(0.,-.117))-.388:drop;
        float hole=length((p-float2(.171,-.201))*float2(1.,.69))-.071;
        return 1.-smoothstep(-px,px,max(drop,-hole));
    }
    float2 q=float2(p.x+p.y,p.y-p.x)*.707107;
    float d=max(abs(q.x+.057)-.244,abs(q.y)-.107);
    float ring=abs(length(q+float2(.42,0.))-.148)-.064;
    float crescent=max(length(q-float2(.34,0.))-.286,
                       min(q.x-.283,.131-abs(q.y)));
    return 1.-smoothstep(-px,px,min(d,min(ring,crescent)));
}

float3 DDGroundMark(float2 p,float3 albedo,float footprint,float variation)
{
    UNITY_BRANCH if(abs(p.y+343.38)>2.4 || abs(p.x-22.)>11. || footprint>.51)return albedo;
    bool wash=p.x<22.;
    float2 q=p-(wash?DDWash.xz:DDRepair.xz);
    q.y+=2.73;
    // Low-chroma mineral paint on the graded shoulder, not an emissive overlay.
    float px=clamp(footprint,.002,.32);
    float wear=saturate(.81+.39*variation)*(1.-smoothstep(.20,.51,footprint));
    float3 pigment=wash?float3(.043,.39,.40):float3(.72,.331,.044);
    float badge=length(q*float2(1.,.74));
    float disc=1.-smoothstep(.86-px,.86+px,badge);
    float frame=DDLine(badge-.945,.048,px);
    float glyph=DDBadge(q*float2(1.,.74),wash,px);
    float2 corner=abs(q)-float2(3.94,1.11);
    float stroke=DDLine(max(corner.x,corner.y),.052,px);
    stroke*=smoothstep(-.985-px,-.985+px,corner.x)*smoothstep(-.58-px,-.58+px,corner.y);
    float stripe=DDLine(q.y,.036,px)*smoothstep(1.14,1.23,abs(q.x))*(1.-smoothstep(2.81,2.90,abs(q.x)));
    float3 base=lerp(albedo,lerp(float3(.027,.044,.05),pigment,.36),disc*wear);
    base=lerp(base,pigment,max(stripe,max(frame,stroke))*wear);
    return lerp(base,float3(.81,.79,.656),glyph*wear);
}
#endif
