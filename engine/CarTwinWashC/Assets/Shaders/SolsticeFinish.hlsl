#ifndef CAR_SOLSTICE_FINISH_INCLUDED
#define CAR_SOLSTICE_FINISH_INCLUDED
#include "DriveDBay.hlsl"

// Additive microstructure over the legacy Works base textures. SFT1 is
// linear RGBA8: signed tangent slopes, relative brightness and delta to
// perceptual roughness. 128 is exact zero in every channel.
TEXTURE2D_ARRAY(_SolsticeFinish);
SAMPLER(sampler_SolsticeFinish);
float _SolsticeFinishReady;

float SF34Rib(float d,float radius,float px)
{
    float width=radius+px;
    float t=saturate(1.-abs(d)/width);
    return (radius/width)*(t*t*(3.-2.*t));
}
float SF34Hash(float2 cell)
{
    float2 p=frac(cell*float2(.1031,.11369));
    p+=dot(p,p.yx+19.19);
    return frac((p.x+p.y)*p.x)-.5;
}

// Reference the transformer prototype twice at its actual station offsets.
// Recessed inspection plate, gasket below the flared lid, bolt seat annuli,
// bell-to-sump weld and the separate horizontal conservator.
float SF34Enamel(float3 p,float3 g,float px,inout float3 slope,inout float dr)
{
    float cavity=0.;
    float ax=abs(p.x);
    float2 d=p.yz-float2(5.64,-3.052);
    float rho=length(d);
    UNITY_BRANCH if (ax<2.193 && rho<.692 && rho>.21)
    {
        float2 radial=d/rho;
        float along=dot(g.yz,radial);
        float edge=SF34Rib(ax-1.998,.034,px);
        float band=SF34Rib(abs(ax-.88)-.064,.016,px);
        float seal=SF34Rib(rho-.510,.016,px);
        float phase=atan2(d.x,d.y)*3.18309886;
        float head=length(float2(rho-.459,(frac(phase)-.5)*.1442));
        float bolt=SF34Rib(head-.0155,.015,px);
        cavity=.18*saturate(along)*(edge+band)
              +step(2.133,ax)*(.19*seal+.27*bolt+.15*SF34Rib(rho-.236,.024,px));
        slope.x+=.032*sign(p.x)*(band-edge)*saturate(along);
        dr+=.042*(edge+seal);
    }
    UNITY_BRANCH if (ax<1.48 && abs(p.z-.36)<2.97)
    {
        float ledge=SF34Rib(p.y-4.163,.038,px);
        float foot=SF34Rib(abs(p.y-1.46)-.042,.019,px);
        float dy=abs(p.z-.36);
        float atSide=(frac((p.z+2.04)/.208+.5)-.5)*.208;
        float atEnd=(frac((p.x+.911)/.202+.5)-.5)*.202;
        float lid=min(length(float2(ax-1.334,atSide)),length(float2(dy-2.854,atEnd)));
        float body=step(ax,1.435)*step(dy,2.941);
        float flange=SF34Rib(lid-.020,.022,px)*SF34Rib(p.y-4.3175,.014,px)*saturate(g.y);
        float rib=SF34Rib(abs((frac((p.x/.824)+.5)-.5)*.824)-.042,.023,px)
                 *step(2.76,dy)*step(1.5,p.y)*step(p.y,4.17);
        cavity+=body*(.28*ledge+.17*foot+.115*rib+.31*flange);
        dr+=.044*(ledge+foot+flange);
        slope.y+=.036*(ledge-foot*sign(p.y-1.46))*(1.-abs(g.y));
    }
    return cavity;
}

