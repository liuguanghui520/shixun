Shader "CarTwin/StationSky"
{
    Properties { _NoiseTex("Weather field",2D)="gray" {} }
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry+480" "RenderPipeline"="UniversalPipeline" }
        Pass
        {
            Cull Off ZWrite Off ZTest LEqual
            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex SkyVertex
            #pragma fragment SkyFragment
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "HeliosAir.hlsl"
            TEXTURE2D(_NoiseTex); SAMPLER(sampler_NoiseTex);
            float4 _CarLighting, _CarQualityFlags;

            struct Vertex { float4 position : POSITION; };
            struct Pixel { float4 position : SV_POSITION; float3 ray : TEXCOORD0; };
            Pixel SkyVertex(Vertex v)
            {
                Pixel o;
                o.ray=v.position.xyz;
                o.position=TransformWorldToHClip(_WorldSpaceCameraPos+o.ray);
                o.position.z=UNITY_RAW_FAR_CLIP_VALUE*o.position.w;
                return o;
            }

            float4 Field(float2 p)
            {
                return SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,p/512.,0.);
            }

            // The alpha component of the sky-view table holds independent
            // kilometre-scale ridge surveys, not environmental radiance.
            // Each geocentric profile wraps after 8160 linear intervals.
            float RidgeSample(float arc,float index)
            {
                float y=32.*frac(arc);
                float2 uv=float2(.5+255.*frac(y),.5+floor(y)+32.*index);
                return SAMPLE_TEXTURE2D_LOD(_HeliosAtmosphere,sampler_HeliosAtmosphere,uv/256.,0.).a;
            }

            float3 RangeLayer(float3 behind,float3 ray,float3 dir,float aa,float index,float radius)
            {
                float2 org=_WorldSpaceCameraPos.xz/radius;
                float o2=dot(org,org);
                float along=dot(org,dir.xz);
                float reach=sqrt(max(.0,1.+along*along-o2))-along;
                float h=ray.y*reach/max(.1,length(ray.xz))+_WorldSpaceCameraPos.y/radius;
                UNITY_BRANCH if(h>.16 || o2>.999) return behind;
                float2 arc=org+reach*dir.xz;
                float angle=atan2(arc.x,arc.y)*.15915494309;
                float crest=RidgeSample(angle,index*2.);
                float feather=max(.00013,aa*reach);
                float mask=(1.-smoothstep(crest-feather,crest+feather,h))*(1.-smoothstep(.73,.998,o2));
                UNITY_BRANCH if(mask<.0001) return behind;
                float2 tangent=float2(arc.y,-arc.x);
                float side=RidgeSample(angle,index*2.+1.);
                float descent=max(0.,crest-h);
                float stratum=saturate(descent/max(.012,crest));
                // Traverse a tilted rock face in *both* height and bearing.
                // The distance to the skyline is used only on the upper lip.
                // No radiance channel or normal is extruded down a column.
                float2 p=arc*(127.+h*267.)+tangent*(h*96.)+index*float2(23.411,58.68);
                float4 mass=Field(p*.233);
                float2 folded=p+1.75*(mass.rb-.5);
                float4 colluvium=Field(folded*.824);
                float2 split=folded*2.41+.58*(colluvium.gr-.5);
                float4 flutes=SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,split/512.,
                                                  max(.0,log2(max(.1,aa*1060.))));
                float lip=1.-smoothstep(0.,.0074,descent);
                float fault=.226*side*lip+.67*(colluvium.z-.5)+.31*(flutes.r-.5);
                float2 normalXZ=tangent*fault-arc*(.29+.26*mass.w);
                float3 normal=normalize(float3(normalXZ.x,.88+.29*colluvium.x,normalXZ.y));
                float sun=saturate(.025+dot(normal,_HeliosSun.xyz));
                float wash=smoothstep(.11,.81,stratum);
                float fissure=(1.-smoothstep(.015,.234,abs(flutes.b-.5)))*.078;
                float3 stone=lerp(float3(.104,.121,.162),float3(.213,.168,.136),mass.r);
                float crestSnow=smoothstep(.069,.101,h+.015*(flutes.g-.5)+.019*(mass.g-.5))
                                *smoothstep(1.5,2.98,index)*smoothstep(.14,.49,normal.y);
                stone=lerp(stone,float3(.424,.448,.493),crestSnow*.38);
                float3 color=stone*(HeliosDiffuse(normal)*.68+HeliosSolarRGB()*sun*1.29*_HeliosSun.w);
                color*=1.-fissure+.16*(flutes.g-.5)+.18*(colluvium.b-.5);
                // Each range has its own optical depth. Diffuse valley air is
                // cooler than the bright aureole viewed above the crest.
                float skyShare=saturate(.414+index*.132+.108*wash+.023*(mass.g-.5));
                float3 haze=CinemaRangeAir(ray)*(.88+.110*index);
                // Open shoulders expose tilted strata. Cool protected cuts
                // are mixed into the air only below the silhouette. Preserve
                // the upper lip, the original skyline, night and the sun disc.
                float shoulder=_HeliosSun.w*(1.-lip)*(1.-.21*index);
                float exposure=smoothstep(.11,.69,sun+.20*(mass.g-.5));
                float iron=smoothstep(.26,.72,.64*mass.r+.36*colluvium.g);
                float cold=shoulder*(1.-exposure)*(.73+.27*wash);
                haze*=1.+float3(-.083,.004,.058)*cold;
                color*=1.+shoulder*((iron-.48)*float3(.23,.116,-.012)
                              +exposure*float3(.047,.009,-.042)-fissure*.59);
                float3 mountain=lerp(color,haze,skyShare);
                mountain=lerp(mountain,CinemaAirBasin(ray),1.-smoothstep(-.004,.016,h));
                return lerp(behind,mountain,mask);
            }

            #define CINEMA_AIR_CAMERA 1
            #include "CinemaAirCloud.hlsl"
            #undef CINEMA_AIR_CAMERA

            half4 SkyFragment(Pixel i) : SV_Target
            {
                float3 ray=normalize(i.ray);
                float3 sun=_HeliosSun.xyz;
                float night=saturate(_CarLighting.x);
                float up=max(ray.y,0.);
                float chord=length(ray-sun);
                float facing=Pow4(saturate(dot(ray,sun)));
                float aa=max(.000115,fwidth(ray.y)*.66);
                float3 source=lerp(HeliosSolarRGB(),float3(.59,.78,1.),night);
                float3 col=HeliosSky(ray);
                float gold=HeliosGold();
                float warmAir;
                col=CinemaAirClear(col,up,facing,gold,night,warmAir);
                if(_HeliosReference>.5) {
                    source=float3(1.,.762,.435);
                    col=lerp(float3(.026,.119,.286),float3(.31,.54,.84),exp2(-up*5.8));
                    col=lerp(col,float3(.59,.53,.448),exp2(-up*10.5));
                    col+=source*(.087*facing+.145*facing*facing);
                }
                float cover=0.;
                UNITY_BRANCH if(up>.032)
                {
                    float brightness;
                    cover=CinemaIceCover(_WorldSpaceCameraPos,ray,aa,brightness);
                    col=CinemaIceColor(col,source,facing,gold,night,warmAir,brightness,cover);
                }
                // The solar core and lunar proxy are independent of the
                // transport LUT; reflections have their own finite sun disc.
                float disc=1.-smoothstep(.00465-aa,.0050+aa,chord);
                float glow=.23*exp(-chord*12.6)+1.17*exp(-chord*58.);
                col+=source*(disc*(_HeliosReference>.5?5.7:11.5)+glow)*lerp(1.,.127,night)*(1.-.68*cover);
                UNITY_BRANCH if(night>.01 && up>.081)
                {
                    float2 uv=ray.xz/(.87+up)*616.;
                    float4 sampleStar=Field(floor(uv)+.5);
                    float r=length(frac(uv)-.5-.46*(sampleStar.xy-.5));
                    float width=min(.37,.158+aa*108.);
                    float star=exp2(-r*r/(width*width))*(.028/(width*width));
                    star*=smoothstep(.991,.99999,sampleStar.z)*smoothstep(.10,.38,up);
                    col+=float3(.49,.594,.8)*star*(1.-cover)*night*.42;
                }

                UNITY_BRANCH if(ray.y<.25)
                {
                    float3 toward=float3(ray.x,0.,ray.z)*rsqrt(max(.0001,dot(ray.xz,ray.xz)));
                    float2 eye=_WorldSpaceCameraPos.xz/5950.;
                    float dotEye=dot(eye,eye),push=dot(eye,toward.xz);
                    float reach=sqrt(max(.0,1.+push*push-dotEye))-push;
                    float h=ray.y*reach/max(.1,length(ray.xz))+_WorldSpaceCameraPos.y/5950.;
                    h=lerp(h,ray.y,smoothstep(.73,.999,dotEye));
                    float3 distal=CinemaAirBasin(ray);
                    UNITY_BRANCH if(h<-.001)col=distal;
                    else
                    {
                        col=RangeLayer(col,ray,toward,aa,3.,24600.);
                        col=RangeLayer(col,ray,toward,aa,2.,16900.);
                        col=RangeLayer(col,ray,toward,aa,1.,11200.);
                        col=RangeLayer(col,ray,toward,aa,0.,7600.);
                        col=lerp(distal,col,smoothstep(-.001,.017,h));
                    }
                }
                if(_CarQualityFlags.z<.5) col=min(col,1.0);
                return half4(col,1.);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
