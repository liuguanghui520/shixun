#ifndef CAR_SOLSTICE_GI_INCLUDED
#define CAR_SOLSTICE_GI_INCLUDED
#include "DriveDBay.hlsl"
// Include after HeliosAir.hlsl. One linear volume, no dependency on shadow
// maps, view history, or the direct sun. All coordinates are Unity metres.
TEXTURE3D(_SolsticeGI);
SAMPLER(sampler_SolsticeGI);
float _SolsticeGIReady;

struct SGILight
{
    float4 sky;   // signed horizontal open-sky moment, upper solid angle, cosine sky
    float4 fill;  // ground, diffuse return from obstacles, close blocker, validity
};

SGILight SGIMix(SGILight a,SGILight b,float t)
{
    SGILight c;
    c.sky=lerp(a.sky,b.sky,t);
    c.fill=lerp(a.fill,b.fill,t);
    return c;
}

SGILight SGIFetch(float2 px,float level)
{
    float3 uv=float3(px,clamp(level,0.,15.)+.5)*float3(1./640.,1./352.,1./16.);
    float4 sky=SAMPLE_TEXTURE3D_LOD(_SolsticeGI,sampler_SolsticeGI,uv,0.);
    float4 fill=SAMPLE_TEXTURE3D_LOD(_SolsticeGI,sampler_SolsticeGI,uv+float3(.5,0.,0.),0.);
    // Reject back-facing probes before interpolation. A completely closed
    // cavity receives a restrained residual instead of open-sky fallback.
    float support=smoothstep(.018,.34,fill.w);
    float scale=support/max(fill.w,.018);
    SGILight c;
    c.sky=sky*scale;
    c.sky.xy=(c.sky.xy-support*.5)/1.76;
    c.sky.zw+=.10*(1.-support);
    c.fill=fill*scale+float4(.10,0.,.84,0.)*(1.-support);
    return c;
}

float SGILayer(float y,float3 poly)
{
    // Invert the quadratic height sequence. Retain the first slice at grade.
    float dy=max(0.,y-poly.x);
    return 2.*dy/(poly.y+sqrt(poly.y*poly.y+4.*poly.z*dy));
}

SGILight SGICore(SGILight horizon,float3 w,float3 n)
{
    float2 q=w.xz-float2(0.,21.);
    float fade=max(max((abs(q.x)-105.)*.25,(abs(q.y)-90.)*.2),(w.y-18.)*.28);
    if(fade>=1.) return horizon;
    // Query on the air side. A normal offset on the scale of the current
    // probe spacing prevents averaging the two sides of a thin deck.
    float level=SGILayer(w.y,float3(.0625,.153,.087));
    float2 px=float2(160.,128.)+q*float2(1./.6875,1./.75)+n.xz*.54;
    SGILight field=SGIFetch(px,level+n.y*.40*smoothstep(.025,.32,w.y));
    float2 yard=w.xz-float2(86.,-29.);
    float2 steam=w.xz-float2(-10.,54.);
    float2 delta=w.x>38.?yard:steam;
    float local=max(max(abs(delta.x)-14.25,abs(delta.y)-6.25),w.y-7.65);
    UNITY_BRANCH if(local<1.4)
    {
        float2 fine=float2(w.x>38.?128.:256.,320.)+delta*4.+n.xz*.53;
        float layer=SGILayer(w.y,float3(.042,.140,.035));
        SGILight detail=SGIFetch(fine,layer+n.y*.40*smoothstep(.02,.19,w.y));
        field=SGIMix(field,detail,1.-smoothstep(0.,1.4,local));
    }
    return SGIMix(field,horizon,smoothstep(0.,1.,fade));
}

bool SGISupport(float2 xz,out float2 pin)
{
    // The index is embedded in spare rows of the same texture. Decode exact
    // stage coordinates with 1/4096 m steps, independent of the sun preset.
    float2 bin=floor((xz+1024.)*.25);
    int x=(int)bin.x+64+((bin.x>=256.)?64:0);
    int z=(int)bin.y;
    float4 addr=round(_SolsticeGI.Load(int4(x,256+(z&31),z>>5,0))*255.);
    float2 code=addr.xz+addr.yw*256.;
    pin=bin*4.-1022.+(code-32768.)/4096.;
    return code.x>0.;
}

