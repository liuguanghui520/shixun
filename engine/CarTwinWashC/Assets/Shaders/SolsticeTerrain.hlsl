#ifndef SOLSTICE_SUBSTRATE
#define SOLSTICE_SUBSTRATE
TEXTURE2D_ARRAY(_LandChip); SAMPLER(sampler_LandChip);

// Clastic surface represented in a simplex lattice. Shifted copies vary in
// azimuth; pull each tangent normal back to X,Z before height blending.
float4 AlluviumTile(float2 uv,float2 id,float lod,float2 cast,float parallax)
{
    float3 s=frac(float3(id.x,id.y,id.x+id.y)*float3(.1031,.1099,.11369));
    s+=dot(s,s.yzx+19.19);
    s=frac((s.xxy+s.yzz)*s.zyx);
    float2 axis=normalize(s.xy-float2(.5079,.4982)+float2(.00001,0.));
    float2 ortho=float2(-axis.y,axis.x);
    float2 q=float2(dot(uv,axis),dot(uv,ortho))+s.yz;
    float4 f=SAMPLE_TEXTURE2D_ARRAY_LOD(_LandChip,sampler_LandChip,q,0,lod);
    UNITY_BRANCH if(parallax>.001)
    {
        float2 offset=float2(dot(cast,axis),dot(cast,ortho));
        float k=SAMPLE_TEXTURE2D_ARRAY_LOD(_LandChip,sampler_LandChip,q+offset*(f.w-.48),0,lod).a;
        float2 projected=q+offset*(.5*(k+f.w)-.48);
        f=lerp(f,SAMPLE_TEXTURE2D_ARRAY_LOD(_LandChip,sampler_LandChip,projected,0,lod),parallax);
    }
    f.xy=axis*(2.*f.x-1.)+ortho*(2.*f.y-1.);
    return f;
}
float4 Alluvium(float2 p,float footprint,float distanceM,float3 v,float strength)
{
    float4 flatChip=float4(0.,0.,.538,.488);
    float fade=(1.-smoothstep(19.+_HeliosFrame.y*7.,46.+_HeliosFrame.y*14.,distanceM))
               *(1.-smoothstep(.015,.071,footprint));
    UNITY_BRANCH if(fade<=0.)return flatChip;
    float2 uv=p*.657;
    float lod=max(0.,log2(footprint*672.768));
    float parallax=_HeliosFrame.y>=2.5 ? (1.-smoothstep(2.,9.,distanceM))*(1.-smoothstep(.0015,.006,footprint)):0.;
    float2 cast=v.xz*(.009*strength/max(.27,v.y));
    UNITY_BRANCH if(_HeliosFrame.y<.5)
        return lerp(flatChip,AlluviumTile(uv,float2(1,1),lod,cast,0.),fade);
    float2 b=float2(uv.x-.577350269*uv.y,1.154700538*uv.y)*.713;
    float2 cell=floor(b),d=frac(b);
    float inv=step(1.,d.x+d.y);
    cell+=inv;d=lerp(d,1.-d,inv);
    float3 w=saturate(float3(1.-d.x-d.y,d));
    float4 x=AlluviumTile(uv,cell,lod,cast,parallax);
    float4 z=AlluviumTile(uv,cell+float2(1.-2.*inv,0.),lod,cast,parallax);
    float4 t=AlluviumTile(uv,cell+float2(0.,1.-2.*inv),lod,cast,parallax);
    w=w*w*(.16+float3(x.w,z.w,t.w));
    w*=rcp(dot(w,float3(1,1,1)));
    return lerp(flatChip,x*w.x+z*w.y+t*w.z,fade);
}

