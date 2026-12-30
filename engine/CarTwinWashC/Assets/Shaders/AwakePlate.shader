Shader "CarTwin/AwakePlate"
{
    Properties
    {
        [MainColor] _BaseColor ("Original colour", Color) = (.05,.06,.07,1)
        _Metallic ("Original metallic", Range(0,1)) = .12
        _Smoothness ("Original smoothness", Range(0,1)) = .57
        [HideInInspector] _Porcelain ("Embossed numbers", Float) = 0
        [HideInInspector] _Cull ("Cull", Float) = 0
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry" "RenderPipeline"="UniversalPipeline" }
        Pass
        {
            Name "PlateForward"
            Tags { "LightMode"="UniversalForward" }
            Cull [_Cull]
            ZWrite On
            HLSLPROGRAM
            #pragma target 3.0
            #pragma vertex PlateVertex
            #pragma fragment PlateFragment
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #include "AwakeLighting.hlsl"

            CBUFFER_START(UnityPerMaterial)
                half4 _BaseColor;
                half _Metallic, _Smoothness, _Porcelain, _Cull;
            CBUFFER_END

            struct PlateInput
            {
                float4 positionOS : POSITION;
                float3 normalOS : NORMAL;
                half4 color : COLOR;
            };

            struct PlateVaryings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float3 normalWS : TEXCOORD1;
                half4 color : TEXCOORD2;
            };

            PlateVaryings PlateVertex(PlateInput i)
            {
                PlateVaryings o;
                o.positionWS = TransformObjectToWorld(i.positionOS.xyz);
                o.positionCS = TransformWorldToHClip(o.positionWS);
                o.normalWS = TransformObjectToWorldNormal(i.normalOS);
                o.color = i.color;
                return o;
            }

            half4 PlateFragment(PlateVaryings i) : SV_Target
            {
                float3 p = i.positionWS;
                float3 v = GetWorldSpaceNormalizeViewDir(p);
                float3 n = SafeNormalize(i.normalWS);
                if (dot(n, v) < 0.0) n = -n;
                float footprint = max(length(ddx(p)), length(ddy(p)));
                float4 shadow = TransformWorldToShadowCoord(p);
                Light key = GetMainLight(shadow);
                float3 ambient = max(SampleSH(n), 0.0);
                // A renderer may hold both plates. Outside the stills use the
                // input Lit parameters, even if deactivation is one draw late.
                if (!AwakeShotEnabled())
                {
                    InputData inputData = (InputData)0;
                    inputData.positionWS = p;
                    inputData.normalWS = n;
                    inputData.viewDirectionWS = v;
                    inputData.shadowCoord = shadow;
                    inputData.bakedGI = ambient;
                    inputData.shadowMask = half4(1,1,1,1);
                    SurfaceData surface = (SurfaceData)0;
                    surface.albedo = _BaseColor.rgb;
                    surface.metallic = _Metallic;
                    surface.smoothness = _Smoothness;
                    surface.normalTS = half3(0,0,1);
                    surface.occlusion = 1;
                    surface.alpha = 1;
                    return UniversalFragmentPBR(inputData, surface);
                }

                float3 r = reflect(-v,n);
                float ao = (i.color.a > .25 && i.color.a < .75) ? i.color.r : 1.0;
                float front = step(0.0,p.z);
                float face = saturate(abs(n.z));
                float facing = saturate(dot(n,v));
                float3 diffuse = ambient + (float3)key.color * key.shadowAttenuation * saturate(dot(key.direction,n));
                float source = dot(diffuse, float3(.2126,.7152,.0722));
                float rough = _Porcelain > .5h ? .29 : .437;
                float2 rail = AwakeRail(p,n,r,rough);
                float3 panels = AwakeBoxes(p,r,rough);
                float fade = 1.0 - smoothstep(.0005, .00191, footprint);
                float grain = AwakeTexture(p * 962.) * fade;
                float3 cold = float3(.86,.944,1.0);

                if (_Porcelain > .5h)
                {
                    // Retain the authored 1.6 mm extrusion. The perimeter walls
                    // recede below the lit face; their top edges catch the rail.
                    float rise = saturate((abs(p.z) - lerp(2.279,2.243,front)) * 625.0);
                    float polish = (1.0-face) * smoothstep(.62,1.0,rise);
                    float incidence = (.38 + .62*face) * (.58 + .42*ao);
                    if (_AwakeShot == 3.0 && front > .5)
                    {
                        // Diffuse white porcelain, with room left above it for
                        // the travelling highlight. Keep the extruded sides dark.
                        float glaze = .765 + .265 * source / (.53 + source);
                        glaze *= incidence * lerp(.29 + .22*rise, 1.0, face);
                        float3 ceramic = float3(.98,.996,1.0) * glaze * (1.0 + grain*.027);
                        ceramic += panels * (.037 + .074*polish);
                        ceramic += cold * ((.61*rail.x + .28*rail.y) * (.32 + .68*face)
                                          + polish * (.15*rail.x + .49*rail.y));
                        return half4((half3)AwakeShoulder(ceramic,1.12,.285),1.0h);
                    }
                    float white = (.60 + 1.12 * source) * incidence;
                    white *= lerp(.31 + .22*rise, 1.0, face);
                    white *= 1.0 + grain*.028;
                    float3 porcelain = white * float3(.98,.996,1.0);
                    porcelain += panels*(.042+.055*polish);
                    // The other two views and the rear plate have no rail.
                    // Luminance shoulder ahead of ACES/bloom. Reflections may
                    // brighten the embossing but never blow out a numeral.
                    return half4((half3)(.885 * porcelain / (.392 + porcelain)),1.0h);
                }

                // Satin substrate, dark perimeter and shallow milled reveal.
                float2 q = abs(float2(p.x,p.y-lerp(.489,.269,front))) - float2(.212,.048);
                float edge = length(max(q,0.0))+min(max(q.x,q.y),0.0);
                float reveal = smoothstep(.0006,.0059,edge);
                float black = (.0069 + .0067*min(source,2.0)) * (.68+.32*ao);
                black *= (1.0+grain*.183) * (1.0-.46*reveal);
                float fresnel = Pow4(1.0-facing);
                float3 satin = float3(.71,.836,1.0)*black + panels*(.009+.019*fresnel);
                if (_AwakeShot == 3.0 && front > .5)
                {
                    // Satin black scatters a broader, dimmer image of the strip.
                    // A separate specular response catches the shallow reveal.
                    float energy = .115*rail.x + (.145 + .095*reveal)*rail.y;
                    satin += cold * energy * (.75 + .25*ao) * (1.0+grain*.137);
                    return half4((half3)AwakeShoulder(satin,.125,.155),1.0h);
                }
                return half4((half3)(satin / (1.0 + 5.3*satin)),1.0h);
            }
            ENDHLSL
        }
        UsePass "Universal Render Pipeline/Lit/ShadowCaster"
        UsePass "Universal Render Pipeline/Lit/DepthOnly"
    }
    FallBack "Universal Render Pipeline/Lit"
}
