Shader "CarTwin/AutoGlass"
{
    Properties
    {
        _Transmission ("Normal RGB transmission (linear)", Vector) = (.53,.68,.74,1)
        _Reflection ("Environment weight", Range(0,2)) = 1
        _Roughness ("Glass roughness", Range(.01,.5)) = .075
        // Default mode is a single premultiplied pass for imported prefab slots.
        [HideInInspector] _GlassLayer ("Layer", Float) = 0
        [HideInInspector] _SrcBlend ("Source blend", Float) = 1
        [HideInInspector] _DstBlend ("Destination blend", Float) = 10
    }

    SubShader
    {
        Tags { "RenderPipeline"="UniversalPipeline" "Queue"="Transparent+11"
               "RenderType"="Transparent" "IgnoreProjector"="True" }
        Pass
        {
            Name "LaminatedGlass"
            Tags { "LightMode"="UniversalForward" }
            Cull Off
            ZWrite Off
            ZTest LEqual
            Blend [_SrcBlend] [_DstBlend], One OneMinusSrcAlpha

            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex GlassVertex
            #pragma fragment GlassFragment
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #ifndef CAR_GROVE_FILM
            #define CAR_GROVE_FILM
            float4 _GroveFilm; // quality tier, probe capture, night, reserved
            #endif
            #include "HeliosAir.hlsl"
            #include "HeliosEnv.hlsl"
            #include "AutumnReflections.hlsl"
            #include "AwakeLighting.hlsl"

            TEXTURECUBE(_CarStudioEnvironment);
            SAMPLER(sampler_CarStudioEnvironment);
            float4 _CarLightFrame; // cos(yaw), sin(yaw), reflection strength, coating
            float4 _CarLighting;   // night, flake visibility, max mip, outdoor
            float4 _CarQualityFlags; // x: specularAA, y: ao, z: hdrEnv, w: microDetail
            CBUFFER_START(UnityPerMaterial)
                float4 _Transmission;
                float _Reflection, _Roughness, _GlassLayer;
            CBUFFER_END

            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS : NORMAL;
                half4 color : COLOR;
            };
            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float3 normalWS : TEXCOORD1;
                half4 vcol : TEXCOORD2;
            };

            Varyings GlassVertex(Attributes v)
            {
                Varyings o;
                o.positionWS = TransformObjectToWorld(v.positionOS.xyz);
                o.positionCS = TransformWorldToHClip(o.positionWS);
                o.normalWS = TransformObjectToWorldNormal(v.normalOS);
                o.vcol = v.color;
                return o;
            }

            half4 GlassFragment(Varyings i) : SV_Target
            {
                float3 n = SafeNormalize(i.normalWS);
                float3 v = GetWorldSpaceNormalizeViewDir(i.positionWS);
                float facing = dot(n,v);
                float nv = saturate(abs(facing));
                float outside = step(0.0, facing);
                float night = saturate(_CarLighting.x);
                float outdoor = saturate(_CarLighting.w);
                bool awake = AwakeShotEnabled();
                bool station=_HeliosActive>.5 && !awake;
                float3 nx=ddx(n),ny=ddy(n);
                float variance=min(.045,dot(nx,nx)+dot(ny,ny));
                bool grove = !awake && _AutumnActive > .5 && outdoor > .5;
                bool cover = _Transmission.r > .80; // clear projector lens
                if ((grove || _HeliosActive>.5) && _GroveFilm.y > .5)
                {
                    // Never sample the capture target while writing a face.
                    // Preserve the filter pass. The additive pass contributes zero.
                    if (_GlassLayer > 1.5) return half4(0,0,0,0);
                    if (_GlassLayer > .5) return half4(_Transmission.rgb * .95,0);
                    return half4(0,0,0,1.0 - .95 * _Transmission.g);
                }

                // Schlick at air/glass, n=1.52. Snell's law bounds the path through
                // the absorbing interlayer even at grazing angles.
                float grazing = 1.0 - nv;
                float F = .043 + .957 * Pow4(grazing) * grazing;
                float path = rsqrt(.567 + .433 * nv * nv);
                float density = path;
                // A clearer view from inside the cabin. Keep the grazing path
                // and Fresnel extinction, and do not retint the headlamp covers.
                if (grove && !cover) density *= lerp(.73,.97,outside);
                if (station && !cover) density*=lerp(.76,.976,outside);
                float3 passRGB = pow(clamp(_Transmission.rgb,.01,1.0),density) * (1.0-F);
                bool managed = _CarLighting.z > .5;
                bool hasBaked = (i.vcol.a > 0.25h && i.vcol.a < 0.75h);
                bool aoEnabled = hasBaked && (!managed || _CarQualityFlags.y > 0.5);
                bool hdrEnabled = !managed || _CarQualityFlags.z > 0.5;
                bool detailEnabled = hasBaked && (!managed || _CarQualityFlags.w > 0.5);

                // 22mm ceramic frit black border + halftone dot transition from baked edge distance.
                float fritMask = 0.0;
                float edgeShade = 0.0;
                float edgeTrace = 0.0;
                if (((grove && _GroveFilm.x < 1.5) || (station && _HeliosFrame.y<1.5)) && !cover)
                {
                    // Integrated dot coverage for a small projected glass area.
                    if (hasBaked) fritMask = 1.0 - smoothstep(12.0,22.5,i.vcol.b*55.0);
                }
                else if ((awake || grove || station) && !cover)
                {
                    // Print on the physical glass. Use the baked geodesic edge
                    // distance and fade the dot lattice into its average coverage.
                    float mm = i.vcol.b * 55.0;
                    float edgeFoot = max(.45, fwidth(mm));
                    // Follow the glass through bends and door motion.
                    float3 p = ((grove || station) ? TransformWorldToObject(i.positionWS) : i.positionWS) * 1000.0;
                    float2 surface = _Transmission.r < .555 ?
                        float2(p.z, p.y * 1.084) : float2(p.x, .64*p.y - .77*p.z);
                    float2 cell = surface / 2.85;
                    float footprint = max(length(ddx(cell)), length(ddy(cell)));
                    cell.x += .5 * floor(cell.y);
                    float2 local = frac(cell) - .5;
                    float band = 1.0 - smoothstep(13.2, 25.8, mm);
                    float radius = .43 * sqrt(band);
                    float blur = max(.036, .42 * footprint);
                    float ink = 1.0 - smoothstep(radius-blur, radius+blur, length(local));
                    float avg = .581 * band;
                    ink = lerp(ink * smoothstep(.005, .10, band), avg, smoothstep(.21, .62, footprint));
                    float seal = 1.0 - smoothstep(13.3-edgeFoot, 13.3+edgeFoot, mm);
                    if (hasBaked)
                    {
                        fritMask = max(seal, detailEnabled ? ink : avg);
                        edgeShade = 1.0 - smoothstep(1.0, 34.0, mm);
                        edgeTrace = 1.0 - smoothstep(.37, 1.12+edgeFoot, abs(mm-2.7));
                        edgeTrace *= 1.0 / max(1.0, edgeFoot*.56);
                    }
                    passRGB *= lerp(float3(1.,1.,1.), float3(.69,.84,.87), edgeShade);
                }
                else if (!awake && !grove && detailEnabled)
                {
                    float edgeMm = i.vcol.b * 55.0;
                    float fritSolid = 1.0 - smoothstep(13.0, 14.5, edgeMm);
                    float fritBand = 1.0 - smoothstep(14.0, 26.0, edgeMm);
                    float2 p = i.positionCS.xy * 0.785398;
                    float2 pr = float2(p.x * 0.7071 - p.y * 0.7071, p.x * 0.7071 + p.y * 0.7071);
                    float dotPattern = 0.5 + 0.5 * (cos(pr.x) * cos(pr.y));
                    float fritDots = step(dotPattern, fritBand * 0.92) * smoothstep(0.02, 0.12, fritBand);
                    fritMask = max(fritSolid, lerp(fritBand * 0.65, fritDots, 0.65));
                }

                // All procedural panes multiply destination RGB before any highlights
                // are added. Both groups commute, including across independently hinged
                // doors. The RGB filter leaves the reflection buffer's alpha alone.
                if (_GlassLayer > .5 && _GlassLayer < 1.5)
                {
                    passRGB = lerp(passRGB, float3(0.015, 0.016, 0.018), fritMask);
                    return half4(passRGB,0.0);
                }

                float3 r = reflect(-v,n);
                if(station && !cover && detailEnabled && outside>.5 && _HeliosFrame.y>1.5)
                {
                    // Slight double curvature of the heat-formed outer
                    // laminate, anchored in the moving door's local chart.
                    float3 q=TransformWorldToObject(i.positionWS);
                    float3 wave=float3(sin(q.y*8.+q.z*3.),sin(q.x*5.7-q.z*4.),sin(q.x*4.3+q.y*6.1));
                    wave=TransformObjectToWorldDir(wave,false);
                    float3 coated=SafeNormalize(n+(wave-dot(wave,n)*n)*.0033);
                    r=reflect(-v,coated);
                }
                float3 radiance = 0;
                if (!managed || _CarLightFrame.z > .001)
                {
                    float3 sampleDir = r;
                    sampleDir.xz = float2(r.x*_CarLightFrame.x - r.z*_CarLightFrame.y,
                                          r.z*_CarLightFrame.x + r.x*_CarLightFrame.y);
                    float lod = _CarLighting.z * _Roughness * (1.7-.7*_Roughness);
                    float3 env = managed ? SAMPLE_TEXTURECUBE_LOD(_CarStudioEnvironment,
                        sampler_CarStudioEnvironment,sampleDir,lod).rgb :
                        GlossyEnvironmentReflection(r,i.positionWS,_Roughness,1.0h);
                    if(station){
                        float gloss=sqrt(sqrt(min(1.,Pow4(_Roughness)+.124*variance)));
                        env=LocalCanopy(HeliosEnv(i.positionWS,r,gloss),i.positionWS,r,gloss);
                    }
                    else env=AutumnReflection(env,i.positionWS,r,_Roughness);
                    if (managed && !hdrEnabled) env = min(env, 1.0);
                    if (awake)
                    {
                        float3 panels = AwakeBoxes(i.positionWS, r, _Roughness);
                        float2 rail = AwakeRail(i.positionWS, n, r, _Roughness);
                        float veil = cover ? .61 : .49;
                        env = max(env * .94, panels * veil) + .095 * panels;
                        env += float3(.84,.93,1.0) * (rail.y * 1.22 + rail.x * .21);
                    }
                    // Suppress the far pane's reflected image when looking across the cabin.
                    float innerAO = aoEnabled ? lerp(0.35 + 0.65 * i.vcol.r, 1.0, outside) : 1.0;
                    float spec = (.062 + .94*F) * lerp(.075,1.0,outside) * innerAO;
                    if ((grove || station) && !cover)
                    {
                        // The second laminate interface is attenuated twice on
                        // transmission. Retain colour detail in a sunlit treeline.
                        float inner = .043 * (1.0-F) * (1.0-F) * passRGB.g;
                        spec = (F + inner) * lerp(.052,1.0,outside) * innerAO;
                        if(station) spec*=1.+(.226+.107*saturate(r.y))*nv*outside;
                    }
                    radiance = env * spec * _Reflection * (managed ? _CarLightFrame.z : 1.0);
                    if (grove)
                    {
                        float knee = cover ? .35 : lerp(.203,.141,saturate(_GroveFilm.z));
                        radiance = AwakeShoulder(radiance,knee,cover ? .84 : .55);
                    }
                }

                Light key = GetMainLight(TransformWorldToShadowCoord(i.positionWS));
                key.shadowAttenuation=min(key.shadowAttenuation,HeliosShaft(i.positionWS));
                float sun = saturate(dot(r,key.direction));
                float core = pow(sun,lerp(370.0,920.0,outdoor));
                float halo = pow(sun,58.0);
                if(station){
                    // Normalize the convolved sun lobe by its solid angle.
                    // As a curved lens recedes its highlight widens at lower peak.
                    float width=1./1260.+.52*variance+.017*_Roughness*_Roughness;
                    float k=rcp(width);
                    core=pow(sun,k)*((k+1.)/921.);
                    halo=pow(sun,48.)*.81;
                    float3 interlayer=lerp(float3(.86,1.014,1.102),float3(.948,1.017,1.042),nv);
                    if(!cover)radiance*=interlayer;
                    radiance+=float3(.024,.062,.075)*edgeTrace*outside*(.4+.6*grazing)
                              *lerp(1.,.14,night);
                }
                float energy = lerp(.48,1.65,outdoor) * lerp(1.0,.13,night);
                radiance += key.color * key.shadowAttenuation * outside * energy * (.45+F) * (core+.048*halo);
                if (_GlassLayer < 0.5)
                    passRGB = lerp(passRGB, float3(0.015, 0.016, 0.018), fritMask);
                float3 tint = float3(.012,.032,.045) * lerp(1.0,.25,night);
                radiance += tint * (1.0-passRGB) * lerp(.35,1.0,outside);
                if(station) radiance=AwakeShoulder(radiance,.82,cover?1.65:1.31);

                if (grove)
                {
                    // Direct sun retains a tighter, brighter lobe than the
                    // canopy. Edge light is reflected once after the filter.
                    radiance += float3(.019,.032,.041) * edgeTrace * outside * (.36+.64*grazing)
                                * lerp(1.0,.16,saturate(_GroveFilm.z));
                    radiance = AwakeShoulder(radiance,.63,cover ? 1.18 : .86);
                }
                if (awake)
                {
                    // A thin polished laminate edge, absent on the uncoated
                    // luminaire covers. Apply exactly once, in the additive layer.
                    radiance += float3(.032,.061,.074) * edgeTrace * outside * (.55 + .45 * grazing);
                    // Preserve the transmitted cabin and the projector core:
                    // only the additive reflection gets a highlight shoulder.
                    float closeUp = _AwakeShot == 3.0 ? 1.0 : 0.0;
                    float knee = cover ? .32 : lerp(.24,.118,closeUp);
                    float span = cover ? .76 : lerp(.61,.343,closeUp);
                    radiance = AwakeShoulder(radiance,knee,span);
                }
                float opacity = 1.0 - dot(passRGB,float3(.2126,.7152,.0722));
                // The single-pass prefab path uses premultiplied alpha and the same
                // optical density. Procedural glass uses additive RGB at this stage.
                return half4(radiance,opacity);
            }
            ENDHLSL
        }
    }
    FallBack Off
}