// An 8.192 km survey of the real ground plane, centred on the tower.
// Border fade takes effect before the wrapping sampler can see the other
// side. The only sampler is shared with the repeatable gravel stratum.
float4 CinemaTerrainSample(float2 p,float footprint)
{
    float lod=max(0.,log2(max(.01,.124*footprint)));
    float2 address=p/8192.+.5+.5/1024.;
    float4 m=SAMPLE_TEXTURE2D_ARRAY_LOD(_LandChip,sampler_LandChip,address,1,lod);
    float outer=smoothstep(3610.,4050.,max(abs(p.x),abs(p.y)));
    float4 neutral=float4(.5,.5,.31,.99);
    return lerp(m,neutral,outer);
}
float4 CinemaRockNoise(float2 p,float footprint,float scale)
{
    return SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,p*(scale/512.),
                                max(0.,log2(max(.0001,footprint*scale))));
}
// Dry channels cut across older iron-stained gravel. The regional field
// supplies both the fan distribution and the finer sides of each gully.
float3 Piedmont(float3 terrain,float3 normal,float3 viewDir,float4 local,
                float radius,float footprint)
{
    float2 p=terrain.xz;
    float2 q=float2(.845*p.x+.534*p.y,.845*p.y-.534*p.x);
    float2 run=float2(.554*p.x-.832*p.y,.832*p.x+.554*p.y);
    float4 fracture=CinemaRockNoise(q,footprint,.0193);
    float4 talus=CinemaRockNoise(run,footprint,.086);
    float4 grain=CinemaRockNoise(q,footprint,.395);
    float relief=terrain.y;
    // A dipping seam follows a deformed strike in X/Z. Elevation appears
    // with a small coefficient so constant-height contours never become
    // horizontal stripes or concentric rings on peaks.
    float2 bedding=float2(.64*q.x-.34*q.y+.094*relief,
                          .57*q.y+.26*q.x+.21*relief);
    float4 strike=CinemaRockNoise(bedding+14.*(fracture.ra-.5)+2.41*(talus.br-.5),footprint,.118);
    float slope=saturate(1.-normal.y);
    float rock=saturate(.65*smoothstep(17.,101.,relief)+smoothstep(.011,.226,slope));
    float rolloff=1.-smoothstep(3620.,4050.,max(abs(p.x),abs(p.y)));
    // Decode the unclipped local gradient, retaining geometric normals on
    // steep faces and where the survey runs out.
    float2 g=(local.rg-.5)/.36;
    float3 measured=normalize(float3(g.x,1.,g.y));
    float3 n=normalize(lerp(normal,measured,(.38+.44*rock)*rolloff));
    float2 detail=(talus.yw-.5)*.128+(strike.rg-.5)*.182+(grain.rb-.5)*.097;
    n=normalize(n+float3(detail.x,0.,detail.y)*(.24+.76*rock));
    float slit=1.-smoothstep(.008,.225,abs(.55-strike.r+.37*(talus.b-.5)));
    float stoneTint=saturate(.15+.84*fracture.b+.38*(strike.b-.5)+.14*(talus.z-.5));
    float3 stone=lerp(float3(.117,.119,.137),float3(.271,.190,.119),stoneTint);
    stone*=.90+.19*strike.y-.099*slit+.162*(fracture.g-.5);
    // Fine light sand in active channels, cold gravel on older bars.
    // The coarser 8 m survey steers sub-grain break-up. No annular bands,
    // extra sampler, repeated channel stamp or screen coordinates.
    float apron=rolloff*_HeliosSun.w*(1.-smoothstep(16.,77.,relief));
    float cut=local.b-.372;
    float edge=apron*smoothstep(.039,.245,abs(cut));
    float sediment=cut*(.29+.31*(grain.b-.5))+.066*(strike.a-.5);
    float wash=saturate(.97*local.b+.14*(talus.r-.5)+.11*(fracture.x-.5)
                        +apron*sediment+.057*edge*(grain.a-.5));
    float3 deposit=lerp(float3(.137,.114,.096),float3(.381,.302,.237),wash);
    deposit+=float3(.024,.008,-.021)*cut*apron;
    // Fracture shadows and resistant ribs follow dipping strata rather than
    // absolute elevation. Break the seam at the edge of each outcrop.
    float bench=smoothstep(.014,.13,slope);
    float face=rock*rolloff*_HeliosSun.w;
    float trace=smoothstep(.31,.73,.61*fracture.z+.39*strike.a);
    float oxide=(trace-.46)*(.41+.59*bench)*face;
    stone*=1.+float3(.21,.105,-.018)*oxide-.071*slit*face*trace;
    // A broken pediment interrupts the low, rounded noses of the range.
    // Use bedding and the existing drainage survey to expose dipping facets
    // only where a channel is cutting into a footslope. No contour bands.
    float spur=face*smoothstep(1.8,17.,relief)*(1.-smoothstep(74.,148.,relief));
    spur*=smoothstep(.004,.055,slope)*(1.-smoothstep(5.,13.,footprint));
    float seam=smoothstep(.245,.719,.64*strike.g+.25*fracture.y+.11*talus.a);
    float ledge=spur*(.53+.47*trace);
    float2 split=float2(.793,-.609)*(2.*seam-1.)+float2(.609,.793)*(.51-fracture.w);
    n=normalize(n+float3(split.x,0.,split.y)*(.124*ledge));
    stone*=1.+ledge*((seam-.5)*.23-.091*slit);
    deposit=lerp(deposit,deposit*float3(.858,.926,1.032),spur*(1.-seam));
    float3 base=lerp(deposit,stone,rock*.91);
    base*=1.+.128*(grain.g-.5)+.14*(fracture.r-.5)+.08*(talus.y-.5);
    float gold=HeliosGold();
    float alignment=dot(_HeliosSun.xyz,float3(-.902,.391,-.186));
    float directional=smoothstep(.947,.995,alignment)*gold*_HeliosFrame.z;
    float occlusion=max(0.,.99-local.a);
    float skyOpen=clamp(1.-.53*occlusion,.59,1.);
    float direct=1.-directional*smoothstep(.088,.687,occlusion)*.93;
    float3 ambient=HeliosDiffuse(n)*(.77*skyOpen)*lerp(1.,float3(.81,.938,1.16),rock);
    float nl=saturate(dot(n,_HeliosSun.xyz));
    float3 key=HeliosSolarRGB()*lerp(1.94,2.41,gold)*direct*_HeliosSun.w;
    // The cool sky is visible in shadowed gullies. Warm exposed slopes
    // mix in reflected sand without lifting the backlit summit.
    float cavity=face*(1.-smoothstep(.043,.48,nl*direct));
    ambient*=1.+float3(-.082,.003,.069)*cavity;
    key*=1.+float3(.038,.004,-.044)*face*trace;
    float3 result=base*(ambient+nl*key);
    float rim=Pow4(1.-saturate(dot(n,viewDir)));
    result+=float3(.007,.008,.012)*rim*_HeliosSun.w;
    return result;
}
#endif
