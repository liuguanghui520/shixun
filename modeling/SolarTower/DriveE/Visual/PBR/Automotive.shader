Shader "CarTwin/Automotive"
{
    Properties
    {
        [MainTexture] _BaseMap ("Albedo", 2D) = "white" {}
        [MainColor] _BaseColor ("Colour", Color) = (.08, .38, .8, 1)
        _Metallic ("Metallic", Range(0,1)) = .58
        _Smoothness ("Base smoothness", Range(0,1)) = .73
        _Coat ("Clear coat", Range(0,1)) = 1
        _CoatSmoothness ("Coat smoothness", Range(0,1)) = .94
        _Flakes ("Metal flakes", Range(0,1)) = .3
        _Reflectance ("Studio specular intensity", Range(0,3)) = 1
        [HideInInspector] _Cull ("Cull", Float) = 2
        [HideInInspector] _AwakeBezel ("Front surround batch", Float) = 0
        [HideInInspector] _DriveERear ("Rear lens layout, reverse, flash side", Vector) = (0,0,0,0)
    }
    SubShader
    {
        Tags { "RenderType"="Opaque" "Queue"="Geometry" "RenderPipeline"="UniversalPipeline" }
        HLSLINCLUDE
        #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
        CBUFFER_START(UnityPerMaterial)
            float4 _BaseMap_ST;
            float4 _BaseMap_TexelSize;
            half4 _BaseColor;
            half _Metallic, _Smoothness, _Coat, _CoatSmoothness;
            half _Flakes, _Reflectance, _Cull, _AwakeBezel;
            float4 _DriveERear;
        CBUFFER_END
        ENDHLSL
        Pass
        {
            Name "FinishForward"
            Tags { "LightMode"="UniversalForward" }
            Cull [_Cull]
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex FinishVertex
            #pragma fragment FinishFragment
            #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
            #pragma multi_compile _ _ADDITIONAL_LIGHTS
            #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
            #define _CLEARCOAT 1
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            #ifndef CAR_GROVE_FILM
            #define CAR_GROVE_FILM
            float4 _GroveFilm; // quality tier, probe capture, night, reserved
            #endif
            #include "HeliosAir.hlsl"
    #include "SolsticeGI.hlsl"
    #include "SolsticeLights.hlsl"
            #include "HeliosEnv.hlsl"
            #include "AutumnReflections.hlsl"
            #include "AwakeLighting.hlsl"
            #include "DriveEVisualRear.hlsl"

            TEXTURE2D(_BaseMap); SAMPLER(sampler_BaseMap);
            TEXTURECUBE(_CarStudioEnvironment); SAMPLER(sampler_CarStudioEnvironment);
            // Same world-space light frame for every painted surface, regardless of UV seams.
            float4 _CarLightFrame; // cos(yaw), sin(yaw), environment scale, coat enabled
            float4 _CarLighting;   // night, flake visibility, max cube mip, spare
            float4 _CarQualityFlags; // x: specularAA, y: ao, z: hdrEnv, w: microDetail
            struct Attributes
            {
                float4 positionOS : POSITION;
                float3 normalOS : NORMAL;
                float4 tangentOS : TANGENT;
                half4 color : COLOR;
                float2 uv : TEXCOORD0;
            };
            struct Varyings
            {
                float4 positionCS : SV_POSITION;
                float3 positionWS : TEXCOORD0;
                float3 normalWS : TEXCOORD1;
                float3 positionOS : TEXCOORD2;
                float2 uv : TEXCOORD3;
                half4 tangentWS : TEXCOORD4;
                half4 vcol : TEXCOORD5;
            };
            Varyings FinishVertex(Attributes v)
            {
                Varyings o;
                o.positionOS = v.positionOS.xyz;
                o.positionWS = TransformObjectToWorld(o.positionOS);
                o.positionCS = TransformWorldToHClip(o.positionWS);
                o.normalWS = TransformObjectToWorldNormal(v.normalOS);
                o.uv = TRANSFORM_TEX(v.uv, _BaseMap);
                float3 tWS = TransformObjectToWorldDir(v.tangentOS.xyz);
                o.tangentWS = half4(tWS, v.tangentOS.w * GetOddNegativeScale());
                o.vcol = v.color;
                return o;
            }

            // Stable, object-space flakes. Fade the grain out before it aliases during motion.
            float Grain(float3 pos)
            {
                float3 p = pos * 315.0;
                float footprint = max(length(ddx(p)), length(ddy(p)));
                float fade = 1.0 - smoothstep(.65, 1.95, footprint);
                float3 cell = frac(floor(p) * float3(.11369,.1031,.13787));
                cell += dot(cell, cell.yzx + 19.19);
                float sparkle = frac((cell.x + cell.y) * cell.z);
                return (sparkle * sparkle - .3333) * fade;
            }

            // Kaplanyan & Antonov (2016) slope-variance specular AA using screen-space normal derivatives.
            float FilterSmoothness(float smoothness, float variance, float varianceScale, float threshold)
            {
                float perceptualRoughness = saturate(1.0 - smoothness);
                float alpha = perceptualRoughness * perceptualRoughness;
                float kernelRoughness2 = min(2.0 * varianceScale * variance, threshold);
                float filteredAlpha2 = saturate(alpha * alpha + kernelRoughness2);
                return 1.0 - sqrt(sqrt(filteredAlpha2));
            }

            half3 StudioSample(float3 r, half roughness, bool managed, float3 pos, float3 ray)
            {
                float lod = roughness * (1.7 - .7 * roughness) * _CarLighting.z;
                half3 env = SAMPLE_TEXTURECUBE_LOD(_CarStudioEnvironment, sampler_CarStudioEnvironment, r, lod).rgb;
                // The fallback studio cube has a user yaw. A live capture is
                // already in world space and must follow the real road and sky.
                if(_HeliosActive>.5) env=LocalCanopy(HeliosEnv(pos,ray,roughness),pos,ray,roughness);
                else env=AutumnReflection(env,pos,ray,roughness);
                if (managed && _CarQualityFlags.z < 0.5) env = min(env, 1.0h);
                return env;
            }

            half4 FinishFragment(Varyings i) : SV_Target
            {
                float3 n = SafeNormalize(i.normalWS);
                float3 v = GetWorldSpaceNormalizeViewDir(i.positionWS);
                // Thin, double-sided panels can face either way. Use the visible
                // hemisphere for both lighting and Fresnel, including in the deck pass.
                if (_Cull < .5 && dot(n,v) < 0) n = -n;
                float NoV = saturate(dot(n,v));
                float fresnel = Pow4(1.0 - NoV);
                // Outside CarBridge, use the target project's URP environment probes.
                bool managed = _CarLighting.z > .5;
                bool hasBakedAO = (i.vcol.a > 0.25h && i.vcol.a < 0.75h);
                bool aoEnabled = hasBakedAO && (!managed || _CarQualityFlags.y > 0.5);
                bool microEnabled = !managed || _CarQualityFlags.w > 0.5;
                half ao = aoEnabled ? i.vcol.r : 1.0h;
                half skyVis = aoEnabled ? i.vcol.g : 1.0h;
                half mask = _Coat * (managed ? _CarLightFrame.w : 1.0);
                bool awake = AwakeShotEnabled();
                bool enamel = _Flakes > .001h && _Coat > .5h;
                bool station = _HeliosActive>.5 && !awake;
                bool carbon = _BaseMap_TexelSize.z > 16.0;
                bool grove = !awake && _AutumnActive > .5 && _CarLighting.w > .5;
                half3 pigment = SAMPLE_TEXTURE2D(_BaseMap,sampler_BaseMap,i.uv).rgb * _BaseColor.rgb;
                if ((grove || _HeliosActive>.5) && _GroveFilm.y > .5)
                {
                    // No probe sampling, coat, flake derivatives or local lights
                    // when the subject is visible to a capture camera.
                    Light sun = GetMainLight();
                    half3 ambient = max(SampleSH(n),half3(.012h,.015h,.020h));
                    return half4(pigment * (ambient*ao + sun.color*saturate(dot(n,sun.direction))),1);
                }
                if (grove)
                {
                    microEnabled = microEnabled && _GroveFilm.x > .5;
                    fresnel *= 1.0 - NoV;
                }
                half sparkle = Grain(i.positionOS) * _Flakes * (managed ? _CarLighting.y : 1.0);
                if (awake && enamel) sparkle *= .16h;
                if (grove && enamel) sparkle *= .26h;
                if (station) sparkle *= .26h;
                half3 albedo = pigment * (1.0h + sparkle * .42h);
                half alpha = 1.0h;
                half baseSmoothness = min(.97h,_Smoothness + sparkle * .10h);
                half coatSmoothness = _CoatSmoothness;

                // Keep all screen-space derivatives in unconditional uniform flow for WGSL.
                float3 dndu = ddx(n);
                float3 dndv = ddy(n);
                float2 baseTexSize = max(_BaseMap_TexelSize.zw, float2(1.0, 1.0));
                float2 uvTexel = i.uv * baseTexSize;
                float uvFoot = max(length(ddx(uvTexel)), length(ddy(uvTexel)));
                float3 op = i.positionOS * 46.0;
                float opFoot = max(length(ddx(op)), length(ddy(op)));

                float3 nBase = n;
                float3 nCoat = n;
                if (microEnabled)
                {
                    // 2x2 carbon twill tangent-space relief when a real texture is bound (>16px).
                    if (_BaseMap_TexelSize.z > 16.0)
                    {
                        float carbonFade = 1.0 - smoothstep(0.8, 3.2, uvFoot);
                        if (carbonFade > 0.01)
                        {
                            float3 tRaw = i.tangentWS.xyz;
                            if (dot(tRaw, tRaw) > 1e-4)
                            {
                                float lumC = dot(pigment, half3(0.2126h, 0.7152h, 0.0722h));
                                float lumU = dot(SAMPLE_TEXTURE2D_LOD(_BaseMap, sampler_BaseMap, i.uv + float2(_BaseMap_TexelSize.x * 0.5, 0.0), 0).rgb * _BaseColor.rgb, half3(0.2126h, 0.7152h, 0.0722h));
                                float lumV = dot(SAMPLE_TEXTURE2D_LOD(_BaseMap, sampler_BaseMap, i.uv + float2(0.0, _BaseMap_TexelSize.y * 0.5), 0).rgb * _BaseColor.rgb, half3(0.2126h, 0.7152h, 0.0722h));
                                float invLum = 1.0 / max(lumC, 0.035);
                                float dU = clamp((lumU - lumC) * invLum, -0.6, 0.6);
                                float dV = clamp((lumV - lumC) * invLum, -0.6, 0.6);
                                float3 T = SafeNormalize(tRaw - n * dot(n, tRaw));
                                float3 B = cross(n, T) * i.tangentWS.w;
                                nBase = SafeNormalize(n - (T * dU + B * dV) * (0.22 * carbonFade));
                                float towBias = clamp((lumU - lumV) * invLum, -1.0, 1.0);
                                baseSmoothness = (half)clamp((float)baseSmoothness + towBias * 0.075 * carbonFade, 0.05, 0.97);
                            }
                        }
                    }
                    // Subtle seam-free dual-normal orange-peel strictly on glossy painted clearcoat.
                    if (_Coat > 0.5h && mask > 0.001h)
                    {
                        float opFade = 1.0 - smoothstep(0.35, 1.15, opFoot);
                        if (opFade > 0.001)
                        {
                            float3 g1 = float3(
                                cos(op.x + 0.7 * op.y) * sin(op.z - 0.5 * op.x),
                                cos(op.y + 0.6 * op.z) * sin(op.x + 0.4 * op.y),
                                cos(op.z - 0.5 * op.x) * sin(op.y - 0.6 * op.z));
                            float3 g2 = float3(
                                sin(op.x * 1.73 - op.z * 1.19),
                                sin(op.y * 1.61 + op.x * 1.27),
                                sin(op.z * 1.87 - op.y * 1.13));
                            float3 orange = g1 * 0.65 + g2 * 0.35;
                            if(station) orange=TransformObjectToWorldDir(orange,false);
                            orange -= n * dot(n, orange);
                            nCoat = SafeNormalize(n + orange * ((station?.0082:.0055) * mask * opFade));
                        }
                    }
                }

                if ((awake || (grove && _GroveFilm.x > 1.5 && opFoot < .222) ||
                     (station && _HeliosFrame.y>1.5 && opFoot<.222)) && enamel && microEnabled)
                {
                    // The RS mesh uses metres and unit scale. Filter sub-millimetre
                    // pigment separately from the larger imperfections of the varnish.
                    float footprint = opFoot * (1.0 / 46.0);
                    float fade = 1.0 - smoothstep(.00065, .0021, footprint);
                    float roll = 1.0 - smoothstep(.0017, .0048, footprint);
                    // The moving RS carries the finish, including on a hinged door.
                    float3 grainPos = (grove || station) ? i.positionOS : i.positionWS;
                    float3 q = grainPos * 283.0;
                    float3 slope = float3(AwakeTexture(q), AwakeTexture(q.yzx + 21.41),
                                          AwakeTexture(q.zxy + 6.37));
                    if(station) slope=TransformObjectToWorldDir(slope,false);
                    slope -= n * dot(n, slope);
                    float grain = AwakeTexture(grainPos * 886.0) * fade;
                    albedo *= 1.0h + (half)(grain * .092);
                    baseSmoothness = min(.971h, baseSmoothness + (half)(grain * .049));
                    nBase = SafeNormalize(nBase + slope * (.012 * roll));
                    nCoat = SafeNormalize(nCoat + slope * (.0075 * roll * mask));
                }

                if(station && enamel)
                {
                    // Pearl mica in a neutral substrate. The platelet return
                    // changes hue with incidence but never affects lamp meshes.
                    float edge=1.-NoV;
                    float3 mica=lerp(float3(1.006,1.,.979),float3(.89,.937,1.038),
                                     edge*edge*(.47+.53*skyVis));
                    albedo*=mica*lerp(.936,.986,NoV);
                    fresnel*=edge;
                    float footprint=opFoot*(1./46.);
                    float slopeAA=smoothstep(.0007,.0048,footprint);
                    coatSmoothness=min(coatSmoothness,lerp(.928,.865,slopeAA));
                    baseSmoothness=min(.918,baseSmoothness);
                    // Broad stamped curvature remains visible after the
                    // microscopic orange peel has reached the Nyquist limit.
                    if(microEnabled && footprint<.11 && _HeliosFrame.y>1.5)
                    {
                        float3 p=i.positionOS;
                        float3 roll=float3(sin(17.*p.y+7.*p.x),sin(14.*p.z-5.*p.x),
                                           sin(9.*p.x+7.6*p.y));
                        roll=TransformObjectToWorldDir(roll,false);
                        roll-=dot(roll,n)*n;
                        nCoat=SafeNormalize(nCoat+.0049*roll*(1.-smoothstep(.031,.11,footprint))*mask);
                    }
                }
                if(station && _Metallic>.45h)
                {
                    // Chrome grille facets, mirror stems and axle brightwork.
                    // Integrate the subpixel highlight into the same lobe.
                    float width=smoothstep(.13,1.87,opFoot);
                    baseSmoothness=min(baseSmoothness,lerp(.936,.715,width));
                    coatSmoothness=min(coatSmoothness,lerp(.932,.77,width));
                }
                if (!managed || _CarQualityFlags.x > 0.5 || station)
                {
                    float variance = dot(dndu, dndu) + dot(dndv, dndv);
                    baseSmoothness = (half)FilterSmoothness(baseSmoothness, variance, 0.20, 0.16);
                    coatSmoothness = (half)FilterSmoothness(coatSmoothness, variance, 0.16, 0.10);
                }
                BRDFData baseLayer, varnish;
                InitializeBRDFData(albedo, _Metallic, half3(0,0,0), baseSmoothness, alpha, baseLayer);
                InitializeBRDFDataClearCoat(mask, coatSmoothness, baseLayer, varnish);

                float4 shadowCoord = TransformWorldToShadowCoord(i.positionWS);
                Light main = GetMainLight(shadowCoord);
                main.shadowAttenuation=min(main.shadowAttenuation,HeliosShaft(i.positionWS));
                half3 direct = LightingPhysicallyBased(baseLayer, varnish, main, nBase, v, mask, false);
                #if defined(_ADDITIONAL_LIGHTS)
                uint count = GetAdditionalLightsCount();
                for (uint index = 0u; index < count; ++index) {
                    Light extra = GetAdditionalLight(index, i.positionWS);
                    direct += LightingPhysicallyBased(baseLayer, varnish, extra, nBase, v, mask, false);
                }
                #endif

                float3 r = reflect(-v, nBase);
                float3 rCoat = reflect(-v, nCoat);
                float3 worldRay = r, worldCoat = rCoat;
                half effAO = lerp(ao, ao * (0.35h + 0.65h * skyVis), saturate((half)r.y));
                if (managed) {
                    r.xz = float2(r.x*_CarLightFrame.x - r.z*_CarLightFrame.y,
                                  r.z*_CarLightFrame.x + r.x*_CarLightFrame.y);
                    rCoat.xz = float2(rCoat.x*_CarLightFrame.x - rCoat.z*_CarLightFrame.y,
                                      rCoat.z*_CarLightFrame.x + rCoat.x*_CarLightFrame.y);
                }
                half3 irradiance = max(SampleSH(nBase),half3(.02h,.024h,.032h));
                float bodyOcc=1.;
                if(_HeliosActive>.5)irradiance=SolsticeBounce(i.positionWS,nBase,v,baseLayer.perceptualRoughness,bodyOcc);
                half3 diffuse = irradiance * baseLayer.diffuse * lerp(.56h,1.0h,saturate(nBase.y*.5h+.5h));
                if (aoEnabled)
                {
                    // Jimenez et al. (2016) multi-bounce color-preserving diffuse AO.
                    half3 a = 2.0404h * albedo - 0.3324h;
                    half3 b = -4.7951h * albedo + 0.6417h;
                    half3 c = 2.7552h * albedo + 0.6903h;
                    half3 multiBounceAO = max(half3(ao, ao, ao), ((ao * a + b) * ao + c) * ao);
                    diffuse *= multiBounceAO;
                }
                half3 specular = 0;
                if (!managed || _CarLightFrame.z > .001) {
                    half specOcc = 1.0h;
                    half coatOcc = 1.0h;
                    if (aoEnabled)
                    {
                        // Lagarde & de Rousiers microsurface specular occlusion.
                        specOcc = saturate(pow(max(NoV + effAO, 1e-4h), exp2(-16.0h * baseLayer.roughness - 1.0h)) - 1.0h + effAO);
                        coatOcc = saturate(pow(max(NoV + effAO, 1e-4h), exp2(-16.0h * varnish.roughness - 1.0h)) - 1.0h + effAO);
                    }
                    half3 broad = managed ? StudioSample(r, baseLayer.perceptualRoughness, managed,i.positionWS,(grove || _HeliosActive>.5) ? worldRay : r)
                        : GlossyEnvironmentReflection(r,i.positionWS,baseLayer.perceptualRoughness,1.0h);
                    specular = broad * specOcc * EnvironmentBRDFSpecular(baseLayer, fresnel);
                    if (mask > .001h) {
                        half3 sharp = broad;
                        if (!grove || _GroveFilm.x > .5)
                            sharp = managed ? StudioSample(rCoat, varnish.perceptualRoughness, managed,i.positionWS,(grove || _HeliosActive>.5) ? worldCoat : rCoat)
                                : GlossyEnvironmentReflection(rCoat,i.positionWS,varnish.perceptualRoughness,1.0h);
                        half outer = mask * (.04h + .96h * fresnel);
                        specular = specular * (1.0h - outer) + sharp * coatOcc * outer;
                        diffuse *= 1.0h - outer;
                    }
                    specular *= _Reflectance * (managed ? _CarLightFrame.z : 1.0);
                }
                // Compress only extreme punctual highlights before the camera's bloom prefilter.
                half3 body = direct / (1.0h + direct * .065h) + diffuse;
                half3 lit = body + specular * bodyOcc;
                if(station && enamel)
                {
                    // Preserve chroma in large sunlit panels. The sharp
                    // environment reflection remains outside the shoulder.
                    float3 painted=AwakeShoulder((float3)body,.765,1.61);
                    float rim=1.-smoothstep(.06,.63,NoV);
                    float3 pearl=lerp(float3(.963,.995,1.056),float3(.897,.986,1.099),rim);
                    float grazing=1.-NoV;
                    float sheen=(1.04+.24*grazing)*(.96+.12*skyVis);
                    float3 highlight=(float3)specular * pearl * bodyOcc*sheen;
                    float band=smoothstep(-.12,.21,worldCoat.y);
                    float3 skySide=lerp(float3(1.038,.988,.931),float3(.916,.969,1.068),band);
                    painted*=lerp(1.,skySide,.57*mask*_HeliosSun.w*saturate(_CarLightFrame.z));
                    lit=painted+AwakeShoulder(highlight,.67,2.16);
                }
                if(station && _Metallic>.45h && !enamel)
                    lit=AwakeShoulder(lit,1.13,lerp(2.17,.97,smoothstep(.26,2.2,opFoot)));
                if (grove && (enamel || carbon))
                {
                    float daylight = 1.0 - saturate(_GroveFilm.z);
                    float up = saturate(.5 + .5*nBase.y);
                    float shade = 1.0 - saturate(dot(nBase,main.direction)) * main.shadowAttenuation;
                    float open = (.18 + .82*ao) * (.32 + .68*skyVis);
                    float reach = open * (.23 + .77*shade) * lerp(.135,1.0,daylight);
                    // Low-angle leaf litter and cool skylight fill the shadow
                    // side through the pigment. No fixed lift on black cavities.
                    float3 bounce = lerp(float3(.127,.081,.044),float3(.081,.108,.142),up);
                    float3 base = (float3)body + (float3)pigment * bounce * reach;
                    float3 reflected = (float3)specular;
                    float grazing = 1.0 - smoothstep(.035,.48,NoV);
                    if (carbon)
                    {
                        // A faint resin sheen remains where the captured canopy
                        // is very dark. Preserve the weave's directional relief.
                        float sheen = reach * (.29 + .71*up) * min(1.0,_CarLightFrame.z);
                        reflected += float3(.010,.013,.017) * sheen * (1.0 + .68*grazing);
                        reflected = AwakeShoulder(reflected,.163,.47);
                    }
                    else
                    {
                        // Protect paint chroma independently of the white lobe.
                        // Small sun glints retain more headroom than the sky.
                        reflected = AwakeShoulder(reflected,lerp(.38,.22,grazing),lerp(.78,.56,grazing));
                    }
                    lit = (half3)(AwakeShoulder(base,1.32,1.8) + reflected);
                }
                if (awake)
                {
                    // Reflect one finite rig consistently across paint, twill and
                    // the metal surround. Environmental maps may have their own yaw.
                    float3 eyeRay = reflect(-v, nCoat);
                    float rough = enamel ? varnish.perceptualRoughness : baseLayer.perceptualRoughness;
                    float2 rail = AwakeRail(i.positionWS, nBase, eyeRay, rough);
                    float reflected = (managed ? min(_CarLightFrame.z, 1.6) : 1.0) * effAO;
                    float3 boxes = AwakeBoxes(i.positionWS, eyeRay, rough);
                    float3 surface = (float3)lit;
                    float grazing = 1.0 - smoothstep(.065, .55, NoV);
                    float closeUp = _AwakeShot == 3.0 ? 1.0 : 0.0;
                    float3 strip = float3(.81,.922,1.0);
                    if (enamel)
                    {
                        float clear = (.039 + .58 * fresnel) * mask * reflected;
                        float3 rim = boxes * clear;
                        float3 bounce = float3(1.0,.93,.88) * (float3)pigment;
                        float side = saturate(-nBase.x * .7 + nBase.y * .35 + .19);
                        // Roll off the white coat separately, so a large grazing
                        // softbox never turns the underlying scarlet into silver.
                        float knee = lerp(.63, .28, grazing) * (1.0 - .32 * closeUp);
                        float span = lerp(1.14, .58, grazing) * (1.0 - .34 * closeUp);
                        surface = (float3)body + AwakeShoulder((float3)specular + rim, knee, span);
                        surface += bounce * ((.027 + .087 * side) * skyVis * ao + rail.x * .38);
                        surface += strip * (.043*rail.x + rail.y*(.137 + .26*fresnel)) * mask * effAO;
                    }
                    else if (carbon)
                    {
                        float3 weaveRay = reflect(-v, nBase);
                        float2 woven = AwakeRail(i.positionWS, nBase, weaveRay, rough);
                        float3 resin = (float3)specular + boxes * (.026 + .097*fresnel) * reflected;
                        // The hood and lower splitter use the same twill. Limit the
                        // broad image of the ceiling, keep the gloss of its fibres.
                        float polar = saturate(.76*grazing + .49*closeUp);
                        surface = (float3)body + AwakeShoulder(resin,lerp(.48,.114,polar),lerp(.92,.304,polar));
                        surface += (float3)pigment * (.10 + .72 * woven.x) * ao;
                        surface += strip * (.074*woven.x + .145*woven.y + .046*rail.y) * (.31 + .69*effAO);
                    }
                    else
                    {
                        // The vertical graphite rods share a draw with the frame.
                        // Horizontal satin slats and the recessed black intake use
                        // separate finishes. Let their reflectance and AO differ.
                        float visibility = saturate(1.84 * _Reflectance) * (.23 + .77*effAO);
                        float3 grille = strip * ((.041 + .066*_Metallic) * rail.x
                                              + (.095 + .175*_Metallic) * rail.y) * visibility;
                        if (_AwakeBezel > .5h)
                        {
                            float surround = AwakeRim(i.positionWS);
                            float bevel = 1.0 - saturate(n.z);
                            float3 sheen = strip * (.30 * rail.x + .76 * rail.y);
                            float3 graphite = surface * .78 + float3(.017,.021,.027) * (1.0 + bevel);
                            graphite += boxes * .12 * reflected + sheen * (.83 + .36 * bevel);
                            surface = lerp(surface + grille, graphite / (1.0 + graphite * .84), surround);
                        }
                        else surface += grille;
                    }
                    // A common shoulder in linear light keeps the saturated red
                    // intact when the key and a strip coincide, before ACES.
                    if (enamel || carbon)
                    {
                        float peak = max(surface.r, max(surface.g, surface.b));
                        float excess = max(0.0, peak - 1.45);
                        surface *= (1.45 + excess / (1.0 + .56 * excess)) / max(1.45, peak);
                    }
                    lit = (half3)surface;
                }
                if(_HeliosActive>.5)lit+=SolsticeTaskLight(i.positionWS,nBase,v,baseLayer.diffuse,baseLayer.perceptualRoughness);
                UNITY_BRANCH if(station && _DriveERear.x>.5)
                    lit+=DERearRadiance(i.positionOS,NoV,_DriveERear);
                return half4(max(lit,0.0h),1.0h);
            }
            ENDHLSL
        }
        Pass
        {
            Name "ShadowCaster"
            Tags { "LightMode"="ShadowCaster" }
            ZWrite On ZTest LEqual ColorMask 0 Cull [_Cull]
            HLSLPROGRAM
            #pragma target 3.5
            #pragma vertex Cast
            #pragma fragment DepthOnly
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
            float3 _LightDirection;
            float4 Cast(float3 positionOS:POSITION, float3 normalOS:NORMAL) : SV_POSITION
            {
                float3 p = TransformObjectToWorld(positionOS);
                float3 n = TransformObjectToWorldNormal(normalOS);
                float4 clipPos = TransformWorldToHClip(ApplyShadowBias(p,n,_LightDirection));
                #if UNITY_REVERSED_Z
                clipPos.z = min(clipPos.z,clipPos.w*UNITY_NEAR_CLIP_VALUE);
                #else
                clipPos.z = max(clipPos.z,clipPos.w*UNITY_NEAR_CLIP_VALUE);
                #endif
                return clipPos;
            }
            half4 DepthOnly() : SV_Target { return 0; }
            ENDHLSL
        }
    }
    FallBack "Universal Render Pipeline/Lit"
}