// The seam coordinates come from the cladding grid, not from a repeated
// grunge texture. Existing gaps, reveal strips and raised lettering remain.
float SF34Facade(float3 p,float3 g,float px,inout float3 slope,inout float dr)
{
    bool flank=abs(p.x)-9.5>abs(p.z)-6.;
    bool front=!flank && p.z<0.;
    float s=flank ? sign(p.x)*p.z : -sign(p.z)*p.x;
    float mount=flank ? abs(p.x)-9.5 : abs(p.z)-6.;
    bool middle=front && s> -5.01 && s<.81;
    float lower=middle ? .265 : .43;
    if (abs(mount-.022)>.011 || p.y<lower || p.y>5.81) return 0.;
    float start=flank ? -6. : -9.5;
    float pitch=flank ? 3. : 19./7.;
    if (front)
    {
        start=middle ? -5.01 : (s< -5.01 ? -9.5 : .81);
        pitch=middle ? 2.91 : (s< -5.01 ? 2.245 : 8.69/3.);
    }
    float2 span=float2(pitch,((front?5.8:5.81)-lower)*.2);
    float2 grid=float2(s-start,p.y-lower)/span;
    float2 q=2.*frac(grid)-1.;
    float2 dist=.5*(1.-abs(q))*span-float2(.008,.006);
    float2 hem=float2(SF34Rib(dist.x,.019,px),SF34Rib(dist.y,.018,px));
    float grain=SF34Hash(floor(grid)+start);
    float2 bow=q*(1.-q.yx*q.yx)*(.009+.014*grain)/span;
    float3 across=flank ? float3(0.,0.,sign(p.x)) : float3(-sign(p.z),0.,0.);
    slope+=(bow+.041*q*hem).x*across;
    slope.y+=bow.y+.041*q.y*hem.y;
    dr+=.035*grain;
    return .18*max(hem.x,hem.y);
}

// 80 vertical cover strips and 11 intermediate hoops on each salt tank.
// Arc length increases in the same direction as the radial panel sequence.
float SF34Jacket(float3 p,float px,inout float3 slope,inout float dr,inout float shade,
                 out float theta)
{
    theta=atan2(p.z,p.x);
    float2 cell=float2(theta*12.73239545,(p.y-1.144)/1.057);
    float2 d=(frac(cell+.5)-.5)*float2(1.254674,1.057);
    // L0 contains the actual 47/46 mm cover strips and hoops. Only retain
    // the broad roll in the substrate. Never engrave a second set of lines
    // underneath the metal or darken a subpixel rim of the parent sheet.
    float2 q=2.*frac(cell)-1.;
    float id=SF34Hash(floor(cell)+float2(43.,7.));
    float3 tangent=float3(-p.z,0.,p.x)*.062598;
    float2 pad=.013*q*(1.-q.yx*q.yx)*(.67+id);
    float2 rolled=pad*smoothstep(.014,.135,abs(d));
    slope+=tangent*rolled.x;
    slope.y+=rolled.y;
    float screw=length(float2(d.x,1.057*(frac(cell.y*3.+.5)-.5)/3.));
    float washer=SF34Rib(screw-.011,.012,px);
    float detail=1.-smoothstep(.005,.019,px);
    shade+=.045*(id-.5);
    dr+=.056*id;
    return .078*washer*detail;
}

float SF05Round(float2 p,float2 radius,float corner)
{
    float2 d=abs(p)-radius+corner;
    return length(max(d,0.))+min(0.,max(d.x,d.y))-corner;
}

// Cabinet south face. Positions are relative to the door centre, Y upward.
// Shadows only hug the actual slate bases and the rolled gasket perimeter.
float SF34Door(float3 p,float px,inout float3 slope,inout float dr)
{
    float2 reveal=float2(.179,.224)-abs(p.xy);
    float edge=min(reveal.x,reveal.y);
    float returnLip=SF34Rib(edge-.0031,.0036,px);
    float ring=SF05Round(float2(p.x-.139,abs(p.y)-.142),float2(.012,.027),.005);
    float seat=SF34Rib(ring,.0027,px);
    float lamps=SF05Round(p.xy-float2(-.014,.120),float2(.0775,.023),.011);
    float lip=SF34Rib(lamps,.0025,px);
    float plate=SF05Round(p.xy-float2(-.025,-.094),float2(.077,.0285),.004);
    float land=SF34Rib(plate,.0015,px);
    float latch=SF34Rib(abs(p.y)-.142,.034,px)*SF34Rib(p.x+.159,.011,px);
    float groove=SF34Rib(p.z-.023,.0065,px);
    float canopy=SF34Rib(reveal.y,.022,px)*step(0.,p.y);
    slope.xy+=sign(p.xy)*returnLip*.034*step(reveal.xy,reveal.yx);
    dr+=.031*returnLip+.048*groove+.014*lip;
    return .14*seat+.145*lip+.07*land+.24*latch+.13*returnLip+.24*groove+.135*canopy;
}

