Shader "CarTwin/SolsticeBeam" {
Properties {
    _Power("Suspended dust",Range(0,3))=1
    [HideInInspector] _Partition("Quadrature weight",Float)=1
}
SubShader {
 Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Transparent" "Queue"="Transparent-70" }
 Pass {
  // Closed conservative volumes: precisely one exit surface even for an
  // axial camera, or when the camera near plane intersects the emitter.
  ZWrite Off ZTest Always Cull Front Blend One One ColorMask RGB
  HLSLPROGRAM
  #pragma target 3.5
  #pragma vertex BeamVert
  #pragma fragment BeamFrag
  #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
  #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
  #include "HeliosAir.hlsl"
  float _Power, _Partition, _HeliosMirrorPass;
  struct Bundle {
      float3 world:POSITION;
      float4 path:TEXCOORD0;
      float4 shape:TEXCOORD1;
      float3 tip:TEXCOORD2;
  };
  struct Interpolated {
      float4 p:SV_POSITION;
      float3 ray:TEXCOORD0;
      float4 dir:TEXCOORD1;
      float4 perp:TEXCOORD2;
      float4 density:TEXCOORD3;
  };

  Interpolated BeamVert(Bundle i) {
      Interpolated o=(Interpolated)0;
      if(_HeliosCapture>.5 || _HeliosMirrorPass>.5 || _HeliosSun.w<.5 ||
         _HeliosActive<.5 || _Power<.001) {o.p.w=1.;return o;}
      float3 C=i.tip-_WorldSpaceCameraPos;
      float3 D=i.path.xyz;
      float dist=length(C);
      o.p=TransformWorldToHClip(i.world);
      o.ray=i.world-_WorldSpaceCameraPos;
      o.dir=i.path;
      float axis=dot(C,D);
      o.perp=float4(C-axis*D,axis);
      // Collection cosine of the actual reflected solar ray. No random
      // per-pixel sampling or changes of source position while orbiting.
      float collection=sqrt(saturate(.5-.5*dot(_HeliosSun.xyz,D)));
      float air=lerp(.73,1.,smoothstep(.08,.5,_HeliosSun.y));
      float gain=i.shape.z*collection*air*exp2(-.00074*dist)*_Power;
      gain*=lerp(.59,1.06,smoothstep(48.,261.,dist));
      // A forward-lit cloud needs a narrower coherent term against the
      // bright western sky. Use world angles and optical distance only.
      float source=dot(C,_HeliosSun.xyz)/max(.01,dist);
      float west=HeliosGold()*smoothstep(.26,.88,source);
      gain*=1.+west*.41*(1.-smoothstep(246.,635.,dist));
      o.density=float4(i.shape.xy,gain,i.shape.w);
      return o;
  }

  // Evaluate each Gaussian with its OWN depth interval in standard deviations.
  // A narrow coherent beam cannot inherit the broad halo behind a foreground edge.
  float2 NormalCDF(float2 x) {
      float2 a=min(abs(x)*.70710678,6.);
      float2 k=1.+a*(.278393+a*(.230389+a*(.000972+a*.078108)));
      float2 tail=.5/(k*k*k*k);
      return lerp(tail,1.-tail,step(0.,x));
  }
  float PhaseHG(float mu,float g) {
      float k=max(.065,1.+g*g-2.*g*mu);
      return (1.-g*g)*rsqrt(k)/k;
  }
  half4 BeamFrag(Interpolated i):SV_Target {
      float3 ray=normalize(i.ray),D=i.dir.xyz;
      float mu=dot(ray,D),cd=i.perp.w;
      float3 axisRay=ray-mu*D;
      float q=max(1.e-12,dot(axisRay,axisRay));
      // Orthogonal projection avoids catastrophic cancellation of 1-mu^2.
      float t=dot(axisRay,i.perp.xyz)/q;
      float along=mu*t-cd;
      float ds=clamp(along,0.,i.dir.w);
      float envelope=i.density.x+ds*i.density.y;
      float3 perpendicular=axisRay*t-i.perp.xyz;
      float d2=dot(perpendicular,perpendicular);
      if(d2>11.7*envelope*envelope)discard;

      float forward=max(.0001,dot(ray,-UNITY_MATRIX_V[2].xyz));
      float raw=SampleSceneDepth(GetNormalizedScreenSpaceUV(i.p));
      float hi=min(_ProjectionParams.z,LinearEyeDepth(raw,_ZBufferParams))/forward;
      float lo=_ProjectionParams.y/forward;
      // Intersection of the camera ray with both end planes in world metres.
      if(abs(mu)>1.e-6) {
          float2 clipT=(float2(0.,i.dir.w)+cd)/mu;
          lo=max(lo,min(clipT.x,clipT.y));
          hi=min(hi,max(clipT.x,clipT.y));
      } else if(cd>0. || -cd>i.dir.w)discard;
      if(hi<=lo)discard;
      float inv=rsqrt(q);
      float hit=clamp(t,lo,hi);
      // Bound the evaluation of density on a nearly parallel chord; the
      // CDF itself still uses the exact clipped ends, not this shading point.
      float grazing=1.-smoothstep(.00012,.008,q);
      hit=lerp(hit,.5*(lo+hi),grazing);
      ds=clamp(mu*hit-cd,0.,i.dir.w);
      float radius=i.density.x+ds*i.density.y;
      // Coherent energy depends on each real cell's sub-aperture. Most
      // cells overlap in the broad lobe. Only some are markedly collimated.
      float detail=smoothstep(5.,35.,ds)*(1.-smoothstep(137.,291.,ds));
      float coherence=i.density.w;
      float fine=.49-.229*coherence+.101*smoothstep(20.,128.,ds);
      float2 radii=radius*float2(1.+.16*detail,fine+.044*detail);
      float pixel=2.*max(hit,1.)/max(1.,_ScaledScreenParams.y*abs(UNITY_MATRIX_P._m11));
      float2 width=sqrt(radii*radii+pixel*pixel*.0833333);
      float2 span=inv*width;
      float2 segment=saturate(NormalCDF((hi-t)/span)-NormalCDF((lo-t)/span));
      // Limiting form for short visible chords, including mu = +/-1.
      // At exact alignment subtracting nearly equal CDFs loses precision.
      float2 k=exp2(-.72134752*d2/(width*width))*segment*inv/width;
      float2 chord=(hi-lo)/span;
      if(chord.x<.09) {
          float3 radial=axisRay*(.5*(hi+lo))-i.perp.xyz;
          float2 small=.39894228*(hi-lo)*exp2(-.72134752*dot(radial,radial)/(width*width))/(width*width);
          k=lerp(small,k,smoothstep(.025,.09,chord));
      }
      float cut=1.-smoothstep(8.4,11.7,d2/(radius*radius));
      float narrow=.131+.184*detail*coherence;
      float bundle=dot(k,float2(.789-narrow,narrow))*cut;
      if(bundle<.000008)discard;

      float s=ds/i.dir.w;
      float tail=1.-smoothstep(.41,1.,s);
      float fall=exp2(-.0085*ds)*rcp(1.+.0046*ds);
      // Reduced forward scattering at the panel keeps the actual absorbing
      // surface, rails and header visible. No screen-space silhouettes.
      float openAir=lerp(.174,1.,smoothstep(.46,22.,ds));
      float phase=.50+.405*PhaseHG(mu,.493)+.095*PhaseHG(mu,-.21);
      float3 p=_WorldSpaceCameraPos+hit*ray;
      float slow=dot(p,float3(.049,.117,.067))-_Time.y*.26;
      float drift=dot(p,float3(.137,-.055,-.096))+_Time.y*.148;
      // World-space strata advect slowly through several neighbouring
      // chords. A shared low-frequency air mass lets some groups merge.
      // There is no view angle, screen coordinate or frame noise here.
      float bank=sin(dot(p,float3(.041,.091,-.058))+.97*sin(.47*drift)-.094*_Time.y);
      float dust=1.+.168*sin(slow+1.27*sin(drift))+.059*cos(drift*2.16-slow)+
                 detail*(.243*bank+.087*sin(.53*slow-.61*drift));
      float density=bundle*i.density.z*phase*tail*fall*openAir*dust;
      float light=(1.-exp2(-.115*max(0.,density)))*_Partition;
      float3 tint=lerp(float3(1.,.848,.63),float3(1.,.625,.268),HeliosGold());
      tint=lerp(tint,float3(1.,.925,.787),exp2(-.074*ds)*.72);
      return half4(tint*light,0.);
  }
  ENDHLSL
 }
}
}
