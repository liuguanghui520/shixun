using System;

namespace CarTwin.Runtime
{
    // No scene objects or renderer state. A stop follows a short, ordered
    // retreat from the current physical coordinates, even midway through a pass.
    internal sealed class WashCControl
    {
        internal const float Left = -1.45f, Right = 1.45f;
        internal struct Pose
        {
            public float arm,turn,lift,seat,shift,dock;
            public float lane => shift<.5f ? Left : Right;
        }
        static readonly string[] Names = {
            "idle","dock","extendL","rotateL","lowerL","seatL","up","unseatL","stowL","shift",
            "extendR","rotateR","raiseR","seatR","down","unseatR","stowR","home","done","abort"
        };
        const int Done=18, Abort=19;
        static readonly double[] Seconds = {
            0,4.8,4,1.7,.45,.75,7.5,.75,9.1,4,4,1.7,3.4,.75,7.5,.75,5.7,8.8
        };
        int leg;
        double time;
        internal bool Loop,Spray=true;
        internal float Rate=1;
        internal string Camera="auto";
        internal string Phase => Names[leg];
        internal bool Active => (leg>0 && leg<Done) || leg==Abort;
        internal bool Aborting => leg==Abort;
        internal bool Paused { get; private set; }
        internal Pose Current { get; private set; }
        internal float PhaseT { get; private set; }
        internal float Progress
        {
            get
            {
                if(leg==Done)return 1;
                if(leg==Abort)return PhaseT;
                double elapsed=time;
                for(int i=1;i<leg;i++)elapsed+=Seconds[i];
                return (float)(elapsed/65.65);
            }
        }
        internal bool NewCycle { get; private set; }
        internal float Delta { get; private set; }
        internal float Spin { get; private set; }
        internal bool Running => Active && !Paused && rpm>0;
        internal bool Wiping => Running && !Aborting && (leg==6 || leg==14);
        internal double Rpm => Paused ? 0 : rpm;
        double rpm,parkDuration,parkArc,parkAngle,parkVelocity;
        Pose escape;
        double retractTime;