// Separate glazing panels bow against the actual south-facing mullions.
// The transom (where present) divides the clear span into two sealed units.
float SF34Glazing(float3 p,float px,inout float3 slope,inout float dr)
{
    if (abs(p.z+6.1465)>.018 || p.y<1.028 || p.y>3.41) return 0.;
    bool west=p.x< -5.4;
    bool east=p.x>7.72;
    float center=west ? -7.24 : (east ? 8.456 : 4.32);
    float width=west ? 3.64 : (east ? 1.47 : 6.14);
    float count=west ? 3. : (east ? 1. : 5.);
    float h=east ? 2.39 : 2.368;
    float cy=east ? 2.22 : 2.212;
    float pitch=(width-.088)/count;
    if (abs(p.x-center)>(width-.088)*.5) return 0.;
    float rail=cy+.267*h;
    float2 vertical=p.y>rail ? float2(rail+.032,cy+.5*h-.044)
                            : float2(cy-.5*h+.044,rail-.032);
    float2 span=float2(pitch-.068,vertical.y-vertical.x);
    float2 q=float2(2.*(frac((p.x-center)/pitch+.5*count)-.5)*pitch/span.x,
                     (2.*p.y-vertical.x-vertical.y)/span.y);
    float2 edges=max(0.,(1.-abs(q))*.5*span);
    float gasket=SF34Rib(min(edges.x,edges.y),.037,px);
    slope.xy+=.009*q*saturate(1.-q.yx*q.yx);
    dr+=.029*gasket;
    return .17*gasket;
}