SGILight SGIPost(SGILight horizon,float3 w,float3 n)
{
    float2 pin;
    bool present=SGISupport(w.xz,pin);
    // The stage index remains immutable. Only the two-metre support kernel
    // can contribute. Exact new origins also prevent cabinet UV drift.
    UNITY_BRANCH if(w.z< -145. && w.x>3. && w.x<69.)
    {
        if(all(abs(w.xz-DDWash.xz)<2.01))pin=DDWash.xz;
        else if(all(abs(w.xz-DDRepair.xz)<2.01))pin=DDRepair.xz;
        else if(all(abs(w.xz-DDSpare.xz)<2.01))pin=DDSpare.xz;
        else if(!present || all(abs(pin-DDOldFirst)<.01) ||
                all(abs(pin-DDOldWest)<.01) || all(abs(pin-DDOldEast)<.01))return horizon;
    }
    else if(!present)return horizon;
    float2 rel=w.xz-pin;
    float d2=dot(rel,rel);
    // Closest support spacing is 9.710 m. A 4 m lookup cell shifts the
    // nearest-support query by at most sqrt(8) m, so fade out before
    // 9.710/2 - sqrt(8). No discontinuities at the address boundaries.
    if(d2>=4.) return horizon;
    SGILight field=horizon;
    float rim=max(abs(rel.x),abs(rel.y));
    UNITY_BRANCH if(rim<1.22 && w.y<3.76)
    {
        float2 px=float2(32.,288.)+rel*25.+n.xz*.54;
        float level=(w.y-.014)/.244+n.y*.35*smoothstep(.015,.19,w.y);
        SGILight support=SGIFetch(px,level);
        float2 box=rel+float2(0.,.254);
        float edge=max(max(abs(box.x)-.335,abs(box.y)-.136),abs(w.y-1.465)-.392);
        UNITY_BRANCH if(edge<.056)
        {
            float2 cabinet=float2(32.,336.)+box/.013+n.xz*.59;
            SGILight closeUp=SGIFetch(cabinet,(w.y-.985)/.064+n.y*.48);
            support=SGIMix(support,closeUp,1.-smoothstep(0.,.056,edge));
        }
        field=SGIMix(field,support,(1.-smoothstep(.84,1.22,rim))*(1.-smoothstep(3.37,3.76,w.y)));
    }
    // The dish moves. Only the static plinth, gearbox and cabinet are baked.
    // Approximate the solid angle of the plate, never an old directional shadow.
    float gap=max(0.,3.79-w.y);
    float omega=8.9/(8.9+gap*gap+d2);
    float cover=omega*(1.-smoothstep(.61,4.,d2))*smoothstep(.28,1.15,gap);
    float3 axis=_HeliosSun.xyz+normalize(float3(-pin.x,228.5,-pin.y));
    axis*=rsqrt(max(.00001,dot(axis,axis)));
    float tilt=lerp(.9986,saturate(axis.y),_HeliosSun.w);
#if defined(CAR_HELIOS_SHADOW_INCLUDED)
    if(all(abs(pin-DDWash.xz)<.01))tilt=_HSTrial.y;
    if(all(abs(pin-DDRepair.xz)<.01))tilt=_HSRepair.y;
#endif
    cover*=lerp(.38,.92,tilt);
    field.sky.zw*=1.-cover*float2(.59,.93);
    field.sky.xy+=rel*(.064*cover);
    field.fill.y+=.08*cover;
    return field;
}

