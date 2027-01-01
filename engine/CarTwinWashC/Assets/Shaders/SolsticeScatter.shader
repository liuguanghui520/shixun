Shader "CarTwin/SolsticeScatter" {
 Properties { [NoScaleOffset]_Mineral("Tangent, roughness and sandstone",2D)="gray"{} }
 SubShader {
    Tags { "Queue"="Geometry" "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" }
    Cull Off
    HLSLINCLUDE
    #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
    struct Vertex {
        float3 p:POSITION;float3 n:NORMAL;float4 tint:COLOR;
        UNITY_VERTEX_INPUT_INSTANCE_ID
    };
    float3 ScatterPoint(float3 pos,float3 center,float type) {
        float hand=frac(dot(center.xz,float2(.36117,.121)));
        float wave=dot(center.xz,float2(.83,.41))-_Time.y*2.21;
        float second=hand*6.28+wave*2.15+_Time.y*.743;
        float drape=.54+.49*sin(wave)+.175*sin(second+pos.y*3.51);
        float weight=max(0.,pos.y-center.y);
        // Wind weights vanish at the buried root. Use the same deformation
        // in the caster pass so even tall tussocks keep contact with shadows.
        float flex=(type>.97 || (type>.75 && type<.85))?.105:.044;
        pos.xz+=float2(.77,.635)*flex*weight*weight*drape*step(.18,type);
        return pos;
    }
    ENDHLSL
    Pass {
        Tags { "LightMode"="UniversalForward" }
        HLSLPROGRAM
        #pragma vertex ScatterVert
        #pragma fragment ScatterFrag
        #pragma target 3.5
        #pragma multi_compile_instancing
        #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
        #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
        #include "HeliosAir.hlsl"
        #include "HeliosShadow.hlsl"
        TEXTURE2D(_Mineral); SAMPLER(sampler_Mineral);
        struct Pixel {
            float4 pos:SV_POSITION;float3 w:TEXCOORD0;float3 n:TEXCOORD1;
            float4 tint:TEXCOORD2;float3 root:TEXCOORD3;
        };
        Pixel ScatterVert(Vertex v) {
            UNITY_SETUP_INSTANCE_ID(v);
            Pixel o;
            float3 center=TransformObjectToWorld(float3(0.,0.,0.));
            float3 p=ScatterPoint(TransformObjectToWorld(v.p),center,v.tint.a);
            o.pos=TransformWorldToHClip(p);o.n=TransformObjectToWorldNormal(v.n);o.w=p;
            float seed=frac(dot(center.xz,float2(.48621,.1372)));
            float grain=frac(seed*13.8);
            o.tint=float4(v.tint.rgb*(.858+grain*.294),v.tint.a);
            o.root=float3(seed,p.y-center.y,v.p.y);
            return o;
        }
        half4 ScatterFrag(Pixel i, FRONT_FACE_TYPE face:FRONT_FACE_SEMANTIC):SV_Target {
            float3 v=GetWorldSpaceNormalizeViewDir(i.w);
            float3 n=SafeNormalize(i.n)*IS_FRONT_VFACE(face,1.,-1.);
            float type=i.tint.a;
            float3 albedo=pow(saturate(i.tint.rgb),2.15);
            float plant=step(.65,type);
            float d=distance(_WorldSpaceCameraPos,i.w);
            float r=.788;
            float nearCover=1.-smoothstep(21.,46.,d);
            float baseHeight=max(0.,i.root.z);
            float footing=(1.-smoothstep(.0,.122,baseHeight))*nearCover;
            float burial=0.;
            float3 a=abs(n);float3 weights=(a*a)*(a*a);
            weights/=max(.0001,weights.x+weights.y+weights.z);
            float3 coord=i.w*1.338+i.root.x*float3(6.,4.,3.);
            float3 dx=ddx(coord),dy=ddy(coord);
            // The rock map is projected in three planes. Tangent perturbations
            // are lifted to world space before blending across a bedding joint.
            UNITY_BRANCH if(type<.08 && d<47.) {
                float4 east=SAMPLE_TEXTURE2D_GRAD(_Mineral,sampler_Mineral,coord.zy,dx.zy,dy.zy);
                float4 north=SAMPLE_TEXTURE2D_GRAD(_Mineral,sampler_Mineral,coord.xy,dx.xy,dy.xy);
                float4 up=SAMPLE_TEXTURE2D_GRAD(_Mineral,sampler_Mineral,coord.xz,dx.xz,dy.xz);
                float2 pack=(east.zw*weights.x+up.zw*weights.y+north.zw*weights.z);
                float3 micro=weights.x*float3(0.,east.yx*2.-1.)+
                             weights.y*float3(up.x*2.-1.,0.,up.y*2.-1.)+
                             weights.z*float3(north.xy*2.-1.,0.);
                float blend=1.-smoothstep(27.,47.,d);
                n=SafeNormalize(n+micro*blend);
                // Patina survives on the leeward flank. Only the lower
                // bevels collect dust, with a broken line at the sand contact.
                float shelter=saturate(.5-dot(n.xz,float2(.372,.328)));
                float fracture=(pack.y-.412)*.34+(pack.x-.784)*.093;
                float band=baseHeight+.054*(i.root.x-.5)+fracture;
                burial=(1.-smoothstep(.012,.163,band))*(.25+.61*shelter)*nearCover;
                float crest=smoothstep(.29,.82,n.y)*nearCover;
                albedo*=max(.28,1.+(pack.y-.412)*2.67*blend);
                albedo=lerp(albedo,float3(.224,.168,.112)*(1.+2.36*fracture),.47*burial);
                albedo*=1.+float3(-.078,-.034,.021)*crest;
                r=lerp(r,pack.x,blend);
            }
            Light sun=GetMainLight(TransformWorldToShadowCoord(i.w));
            float visibility=HeliosVisibility(i.w,n,sun.shadowAttenuation,d);
            float3 l=sun.direction,h=SafeNormalize(l+v);
            float ndl=dot(n,l);
            float3 fill=HeliosDiffuse(n)*(.65+.16*plant);
            float bounce=lerp(.68,1.,smoothstep(-.046,.18,i.root.y));
            // Buried roots and the feet of stones lose the wide sky first.
            // Fade by local height as well as metres to preserve tiny chips.
            float toe=footing*(1.-smoothstep(.002,.049,max(0.,i.root.y)));
            float desiccate=nearCover*plant*smoothstep(.31,.83,baseHeight);
            albedo*=1.+float3(.077,.043,.013)*desiccate;
            float3 diffuse=albedo*fill*bounce*(1.-.42*toe);
            float cosine=saturate(ndl+.14*plant);
            float scatter=plant*saturate(-ndl)*(.34+.66*pow(saturate(dot(-l,v)),5.));
            float nh=saturate(dot(n,h)),nv=saturate(dot(n,v));
            float a2=r*r*r*r;
            float t=1.+nh*nh*(a2-1.);
            float spec=.07958*a2/(max(.015,t*t)*(.28+.72*nv));
            float fres=.034+.22*pow(1.-saturate(dot(h,v)),5.);
            diffuse+=(albedo*(cosine*.95+float3(1.,.82,.4)*scatter*.69)+
                     spec*fres*cosine)*visibility*sun.color;
            diffuse*=1.-(.21-.097*plant)*toe;
            return half4(HeliosHaze(diffuse,i.w),1.);
        }
        ENDHLSL
    }
    Pass {
        Name "ShadowCaster"
        Tags { "LightMode"="ShadowCaster" }
        ZWrite On ZTest LEqual ColorMask 0
        HLSLPROGRAM
        #pragma target 3.5
        #pragma vertex ScatterShadow
        #pragma fragment ScatterShadowFrag
        #pragma multi_compile_instancing
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
        float3 _LightDirection;
        float4 ScatterShadow(Vertex v) : SV_POSITION {
            UNITY_SETUP_INSTANCE_ID(v);
            float3 center=TransformObjectToWorld(float3(0.,0.,0.));
            float3 p=ScatterPoint(TransformObjectToWorld(v.p),center,v.tint.a);
            float3 n=TransformObjectToWorldNormal(v.n);
            float4 h=TransformWorldToHClip(ApplyShadowBias(p,n,_LightDirection));
            #if UNITY_REVERSED_Z
                h.z=min(h.z,h.w*UNITY_NEAR_CLIP_VALUE);
            #else
                h.z=max(h.z,h.w*UNITY_NEAR_CLIP_VALUE);
            #endif
            return h;
        }
        half4 ScatterShadowFrag():SV_Target{return 0.;}
        ENDHLSL
    }
 }
 Fallback Off
}