// tower01._shaft is a 195 m taper, with a 10 mm deep reveal at each
// three metre lift. Match this mesh instead of stamping equally dark rings.
// All cylindrical frequencies are periodic across the azimuth branch cut.
void SF05Tower(float3 w,float3 g,float3 v,float role,float d,
               inout float3 n,inout float3 base,inout float ao,inout float r)
{
    float rad=length(w.xz);
    float2 radial=w.xz/max(.01,rad);
    float facing=saturate(abs(dot(g,v)));
    float px=max(.0005,2.*d/max(1.,abs(UNITY_MATRIX_P._m11)*_ScaledScreenParams.y));
    float resolved=1.-smoothstep(.19,.73,px);
    if(resolved<.001) return;
    float3 tangent=float3(-radial.y,0.,radial.x);
    float2 nw=float2(-.764,.645);
    float wind=.5+.5*dot(nw,radial);
    if(role==3. && w.y>2. && w.y<195. && abs(rad-(12.5-4.95*w.y/195.))<.083)
    {
        float theta=atan2(w.z,w.x);
        float tier=floor(w.y/3.);
        float seamId=floor(w.y/3.+.5);
        float dy=w.y-3.*seamId;
        float perim=theta*5.72957795;
        float cast=SF34Hash(float2(tier,13.));
        float wander=cos(theta*5.+w.y*.096+sin(3.*theta));
        float longitudinal=.64*sin(theta*13.+.047*w.y+.9*wander)
                            +.36*cos(theta*31.-w.y*.063);
        float join=.57+.24*sin(7.*theta+1.937*seamId)+.19*wander;
        float ridge=SF34Rib(dy,.025,px*.61);
        float lip=SF34Rib(dy+.063,.061,px*.79);
        float shadow=SF34Rib(dy+.149,.14,px);
        // Offset form boards between pours. Use a narrow footprint for
        // seams, integrated soot migration and broad lift-to-lift variation.
        float chart=perim+.19*cast;
        float dx=(frac(chart+.5)-.5)*.174532925*rad;
        float pxX=px/max(.20,facing);
        float board=SF34Rib(dx,.013,pxX);
        float bleed=saturate(.35-.53*longitudinal-.18*wander);
        float rain=bleed*exp2(-max(0.,-dy)*2.2)*smoothstep(-1.38,-.82,dy)
                              *(1.-smoothstep(-.17,.027,dy));
        float stain=SF34Rib(w.y-190.26,.44,px)+SF34Rib(w.y-10.26,.44,px);
        float aggregate=sin(5.*theta+.094*w.y+.8*longitudinal);
        float grade=.043*cast+.022*wander+.012*aggregate+.026*longitudinal;
        float leak=(.043*rain+.056*stain)*(.63+.41*wind);
        float cover=smoothstep(2.,4.6,w.y)*(1.-smoothstep(191.6,194.8,w.y))*resolved;
        base*=1.+cover*(grade-leak+float3(.025,.009,-.014)*wind*bleed);
        ao*=1.-cover*(join*(.27*ridge+.11*lip+.032*shadow)+.14*board);
        float seam=.061*sign(dy)*ridge+.023*sign(dy+.063)*lip;
        float3 shift=tangent*(.015*sign(dx)*board+.003*longitudinal);
        shift.y=seam*join;
        n=SafeNormalize(n+shift*cover);
        r=lerp(r,clamp(.806+.026*grade+.034*bleed-.045*wind+.021*longitudinal,.72,.91),.62*cover);
    }
    else if(w.y>195. && w.y<222. && rad<11.15 && (role==1. || role==2. || role==4.))
    {
        // Real annular service decks at 195.6, 201.8, 208, 214.2 and 220.4.
        float nearest=195.6+6.2*clamp(floor((w.y-195.6)/6.2+.5),0.,4.);
        float a=w.y-nearest;
        float seat=SF34Rib(a+.435,.174,px);
        float edge=SF34Rib(a+.148,.052,px);
        float underside=saturate(-g.y)*SF34Rib(a+.33,.48,px);
        float side=resolved*smoothstep(6.7,8.1,rad);
        ao*=1.-side*(.13*seat+.11*underside);
        base*=1.+side*(.047*wind+.078*edge-.036*seat);
        r=lerp(r,.315,side*(.27+.36*edge));
    }
}

