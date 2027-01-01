Shader "CarTwin/WashCSpray" {
 SubShader {
    Tags { "Queue"="Transparent-21" "RenderPipeline"="UniversalPipeline" "RenderType"="Transparent" }
    Pass {
        Tags { "LightMode"="UniversalForward" }
        Cull Off ZWrite Off ZTest LEqual Blend SrcAlpha OneMinusSrcAlpha
        HLSLPROGRAM
        #pragma target 3.5
        #pragma vertex WCJetVertex
        #pragma fragment WCJetFragment
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        #include "HeliosAir.hlsl"
        #include "DriveDBay.hlsl"
        float _WashCClock,_WashCPressure;
        float4 _DriveENip;
        struct WCJet { float4 clip:SV_POSITION; float4 seed:TEXCOORD0; half4 tint:TEXCOORD1; };
        float WCRand(float seed) {return frac(sin(seed*1.486+71.3)*9451.247);}
        WCJet WCJetVertex(float3 p:POSITION)
        {
            int key=(int)round(p.z);
            int band=key/39, index=key-band*39;
            int row=index/13;
            float signX=(row==0?-1.:1.);
            float phase=WCRand(p.z+9.),r=WCRand(p.z+37.);
            float t=frac(_WashCClock*(4.6+1.9*r)+phase);
            float e=0.5+0.5*sin(_WashCClock*(5.7+4.1*phase)+p.z*.93);
            float z=-1.481+.247*(index-row*13);
            // Exact emitter centres and axes, in PV10_Coupler_Release space.
            float3 nozzle=float3(signX*.528,.210,z);
            float3 axis=normalize(float3(signX*.055,-1.,0.));
            if(row==2)
            {
                nozzle.xy=float2(.177,.540);
                axis=normalize(float3(.98,-.15,0.));
            }
            nozzle+=axis*.058;
            float spray=band==0 ? 1.:0.;
            float veil=band%5==2?1.:0.;
            float fling=(band>0 && band%3==1 && veil<.5)?1.:0.;
            float3 local=nozzle;
            float jetHalf=.146+.051*r+.018*e;
            if(spray>.5)
            {
                local+=axis*jetHalf;
            }
            else if(fling>.5)
            {
                // Tangential release only on the outward turning shoulder.
                // The bristle leaves the glass and sheds a thinning ribbon.
                float a=.43+.73*r+.12*e;
                float2 radial=float2(-sin(a),-cos(a));
                local.xy=.505*radial;
                axis=normalize(float3(radial.y,-radial.x,.54*(phase-.5)));
                local+=axis*(t*(.41+.33*phase))+float3(0.,-.08*t*t,.21*(r-.5));
            }
            else
            {
                float3 spread=float3(.19*(r-.5),.08*(phase-.5),.43*(phase-.5)+.074*(e-.5));
                axis=normalize(axis+spread);
                local+=axis*(t*(.39+.16*r));
                local.z+=veil*.06*(e-.5);
            }
            const float3 normal=float3(0.,.68,-.73321206);
            const float3 slope=float3(0.,.73321206,.68);
            float3 w=TransformObjectToWorld(local);
            w.y-=t*t*.182*(1.-spray);
            float3 dir=TransformObjectToWorldDir(axis);
            // Reuse one band in five for water carried through the nip.
            // Start at the exit chord of the compressed roller, never at an
            // invented nozzle. Gravity and the sloping pane use world metres.
            float deposit=1.;
            bool shed=band%5==3;
            if(shed)
            {
                float chord=sqrt(max(0.,_DriveENip.z*(1.-_DriveENip.z)));
                float axisX=TransformObjectToWorldDir(float3(0.,0.,1.)).x;
                float2 source=_DriveENip.xy+float2(axisX*z+.19*(r-.5),_DriveENip.w*chord);
                float2 margin=float2(3.,2.5)-abs(source);
                deposit=smoothstep(0.,.0028,_DriveENip.z)*smoothstep(-.015,.025,min(margin.x,margin.y));
                float3 drift=slope*(_DriveENip.w*(.12+.26*phase))+float3(.14*(r-.5),0.,0.);
                float3 exitV=drift+normal*(.055+.125*r);
                w=DDWashFace+float3(source.x,0.,0.)+slope*source.y+normal*.004+t*exitV;
                w.y-=.16*t*t;
                dir=SafeNormalize(exitV-float3(0.,.32*t,0.));
                veil=0.;spray=0.;
            }
            float3 eye=GetWorldSpaceNormalizeViewDir(w);
            float3 crossAxis=cross(eye,dir);
            float3 across=dot(crossAxis,crossAxis)>.0001?normalize(crossAxis):UNITY_MATRIX_V[0].xyz;
            float3 lengthwise=cross(across,eye);
            float projected=length(crossAxis);
            float wdt=lerp(lerp(.0014+.0035*phase,.044+.083*t,veil),.047,spray);
            float len=lerp(lerp(.003+.013*r,.061+.094*t,veil),jetHalf,spray)*max(.12,projected);
            w+=across*(p.x*wdt)+lengthwise*(p.y*len);
            // Bound the complete billboard, not just its particle centre.
            float dist=dot(w-DDWashFace,normal);
            w+=normal*max(0.,.003-dist);
            float vis=smoothstep(-.003,.028,dist);
            float life=smoothstep(.0,.085,t)*(1.-smoothstep(.44,.96,t));
            float silver=pow(saturate(dot(-eye,_HeliosSun.xyz)),10.);
            float glint=smoothstep(.86,.99,phase*.45+e*.55);
            float alpha=lerp(lerp(.18+.22*r+.22*glint,.056+.043*silver,veil)*life,.19+.05*e,spray);
            float3 light=lerp(float3(.26,.43,.52),float3(.70,.84,.94),_HeliosSun.w);
            light+=HeliosSolarRGB()*_HeliosSun.w*(.08+silver*.67+.065*r+.58*glint);
            WCJet o;
            o.clip=TransformWorldToHClip(w);
            o.seed=float4(p.xy,spray,veil);
            o.tint=half4(light,alpha*vis*_WashCPressure*deposit);
            return o;
        }
        half4 WCJetFragment(WCJet i):SV_Target
        {
            float2 uv=i.seed.xy;
            float y=uv.y*.5+.5;
            float core=.082+.17*y;
            float spike=exp2(-1.7*uv.x*uv.x/(core*core))*(1.-smoothstep(.01,.95,y));
            float plume=exp2(-3.4*uv.x*uv.x/max(.018,y*y))*y*(1.-smoothstep(.42,1.,y));
            float a=saturate(1.-dot(uv,uv));
            float drop=lerp(a*a,a*a*a,i.seed.w);
            float blend=lerp(drop,.88*spike+.64*plume,i.seed.z);
            return half4(i.tint.rgb,i.tint.a*blend);
        }
        ENDHLSL
    }
 }
}
