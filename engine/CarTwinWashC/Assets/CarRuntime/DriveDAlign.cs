using System;
using UnityEngine;

namespace CarTwin.Runtime
{
    // A local parking manoeuvre, solved in rear-axle coordinates. A turn is
    // always a circular arc, including when reversing. Steering changes while
    // stopped, so no lateral blend of the truck or its contact patches occurs.
    internal sealed partial class DriveDAlign
    {
        const double Rad=Math.PI/180;
        const int Capacity=10; // includes the service exit and roadside pull-in
        readonly bool cleaner;
        readonly double rear,wheelbase,radius,turnRate,reverseSpeed;
        readonly DriveDPose start;
        readonly Vector3 target;
        DriveDPose? parked;
        readonly Leg[] trial=new Leg[Capacity], route=new Leg[Capacity];
        double cost=double.PositiveInfinity, elapsed,duration,prior;
        int count,index;

        internal bool Valid => !double.IsInfinity(cost);
        internal float Progress {get;private set;}
        readonly double acceleration=3;
        // Route and legs are immutable after construction. Clone just the
        // playback cursor so a fleet collision query cannot move the vehicle.
        internal DriveDAlign Preview() => (DriveDAlign)MemberwiseClone();

        struct Point
        {
            internal double x,z,a;
            internal Point(double x,double z,double a){this.x=x;this.z=z;this.a=a;}
            internal Point Move(double d,double k)
            {
                if(k==0)return new Point(x+d*Math.Sin(a),z+d*Math.Cos(a),a);
                double b=a+d*k;
                return new Point(x+(Math.Cos(a)-Math.Cos(b))/k,z+(Math.Sin(b)-Math.Sin(a))/k,b);
            }
        }
        struct Leg
        {
            internal Point from;
            internal double d,k,steer,wait,ramp,time,end;
            internal Point At(double s)=>from.Move(s,k);
        }
        static double Angle(double a)=>a-2*Math.PI*Math.Round(a/(2*Math.PI));
        static Point Axle(double x,double z,double a,double rear)=>
            new Point(x-rear*Math.Sin(a),z-rear*Math.Cos(a),a);

        internal DriveDAlign(string id,DriveDPose from,Vector3 target,DriveDPose? washed=null)
        {
            cleaner=id=="CAR_001";
            this.target=target;start=from;
            if(!cleaner && id!="CAR_002")return;
            var spec=new DriveDPath.Chassis(id);
            rear=spec.Rear;
            wheelbase=spec.Wheelbase;
            turnRate=spec.TurnRate;
            reverseSpeed=spec.ReverseSpeed;
            // Limit the INNER front wheel, not just the bicycle angle.
            radius=Math.Max(cleaner?13.1:8.65,1/spec.MaxK);
            Point p=Axle(from.x,from.z,from.yaw*Rad,rear);
            Point q=Axle(target.x,target.z,target.y*Rad,rear);
            if(!(Math.Abs(from.speed)<.05 && Math.Abs(from.steer)<45 &&
                Math.Abs(p.a)<100000 && Clear(p) && Clear(q)))return;
            if(!cleaner && washed.HasValue && from.x<9)
            {
                Bypass(p,q,washed.Value);
                if(Valid)return;
            }
            // The pickup must pass south of the wash mirror before it can
            // reverse toward the cabinet. Try a shallow final arc plus the
            // shorter direct solution where the approach already allows it.
            for(int j=0;j<=(cleaner?0:4);j++)
            {
                double angle=(j==0?0:14+4*j)*Rad;
                Point aim=q.Move(angle*radius,-1/radius);
                for(int i=0;i<=24;i++)
                {
                    double run=(i%2==0?1:-1)*((i+1)/2);
                    for(int turn=-1;turn<=1;turn+=2)
                        Solve(p,run,aim,turn*radius,angle,q);
                }
            }
            // A westbound driver can enter directly. If the driver reached
            // the crossing facing east instead, allow an extra shunt within
            // the same surveyed apron; still reject an obstructed solution.
            if(!Valid)
                for(int i=0;i<=16;i++)
                for(int j=0;j<=20;j++)
                for(int turn=-1;turn<=1;turn+=2)
                    Shunt(p,(i%2==0?1:-1)*((i+1)/2),q,2-j,turn*radius);
        }

        // The first operator may have left the cleaner at its real handback
        // point. Run parallel, 2.98 m centre-to-centre, then reverse through
        // two tangent arcs. The longer first radius keeps the nose inside
        // the graded area. The caller still tests the entire selected path
        // against every vehicle before playing it.
        void Bypass(Point begin,Point goal,DriveDPose wash)
        {
            double a=Angle(goal.a-wash.yaw*Rad);
            if(!(Math.Abs(wash.x-12.9)<.4 && Math.Abs(wash.z+349.28)<.15 &&
                 Math.Abs(wash.speed)<.05 && a>1.5*Rad && a<2.5*Rad))return;
            parked=wash;
            const double lead=17;
            double rise=(goal.z-wash.z)*Math.Cos(a)-(goal.x-wash.x)*Math.Sin(a)+2.98;
            double bend=Math.Acos((lead+radius*Math.Cos(a)-rise)/(lead+radius));
            double last=a+bend;
            Point aim=goal.Move(last*radius,-1/radius).Move(bend*lead,1/lead);
            for(int i=0;i<=24;i++)
            {
                double run=(i%2==0?1:-1)*((i+1)/2);
                for(int turn=-1;turn<=1;turn+=2)
                    Solve(begin,run,aim,turn*radius,last,goal,lead);
            }
        }

