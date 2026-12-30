using System.Collections.Generic;
using System.Runtime.CompilerServices;
using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // A drive slot survives both rig replacements. Only scalar presentation
    // history follows it. Weak keys let a retired fleet go out of scope.
    internal sealed class DriveEVisual
    {
        static readonly ConditionalWeakTable<DriveDVehicle,Ride> rides =
            new ConditionalWeakTable<DriveDVehicle,Ride>();
        internal static Ride For(DriveDVehicle car)
        {
            if(car==null)return null;
            if(!rides.TryGetValue(car,out var value))
            {
                value=new Ride(car.Id);
                rides.Add(car,value);
            }
            return value;
        }

        internal sealed class Ride
        {
            readonly bool truck,skid;
            readonly Vector3 center;
            readonly float coast,frequency,halfBase,halfTrack,travelBudget;
            float pitch,roll,drop,pitchRate,rollRate,dropRate;
            float previousSpeed,brakeHold,flash;
            int turn;
            bool sampled;
            internal float Delta { get; private set; }
            internal bool Dynamics { get; private set; }
            internal bool Head,Engine=true;
            internal float Survey=-1f;
            internal bool Braking => brakeHold>0;
            internal bool Reverse { get; private set; }
            internal int Blink => flash<.34f?turn:0;
            internal bool Beacon => skid && Reverse && flash<.34f;

            internal Ride(string id)
            {
                truck=id=="CAR_001";skid=id=="CAR_003";
                var chassis=new DriveDPath.Chassis(id);
                halfBase=(float)chassis.Wheelbase*.5f;
                halfTrack=truck?.91f:skid?.283f:.775f;
                center=new Vector3(0,truck?.58975f:skid?.168f:.38815f,skid?0:halfBase-(float)chassis.Rear);
                coast=(float)chassis.Coast;
                travelBudget=truck?.034f:skid?.004f:.028f;
                frequency=truck?12f:skid?22f:15f;
            }

            // Closed-form critically damped response to a constant load over
            // this step. No integration at a fabricated frame rate.
            static void Follow(ref float x,ref float velocity,float goal,float w,float dt,float decay)
            {
                float e=x-goal,k=velocity+w*e;
                x=goal+(e+k*dt)*decay;
                velocity=(velocity-w*k*dt)*decay;
                if(goal==0 && Abs(x)<.000001f && Abs(velocity)<.00001f)x=velocity=0;
            }
            internal void Lock()
            {
                roll=pitch=drop=rollRate=pitchRate=dropRate=0;
            }
            internal void Park()
            {
                Lock();
                Delta=previousSpeed=brakeHold=flash=0;
                turn=0;sampled=Reverse=false;Survey=-1;
            }
            internal void Direction(float speed) => Reverse=speed<(Reverse?-.012f:-.055f);
            internal void Advance(DriveDVehicle car,float dt,bool enabled,bool freezeLamps=false)
            {
                Delta=dt=Clamp(dt,0,.1f);
                Dynamics=enabled;
                if(!enabled)Lock();
                else if(dt>0)
                {
                    // +X pitch tips the +Z nose down. Positive lateral g
                    // loads the outside (left) tyres on a turn to the right.
                    bool still=Abs(car.Pose.speed)+Abs(previousSpeed)<.001f;
                    float a=still?0:Clamp(car.Longitudinal,-.68f,.52f);
                    float b=still?0:Clamp(car.Lateral,-.46f,.46f);
                    float load=Clamp01(Abs(b)*2.2f+Abs(a)*1.3f);
                    float side=Clamp(b*(truck?3.35f:skid?.90f:3.10f),-1.35f,1.35f);
                    float dive=Clamp(-a*(truck?1.42f:skid?.62f:1.58f),-.68f,.82f);
                    // Bound the target displacement at an outside wheel
                    // during combined hard braking and cornering. The
                    // unsprung hub itself never moves with this offset.
                    float sink=load*(truck?.004f:skid?.0012f:.003f);
                    float stroke=(Abs(side)*halfTrack+Abs(dive)*halfBase)*Deg2Rad;
                    float scale=Min(1f,(travelBudget-sink)/Max(.00001f,stroke));
                    float decay=Exp(-frequency*dt);
                    Follow(ref roll,ref rollRate,side*scale,frequency,dt,decay);
                    Follow(ref pitch,ref pitchRate,dive*scale,frequency,dt,decay);
                    Follow(ref drop,ref dropRate,-sink,frequency,dt,decay);
                }
                if(dt<=0 || freezeLamps)return;
                float speed=car.Pose.speed;
                float loss=(Abs(previousSpeed)-Abs(speed))/(dt*3.6f);
                // The data contract has no pedal bit. Distinguish commanded
                // deceleration from coast, including reversals and hard Stop().
                bool resisting=speed*car.Longitudinal<0 && Abs(car.Longitudinal)*9.81f>coast+.20f;
                bool brake=sampled && (resisting || loss>coast+.20f);
                brakeHold=brake?.34f:Max(0,brakeHold-dt);
                previousSpeed=speed;sampled=true;
                Direction(speed);
                float rack=car.Pose.steer;
                bool corner=Abs(rack)>(turn==0?4.5f:2.4f) ||
                            Abs(rack)>1f && Abs(car.Lateral)>(turn==0?.23f:.15f);
                int next=skid?(Reverse?1:0):(corner && Abs(speed)>.12f ? (rack<0?-1:1) : 0);
                flash=next==0 || turn!=next?0:Repeat(flash+dt,.70f);
                turn=next;
            }

            internal void Pose(Transform body)
            {
                var q=Quaternion.Euler(pitch,0,roll);
                body.localRotation=q;
                body.localPosition=center-q*center+Vector3.up*drop;
            }
        }

        // Tail cells are in the original rigid-body batches. No additional
        // lamp geometry, material instances, textures or projectors.
        static readonly int Rear=Shader.PropertyToID("_DriveERear");
        readonly bool escort;
        readonly List<Binding> lamps=new List<Binding>(12);
        int last=-1;

        sealed class Binding
        {
            internal Renderer Target;
            internal int Slot,Layout;
            internal PVVehicle.Emitter Lamp;
            internal MaterialPropertyBlock Previous,Block;
            internal bool Applied;
            internal void Restore()
            {
                if(Applied && Target)Target.SetPropertyBlock(Previous,Slot);
                Applied=false;
            }
        }

        internal DriveEVisual(bool escort) { this.escort=escort; }

        internal void Bind(Renderer r,int index,Material source)
        {
            if(!source)return;
            string name=source.name;
            int layout=0;
            switch(name)
            {
                case "PV10_Chassis_Clear": case "PV10_Chassis_Amber": layout=1;break;
                case "Bed_ClearLens": case "Bed_AmberLens": case "Bed_Brightwork": layout=2;break;
            }
            PVVehicle.Emitter lamp=null;
            if(layout!=0)
            {
                if(!source.HasProperty(Rear))return;
            }
            else if(escort && PVVehicle.LampKind(name,out var kind))
                lamp=new PVVehicle.Emitter(source,kind,false);
            else return;
            var item=new Binding {Target=r,Slot=index,Layout=layout,Lamp=lamp,Block=new MaterialPropertyBlock()};
            if(r.HasPropertyBlock())
            {
                var previous=new MaterialPropertyBlock();
                r.GetPropertyBlock(previous,index);
                if(!previous.isEmpty)
                {
                    item.Previous=previous;
                    r.GetPropertyBlock(item.Block,index);
                }
            }
            lamps.Add(item);
        }

        internal void Lights(Ride ride)
        {
            int key=(ride.Reverse?1:0) | ((ride.Blink+1)<<1) | (ride.Braking?8:0) |
                    (ride.Head?16:0) | (ride.Engine?32:0) | (ride.Beacon?64:0);
            if(key==last)return;
            last=key;
            foreach(var b in lamps)
            {
                if(b.Layout!=0)
                {
                    if(!ride.Reverse && ride.Blink==0){b.Restore();continue;}
                    b.Block.SetVector(Rear,new Vector4(b.Layout,ride.Reverse?1:0,ride.Blink,0));
                }
                else b.Lamp.Drive(ride.Head,ride.Engine,1,false,ride.Braking,ride.Beacon,b.Block);
                b.Target.SetPropertyBlock(b.Block,b.Slot);
                b.Applied=true;
            }
        }

        internal void Restore()
        {
            if(last<0)return;
            foreach(var b in lamps)b.Restore();
            last=-1;
        }
    }
}
