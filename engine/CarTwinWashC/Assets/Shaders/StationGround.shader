Shader "CarTwin/StationGround"
{
    Properties
    {
        _NoiseTex("Mineral field",2D)="gray" {}
        [NoScaleOffset] _LandChip("Cinema clasts and regional relief",2DArray)="" {}
        _FarmPlan("R sky occlusion, G sun occlusion",2D)="black" {}
        _Contact("Vehicle contact",2D)="white" {}
        _Course("Reserved",Vector)=(0,0,0,0)
        _FieldCar("Vehicle",Vector)=(0,0,0,1)
        [HideInInspector] _EscortA("Lead support",Vector)=(0,0,0,1)
        [HideInInspector] _EscortB("Trail support",Vector)=(0,0,0,1)
        [HideInInspector] _EscortSize("Widths and lengths",Vector)=(0,0,0,0)
        _Beams("Headlamps",Float)=0
        _TailGlow("Taillamps",Float)=0
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" "Queue"="Geometry" }
        Pass
        {
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex RoadVertex
            #pragma fragment RoadFragment
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #include "HeliosAir.hlsl"
    
    #include "SolsticeLights.hlsl"
            #include "HeliosShadow.hlsl"
    #include "SolsticeGI.hlsl"
            #include "HeliosDust.hlsl"
            TEXTURE2D(_NoiseTex); SAMPLER(sampler_NoiseTex);
            TEXTURE2D(_Contact); SAMPLER(sampler_Contact);
            TEXTURE2D(_FarmPlan); SAMPLER(sampler_FarmPlan);
            float4 _PVLamps, _PVRoad, _CarLighting, _CarQualityFlags, _CarLightFrame;
            CBUFFER_START(UnityPerMaterial)
                float4 _FieldCar, _Course;
                float4 _EscortA, _EscortB, _EscortSize;
                float _Beams;
                float _TailGlow;
            CBUFFER_END
            #include "CinemaContactGround.hlsl"
            #include "SolsticeTerrain.hlsl"
            #include "DriveDBayGround.hlsl"
            struct Vertex { float4 position : POSITION; float3 normal : NORMAL; };
            struct Pixel { float4 position : SV_POSITION; float3 world : TEXCOORD0; float3 landN : TEXCOORD1; };
            Pixel RoadVertex(Vertex v)
            {
                Pixel o;
                o.world=TransformObjectToWorld(v.position.xyz);
                o.landN=TransformObjectToWorldNormal(v.normal);
                o.position=TransformWorldToHClip(o.world);
                return o;
            }
            float stripe(float dist,float width,float footprint)
            {
                return saturate((width+footprint-abs(dist))/(2.0*footprint))*min(1.0,width/footprint*1.9);
            }

            // Signed distances in metres. The main annulus carries three
            // independent vehicles. All eight spokes have 7 m corner returns.
            float Junction(float ring, float spoke, float fillet)
            {
                float2 delta=float2(ring,spoke)-fillet;
                return fillet-length(min(0.,delta))+max(0.,min(delta.x,delta.y));
            }

            // Return the closest ring radius, half width and integral number
            // of lane dashes per quadrant half (no angular seam at north).
            float3 RoadBand(float radius)
            {
                float3 band=float3(180.,8.,24.);
                if(radius>266.75)band=float3(350.,4.5,46.);
                if(radius>445.)  band=float3(540.,4.5,71.);
                if(radius>645.)  band=float3(750.,4.5,98.);
                if(radius>870.)  band=float3(990.,4.5,130.);
                return band;
            }

            // Close-range ambient occlusion supplements the moving key shadow.
            // The two escorted vehicles may differ by almost an order of magnitude.
            float Escort(float2 p,float4 pose,float2 box,float footprint)
            {
                float2 rel=p-pose.xy;
                UNITY_BRANCH if(box.x<.05 || dot(rel,rel)>box.y*box.y) return 1.;
                float2 local=float2(abs(dot(rel,float2(pose.w,-pose.z))),dot(rel,pose.zw));
                float front=step(0.,local.y);
                local.y=abs(local.y);
                // The escort roots are not axle midpoints. SaltConvoy supplies
                // exact metre sizes, allowing the three baked pivots to be
                // selected without a new per-frame state packet.
                float2 axle,patchSize;
                if(box.y>6.) {
                    axle=float2(.910,1.94+.02*front);
                    patchSize=float2(.189,.192);
                } else if(box.y<1.4) {
                    axle=float2(.283,.256);
                    patchSize=float2(.059,.063);
                } else {
                    axle=float2(.775-.0075*front,1.4175+.25*front);
                    patchSize=float2(.138,.139);
                }
                float2 uv=local*2./max(.05,box);
                float2 d=uv*uv;
                float chassis=exp2(-1.52*(d.x*d.x+d.y*d.y*d.y));
                float blur=min(footprint*.36,patchSize.x*.88);
                float2 wheel=(local-axle)/(patchSize+blur);
                float r2=dot(wheel,wheel);
                // Narrow dark contact and a soft shoulder at the actual tread.
                // The broad chassis term and the lead car's texture are unchanged.
                float tread=(.33*exp2(-r2*.69)+.236*exp2(-r2*2.84))*patchSize.x/(patchSize.x+blur*.69);
                return 1.-min(.901,.69*chassis+tread);
            }

            half4 RoadFragment(Pixel i) : SV_Target
            {
                float2 p=i.world.xz;
                float3 v=GetWorldSpaceNormalizeViewDir(i.world);
                float distanceM=distance(_WorldSpaceCameraPos,i.world);
                float2 dp=max(.0003,fwidth(p)*.60);
                float px=max(dp.x,dp.y);
                float radius=length(p);
                float4 localFan=CinemaTerrainSample(p,px);
                float corridor=abs(p.x)+max(0.,p.y);
                float terrainMix=smoothstep(1017.,1225.+241.*localFan.b,radius)*smoothstep(7.,19.,corridor);
                float3 mountain=0.;
                UNITY_BRANCH if(terrainMix>.0)
                {
                    mountain=Piedmont(i.world,normalize(i.landN),v,localFan,radius,px);
                    // Outside the station no helical shadow, vehicle-light or
                    // grading work is needed. Preserve the south access road.
                    UNITY_BRANCH if(terrainMix>=1. && _HeliosReference<.5)
                    {
                        float3 vista=CinemaAirPath(mountain,i.world,1.);
                        return half4(lerp(vista,CinemaAirBasin(-v),smoothstep(4480.,5840.,radius)),1.);
                    }
                }
                float3 band=RoadBand(radius);
                float2 a=abs(p);
                float2 wedge=float2(min(a.x,a.y),max(a.x,a.y));
                float crossRoad=min(wedge.x,(wedge.y-wedge.x)*.70710678);
                float access=max(abs(p.x)-5.,p.y);
                float spoke=min(max(crossRoad-5.,radius-1020.),access);
                float across=radius-band.x;
                float ring=abs(across)-band.y;
                float apron=radius-139.;
                float edge=Junction(ring,spoke,7.);
                float shoulder=Junction(edge,apron,5.);
                float da=max(.0004,min(px*1.44,fwidth(edge)*.6));
                float dr=max(.0004,fwidth(radius)*.59);
                float ds=max(.0004,fwidth(crossRoad)*.59);
                float clearRing=smoothstep(.8,5.8,spoke);
                float clearSpoke=smoothstep(.8,5.8,ring)*smoothstep(.4,4.,apron);
                float inRing=step(ring,spoke);
                float mainRoad=step(7.,band.y);
                float arc=atan2(wedge.x,max(.0001,wedge.y))*1.273239545;
                float run=lerp(radius,arc*band.z*6.,inRing);
                float lane=lerp(abs(crossRoad-2.48),
                    lerp(abs(abs(across)-2.22),min(abs(across),abs(abs(across)-4.60)),mainRoad),inRing);
                float2 along=float2(lerp(crossRoad,across,inRing),run);

                // Bedrock, aeolian bands, road dust, coarse chips, stones and
                // pore noise use six physical scales, filtered in world space.
                half4 basin=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.000026);
                float2 oriented=float2(.856*p.x+.517*p.y,.856*p.y-.517*p.x);
                half4 mantle=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,
                    oriented*float2(.000097,.000233)+.0021*(basin.rb-.5));
                half4 stain=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.000224);
                half4 rill=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.00164);
                half4 chips=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.022);
                half4 gritTex=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.182);
                half4 fine=.5h;
                UNITY_BRANCH if(_CarQualityFlags.w>.5)
                    fine=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.526);
                half4 roller=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,along*float2(.041,.00093));
                float2 aeolian=float2(.682*p.x+.731*p.y,.682*p.y-.731*p.x);
                float2 gust=aeolian*float2(.000112,.000217)+.0027*(mantle.rg-.5);
                half4 wind=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,gust);

                float grit=1.+(gritTex.g-.5)*.32+(fine.r-.5)*.21+(chips.z-.5)*.092;
                float edgeErosion=.031*(chips.r-.5)+.011*(gritTex.z-.5)+.017*(rill.z-.5);
                float bandWear=smoothstep(.18,.82,.42*stain.y+.40*rill.b+.18*roller.r);
                float spill=shoulder+.49*(rill.g-.5)+1.04*(stain.x-.5)+.37*(chips.y-.5);
                float metalMix=smoothstep(-.27,.81,spill);
                float crushed=1.-smoothstep(.31,3.45+2.47*mantle.z,abs(spill-.26+1.2*(stain.x-.5)));
                float4 rubble=float4(0.,0.,.538,.488);
                UNITY_BRANCH if(shoulder>-.67 && px<.24 && _HeliosFrame.y>.5)
                {
                    // Angular aggregate, large enough to see at the wheel
                    // line. Independent orientation from millimetre particles.
                    float2 uv=oriented*.1327+.039*(stain.rg-.5);
                    float lod=max(0.,log2(max(.001,px*135.88)));
                    float4 chunk=AlluviumTile(uv,float2(13.,-6.),lod,float2(0.,0.),0.);
                    float2 worldSlope=float2(.856*chunk.x-.517*chunk.y,.517*chunk.x+.856*chunk.y);
                    float amp=(1.-smoothstep(.075,.24,px))*smoothstep(-.67,.12,shoulder);
                    rubble=lerp(rubble,float4(worldSlope,chunk.zw),amp);
                }
                float4 fragment=Alluvium(p,px,distanceM,v,.21+.79*smoothstep(-.38,.47,shoulder));
                float clast=fragment.w-.488;
                float gritContrast=fragment.z-.538;
                float sharpEdge=edge+edgeErosion+.059*clast+.032*gritContrast;
                sharpEdge+=.087*(rubble.w-.488)+.024*(stain.x-.5);
                float pavement=1.-smoothstep(-da-.018,da+.013,sharpEdge);
                float yard=1.-smoothstep(-dr-.01,dr+.01,apron);
                float drift=smoothstep(-.76,.39,shoulder+.41*(stain.x-.5)+.74*(rill.b-.5)+.35*(chips.a-.5)+.36*clast);
                float roadDust=drift*(.18+.60*bandWear+.21*stain.b);
                float trackDelta=lane-.823+.13*(stain.a-.5)+.049*(rill.b-.5);
                float laneDist=abs(trackDelta);
                float pathWidth=lerp(ds,dr,inRing);
                float tracks=lerp(clearSpoke,clearRing,inRing)*(1.-smoothstep(.21,.84,pathWidth));
                float tire=(1.-smoothstep(.026,.245+pathWidth,laneDist))*(.69+.47*roller.g)*tracks;
                float polishing=(1.-smoothstep(.13,.61+pathWidth,laneDist))*(.4+.60*roller.b)*tracks;
                // At a low tracking angle the dry binder and the burnished
                // tyre strips return different amounts of skylight. The same
                // compacted profile drives both albedo and normal, in metres.
                float closeRoad=(1.-smoothstep(53.,119.,distanceM))*_HeliosSun.w
                               *smoothstep(.8,4.,apron)*pavement;
                float compressed=closeRoad*inRing*tracks*(1.-smoothstep(.055,.23,pathWidth));
                float rollerAge=saturate(.37*stain.b+.46*rill.a+.17*roller.g);
                float packedStrip=saturate(.74*tire+.48*polishing);
                float dry=closeRoad*(1.-.63*packedStrip);
                float coarseBinder=(rollerAge-.5)*.25+(roller.a-.5)*.10+.051*(chips.b-.5);
                // Broken shoulder crust, worn through locally by windblown sand.
                // Limit loose stone to the outside of the white painted edge.
                float crust=(1.-smoothstep(.11,.62,abs(edge+.074)))*closeRoad;
                float loose=crust*smoothstep(.27,.62,.52*rill.b+.26*stain.x+.22*chips.r);
                float looseStone=smoothstep(.008,.19,gritContrast+.39*clast+.054*(chips.g-.5));
                roadDust=saturate(roadDust+loose*(.268+.21*looseStone));
                // Fine longitudinal roller streaks and gently polished wheel paths.
                half3 road=lerp(half3(.062,.070,.082),half3(.137,.143,.153),
                    .27*stain.y+.33*stain.g+.17*rill.w+.23*mantle.r);
                float repairLine=smoothstep(.51,.93,stain.a)*(1.-smoothstep(.036,.235+da,abs(sharpEdge+.47)));
                road*=1.-.18*repairLine-.072*crushed*(1.-bandWear);
                road*=1.+.094*(roller.r-.5)+.083*(rill.x-.5)-.147*tire-.092*polishing;
                // Fissures follow cold joints and tire paths. Vary the spacing
                // and interrupt the hairlines where compacted dust has filled in.
                float scaledRun=run*.077+stain.w*.27+.035*(rill.w-.5)+.008*(chips.g-.5)+.002*gritContrast;
                float breaks=stripe((frac(scaledRun+.5)-.5)*12.987,.0056,px*1.18);
                float crack=breaks*smoothstep(.33,.61,rill.x-.18*(chips.y-.5))*(1.-smoothstep(.01,.09,px));
                float fracture=(1.-smoothstep(.005,.029+pathWidth,abs(laneDist-.175+.033*(chips.z-.5)+.117*(rill.w-.5))))*
                   smoothstep(.44,.70,rill.g+.19*stain.w)*tracks;
                road*=1.-.62*crack-.20*fracture+.42*gritContrast+.15*clast;
                road*=1.+dry*coarseBinder-.058*closeRoad*packedStrip;
                float flake=1.-saturate((chips.x-.57)*.50+(gritTex.y-.43)*.79);
                float rim=stripe(edge+.322+.27*edgeErosion,.072,da);
                float dwell=1.-smoothstep(1.18-px,1.18+px,abs(frac(run/6.+.5)-.5)*6.);
                float cadence=lerp(dwell,.393,smoothstep(.42,1.6,px));
                float dividers=stripe(abs(across)-2.30,.075,dr)*mainRoad*clearRing*cadence;
                float amber=max(stripe(across,.066,dr)*(1.-mainRoad)*clearRing,
                   stripe(crossRoad,.065,ds)*clearSpoke)*cadence;
                float stop=stripe(abs(across)-band.y-1.55,.18,dr)*step(crossRoad,4.16);
                float clean=saturate(flake+.55*clast+.21*gritContrast-.70*crack)*smoothstep(.6,4.,apron);
                road=lerp(road,half3(.766,.756,.712),max(max(rim,dividers),stop)*clean*.85);
                road=lerp(road,half3(.903,.470,.081),amber*clean*.94);
                road=lerp(road,half3(.302,.237,.176),saturate(roadDust)*.69);
                road*=lerp(1.,grit,.76);
                road*=1.+loose*(.31*looseStone+.39*gritContrast-.05);

                // Finer pale deposits wind through dark gravel terraces. The
                // 8 m fan map and the site's real shallow drainage are blended
                // at independent scales, with no repeated directional stripes.
                float fan=.33*wind.a+.21*basin.b+.21*stain.r+.25*mantle.b;
                // The same mineral gradient continues from the bajada onto
                // the last stretch of the unsealed apron. Keep the whole
                // central kilometre and the approach road on their old grade.
                float outerBank=smoothstep(1032.,1132.,radius)*smoothstep(9.,40.,corridor)*_HeliosSun.w;
                float lenses=outerBank*(localFan.b-.372)*(.55+.19*wind.g);
                float weather=saturate(.158+localFan.b*.60+.38*(fan-.5)+.12*(rill.b-.5)+lenses);
                float gravel=crushed*metalMix;
                float apronGravel=1.-smoothstep(.06,1.28,abs(shoulder-.09+.62*(rill.y-.5)+.14*(chips.g-.5)));
                float watercourse=smoothstep(.035,.182,-i.world.y);
                float lee=saturate(.5+dot(i.landN.xz,float2(1.36,-1.63))+.18*(wind.x-.5));
                float lag=smoothstep(.3,.78,stain.g*.45+mantle.r*.38+wind.x*.17);
                half3 soil=lerp(half3(.153,.128,.110),half3(.396,.302,.222),weather);
                soil*=1.+.116*(mantle.b-.5)+.117*(stain.y-.5)+.069*(rill.x-.5);
                float3 fines=lerp(float3(.165,.14,.121),float3(.299,.239,.188),.64*bandWear+.36*rill.y);
                float scree=(.51+.31*bandWear+.035*(chips.g-.5))*gravel;
                soil=lerp(soil,fines*float3(.876,.974,1.104),scree);
                soil=lerp(soil,road*(1.+.39*bandWear),apronGravel*(.21+.18*lag));
                float mineral=rubble.z-.538,slab=rubble.w-.488;
                float chipsOnTop=(.47+.61*gravel+.28*lag)*saturate(.34+slab*2.82);
                soil*=grit*max(.46,1.+gritContrast*.85+clast*.38-.11*watercourse+.16*(lee-.5));
                soil*=max(.51,1.+(mineral*.94+.277*slab)*(.61+chipsOnTop));
                soil+=float3(.024,.022,.018)*(1.-lag)*gravel*(.58+1.4*clast);
                // Weathered slate and quartz have distinct albedo and aspect.
                // Reuse the clast mip at independent physical scales. Cohesion
                // breaks up the shoulder bank into discontinuous drifts.
                float cobbleBand=smoothstep(.04,.86,spill)*(1.-smoothstep(2.95,8.2,spill));
                float broken=smoothstep(.24,.67,rill.z*.48+.37*stain.r+.15*chips.g);
                float darkClast=smoothstep(.031,.185,slab-mineral*.51)*(.69+.31*broken);
                float facets=smoothstep(.022,.181,slab+mineral*.83);
                float mixStone=saturate(.54*lag+.43*cobbleBand+.36*broken);
                soil=lerp(soil,half3(.089,.087,.092),darkClast*mixStone*.75);
                soil+=half3(.124,.111,.085)*facets*mixStone*(.65+.35*rill.a);
                soil*=1.+(.061+.23*cobbleBand)*(broken-.5)+.083*(rill.z-.5);
                // Concrete island cap with 6 m cast panels and narrow expansion joints.
                float2 seams=abs(frac(p/6.+.5)-.5)*6.;
                float joint=max(stripe(seams.x,.011,dp.x),stripe(seams.y,.011,dp.y));
                half tint=SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,(floor((p+3.)/6.)+.5)/512.,0.).y-.5h;
                half3 concrete=half3(.309,.304,.286)*(1.+tint*.135*(1.-smoothstep(.44,1.8,px))+
                    (rill.b-.5)*.17+(chips.y-.5)*.087-.42*joint);
                concrete*=lerp(1.,grit,.47)*(1.+gritContrast*.23+.10*clast);
                // Internal service apron: continuous access past the hot tanks, workshop and switchyard.
                float2 cdist=abs(p);
                float2 radial=abs(cdist-float2(39.,34.));
                float localRoad=max(min(radial.x,radial.y),max(cdist.x-42.6,cdist.y-37.6));
                // Dead-end driveway into equipment bay, apron loop and separate approaches.
                localRoad=min(localRoad,max(abs(p.x),p.y+34.));
                localRoad=min(localRoad,max(abs(p.y-34.),abs(p.x)-112.));
                localRoad=min(localRoad,max(abs(p.y+34.),-p.x-112.));
                localRoad=min(localRoad,max(abs(p.x+79.35),max(p.y+18.,-34.-p.y)));
                localRoad=min(localRoad,max(abs(p.x-55.),max(p.y-34.,-70.-p.y)));
                localRoad=min(localRoad,max(abs(p.y+70.),abs(p.x-83.)-27.9));
                localRoad=min(localRoad,abs(radius-118.));
                float driveSd=localRoad-3.75;
                float ac=max(dp.x,dp.y);
                float route=1.-smoothstep(-ac,ac,driveSd);
                float shoulderMark=stripe(driveSd+.34,.11,ac);
                float verge=stripe(driveSd-.29,.29,ac);
                float edgeLimit=stripe(radius-136.,.26,dr);
                float2 tanks=float2(length(p-float2(-43.5,71.5)),length(p-float2(-6.,71.5)));
                float safeRing=min(abs(min(tanks.x,tanks.y)-18.1),abs(radius-24.));
                float drum=stripe(safeRing,.22,ac);
                float court=max(abs(p.y+46.)-19.,abs(p.x-27.)-6.3);
                float bayMarks=stripe(abs(frac(p.y/3.+.5)-.5)*3.,.086,dp.y)*step(court,0.)*step(-64.,p.y)*step(p.y,-42.);
                half3 paving=concrete*lerp(.86,1.,1.-smoothstep(15.,22.,abs(28.-radius)));
                paving=lerp(paving,half3(.15,.149,.137),verge*.62);
                paving=lerp(paving,road*.52+concrete*.17,route);
                paving=lerp(paving,half3(.81,.78,.70),.74*max(shoulderMark,bayMarks));
                concrete=lerp(paving,half3(.87,.51,.089),max(drum,edgeLimit)*.88);
                #if defined(CINEMA_PLANT_LIGHTS)
                concrete=SLCourt(p,concrete,dp,gritContrast);
                #endif
                // Seven short maintenance spurs end 25.5 m beyond the ring.
                // Cover road paint and the outer shoulders first. Two travelled
                // strips survive in the drift. South access remains continuous.
                UNITY_BRANCH if(radius>997. && access>32. && pavement>0.)
                {
                    float fillEnd=smoothstep(997.,1019.2,radius);
                    float faded=smoothstep(32.,151.,access);
                    float scour=.49*(mantle.y-.5)+.52*(stain.r-.5)+.24*(rill.z-.5);
                    float worn=1.-smoothstep(.13,.69+min(.65,pathWidth),laneDist);
                    float packed=saturate(.17+.56*worn+.19*roller.b-.21*scour);
                    float sand=fillEnd*(1.-fillEnd);
                    float erosion=saturate(fillEnd+sand*(1.26+.95*scour-2.12*packed));
                    pavement*=1.-erosion*faded;
                    road=lerp(road,soil*(.913+.087*stain.a),fillEnd*faded*(.81-.56*packed));
                }
                half3 base=lerp(lerp(soil,concrete,yard),road,pavement*(1.-yard));
                base=DDGroundMark(p,base,px,gritContrast);

                float2 rel=p-_FieldCar.xy;
                float2 local=float2(dot(rel,float2(_FieldCar.w,-_FieldCar.z)),dot(rel,_FieldCar.zw));
                half contact=SAMPLE_TEXTURE2D(_Contact,sampler_Contact,local*_PVRoad.x+.5).r;
                // Escorts also park at the gate and at the second-ring work bays.
                if(distanceM<100. && max(_EscortSize.x,_EscortSize.z)>.05)
                    contact*=Escort(p,_EscortA,_EscortSize.xy,px)*Escort(p,_EscortB,_EscortSize.zw,px);
                half2 plan=SAMPLE_TEXTURE2D(_FarmPlan,sampler_FarmPlan,p/2048.+.5).rg;
                plan*=1.-smoothstep(1008.,1024.,radius);
                plan.r=DDGroundPlan(p,plan.r,px);
                Light sun=GetMainLight(TransformWorldToShadowCoord(i.world));
                half night=saturate(_CarLighting.x);
                float2 slope=(gritTex.rb-.5)*.17+(chips.ra-.5)*.084+(fine.gb-.5)*.08;
                slope*=_HeliosReference>.5 ? lerp(1.82,.75,max(pavement,yard))+gravel*.36 : (lerp(.89,.55,max(pavement,yard))+gravel*.20)*(1.-smoothstep(25.,190.,distanceM));
                slope+=fragment.xy*lerp(.92+gravel*.23,.31-.12*polishing,max(pavement,yard));
                slope+=rubble.xy*(.27+chipsOnTop*.43)*(1.-max(pavement,yard));
                // Shallow wheel depressions, approximately 8 mm at full load.
                // The profile crosses zero at the bottom of the rut and has no
                // effect near junctions, over the kerb or on the service court.
                float side=abs(across)-lerp(2.22,4.60*step(2.30,abs(across)),mainRoad);
                float wall=smoothstep(.0,.117,laneDist)*(1.-smoothstep(.137,.341,laneDist));
                float gradient=sign(trackDelta*side*across)*compressed*wall*(.031+.017*rollerAge);
                slope-=p*(gradient/max(1.,radius));
                slope+=closeRoad*fragment.xy*(.24-.14*packedStrip+.26*loose);
                float3 normal=normalize(i.landN+float3(slope.x,0.,slope.y));
                half visibility=HeliosVisibility(i.world,float3(0.,1.,0.),HeliosContact(i.world,distanceM,sun.shadowAttenuation),distanceM);
                #if defined(CINEMA_PLANT_LIGHTS)
                visibility=min(visibility,SLCorridorSun(i.world,sun.direction,HSNearWeight(distanceM),px));
                #endif
                half3 ambient=_HeliosReference>.5 ? half3(.412,.485,.602) : HeliosDiffuse(normal)*.76;
                float groundOcc;
                if(_HeliosReference<.5)ambient=SolsticeBounce(i.world,normal,v,.73,groundOcc)*.76;
                ambient*=CinemaContactGround(p,local,dp,distanceM,contact);
                half3 radiance=sun.color*visibility;
                half3 col=(ambient*(1.-.60*plan.r)+radiance*saturate(dot(normal,sun.direction))*(_HeliosReference>.5?1.24:1.12))*base;
                float lobe=saturate(dot(normal,SafeNormalize(sun.direction+v)));
                float grazing=Pow4(1.0-saturate(v.y));
                float shine=lerp(.13,1.,pavement)*(.78+.28*polishing)*(1.-saturate(roadDust)*.62);
                col+=radiance*(.022*pow(lobe,31.)+.041*pow(lobe,119.))*(1.+grazing*.94)*grit*shine;
                // Fresnel return and a rough GGX tail for compressed wheel marks.
                float rough=saturate(.71-.14*pavement-.10*polishing-.16*clast+.098*gritContrast);
                float alpha2=Pow4(rough);
                float denom=max(.022,1.-lobe*lobe*(1.-alpha2));
                float glint=alpha2/(denom*denom);
                float backlight=Pow4(saturate(dot(-v,sun.direction)));
                col+=radiance*(.0037+.024*backlight)*glint*saturate(dot(normal,sun.direction))*(.35+.65*shine);
                half3 skySheen=lerp(half3(.58,.68,.81),half3(.075,.116,.225),night);
                // The old constant floor washed out the wheel paths at grazing
                // angles. Keep highlight energy, vary the broad return with
                // exposed aggregate and age, leave night and distant roads alone.
                float lowSky=1.+closeRoad*(-.189-.129*packedStrip+.142*(rollerAge-.5)+.26*gritContrast);
                col+=skySheen*(grazing*.105+.028*Pow4(1.-saturate(dot(v,normal))))*grit*shine*lowSky;
                // 46m asymmetric ECE dual-cone headlamp projection (longer/wider right kerb fan).
                float forward=(local.y-_PVLamps.z)/_PVRoad.y;
                float fw=max(forward,0.0);
                float nearLat=(abs(local.x)-_PVLamps.x)/(.85*_PVRoad.z+fw*.28);
                float nearPool=exp2(-(nearLat*nearLat)*2.6)*smoothstep(.08,1.35,forward)*(1.0-smoothstep(4.0,16.0,forward));
                float rightBias=smoothstep(-.35,1.15,local.x);
                float maxRange=lerp(38.0,46.0,rightBias);
                float sideWidth=lerp(1.05,1.38,rightBias);
                float farLat=(local.x/_PVRoad.z-lerp(0.0,.55,rightBias))/(.72+fw*.145*sideWidth);
                float twinDx=(abs(local.x)-_PVLamps.x)/(.95*_PVRoad.z+fw*.11);
                float twinCore=exp2(-(twinDx*twinDx)*1.9);
                float farEnvelope=lerp(twinCore,exp2(-(farLat*farLat)*1.65),smoothstep(4.0,16.0,fw));
                float distAtten=1.0/(1.0+fw*fw*.0038+fw*.045);
                float farBeam=farEnvelope*smoothstep(1.2,4.8,forward)*(1.0-smoothstep(maxRange*.70,maxRange,forward))*distAtten;
                float2 toLampXZ=(_FieldCar.xy+_FieldCar.zw*_PVLamps.z + float2(_FieldCar.w,-_FieldCar.z)*(_PVLamps.x*sign(local.x)))-p;
                float3 toLamp=SafeNormalize(float3(toLampXZ.x,_PVLamps.y,toLampXZ.y));
                float lampSpec=pow(saturate(dot(normal,SafeNormalize(toLamp+v))),18.0);
                float headMix=nearPool*.88+farBeam*1.15;
                half3 headColor=lerp(half3(.70h,.88h,1.08h),half3(.58h,.82h,1.06h),saturate(fw/28.0));
                col+=_Beams*_PVRoad.w*headMix*lerp(.14h,2.65h,night)*headColor*(base*(.85h+.30h*grit)+lampSpec*.22h*grit);

                // Full-width crimson taillight diffuse bounce behind the rear diffuser.
                float rearDist=(_PVLamps.w-local.y)/_PVRoad.z;
                float tailOffset=(abs(local.x)-_PVLamps.x)/_PVRoad.z;
                float tailCoreX=max(tailOffset+.12,0.0);
                float tailLat=exp2(-(tailCoreX*tailCoreX)*18.0)*(1.0-smoothstep(0.,.34,tailOffset));
                float tailLong=smoothstep(.02,.28,rearDist)*(1.0-smoothstep(.55,3.6,rearDist));
                float tailAtten=1.0/(1.0+max(rearDist,0.0)*.95);
                float tailPool=tailLat*tailLong*tailAtten;
                half tailRough=.72h+.56h*saturate(grit-.55h);
                col+=_TailGlow*_PVRoad.w*tailPool*lerp(.04h,.92h,night)*half3(1.15h,.07h,.11h)*tailRough*(.42h+base*2.4h);
                col+=SolsticeTaskLight(i.world,normal,v,base,rough);
                col*=contact;
                col=lerp(col,mountain,terrainMix);
                float exitFog=smoothstep(4480.,5840.,radius);
                if(_HeliosReference>.5){
                    float pathLength=max(0.,distanceM-22.)/(1.+.0032*max(0.,_WorldSpaceCameraPos.y));
                    return half4(lerp(col,float3(.59,.53,.448),lerp(1.-exp(-pathLength*.00059),1.,exitFog)),1.);
                }
                float3 mixed=HeliosDust(CinemaAirPath(col,i.world,terrainMix),i.world);
                return half4(lerp(mixed,CinemaAirBasin(-v),exitFog),1.);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
