using System;
using static System.Math;

namespace CarTwin.Runtime
{
    // Straight runs from CSP 01 share the spawn tangents. Only the fixed-hub
    // survey robot pivots in place. The pickup and washer turn on the original
    // rear-axle approach solver after stopping at the junction.
    internal sealed class FlowFRoute : DriveDVehicle.Guidance
    {
        internal const float Row=-350f, Shoulder=-20f;
        internal static float East => DriveDSite.Repair.x;
        internal static float West => DriveDSite.Wash.x;
        readonly DriveDPath.Chassis chassis;
        readonly Leg[] legs=new Leg[4];
        int index,count;
        double elapsed,duration,prior;
        internal float Progress => Complete ? 1 : (float)(elapsed/duration);
        internal bool Complete => index==count;
        internal bool Admits(DriveDPose p) => count>0 && Near(p,legs[0].start);
        internal static bool Near(DriveDPose p,DriveDPose target) =>
            Abs(p.x-target.x)<.0005 && Abs(p.z-target.z)<.0005 &&
            Abs(IEEERemainder(p.yaw-target.yaw,360))<.002 && p.speed==0 && p.steer==0;
        internal static DriveDPose Face(float x) => new DriveDPose { x=x,z=Row };

        internal FlowFRoute(string id,string step)
        {
            chassis=new DriveDPath.Chassis(id);
            if(step=="patrol" && id=="CAR_003")
            {
                Run(DriveDPath.Spawn(id),0,Row);
                Pivot(90);
                Run(Last,East,Row);
                Pivot(0);
            }
            else if((step=="to_west" || step=="clear") && id=="CAR_003")
            {
                Pivot(270,Face(step=="to_west"?East:West));
                Run(Last,step=="to_west"?West:Shoulder,Row);
                if(step=="to_west")Pivot(0);
            }
            else if(step=="repair_trip" && id=="CAR_002" || step=="wash_trip" && id=="CAR_001")
                Run(DriveDPath.Spawn(id),0,Row);
        }

        struct Leg
        {
            internal DriveDPose start,end;
            internal double at,time,ramp,distance,velocity,turn;
        }
        DriveDPose Last => legs[count-1].end;

        void Run(DriveDPose start,float x,float z)
        {
            double dx=x-start.x,dz=z-start.z;
            double length=Sqrt(dx*dx+dz*dz);
            // A half cosine on velocity starts and stops at zero acceleration.
            // Its peak slope is PI/2 times the mean slope.
            double v=Min(chassis.MaxSpeed,Sqrt(2*length*chassis.Accel/PI));
            double ramp=PI*.5*v/chassis.Accel;
            double seconds=length/v+ramp;
            var end=new DriveDPose{x=x,z=z,yaw=start.yaw};
            legs[count++]=new Leg{start=start,end=end,at=duration,time=seconds,ramp=ramp,
                velocity=v,distance=length};
            duration+=seconds;
        }

        void Pivot(float yaw,DriveDPose? initial=null)
        {
            DriveDPose start=initial??Last,end=start;
            end.yaw=yaw;
            double turn=IEEERemainder(yaw-start.yaw,360);
            // Quintic ease: peak yaw rate 1.875 * turn / time.
            double seconds=1.875*Abs(turn)/chassis.TurnRate;
            legs[count++]=new Leg{start=start,end=end,at=duration,time=seconds,turn=turn};
            duration+=seconds;
        }

        public float Step(ref DriveDPose pose,float dt)
        {
            if(Complete || !(dt>0))return 0;
            var leg=legs[index];
            // Keep the stopped pose for at least one sample between translation
            // and rotation, so a single frame never double-counts a wheel arc.
            elapsed=Min(leg.at+leg.time,elapsed+Min(.1,dt));
            double t=elapsed-leg.at;
            if(elapsed>=leg.at+leg.time)
            {
                double rest=leg.distance-prior;
                pose=leg.end;
                prior=0;
                index++;
                return (float)rest;
            }
            if(leg.turn!=0)
            {
                double s=t/leg.time;
                pose.yaw=DriveDPath.Heading(leg.start.yaw+leg.turn*s*s*s*(10+s*(6*s-15)));
                return 0;
            }
            double half=Min(t,leg.time-t);
            double a=PI*half/leg.ramp;
            double v=leg.velocity;
            double d=half<leg.ramp ? .5*v*(half-leg.ramp/PI*Sin(a)) : v*(half-.5*leg.ramp);
            if(t>leg.time*.5)d=leg.distance-d;
            pose.x=(float)(leg.start.x+(leg.end.x-leg.start.x)*d/leg.distance);
            pose.z=(float)(leg.start.z+(leg.end.z-leg.start.z)*d/leg.distance);
            pose.speed=(float)(3.6*v*(half<leg.ramp?.5*(1-Cos(a)):1));
            float ds=(float)(d-prior);
            prior=d;
            return ds;
        }
    }
}
