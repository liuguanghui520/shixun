#ifndef CAR_DRIVE_E_SOCKET
#define CAR_DRIVE_E_SOCKET

// Values below are mm in the real Housing frame. q.z increases into the
// cabinet. tip.w is the Rotor's +angle; its Unity transform uses -angle.
// Refine the existing metal BRDF and the wrist's existing work light only.
// The return value never contributes light if the wrist light is off.
float DESocketFinish(float3 q,float4 tip,float focus,float confirmed,float pixelM,
                     float3 gn,inout float3 n,inout float rough)
{
    q*=1000.;
    UNITY_BRANCH if(abs(q.x)>14.1 || abs(q.y)>14.1 || q.z>-.45 || q.z< -48.)return 1.;
    float mm=1000.*pixelM;
    float fade=(1.-smoothstep(.33,1.15,mm))*focus;
    float3 endMM=tip.xyz*1000.;
    float radial=length(q.xy);
    // The independent captive retainer starts at radius 14.42 mm. Its
    // spindle rotation is unrelated to tip.w; keep its own UVs and finish.
    if(radial>14.1)return 1.;
    float2 radialDir=q.xy/max(radial,.1);
    float sn,cs;
    sincos(radians(tip.w),sn,cs);
    float2 normalToSlot=float2(cs,-sn);
    float2 alongSlot=float2(sn,cs);
    float2 f=float2(dot(q.xy,normalToSlot),dot(q.xy,alongSlot));
    // 4 mm insertion from the mouth at -10 to the tip stop at -6.
    // Never show a seated tool merely because it passed a timeline cue.
    float axisError=length(endMM.xy);
    float centered=1.-smoothstep(.15,.55,axisError);
    float approach=(1.-smoothstep(1.5,27.,-10.-endMM.z))*(1.-smoothstep(.5,2.,axisError));
    float seated=centered*smoothstep(-10.,-6.1,endMM.z)*(1.-smoothstep(-5.85,-5.5,endMM.z));
    float cleared=smoothstep(2.,31.,-10.-endMM.z)*confirmed*smoothstep(87.,89.9,tip.w);
    float front=smoothstep(.20,.88,-gn.z);
    float cap=front*(1.-smoothstep(.12,.43+mm*.4,abs(q.z+10.)))*
              (1.-smoothstep(8.63,9.40,radial));
    // Rounded throat (2.40 x 11.60 R.48) opens out by .32 mm per
    // side. Preserve the actual hole and its black bottom in depth.
    float2 d=abs(f)-float2(.72,5.32);
    float edge=length(max(d,0.))+min(max(d.x,d.y),0.)-.48;
    float lip=cap*(1.-smoothstep(.05,.39+.35*mm,abs(edge-.36)))*(.38/(.38+mm));
    float faceStock=cap*smoothstep(.28,.79,edge);
    float ring=front*smoothstep(10.24,10.86,radial)*(1.-smoothstep(12.4,13.32,radial))*
               (1.-smoothstep(.21,.58,abs(q.z+8.45)));
    // Directional draw on the rotating face. A broad anisotropic shoulder
    // survives the pixel filter. The fixed bezel must not turn with the plug.
    float grain=sin(f.x*6.97+.16*f.y)*(1.-smoothstep(.16,.44,mm));
    float crown=faceStock*(.007*grain+.026*clamp(f.x/7.,-1.,1.));
    float3 tilt=float3(normalToSlot*crown+radialDir*(ring*.019+lip*.068),0.);
    // Keep blade, chamfer and cap distinct as the 2.00 x 11.20 blade
    // passes in front of the slot. Reject the barrel and off-axis parts.
    float2 tool=abs(f-float2(dot(endMM.xy,normalToSlot),dot(endMM.xy,alongSlot)));
    float behind=endMM.z-q.z;
    float blade=approach*smoothstep(-.06,.17,behind)*(1.-smoothstep(9.5,15.8,behind))*
                (1.-smoothstep(1.02,2.75,tool.x))*(1.-smoothstep(5.5,5.85,tool.y));
    blade*=1.-smoothstep(-10.36,-10.02,q.z);
    float bevel=blade*smoothstep(.62,1.07,tool.x);
    n=SafeNormalize(n+fade*(tilt-n*dot(n,tilt)));
    rough=clamp(rough+fade*(faceStock*(.024*grain+.034)-lip*.071-
                  bevel*.066+.037*blade-ring*.038),.14,.97);
    // The open tool window reflects the existing lamp when the blade
    // clears. No change to actual amber, teal, dark or status materials.
    float shoulder=f.x/max(radial,.1);
    float brushed=faceStock*(.17*shoulder+.12*shoulder*shoulder);
    float work=.19*ring+brushed+.52*lip+.46*bevel-.17*blade-
               seated*.25*cap*(1.-smoothstep(.35,1.43,edge))+
               cleared*(.34*lip+.12*faceStock)+.08*approach*ring;
    return 1.+fade*work;
}
#endif
