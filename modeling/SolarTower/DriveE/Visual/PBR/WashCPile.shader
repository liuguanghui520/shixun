Shader "CarTwin/WashCPile" {
 Properties {
    [MainColor] _BaseColor("Fibre tint",Color)=(.09,.36,.72,1)
    _Smoothness("Smoothness",Range(0,1))=.41
 }
 SubShader {
    Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" "Queue"="Geometry" }
    Cull Off
    HLSLINCLUDE
    #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
    CBUFFER_START(UnityPerMaterial)
        float4 _BaseColor;
        float _Smoothness;
    CBUFFER_END
    #include "DriveDBay.hlsl"
    float _WashCWater;
    float4 _DriveENip;
    float3 _LightDirection;
    struct WCFiber { float4 clip:SV_POSITION; float3 w:TEXCOORD0; half3 n:TEXCOORD1; float4 strand:TEXCOORD2; };
    WCFiber WCFold(float3 pos,float3 norm)
    {
        WCFiber o;
        const float3 planeN=float3(0.,.68,-.73321206);
        const float3 upPlate=float3(0.,.73321206,.68);
        float3 w=TransformObjectToWorld(pos), n=TransformObjectToWorldNormal(norm);
        float d=dot(w-DDWashFace,planeN);
        // The .500 m envelope is compressed by the measured insertion,
        // never by a shot timer. Only the tips inside the real glass span
        // can bend. Keep the same positions in all four passes.
        float2 face=float2(w.x-DDWashFace.x,dot(w-DDWashFace,upPlate));
        float2 margins=float2(3.,2.5)-abs(face);
        float panel=smoothstep(-.022,.002,min(margins.x,margins.y));
        float press=saturate(_DriveENip.z*250.);
        float fold=panel*(1.-smoothstep(-_DriveENip.z,.0075,d))*press;
        float trail=fold*(.0025+.0105*fold)*_DriveENip.w;
        w+=planeN*(panel*max(0.,.00067-d)+.00025*fold)-upPlate*trail;
        o.w=w;
        o.n=SafeNormalize(n-.46*fold*planeN+upPlate*(fold*.22*_DriveENip.w));
        o.strand=float4(pos,fold);
        o.clip=TransformWorldToHClip(w);
        return o;
    }
    WCFiber WCPileVertex(float3 p:POSITION,float3 normal:NORMAL){return WCFold(p,normal);}
    WCFiber WCPileCaster(float3 p:POSITION,float3 normal:NORMAL)
    {
        WCFiber o=WCFold(p,normal);
        float4 clipPos=TransformWorldToHClip(ApplyShadowBias(o.w,o.n,_LightDirection));
        #if UNITY_REVERSED_Z
            clipPos.z=min(clipPos.z,UNITY_NEAR_CLIP_VALUE*clipPos.w);
        #else
            clipPos.z=max(clipPos.z,UNITY_NEAR_CLIP_VALUE*clipPos.w);
        #endif
        o.clip=clipPos;
        return o;
    }
    half4 WCPileSolid(WCFiber i):SV_Target { return half4(0,0,0,0); }
    half4 WCPileNormal(WCFiber i):SV_Target { return half4(SafeNormalize(i.n),0); }
    ENDHLSL

    Pass {
        Name "ForwardLit"
        Tags { "LightMode"="UniversalForward" }
        HLSLPROGRAM
        #pragma target 3.5
        #pragma vertex WCPileVertex
        #pragma fragment WCPileLit
        #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
        #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
        half4 WCPileLit(WCFiber i, FRONT_FACE_TYPE face:FRONT_FACE_SEMANTIC):SV_Target
        {
            InputData data=(InputData)0;
            data.positionWS=i.w;
            data.normalWS=SafeNormalize(i.n*IS_FRONT_VFACE(face,1.,-1.));
            data.viewDirectionWS=GetWorldSpaceNormalizeViewDir(i.w);
            // Rounded tuft normals and axial grain are reconstructed in the
            // original spinning mesh frame, not a scrolling screen texture.
            float3 p=i.strand.xyz;
            float fold=i.strand.w;
            float radius=length(p.xy);
            float tip=smoothstep(.45,.49,radius);
            float3 radial=TransformObjectToWorldDir(float3(p.xy,0.));
            float3 axis=TransformObjectToWorldDir(float3(0.,0.,1.));
            float across=p.z+.0015*sin(p.z*13.+p.x*8.)+.004*fold;
            float f=abs(ddx(across))+abs(ddy(across));
            float grain=.54*sin(577.*across+.81*sin(43.*across))*(1.-smoothstep(.002,.006,f));
            grain+=.38*sin(1190.*across+1.4*p.y)*(1.-smoothstep(.00075,.0033,f));
            grain+=.25*sin(2155.*across+1.8*p.x)*(1.-smoothstep(.00036,.0015,f));
            float band=sin(87.*across+1.9*p.x)*sin(197.*across+1.4*p.y);
            float3 n=lerp(data.normalWS,radial,tip*(.62-.34*fold));
            data.normalWS=SafeNormalize(n+axis*tip*(grain*.28+.055*band));
            data.shadowCoord=TransformWorldToShadowCoord(i.w);
            data.bakedGI=SampleSH(data.normalWS);
            data.normalizedScreenSpaceUV=GetNormalizedScreenSpaceUV(i.clip);
            data.shadowMask=1.;
            SurfaceData surface=(SurfaceData)0;
            float3 fibre=lerp(_BaseColor.rgb,float3(.012,.127,.504),.58*tip);
            float clump=saturate(.52+.28*band+.24*grain);
            float water=_WashCWater*(.45+.55*tip)*(.68+.32*clump);
            surface.albedo=fibre*(1.+tip*(grain*.23+.074*band)-.18*water-.105*fold);
            surface.normalTS=half3(0,0,1);
            surface.smoothness=saturate(_Smoothness+.22*water+.046*grain*tip+.06*fold);
            surface.occlusion=1.-.21*fold;surface.alpha=1.;
            return UniversalFragmentPBR(data,surface);
        }
        ENDHLSL
    }
    Pass {
        Name "ShadowCaster"
        Tags { "LightMode"="ShadowCaster" }
        ColorMask 0 ZWrite On
        HLSLPROGRAM
        #pragma target 3.5
        #pragma vertex WCPileCaster
        #pragma fragment WCPileSolid
        ENDHLSL
    }
    Pass {
        Name "DepthOnly"
        Tags { "LightMode"="DepthOnly" }
        ColorMask R ZWrite On
        HLSLPROGRAM
        #pragma target 3.5
        #pragma vertex WCPileVertex
        #pragma fragment WCPileSolid
        ENDHLSL
    }
    Pass {
        Name "DepthNormals"
        Tags { "LightMode"="DepthNormals" }
        ZWrite On
        HLSLPROGRAM
        #pragma target 3.5
        #pragma vertex WCPileVertex
        #pragma fragment WCPileNormal
        ENDHLSL
    }
 }
}
