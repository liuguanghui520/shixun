#ifndef CAR_HELIOS_SHADOW_INCLUDED
#define CAR_HELIOS_SHADOW_INCLUDED
#include "DriveDBay.hlsl"
// Include after HeliosAir and URP Lighting. Returns direct-sun visibility only.
// Control: 0 disabled / 1 calibrated light / 2 arbitrary sun, cells valid, atlas texel size.
float4 _HSControl, _HSBasisU, _HSBasisV, _HSTrial, _HSRepair;
TEXTURE2D(_HSDepth); SAMPLER(sampler_HSDepth);
TEXTURE2D(_HSField); SAMPLER(sampler_HSField);
TEXTURE2D(_HSInner);
TEXTURE2D(_HSCells);

float HSNearWeight(float distanceM)
{
#if defined(MAIN_LIGHT_CALCULATE_SHADOWS)
    if(_MainLightShadowParams.z<=0.) return 0.;
    float ratio2=distanceM*distanceM*_MainLightShadowParams.z/max(1.,1.-_MainLightShadowParams.w);
    return 1.-smoothstep(.24,.78,ratio2);
#else
    return 0.;
#endif
}

// Each tap is a blocker altitude encoded in metres plus 1/256 m. Never
// interpolate depth across silhouettes. Reconstruct the receiver plane at
// each sample instead, using the unperturbed normal for the slope term.
float HSHeight(int2 addr)
{
    return dot(LOAD_TEXTURE2D(_HSDepth,addr).rg,float2(255.,.99609375));
}

float HSPlant(float3 w,float3 g,float3 L,float nearWeight)
{
    float2 uv=float2(dot(w,_HSBasisU.xyz),dot(w,_HSBasisV.xyz))+float2(128.,240.);
    if(any(uv<0.)||any(uv>=float2(256.,320.))) return 0.;
    float2 cell=floor(uv*.25);
    float3 header=LOAD_TEXTURE2D(_HSDepth,int2(cell)).rgb;
    if(header.b<.5) return 0.;
    float2 addr=floor(header.rg*255.+.5)*104.+4.+(uv-4.*cell)*24.;
    // B: full filtered silhouette at grade. A: only blockers higher
    // than 24 m. This channel crosses a live cascade without attenuation.
    float2 soft=SAMPLE_TEXTURE2D_LOD(_HSDepth,sampler_HSDepth,addr*_HSControl.zw,0.).ba;
    if(w.y<=.035)
        return max(soft.y,soft.x*(1.-.24*nearWeight));

    float2 o=floor(addr-.5);
    float2 k=addr-.5-o;
    int2 xy=int2(o);
    float4 h=float4(HSHeight(xy),HSHeight(xy+int2(1,0)),
                    HSHeight(xy+int2(0,1)),HSHeight(xy+int2(1,1)));
    float nl=dot(g,L);
    float2 slope=float2(dot(g,_HSBasisU.xyz),dot(g,_HSBasisV.xyz));
    float2 grad=(float2(0.,_HSBasisV.y)-slope*L.y*(nl<0.?-1.:1.)/max(.13,abs(nl)))/24.;
    float bias=.009+.018*(1.-saturate(abs(nl)*1.5));
    float4 z=max(0.,w.y-dot(k,grad)+float4(0.,grad.x,grad.y,grad.x+grad.y));
    float4 block=smoothstep(bias,bias+.018,h-z);
    float4 t=float4(1.-k.x,k.x,1.-k.x,k.x)*float4(1.-k.y,1.-k.y,k.y,k.y);
    // Near URP may take over tiny contact detail. It must not erase occlusion
    // from equipment outside its draw radius even at the camera position.
    block*=1.-nearWeight*.86*(1.-smoothstep(.8,8.,(h-z)/L.y));
    if(w.y<22.)
    {
        block*=1.-step(24.,h);
        return max(soft.y,dot(t,block));
    }
    return dot(t,block);
}