        // Project two opposite-curvature arcs on the target normal. Their
        // shared tangent angle has two exact solutions; the residual along
        // the target heading is a straight. Negative lengths are real reverse.
        void Solve(Point begin,double run,Point aim,double r,double last,Point goal,double lead=0)
        {
            Point p=begin.Move(run,0);
            double x=aim.x-p.x,z=aim.z-p.z;
            double lateral=x*Math.Cos(aim.a)-z*Math.Sin(aim.a);
            double c=(1+Math.Cos(p.a-aim.a)-lateral/r)*.5;
            if(c < -1.000000001 || c>1.000000001)return;
            double b=Math.Acos(Math.Max(-1,Math.Min(1,c)));
            for(int sign=-1;sign<=1;sign+=2)
            {
                double mid=aim.a+sign*b;
                double d1=r*Angle(mid-p.a),d2=-r*Angle(aim.a-mid);
                double straight=x*Math.Sin(aim.a)+z*Math.Cos(aim.a)-
                    r*(2*sign*Math.Sin(b)-Math.Sin(p.a-aim.a));
                double bend=(goal.a-last-aim.a)*lead;
                double total=Math.Abs(run)+Math.Abs(d1)+Math.Abs(d2)+Math.Abs(straight)+Math.Abs(bend)+last*radius;
                if(total>cost || total>82)continue;
                int n=0;
                Point a=begin;
                Add(ref n,ref a,run,0);
                Add(ref n,ref a,d1,1/r);
                Add(ref n,ref a,d2,-1/r);
                Add(ref n,ref a,straight,0);
                if(lead>0)Add(ref n,ref a,bend,1/lead);
                Add(ref n,ref a,-last*radius,-1/radius);
                Consider(a,goal,n,total);
            }
        }
        // Opposite-curvature tangencies. The endpoint displacement specifies
        // the difference of unit normals at the two joins. Their midpoint is
        // perpendicular to that difference; try both halves of the circle.
        void Shunt(Point begin,double run,Point goal,double end,double r)
        {
            Point p=begin.Move(run,0),q=goal.Move(-end,0);
            double x=((q.x-p.x)/r-Math.Cos(p.a)+Math.Cos(q.a))*.25;
            double z=((q.z-p.z)/r+Math.Sin(p.a)-Math.Sin(q.a))*.25;
            double h=x*x+z*z;
            if(h>1 || h<1e-12)return;
            double m=Math.Sqrt((1-h)/h);
            for(int sign=-1;sign<=1;sign+=2)
            {
                double u=-z*m*sign,v=x*m*sign;
                double a1=Math.Atan2(z-v,u-x),a2=Math.Atan2(-z-v,u+x);
                double d1=r*Angle(a1-p.a),d2=-r*Angle(a2-a1),d3=r*Angle(q.a-a2);
                double total=Math.Abs(run)+Math.Abs(d1)+Math.Abs(d2)+Math.Abs(d3)+Math.Abs(end);
                if(total>cost || total>82)continue;
                int n=0;
                Point a=begin;
                Add(ref n,ref a,run,0);
                Add(ref n,ref a,d1,1/r);
                Add(ref n,ref a,d2,-1/r);
                Add(ref n,ref a,d3,1/r);
                Add(ref n,ref a,end,0);
                Consider(a,goal,n,total);
            }
        }
        void Consider(Point a,Point goal,int n,double total,bool exitChecked=false)
        {
            if(Math.Abs(a.x-goal.x)+Math.Abs(a.z-goal.z)>.00001 || Math.Abs(Angle(a.a-goal.a))>1e-6)return;
            double score=total+1.5*n,clock=0,steering=start.steer;
            for(int i=0;i<n;i++)
            {
                ref Leg part=ref trial[i];
                bool reverse=i>0 && part.d*trial[i-1].d<0;
                if(reverse)score+=1.8;
                double turn=Math.Abs(steering-part.steer);
                part.wait=Math.Max(reverse?.46:.10,turn/turnRate);
                steering=part.steer;
                // Trapezoidal speed. Shorter legs never hit the speed cap.
                double length=Math.Abs(part.d),v=part.k==0?4.6:3.95;
                if(part.d<0)v=Math.Min(reverseSpeed,v);
                if(exitChecked)
                {
                    v=Math.Min(v,part.d<0?2.25:4.2);
                    if(part.k!=0)v=Math.Min(v,Math.Sqrt(1.25/Math.Abs(part.k)));
                }
                part.ramp=Math.Min(v/acceleration,Math.Sqrt(length/acceleration));
                part.time=length/(acceleration*part.ramp)+part.ramp;
                clock+=part.wait+part.time;
                part.end=clock;
            }
            if(score>=cost || (!exitChecked && !ClearPath(n)))return;
            cost=score;count=n;
            duration=clock+Math.Max(.18,Math.Abs(steering)/turnRate);
            Array.Copy(trial,route,n);
        }
        void Add(ref int n,ref Point p,double d,double k)
        {
            if(Math.Abs(d)<1e-8)return;
            trial[n++]=new Leg{from=p,d=d,k=k,steer=Math.Atan(wheelbase*k)/Rad};
            p=p.Move(d,k);
        }
        bool ClearPath(int n)
        {
            for(int i=0;i<n;i++)
            {
                Leg part=trial[i];
                int steps=(int)Math.Ceiling(Math.Abs(part.d)/.12);
                for(int j=1;j<=steps;j++)
                    if(!Clear(part.At(part.d*j/steps)))return false;
            }
            return true;
        }
        static bool Hits(double x,double z,double s,double c,double half,double width,
            double cx,double cz,double r)
        {
            double a=cx-x,b=cz-z;
            double u=Math.Max(0,Math.Abs(c*a-s*b)-width);
            double v=Math.Max(0,Math.Abs(s*a+c*b)-half);
            return u*u+v*v<r*r;
        }
        bool Clear(Point p)
        {
            double s=Math.Sin(p.a),c=Math.Cos(p.a);
            double mid=rear+(cleaner?.45:0);
            double x=p.x+s*mid,z=p.z+c*mid;
            // Enclose the stowed body, mirrors and tank. The extra margin
            // exceeds the largest corner motion between adjacent checks.
            double half=cleaner?3.66:2.78,width=cleaner?1.46:1.25;
            double dx=Math.Abs(s)*half+Math.Abs(c)*width;
            double dz=Math.Abs(c)*half+Math.Abs(s)*width;
            if(!(x-dx>=-14 && x+dx<=40 && z+dz<=-337 &&
                 z-dz>=(x+dx>10?-354:-365)))return false;
            if(parked.HasValue && Math.Abs(x-parked.Value.x)<9.5 &&
               DriveDPath.Overlap("CAR_002",new DriveDPose{x=(float)x,z=(float)z,yaw=(float)(p.a/Rad)},
                   "CAR_001",parked.Value,.39f))return false;
            // Swept spheres of the plates. The pickup alone reserves the
            // horizontal repair plate; only its post and cabinet remain below.
            return !Hits(x,z,s,c,half,width,-12.73,-337.76,4) &&
                   !Hits(x,z,s,c,half,width,-17.17,-361.593,4) &&
                   !Hits(x,z,s,c,half,width,12.837,-361.772,4) &&
                   !Hits(x,z,s,c,half,width,16,-340.65,4) &&
                   !Hits(x,z,s,c,half,width,28,-340.65,cleaner?4:.79) &&
                   !Hits(x,z,s,c,half,width,38.283,-335.825,4) &&
                   !Hits(x,z,s,c,half,width,34.81,-353.22,1.17);
        }

