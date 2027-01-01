Shader "CarTwin/SaltHalo" {
SubShader {
 Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Transparent" "Queue"="Transparent+90" }
 Pass {
  // Keep hardware rejection of foreground objects. At a steep viewing angle
  // only the near rim of the absorber can project ahead of the 11 m proxy.
  ZWrite Off ZTest LEqual Cull Off Blend One One ColorMask RGB
  HLSLPROGRAM
  #pragma target 3.5
  #pragma vertex Vert
  #pragma fragment Frag
  #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
  #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/DeclareDepthTexture.hlsl"
  #include "HeliosAir.hlsl"
  #include "HeliosFlux.hlsl"
  float _HeliosMirrorPass;

  struct HaloPixel {
      float4 pos : SV_POSITION;
      float2 delta : TEXCOORD0;
      float4 light : TEXCOORD1;
      float2 selfDepth : TEXCOORD2;
  };

  // Probe three positions across the apparent hot strip in the *main*
  // opaque depth. Do not leave a disconnected halo beside a nearer obstacle.
  float HaloVisibility(float2 uv,float minDepth){
      float2 pixel=uv*_ScaledScreenParams.xy;
      float depth=LoadSceneDepth(uint2(clamp(pixel,0.,_ScaledScreenParams.xy-1.)));
      float visible=smoothstep(minDepth-1.6,minDepth+.25,LinearEyeDepth(depth,_ZBufferParams));
      float2 edge=min(uv,1.-uv);
      return visible*smoothstep(.0,.017,min(edge.x,edge.y));
  }
  HaloPixel Vert(float3 p : POSITION) {
      HaloPixel o;
      o.pos = float4(0.,0.,0.,1.);
      o.delta = 0.;
      o.light = 0.;
      o.selfDepth=0.;
      if (_HeliosReference>.5) {
          o.pos=TransformObjectToHClip(p*72.);
          o.delta=p.xy;return o;
      }
      float3 aim = float3(0.,232.,0.);
      float3 viewToEye = _WorldSpaceCameraPos - aim;
      float d = max(.01,length(viewToEye));
      float3 toEye = viewToEye/d;
      float4 centre = TransformWorldToHClip(aim);
      // No isolated ghost in a probe, behind the camera, or above the cap.
      if (centre.w <= 0. || abs(toEye.y) >= .95 || d <= 15. ||
          _HeliosCapture > .5 || _HeliosMirrorPass > .5 ||
          _HeliosSun.w <= 0. || _HeliosActive < .5) return o;
      float2 edge = abs(centre.xy/centre.w);
      float visible = (1.-smoothstep(.91,1.007,max(edge.x,edge.y)))
                    * (1.-smoothstep(.60,.95,abs(toEye.y)));
      float4 field = HeliosFluxSample(HeliosFluxBearing(toEye.xz),232.);
      float arc = field.a*1.55;
      // Radius in viewport heights. Bound the far footprint to the original
      // 160 m batch bounds and the near footprint to a small piece of screen.
      float scaleY = .5*abs(UNITY_MATRIX_P._m11)/centre.w;
      float core = 9.*scaleY;
      float extent = min(min(.39,76.*scaleY),.020+core*3.34);
      float distant = smoothstep(.0012,.006,core);
      float small = 1.-smoothstep(.025,.202,core);
      float4 hot=TransformWorldToHClip(float3(0.,229.25,0.));
      float2 hotUV=ComputeScreenPos(hot).xy/max(.001,hot.w);
      float2 wing=float2(.62*core*_ScaledScreenParams.y/_ScaledScreenParams.x,0.);
      float visibleHot=.42*HaloVisibility(hotUV,hot.w-10.8)
                      +.29*HaloVisibility(hotUV-wing,hot.w-10.8)
                      +.29*HaloVisibility(hotUV+wing,hot.w-10.8);
      float level = visible * distant * smoothstep(16.,48.,d)*visibleHot
                  * (.023+.977*small) * min(1.25,arc)
                  * lerp(.76,1.,saturate(_HeliosFrame.y*.5));
      if (level < .0008) return o;
      float forward = saturate(-dot(_HeliosSun.xyz,toEye));
      float dust = (1.-smoothstep(.27,.68,_HeliosSun.y))*(.37+.63*forward*forward);
      float4 anchor = TransformObjectToHClip(float3(0.,0.,0.));
      float nearWeight=smoothstep(.012,.045,core)*(1.-unity_OrthoParams.w);
      if(nearWeight>.0001) {
          // Support of the actual R9, half-height 9 receiver on the view
          // depth axis. At most 12.91 m forward of its centre. Keep the
          // original XY aperture, phase, source radiance and three taps.
          float3 axis=UNITY_MATRIX_V[2].xyz;
          float front=centre.w-9.*(length(axis.xz)+abs(axis.y))-.18;
          front=max(_ProjectionParams.y+.01,min(front,anchor.w-.18));
          float4 edgeDepth=mul(UNITY_MATRIX_P,float4(0.,0.,-front,1.));
          anchor.z=edgeDepth.z*(anchor.w/max(.001,edgeDepth.w));
          o.selfDepth=float2(anchor.w,nearWeight);
      }
      float2 aspect = float2(_ScaledScreenParams.y/max(1.,_ScaledScreenParams.x),1.);
      anchor.xy=hot.xy*(anchor.w/max(.001,hot.w))+p.xy*(2.*extent*anchor.w)*aspect;
      o.pos = anchor;
      o.delta = p.xy;
      o.light = float4(level,core/max(.00001,extent),dust,toEye.y);
      return o;
  }

  half4 Frag(HaloPixel i) : SV_Target {
      if(_HeliosReference>.5) {
          float2 a=abs(i.delta);float len=length(a);
          float soft=(.205*exp2(-10.*len)+.13*exp2(-60.*len*len))*(1.-smoothstep(.6,1.,len));
          float band=.065*exp2(-105.*a.y-4.*a.x)*(1.-smoothstep(.60,.94,a.x));
          float fade=smoothstep(18.,175.,distance(_WorldSpaceCameraPos,float3(0.,232.,0.)));
          return half4(float3(1.,.73,.40)*(soft+band)*lerp(.25,1.,fade),0.);
      }
      float2 d = i.delta;
      float visible=1.;
      UNITY_BRANCH if(i.selfDepth.y>.0001)
      {
          float2 uv=GetNormalizedScreenSpaceUV(i.pos.xy);
          float raw=SampleSceneDepth(uv);
          float depth=LinearEyeDepth(raw,_ZBufferParams);
          float deltaZ=depth-i.selfDepth.x;
          // Occluders in the narrow extension still win, unless the first
          // scene hit is on the sunward-visible outer receiver surface itself.
          UNITY_BRANCH if(deltaZ<.17)
          {
              #if !UNITY_REVERSED_Z
                  raw=lerp(UNITY_NEAR_CLIP_VALUE,1.,raw);
              #endif
              float3 w=ComputeWorldSpacePosition(uv,raw,UNITY_MATRIX_I_VP);
              float radius=length(w.xz);
              float shell=1.-smoothstep(.069,.111,abs(radius-8.943));
              float aperture=smoothstep(.003,.21,9.-abs(w.y-232.));
              float frontFace=smoothstep(.0,.12,dot(w.xz,_WorldSpaceCameraPos.xz-w.xz)/
                  max(.001,radius*length(_WorldSpaceCameraPos.xz-w.xz)));
              float opaque=smoothstep(.0,.17,deltaZ);
              visible=lerp(step(0.,deltaZ),max(opaque,shell*aperture*frontFace),i.selfDepth.y);
          }
      }
      float source = i.light.y;
      // Optical centre is already projected at the actual flux band.
      float r2 = dot(d,d);
      float fade = 1.-smoothstep(.48,.96,dot(i.delta,i.delta));
      float width = max(.145,source*1.38);
      float core = exp2(-1.25*(d.x*d.x+1.20*d.y*d.y)/(width*width));
      float skirt = exp2(-6.6*r2);
      // Short aureole in low-angle airborne dust. No radial shafts, star
      // pattern or lens streak carried across the frame.
      float aureole = i.light.z*exp2(-4.9*d.x*d.x-34.*d.y*d.y);
      float3 warm = lerp(float3(1.,.773,.464),float3(1.,.644,.313),HeliosGold());
      float3 glow = float3(1.,.892,.674)*(.315*core)
                  + warm*(.197*skirt+.103*aureole);
      return half4(glow*(fade*i.light.x*visible),0.);
  }
  ENDHLSL
 }
}
}