float HSGroundField(float2 foot,float distanceM)
{
    float edge=max(abs(foot.x),abs(foot.y));
    if(edge>=1024.||dot(foot,foot)<126.*126.) return 0.;
    float result=0.;
    if(edge>232.)
    {
        float level=log2(max(1.,distanceM*.002));
        result=SAMPLE_TEXTURE2D_LOD(_HSField,sampler_HSField,foot/2048.+.5,level).r;
    }
    if(edge<253.)
    {
        float level=log2(max(1.,distanceM*.006));
        float inner=SAMPLE_TEXTURE2D_LOD(_HSInner,sampler_HSField,foot/512.+.5,level).r;
        result=lerp(inner,result,smoothstep(232.,253.,edge));
    }
    return result;
}

// The independent service pair and the relocated production mirror are
// evaluated at their current positions instead of their surveyed atlas pins.
float HSDish(float3 w,float3 L,float2 pin,float3 n,float blur)
{
    float3 axis=float3(-n.z,0.,n.x);
    float l2=dot(axis,axis);
    axis=l2<1e-9?float3(1.,0.,0.):axis*rsqrt(max(1e-9,l2));
    float3 fwd=cross(axis,n);
    float3 d=w-float3(pin.x,3.5,pin.y);
    // A held panel can receive sunlight from either side.
    float cosine=dot(n,L);
    float inv=(cosine<0.?-1.:1.)/max(.025,abs(cosine));
    float ray=(.35-dot(d,n))*inv;
    float3 contact=d+L*ray;
    float2 shell=abs(float2(dot(contact,axis),dot(contact,fwd)))-float2(3.,2.5);
    float cover=(1.-smoothstep(-blur,blur,max(shell.x,shell.y)))*step(.055,ray);
    float seg=clamp(-dot(d.xz,L.xz)/max(.0001,dot(L.xz,L.xz)),0.,max(0.,-d.y/L.y));
    float2 gap=d.xz+L.xz*seg;
    float radius=lerp(.12,.385,1.-smoothstep(.36,.44,w.y+L.y*seg));
    float mast=(1.-smoothstep(radius-blur,radius+blur,length(gap)))*step(.04,seg)*min(1.,radius/blur);
    float axleRay=-dot(d,n)*inv;
    float3 hit=d+L*axleRay;
    float shaft=max(abs(dot(hit,axis))-2.56,abs(dot(hit,fwd))-.09);
    float tube=(1.-smoothstep(-blur,blur,shaft))*step(.055,axleRay)*min(1.,.09/blur);
    return max(cover,max(mast,tube));
}

float HSNeighbour(float3 w,float3 L,float2 origin,float2 bytes,float blur)
{
    if(bytes.x<.5) return 0.;
    float2 pin=origin+(bytes-128.)*.125;
    // Quantized to 0.125 m. Reject the two former sites, not their neighbours.
    if(all(abs(pin-DDOldWest)<.10) || all(abs(pin-DDOldEast)<.10))return 0.;
    float3 n=normalize(L+normalize(float3(-pin.x,228.5,-pin.y)));
    return HSDish(w,L,pin,n,blur);
}

float HSTracking(float3 w,float3 L,float blur)
{
    if(_HSControl.y<.5) return 0.;
    float2 q=w.xz+(3.5-w.y)*(L.xz/L.y);
    if(any(abs(q)>=1024.)||dot(q,q)<130.*130.) return 0.;
    float2 bin=floor((q+1024.)*.25);
    float4 bytes=floor(LOAD_TEXTURE2D(_HSCells,int2(bin))*255.+.5);
    float2 origin=bin*4.-1022.;
    return max(HSNeighbour(w,L,origin,bytes.rg,blur),HSNeighbour(w,L,origin,bytes.ba,blur));
}

// Arbitrary azimuth: use moving analytic silhouettes of the tall shaft,
// receiver, tanks and hall. No sample from a preset survives this branch.
float HSRound(float3 w,float3 L,float2 pin,float2 bounds,float2 radii)
{
    if(w.y>=bounds.y) return 0.;
    float2 d=w.xz-pin;
    float2 span=max(0.,(bounds-w.y)/L.y);
    float s=clamp(-dot(d,L.xz)/max(.0001,dot(L.xz,L.xz)),span.x,span.y);
    float r=lerp(radii.x,radii.y,saturate((w.y+s*L.y-bounds.x)/(bounds.y-bounds.x)));
    float blur=.045+.0048*s;
    return (1.-smoothstep(r-blur,r+blur,length(d+L.xz*s)))*smoothstep(.15,.45,s);
}

