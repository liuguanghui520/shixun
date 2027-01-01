using System;
using UnityEngine;
using static System.Math;

namespace CarTwin.Runtime
{
    internal static partial class DriveDPath
    {
        // Local footprints in the same X/Z axes as the original two service bays.
        internal static bool SurveyArea(DriveDPose p) =>
            Valid(p) && p.z>=-355 && p.z<=-342 && p.x>=-5 && p.x<=5;

        internal static bool AtHandback(string id,DriveDPose p)
        {
            if(!Valid(p) || Abs(p.speed)>.01f)return false;
            if(id=="CAR_003")return SurveyArea(p);
            double west=Abs(Heading(p.yaw)-270);
            if(id=="CAR_001")return west<4 && Abs(p.x-12.9)<.5 && Abs(p.z+349.28)<.18;
            // Includes an aborted arrival anywhere along ServiceRig.Drive.
            return id=="CAR_002" && west<.35 && p.x>=26.45 && p.x<=35.12 && Abs(p.z+342.55)<.075;
        }

        internal static bool AtLayby(DriveDPose p) =>
            p.z>=-315 && p.z<=-250 && Abs(p.x-3.43)<.25 &&
            Cos(p.yaw*Rad)>.9998 && Abs(p.speed)<=.01f;

        internal static bool NearCircuit(DriveDPose p)
        {
            if(!Valid(p) || p.speed<-.01f)return false;
            double north=Cos(p.yaw*Rad);
            if(Abs(p.x)<=5 && p.z>=-365 && p.z< -181 && north>.96)return true;
            if(Abs(p.x)<=9 && p.z> -42 && p.z< -21 && north<-.75)return true;
            double r=Sqrt(p.x*p.x+p.z*p.z);
            return Abs(r-Ring)<=12 || p.z>=-187 && p.z<=-21 && p.x>=-43 && p.x<=12;
        }

        internal static bool ClearExit(string id,DriveDPose p)
        {
            if(!Allowed(id,p))return false;
            // Keep D's extra service-lamp allowance, in addition to the post.
            var box=new Box(id,p);
            return !box.Disc(34.81,-353.22,1.17);
        }

        // Constant current rack swept along the rear-axle path. The answer
        // is remaining travel to a guarded footprint, not centre distance.
        internal static float Clearance(DriveDVehicle self,DriveDVehicle[] cars,bool departing)
        {
            DriveDPose p=self.Pose;
            if(!Known(self.Id) || !Valid(p))return -1;
            bool backing=p.speed<0;
            float margin=self.Patrol ? .45f : departing ? .32f : .12f;
            Chassis spec=new Chassis(self.Id);
            double a=p.yaw*Rad, k=Tan(Limit(p.steer,-spec.Lock,spec.Lock)*Rad)/spec.Wheelbase;
            double x=p.x-spec.Rear*Sin(a), z=p.z-spec.Rear*Cos(a);
            // A pickup at the 54 km/h manual cap needs more than 30 m
            // including the UI's reaction allowance. Cap the probe at 40 m.
            const double step=.16;
            bool Blocked(double length)
            {
                double d=backing?-length:length, turn=k*d*.5, end=a+2*turn;
                double chord=Abs(turn)<1e-7?d:d*Sin(turn)/turn;
                p.x=(float)(x+Sin(a+turn)*chord+spec.Rear*Sin(end));
                p.z=(float)(z+Cos(a+turn)*chord+spec.Rear*Cos(end));
                p.yaw=Heading(end/Rad);
                return !(departing?ClearExit(self.Id,p):Allowed(self.Id,p)) || self.BlockedBy(p,cars,margin);
            }
            if(Blocked(0))return 0;
            for(int i=1;i<=250;i++)
            {
                double hi=i*step;
                if(!Blocked(hi))continue;
                double lo=hi-step;
                for(int j=0;j<5;j++)
                {
                    double mid=.5*(hi+lo);
                    if(Blocked(mid))hi=mid;else lo=mid;
                }
                return (float)lo;
            }
            return 40; // clear to the end of the measured corridor
        }
    }