        // Cubic position and velocity-continuous, short eased ends for long
        // sweeps. Centre travel is almost uniform rather than stop/go streaks.
        static float Ease(double x)
        {
            if (x<=0) return 0;
            if (x>=1) return 1;
            return (float)(x*x*(3-2*x));
        }
        static float Sweep(double x)
        {
            const double edge=.12;
            if (x<=0) return 0;
            if (x>=1) return 1;
            if (x<edge) return (float)(.5*x*x/(edge*(1-edge)));
            if (x>1-edge) return 1f-Sweep(1-x);
            return (float)((x-.5*edge)/(1-edge));
        }
        internal bool Start()
        {
            if (Active) return false;
            leg=1;time=0;PhaseT=0;Delta=Spin=0;Paused=NewCycle=false;
            rpm=0;
            Current=default;
            return true;
        }
        internal bool Pause(bool paused)
        {
            if (!Active || Aborting || Paused==paused) return false;
            Paused=paused;Delta=0;
            return true;
        }
        internal bool Stop()
        {
            if (!Active || Aborting) return false;
            escape=Current;parkVelocity=Rpm*6;parkAngle=Spin;
            parkArc=parkAngle==0&&parkVelocity==0?0:360-parkAngle;
            if(parkArc<.12*parkVelocity)parkArc+=360;
            // Cubic parking move with matching initial speed. Never reverse
            // or reset an arbitrary live spin phase to zero at stow.
            parkDuration=parkArc>0?Math.Min(1.4,Math.Max(.24,2*parkArc/Math.Max(1,parkVelocity))):0;
            leg=Abort;time=0;PhaseT=0;Paused=NewCycle=false;Delta=0;
            retractTime=Math.Max(parkDuration,Retract(ref escape,0,true));
            return true;
        }
        internal void Reset()
        {
            leg=0;time=0;PhaseT=0;Spin=Delta=0;rpm=0;Paused=NewCycle=false;Current=default;
        }
        // Retract the normal axis first, then the guide, the complete head
        // rotation, the arm itself, then the drive. Empty phases take no time.
        static double Back(ref float value, double seconds, ref double remaining, bool survey)
        {
            if (value<=0) return 0;
            double d=seconds*Math.Sqrt(value);
            if (!survey)
                value=remaining>=d ? 0f : value*(1f-Ease(remaining/d));
            remaining-=d;
            return d;
        }
        static double Retract(ref Pose p,double t,bool survey)
        {
            double d=Back(ref p.seat,.75,ref t,survey);
            d+=Back(ref p.lift,3.4,ref t,survey);
            d+=Back(ref p.turn,1.7,ref t,survey);
            d+=Back(ref p.arm,4,ref t,survey);
            d+=Back(ref p.shift,4,ref t,survey);
            double route=4.8*p.dock;
            if (!survey && t>0) p.dock=(float)Math.Max(0,p.dock-t/4.8);
            return d+route;
        }
        static Pose Sample(int stage,double t)
        {
            var p=new Pose();
            double s=t/Seconds[stage];
            p.dock=1;
            if (stage==1) { p.dock=(float)Math.Min(1,t/4.58); return p; }
            if (stage==17)
            {
                p.shift=1f-Ease((t-.21)/3.58);
                p.dock=1f-(float)Math.Max(0,(t-4)/4.8);
                return p;
            }
            if (stage==9) {p.shift=Ease((t-.21)/3.58);return p;}
            if (stage>9) {p.shift=1;stage-=8;}
            p.arm=1;
            if (stage==2) {p.arm=Sweep(s);return p;}
            if (stage==3) {p.turn=Ease(s);return p;}
            p.turn=1;
            bool right=p.shift==1;
            if (stage==4) {p.lift=right ? Ease(t/3.18) : 0;return p;}
            if (stage==5) {p.lift=p.shift;p.seat=Ease(s);return p;}
            if (stage==6)
            {
                float v=Sweep((t-.21)/7.08);
                p.seat=1;p.lift=right?1-v:v;return p;
            }
            if (stage==7) {p.lift=1-p.shift;p.seat=1-Ease(s);return p;}
            if (!right) {p.lift=1-Ease(t/3.4);t-=3.4;}
            p.turn=1-Ease(t/1.7);
            p.arm=1-Sweep((t-1.7)/4);
            return p;
        }
        void SpinProfile()
        {
            // Each pass integrates to exactly 13 turns. 0.3 s smooth
            // acceleration and deceleration happen off glass, 7.5 s at
            // 100 rpm in contact. Angles are sampled from the clock, not dt.
            if(Aborting && time<parkDuration)
            {
                double u=time/parkDuration,v=1-u;
                Spin=(float)((parkAngle+parkArc*u*u*(3-2*u)+parkVelocity*parkDuration*u*v*v)%360);
                rpm=Math.Max(0,parkArc*u*v/parkDuration+parkVelocity*v*(1-3*u)/6);
                return;
            }
            int stage=leg>=10?leg-8:leg;
            if(stage==6){rpm=100;Spin=(float)((90+600*time)%360);return;}
            if((stage==5 && time>.45) || (stage==7 && time<.30))
            {
                double u=stage==5?(time-.45)/.3:1-time/.3;
                double angle=180*u*u*u*(1-.5*u);
                Spin=(float)(stage==5?angle:360-angle);
                rpm=100*u*u*(3-2*u);
                return;
            }
            rpm=Spin=0;
        }
        internal void Tick(float dt)
        {
            Delta=0;NewCycle=false;
            if (!Active || Paused || !(dt>0) || float.IsInfinity(dt)) return;
            // Keep at least one observation on each contact edge even at
            // maximum playback rate on a slow device.
            double advance=Math.Min(dt,.1f)*Rate;
            Delta=(float)advance;
            time+=advance;
            if (Aborting)
            {
                if (time>=retractTime) {Reset();return;}
                var p=escape;Retract(ref p,time,false);Current=p;
                PhaseT=(float)(time/retractTime);
                SpinProfile();
                return;
            }
            while (time>=Seconds[leg])
            {
                time-=Seconds[leg];
                if (++leg==Done)
                {
                    if (!Loop)
                    {
                        PhaseT=1;Current=default;Spin=Delta=0;return;
                    }
                    leg=1;NewCycle=true;Spin=0;
                }
            }
            PhaseT=(float)(time/Seconds[leg]);
            var pose=Sample(leg,time);
            Current=pose;
            SpinProfile();
        }
    }