// Rough specular cones sample a wider part of the unobstructed hemisphere.
// Evaluate against the unoccluded first moment instead of darkening every
// environment highlight with the same scalar ambient occlusion.
float SGISpec(SGILight f,float3 n,float3 v,float rough,float ao)
{
    float3 r=reflect(-v,n);
    float3 bent=float3(2.*f.sky.x,max(.04,f.sky.w),2.*f.sky.y);
    bent*=rsqrt(max(.001,dot(bent,bent)));
    float align=dot(r,bent);
    float cone=sqrt(saturate(1.-f.sky.z));
    float width=.09+rough*rough*.74;
    float miss=1.-smoothstep(cone-width,cone+width,align);
    float top=saturate(.5+.95*r.y);
    float blocked=lerp(1.-saturate(f.fill.x+f.fill.y*.50),
                       miss*saturate(1.8*(1.-f.sky.z)),top);
    float weight=lerp(.46,.78,rough);
    return clamp((1.-weight*blocked)*(1.-ao*(.19+.32*rough)),.19,1.);
}

float3 SolsticeBounce(float3 world,float3 n,float3 v,float roughness,out float specOcclusion)
{
    specOcclusion=1.;
    float3 clearSky=HeliosDiffuse(n);
    if(_SolsticeGIReady<.5||world.y>22.||any(abs(world.xz)>=1024.)) return clearSky;
    float radius2=dot(world.xz,world.xz);
    // The tower remains visible above the horizon on the circular service road.
    float invR=rsqrt(max(1.,radius2));
    float shaft=min(.038,3.31*invR)*saturate((radius2-2704.)*.00022);
    SGILight f;
    f.sky=float4(world.xz*(shaft*.76*invR),1.-shaft,1.-.54*shaft);
    f.fill=float4(1.,shaft*.31,0.,1.);
    UNITY_BRANCH if(abs(world.x)<109. && abs(world.z-21.)<95.)
        f=SGICore(f,world,n);
    UNITY_BRANCH if(radius2>144.*144. && world.y<3.8 && radius2<1016.*1016.)
        f=SGIPost(f,world,n);

    float hemi=saturate(.5+.5*n.y);
    float face=dot(n.xz,f.sky.xy);
    float visible=saturate(lerp(f.sky.z,f.sky.w,saturate(n.y))+1.90*face);
    float ground=saturate(f.fill.x+max(0.,face)*1.28);
    float ao=saturate(f.fill.z*(1.-.57*saturate(4.*face)));
    specOcclusion=SGISpec(f,n,v,saturate(roughness),ao);

    // Allocate only missing hemispherical energy to secondary wall light.
    // The bake stores geometry and surface response, never a fixed sun colour.
    float opening=lerp(ground,visible,hemi);
    float daylight=saturate(_HeliosSun.w);
    float3 night=clearSky*(.25+.75*opening);
    if(daylight<.001 || _HeliosFrame.x>1.5) return night*(1.-.39*ao);
    float3 sky=HeliosDiffuse(float3(0.,1.,0.));
    float3 soil=HeliosDiffuse(float3(0.,-1.,0.));
    float directional=saturate(.5+1.85*dot(f.sky.xy,_HeliosSun.xz));
    float wall=saturate(f.fill.y)*(.68+.37*directional)*saturate(1.14-opening);
    float3 bounced=lerp(soil,sky,.37)*wall;
    float3 energy=sky*hemi*(.075+.925*visible)
                 +soil*(1.-hemi)*(.14+.86*ground)+bounced;
    return lerp(night,energy,daylight)*(1.-.39*ao);
}

