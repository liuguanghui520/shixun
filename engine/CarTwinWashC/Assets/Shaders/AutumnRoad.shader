Shader "CarTwin/AutumnRoad"
{
    Properties
    {
        _NoiseTex("Aggregate",2D)="gray" {}
        [HideInInspector] _RoadStone("Mineral bed",2D)="gray" {}
        [HideInInspector] _LitterColour("Litter RGB height",2D)="gray" {}
        [HideInInspector] _LitterRelief("Litter slope roughness cover",2D)="gray" {}
        [HideInInspector] _LoamBed("Earth relief and moss",2D)="gray" {}
        [HideInInspector] _SoilReady("Soil pack",Float)=0
        _Contact("Contact",2D)="white" {}
        _Course("Course",Vector)=(38,62,0,0)
        _FieldCar("Vehicle",Vector)=(0,0,0,1)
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
            #pragma target 3.0
            #pragma vertex RoadVertex
            #pragma fragment RoadFragment
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            TEXTURE2D(_NoiseTex); SAMPLER(sampler_NoiseTex);
            TEXTURE2D(_Contact); SAMPLER(sampler_Contact);
            float4 _PVLamps, _PVRoad;
            TEXTURE2D(_RoadStone); SAMPLER(sampler_RoadStone);
            TEXTURE2D(_GroveHabitat); SAMPLER(sampler_GroveHabitat);
            TEXTURE2D(_LitterColour); SAMPLER(sampler_LitterColour);
            TEXTURE2D(_LitterRelief);
            TEXTURE2D(_LoamBed); SAMPLER(sampler_LoamBed);
            #ifndef CAR_GROVE_FILM
            #define CAR_GROVE_FILM
            float4 _GroveFilm;
            #endif
            #include "AutumnAir.hlsl"
            CBUFFER_START(UnityPerMaterial)
                float4 _FieldCar, _Course;
                float _Beams;
                float _TailGlow;
                float _SoilReady;
            CBUFFER_END
            float _AutumnNight;
            struct Vertex { float4 position : POSITION; float3 normal : NORMAL; };
            struct Pixel { float4 position : SV_POSITION; float3 world : TEXCOORD0; float3 normal : TEXCOORD1; };
            Pixel RoadVertex(Vertex v)
            {
                Pixel o;
                o.normal=TransformObjectToWorldNormal(v.normal);
                o.world=TransformObjectToWorld(v.position.xyz);
                o.position=TransformWorldToHClip(o.world);
                return o;
            }
            float stripe(float dist,float width,float footprint)
            {
                return (1-smoothstep(max(0.0,width-footprint),width+footprint,abs(dist)))*saturate(width/footprint*1.6);
            }
            float2 Turn(float2 p, float2 rot)
            {
                return float2(p.x*rot.x-p.y*rot.y,p.x*rot.y+p.y*rot.x);
            }

            // All leaf variants have the same physical scale as the ground
            // meshes. UV derivatives are explicit inside the roadside branch.
            void Duff(float2 uv, float2 dx, float2 dy, float2 rot,
                      out half4 pigment, out float4 relief)
            {
                pigment=SAMPLE_TEXTURE2D_GRAD(_LitterColour,sampler_LitterColour,uv,dx,dy);
                relief=SAMPLE_TEXTURE2D_GRAD(_LitterRelief,sampler_LitterColour,uv,dx,dy);
                relief.xy=Turn(2.*relief.xy-1.,float2(rot.x,-rot.y));
            }

            half4 RoadFragment(Pixel i) : SV_Target
            {
                float2 p=i.world.xz;
                float2 arc=float2(abs(p.x),max(abs(p.y)-_Course.y,0.0));
                float lane=length(arc)-_Course.x;
                float edge=abs(lane);
                float da=max(.00035,fwidth(lane)*.65);
                float2 dpdx=ddx(p), dpdy=ddy(p);
                float pixel=sqrt(max(dot(dpdx,dpdx),dot(dpdy,dpdy)));
                float distanceM=distance(_WorldSpaceCameraPos.xyz,i.world);
                half night=saturate(max(_AutumnNight,_GroveFilm.z));
                float3 terrain=SafeNormalize(i.normal);
                float3 v=GetWorldSpaceNormalizeViewDir(i.world);
                float haze=GroveHaze(distanceM,i.world.y,night);

                // A cubemap sees only the broad colour masses. Avoid PCF, fine
                // aggregate, vehicle spill, volumetric integration and self-contact.
                UNITY_BRANCH if (_GroveFilm.y>.5)
                {
                    Light key=GetMainLight();
                    half mask=1-smoothstep(4.12-da,4.2+da,edge);
                    half4 land=SAMPLE_TEXTURE2D_LOD(_GroveHabitat,sampler_GroveHabitat,p/320+.5,0);
                    half3 earth=lerp(half3(.144h,.082h,.038h),half3(.099h,.103h,.039h),
                                     smoothstep(4.9,6.2,edge)*saturate(land.a-.42h*land.b));
                    half3 coarse=lerp(earth,half3(.114h,.119h,.126h),mask);
                    coarse=lerp(coarse,half3(.57h,.545h,.48h),stripe(edge-3.902,.07,da));
                    half3 light=GroveBounce(i.world,terrain,night)
                        +key.color*(GroveSun(i.world,key.direction,1,distanceM)*saturate(dot(terrain,key.direction)));
                    return half4(lerp(coarse*light,GroveHorizon(-v,key.direction,night),haze),1);
                }

                // World-locked bands run from the 10 m weathering pattern down
                // to millimetre chips. Mips carry linear coverage and signed slopes.
                float quality=_GroveFilm.x;
                half4 stains=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.00018);
                half4 large=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.00121);
                half4 mid=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.0102);
                half4 fleck=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.052);
                float2 bedUV=p*.461+(large.rg-.5)*.113;
                half4 chip=SAMPLE_TEXTURE2D(_RoadStone,sampler_RoadStone,bedUV);
                half4 pebble=chip;
                float2 slope=chip.gb-.5;
                float2 gravelSlope=slope;
                half fine=1-smoothstep(.005,.029,pixel);
                half nearBed=1-smoothstep(.025,.105,pixel);
                half pores=0;
                UNITY_BRANCH if (quality>.5)
                {
                    // Independent, rotated beds of loose gravel. Carry the slope
                    // back to world XZ with the transpose of the UV rotation.
                    float2 gravelUV=float2(.8*p.x+.6*p.y,.8*p.y-.6*p.x)*.183+(large.ba-.5)*.086;
                    pebble=SAMPLE_TEXTURE2D(_RoadStone,sampler_RoadStone,gravelUV);
                    float2 g=pebble.gb-.5;
                    gravelSlope=float2(.8*g.x-.6*g.y,.6*g.x+.8*g.y);
                }
                UNITY_BRANCH if (quality>1.5)
                {
                    half4 fines=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.329);
                    pores=(fines.w-.5h)*fine;
                    UNITY_BRANCH if (quality>2.5)
                    {
                        half4 sand=SAMPLE_TEXTURE2D(_RoadStone,sampler_RoadStone,float2(-p.y,p.x)*.802);
                        slope+=float2(sand.b-.5,.5-sand.g)*(.36*fine);
                        pores+=(sand.r-.46h)*fine;
                    }
                }

                // The wear follows the signed distance to the stadium, so there
                // is no UV seam at either straight-to-curve tangent.
                float drift=.22*(stains.y-.5)+.072*(large.w-.5);
                float tire=abs(lane-drift)-.81;
                float2 rollerUV=float2((lane-drift)*.049,dot(p,float2(.61,.79))*.0011);
                half4 roll=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,rollerUV);
                float breadth=.312+.09*(large.r-.5);
                half path=1-smoothstep(.045,breadth+da,abs(tire));
                half rubber=path*(.46h+.34h*roll.y+.20h*large.b);
                half polish=rubber*(.73h+.27h*roll.x);
                half old=stains.z*.56h+large.g*.44h;
                half grain=(chip.r-.46h)*(.78h-.27h*polish)*nearBed;
                half grit=1+grain+.17h*(fleck.r-.5h)+.095h*(mid.y-.5h)+.10h*pores;
                half tint=.115h*(stains.r-.5h)+.098h*(large.a-.5h)+.059h*(roll.r-.5h);
                half3 asphalt=lerp(half3(.101h,.109h,.121h),half3(.135h,.137h,.133h),old);
                asphalt*=grit*(1+tint-.245h*rubber-.104h*smoothstep(3.65,4.18,edge));

                // Preserve the survey line and verge width. Tiny flakes in the
                // paint, crumbling edges and pale screenings taper out with distance.
                float chips=(chip.a-.345)*.009*nearBed+(fleck.a-.5)*.011;
                float lineDist=edge-3.902+chips;
                half fogLine=stripe(lineDist,.07,da);
                half rim=smoothstep(.037,.072,abs(lineDist));
                half aging=saturate(.47h*fleck.g+.32h*mid.z+.21h*chip.a);
                half paint=fogLine*(.947h-nearBed*(.15h+.28h*rim)*(1-aging));
                asphalt=lerp(asphalt,half3(.63h,.603h,.53h)*(.82h+.18h*grit),paint);
                float ledge=edge+.047*(mid.r-.5)+.072*(large.x-.5)+.028*(fleck.y-.5)+chips;
                half road=1-smoothstep(4.16-da-.012,4.16+da+.012,ledge);
                half margin=smoothstep(3.98,4.26,ledge)*(1-smoothstep(4.74,5.47,ledge));
                half exposed=saturate((.79h+.44h*(mid.g-.5h))*pebble.a+.19h*chip.a);
                // Roadbed at the datum. Evaluate the more expensive ecological
                // layers only outside the swept tyre paths, never in the probe.
                half3 base=asphalt;
                float2 bump=.265*slope*(1-.39*polish)*nearBed*(1-.52*paint);
                float earthRough=.86;
                UNITY_BRANCH if (edge>3.38-da)
                {
                    float2 habitatUV=p/320.+.5;
                    float4 site=SAMPLE_TEXTURE2D_LOD(_GroveHabitat,sampler_GroveHabitat,habitatUV,0);
                    float hi=max(max(site.r,site.g),max(site.b,site.a));
                    float lo=min(min(site.r,site.g),min(site.b,site.a));
                    // Unity may supply a white, grey or opaque-black dummy map.
                    float ready=GroveMapWeight(p)*smoothstep(.002,.04,hi-lo)*smoothstep(.0,.027,dot(site.rgb,1.0.xxx));
                    float4 prior=float4(.0,.27+.35*stains.g,.38+.36*stains.a,.16+.59*stains.r);
                    site=lerp(prior,site,ready);
                    float bank=smoothstep(4.73,6.7,ledge+.58*(large.r-.5));
                    float root=saturate(site.r*bank);
                    float drain=(1.-smoothstep(.37,1.36,abs(ledge-6.09+.43*(large.b-.5))))*bank;
                    float wet=saturate(.12+.65*site.g+.36*drain+.21*root+.22*(large.a-.5));
                    float tilt=length(terrain.xz);
                    float scree=smoothstep(.12,.386,tilt+.113*(stains.a-.5)+.12*(large.z-.5));
                    float grass=saturate(site.a+.54*(stains.r-.5)+.37*(large.g-.5)-root);
                    float canopy=saturate(site.b+.47*(stains.w-.5)+.37*(large.b-.5));

                    float4 loam=float4(mid.r,.5+gravelSlope.x,.5+gravelSlope.y,mid.g);
                    half4 leaf=half4(.188,.096,.031,fleck.b);
                    float4 fibre=float4(slope.x,slope.y,.74,fleck.g);
                    float close=1.-smoothstep(.028,.172,pixel);
                    UNITY_BRANCH if (_SoilReady>.5)
                    {
                        // A 1.92 m mineral bed underneath the 2.56 m litter.
                        // Independent rotations and slow phase shifts break up
                        // repeats without ever changing with the camera.
                        float2 bend=(stains.gb-.5)*.59+(large.xy-.5)*.093;
                        float2 uv=p/1.92 + (stains.ar-.5)*.67;
                        loam=SAMPLE_TEXTURE2D_GRAD(_LoamBed,sampler_LoamBed,uv,dpdx/1.92,dpdy/1.92);
                        const float2 r0=float2(.96,.28);
                        Duff(Turn(p/2.56,r0)+bend,Turn(dpdx/2.56,r0),Turn(dpdy/2.56,r0),r0,leaf,fibre);
                        UNITY_BRANCH if (quality>.5 && distanceM<56.)
                        {
                            const float2 r1=float2(-.6,.8);
                            half4 other;
                            float4 pulp;
                            Duff(Turn(p/2.21,r1)-bend.yx+.341,Turn(dpdx/2.21,r1),Turn(dpdy/2.21,r1),r1,other,pulp);
                            float winner=other.a-leaf.a+.87*(large.b-.5)+.51*(stains.g-.5);
                            float mixup=smoothstep(-.112,.112,winner)*(1.-smoothstep(38.,56.,distanceM));
                            leaf=lerp(leaf,other,mixup);
                            fibre=lerp(fibre,pulp,mixup);
                        }
                    }

                    // Stones protrude through the darker, wet humus. Coarse
                    // gravel is concentrated on the shoulder and steep banks.
                    float rockMask=saturate(.16+.83*margin+.71*scree+.21*drain-.3*root);
                    float stoneH=.49*exposed+.32*pebble.r+.19*chip.a;
                    float gravel=smoothstep(.41,.84,stoneH+rockMask*.52-loam.x*.26);
                    float lichen=saturate(.35*grass+.48*wet+.23*root+.29*loam.w-.42*scree);
                    float moss=bank*smoothstep(.42,.9,lichen+.69*(loam.w-.5)+.29*(mid.g-.5));
                    half3 humus=lerp(half3(.061,.035,.019),half3(.216,.137,.078),
                                      saturate(.49*loam.x+.28*mid.g+.23*stains.b));
                    half3 clay=lerp(humus,half3(.194,.129,.081),.61*margin);
                    half3 stone=lerp(half3(.059,.052,.048),half3(.365,.322,.258),pebble.r);
                    stone=lerp(stone,stone.bgr,.29*scree);
                    half3 earth=lerp(clay,stone,gravel);
                    half3 velour=lerp(half3(.046,.059,.019),half3(.173,.161,.055),
                                       saturate(.42*loam.x+.36*loam.w+.28*grass));
                    earth=lerp(earth,velour,moss*(1.-.52*gravel));
                    earth*=.89+.21*loam.x+.20*(fleck.g-.5)+.24*grain;
                    earth*=1.-.18*stripe(ledge-4.21,.057,da);

                    // Whole, raised edges survive while lower leaves recede
                    // into mud. Break up drifts at drainage and root transitions.
                    float deposit=.12+.52*canopy+.31*root+.21*drain+.4*(large.r-.5)
                                  +.26*(mid.z-.5)-.24*grass-.29*scree-.18*margin;
                    float lip=smoothstep(3.42,4.71,edge+.53*(large.z-.5));
                    float depth=leaf.a+.73*deposit-.15*loam.x-.13*gravel;
                    float softness=lerp(.295,.091,close);
                    float litter=lip*smoothstep(.65-softness,.65+softness,depth)*saturate(.13+1.38*fibre.a);
                    float moist=saturate(wet*(.54+.43*loam.a)+.23*root);
                    half3 litterRGB=leaf.rgb*lerp(half3(.89,.79,.72),half3(1.11,1.04,.95),stains.b);
                    half3 floorRGB=lerp(earth,litterRGB,litter);
                    floorRGB*=1.-moist*.22-root*.20;
                    base=lerp(base,floorRGB,max(1.-road,litter*.71));
                    float2 soilSlope=(loam.yz-.5)*.74+gravelSlope*(.13+.49*gravel);
                    float2 leafSlope=fibre.xy*.56+soilSlope*.24;
                    float2 relief=lerp(soilSlope,leafSlope,litter)*close;
                    bump=lerp(bump,relief,max(1.-road,litter*.71));
                    earthRough=lerp(.88+.073*moss-.095*gravel,fibre.z,litter)-.183*moist;
                }

                float2 rel=p-_FieldCar.xy;
                float2 local=float2(dot(rel,float2(_FieldCar.w,-_FieldCar.z)),dot(rel,_FieldCar.zw));
                half contact=SAMPLE_TEXTURE2D(_Contact,sampler_Contact,local*_PVRoad.x+.5).r;
                Light sun=GetMainLight(TransformWorldToShadowCoord(i.world));
                half shade=GroveSun(i.world,sun.direction,sun.shadowAttenuation,distanceM);
                half3 radiance=sun.color*shade;
                bump+=(fleck.xy-.5)*(.037*nearBed)+(mid.xy-.5)*.021;
                float3 normal=SafeNormalize(terrain+float3(bump.x,0,bump.y));
                half3 ambient=GroveBounce(i.world,normal,night);
                half nl=saturate(dot(normal,sun.direction));
                half3 col=(ambient+radiance*nl*1.21h)*base;

                // A broad dielectric lobe, narrowed only by polished wheel paths.
                // Filter unresolved normals back into roughness instead of
                // sharpening glints as the camera approaches the horizon.
                float variability=(chip.a-.345)*nearBed;
                float rough=lerp(earthRough,.784-.144*polish-.077*variability+.039*(mid.b-.5),road);
                rough=clamp(rough+.044*(1-nearBed)+.025*paint,.555,.945);
                float nh=saturate(dot(normal,SafeNormalize(sun.direction+v)));
                float nv=saturate(dot(normal,v));
                float alpha2=Pow4(rough);
                float denom=1+(alpha2-1)*nh*nh;
                float spec=.011*alpha2*nl/((denom*denom)*(.46+.54*nv));
                col+=radiance*spec*(.39h+.61h*road);
                float fresnel=Pow4(1.0-saturate(dot(normalize(i.normal),v)));
                col+=ambient*fresnel*(.024h+.072h*road)*(.68h+.32h*shade);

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
                col*=contact;
                col=lerp(col,GroveHorizon(-v,sun.direction,night),haze);
                return half4(col+AutumnAir(i.world,sun.direction,night),1);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