    // Ackermann steering on a level service lane. Parameterize the REAR axle
    // by x. At the end of the first manoeuvre the tangent and curvature are
    // both exactly zero, suitable for a 2.9 m straight reverse translation.
    internal readonly struct WashCLane
    {
        internal const double Front=1.96, Rear=1.94, Track=.91, Radius=.58975;
        const double R=175.4, StartAngle=6.5/R, DockX=6.6, DockZ=-175.226;
        static readonly double X0=R*Math.Sin(StartAngle)+Rear*Math.Cos(StartAngle);
        static readonly double Z0=-R*Math.Cos(StartAngle)+Rear*Math.Sin(StartAngle);
        static readonly double M=Math.Tan(StartAngle);
        static readonly double DX=DockX+Rear-X0;
        // Integral of 1 - smoothstep over [0,1] is 1/2.
        static readonly double Reverse=2*(DX-(DockZ-Z0)/M);
        static readonly double Forward=Reverse-DX;
        internal readonly double rearX,rearZ,theta,curvature;
        // Preserve the measured suspension, steering and hub increments of
        // the original route. Translate only the final world-space root.
        internal float X => (float)(rearX-Rear*Math.Cos(theta)+DriveDSite.WashOffset.x);
        internal float Z => (float)(rearZ-Rear*Math.Sin(theta)+DriveDSite.WashOffset.z);
        internal float Yaw => (float)(-90-theta*180/Math.PI);
        static double Ease(double p)=>p*p*(3-2*p);
        internal WashCLane(WashCControl.Pose pose)
        {
            if(pose.dock>=1)
            {
                rearX=DockX+Rear+2.9*pose.shift;rearZ=DockZ;theta=curvature=0;
                return;
            }
            // Leave a 0.32 s stop between the two legs.
            double t=pose.dock*4.8;
            if(t<=2.36)
            {
                double d=Forward*Ease(Math.Min(1,t/2.04));
                rearX=X0-d;rearZ=Z0-M*d;theta=StartAngle;curvature=0;
                return;
            }
            double u=Ease((t-2.36)/2.44), m=M*(1-Ease(u));
            rearX=X0-Forward+Reverse*u;
            rearZ=Z0-Forward*M+M*Reverse*(u-u*u*u+.5*u*u*u*u);
            theta=Math.Atan(m);
            curvature=6*M*u*(1-u)/(Reverse*Math.Pow(1+m*m,1.5));
        }
        internal double Steer(int wheel)
        {
            if(wheel>=2) return 0;
            double r=1+(wheel==0?-Track:Track)*curvature;
            return -Math.Atan2((Front+Rear)*curvature,r)*180/Math.PI;
        }
        internal double Travel(WashCLane prior,int wheel)
        {
            double signed=prior.rearX-rearX;
            if (signed==0) return 0;
            var dz=prior.rearZ-rearZ;
            double ds=Math.Sqrt(signed*signed+dz*dz)*(signed>0?1:-1);
            double da=theta-prior.theta;
            var d=ds+(wheel%2==0?-Track:Track)*da;
            if(wheel>=2) return d;
            var df=da*(Front+Rear);
            return Math.Sqrt(d*d+df*df)*(ds>0?1:-1);
        }
    }
}
