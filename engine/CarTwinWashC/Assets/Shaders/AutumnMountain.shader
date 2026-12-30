Shader "CarTwin/AutumnMountain"
{
    Properties { _NoiseTex("Talus",2D)="gray" {} }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" "Queue"="Geometry+20" }
        Pass
        {
            Tags { "LightMode"="UniversalForward" }
            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex RidgeVertex
            #pragma fragment RidgeFragment
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #include "AutumnAir.hlsl"
            TEXTURE2D(_NoiseTex); SAMPLER(sampler_NoiseTex);
            float _AutumnNight;
            struct Vertex { float4 position : POSITION; float3 normal : NORMAL; };
            struct Pixel { float4 position : SV_POSITION; float3 world : TEXCOORD0; float3 normal : TEXCOORD1; float2 ranges : TEXCOORD2; };
            Pixel RidgeVertex(Vertex v)
            {
                Pixel o;
                o.world=TransformObjectToWorld(v.position.xyz);
                o.normal=TransformObjectToWorldNormal(v.normal);
                o.position=TransformWorldToHClip(o.world);
                // Match the three moving ridge centres in AutumnLand.Mountain.
                // Evaluate the saddle here so a pan never moves a colour band.
                float r=length(o.world.xz);
                float angle=atan2(o.world.x,o.world.z);
                float saddle=27.*sin(3.*angle+.75)+9.*cos(5.*angle-.3);
                o.ranges.x=smoothstep(224.+.68*saddle,320.-saddle,r);
                o.ranges.y=smoothstep(348.-saddle,475.+1.4*saddle,r);
                return o;
            }
            half4 RidgeFragment(Pixel i) : SV_Target
            {
                float night=saturate(max(_AutumnNight,_GroveFilm.z));
                float3 delta=i.world-_WorldSpaceCameraPos;
                float d=max(.001,length(delta));
                float3 ray=delta/d;
                float h=i.world.y;
                float2 p=i.world.xz+float2(.27,-.32)*h;
                float4 broad=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.000062);
                float4 group=SAMPLE_TEXTURE2D(_NoiseTex,sampler_NoiseTex,p*.00023);
                Light sun=GetMainLight();
                float middle=i.ranges.x,farRidge=i.ranges.y;
                float3 horizon=GroveHorizon(ray,sun.direction,night);
                float3 ridgeAir=lerp(float3(.167,.246,.327),float3(.228,.322,.437),middle);
                ridgeAir=lerp(ridgeAir,float3(.298,.397,.523),farRidge);
                float3 hazeColour=lerp(horizon,ridgeAir,(1.-night)*.74);
                float valley=1.-smoothstep(9.,69.,h+12.*(broad.r-.5));
                float mist=(.035+.069*middle+.076*farRidge)*(.27+.73*valley)*(1.-night);
                float haze=1.-(1.-GroveHaze(d,h,night))*(1.-mist);

                // The same scale of the massif and the same aerial perspective
                // are retained in reflections. Only the fine strata are omitted.
                float4 grove=group,fleck=.5;
                UNITY_BRANCH if(_GroveFilm.y<.5)
                {
                    grove=SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,p*.00086,0.);
                    if(_GroveFilm.x>.5)
                        fleck=SAMPLE_TEXTURE2D_LOD(_NoiseTex,sampler_NoiseTex,p*.00295,0.);
                }
                float3 n=SafeNormalize(i.normal+.183*(group.xyz-.5)+.126*(grove.xyz-.5)+.068*(fleck.xyz-.5));
                float exposure=saturate((1.-n.y)*1.67+.38*(group.r-.5)+.21*(grove.b-.5));
                float treeLine=smoothstep(49.,99.,h+23.*(broad.b-.5)+10.*(grove.b-.5));
                float gold=smoothstep(.36,.82,.52*broad.b+.28*group.g+.20*grove.r);
                float3 forest=lerp(float3(.032,.054,.051),float3(.192,.119,.046),gold);
                forest*=.55+.52*grove.g+.21*fleck.z+.18*group.a;
                float bands=sin(h*1.24+p.x*.169-p.y*.32+6.*group.r+2.*grove.b);
                float3 rock=lerp(float3(.053,.068,.088),float3(.263,.266,.285),group.z);
                rock*=.77+.28*fleck.x+.083*bands+.16*grove.y;
                float3 pigment=lerp(forest,rock,saturate(exposure+treeLine));
                float frost=smoothstep(131.,171.,h+18.*(broad.b-.5)+7.*(fleck.b-.5));
                pigment=lerp(pigment,float3(.586,.639,.693),frost*smoothstep(.45,.92,n.y));

                float nl=saturate(dot(n,sun.direction));
                float3 sky=lerp(float3(.271,.387,.552),float3(.049,.073,.16),night);
                float3 direct=sun.color*nl*lerp(.76,.23,night);
                float3 colour=(sky*(.54+.46*n.y)+direct)*pigment;
                float luminance=dot(colour,float3(.2126,.7152,.0722));
                float3 blueRock=luminance*float3(.766,.985,1.23);
                colour=lerp(colour,blueRock,(.17+.30*middle+.33*farRidge)*(1.-night));
                colour=lerp(colour,hazeColour,haze);
                return half4(colour+AutumnAir(i.world,sun.direction,night),1);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
