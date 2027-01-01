Shader "CarTwin/CinemaFilmResolve"
{
    Properties { _FilmStrength("Isolated pixel weight",Range(0,1))=1 }
    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" }
        Pass
        {
            Name "CinemaFilmResolve"
            ZWrite Off ZTest Always Cull Off
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex Vert
            #pragma fragment FilmResolve
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.core/Runtime/Utilities/Blit.hlsl"
            CBUFFER_START(UnityPerMaterial)
                float _FilmStrength;
            CBUFFER_END

            float3 FilmNeighbour(int2 p,int2 hi)
            {
                return LOAD_TEXTURE2D_X(_BlitTexture,clamp(p,int2(0,0),hi)).rgb;
            }

            float FilmY(float3 c) { return dot(c,float3(.2126,.7152,.0722)); }

            float4 FilmResolve(Varyings i): SV_Target
            {
                UNITY_SETUP_STEREO_EYE_INDEX_POST_VERTEX(i);
                int2 p=int2(i.positionCS.xy);
                int2 hi=int2(_ScaledScreenParams.xy)-1;
                float4 centre=LOAD_TEXTURE2D_X(_BlitTexture,p);
                float3 a=FilmNeighbour(p+int2(-1, 0),hi);
                float3 b=FilmNeighbour(p+int2( 1, 0),hi);
                float3 c=FilmNeighbour(p+int2( 0,-1),hi);
                float3 d=FilmNeighbour(p+int2( 0, 1),hi);
                float4 axial=float4(FilmY(a),FilmY(b),FilmY(c),FilmY(d));
                float4 diag=float4(FilmY(FilmNeighbour(p+int2(-1,-1),hi)),
                                   FilmY(FilmNeighbour(p+int2( 1,-1),hi)),
                                   FilmY(FilmNeighbour(p+int2(-1, 1),hi)),
                                   FilmY(FilmNeighbour(p+int2( 1, 1),hi)));
                float4 upper=max(axial,diag), lower=min(axial,diag);
                float top=max(max(upper.x,upper.y),max(upper.z,upper.w));
                float bottom=min(min(lower.x,lower.y),min(lower.z,lower.w));
                float y=FilmY(centre.rgb);
                // Even one comparable neighbour protects a highlight, line, or
                // diagonal wire. The camera's FXAA handles continuous contours.
                float gap=max(y-top,bottom-y);
                float weight=smoothstep(.16,.56,gap/(max(top,y)+.042))*_FilmStrength;
                if (weight<=0.) return centre;
                float high=max(centre.r,max(centre.g,centre.b));
                float low=min(centre.r,min(centre.g,centre.b));
                // Saturated LEDs, scan lines and small coloured marks retain energy.
                weight*=1.-smoothstep(.38,.76,(high-low)/(high+.005));
                if (y>top)
                {
                    float excess=y-top;
                    float shoulder=.13+top*.38;
                    float limited=top+excess*shoulder/(excess+shoulder);
                    float retain=lerp(.38,.075,smoothstep(.56,3.,excess));
                    centre.rgb*=lerp(1.,limited/max(y,.0001),weight*(1.-retain));
                }
                else
                {
                    float3 fill=a+b+c+d;
                    fill*=bottom/max(.0001,FilmY(fill));
                    centre.rgb=lerp(centre.rgb,fill,weight*.24);
                }
                return centre;
            }
            ENDHLSL
        }
    }
}
