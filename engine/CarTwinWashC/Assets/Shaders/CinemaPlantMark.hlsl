#ifndef CINEMA_PLANT_MARKS
#define CINEMA_PLANT_MARKS
// Finite-width paint strokes. Integrating the two opposing edges separately
// preserves a subpixel stripe when a camera looks down a long service apron.
float SLStroke(float s,float h,float f){
    float a=abs(s);
    return saturate((min(h,a+f)-max(-h,a-f))/max(.0002,2.*f));
}
float SLBox(float2 q,float2 extent,float2 f){
    return SLStroke(q.x,extent.x,f.x)*SLStroke(q.y,extent.y,f.y);
}
float SLPeriod(float x,float pitch){
    return (frac(x/pitch+.5)-.5)*pitch;
}
float SLHatch(float2 q,float w,float h,float pitch,float2 f){
    float2 halfBox=float2(w,h)*.5;
    float rim=SLBox(q,halfBox+.058,f)-SLBox(q,halfBox-.058,f);
    float d=SLPeriod(q.x-q.y+.5*(w-h)-.12,pitch);
    float bars=SLStroke(d,.103,f.x+f.y)*SLBox(q,halfBox-.045,f);
    return max(.81*rim,.76*bars);
}
float SLWalk(float2 q,float w,float h,float2 f){
    float t=SLPeriod(q.y-.5*h,h);
    float z=SLStroke(t,.174,f.y);
    return .86*z*SLBox(q,float2(w*.5,h*2.),f);
}
float SLArrow(float2 q,float2 f){
    float shank=SLBox(q+float2(0.,.64),float2(.122,.836),f);
    float aq=abs(q.x);
    float head=saturate(.5+(1.48-q.y-2.124*aq)/(2.*f.y+4.248*f.x))
              *saturate(.5+(q.y-.23+.276*aq)/(2.*f.y+.552*f.x));
    return max(head,shank)*.82;
}
// Thin industrial markings are evaluated in original metre coordinates at
// short range. The common survey sheet handles their measured distant mean.
float2 SLNearPaint(float2 p,float2 f,float2 prior)
{
    float x=p.x,z=p.y;
    float yellow=0.,white=0.;
    if(x< -43. && z< -40.){
        float2 edge=abs(p+float2(61.505,-0.))-float2(11.112,0.);
        float run=SLStroke(z+50.891,8.155,f.y);
        white=.808*SLStroke(abs(edge.x)-.811,.054,f.x)*run;
        white=max(white,.78*SLStroke(abs(z+42.906)-.797,.056,f.y)*SLStroke(x+61.47,11.02,f.x));
        white=max(white,.87*SLBox(float2(abs(x+63.085)-1.755,z+64.16),float2(.0645,3.832),f));
        white=max(white,SLWalk(p+float2(63.122,61.757),2.998,.568,f));
        if(z< -59.5){
            float2 station=x< -65.?float2(-68.46,3.296):float2(-57.335,7.246);
            yellow=SLHatch(p-float2(station.x,-60.915),station.y,1.003,.88,f);
        }
    }else if(x< -66. && z< -16.){
        float2 q=p-float2(-79.35+clamp(round((x+79.35)/5.85),-1.,1.)*5.85,-21.252);
        yellow=.93*SLBox(float2(abs(q.x)-2.207,q.y),float2(.0625,2.25),f);
        if(abs(x+79.35)>2.93){
            yellow=max(yellow,SLHatch(q+float2(0.,1.772),4.498,.916,.88,f));
            white=SLArrow(q-float2(0.,.422),f);
        }
        white=max(white,SLWalk(p+float2(90.86,20.149),2.722,.637,f));
    }else if(x< -43. && x> -66. && z< -3.5){
        yellow=SLHatch(p+float2(56.69,6.6),4.075,1.021,.88,f);
        yellow=max(yellow,.91*SLBox(float2(abs(x+50.6565)-1.3285,z+10.464),float2(.094,4.477),f));
        white=SLArrow(p+float2(50.715,11.62),f);
    }else if(x>56. && z< -57.5){
        float a=x<86.?80.66:91.39;
        yellow=SLHatch(p-float2(a,-61.791),3.31,1.21,.88,f);
        yellow=max(yellow,.919*SLBox(float2(abs(x-86.)-3.465,z+63.121),float2(.085,2.682),f));
        white=SLArrow((p-float2(x>86.?87.79:84.15,-63.49))*float2(1.,x>86.?1.:-1.),f);
    }else if(x>56. && z<19.){
        float xx=x<86.?66.406:105.553;
        white=.70*SLBox(float2(abs(x-xx)-.494,z+22.),float2(.058,37.85),f);
        if(x<65.4 && x>62.7)return prior;
    }else if(abs(x)<31. && z< -16.){
        yellow=SLHatch(float2(abs(x)-10.476,z+18.742),9.43,1.033,.88,f);
        yellow=max(yellow,.86*SLBox(float2(abs(x)-3.95,z+20.648),float2(.0715,3.4875),f));
        white=SLWalk(p+float2(0.,25.624),5.484,.632,f);
        if(abs(x)>5. && z< -20.)yellow=max(yellow,prior.y);
    }else if(z>12. && z<30. && abs(x-1.94)<4.4){
        float dx=abs(x-1.92);
        float dy=min(abs(z-15.5),min(abs(z-21.1),abs(z-28.)));
        float2 q=float2(dx-1.89,dy);
        yellow=.87*(SLBox(q,float2(.907,.854),f)-SLBox(q,float2(.787,.734),f));
        white=.75*SLBox(float2(dx-2.955,SLPeriod(z-15.476,1.835)),float2(.0625,.556),f);
        white*=SLStroke(z-21.91,6.99,f.y);
    }else if(z>44. && z<55. && x>=32. && x<60.){
        float lane=x<39.635?36.58:x<45.73?42.69:x<52.09?48.77:55.41;
        float dx=x-lane;
        yellow=.91*SLBox(float2(abs(dx)-2.258,z-50.34),float2(.078,3.8025),f);
        yellow=max(yellow,SLHatch(float2(dx,z-47.142),4.58,1.151,1.096,f));
        white=SLArrow(float2(dx,z-51.285),f);
    }else if(z>44. && z<49.4 && x<32.){
        float2 gate=x< -25.?float2(-60.,-28.):x<2.?float2(-22.,-2.):float2(6.,31.2);
        white=.82*SLBox(float2(x-.5*(gate.x+gate.y),abs(z-46.3175)-.9155),float2(.5*(gate.y-gate.x),.059),f);
        white=max(white,.66*SLBox(float2(SLPeriod(x+57.9985,2.386),z-46.291),float2(.8015,.0565),f)
                      *SLStroke(x+13.55,45.25,f.x));
        float2 head=x<0.?float2(-11.463,48.295):float2(22.821,48.462);
        yellow=SLHatch(p-head,x<0.?18.559:20.95,x<0.?.896:.86,.88,f);
    }else if(z>38. && z<=44.){
        white=.66*SLBox(float2(SLPeriod(x+57.9985,2.386),z-42.43),float2(.8015,.0565),f)
                    *SLStroke(x+13.55,45.25,f.x);
        float anchor=x< -51.?-58.:x< -29.?-46.5:x<5.?-14.:x<33.5?25.:x<50.?46.5:58.;
        white=max(white,SLArrow(float2(z-41.,x-anchor),f.yx));
    }else if(z>52. && x>61.) {
        white=.8*SLBox(float2(abs(x-63.395)-.925,z-72.608),float2(.0615,17.182),f);
    }else return prior;
    return float2(white,yellow);
}
#endif

