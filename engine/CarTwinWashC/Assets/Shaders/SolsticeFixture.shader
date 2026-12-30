Shader "CarTwin/SolsticeFixture"
{
 Properties {
   [HideInInspector] _ZW ("Write depth",Float)=1
   [HideInInspector] _Aura ("Emitter",Float)=0
 }
 SubShader {
  Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" "Queue"="Geometry" }
  Pass {
   Tags { "LightMode"="UniversalForward" }
   ZWrite [_ZW] ZTest LEqual Cull Off
   Blend One OneMinusSrcAlpha
   HLSLPROGRAM
   #pragma vertex F34Vert
   #pragma fragment F34Frag
   #pragma target 3.5
   #pragma multi_compile_instancing
   #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
   #pragma multi_compile_fragment _ _SHADOWS_SOFT
   #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
   #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Color.hlsl"
   #include "HeliosAir.hlsl"
   #include "SolsticeLights.hlsl"
   #include "HeliosShadow.hlsl"
   #include "SolsticeGI.hlsl"
   #include "HeliosEnv.hlsl"
   CBUFFER_START(UnityPerMaterial)
   float _Aura,_ZW;
   CBUFFER_END
   struct F34A {
     float3 p:POSITION;float3 n:NORMAL;float4 c:COLOR;float2 uv:TEXCOORD0;float4 m:TEXCOORD1;
     UNITY_VERTEX_INPUT_INSTANCE_ID
   };
   struct F34V {float4 pos:SV_POSITION;float3 w:TEXCOORD0;float3 n:TEXCOORD1;
      float3 c:TEXCOORD2;float4 m:TEXCOORD3;float2 uv:TEXCOORD4;};
   F34V F34Vert(F34A a){
      UNITY_SETUP_INSTANCE_ID(a);
      F34V o;
      o.w=TransformObjectToWorld(a.p);
      o.n=TransformObjectToWorldNormal(a.n);
      o.c=SRGBToLinear(a.c.rgb);
      o.m=a.m;
      o.uv=a.uv;
      o.pos=TransformWorldToHClip(o.w);
      if(_Aura>.5){
         float3 delta=_WorldSpaceCameraPos-o.w;
         float d=max(.01,length(delta));
         o.pos=TransformWorldToHClip(o.w+delta*(min(.24,d*.07)/d));
         float h=_ScaledScreenParams.y;
         float px=UNITY_MATRIX_P._m11*.5*h*o.m.w/max(.05,o.pos.w);
         float width=clamp(px,6.,78.);
         o.pos.xy+=a.uv*width*2.*o.pos.w/_ScaledScreenParams.xy;
         o.c*=lerp(.46,1.,saturate(px*.5))*smoothstep(.4,3.,d);
      }
      return o;
   }
   // Small hardware uses the guard-banded grain tile of the existing site
   // atlas. No new API, texture allocation or roughness lookup at distance.
   void FixtureSurface(F34V i,float dist,inout float3 n,inout float3 c,inout float r)
   {
      float kind=round(i.m.w*255.);
      float amount=1.-smoothstep(23.,68.,dist);
      UNITY_BRANCH if(i.m.z>.001 || kind<.5 || amount<.0001 || _CinemaPlantReady<.5 || _SolsticeLamp.z<.5)return;
      float px=dist/max(1.,.5*abs(UNITY_MATRIX_P._m11)*_ScaledScreenParams.y);
      float3 seed=abs(n.y)>.81?float3(0.,0.,1.):float3(0.,1.,0.);
      float3 axis=SafeNormalize(cross(n,seed));
      float3 across=cross(n,axis);
      float2 coord=float2(dot(i.w,axis),dot(i.w,across));
      // Curved parts use rigid planar projections, not the rotating frame's
      // coordinates. This keeps the wear fixed to the jacket during orbit.
      if(abs(n.x)>.79)coord=i.w.zy;
      else if(abs(n.z)>.61)coord=i.w.xy;
      else if(abs(n.y)>.60)coord=i.w.xz;
      else coord=i.w.xy+.394*i.w.zy;
      float2 repeat=kind==1.?float2(.914,4.45):kind==4.?float2(.94,.94):float2(1.214,1.133);
      float2 uv=(float2(768.,1376.)+128.*frac(coord*repeat))/1536.;
      float mip=clamp(log2(max(1.,px*128.*max(repeat.x,repeat.y))),0.,4.);
      float4 grain=SAMPLE_TEXTURE2D_LOD(_CinemaPlantCoverage,sampler_CinemaPlantCoverage,uv,mip)-.5;
      float chips=kind==4.?1.0:kind==2.?.33:kind==3.?.38:.54;
      float strength=chips*amount;
      c*=1.+strength*(.46*grain.z+.33*grain.w);
      r=clamp(r+strength*(.153*grain.w-.105*grain.z),.168,.95);
      n=SafeNormalize(n+(axis*grain.x+across*grain.y)*(.33*strength));
      if(kind==5. && abs(n.y)>.64){
          float grid=SLStroke(SLPeriod(coord.x,.041),.007,px)+SLStroke(SLPeriod(coord.y,.159),.013,px);
          c*=1.-.51*amount*(1.-saturate(grid));
      }
      // Light streaking at the end of each jacket run, free of text or decals.
      if(kind==2. && abs(i.w.x-1.6)<1.05 && i.w.z>12. && i.w.z<50. && i.w.y>6.98){
          float joint=SLPeriod(i.w.z-12.92,1.261);
          float strap=SLStroke(joint,.026,px);
          float runoff=exp2(-joint*joint*71.)*saturate(1.-n.y);
          c*=1.-amount*(.11*strap+.135*runoff);
          r+=.038*amount*runoff;
      }
   }
   float4 F34Frag(F34V i):SV_Target {
      float glow=_SolsticeLamp.x;
      if(_Aura>.5){
         float d=dot(i.uv,i.uv);
         return float4(glow*i.c*i.m.z*(3.25*exp2(-71.*d)+.29*exp2(-9.*d))*saturate(1.-d),0.);
      }
      float3 n=SafeNormalize(i.n),v=GetWorldSpaceNormalizeViewDir(i.w);
      float dist=distance(_WorldSpaceCameraPos,i.w);
      float r=max(.12,i.m.y);
      float3 pigment=i.c;
      FixtureSurface(i,dist,n,pigment,r);
      Light key=GetMainLight(TransformWorldToShadowCoord(i.w));
      float3 h=SafeNormalize(v+key.direction);
      float ndh=saturate(dot(n,h)),nv=saturate(dot(n,v)),nl=saturate(dot(n,key.direction));
      float a=r*r; a*=a;
      a+=smoothstep(16.,88.,dist)*max(0.,.037-a);
      float g=(1.+r)*(1.+r)*.125;
      float b=1.-ndh*ndh*(1.-a);
      float gloss=a*.07957747/max(.00045,b*b*lerp(nl,1.,g)*lerp(nv,1.,g));
      float3 f=lerp(lerp(.04,pigment,i.m.x),1.,pow(1.-saturate(dot(h,v)),5.));
      float coverage=HeliosVisibility(i.w,n,key.shadowAttenuation,dist);
      float specOcc;
      float3 ambient=SolsticeBounce(i.w,n,v,r,specOcc);
      float3 al=pigment*(1.-i.m.x);
      float3 reflected=HeliosEnv(i.w,reflect(-v,n),r)*_HeliosFrame.w;
      float3 lit=ambient*al+reflected*f*specOcc*(1.-.46*r)+(al*.46+gloss*f)*key.color*(nl*coverage);
      lit+=SolsticeTaskLight(i.w,n,v,pigment,r);
      return float4(HeliosHaze(lit+glow*i.c*i.m.z*2.65,i.w),1.);
   }
   ENDHLSL
  }
  UsePass "Universal Render Pipeline/Lit/ShadowCaster"
  UsePass "Universal Render Pipeline/Lit/DepthOnly"
 }
}

