Shader "CarTwin/WorksPBR" {
Properties {
    [NoScaleOffset]_Coat("Industrial base surfaces",2DArray)=""{}
    [NoScaleOffset]_Etch("Normal",2DArray)=""{}
    [NoScaleOffset]_Packed("AO Roughness Metal",2DArray)=""{}
    _Night("Night",Float)=0
    [HideInInspector]_RepairSignals("Repair phase", Vector)=(0,0,0,0)
    [HideInInspector]_CinemaTip("Tip relative to socket",Vector)=(0,0,-1,0)
    [HideInInspector]_Cull("Culling",Float)=2
}
SubShader { Tags { "RenderPipeline"="UniversalPipeline" "RenderType"="Opaque" "Queue"="Geometry" }
 Pass {
    Tags {"LightMode"="UniversalForward"}
    Cull Back
    HLSLPROGRAM
    #pragma target 3.5
    #pragma require 2darray
    #pragma vertex Vert
    #pragma fragment Frag
    #pragma multi_compile_instancing
    #pragma multi_compile _ _MAIN_LIGHT_SHADOWS _MAIN_LIGHT_SHADOWS_CASCADE
    #pragma multi_compile_fragment _ _SHADOWS_SOFT _SHADOWS_SOFT_LOW _SHADOWS_SOFT_MEDIUM _SHADOWS_SOFT_HIGH
    #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Lighting.hlsl"
    #include "Packages/com.unity.render-pipelines.core/ShaderLibrary/Color.hlsl"
    #include "HeliosAir.hlsl"
    #include "DriveDBay.hlsl"
    
    #include "SolsticeLights.hlsl"
    #include "HeliosEnv.hlsl"
    #include "HeliosShadow.hlsl"
    #include "SolsticeGI.hlsl"
    #include "HeliosFlux.hlsl"
    #include "HeliosMirror.hlsl"
    #include "HeliosDust.hlsl"
    #include "SolsticeFinish.hlsl"
    #include "CinemaContactWorks.hlsl"
    #include "DriveEVisualSocket.hlsl"
    TEXTURE2D_ARRAY(_Coat); SAMPLER(sampler_Coat);
    TEXTURE2D_ARRAY(_Etch);
    TEXTURE2D_ARRAY(_Packed);
    float _Night;
    float4 _RepairSignals;
    float4 _CinemaTip;
    struct Input { float3 pos:POSITION; float3 n:NORMAL; float4 c:COLOR; float2 uv:TEXCOORD0; float4 m:TEXCOORD1; UNITY_VERTEX_INPUT_INSTANCE_ID };
    struct Pixel { float4 pos:SV_POSITION; float3 w:TEXCOORD0; float3 n:TEXCOORD1; float4 c:TEXCOORD2; float2 uv:TEXCOORD3; float4 m:TEXCOORD4; };
    Pixel Vert(Input i) {
        UNITY_SETUP_INSTANCE_ID(i);
        Pixel o;
        o.w=TransformObjectToWorld(i.pos); o.pos=TransformWorldToHClip(o.w);
        // Resolve physical 8 mm L1 slits only when smaller than the sample
        // footprint. No change to mesh, pose, real reflecting plane, depth
        // caster or tracking. L0 keeps its rounded corners, L2 has one quad.
        UNITY_BRANCH if(abs(i.m.z*255.-10.)<.25 && _HeliosReference<.5 &&
                        _HeliosCapture<.5 && _HeliosMirrorPass<.5)
        {
            float2 offset=(frac(i.uv*4.+.5)-.5)*float2(1.5,1.25);
            float2 edge=abs(offset);
            float2 slit=(1.-step(.00427,edge))*step(.00378,edge);
            float pixelM=2.*abs(o.pos.w)/max(1.,_ScaledScreenParams.y*abs(UNITY_MATRIX_P._m11));
            float2 span=offset*slit*smoothstep(.0055,.0145,pixelM);
            float3 expanded=i.pos-float3(span.x,0.,span.y);
            o.pos=TransformObjectToHClip(expanded);
            o.uv=i.uv-span/float2(6.,5.);
            o.w=TransformObjectToWorld(expanded);
        }
        else o.uv=i.uv;
        o.n=TransformObjectToWorldNormal(i.n); o.c=float4(SRGBToLinear(i.c.rgb),i.c.a);
        o.m=i.m;
        return o;
    }
    float3 ToneSky(float3 ray,float rough) {
        float y=ray.y;
        float band=smoothstep(-.10-rough*.47,.08+rough*.47,y);
        float3 sky=lerp(float3(.85,.84,.77),float3(.22,.44,.72),saturate(y*1.66));
        float3 earth=lerp(float3(.39,.29,.22),float3(.2,.14,.083),saturate(-y));
        return lerp(earth,sky,band);
    }
    // ServiceRig 11/12. Work in mm from the cyan pilot's steel seating plane,
    // with positive depth pointing out of the door. Reuse the single BRDF,
    // probe and task-light evaluation below for both glass and rolled metal.
    // Return optical coverage and the diffuser's scalar transmission.
    float2 CinemaPilot(float3 w,float3 gn,float role,float2 code,float pitchM,float dist,
                       inout float3 n,inout float3 base,inout float ao,inout float m,inout float r)
    {
        float3 p=(w-(DDRepair+float3(-.014,1.618,-.338)))*float3(1000.,1000.,-1000.);
        UNITY_BRANCH if(abs(p.y)>14.21 || p.x< -54.21 || p.x>50.06 || p.z<-.05 || p.z>9.)
            return float2(0.,1.);
        bool mainCap=p.x< -20.;
        bool dark=p.x>20.;
        p.x+=mainCap ? 40. : dark ? -40. : 0.;
        float rho=length(p.xy);
        // Check the packed metal / roughness bytes as well as material role.
        // The original green pilot inside the 64-sided cover stays excluded.
        float2 spec=code*255.;
        bool optic=mainCap ? (role==17. && p.z>7.06 && rho<11.16) :
            (rho<7.06 && p.z>1.94 && p.z<5.06 && spec.x<.5 &&
             (dark ? (role==0. && abs(spec.y-113.)<.5) : (role==9. && abs(spec.y-47.)<.5)));
        bool trim=mainCap ? ((role==15. || role==16.) && rho>11.43 &&
            rho<14.21 && p.z>.59 && p.z<7.29 && (p.z<2.46 || rho<13.78)) :
            (role==2. && abs(spec.x-250.)<.5 && abs(spec.y-86.)<.5 && rho<10.06 && p.z<2.06);
        UNITY_BRANCH if(!optic && !trim)return float2(0.,1.);

        float px=max(.052,pitchM*1000.);
        float weight=_RepairSignals.x*(1.-smoothstep(.46,1.25,px))*(1.-smoothstep(1.4,4.,dist));
        float2 radial=p.xy/max(.001,rho);
        float transmit=1.;
        float3 surf;
        float3 body;
        float rough,metal,occlusion;
        UNITY_BRANCH if(optic)
        {
            float radius=mainCap ? 11.1 : 7.;
            float u=saturate(rho/radius);
            float shoulder=smoothstep(.63,.976,u);
            float face=mainCap ? 1. : saturate(-gn.z);
            // The cap has a shallow polished crown and a steeper rolled lip.
            // The two short extrusions retain their actual 3 mm side wall.
            float tilt=lerp(.995,.392*u+.47*shoulder,face);
            surf=float3(radial*tilt,-sqrt(saturate(1.-tilt*tilt)));
            float seal=smoothstep(radius*.865-.38*px,radius*.967+.09*px,rho);
            float lip=saturate(1.-abs(rho-.823*radius)/(.26+px*.62));
            lip*=.26/(.26+px*.62);
            float core=1.-u*u;
            float diffusion=(.411+.728*core*core+.139*lip)*(1.-.925*seal);
            transmit=diffusion*(mainCap ? 1. : 1.68);
            float3 resin=mainCap ? .012*lerp(float3(1.,.31,.044),float3(.062,1.,.31),_RepairSignals.y)
                                 : (dark ? float3(.0065,.010,.014) : base*.106);
            body=lerp(resin,float3(.014,.020,.025),seal*.72);
            rough=(dark ? .354 : .291)+.117*seal-.052*lip+.034*shoulder;
            metal=0.;
            occlusion=1.-.62*seal;
        }
        else if(mainCap)
        {
            // Keep the existing machined bezel and its 0.25 mm wire profile.
            float wire=1.-smoothstep(.20,.34+px*.36,abs(rho-11.80));
            float side=smoothstep(.68,1.36,p.z)*(1.-smoothstep(2.23,2.51,p.z));
            surf=n;
            body=base*(.75+.17*wire-.20*side);
            rough=.34-.081*wire+.074*side;
            metal=m;
            occlusion=.78+.22*smoothstep(.61,1.27,p.z);
        }
        else
        {
            // Both polished edges are wholly inside the 14-gon's 9.749 mm
            // apothem. Its exposed outside wall is the dark compression seal.
            float face=saturate(-gn.z);
            float inner=smoothstep(7.05-.27*px,7.69+.36*px,rho);
            float outer=smoothstep(9.08-.39*px,9.68+.13*px,rho);
            float band=inner*(1.-outer)*face;
            float groove=saturate(1.-abs(rho-8.84)/(.16+.70*px))*.16/(.16+.70*px);
            float tilt=lerp(.997,clamp((rho-8.37)*.67,-.79,.87),face);
            surf=float3(radial*tilt,-sqrt(saturate(1.-tilt*tilt)));
            body=lerp(float3(.019,.027,.034),base*(.86-.39*groove),band);
            rough=.50-.225*band+.10*groove;
            metal=m*band;
            occlusion=lerp(.39,.75,smoothstep(.06,1.87,p.z))+.25*band;
        }
        n=SafeNormalize(lerp(n,surf,weight));
        base=lerp(base,body,weight);
        ao*=lerp(1.,occlusion,weight);
        m=lerp(m,metal,weight);
        r=lerp(r,rough,weight);
        return float2(weight,transmit);
    }
    half4 Frag(Pixel i):SV_Target{
        float3 N=SafeNormalize(i.n),V=GetWorldSpaceNormalizeViewDir(i.w);
        float dist=distance(_WorldSpaceCameraPos,i.w);
        float ndv=saturate(dot(N,V));
        float3 dpdx=ddx(i.w),dpdy=ddy(i.w); float2 dx=ddx(i.uv),dy=ddy(i.uv);
        float3 dn0=ddx(N),dn1=ddy(N);
        float curvature=dot(dn0,dn0)+dot(dn1,dn1);
        float materialIndex=round(i.m.z*255.);
        float pitchM=2.*dist/max(1.,abs(UNITY_MATRIX_P._m11)*_ScaledScreenParams.y);
        // All dimensions and the material code come from the station island.
        // The insulated silver covers share role 2 with naked mill stock.
        bool islandStock=i.w.x> -61. && i.w.x<62.9 && i.w.z>48.8 && i.w.z<101.1 && i.w.y<22.;
        bool rolled=islandStock && materialIndex==2. && abs(i.m.x-.67843)<.002 &&
                    abs(i.m.y-.38039)<.002 && _HeliosFrame.y>1.5 && _HeliosCapture<.5;
        float barrel=0.;
        UNITY_BRANCH if(rolled && _HeliosReference<.5 && pitchM<.135 && dist<250.)
            barrel=SF05Barrel(i.w,N,pitchM,N);
        float amount=1.-smoothstep(26.,95.,dist);
        float3 base=i.c.rgb;
        float a=i.c.a,m=i.m.x,r=i.m.y;
        float sliceIndex=materialIndex>=12.?materialIndex-6.:materialIndex;
        if((materialIndex<5.5 || (materialIndex>=12. && materialIndex<17.)) && amount>.0){
            float3 tint=SAMPLE_TEXTURE2D_ARRAY_GRAD(_Coat,sampler_Coat,i.uv,sliceIndex,dx,dy).rgb;
            float3 etched=SAMPLE_TEXTURE2D_ARRAY_GRAD(_Etch,sampler_Coat,i.uv,sliceIndex,dx,dy).rgb;
            float3 packTex=SAMPLE_TEXTURE2D_ARRAY_GRAD(_Packed,sampler_Coat,i.uv,sliceIndex,dx,dy).rgb;
            base*=lerp(float3(1,1,1),tint,amount);
            packTex=lerp(float3(1,1,1),packTex,amount);
            a*=packTex.r;m*=packTex.b;r*=packTex.g;
            float signUV=sign(dx.x*dy.y-dx.y*dy.x);
            float3 T=SafeNormalize(dpdx*dy.y-dpdy*dx.y)*signUV;
            float3 B=SafeNormalize(dpdy*dx.x-dpdx*dy.x)*signUV;
            float2 bump=(etched.xy*2.-1.)*(amount*i.m.w);
            N=SafeNormalize(N*max(.45,etched.z*2.-1.)+bump.x*T+bump.y*B);
        }
        float coating=0.;
        if(_HeliosReference<.5){
            SolsticeCoat(i.w,SafeNormalize(i.n),V,i.uv,materialIndex,dist,N,base,a,m,r,coating);
            ndv=saturate(dot(N,V));
        }
        r=clamp(r,.125,1.);
        Light sun=GetMainLight(TransformWorldToShadowCoord(i.w));
        float coverage=HeliosVisibility(i.w,SafeNormalize(i.n),sun.shadowAttenuation,dist);
        // Diagnostic day pass: the former station BRDF, with the new
        // contact and far caster visibility. No plate capture or sky LUT.
        UNITY_BRANCH if (_HeliosReference>.5) {
            float3 H=SafeNormalize(V+sun.direction);
            float nl=saturate(dot(N,sun.direction));
            float nh=saturate(dot(N,H)),lh=saturate(dot(sun.direction,H));
            float3 F0=lerp(float3(.04,.04,.04),base,m);
            float3 F=F0+(1.-F0)*pow(1.-lh,5.);
            float alpha=max(.035,r*r);
            float A=alpha*alpha;
            float div=nh*nh*(A-1.)+1.;
            float D=A/(div*div*3.141593+.000001);
            float vis=.5/max(.0001,nl*(ndv*(1.-alpha)+alpha)+ndv*(nl*(1.-alpha)+alpha));
            float3 specular=F*min(D*vis,23.);
            float3 light=sun.color*nl*coverage;
            float3 lit=(base*(1.-m)*.53+specular)*light;
            float3 refl=reflect(-V,N);
            float3 Fresnel=F0+(max(1.-r,F0)-F0)*pow(1.-ndv,5.);
            float3 sky=ToneSky(refl,r);
            float3 diffuse=lerp(float3(.27,.205,.15),float3(.55,.65,.81),.5+.5*N.y);
            float3 env=base*(1.-m)*diffuse+sky*Fresnel*(1.-.56*r);
            if(materialIndex==7.){
                // Dark heat-control glazing with interior blind silhouettes and warm local light.
                float sill=smoothstep(.72,1.14,i.w.y)*(1.-smoothstep(2.55,3.60,i.w.y));
                float blind=.74+.12*sin(i.w.y*67.+V.y*6.);
                float interior=sill*blind*(.55+.25*cos(i.w.x*2.38+i.w.z*1.18));
                env+=lerp(sky*.157,float3(1.,.64,.295)*interior*1.9,_Night);
            }
            float3 col=lit+env*a*lerp(1.,.215,_Night);
            if(materialIndex==8.)col+=base*lerp(1.1,3.25,_Night);
            if(materialIndex==9.)col+=base*lerp(.78,1.38,_Night);
            if(materialIndex==10.){
                // Facet edges are real gaps on the two nearer models. Fade the analytic joint before undersampling.
                float2 grad=(abs(dx)+abs(dy))*4.;
                float2 edge=abs(frac(i.uv*4.+.5)-.5);
                float2 seamLight=saturate(1.-edge/max(.005,grad)) * saturate(.006/max(grad,.001));
                float joint=max(seamLight.x,seamLight.y)*smoothstep(30.,55.,dist);
                float3 ray=refl;
                float y=saturate(ray.y);
                float3 dome=lerp(float3(.068,.213,.412),float3(.57,.77,.98),exp2(-4.2*y));
                dome=lerp(dome,float3(.68,.64,.596),exp2(-14.*y));
                float3 ground=lerp(float3(.44,.34,.219),float3(.16,.117,.084),saturate(-ray.y*2.));
                float3 silver=lerp(ground,dome,smoothstep(-.045,.02,ray.y));
                float airmass=pow(saturate(dot(ray,sun.direction)),14.);
                silver+=float3(.53,.47,.39)*airmass;
                float t=-dot(i.w.xz,ray.xz)/max(dot(ray.xz,ray.xz),.00001);
                float3 hit=i.w+t*ray;
                float tower=(1.-smoothstep(7.,10.,length(hit.xz)))*step(0.,t)*step(0.,hit.y)*step(hit.y,247.);
                silver=lerp(silver,float3(.44,.437,.403)+float3(2.,1.6,1.1)*step(223.,hit.y)*step(hit.y,241.),tower);
                float shine=pow(saturate(dot(ray,sun.direction)),1750.);
                float3 shineCol=shine*float3(5.5,4.8,3.4)*coverage;
                float3 mirror=silver*float3(.91,.973,.995)+float3(.04,.043,.054)+shineCol;
                col=mirror*lerp(float3(1.,1.,1.),float3(.105,.142,.22),_Night)*(1.-.86*joint);
            }
            if(materialIndex==11.){
                float2 xy=i.w.xz;
                float theta=atan2(xy.y,xy.x);
                float slit=abs(frac(theta*(24./6.2831853)+.5)-.5);
                float joints=smoothstep(.006,.028,slit);
                float flux=saturate(1.-pow(abs(i.w.y-232.)/10.,3.));
                float tube=lerp(.7+.3*ndv,1.,smoothstep(100.,510.,dist));
                float3 hot=float3(1.,.822,.53)*(.67+2.35*flux)*tube*lerp(1.,.37*(1.-joints)+joints,amount);
                col=lerp(hot,col,_Night);
            }
            // A soft, cool wrist light and an illuminated indicator on the physical cabinet.
            if(materialIndex>=12. && materialIndex<17.){
                float3 stripe=lerp(float3(.58,.77,1.),float3(1.,.865,.692),saturate(N.y+.3));
                float rim=pow(1.-saturate(dot(N,V)),3.);
                float soft=pow(saturate(dot(N,normalize(float3(.68,.54,-.73)))),4.);
                // Broad sky highlight and reflected dark ground on rolled steel and trim.
                float horizon=smoothstep(-.20-r*.39,.09+r*.25,refl.y);
                float mask=pow(saturate(dot(refl,normalize(float3(-.56,.54,-.66)))),11./max(.27,r));
                float ridge=exp2(-abs(refl.y-.32)*14./(.8+r));
                float weight=lerp(1.,.25,_Night)*a*(1.-r);
                col*=1.-weight*.33*(1.-horizon)*m;
                col+=weight*Fresnel*stripe*(1.15*mask+.58*ridge);
                col+=a*stripe*(.095*soft+.11*rim+.12*Fresnel)*lerp(1.,.4,_Night);
            }
            float3 localLock=i.w-DDSocket;
            float focus=_RepairSignals.x;
            if(focus>0. && abs(localLock.z)<.35 && dot(localLock.xy,localLock.xy)<.42){
                float seam=localLock.y-.146*cos((_RepairSignals.w-9.3)*3.5);
                float scan=exp2(-19500.*seam*seam)*exp2(-28.*dot(localLock.xy,localLock.xy));
                float3 lampDelta=localLock-float3(-.193,-.028,-.005);
                float glow=exp2(-1280.*dot(lampDelta,lampDelta));
                col+=glow*lerp(float3(.23,.046,.009),float3(.01,.31,.075),_RepairSignals.y);
                col+=focus*.49*a*base*exp2(-13.*dot(localLock,localLock));
                col+=float3(.018,.68,.83)*scan*_RepairSignals.z*(1.-smoothstep(.006,.032,abs(localLock.z)));
            }
            if(materialIndex==17.)col=lerp(float3(2.6,.48,.032),float3(.045,2.6,.50),_RepairSignals.y)*(.7+.3*ndv);
            if(materialIndex==18.)col=lerp(base*.41,base*float3(1.1,1.85,1.93),focus);
            if(materialIndex==19.)col+=base*.88;
            float haze=1.-exp(-max(0.,dist-22.)*.00053/(1.+.0032*max(0.,_WorldSpaceCameraPos.y)));
            col=lerp(col,lerp(float3(.59,.53,.448),float3(.038,.068,.126),_Night),haze);
            return half4(col,1.);
        }
        UNITY_BRANCH if(materialIndex==10.){
            float3 silver=HeliosSilver(i.w,N,V,i.uv,coverage,dist);
            return half4(HeliosHaze(silver,i.w),1.);
        }
        UNITY_BRANCH if(materialIndex==11. && _Night<.5){
            float3 receiver=HeliosReceiver(i.w,N,V,i.uv,dist);
            return half4(HeliosHaze(receiver,i.w),1.);
        }
        float2 pilot=float2(0.,1.);
        UNITY_BRANCH if(_RepairSignals.x>0. && dist<4. && pitchM<.00125 && _HeliosFrame.y>1.5 &&
                        _HeliosCapture<.5 && _HeliosMirrorPass<.5)
        {
            pilot=CinemaPilot(i.w,i.n,materialIndex,i.m.xy,pitchM,dist,N,base,a,m,r);
            ndv=saturate(dot(N,V));
        }
        float workResponse=1.;
        UNITY_BRANCH if(_RepairSignals.x>.001 && (materialIndex==15. || materialIndex==16.) &&
                        dist<4. && pitchM<.00115 && _HeliosCapture<.5 && _HeliosMirrorPass<.5)
        {
            workResponse=DESocketFinish(i.w-DDSocket,_CinemaTip,_RepairSignals.x,
                _RepairSignals.y,pitchM,SafeNormalize(i.n),N,r);
            ndv=saturate(dot(N,V));
        }
        // Do not modify the imported building glass AO, diagnostic pass,
        // safety indicators or mirror and receiver branches. The slope
        // covariance broadens the normalized NDF rather than killing glints.
        float opticalAA=min(.043,.185*curvature);
        bool metalSurface=materialIndex==1. || materialIndex==2. ||
                          materialIndex==15. || materialIndex==16.;
        float millwork=smoothstep(.021,.135,pitchM)*(metalSurface?1.:0.);
        // Rolled yellow rail stock in the storage island is 241:174:52,
        // roughness 98/255. Preserve that pigment and its true contact
        // shadow. Convolve its tiny specular lobe before it breaks into dots.
        bool rail=materialIndex==0. && abs(i.m.y-.38431)<.004 && i.c.r>.78 &&
                  i.c.g>.33 && i.c.g<.51 && i.c.b<.074 &&
                  i.w.z>48.8 && i.w.z<101.1 && abs(i.w.x)<63.;
        float unresolved=smoothstep(.009,.076,pitchM);
        // Keep real planished steel broadening from its actual curvature.
        // The additional confidence floor belongs mostly to tiny screws.
        float sheet=rolled ? (1.-smoothstep(.082,.148,pitchM)) : 0.;
        float polish=max(barrel*.88,sheet*.59);
        if(rail) opticalAA+=unresolved*.093;
        if(metalSurface && materialIndex<3.)
            opticalAA+=max(0.,.046-r*r*r*r)*unresolved*(.69-.41*polish);
        // The normal derivatives of a tiny planar head are zero even when
        // barely sampled. Integrate the unresolved stock into its NDF.
        opticalAA+=millwork*max(0.,.032-r*r*r*r)*(.75-.51*polish);
        bool wristGlass=materialIndex==7. && m<.275;
        if(materialIndex==7.) a=i.c.a;
        if(materialIndex<7. || (materialIndex>=12. && materialIndex<17.) || wristGlass)
            r=sqrt(sqrt(saturate(r*r*r*r+opticalAA)));
        float3 H=SafeNormalize(V+sun.direction);
        float nl=saturate(dot(N,sun.direction));
        float nh=saturate(dot(N,H)),lh=saturate(dot(sun.direction,H));
        float3 F0=lerp(float3(.04,.04,.04),base,m);
        float3 F=F0+(1.-F0)*pow(1.-lh,5.);
        float alpha=max(.035,r*r);
        float A=alpha*alpha;
        float div=nh*nh*(A-1.)+1.;
        // Keep machining attached to the wrist. Preserve the slot, status
        // lamp, original black nitrile, axis markers and insulating rings.
        float3 toolOffset=i.w-DDSocket;
        float tool=0.;
        UNITY_BRANCH if(materialIndex>=12. && materialIndex<17. && materialIndex!=14. && dist<4.)
        {
            float ball=dot(toolOffset,toolOffset);
            tool=_RepairSignals.x*(1.-smoothstep(1.4,4.,dist))*smoothstep(.0009,.0016,ball)
                 *(1.-smoothstep(.057,.108,ball))*(1.-smoothstep(.0012,.0038,pitchM));
        }
        float envR=r;
        // Anisotropic brushed stock. Stretch and squeeze by inverse factors
        // in the two tangent directions, preserving the lobe determinant.
        UNITY_BRANCH if(metalSurface && dist<174. && _HeliosCapture<.5 && _HeliosFrame.y>.5){
            float3 axis=dpdx*dy.y-dpdy*dx.y;
            if(!islandStock && materialIndex<3. && abs(N.y)<.78)axis=float3(-N.z,0.,N.x);
            axis-=dot(axis,N)*N;
            axis*=rsqrt(max(1.e-20,dot(axis,axis)));
            float3 across=cross(N,axis);
            float2 slope=float2(dot(H,axis),dot(H,across));
            float stretch=1.+(materialIndex==1.?.28:.68)*(1.-smoothstep(38.,174.,dist));
            UNITY_BRANCH if(islandStock || tool>.001)
            {
                // U runs around the stock. The short correlation length
                // across the drawn grain makes the reflected lobe wider on V.
                // Project that same covariance onto the view meridian for
                // the existing single prefiltered environment lookup.
                float brush=materialIndex==1. ? .09 : lerp(.51,1.13,polish);
                if(materialIndex>=15.) brush=materialIndex==15. ? 1.04 : .52;
                float clarity=(1.-smoothstep(.049,.136,pitchM))*(1.-smoothstep(98.,174.,dist));
                clarity*=saturate(dot(axis,axis));
                float focus=materialIndex>=15. ? tool : 1.;
                stretch=lerp(stretch,rcp(1.+brush*clarity),focus);
                float2 tilt=float2(dot(V,axis),dot(V,across));
                float cov=dot(tilt*tilt,float2(stretch-1.,rcp(stretch)-1.));
                envR=clamp(r*(1.+.195*focus*cov),.137,1.);
            }
            div+=dot(slope*slope,float2(rcp(stretch)-1.,stretch-1.));
        }
        float D=A/(div*div*3.141593+.000001);
        float vis=.5/max(.0001,nl*(ndv*(1.-alpha)+alpha)+ndv*(nl*(1.-alpha)+alpha));
        float nd=D*vis;
        float rolloff=lerp(.00137,.013,millwork);
        if(materialIndex<3.)rolloff+=unresolved*(rail?.055:.014);
        float3 specular=F*((metalSurface || rail) ? nd*rsqrt(1.+nd*nd*rolloff) : min(nd,23.));
        float3 light=sun.color*nl*coverage;
        float3 lit=(base*(1.-m)*.53+specular)*light;
        float3 refl=reflect(-V,N);
        float3 Fresnel=F0+(max(1.-r,F0)-F0)*pow(1.-ndv,5.);
        float3 sky=HeliosEnv(i.w,refl,envR) * _HeliosFrame.w;
        // Retain detail on brushed steel at raking angles. The DFG fit is
        // evaluated at perceptual roughness; high frequency detail fades first.
        float4 dfg=r*float4(-1.,-.0275,-.572,.022)+float4(1.,.0425,1.04,-.04);
        float specA=min(dfg.x*dfg.x,exp2(-9.28*ndv))*dfg.x+dfg.y;
        float2 ab=float2(-1.04,1.04)*specA+dfg.zw;
        float3 split=max(.0,F0*ab.x+ab.y);
        float3 multi=1.+F0*(rcp(max(.35,ab.x+ab.y))-1.);
        float specOcc;
        float3 diffuse=SolsticeBounce(i.w,N,V,r,specOcc);
        float3 indirect=sky*split*multi*specOcc;
        // Long quads on the cold return have AO sampled mostly at bends.
        // Restore only part of the directional return in the free span.
        // Never lift concrete, diffuse contact, fittings or a blocked ray.
        if(barrel>.001)
        {
            float cone=smoothstep(.36,.86,specOcc)*smoothstep(.29,.69,a);
            indirect*=1.+barrel*cone*min(.39,.58*(1.-a));
        }
        if(tool>.001 && m>.45)
            indirect*=1.+tool*(.11+.14*(1.-ndv));
        SGICinemaExterior(i.w,N,refl,materialIndex,m,nl*coverage,pitchM,a,diffuse,indirect);
        CinemaContactWorks(i.w,N,materialIndex,dist,pitchM,a,_RepairSignals.x,_CinemaTip,diffuse,indirect);
        float3 env=base*(1.-m)*diffuse+indirect;
        if(materialIndex==7.){
            // Dark heat-control glazing with interior blind silhouettes and warm local light.
            float sill=smoothstep(.72,1.14,i.w.y)*(1.-smoothstep(2.55,3.60,i.w.y));
            float blind=.74+.12*sin(i.w.y*67.+V.y*6.);
            float interior=sill*blind*(.55+.25*cos(i.w.x*2.38+i.w.z*1.18));
            env+=lerp(sky*.157,float3(1.,.64,.295)*interior*.57,_Night);
            env=SLGlazing(i.w,N,V,sky,env,dist);
        }
        float3 col=lit+env*a;
        // Only the optical insert has the low-metal blue AR glass encoding.
        // Its reflected colour follows angle while the LED stays role 18.
        if(wristGlass && dist<4.){
            float visibility=(1.-smoothstep(1.3,4.,dist))*saturate(_HeliosFrame.w);
            float3 film=lerp(float3(.32,.68,.82),float3(.73,.46,.88),1.-ndv);
            float rim=pow(1.-ndv,3.);
            col+=visibility*(.061+.27*rim)*sky*film;
        }
        if(materialIndex==8.)col+=base*lerp(1.1,3.25,_Night);
        if(materialIndex==9.)col+=lerp(base,i.c.rgb*pilot.y,pilot.x)*lerp(.78,1.38,_Night);
        // A soft, cool wrist light and an illuminated indicator on the physical cabinet.
        if(materialIndex>=12. && materialIndex<17.){
            float3 stripe=lerp(float3(.58,.77,1.),float3(1.,.865,.692),saturate(N.y+.3));
            float rim=pow(1.-saturate(dot(N,V)),3.);
            float soft=pow(saturate(dot(N,normalize(float3(.68,.54,-.73)))),4.);
            // Broad sky highlight and reflected dark ground on rolled steel and trim.
            float horizon=smoothstep(-.20-r*.39,.09+r*.25,refl.y);
            float mask=pow(saturate(dot(refl,normalize(float3(-.56,.54,-.66)))),11./max(.27,r));
            float ridge=exp2(-abs(refl.y-.32)*14./(.8+r));
            float weight=lerp(1.,.25,_Night)*a*(1.-r);
            col*=1.-weight*.33*(1.-horizon)*m;
            col+=weight*Fresnel*stripe*(1.15*mask+.58*ridge)*(1.-.68*tool);
            col+=a*stripe*(.095*soft+.11*rim+.12*Fresnel)*lerp(1.,.4,_Night)*(1.-.41*tool);
        }
        float3 localLock=i.w-DDSocket;
        float focus=_RepairSignals.x;
        if(focus>0. && abs(localLock.z)<.35 && dot(localLock.xy,localLock.xy)<.42){
            float seam=localLock.y-.146*cos((_RepairSignals.w-9.3)*3.5);
            float scan=exp2(-19500.*seam*seam)*exp2(-28.*dot(localLock.xy,localLock.xy));
            float3 lampDelta=localLock-float3(-.193,-.028,-.005);
            float glow=exp2(-1280.*dot(lampDelta,lampDelta));
            col+=glow*lerp(float3(.23,.046,.009),float3(.01,.31,.075),_RepairSignals.y);
            col+=workResponse*focus*.49*a*base*exp2(-13.*dot(localLock,localLock));
            col+=float3(.018,.68,.83)*scan*_RepairSignals.z*(1.-smoothstep(.006,.032,abs(localLock.z)));
        }
        if(materialIndex==17.){
            float3 led=lerp(float3(2.6,.48,.032),float3(.045,2.6,.50),_RepairSignals.y)*(.7+.3*ndv);
            col=lerp(led,led*pilot.y+lit+env*a,pilot.x);
        }
        if(materialIndex==18.)col=lerp(base*.41,base*float3(1.1,1.85,1.93),focus);
        if(materialIndex==19.)col+=base*.88;
        if(coating>.001){
            // Film Fresnel attenuates the substrate before adding the secondary lobe.
            float fc=coating*(.04+.96*pow(1.-ndv,5.));
            float width=max(.061,sqrt(.2916*r*r*r*r+.56*min(.04,opticalAA)));
            float k=width*width;
            float d=nh*nh*(k-1.)+1.;
            float lobe=k/(3.141593*d*d+.000001);
            float vf=.5/max(.0001,nl*(ndv*(1.-width)+width)+ndv*(nl*(1.-width)+width));
            col=col*(1.-fc)+fc*(sky*specOcc*a+light*min(lobe*vf,14.));
        }
        // The two rims are a poor estimate of sky visibility to an actual
        // lamp halfway up a 13.6 m jacket. Preserve physical shadow at the
        // roof, foot and raised returns. Integrate only unresolved bands.
        float lampAO=a;
        UNITY_BRANCH if(_Night>.5 && materialIndex==2. && m>.62 &&
                        abs(i.w.z-71.5)<16.15 && i.w.y>.89 && i.w.y<14.49)
        {
            float2 delta=i.w.xz-float2(i.w.x< -24.75 ? -43.5 : -6.,71.5);
            float skin=1.-smoothstep(.058,.105,abs(length(delta)-15.983));
            float panel=smoothstep(.89,1.47,i.w.y)*(1.-smoothstep(14.18,14.49,i.w.y));
            float resolved=1.-smoothstep(.007,.052,pitchM);
            lampAO=lerp(a,.355,skin*panel*(.976-.26*resolved));
        }
        // The polished lip reflects the existing area emitter. Suppress a
        // diffuse white return on the metallic coating only at these fittings.
        col+=SolsticeTaskLight(i.w,N,V,base*(1.-.84*pilot.x*m),r)*lampAO;
        col=HeliosDust(HeliosHaze(col,i.w),i.w);
        return half4(col,1.);
    }
    ENDHLSL
 }
 UsePass "Universal Render Pipeline/Lit/ShadowCaster"
 UsePass "Universal Render Pipeline/Lit/DepthOnly"
} }
