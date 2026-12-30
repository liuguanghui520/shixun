using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // Pure, seekable photography. Coordinates use the existing station datum.
    // There is no vehicle pose, light, exposure or environment write in this sampler.
    internal static class CinemaDirector
    {
        public const float Duration=40f;

        internal struct Framing
        {
            internal Vector3 eye, target;
            internal float fov, near, shadow;
        }

        public static int Cut(float t)
            => t<7f ? 1 : t<13f ? 2 : t<20f ? 3 : t<26f ? 4 : t<33f ? 5 : 6;

        // The path retains finite velocity either side of each edit. A small
        // speed ramp in the middle avoids an abrupt accelerate-stop cadence.
        static float Travel(float t,float start,float duration)
        {
            float u=Clamp01((t-start)/duration);
            return u-.014f*Sin(2*PI*u);
        }

        // Bearing increases from south towards east.
        static Vector3 Arc(float bearing,float distance,float height)
        {
            float a=bearing*Deg2Rad;
            return new Vector3(Sin(a)*distance,height,-Cos(a)*distance);
        }

        static Framing Compose(Vector3 eye,Vector3 target,float fov,float near,float shadow,float aspect,float shift=0)
        {
            Vector3 d=target-eye;
            // Move the point of interest off centre without rolling the horizon.
            float leeway=Clamp01((aspect-.55f)/1.05f);
            Vector3 right=new Vector3(d.z,0,-d.x).normalized;
            float size=d.magnitude*2*Tan(.5f*fov*Deg2Rad)*Min(2.1f,aspect);
            return new Framing {eye=eye, target=target+right*(size*shift*leeway),
                fov=fov,near=near,shadow=shadow};
        }

        // The live route always uses the same station coordinates. Negative
        // azimuth tracks along the west side of the mirror field.
        public static Framing At(float seconds,float aspect,float convoyPhase,int alternative=-1)
        {
            float t=Clamp(seconds,0,Duration);
            float narrow=Clamp01((1.5f-aspect)/.94f);
#if UNITY_EDITOR
            if(alternative>=0)return Proof(t,aspect,convoyPhase,narrow,alternative);
#endif
            float u;
            switch(Cut(t))
            {
                case 1:
                    // Southeast across the main tower. Turn towards the south
                    // to reveal the sunlit edge against the shaded ridges.
                    u=Travel(t,0,7);
                    return Compose(Arc(55.4f-6.8f*u,813-15*u,215+23*u),new Vector3(0,125,0),
                        25.2f+5*narrow,1.9f,44,aspect,.129f);
                case 2:
                    // Cross the outboard edge of row 489, looking along the
                    // frames. Elevation clears the full tracking envelope.
                    u=Travel(t,7,6);
                    return Compose(Arc(-74.11f+3.72f*u,500.19f-7.4f*u,6.48f+.48f*u),
                        new Vector3(0,21+7*u,0),56.4f+2.7f*narrow,.16f,48,aspect,-.162f);
                case 3:
                    // Lateral move past the red tank, keeping the return
                    // pipe and second stair in the same line of sight.
                    u=Travel(t,13,7);
                    // Keep the near tank's west rim and the far tank's stair
                    // in frame down to square. Portrait favours the far tank.
                    float portrait=Clamp01((1.06f-aspect)/.5f);
                    float tankLens=FitWidth(36.5f,aspect,1.06f);
                    return Compose(new Vector3(-68+20*u,18.6f+3.65f*u,1+4*u),
                        new Vector3(Lerp(-20-7.3f*u,-7.5f,portrait),7.3f,70),tankLens,
                        .36f,112,aspect);
                case 4:
                    // Begin at eye level then dip to the tyres. The camera
                    // keeps its own lateral motion when the convoy stops.
                    u=Travel(t,20,6);
                    float c=Cos(convoyPhase),s=Sin(convoyPhase);
                    Vector3 across=new Vector3(c,0,-s),south=new Vector3(-s,0,-c);
                    if(aspect<1.05f)
                        return Compose(across*(-20.3f+5.8f*u)+south*187.4f+Vector3.up*(4.65f+1.22f*u),
                            south*180.8f+Vector3.up*1.43f,41+12*narrow+3*Clamp01((.53f-aspect)*10),.08f,44,aspect);
                    // Ease the push before the two escorts reach the edges.
                    // At the depot both nearby lamp masts stay in the gaps
                    // between vehicles. There is no pole or vehicle override.
                    float push=u+.56f*u*(1-u);
                    Vector3 eye=across*(-18.12f+4.8f*push)+south*(173.56f+1.58f*push)+
                        Vector3.up*(1.37f-.78f*u);
                    return Compose(eye,south*180.5f+Vector3.up*(1.22f+.12f*u),
                        FitWidth(34.2f,aspect,1.05f),.075f,44,aspect);
                case 5:
                    // The receiver is seen against a higher, bluer region
                    // of sky. Hold the lattice silhouette through the arc.
                    u=Travel(t,26,7);
                    return Compose(Arc(55-12*u,173-7*u,151+13*u),new Vector3(0,220.7f,0),
                        24.3f+6*narrow,.8f,54,aspect,.109f);
                default:
                    return FullField(Travel(t,33,7),aspect);
            }
        }

        static float FitWidth(float vertical,float aspect,float minimum)
        {
            if(aspect>=16f/9f)return vertical;
            float slope=Tan(.5f*vertical*Deg2Rad)*(16f/9f)/Max(minimum,aspect);
            return 2*Rad2Deg*Atan(slope);
        }

        static Framing FullField(float u,float aspect)
        {
            // The camera sees a projected ellipse, whose centre is closer
            // than the tower. Aim halfway between the near/far rim angles.
            // Back up in portrait so the whole field fits at a normal FOV.
            const float radius=982;
            float lens=36+13*Clamp01((1.73f-aspect)/1.25f);
            float slope=Max(.35f,aspect)*Tan(lens*.5f*Deg2Rad)*.874f;
            float range=Max(1920,radius*Sqrt(.8f+1/(slope*slope))/1.118f);
            float d=range*(1+.049f*u);
            float height=range*(.509f+.025f*u);
            float angle=.5f*(Atan2(height,d-radius)+Atan2(height,d+radius));
            float bearing=4+3.1f*u*Min(1,3300/range);
            return Compose(Arc(bearing,d,height),Arc(bearing,d-height/Tan(angle),0),
                lens,3,44,aspect);
        }

#if UNITY_EDITOR
        // Three isolated gold-light optical studies. Locate an eye on the ray
        // from a point inside one facet to the receiver's near wall, reflected
        // through the real tracking normal. The mirror and its shader are
        // untouched. These are not cuts or station views in the player.
        static Framing MirrorProof(int choice,float aspect)
        {
            Vector3 pivot=SolarPark.Trial+Vector3.up*3.5f;
            Vector3 sun=new Vector3(-.97f,.42f,-.20f).normalized;
            Vector3 hot=new Vector3(0,232,0);
            Vector3 n=(sun+(hot-pivot).normalized).normalized;
            Vector3 right=new Vector3(-n.z,0,n.x).normalized;
            Vector3 down=Vector3.Cross(n,right);
            Vector3 center=pivot+.35f*n;
            // pin (m), reflected path length to eye (m), aim on glass (m), VFOV.
            float x,y,d,ax,ay,lens;
            if(choice==3){x=.8f;y=-.6f;d=9.5f;ax=.42f;ay=.59f;lens=43.2f;}
            else if(choice==4){x=2.27f;y=-1.86f;d=7.6f;ax=.51f;ay=-.63f;lens=24.5f;}
            else {x=-.75f;y=.64f;d=9.8f;ax=-1.07f;ay=.84f;lens=9.4f;}
            Vector3 pin=center+x*right+y*down;
            Vector3 wall=hot+9*new Vector3(pin.x,0,pin.z).normalized;
            Vector3 eye=pin+d*Vector3.Reflect((pin-wall).normalized,n);
            return Compose(eye,center+ax*right+ay*down,lens,.1f,30,aspect);
        }

        // Preserve the photographed B alternatives for exact comparisons.
        // Their code and selector are stripped from the WebGPU player.
        static Framing Proof(float t,float aspect,float convoyPhase,float narrow,int choice)
        {
            if(choice>=3 && choice<=5)return MirrorProof(choice,aspect);
            float u;
            switch(Cut(t))
            {
                case 1: // Long lens, looking west over the field from the east shoulder.
                    u=Travel(t,0,7);
                    if(choice==1)
                        return Compose(Arc(85+6*u,829-15*u,138+21*u),new Vector3(0,128,0),
                            24.5f+narrow*5,1.9f,44,aspect,-.115f);
                    if(choice==2)
                        return Compose(Arc(121-6*u,770+10*u,328-21*u),new Vector3(0,128,0),
                            24.8f+narrow*5,1.9f,44,aspect,.13f);
                    return Compose(Arc(60+6*u,810-14*u,219+25*u),new Vector3(0,126,0),
                        25+narrow*5,1.9f,44,aspect,.135f);

                case 2: // A level pass above the swept envelope of the 6 x 5 m dishes.
                    u=Travel(t,7,6);
                    if(choice==1)
                        return Compose(Arc(-123+3.4f*u,484-9*u,8.4f+.9f*u),new Vector3(0,73,0),
                            51+narrow*6,.21f,48,aspect,-.058f);
                    if(choice==2)
                        return Compose(Arc(25-3*u,542-9*u,7.7f+1.5f*u),new Vector3(0,68,0),
                            47+narrow*7,.20f,48,aspect,.065f);
                    return Compose(Arc(-69+3.4f*u,496-9*u,7.85f+1.12f*u),new Vector3(0,68,0),
                        49+narrow*6,.21f,48,aspect,.066f);

                case 3: // Southern pipe corridor, on the island side of the tower.
                    u=Travel(t,13,7);
                    if(choice==1)
                        return Compose(new Vector3(16+10*u,15+3*u,27-2*u),
                            new Vector3(-19-5*narrow,7,70),41+17*narrow,.35f,103,aspect);
                    if(choice==2)
                        return Compose(new Vector3(-94+8*u,24-4*u,37-6*u),
                            new Vector3(-20-9*narrow,7,69),32+20*narrow,.5f,110,aspect);
                    return Compose(new Vector3(-64+15*u,22+3*u,9+2*u),
                        new Vector3(-14-9*narrow,7,70),36+19*narrow,.4f,110,aspect);

                case 4: // Concentric travelling camera. The existing convoy controls its own phase.
                    u=Travel(t,20,6);
                    if(choice==1)
                        return Compose(new Vector3(-77+10*u,2.10f+u*.91f,-72-2*u),
                            new Vector3(-61,3.25f,-51),29+17*narrow,.12f,54,aspect,.041f);
                    if(choice==2)
                        return Compose(new Vector3(67+7*u,2.7f+1.7f*u,-41+1.5f*u),
                            new Vector3(78,3.25f,-28),34+14*narrow,.10f,45,aspect,-.058f);
                    float c=Cos(convoyPhase),s=Sin(convoyPhase);
                    Vector3 across=new Vector3(c,0,-s),south=new Vector3(-s,0,-c);
                    // Follow ahead of the vehicles. Looking across the lane from
                    // the inside separates the three silhouettes in landscape.
                    // In portrait the far shoulder stacks them in depth instead.
                    Vector3 look=south*180+Vector3.up*1.42f;
                    if(aspect<1.05f)
                        return Compose(across*(-21+6.7f*u)+south*190.6f+Vector3.up*(4.9f+1.2f*u),
                            look,38+9*narrow,.083f,44,aspect);
                    float framing=Clamp01((1.78f-aspect)/.73f);
                    Vector3 chase=across*(-18.6f+5f*u-2.8f*framing)+south*171.4f+
                                  Vector3.up*(1.95f+.67f*u);
                    return Compose(chase,look,36+16*framing,.083f,44,aspect);

                case 5: // Receiver and the top service decks. Move across the exposed tube faces.
                    u=Travel(t,26,7);
                    if(choice==1)
                        return Compose(Arc(-124+10*u,151-6*u,265-9*u),
                            new Vector3(0,223.8f,0),21.8f+8*narrow,.8f,54,aspect,-.072f);
                    if(choice==2)
                        return Compose(Arc(64-9*u,165-9*u,174+11*u),
                            new Vector3(0,221,0),23+8*narrow,.75f,54,aspect,.082f);
                    return Compose(Arc(-48+9*u,139-4*u,193+10*u),
                        new Vector3(0,222,0),23.8f+7*narrow,.7f,54,aspect,.072f);

                default: // Oblique aerial pulling back along the main field radii.
                    u=Travel(t,33,7);
                    if(choice==1)
                        return Compose(Arc(113-3*u,1675+93*u,782+52*u),new Vector3(0,15,0),
                            35+12*narrow,3,44,aspect,-.075f);
                    if(choice==2)
                        return Compose(Arc(-39+3*u,1348+87*u,1140-39*u),new Vector3(0,0,-163),
                            42+10*narrow,3,44,aspect,.067f);
                    return Compose(Arc(4+3*u,1775+80*u,940+44*u),new Vector3(0,14,-114),
                        37+11*narrow,3,44,aspect,.051f);
            }
        }
#endif
    }
}