        internal float Step(ref DriveDPose pose,float dt)
        {
            if(!Valid || Progress==1 || !(dt>0))return 0;
            elapsed=Math.Min(duration,elapsed+Math.Min(.1,dt));
            double delta=0;
            while(index<count && elapsed>=route[index].end)
            {
                delta+=route[index].d-prior;
                prior=0;index++;
            }
            double prev=index==0?start.steer:route[index-1].steer;
            double t=elapsed-(index==0?0:route[index-1].end);
            if(index==count)
            {
                pose.x=target.x;pose.z=target.z;pose.yaw=DriveDPath.Heading(target.y);
                pose.speed=0;pose.steer=(float)(prev*Math.Max(0,1-t/Math.Max(.18,Math.Abs(prev)/turnRate)));
            }
            else
            {
                Leg leg=route[index];
                double u=Math.Max(0,t-leg.wait);
                double ramp=Math.Min(u,Math.Min(leg.ramp,leg.time-u));
                double d=u<leg.ramp ? .5*acceleration*u*u:
                    leg.time-u<leg.ramp?Math.Abs(leg.d)-.5*acceleration*(leg.time-u)*(leg.time-u):
                    acceleration*leg.ramp*(u-.5*leg.ramp);
                d*=Math.Sign(leg.d);
                Point point=leg.At(d);
                pose.x=(float)(point.x+rear*Math.Sin(point.a));
                pose.z=(float)(point.z+rear*Math.Cos(point.a));
                pose.yaw=DriveDPath.Heading(point.a/Rad);
                pose.steer=(float)(prev+(leg.steer-prev)*Math.Min(1,t/leg.wait));
                pose.speed=(float)(Math.Sign(leg.d)*3.6*acceleration*ramp);
                delta+=d-prior;prior=d;
            }
            Progress=(float)(elapsed/duration);
            return (float)delta;
        }
    }
}