    // Share the original alignment clock, rear axle, acceleration ramps,
    // stopped gear changes and real rack limits. No pose snapping or new
    // animation player is needed for the reverse/outbound legs.
    internal sealed partial class DriveDAlign
    {
        internal DriveDAlign(string id,DriveDPose from,Vector3 westEntry,bool merge)
        {
            start=from;
            cleaner=id=="CAR_001";
            bool rover=id=="CAR_003";
            if(!DriveDPath.Known(id) || !DriveDPath.ClearExit(id,from))return;
            var spec=new DriveDPath.Chassis(id);
            rear=spec.Rear;
            wheelbase=spec.Wheelbase;
            turnRate=spec.TurnRate;
            reverseSpeed=spec.ReverseSpeed;
            acceleration=Min(2,spec.Accel);
            radius=Max(1/spec.MaxK,cleaner?13.1:rover?1.35:8.65);
            Point p=Axle(from.x,from.z,Angle(from.yaw*Rad),rear);
            int n=0;
            if(merge && DriveDPath.AtLayby(from))
            {
                // Leave the shoulder before joining, even when another car
                // is parked farther along it. Preserve the measured yaw.
                Add(ref n,ref p,Abs(p.a)*radius,p.a>0?-1/radius:1/radius);
            }
            else
            {
                if(!DriveDPath.AtHandback(id,from))return;
                if(id=="CAR_002")
                {
                    // Reverse out of the cabinet recess first. The two arcs
                    // are tangent to the west truck's axis, 2.98 m to its
                    // south, as on D's arrival. Do not cut across the truck.
                    double back=Max(0,34.98-from.x);
                    Add(ref n,ref p,back/Sin(p.a),0);
                    double wash=westEntry.y*Rad, da=Angle(p.a-wash);
                    double rise=(p.x-westEntry.x)*Cos(wash)-(p.z-westEntry.z)*Sin(wash)+2.98;
                    const double lead=17;
                    double c=(lead+radius*Cos(da)-rise)/(lead+radius);
                    if(!(c>0 && c<1))return;
                    double bend=Acos(c);
                    Add(ref n,ref p,(da+bend)*radius,-1/radius);
                    Add(ref n,ref p,bend*lead,1/lead);
                    // Only begin turning after the rear clears the truck nose.
                    double west=(7.2-p.x)/Sin(p.a);
                    if(west<0)return;
                    Add(ref n,ref p,west,0);
                }
                if(rover && Abs(p.a)>PI*.5)
                {
                    // Turn towards the road centre from either side.
                    if(p.x>0 && p.a>0)p.a-=2*PI;
                    if(p.x<=0 && p.a<0)p.a+=2*PI;
                }
                double change=-p.a;
                Add(ref n,ref p,Abs(change)*radius,Sign(change)/radius);
            }

            // Offset the pull-ins in Z as well. Stay central/west until the
            // rear has passed any preceding parked car, in either order.
            if(merge || rover)ShiftExit(ref n,ref p,0,3.6);
            if(merge)
            {
                Add(ref n,ref p,Max(0,-322-rear-p.z),0);
            }
            else
            {
                if(!cleaner)Add(ref n,ref p,Max(0,(rover?-268:-301)-p.z),0);
                ShiftExit(ref n,ref p,rover?3.4:cleaner?3.43:3.58,rover?3.6:cleaner?72:30);
                double stopZ=cleaner?-307:rover?-256:-274;
                double straight=stopZ-rear-p.z;
                if(straight<0)return;
                Add(ref n,ref p,straight,0);
            }
            if(n==0 || Abs(Angle(p.a))>1e-6 || p.z>=-181 || p.z< -365)return;
            double length=0;
            for(int i=0;i<n;i++)
            {
                Leg part=trial[i];
                length+=Abs(part.d);
                if(Abs(part.k)>spec.MaxK+1e-8 || length>140)return;
                int steps=(int)Ceiling(Abs(part.d)/.045);
                for(int j=1;j<=steps;j++)
                {
                    Point s=part.At(part.d*j/steps);
                    if(!DriveDPath.ClearExit(id,new DriveDPose {
                        x=(float)(s.x+rear*Sin(s.a)), z=(float)(s.z+rear*Cos(s.a)),
                        yaw=DriveDPath.Heading(s.a/Rad) }))return;
                }
            }
            target=new Vector3((float)p.x,0,(float)(p.z+rear));
            Consider(p,p,n,length,true);
        }

        // S-bend between parallel northbound tangents. The front corner
        // sweeps sqrt((r+w)^2+f^2) - (r+w) beyond the final tangent.
        // The 72 m pull-in radius limits the cleaner's extra swing to 25 cm.
        void ShiftExit(ref int n,ref Point p,double x,double minRadius)
        {
            double dx=x-p.x;
            if(Abs(dx)<.0001)return;
            double r=Max(radius,Max(minRadius,Abs(dx)*.8));
            double theta=Acos(1-Abs(dx)/(2*r)), k=Sign(dx)/r;
            Add(ref n,ref p,theta*r,k);
            Add(ref n,ref p,theta*r,-k);
        }
    }
}
