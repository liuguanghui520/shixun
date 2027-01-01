Shader "CarTwin/AutumnFlora"
{
    Properties
    {
        [NoScaleOffset] _MainTex("Bark or foliage (sRGB), coverage (A)",2D)="white" {}
        [NoScaleOffset] _MicroMap("Normal XY, roughness and transmission",2D)="gray" {}
        _SurfaceClass("Material calibration",Float)=0
        _Tint("Season tint", Color)=(1,1,1,1)
        [Enum(Wood,0,Crown,1,Herbs,2,Leaf,3)] _Kind("Surface",Float)=0
        _Cutoff("Spray coverage", Range(0,1))=.43
    }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="TransparentCutout" "Queue"="AlphaTest" }
        Cull Off
        ZWrite On
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
        #include "AutumnAir.hlsl"
        TEXTURE2D(_MainTex); SAMPLER(sampler_MainTex);
        TEXTURE2D(_MicroMap);
        TEXTURE2D(_GroveHabitat); SAMPLER(sampler_GroveHabitat);
        TEXTURE2D(_GroveWindField); SAMPLER(sampler_GroveWindField);
        float _GroveWindReady;
        CBUFFER_START(UnityPerMaterial)
            float4 _Tint;
            float _Kind;
            float _Cutoff;
            float _SurfaceClass;
        CBUFFER_END
        float _AutumnNight;
        float4 _AutumnSubject;
        struct PlantVertex
        {
            float4 pointOS : POSITION;
            float3 normalOS : NORMAL;
            float4 tangentOS : TANGENT;
            float2 uv : TEXCOORD0;
            half4 color : COLOR;
            UNITY_VERTEX_INPUT_INSTANCE_ID
        };
        bool IsCrown() { return abs(_Kind-1.0)<.5; }
        // Keep the same world-space gust across neighbouring instances and their shadows.
        // Vertex alpha carries a bend weight. Detached leaves have their own rigid motion.
        float3 PositionInWind(PlantVertex v)
        {
            float3 p=TransformObjectToWorld(v.pointOS.xyz);
            if (_Kind>.5 && _Kind<2.5)
            {
                float gust=dot(p.xz,float2(-.47,-.28))+_Time.y*1.42;
                float ripple=dot(p,float3(2.2,1.55,-1.1))+_Time.y*4.4;
                float amplitude=(IsCrown()?.103:.058)*v.color.a;
                float2 shift=float2(.32+.59*sin(gust),.144+.2655*sin(gust)+.20*sin(gust*1.77));
                float flutter=.24;
                UNITY_BRANCH if (_GroveWindReady>.5 && _GroveFilm.y<.5)
                {
                    float4 field=SAMPLE_TEXTURE2D_LOD(_GroveWindField,sampler_GroveWindField,saturate(p.xz/320.+.5),0);
                    float wake=field.a*smoothstep(1.1,5.,p.y);
                    shift=lerp(field.rg*2.-1.,shift,saturate(wake));
                    flutter=.135+.18*field.b;
                }
                shift=amplitude*(shift+float2(1,.45)*flutter*sin(ripple));
                p+=float3(shift.x,-abs(shift.x)*.19,shift.y);
            }
            return p;
        }
        ENDHLSL

        Pass
        {
            Name "AutumnForward"
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex PlantVS
            #pragma fragment PlantPS
            #pragma multi_compile_instancing
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            struct FragmentData
            {
                float4 clipPos : SV_POSITION;
                float2 uv : TEXCOORD0;
                float3 world : TEXCOORD1;
                half3 normal : TEXCOORD2;
                half4 colorAO : TEXCOORD3;
                half4 tangent : TEXCOORD4;
            };
            FragmentData PlantVS(PlantVertex v)
            {
                UNITY_SETUP_INSTANCE_ID(v);
                FragmentData o;
                o.world=PositionInWind(v);
                o.clipPos=TransformWorldToHClip(o.world);
                o.uv=v.uv;
                float3 local=v.pointOS.xyz;
                half3 normal=TransformObjectToWorldNormal(v.normalOS);
                float3 root=TransformObjectToWorld(float3(0,0,0));
                float patchTone=sin(dot(root.xz,float2(7.61,4.49)));
                half ao=1;
                half3 tint=v.color.rgb*_Tint.rgb;
                if (IsCrown())
                {
                    // Smooth the lighting discontinuity between the two intersecting
                    // sprays, leaving some of the original leaf orientation intact.
                    float3 radial=local-float3(0,9,0);
                    half3 convex=TransformObjectToWorldDir(SafeNormalize(radial));
                    normal=SafeNormalize(normal*.48h+convex*.79h+half3(0,.13,0));
                    ao=.49h+.27h*saturate((local.y-3)*.10)+.24h*saturate(length(radial)*.21);
                    float leafAge=.73*patchTone+.36*sin(dot(o.world,float3(.75,.47,.33)));
                    float clump=sin(dot(o.world,float3(.61,-1.26,.89))+patchTone*3.)*
                                sin(dot(o.world,float3(-1.36,-.51,.47)));
                    ao*=saturate(.77+.16*clump+.23*normal.y);
                    tint*=half3(1.+.10*patchTone,1.+.096*clump,.95+.10*clump);
                    tint*=half3(.98+.07*leafAge,1+.235*leafAge,1+.135*leafAge);
                }
                else if (_Kind<2.5)
                {
                    ao=_SurfaceClass>3.5?.89h:.46h+.54h*saturate(local.y*(_Kind>.5 ? 3.35 : 1.08)+.09);
                    tint*=1+.12*patchTone;
                }
                o.normal=normal;
                o.tangent=half4(TransformObjectToWorldDir(v.tangentOS.xyz,false),v.tangentOS.w);
                o.colorAO=half4(tint,ao);
                return o;
            }
            half4 PlantPS(FragmentData i) : SV_Target
            {
                half4 map=SAMPLE_TEXTURE2D(_MainTex,sampler_MainTex,i.uv);
                if (IsCrown()) clip(map.a-_Cutoff);
                half3 n=SafeNormalize(i.normal);
                float3 delta=_WorldSpaceCameraPos.xyz-i.world;
                float d=length(delta);
                float night=saturate(max(_AutumnNight,_GroveFilm.z));
                half ao=i.colorAO.a;
                half3 alb=map.rgb*i.colorAO.rgb;
                // Probe views have no driver to protect. Keep the true crown
                // outline, but skip camera cutouts, shadow PCF and air marching.
                if(_GroveFilm.y>.5)
                {
                    Light key=GetMainLight();
                    float3 viewRay=-delta/max(d,.001);
                    half3 ambient=GroveBounce(i.world,n,night);
                    half wrap=saturate(.23h+.77h*dot(n,key.direction));
                    half3 tint=alb*ao*(ambient+key.color*wrap*GroveSun(i.world,key.direction,1,d));
                    return half4(lerp(tint,GroveHorizon(viewRay,key.direction,night),GroveHaze(d,i.world.y,night)),1);
                }
                // Fade only foliage between the car and an external camera.
                // ShadowCaster keeps the uncut silhouette and moving road shadows.
                float3 axis=_WorldSpaceCameraPos.xyz-_AutumnSubject.xyz;
                float axis2=dot(axis,axis);
                float t=saturate(dot(axis,delta)/max(.01,axis2));
                float clearance=length(delta-axis*t);
                float noise=frac(52.982*frac(dot(i.clipPos.xy,float2(.06711,.00584))));
                if (_Kind<2.5 && axis2>5)
                {
                    float radius=lerp(1.7,2.45,t);
                    clip(min(clearance-radius,d-1.45)-noise*.75);
                }
                else clip(d-.39-noise*.16);
                half3 v=delta/max(d,.001);
                half rough=.735h, permeability=.56h;
                UNITY_BRANCH if(_GroveStudy.w<.5 && _SurfaceClass>.5 && _SurfaceClass<3.5 && d<44.)
                {
                    half4 micro=SAMPLE_TEXTURE2D(_MicroMap,sampler_MainTex,i.uv);
                    half strength=1-smoothstep(19.,44.,d);
                    // The convex crown normal is independent of each spray's tangent.
                    half3 tx=SafeNormalize(i.tangent.xyz-n*dot(n,i.tangent.xyz));
                    half3 ty=cross(n,tx)*i.tangent.w;
                    float2 slope=clamp(micro.rg*2.-1.,-.92,.92);
                    n=SafeNormalize(n+(tx*slope.x+ty*slope.y)*strength*(IsCrown()?.57h:.95h));
                    rough=lerp(rough,micro.b,strength);
                    permeability=lerp(.56h,micro.a,strength);
                    if(_SurfaceClass<1.5)
                    {
                        float4 bed=SAMPLE_TEXTURE2D_LOD(_GroveHabitat,sampler_GroveHabitat,i.world.xz/320.+.5,.5);
                        ao*=lerp(1.h,.55h+.45h*micro.a,strength);
                        float moss=saturate(bed.r*bed.g*2.1-.51+slope.x*.45)*strength;
                        alb=lerp(alb,alb*half3(.55,1.02,.48),moss);
                    }
                }
                UNITY_BRANCH if(_SurfaceClass>3.5)
                {
                    float u=abs(i.uv.x-.5);
                    float vein=(1-smoothstep(.0025,.022,u))*(1-smoothstep(.9,1.,i.uv.y));
                    float ribs=abs(frac(i.uv.y*6.3-u*3.5)-.5);
                    vein=max(vein,.6*(1-smoothstep(.012,.047,ribs)));
                    vein*=1-smoothstep(3.,9.,d);
                    permeability=.84-.62*vein;
                    alb*=1.+.115*vein;
                    rough=.49;
                }
                Light sun=GetMainLight(TransformWorldToShadowCoord(i.world));
                half3 l=sun.direction;
                half facing=dot(n,l);
                half3 fill=GroveBounce(i.world,n,night)*ao;
                half shadow=GroveSun(i.world,l,sun.shadowAttenuation,d);
                half3 direct=sun.color*shadow;
                half3 color;
                if (_Kind>.5)
                {
                    // A broad waxy lobe and directional transmission: thin
                    // amber tissue brightens most when seen against the sun.
                    half angle=saturate(dot(l,-v)*.5h+.5h);
                    half rim=Pow4(angle);
                    half front=IsCrown() ? facing : (dot(v,n)<0 ? -facing : facing);
                    half wrapped=saturate(.25h+.75h*front);
                    half trans=(.085h+.51h*saturate(-front))*(.63h+1.46h*rim)*(.42h+permeability);
                    half wax=Pow4(Pow4(saturate(abs(dot(n,SafeNormalize(l+v))))));
                    color=alb*(fill+direct*wrapped*ao)+direct*((.007h+.033h*(1.h-rough))*wax);
                    half3 through=alb*half3(1.13h,1.02h,.59h);
                    half openness=shadow;
                    if(IsCrown() && night<.5)
                    {
                        // The canopy map and the model's convex normals separate
                        // sheltered undersides from sunlit tips. An indirect
                        // lobe lets thin tissue scatter light in leaf shadows.
                        half outer=saturate((ao-.50h)*2.h);
                        half thin=saturate(.79h*permeability+.21h*outer);
                        half escape=outer;
                        if(_GroveFilm.x>1.5)
                        {
                            float2 above=i.world.xz+l.xz*max(0.,11.2-i.world.y)/max(.22,l.y);
                            half cover=SAMPLE_TEXTURE2D_LOD(_AutumnCrownMap,sampler_AutumnCrownMap,above/320.+.5,1.35).a;
                            escape=saturate(outer*.64h+(1.h-cover)*.54h);
                        }
                        half scatter=(.044h+.172h*angle+.15h*rim)*(.16h+.84h*escape);
                        openness=lerp(scatter,1.h,openness);
                        through=lerp(through,sqrt(max(alb,0.h))*half3(1.09h,.97h,.48h),.44h+.29h*thin);
                        trans+=(.09h+.24h*thin+.17h*escape)*(.51h+.57h*angle+.36h*rim);
                    }
                    color+=through*sun.color*(openness*trans*ao);
                    if(IsCrown()) color*=.83h+.22h*ao;
                    half peak=max(color.r,max(color.g,color.b));
                    color/=1.h+.28h*max(0.h,peak-1.16h);
                }
                else
                {
                    half diffuse=saturate((facing+.08h)*.93h);
                    half shine=Pow4(Pow4(saturate(dot(n,SafeNormalize(l+v)))));
                    color=alb*(fill+direct*diffuse*ao)+direct*(shine*diffuse*.041h*(1-rough));
                }
                float haze=GroveHaze(d,i.world.y,night);
                float3 air=GroveHorizon(-v,l,night);
                return half4(lerp(color,air,haze)+AutumnAir(i.world,l,night),1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode"="ShadowCaster" }
            ColorMask 0
            ZTest LEqual
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex ShadowVS
            #pragma fragment ShadowPS
            #pragma multi_compile_instancing
            float3 _LightDirection;
            struct PlantShadowVaryings
            {
                float4 clipPos : SV_POSITION;
                float2 uv : TEXCOORD0;
            };
            PlantShadowVaryings ShadowVS(PlantVertex v)
            {
                UNITY_SETUP_INSTANCE_ID(v);
                PlantShadowVaryings o;
                float3 n=TransformObjectToWorldNormal(v.normalOS);
                if (dot(_LightDirection,n)<0) n=-n;
                o.clipPos=TransformWorldToHClip(ApplyShadowBias(PositionInWind(v),n,_LightDirection));
                #if UNITY_REVERSED_Z
                    o.clipPos.z=min(o.clipPos.z,o.clipPos.w*UNITY_NEAR_CLIP_VALUE);
                #else
                    o.clipPos.z=max(o.clipPos.z,o.clipPos.w*UNITY_NEAR_CLIP_VALUE);
                #endif
                o.uv=v.uv;
                return o;
            }
            half4 ShadowPS(PlantShadowVaryings i) : SV_Target
            {
                if (IsCrown()) clip(SAMPLE_TEXTURE2D(_MainTex,sampler_MainTex,i.uv).a-_Cutoff);
                return 0;
            }
            ENDHLSL
        }
    }
    FallBack Off
}