// Work in the straight barrel, never in the adjoining elbow or pressed end.
// island01._exchange and the circulation skid share their smooth vertices
// across the changes of section. Their interpolated normals retain up to
// 0.365 longitudinal tilt in a nominally straight wall. Restrict the repair
// to the actual radius and source jacket ID, leaving the etched slope intact.
float SF05Barrel(float3 w,float3 gn,float px,inout float3 n)
{
    float3 arm=0.;
    float radius=0.,gap=0.,shoulder=.2;
    UNITY_BRANCH if (w.x>14.5 && w.x<29.7 && abs(w.z-55.77)<1.82)
    {
        if (w.y>16.56 && w.y<19.28) {
            // Upper transverse drum. The two dished ends start at +/-6.337.
            arm=float3(0.,w.y-17.922,w.z-55.77);
            gap=6.337-abs(w.x-22.12);
            radius=1.346;
            shoulder=.39;
        }
        else {
            float xc=17.115+5.003*clamp(round((w.x-17.115)/5.003),0.,2.);
            arm=float3(w.x-xc,0.,w.z-55.77);
            gap=min(w.y-3.122,13.947-w.y);
            radius=1.793;
            shoulder=.51;
        }
    }
    else if (w.x<12. && w.x> -26.1 && w.y<5.46)
    {
        // The 570 and 486 mm return lines change direction through R628 bends.
        float cold=step(-24.829,w.x);
        if (w.y<2.25) {
            cold=step(w.z,51.33);
            arm=float3(0.,w.y-1.591-.31*cold,w.z-52.462+2.263*cold);
            gap=min(w.x+25.113-1.824*cold,10.452+1.516*cold-w.x);
        }
        else {
            float xrel=w.x+25.741-1.824*cold;
            float zrel=w.z-52.462+2.263*cold;
            float h=4.882+.269*cold;
            if(zrel<.38) {
                arm=float3(xrel,0.,zrel);
                gap=min(w.y-2.219-.31*cold,h-.628-w.y);
            }
            else {
                arm=float3(xrel,w.y-h,0.);
                gap=min(zrel-.628,90.285+2.242*cold-w.z);
            }
        }
        radius=.285-.042*cold;
    }
    else return 0.;
    if(gap<=0.)return 0.;
    float radial=length(arm);
    float3 outward=arm/max(.0001,radial);
    // L1 chords deviate at most 1.93% (drum), 7.62% (pipe).
    float tolerance=radius>.5 ? .042 : .024;
    float weight=(1.-smoothstep(tolerance,tolerance+.009,abs(radial-radius)))*
        smoothstep(.83,.92,dot(outward,gn))*smoothstep(.0,shoulder,gap);
    weight*=1.-smoothstep(.076,.135,px);
    n=SafeNormalize(n+(outward-gn)*(.958*weight));
    return weight;
}

