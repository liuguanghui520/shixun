#ifndef CINEMA_PLANT_ROOM
#define CINEMA_PLANT_ROOM
// Local metres. +X east, +Y up and +Z into the two corner offices.
// West and east windows look into those same workspaces from the sides.
float SLPane(float2 q,float2 center,float2 h,float aa)
{
    return SLInside(q.x-center.x,h.x,aa)*SLInside(q.y-center.y,h.y,aa);
}
float SLLampPool(float x,float z,float width)
{
    return rcp(1.+width*(x*x+z*z));
}
float3 SLReciprocal(float3 direction)
{
    return (step(.0,direction)*2.-1.)/max(abs(direction),.00005);
}
// A small subset of the actual forecourt is visible on the weather side of
// the glass. Only project features the reflected ray actually crosses.
float3 SLOutside(float3 w,float3 ray,float3 field,float aa,float night,bool front)
{
    float3 inv=SLReciprocal(ray);
    float groundT=ray.y<-.0001?-w.y*inv.y:20000.;
    float2 pav=w.xz+ray.xz*groundT;
    float blur=.032+aa+min(1.4,.011*groundT);
    float paving=SLPane(pav,float2(-61.,-58.61),float2(9.63,1.63),blur);
    float sidePath=SLPane(pav,float2(-72.617,-50.891),float2(.916,8.161),blur);
    float threshold=SLPane(pav,float2(-63.106,-64.26),float2(1.801,3.89),blur);
    float stripes=SLWalk(pav-float2(-63.122,-61.757),2.998,.568,float2(blur,blur));
    float grille=SLPane(pav,float2(-61.,-60.1),float2(9.,.19),blur);
    float3 pavingTint=lerp(float3(.137,.124,.102),float3(.029,.037,.049),night);
    float3 road=pavingTint*(1.+.42*paving- .54*grille);
    road*=lerp(1.,float3(.47,.81,.78),saturate(sidePath+threshold));
    road+=stripes*lerp(float3(.32,.26,.185),float3(.037,.031,.025),night);
    field=lerp(field,road,1.-smoothstep(12.,91.,groundT));
    // Vehicle shed across the yard. Its central opening stays dark.
    if(!front && ray.z>.001){
        float t=(-17.-w.z)*inv.z;
        float2 p=w.xy+ray.xy*t;
        float wing=SLPane(p,float2(-82.,2.516),float2(12.,2.516),aa+.38)*step(t,groundT);
        float door=SLInside(SLPeriod(p.x+79.35,5.85),2.36,.23+aa)*SLInside(p.x+79.35,8.234,.14+aa);
        float shutter=saturate(door*(1.-smoothstep(4.19,4.58,p.y)));
        float3 shed=lerp(float3(.552,.454,.319),float3(.039,.052,.073),night);
        field=lerp(field,shed*(1.-shutter*(.58+.36*SLInside(p.x+79.35,2.33,.18))),wing);
    }
    // West fire point. Reference the real curb mounting, not a decal.
    if(!front && w.x< -70. && ray.x<-.001){
        float t=(-74.42-w.x)*inv.x;
        float2 p=w.zy+ray.zy*t;
        float cover=SLPane(p,float2(-55.49,.627),float2(.3,.571),aa+.06);
        field=lerp(field,float3(.247,.048,.018)*lerp(1.,.14,night),cover*step(t,groundT));
    }
    if(front && ray.z<-.001 && w.z< -56.){
        float t=(-59.7-w.z)*inv.z;
        float2 p=w.xy+ray.xy*t;
        float pairX=abs(abs(p.x+63.5)-3.0)-.5;
        float mask=SLInside(pairX,.143,aa+.039)*SLInside(p.y,.939,aa+.034)*step(t,groundT);
        float band=SLInside(SLPeriod(p.y-.183,.333),.074,.058+aa);
        field=lerp(field,lerp(float3(.38,.171,.019),float3(.031,.023,.019),band)*lerp(1.,.39,night),mask);
        t=(-58.878-w.z)*inv.z;
        p=w.xy+ray.xy*t;
        float post=SLInside(abs(p.x+63.1)-2.888,.09,aa+.027)*SLInside(p.y,3.39,aa+.043);
        field=lerp(field,float3(.012,.049,.042)*lerp(1.,.45,night),post*step(t,groundT));
        if(ray.y>.0001){
            float2 a=w.xz+ray.xz*((3.319-w.y)*inv.y);
            float shade=SLPane(a,float2(-63.1,-58.046),float2(3.077,1.046),aa+.026)*step(w.y,3.319);
            float strips=SLInside(abs(a.x+63.1)-1.508,1.01,aa+.042)*SLInside(a.y+58.506,.04,aa+.027);
            field=lerp(field,float3(.043,.04,.036)+night*(.13+strips*1.574)*float3(1.,.69,.41),shade);
        }
    }
    return field;
}
// Front-to-back box intersection uses the real wall depth. An angular
// footprint softens silhouettes without filtering one side into another.
float3 SLWorkplace(float3 O,float3 D,float3 inv,float limit,float aa,float night,
                   float3 light,float3 ambient,float zone,float3 behind)
{
    bool lobby=zone==2.;
    bool west=zone==1.;
    float3 timber=light*float3(.695,.414,.203);
    float3 fabric=light*float3(.044,.171,.187);
    float3 dark=light*float3(.044,.053,.058)+ambient*.034;
    float x=west?-.174:lobby?-1.724:.234;
    float depth=west?1.714:lobby?2.865:1.969;
    float width=west?1.268:lobby?.841:1.76;
    float top=lobby?1.023:.759;
    float seat=west?.348:-.412;
    float3 bg=behind;
    float xCase=x+width-.329;
    // Only the two workrooms have seating. The unlit end screen, plinth
    // and drawer pulls shade their contact wall and floor independently.
    UNITY_LOOP for(int item=0;item<8;++item){
        if(lobby && item>2)break;
        float3 center=float3(x,top-.034,depth);
        float3 halfSize=float3(width,.035,.421);
        float3 tint=timber;
        if(item==1){ // table end, lobby slatted counter
            center=float3(lobby?x:x-width+.061,(top-.066)*.5,depth);
            halfSize=float3(lobby?width-.045:.048,center.y,.358);
        }else if(item==2){ // drawer pedestal or tray on the reception desk
            center=lobby?float3(x-.141,top+.059,depth-.021):float3(xCase,.349,depth-.04);
            halfSize=lobby?float3(.291,.061,.166):float3(.307,.349,.339);
            tint=lobby?dark:light*float3(.37,.44,.482);
        }else if(item==3){
            center=float3(seat,.889,depth+.65);halfSize=float3(.287,.359,.054);tint=fabric;
        }else if(item==4){
            center=float3(seat,.514,depth+.49);halfSize=float3(.289,.048,.241);tint=fabric;
        }else if(item==5){
            center=float3(seat,.24,depth+.49);halfSize=float3(.056,.24,.055);tint=dark;
        }else if(item==6){
            center=float3(west?-.598:.872,1.148,depth+.057);halfSize=float3(.37,.226,.048);tint=dark;
        }else if(item==7){
            center=float3(west?-.598:.872,.847,depth+.074);halfSize=float3(.051,.113,.042);tint=dark;
        }
        float3 t=(center-O)*inv;
        float3 h=halfSize*abs(inv);
        float3 lo=t-h,hi=t+h;
        float nearT=max(lo.x,max(lo.y,lo.z));
        float farT=min(hi.x,min(hi.y,hi.z));
        if(nearT<.0 || nearT>limit || nearT>farT)continue;
        float3 p=O+nearT*D-center;
        bool horizontal=lo.y==nearT;
        bool side=lo.x==nearT;
        float3 face=tint*(horizontal?(D.y<0.?1.44:.321):side?.661:.942);
        if(item==0){
            float shadow=SLLampPool(p.z-.064,p.x-(west?-.425:.638),17.);
            face*=1.-.54*shadow;
            face+=light*.046*SLInside(p.y,.016,aa);
        }else if(item==1 && lobby){
            face*=.812-.37*SLInside(SLPeriod(p.x,.109),.011,aa)+.21*p.y;
        }else if(item==2 && !lobby && !side && !horizontal){
            float seam=SLInside(SLPeriod(p.y,.231),.012,aa);
            float handle=SLInside(SLPeriod(p.y-.166,.231),.021,aa)*SLInside(p.x,.108,aa);
            face*=.804+.446*p.y-.46*seam-.51*handle;
        }else if(item==3){
            float curve=saturate(.976-2.1*p.x*p.x+.68*p.y);
            face*=.71+.82*curve;
            if(length(max(abs(p.xy)-float2(.207,.279),0.))>.082)continue;
        }else if(item==6 && !side && !horizontal){
            float mask=SLPane(p.xy,float2(0.,.006),float2(.344,.195),aa);
            float3 screen=ambient*float3(.134,.231,.32)+float3(.013,.033,.054)*night*(west?1.:.11);
            // The visitor sees the shaded back, not an active display.
            // Keep the top grille and VESA mount aligned with the same stand.
            float grille=SLStroke(p.y-.128,.017,aa)*SLStroke(p.x,.247,aa);
            float mount=SLPane(p.xy,float2(0.,-.114),float2(.072,.112),aa);
            float rim=SLStroke(p.y-.199,.009,aa);
            face=lerp(face,screen*(.938+.409*p.y-.29*p.x-.34*grille-.279*mount),mask);
            face+=light*(.046*rim);
        }
        // Contact at the footing and closed backs immediately below the top.
        face*=.55+.45*smoothstep(.0,.147,p.y+center.y);
        if(item==1 || (item==2 && !lobby))
            face*=.62+.38*smoothstep(.0,.143,top-p.y-center.y);
        float edge=SLInside(min(farT-nearT,limit-nearT),0.,aa*.62);
        bg=lerp(face,bg,edge*.46);
        limit=nearT;
    }
    // Two angled binders, a narrow folio and a shaded task light. Each side
    // of the corner sees the same edge. The floor below the desk remains open.
    if(!lobby){
        float t=(depth-.225-O.z)*inv.z;
        float2 p=O.xy+t*D.xy-float2(west?-1.034:1.434,top);
        float s=p.x-.151*p.y;
        float binder=SLInside(s,.096,aa)*SLInside(p.y-.156,.157,aa);
        float tape=SLInside(SLPeriod(s,.063),.006,aa)+.682*SLInside(p.y-.23,.029,aa);
        float3 cover=light*lerp(float3(.15,.314,.328),float3(.473,.473,.362),saturate(tape));
        bg=lerp(bg,cover,binder*step(.0,t)*step(t,limit));
        float2 lamp=p-float2(west?1.81:-2.504,.0);
        float arm=SLInside(lamp.x-.324*lamp.y,.019,aa)*SLInside(lamp.y-.259,.26,aa);
        float visor=SLPane(lamp,float2(.121,.537),float2(.169,.041),aa);
        float foot=SLPane(lamp,float2(0.,.025),float2(.123,.025),aa);
        bg=lerp(bg,dark,saturate(arm+visor+foot)*step(.0,t)*step(t,limit));
    }
    return bg;
}
float3 SLControlRoom(float3 O,float3 D,float3 extent,float id,bool high,float pixel,
                     float night,float2 blind,float blindWidth)
{
    bool lobby=id==2.;
    bool west=id==1.;
    bool east=id==3.;
    float halfW=extent.x,height=extent.y,depth=extent.z;
    float3 low=float3(-halfW,0.,0.);
    O=clamp(O,low+.0005,extent-.0005);
    float3 inv=SLReciprocal(D);
    float3 stops=(lerp(low,extent,step(.0,D))-O)*inv;
    float hit=min(stops.x,min(stops.y,stops.z));
    float3 pt=clamp(O+D*hit,low,extent);
    float2 q=pt.xy;
    float aa=pixel*(1.+hit*.092);
    float3 lampColor=west?float3(1.,.735,.463):lobby?float3(1.,.658,.381):float3(.69,.836,1.);
    float installed=lobby?.834:west?.91:east?.514:id==6.?.364:.064;
    float energized=installed*(high?.394:1.);
    float center=west?-.396:lobby?-.452:east?-.652:-.46;
    float pool=SLLampPool(q.x-center,(height-q.y)*.465,.94);
    float accent=west?.19:lobby?.528:east?.196:.03;
    pool+=accent*SLLampPool(q.x-halfW*.64,(height-q.y)*.62,1.873);
    float3 bounce=lerp(float3(.202,.22,.223),float3(.019,.034,.056),night);
    float3 key=lampColor*energized*(.171+.829*night);
    float3 light=bounce*(1.-.63*pt.z/depth)+key*(.218+.754*pool);
    float3 wall=light*(.446+.423*saturate(q.y/height));
    if(hit==stops.z){
        float rail=SLInside(q.y-.108,.104,aa);
        float pier=SLInside(SLPeriod(q.x+id*.44,1.411),.014,aa);
        float3 wash=key*.46*exp2(-1.95*(height-q.y));
        wall=wall*(1.-.24*pier-.48*rail)+wash;
        if(!high){
            float door=lobby?.128:west?.976:1.881;
            float reveal=SLPane(q,float2(door,1.205),float2(.792,1.205),aa);
            float opening=SLPane(q,float2(door,1.166),float2(.714,1.167),aa);
            float2 r=q+D.xy*(2.46*abs(inv.z));
            float inset=SLPane(r,float2(door,1.33),float2(.75,1.33),aa);
            float inner=SLPane(r,float2(door-.19,1.013),float2(.472,1.013),aa);
            float panel=SLPane(r,float2(door-.191,1.497),float2(.272,.313),aa);
            float3 recess=(bounce*.46+key*(.24+1.23*SLLampPool(r.x-door,r.y-2.316,1.817)));
            recess*=.611+.31*inset-.53*inner+.419*panel;
            recess*=1.-.515*SLInside(abs(r.x-door)-.657,.047,aa);
            if(lobby){
                // Metal latch at the second leaf, behind the wide reveal.
                float2 bolt=r-float2(door+.196,.987);
                float plate=SLStroke(bolt.x,.026,aa)*SLStroke(bolt.y,.086,aa);
                float handle=SLStroke(bolt.x+.067,.079,aa)*SLStroke(bolt.y-.018,.016,aa);
                recess=recess*(1.-.71*plate)+(bounce+.42*key)*handle*.552;
                float latchRail=SLStroke(r.y-1.152,.021,aa)*inset;
                recess*=1.-.34*latchRail;
            }
            float jamb=SLInside(abs(q.x-door)-.708,.043,aa);
            float3 threshold=lerp(light*.141,recess,opening)*(1.-.47*jamb);
            wall=lerp(wall,threshold,reveal);
            if(!lobby){
                float2 rack=q-float2(west?-.803:-1.472,.0);
                float shelf=SLPane(rack,float2(0.,1.192),float2(.814,1.193),aa);
                float board=SLInside(SLPeriod(rack.y,.392),.026,aa);
                float indexF=floor(rack.y/.392);
                float shelfY=SLPeriod(rack.y-.196,.392);
                float batchX=rack.x+.201*shelfY+.212*indexF;
                float tintF=frac(floor(batchX/.119+.5)*.411+indexF*.709);
                float slot=SLInside(SLPeriod(batchX,.119),.052,aa)*SLInside(shelfY+.022,.106+.031*tintF,aa);
                float batches=SLInside(rack.x+.24,.351,aa)+.7*SLInside(rack.x-.573,.121,aa);
                float3 timber=light*float3(.321,.247,.182);
                float3 book=lerp(float3(.184,.413,.489),float3(.58,.518,.393),step(.573,tintF));
                float3 files=timber*(.679+.723*board)+light*book*slot*batches*(.585+.524*tintF);
                files*=.896+.104*smoothstep(-.18,.027,shelfY);
                wall=lerp(wall,files,shelf);
            }else{
                float veneer=SLInside(q.x+1.845,.74,aa);
                float flutes=SLInside(SLPeriod(q.x,.117),.015,aa);
                wall=lerp(wall,light*float3(.713,.417,.239)*(1.-.448*flutes),veneer);
            }
        }
    }else if(hit==stops.y){
        float2 qh=pt.xz;
        float grid=max(SLInside(SLPeriod(q.x,.612),.013,aa),SLInside(SLPeriod(pt.z,.612),.013,aa));
        float pool2=SLLampPool(q.x-center,pt.z-1.769,1.654);
        wall=(bounce+key*(.32+pool2))*(1.-.318*grid);
        if(D.y>0.)wall*=.572;
        else{
            float deskZ=lobby?2.865:west?1.714:1.969;
            float deskX=lobby?-1.724:west?-.174:.234;
            float chairShadow=SLLampPool(q.x-deskX,pt.z-deskZ-.379,1.91);
            float drawerShadow=SLPane(qh,float2(deskX,deskZ),float2(lobby?.813:west?1.285:1.773,.493),.16+aa);
            wall*=float3(.544,.491,.422)*(.787-.512*chairShadow-.19*drawerShadow);
            wall+=key*float3(.127,.086,.052)*pool2;
            if(lobby){
                float reveal=SLLampPool(q.x-.128,depth-pt.z,1.83);
                wall+=float3(.051,.044,.035)*reveal*(bounce+key*.48);
            }
        }
    }else{
        float2 side=pt.zy;
        float pocket=SLPane(side,float2(1.822,1.329),float2(.551,.588),aa);
        float dado=SLInside(q.y-.928,.043,aa);
        float skirting=SLInside(q.y-.103,.102,aa);
        float sidePool=SLLampPool(pt.z-1.494,(height-q.y)*.532,1.146);
        wall=light*float3(.629,.556,.481)*(.766-.32*dado-.37*pocket-.423*skirting);
        wall+=key*(.17+.45*smoothstep(.0,1.382,pt.z))*sidePool;
        if(!high && (west||east||lobby)){
            float2 g=side-float2(lobby?2.66:4.38,.0);
            float h=SLPane(g,float2(0.,1.17),float2(.62,1.171),aa);
            float panels=SLInside(SLPeriod(g.x,.619),.012,aa);
            float slot=SLInside(SLPeriod(g.y,.342),.018,aa);
            float3 wood=float3(.448,.293,.189)*(1.-.48*panels-.21*slot);
            wall=lerp(wall,light*wood,h);
        }
    }
    if(D.y>.0001){
        float t=(height-.197-O.y)*inv.y;
        float3 p=O+D*t;
        float cone=min(.164,aa*(1.+.586/max(.045,D.y)));
        float gate=SLInside(p.z-1.905,1.301,cone)*smoothstep(t-cone,t+cone,hit)*step(.0,t);
        float lightA=SLStroke(p.x-center,.104,cone);
        float lightB=SLStroke(p.x-halfW*.624,.071,cone)*accent;
        float edge=SLStroke(p.x-center,.144,cone);
        wall=wall*(1.-.58*gate*edge)+gate*(lightA+lightB)*key*1.724;
    }
    float3 sideDist=min(pt-low,extent-pt);
    float corner=hit==stops.z?min(sideDist.x,sideDist.y):
                 hit==stops.x?min(sideDist.z,sideDist.y):min(sideDist.x,sideDist.z);
    wall*=.521+.479*(1.-exp2(-5.08*max(.0,corner)));
    UNITY_BRANCH if(!high && id<=3. && pixel<.083){
        float3 filled=SLWorkplace(O,D,inv,hit,aa,night,bounce+.682*key,bounce,id,wall);
        wall=lerp(wall,filled,1.-smoothstep(.041,.083,pixel));
    }
    if(!lobby && !high){
        float n=blindWidth>2.7?5.:3.;
        float bay=clamp(floor((.5+.5*blind.x/blindWidth)*n),.0,n-1.);
        float lowered=west?(bay<.5?1.529:bay>1.5?2.653:3.09):
                east?(bay<1.5?3.082:bay>3.5?.971:bay>2.5?1.601:2.379):1.614;
        float valance=smoothstep(lowered-aa,lowered+aa,blind.y);
        float freq=saturate(1.-pixel*18.)*cos(96.61*blind.y);
        float chain=SLInside(SLPeriod((blind.x/blindWidth+.944)*.5*n,1.),.011,aa);
        float3 slats=(bounce*.45+key*.297)*(1.+.4*freq-.45*chain);
        wall=lerp(wall,slats,valance*(.762+.163*freq));
    }
    float trim=SLInside(blindWidth-abs(blind.x),.121,aa);
    float soffit=smoothstep(height-.664,height-.018,O.y);
    float plinth=1.-smoothstep(.0,.354,O.y);
    return wall*(1.-.53*trim)*(1.-(lobby?.352:.172)*soffit-.269*plinth);
}
#endif