float HSHall(float3 w,float3 L,float2 pin,float2 radius,float top)
{
    if(w.y>=top) return 0.;
    float2 d=pin-w.xz;
    float2 inv=(step(0.,L.xz)*2.-1.)/max(.0001,abs(L.xz));
    float2 a=(d-radius)*inv,b=(d+radius)*inv;
    float2 lo=min(a,b),hi=max(a,b);
    float enter=max(lo.x,lo.y);
    float leave=min(min(hi.x,hi.y),(top-w.y)/L.y);
    return smoothstep(.025,.17,leave-max(enter,.05))*step(.025,enter);
}

float HSRotated(float3 w,float3 L)
{
    float shade=0.;
    if(dot(w.xz,w.xz)>12.5*12.5)
    {
        shade=HSRound(w,L,float2(0.,0.),float2(0.,195.),float2(12.5,7.55));
        shade=max(shade,HSRound(w,L,float2(0.,0.),float2(195.,244.),float2(10.,9.55)));
    }
    if(w.y<16.&&abs(w.x)<102.&&abs(w.z-73.)<70.)
    {
        shade=max(shade,HSRound(w,L,float2(-43.5,71.5),float2(0.,15.7),float2(15.975,15.975)));
        shade=max(shade,HSRound(w,L,float2(-6.,71.5),float2(0.,15.7),float2(15.975,15.975)));
        shade=max(shade,HSHall(w,L,float2(41.5,83.),float2(19.8,17.5),13.35));
        shade=max(shade,HSHall(w,L,float2(46.57,60.53),float2(14.275,5.17),7.4));
    }
    return shade;
}

float HeliosVisibility(float3 world,float3 geometricNormal,float rawShadow,float distanceM)
{
    if(_HeliosFrame.z<.5||_HeliosFrame.x>1.5||_HeliosSun.w<=0.||_HSControl.x<.5) return 1.;
    float3 L=_HeliosSun.xyz;
    if(L.y<.01) return 1.;
    float nearWeight=HSNearWeight(distanceM);
    float mask=0.;
    float blur=clamp(.021+distanceM*.001,.028,1.35);
    UNITY_BRANCH if(_HSControl.x<1.5)
    {
        mask=HSPlant(world,geometricNormal,L,nearWeight);
        if(world.y<.85)
        {
            float2 foot=world.xz-world.y*(L.xz/L.y);
            float occlusion=HSGroundField(foot,distanceM);
            mask=max(mask,occlusion*(1.-smoothstep(.08,.85,world.y))*(1.-nearWeight*.96));
        }
    }
    else
    {
        mask=HSRotated(world,L);
        if(world.y<3.65)
            mask=max(mask,HSTracking(world,L,blur)*(1.-nearWeight*.94));
    }
    if(world.y<5.9)
    {
        float reach=5.+6./L.y;
        float fade=1.-nearWeight*.84;
        UNITY_BRANCH if(all(abs(world.xz-DDWash.xz)<reach))
            mask=max(mask,HSDish(world,L,DDWash.xz,_HSTrial.xyz,blur)*fade);
        UNITY_BRANCH if(all(abs(world.xz-DDRepair.xz)<reach))
            mask=max(mask,HSDish(world,L,DDRepair.xz,_HSRepair.xyz,blur)*fade);
        UNITY_BRANCH if(all(abs(world.xz-DDSpare.xz)<reach))
        {
            float3 track=normalize(L+normalize(float3(-DDSpare.x,228.5,-DDSpare.z)));
            mask=max(mask,HSDish(world,L,DDSpare.xz,track,blur)*fade);
        }
    }
    // A caster hidden by both sources still attenuates direct sun just once.
    return min(saturate(rawShadow),1.-saturate(mask));
}
#endif
