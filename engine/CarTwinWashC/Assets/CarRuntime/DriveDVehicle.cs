using System;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // A slot outlives both renderer roles (active rig and unselected escort).
    // Positions, suspension input and hub turns all derive from one motion step.
    internal sealed class DriveDVehicle
    {
        // Additional guided drives still go through the same swept body,
        // tyre and suspension step as a departure. No renderer-only travel.
        internal interface Guidance { float Step(ref DriveDPose pose,float dt); }
        internal readonly string Id;
        internal DriveDPose Pose;
        internal readonly float[] Wheels = new float[4], Hubs = new float[2];
        internal double Metres, WheelDegrees;
        internal float Lateral, Longitudinal;
        readonly float radius, halfFront, halfRear, wheelbase, limit, brakeG;
        readonly bool observer;
        DriveDPatrol route;
        internal bool Patrol { get; private set; }
        internal bool Yielding { get; private set; }
        internal bool Obstructed { get; private set; }
        internal int Laps => route?.Laps ?? 0;
        internal string Phase => Patrol ? route.Phase : "";

        internal DriveDVehicle(string id)
        {
            Id=id;
            Pose=DriveDPath.Spawn(id);
            bool cleaner=id=="CAR_001";
            observer=id=="CAR_003";
            radius=cleaner?.58975f:observer?.168f:.38815f;
            halfFront=cleaner?.91f:observer?.283f:.7675f;
            halfRear=cleaner?.91f:observer?.283f:.775f;
            wheelbase=cleaner?3.9f:observer?.512f:3.085f;
            limit=cleaner?18f:22f;
            brakeG=(float)new DriveDPath.Chassis(id).Decel/9.81f;
        }

        internal bool BeginPatrol()
        {
            if(Patrol)return true;
            if(route==null)route=new DriveDPatrol(Id);
            return Patrol=route.Start(Pose);
        }
        internal void TakeOver() => Patrol=false;
        internal void Stop()
        {
            Patrol=Yielding=Obstructed=false;
            Pose.speed=0;
            Lateral=Longitudinal=0;
        }

        internal bool BlockedBy(DriveDPose test,DriveDVehicle[] cars,float margin)
        {
            foreach(var other in cars)
                if(other!=this && DriveDPath.Overlap(Id,test,other.Id,other.Pose,margin))return true;
            return false;
        }
        internal void Tick(float throttle,float turn,bool brake,float dt,DriveDAlign align,DriveDVehicle[] cars,
            bool departing=false,Guidance guidance=null)
        {
            if(dt<=0)return;
            Yielding=false;
            if(Patrol && align==null)
            {
                foreach(var other in cars)
                    if(other!=this && other.Patrol &&
                        DriveDPath.YieldAtCrossing(Id,Pose,other.Id,other.Pose))
                    {
                        Yielding=true;
                        Obstructed=false;
                        Longitudinal=Clamp(-Pose.speed/(3.6f*dt*9.81f),-brakeG,brakeG);
                        Pose.speed=Lateral=0;
                        return;
                    }
            }
            var prior=Pose;
            float before=Pose.speed,heading=Pose.yaw;
            float signed=guidance!=null ? guidance.Step(ref Pose,dt) :
                align!=null ? align.Step(ref Pose,dt) :
                Patrol ? route.Step(ref Pose,dt) :
                DriveDMotion.Step(Id,ref Pose,throttle,turn,brake,dt);
            Obstructed=false;
            // Include the turn of the outside corner in the sweep. One
            // 100 ms render step can be longer than the inspection robot.
            float theta=DeltaAngle(prior.yaw,Pose.yaw);
            int slices=Max(1,CeilToInt((Abs(signed)+Abs(theta)*Deg2Rad*6f)/.12f));
            for(int s=1;s<=slices;s++)
            {
                float t=(float)s/slices;
                DriveDPose sample=Pose;
                sample.x=Lerp(prior.x,Pose.x,t);
                sample.z=Lerp(prior.z,Pose.z,t);
                sample.yaw=prior.yaw+theta*t;
                bool guarded=departing || guidance!=null;
                if((!guarded || DriveDPath.ClearExit(Id,sample)) &&
                   !BlockedBy(sample,cars,Patrol?.45f:guarded?.32f:.12f))continue;
                Obstructed=true;
                break;
            }
            if(Obstructed)
            {
                if(Patrol)route.Reject(ref Pose);
                else Pose=prior;
                Longitudinal=Clamp(-before/(3.6f*dt*9.81f),-brakeG,brakeG);
                Pose.speed=Lateral=0;
                return;
            }
            float rotation=DeltaAngle(heading,Pose.yaw)*Deg2Rad;
            // Rear-axle centre travel is signed. A skid turn can roll the
            // two sides in opposite directions, even at zero translation.
            float curvature=Tan(Pose.steer*Deg2Rad)/wheelbase;
            Lateral=Pose.speed*rotation/(3.6f*dt*9.81f);
            Longitudinal=(Pose.speed-before)/(3.6f*dt*9.81f);
            // Keep a last-slice wall stop from producing a frame-rate
            // dependent suspension impulse. Reverse braking has the other sign.
            if(before*Longitudinal<0)Longitudinal=Clamp(Longitudinal,-brakeG,brakeG);
            for(int i=0;i<4;i++)
            {
                bool front=!observer && i<2;
                float left=(i%2==0?1:-1)*(front?halfFront:halfRear);
                float path=signed+left*rotation;
                if(front)
                {
                    float turnRatio=wheelbase*curvature;
                    Hubs[i]=Clamp(Atan2(turnRatio,1+left*curvature)*Rad2Deg,-limit,limit);
                    float cross=wheelbase*rotation;
                    path=(signed<0?-1:1)*Sqrt(path*path+cross*cross);
                }
                Wheels[i]=Repeat(Wheels[i]+path*Rad2Deg/radius,360f);
            }
            WheelDegrees+=signed*Rad2Deg/radius;
            Metres+=Abs(signed);
        }

        // The service controller has already moved the hubs. Observe its
        // actual rotation once without replaying travel from the speedometer.
        internal void Observe(float[] angles,float steer,float dt)
        {
            float arc=(DeltaAngle(Wheels[2],angles[2])+DeltaAngle(Wheels[3],angles[3]))*.5f;
            Array.Copy(angles,Wheels,4);
            Hubs[0]=Hubs[1]=Pose.steer=steer;
            WheelDegrees+=arc;
            float ds=arc*Deg2Rad*radius;
            Metres+=Abs(ds);
            Pose.speed=dt>0?ds*3.6f/dt:0;
        }
    }
}
