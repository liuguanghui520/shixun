#ifndef CAR_SOLSTICE_LAMPS
#define CAR_SOLSTICE_LAMPS
#include "DriveDBay.hlsl"
// x night, y built layer, z tier, w maintenance. Analytic distributions
// represent this visual design and are not field photometry.
float4 _SolsticeLamp;
#include "CinemaPlant.hlsl"
float2 SLNearest(float2 xz,float count)
{
    xz.y+=1e-6;
    float angle=(floor(atan2(xz.x,xz.y)*(.15915494309*count))+.5)*(6.28318530718/count);
    float s,c;
    sincos(angle,s,c);
    return float2(s,c);
}
float SLCut(float q){ float t=saturate(1.-q);return t*t; }
float3 SLPanel(float3 L,float3 n,float3 v,float3 base,float rough,float3 tint,float radius,float2 extent)
{
    // Physical radius rolloff and a representative specular point on the
    // emitter. Clip the reflected ray to the horizontal lamp's rectangle.
    float k=dot(L,L);
    float d=rsqrt(max(.0004,k));
    float3 reflected=reflect(-v,n);
    float2 p=reflected.xz*(L.y/max(.05,reflected.y))-L.xz;
    float3 R=L+float3(clamp(p,-extent,extent).x,0.,clamp(p,-extent,extent).y);
    float3 h=R*rsqrt(max(.001,dot(R,R)))+v;
    h*=rsqrt(max(.001,dot(h,h)));
    float ndh=saturate(dot(n,h));
    float r2=rough*rough;
    float a=max(.004,r2*r2+.36*dot(extent,extent)/(k+.01));
    float b=1.-(1.-a)*ndh*ndh;
    float spec=.023*a/(b*b+.000056);
    return tint*SLCut(k/(radius*radius))*saturate(dot(n,L)*d)*(base+spec)*rcp(k+.16);
}
// Shielded downlight bank. A broad, non-specular return at the hood removes
// the singularity immediately below a source. Each lobe goes to zero at its
// own physical footprint, never at an arbitrary sector cut in the slab.
float3 SLRake(float3 q,float3 n,float3 c,float3 watts,float radius,float soft)
{
    float d2=dot(q,q);
    float facing=saturate(dot(n,q)*rsqrt(max(.004,d2)));
    return c*watts*max(.0,q.y)*rsqrt(d2+soft)*SLCut(d2/(radius*radius))*facing/(d2+soft);
}
float3 SLIsland(float3 w,float3 n,float3 a)
{
    float2 p=w.xz;
    float3 light=0.;
    // Ground wash of both vessels is smooth in the gap. Eave luminaires
    // graze the jacket at 14.58 m, with a warmer bias on the western tank.
    UNITY_UNROLL for(int j=0;j<2;j++)
    {
        float2 delta=p-float2(j==0?-43.5:-6.,71.5);
        float r=length(delta);
        UNITY_BRANCH if(r<29. && r>15.53 && w.y<16.3){
            float2 u=SLNearest(delta,12.);
            float side=dot(delta,float2(u.y,-u.x));
            float drop=14.58-w.y;
            float height=saturate(drop*.075);
            // Subpixel banding on the vessel skin sees the broad source,
            // not a point light on either edge of an aluminium seam.
            float skin=(1.-smoothstep(.103,.232,abs(r-15.997)))*smoothstep(.77,1.46,w.y);
            float facing=saturate(.26+.74*dot(n.xz,u)+.34*n.y);
            facing=lerp(facing,saturate(dot(delta/r,u)),skin*.836);
            float reach=.82+height*2.87;
            float lobe=exp2(-side*side/(reach*reach));
            float jacket=exp2(-abs(r-16.01)*1.339)*smoothstep(-.27,1.212,drop);
            float spill=SLCut((r-16.)*(r-16.)/151.)*smoothstep(5.,13.,drop);
            float fall=lerp(.77,.26,height)*(.43+1.59*lobe);
            float3 hue=j==0?float3(1.,.685,.436):float3(.642,.822,1.);
            float sector=frac(4.291*u.x+7.328*u.y);
            float bracket=1.-.258*sector*lobe;
            light+=a*hue*(jacket*fall*bracket+spill*(.139+.31*lobe))*facing;
            if(w.y<2.35 && delta.y< -9. && r<21.){
                // Outboard work lights on the four manway platforms.
                bool west=delta.x<0.;
                float2 loc=j==0?(west?float2(-11.178,-14.100):float2(9.403,-15.341)):
                                 (west?float2(-9.578,-15.233):float2(11.396,-13.924));
                float3 task=float3(loc.x-delta.x,2.228-w.y,loc.y-delta.y);
                light+=SLRake(task,n,a,float3(3.12,2.466,1.813),3.32,1.03);
            }
        }
    }
    // Perforated mezzanine and low loading wing need separate luminaires.
    // A single row of unbounded lights used to bleach the roof below it.
    if(abs(p.x-41.5)<28. && abs(p.y-62.)<14.){
        float x=clamp(floor((p.x-25.)/8.27+.5),0.,4.)*8.27+25.;
        float3 d=float3(x,10.70,64.65)-w;
        float mask=(1.-smoothstep(65.38,65.72,p.y))*(1.-smoothstep(9.1,12.7,abs(d.z)));
        light+=SLRake(d,n,a,float3(23.,32.,39.),12.,5.8)*mask;
        if(p.x>30.){
            float unit=clamp(floor((p.x-36.58)/6.14+.5),0.,3.);
            x=unit>2.5?55.41:unit>1.5?48.77:unit>.5?42.69:36.58;
            float3 door=float3(x,4.016,54.22)-w;
            float exterior=1.-smoothstep(54.99,55.38,p.y);
            light+=SLRake(door,n,a,float3(15.,10.8,6.69),9.8,1.94)*exterior;
        }
    }
    if(abs(p.x-45.)<29. && abs(p.y-82.)<23.){
        float3 key=float3(51.8,18.8,93.6)-w;
        float3 sec=float3(32.,18.55,70.2)-w;
        float trans=smoothstep(11.,13.,w.y);
        light+=a*float3(.045,.073,.106)*trans*SLCut((p.x-41.)*(p.x-41.)/689.)*
            SLCut((p.y-82.)*(p.y-82.)/499.);
        light+=trans*(SLRake(key,n,a,float3(39.,52.,66.),11.1,3.4)+SLRake(sec,n,a,float3(38.,29.,17.),10.8,3.4));
    }
    if(abs(p.x-20.)<19. && abs(p.y-54.)<13.){
        float3 key=float3(20.9,15.60,50.38)-w;
        float3 sec=float3(28.2,10.89,50.38)-w;
        light+=SLRake(key,n,a,float3(34.,24.,17.),13.2,1.8)+SLRake(sec,n,a,float3(24.,31.,37.),11.4,1.6);
    }
    return light;
}
float3 SLPorches(float3 w,float3 n,float3 v,float3 base,float roughness)
{
    float2 p=w.xz;
    float3 c=p.y< -38.?float3(-63.1,3.26,-58.506):p.x< -67.?float3(-91.,2.806,-17.857):float3(-56.92,2.85,-3.9);
    float2 offset=p-c.xz;
    float3 result=0.;
    if(dot(offset,offset)<117.){
        float3 d=c-w;
        float guard=smoothstep(-1.70,-1.26,d.z)*smoothstep(.06,.96,d.y);
        float3 energy=float3(14.,10.05,6.11);
        float3 key=SLPanel(d+float3(1.41,0.,0.),n,v,base,roughness,energy,8.8,float2(.83,.056));
        key+=SLPanel(d-float3(1.41,0.,0.),n,v,base,roughness,energy*.91,8.8,float2(.83,.056));
        result+=key*guard;
        // Reflected porch light off the underside of the projecting fascia.
        result+=base*float3(.311,.244,.167)*SLCut(offset.x*offset.x/18.+offset.y*offset.y/6.4)
             *(1.-smoothstep(3.8,5.79,w.y))*saturate(.45+.27*n.y-.28*n.z);
    }
    if(abs(p.x+61.)<17. && abs(p.y+57.)<13.){
        float run=p.x+61.;
        float t=run< -2.8?-8.975:run<2.811?1.462:run<5.694?4.16:7.228;
        float3 d=float3(-61.+t,3.927,-57.294)-w;
        float exterior=smoothstep(56.71,57.165,-p.y);
        float wall=exterior*exp2(-abs(d.z)*.93)*SLCut(d.x*d.x/7.2);
        float3 lamps=SLRake(d,n,base,float3(3.02,2.42,1.77),4.85,1.46);
        result+=lamps*wall;
        float l=SLCut((run+7.2)*(run+7.2)/11.)+.71*SLCut((run-4.62)*(run-4.62)/26.);
        float doorwash=SLCut((run+2.1)*(run+2.1)/22.);
        float drop=SLCut((p.y+57.)*(p.y+57.)/45.);
        result+=base*float3(.59,.32,.15)*saturate(n.y)*drop*exterior*(.81*l+.38*doorwash);
        float lettering=SLInside(w.y-4.59,.61,.31)*SLCut((p.y+57.22)*(p.y+57.22)/.34);
        result+=base*float3(.604,.675,.72)*lettering*(1.-smoothstep(2.26,3.01,abs(run+2.1)))*saturate(-n.z);
    }
    if(abs(p.x+79.35)<8.2 && abs(p.y+12.)<10.){
        float3 d=float3(-79.35,4.16,-12.33)-w;
        result+=SLRake(d,n,base,float3(17.,21.,25.),8.17,2.22)*(1.-smoothstep(1.8,2.7,abs(d.x)));
    }
    return result;
}
float3 SolsticeTaskLight(float3 w,float3 n,float3 v,float3 albedo,float roughness)
{
    UNITY_BRANCH if(_SolsticeLamp.x<.5 || w.y<-.25 || w.y>220.)return 0.;
    float2 p=w.xz;
    float r2=dot(p,p);
    float3 result=0.;
    UNITY_BRANCH if(r2>104.*104. && w.y<9.) {
        float ring=r2<151.*151.?126.:r2<267.*267.?190.:r2<445.*445.?355.65:
                    r2<645.*645.?545.65:r2<870.*870.?755.65:995.65;
        if(abs(sqrt(r2)-ring)<23.){
            float2 outDir=SLNearest(p,ring<150.?24.:ring<200.?48.:32.);
            float2 off=outDir*(ring-1.42)-p;
            float3 L=float3(off.x,8.06-w.y,off.y);
            float a=dot(outDir,off),b=dot(float2(outDir.y,-outDir.x),off);
            float falloff=SLCut((a-4.2)*(a-4.2)/166.+(b-.8)*(b-.8)/151.)*smoothstep(.1,1.23,L.y);
            float change=frac(33.87*outDir.x+13.03*outDir.y);
            float3 energy=lerp(float3(126.,92.,68.),float3(162.,141.,106.),change);
            result=SLPanel(L,n,v,albedo,roughness,energy,22.,float2(.28,.19))*falloff;
        }
        // The cabinet visor and task panel follow the east pier only.
        float3 bay=w-DDRepair;
        if(_SolsticeLamp.w>.5 && abs(bay.x)<5. && abs(bay.z+.35)<7.) {
            float3 L=float3(-.17,2.381,-.57)-bay;
            float cutoff=smoothstep(.67,.966,dot(L,float3(-.367,.89,-.27))*rsqrt(max(.0005,dot(L,L))));
            cutoff*=smoothstep(.0,.106,L.y)*smoothstep(.276,.327,-bay.z);
            // The hood above the enclosure occludes the top of its door.
            // Soften the penumbra over the physical LED's 0.105 m depth.
            float reachToEave=max(.0,1.726-w.y)/max(.001,L.y);
            float penumbra=abs(reachToEave)*.051+.006;
            float atEave=bay.z+L.z*reachToEave;
            float lip=1.-smoothstep(-.361-penumbra,-.361+penumbra,atEave);
            float span=(1.-smoothstep(.186,.219,abs(bay.x+L.x*reachToEave)))*(1.-smoothstep(1.718,1.726,w.y));
            cutoff*=1.-.653*span*(1.-lip);
            result+=SLPanel(L,n,v,albedo,roughness,float3(2.15,2.474,2.706),4.7,float2(.146,.067))*cutoff;
            float3 fill=float3(-.12,2.38,-.53)-bay;
            result+=SLPanel(fill,n,v,albedo,roughness,float3(2.905,3.486,3.984),6.4,float2(.12,.05))
                *smoothstep(.39,.93,dot(fill,float3(.13,.37,.92))*rsqrt(max(.0001,dot(fill,fill))))*smoothstep(.55,1.15,-bay.z);
        }
        if(r2>142.*142.)return result;
    }
    UNITY_BRANCH if (r2<42.*42.) {
        float2 u=SLNearest(p,8.);
        float station=w.y>147.?147.:w.y>99.?99.:w.y>51.?51.:9.;
        float dr=sqrt(r2);
        float along=w.y-station;
        float side=dot(p,float2(u.y,-u.x));
        float plume=exp2(-side*side/(1.58+max(0.,along)*.39))*smoothstep(-.2,4.8,along)
                 *(1.-smoothstep(2.,49.,along));
        float visible=saturate(dot(n.xz,u))*(1.-smoothstep(.44,1.96,abs(dr-(12.50-.02538*w.y))));
        float falloff=smoothstep(2.,13.,w.y)*(1.-smoothstep(179.,199.,w.y));
        float bank=.86+.14*u.y+.063*u.x;
        result+=albedo*visible*falloff*(float3(.163,.201,.269)+plume*bank*float3(.814,.642,.436));
        float3 l=float3(26.5*u.x,6.66,26.5*u.y)-w;
        result+=SLPanel(l,n,v,albedo,roughness,float3(73.,81.,91.),12.9,float2(.24,.18))*smoothstep(.1,1.2,l.y);
        if(w.y>195.)result+=albedo*float3(.51,.435,.312)*smoothstep(195.,214.,w.y)*(1.-smoothstep(215.,220.,w.y));
        if(abs(p.x)<14. && abs(p.y+17.)<10.){
            float3 door=float3(sign(p.x)*2.24,5.93,-17.186)-w;
            result+=SLRake(door,n,albedo,float3(33.,28.,22.),9.45,2.98)*smoothstep(15.85,16.22,-p.y);
            result+=albedo*float3(.28,.37,.396)*saturate(-n.z)*SLInside(w.y-7.61,.79,.48)*
                SLCut((p.y+16.22)*(p.y+16.22)/.79)*SLInside(p.x,3.71,.83);
        }
    }
    if(w.y>21.)return result;
    if(p.y>2. && p.y<57. && abs(p.x-2.)<12.){
        float z=clamp(15.5+floor((p.y-15.5)*.0625+.5)*16.,15.5,47.5);
        float3 deck=float3(3.58,6.39,z)-w;
        result+=SLRake(deck,n,albedo,float3(19.,15.82,10.52),7.93,1.09);
    }
    UNITY_BRANCH if(p.y>35. && p.y<110.) result+=SLIsland(w,n,albedo);
    UNITY_BRANCH if(p.x< -34. && p.y<14. && w.y<7.) result+=SLPorches(w,n,v,albedo,roughness);
    if(p.x>43. && abs(p.y+22.)<44.) {
        float3 L=float3(p.x<86.?66.:106.,8.06,p.y< -21.25?-43.:.5)-w;
        result+=SLPanel(L,n,v,albedo,roughness,float3(142.,162.,190.),18.7,float2(.31,.17))*smoothstep(0.,1.7,L.y);
        float3 bay=float3(p.x<86.?77.5:94.5,6.78,-34.72)-w;
        result+=SLRake(bay,n,albedo,float3(45.,36.,26.),8.49,2.94);
        float3 gate=float3(86.,3.33,-59.61)-w;
        result+=SLRake(gate,n,albedo,float3(8.14,12.2,13.3),6.79,1.77);
    }
    return result;
}
#endif