// The long wall quads have contact samples only at the ends of the pour
// (both 61/255 on L1+). Do not extrapolate that contact to the entire shaft.
// Limit the reconstruction to the exterior and to the indirect lobe. Local
// maps and the original AO still describe edges, penetrations and returns.
void SGICinemaExterior(float3 w,float3 n,float3 ray,float role,float metal,
                       float direct,float pitchM,inout float ao,
                       inout float3 diffuse,inout float3 indirect)
{
    if(_HeliosSun.w<.01 || _HeliosCapture>.5 || role>3.) return;
    float gold=HeliosGold();
    float shade=(1.-smoothstep(.035,.49,direct))*_HeliosSun.w;
    UNITY_BRANCH if(role==3. && w.y>1.8 && w.y<195. && dot(w.xz,w.xz)<176.)
    {
        float radius=length(w.xz);
        float2 outward=w.xz/max(.01,radius);
        float shell=(1.-smoothstep(.084,.182,abs(radius-12.5+.0253846154*w.y)))*
                    smoothstep(.71,.96,dot(n.xz,outward));
        float altitude=saturate(w.y/195.);
        float freeWall=smoothstep(1.9,6.9,w.y)*(1.-smoothstep(191.9,195.,w.y));
        float wgt=shade*shell*freeWall;
        float side=dot(outward,float2(-_HeliosSun.z,_HeliosSun.x));
        // The darker east face sees the open gravel apron low, more blue
        // sky and the sunlit western mountain flank near the crane deck.
        float openSide=saturate(.56+.34*side+.18*altitude);
        float ground=(1.-.78*altitude)*(.74+.26*side*side);
        float3 skyFill=lerp(float3(.016,.024,.042),float3(.031,.057,.104),gold);
        float3 sandFill=lerp(float3(.041,.032,.021),float3(.079,.048,.023),gold);
        diffuse+=wgt*(skyFill*openSide+sandFill*ground);
        float occ=.552+.169*openSide+.048*altitude;
        ao=lerp(ao,max(ao,occ),wgt);
        return;
    }
    // Only real static plant parts. Exclude vehicles, the cabinet, active
    // emitters and office glass. Frosted aluminium sees a broad, tilted
    // hemisphere beyond the baked probe's near-field steel occluders.
    if(w.y>23. || w.y<.5 || abs(w.x)>100. || abs(w.z)>110.)return;
    bool island=w.z>48.8 && w.z<101.1 && w.x> -61. && w.x<62.9;
    UNITY_BRANCH if(island && role==2. && metal>.62)
    {
        float2 delta=w.xz-float2(w.x< -24.75 ? -43.5 : -6.,71.5);
        float radius=length(delta);
        float2 axis=delta/max(.01,radius);
        float face=dot(n.xz,axis);
        float shell=(1.-smoothstep(.066,.115,abs(radius-15.975)))*
                    smoothstep(.48,.93,face)*smoothstep(.892,1.35,w.y)*
                    (1.-smoothstep(14.22,14.52,w.y));
        float h=saturate((w.y-.92)/13.6);
        float eave=1.-smoothstep(0.,.25,abs(14.49-w.y));
        float openWall=shell*(1.-.26*eave);
        // Keep more of the actual GGX environment on resolved sheet.
        // Fade to the broad hemisphere once panel edges become subpixel.
        float cover=lerp(.245,.82,smoothstep(.032,.136,pitchM));
        float hemisphere=.54+.22*h+.046*dot(axis,_HeliosSun.xz);
        ao=lerp(ao,max(ao,hemisphere),openWall*(.61+.39*shade));
        float up=smoothstep(-.31,.34,ray.y-.065+.145*h);
        float3 blue=lerp(float3(.274,.388,.559),float3(.245,.325,.496),gold);
        float3 earth=lerp(float3(.235,.183,.132),float3(.204,.128,.074),gold);
        float azimuth=saturate(.5+.52*dot(ray.xz,_HeliosSun.xz));
        float skyward=smoothstep(.21,.75,ray.y);
        float3 horizon=lerp(earth,blue,up);
        horizon+=HeliosSolarRGB()*azimuth*azimuth*.14*(1.-skyward);
        float3 broad=horizon*(.49+.13*h)*_HeliosFrame.w;
        indirect=lerp(indirect,broad,openWall*cover*(.24+.49*shade));
        diffuse+=openWall*shade*lerp(earth,blue,.32+.41*h)*.18;
        indirect*=1.-.14*shell*eave;
    }
    // Shaded pipe bridges and soffits receive a weak, upward reflected
    // field from the gravel. Do not lift occluded cavities or direct light.
    if((island || (abs(w.x+61.)<11. && abs(w.z+51.)<9.)) && role<3.)
    {
        float side=saturate(.54-.56*n.y);
        float open=smoothstep(.19,.64,ao)*shade*side;
        float3 returnLight=lerp(float3(.041,.044,.047),float3(.076,.062,.052),gold);
        diffuse+=open*returnLight;
        indirect+=open*metal*returnLight*.61*_HeliosFrame.w;
    }
}
#endif
