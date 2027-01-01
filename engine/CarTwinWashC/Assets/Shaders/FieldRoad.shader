Shader "CarTwin/FieldRoad"
{
    Properties
    {
        _NoiseTex("Aggregate",2D)="gray" {}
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
            CBUFFER_START(UnityPerMaterial)
                float4 _FieldCar, _Course;
                float _Beams;
                float _TailGlow;
            CBUFFER_END
            float4 _CarLighting;
            struct Vertex { float4 position : POSITION; };
            struct Pixel { float4 position : SV_POSITION; float3 world : TEXCOORD0; };
            Pixel RoadVertex(Vertex v)
            {
                Pixel o;
                o.world=TransformObjectToWorld(v.position.xyz);
                o.position=TransformWorldToHClip(o.world);
                return o;
            }
            float stripe(float dist,float width,float footprint)
            {
                return (1-smoothstep(max(0.0,width-footprint),width+footprint,abs(dist)))*saturate(width/footprint*1.6);
            }
            half4 RoadFragment(Pixel i) : SV_Target
            {
                float2 p=i.world.xz;
                float3 v=GetWorldSpaceNormalizeViewDir(i.world);
                float distanceM=distance(_WorldSpaceCameraPos,i.world);
                float2 footprint=max(.0005,fwidth(p)*.62);
                float aa=max(footprint.x,footprint.y);
                half4 small=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.205);
                half4 mid=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.028);
                half4 large=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.00165);
                half4 stains=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.00019);
                half grit=1.0h+(small.x-.5h)*.63h+(mid.y-.5h)*.24h+(large.w-.5h)*.116h+(stains.x-.5h)*.19h;

                // Slightly different tones and abraded expansion joints on each slab.
                float2 slab=abs(frac((p+float2(2.95,1.4))/6.0)-.5)*6.0;
                float joint=max(stripe(slab.x,.01,footprint.x),stripe(slab.y,.01,footprint.y));
                float2 cell=floor((p+float2(2.95,1.4))/6.0+.5);
                half tint=SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,(cell+.5)/512,0).y-.5h;
                half3 concrete=half3(.266h,.269h,.273h)*(1.0h+tint*.098h-joint*.44h);
                float outside=smoothstep(239,241,max(abs(p.x),abs(p.y)));
                float2 offset=float2(abs(p.x),max(abs(p.y)-_Course.y,0));
                float lane=length(offset)-_Course.x;
                float edge=abs(lane);
                float da=max(.00035,fwidth(lane)*.6);
                float course=1-smoothstep(4.16-da,4.16+da,edge);
                concrete=lerp(concrete,half3(.136h,.15h,.168h),course);
                half wear=abs(edge-.847h)+(large.y-.5h)*.082h;
                concrete*=1.0h-.139h*(1-smoothstep(.012,.237,wear))-.06h*(1-smoothstep(.0,.7,wear));
                concrete=lerp(concrete,half3(.412h,.314h,.227h),outside);

                // Markings use the very same two arcs and straights as the C# path.
                float run=abs(p.y)<_Course.y?p.y*sign(-p.x):
                    (_Course.y+_Course.x*atan2(offset.y,max(.001,offset.x)))*sign(-p.x*p.y);
                float dash=abs(frac(run/6.0)-.5)*6;
                float dashFade=1-smoothstep(1.18-aa,1.18+aa,dash);
                float white=max(stripe(edge-3.93,.085,da),
                                stripe(lane+2.04,.063,da)*dashFade);
                float ochre=max(stripe(lane-2.47,.071,da),stripe(lane-2.69,.032,da));
                // Survey ticks outside the course give visual scale in a long tracking shot.
                float tick=stripe(abs(frac(run/12)*12-6),.103,aa)*
                           (1-smoothstep(.49-aa,.49+aa,abs(edge-4.77)));
                half coverage=saturate(1.03h+(small.z-.5h)*.5h+(mid.z-.5h)*.41h);
                half3 base=lerp(concrete,half3(.82h,.80h,.71h),max(white,tick)*coverage);
                base=lerp(base,half3(.96h,.458h,.044h),ochre*coverage);
                base*=grit;

                float2 rel=p-_FieldCar.xy;
                float2 local=float2(dot(rel,float2(_FieldCar.w,-_FieldCar.z)),dot(rel,_FieldCar.zw));
                half contact=SAMPLE_TEXTURE2D(_Contact,sampler_Contact,local*_PVRoad.x+.5).r;
                Light sun=GetMainLight(TransformWorldToShadowCoord(i.world));
                half night=_CarLighting.x;
                half3 ambient=lerp(half3(.53h,.619h,.74h),half3(.056h,.093h,.185h),night);
                half3 radiance=sun.color*sun.shadowAttenuation;
                half3 col=(ambient+radiance*saturate(sun.direction.y)*1.38h)*base;
                float3 normal=normalize(float3((small.y-.5)*.14,1,(small.w-.5)*.14));
                float lobe=saturate(dot(normal,SafeNormalize(sun.direction+v)));
                float roadFresnel=Pow4(1.0-saturate(v.y));
                float microGrazing=(1.0-saturate(dot(normal,v)))*(.35+.65*grit);
                col+=radiance*(.054*pow(lobe,29.0)+.049*pow(lobe,130.0))*(1.0h+roadFresnel*.85h)*grit;
                half3 skySheen=lerp(half3(.58h,.66h,.76h),half3(.09h,.15h,.28h),night);
                half courseBoost=lerp(.85h,1.38h,(half)course);
                col+=skySheen*(roadFresnel*.24h+microGrazing*roadFresnel*.16h)*courseBoost*grit;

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
                half haze=1-exp2(-max(distanceM-18.0,0)*.0039);
                col=lerp(col,lerp(half3(.66,.623,.583),half3(.05,.082,.16),night),haze);
                return half4(col,1);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