void SolsticeCoat(float3 w,float3 gn,float3 v,float2 uv,float role,float distanceM,
                  inout float3 n,inout float3 base,inout float ao,inout float m,inout float r,
                  out float coat)
{
    // Compute quad derivatives before material, distance or location branches.
    // The same expressions occur in WorksPBR and can share compiler results.
    float2 du=ddx(uv),dv=ddy(uv);
    float3 dwx=ddx(w),dwy=ddy(w);
    coat=0.;
    UNITY_BRANCH if(role<=4. && w.y>2. && w.y<222. && dot(w.xz,w.xz)<174. &&
                    _HeliosCapture<.5 && _HeliosFrame.y>.5)
        SF05Tower(w,gn,v,role,distanceM,n,base,ao,r);
    float3 tank=w-float3(w.x< -24.75 ? -43.5 : -6.,0.,71.5);
    bool jacket=role==2. && m>.62 && m<.756;
    bool vessel=false;
    UNITY_BRANCH if(role==2. && abs(tank.z)<16.18 && abs(tank.x)<16.18 && w.y>.86 && w.y<14.57)
    {
        float radius=length(tank.xz);
        // 173/255 jacket, 219/255 rolled edges. L0/L1 jacket has end
        // normals y=-.274 / +.259 due to the very short bevels at its ends.
        // Reconstruct the cylinder between these bevels, not over them.
        vessel=jacket && abs(radius-15.975)<.112;
        bool folded=m>.816 && m<.898 && abs(radius-15.992)<.066;
        if(vessel || folded)
        {
            float3 axis=float3(tank.x,0.,tank.z)/max(1.,radius);
            float open=smoothstep(.9,1.23,w.y)*(1.-smoothstep(14.23,14.49,w.y));
            float px=2.*distanceM/max(1.,abs(UNITY_MATRIX_P._m11)*_ScaledScreenParams.y);
            float unresolved=smoothstep(.009,.074,px);
            float band=folded ? unresolved : .84*open;
            n=SafeNormalize(lerp(n,axis,band*(folded ? .88 : .96)));
            if(folded)
            {
                m=lerp(m,.714,unresolved);
                r=lerp(r,.419,.84*unresolved);
                base=lerp(base,float3(.684,.718,.71),.73*unresolved);
            }
            // A broad, slightly uneven reflection is visible even when a
            // single jacket panel no longer spans enough pixels for grain.
            float az=atan2(axis.z,axis.x);
            float form=sin(13.*az+.13*w.y)+.44*sin(31.*az-.37*w.y);
            float3 along=float3(-axis.z,0.,axis.x);
            n=SafeNormalize(n+open*along*(.0072*form));
            r+=.016*form*open;
        }
    }
    if (_SolsticeFinishReady<.5 || distanceM>=165. ||
        (role>=4. && role!=7. && role!=12. && role!=13. && role!=15. && role!=16.)) return;
    bool wrist=role>=12.;
    bool glass=role==7.;
    bool paint=role==0. || role==12.;
    float peak=max(max(base.x,base.y),base.z);
    float floorRGB=min(min(base.x,base.y),base.z);
    // Safety colours, rubber, lens elements, all emissive roles and the
    // four-quarter lock assembly are excluded, even on submillimetre shots.
    if ((glass && m<.275) || (paint && (peak<.043 || peak>4.25*max(.001,floorRGB)))) return;
    float3 door=w-(DDRepair+float3(0.,1.498,-.330));
    bool cabinet=all(abs(door)<float3(.192,.236,.189));
    // The painted substrate is exactly at z=0, behind the hardware. Never
    // remove its powder finish inside a bounding box. The real contact faces
    // are rounded and a bevel exposes the paint even along the straight runs.
    if (cabinet && door.z<-.000055)
    {
        float2 l=door.xy-float2(.139,.006);
        float2 bolt=float2(l.x,abs(l.y)-.142);
        float2 tri=door.xy-float2(.083,-.008);
        float icon=max(-tri.y-.025,.8607*abs(tri.x)+.5092*(tri.y-.046));
        if (dot(bolt,bolt)<.000247 ||
            SF05Round(float2(door.x-.139,abs(door.y)-.142),float2(.012,.027),.005)<.00002 ||
            SF05Round(door.xy-float2(-.014,.12),float2(.0775,.023),.011)<.00002 ||
            SF05Round(door.xy-float2(-.025,-.094),float2(.077,.0285),.004)<.00002 ||
            icon<.00002) return;
    }
    float3 office=w-float3(-61.,0.,-51.);
    bool building=all(abs(office)<float3(10.,6.18,8.3));
    if (building && office.z< -6.04 && abs(office.x+2.1)<2.75 && abs(office.y-4.55)<.56) return;
    if (paint && (all(abs(w-float3(0.,7.60,-16.20))<float3(3.66,.55,.10)) ||
                  all(abs(w-float3(-91.,3.85,-17.22))<float3(2.59,.53,.28)) ||
                  all(abs(w-float3(-56.45,3.17,-3.22))<float3(2.2,.49,.28)))) return;
    float3 mainUnit=w-float3(w.x<86. ? 77.5 : 94.5,0.,-29.);
    bool transformer=all(abs(mainUnit)<float3(4.79,7.85,4.2));
    if (transformer && mainUnit.z< -2.965 && abs(mainUnit.x+.378)<.57 &&
        abs(mainUnit.y-2.33)<.802) return;

    float fade=1.-smoothstep(70.,165.,distanceM);
    float face=saturate(abs(dot(gn,v)));
    float px=max(.00008,(2.*distanceM)/max(1.,abs(UNITY_MATRIX_P._m11)*_ScaledScreenParams.y));
    px*=1.49-.49*face;
    float fine=1.-smoothstep(.014,.079,px);
    float shape=1.-smoothstep(.035,.148,px);
    float bias=0.,cavity=0.,dr=0.;
    float3 slope=0.;
    float4 micro=0.;
    UNITY_BRANCH if (fine>.001)
    {
        // x slice, y inverse repeat in the source mesh's UV units,
        // z encoded slope range, w final bump weight.
        float4 spec=float4(0.,1./.275,.128,1.16);
        if (role==12. || role==13.) spec=float4(1.,.25/.154,.112,role==12. ? 1.1 : .74);
        if (role==2. || role==15. || role==16.) spec=float4(2.,(wrist?.25:1.)/.328,.158,1.32);
        if (role==1.) spec=float4(3.,1./.492,.183,1.03);
        if (jacket) spec=float4(4.,1./.924,.122,1.3);
        if (role==3.) spec=float4(5.,1./.905,.31,.82);
        if (glass) spec=float4(6.,1./1.37,.061,.79);
        float4 detail=SAMPLE_TEXTURE2D_ARRAY_GRAD(_SolsticeFinish,sampler_SolsticeFinish,
            uv*spec.y,spec.x,du*spec.y,dv*spec.y)*255.-128.;
        micro=detail*float4(spec.zz/125.,1./545.,1./702.)*fine;
        // Reuse the actual filtered spangle / rolled-sheet data. The
        // facets scatter mainly by changing slope and roughness, not by
        // painting patches of light or dirt into the foil.
        if(w.z>48.8 && w.z<101.1 && abs(w.x)<63. && w.y<22.)
        {
            if(role==1.)micro*=float4(1.26,1.26,1.12,1.25);
            if(jacket)micro*=float4(1.14,1.42,1.03,1.22);
        }
        float orient=sign(du.x*dv.y-du.y*dv.x);
        float3 axisU=SafeNormalize(dwx*dv.y-dwy*du.y)*orient;
        float3 axisV=SafeNormalize(dwy*du.x-dwx*dv.x)*orient;
        slope+=(micro.x*axisU+micro.y*axisV)*spec.w;
        bias+=micro.z*(role==3. ? .84 : .92);
        dr+=micro.w;
        cavity+=saturate(-micro.z)*.14;
    }

    float theta=0.;
    UNITY_BRANCH if (shape>.001 && !wrist)
    {
        UNITY_BRANCH if (vessel) cavity+=SF34Jacket(tank,px,slope,dr,bias,theta)*shape;
        UNITY_BRANCH if (transformer && role==0.) cavity+=SF34Enamel(mainUnit,gn,px,slope,dr)*shape;
        UNITY_BRANCH if (building && role==0.) cavity+=SF34Facade(office,gn,px,slope,dr)*shape;
        UNITY_BRANCH if (building && glass) cavity+=SF34Glazing(office,px,slope,dr)*shape;
        UNITY_BRANCH if (cabinet && role==0.) cavity+=SF34Door(door,px,slope,dr)*shape;

        // Infrequent long-form variation is anchored to static surfaces only.
        // Use vertical flow coordinates, never the moving arm's world position.
        bool exposed=vessel || building || transformer || cabinet || role==3.;
        UNITY_BRANCH if (exposed && (_HeliosFrame.y>.5 || distanceM<9.))
        {
            float3 along=abs(gn.z)>abs(gn.x) ? float3(1.,0.,0.) : float3(0.,0.,1.);
            float3 gravity=abs(gn.y)>.72 ? float3(1.,0.,1.)-along : float3(0.,1.,0.);
            float2 scale=cabinet ? float2(3.1,1.36) : float2(.44,.21);
            float2 chart=float2(dot(w,along),dot(w,gravity))*scale;
            if (vessel)
            {
                // 42 repeats over a whole revolution. Differentiate the arc,
                // not atan2 across its branch cut, keeping vertical drips intact.
                along=float3(-tank.z,0.,tank.x)*.062598;
                scale.x=.418438;
                chart.x=theta*6.6845076;
            }
            float2 gradX=float2(dot(dwx,along),dot(dwx,gravity))*scale;
            float2 gradY=float2(dot(dwy,along),dot(dwy,gravity))*scale;
            float4 weather=SAMPLE_TEXTURE2D_ARRAY_GRAD(_SolsticeFinish,sampler_SolsticeFinish,
                chart,7.,gradX,gradY)*255.-128.;
            float skyward=saturate(gn.y);
            float low=1.-smoothstep(.18,1.65,w.y);
            float dust=saturate(.17+.56*skyward+.15*low+weather.z*.009)*shape;
            float runs=saturate(-weather.w*.012-.05)*(1.-abs(gn.y))*shape;
            float shelter=cabinet ? .36 : 1.;
            if (building && office.z< -5.9 && abs(office.x+2.1)<3.1 && w.y<3.46) shelter=.21;
            if (glass) shelter*=.51;
            dust*=shelter;
            runs*=shelter;
            bias+=.016*dust-.031*runs;
            dr+=.053*dust-.037*runs;
            slope+=(along*weather.x+gravity*weather.y)*(.0011*shape*shelter);
            base*=1.+float3(.017,.003,-.019)*(dust*fade);
        }
    }
    if (wrist && (role==15. || role==16.) && px<.0025)
    {
        float3 local=w-DDSocket;
        float radial=length(local.xy);
        // The bearing and rotor are concentric with ServiceRig.Socket.
        // Stroke density is filtered in metres. Nothing projects onto LEDs,
        // lock direction markers, moving grips or the cabinet beyond it.
        float disc=1.-smoothstep(.0134,.0145,radial);
        disc*=smoothstep(-.012,-.010,local.z)*(1.-smoothstep(.004,.006,local.z));
        float2 circular=local.xy/max(.00025,radial);
        float seat=SF34Rib(radial-.0092,.00045,px);
        float marks=sin(radial*10754.)*(1.-smoothstep(.00013,.00030,px));
        float satin=.5+.5*dot(circular,float2(.664,.748));
        slope.xy+=disc*circular*(.028*marks+.024*sign(radial-.0092)*seat);
        dr+=disc*(.042*marks-.075*satin);
        cavity+=disc*.17*seat;
        // Broad lathe finish remains attached to the articulated tool via UV.
        float2 footprint=max(abs(du),abs(dv))*.25;
        float lathe=(1.-smoothstep(.00022,.00063,max(footprint.x,footprint.y)))*
                    (1.-smoothstep(.00033,.001,px));
        dr+=(1.-disc)*lathe*.030*sin(uv.y*1208.4);
    }
    if (paint)
    {
        float bead=role==12. ? .58 : (transformer ? .47 : (cabinet ? .4 : .28));
        coat=bead*fade*(1.-saturate(cavity))*(1.-.31*saturate(4.*dr));
        float target=role==12. ? .334 : (transformer ? .362 : .405);
        dr+=(target-r)*.38;
    }
    if (glass)
    {
        coat=.25*fade;
        dr+=.54*(.155-r);
    }
    if (role==3.) dr+=.29*(.833-r);
    if (jacket)
    {
        dr+=.43*(.354-r);
        // Broad drawing pressure and undulation travel with a rolled
        // blank. Physical UV V follows the pipe, even through a bend.
        // Never add an invented seam where the original mesh has none.
        if(!vessel && w.z>48.8 && w.z<101.1 && abs(w.x)<63. && w.y<22.)
        {
            float wave=sin(uv.y*3.84+.18*sin(uv.y*7.73));
            float crown=sin(uv.y*9.21+.37*wave);
            float3 along=SafeNormalize(dwy*du.x-dwx*dv.x)*sign(du.x*dv.y-du.y*dv.x);
            slope+=along*(.0071*wave+.0027*crown);
            dr+=(.022*wave+.0091*crown-.014)*shape;
        }
    }
    if (vessel) {
        float flutter=sin(theta*80.+.24*w.y+.25*cos(theta*17.));
        float3 tangent=float3(-tank.z,0.,tank.x)*.062598;
        slope+=tangent*(.0076*flutter)*shape;
        dr+=shape*.017*flutter;
    }
    n=SafeNormalize(n+slope*(fade*shape));
    if(!glass)ao*=1.-fade*min(cavity,.43);
    base*=1.+fade*clamp(bias,-.29,.215);
    r=clamp(r+fade*dr,.125,.987);
}
#endif
