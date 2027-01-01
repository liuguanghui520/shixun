using System;
using System.Collections.Generic;
using static System.Math;
using UnityEngine;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        bool denyGlass;
        void FlowFAnchors(out Vector3 east,out Vector3 west){east=west=Vector3.zero;}

        void HandoffF(float dt)
        {
            string id=FlowFNext;
            Check(id!="" && id!=Car.Id && Car.Pose.speed==0 && !DriveDJob,"unsafe shift");
            var held=Car.Pose;
            Keys("w");Send("patrol",",\"active\":true");Send("select");Step(dt);
            Check(held.Equals(Car.Pose) && FlowFNext==id,"outgoing car moved");
            Apply(id);
            Check(!fleetD.Armed && FlowFNext==id,"armed by ApplyState");
            Keys("w");Step(dt);
            Check(!fleetD.Armed && Car.Pose.Equals(DriveDPath.Spawn(id)),"unarmed key");
            Send("select");
            Check(fleetD.Armed && FlowFNext=="" && Car.Id==id,"unconfirmed shift");
        }

        void PauseF(float dt)
        {
            Send("flow_pause",",\"active\":true");
            var pose=Car.Pose;
            var metres=Car.Metres;
            var wheels=(float[])Car.Wheels.Clone();
            float progress=FlowFProgress,jobTime=job.time,wash= washing.Progress;
            string stage=FlowFStep;
            for(int i=0;i<9;i++)
            {
                Keys("w");Send("stop");OnApplicationFocus(false);
                Step(dt);
                Check(FlowFPaused && FlowFProgress==progress && jobTime==job.time && washing.Progress==wash &&
                    stage==FlowFStep && Car.Pose.Equals(pose) && metres==Car.Metres,"pause "+stage);
                for(int k=0;k<4;k++)Check(Car.Wheels[k]==wheels[k],"paused wheel");
            }
            Send("flow_pause",",\"active\":false");
            Check(!FlowFPaused,"resume "+stage);
        }

        void ReplayF(string start,float dt,string stop="")
        {
            Pick(start);
            Send("flow");
            var stages=new List<string>();
            var paused=new HashSet<string>();
            var elapsed=0.0;
            int handoffs=0;
            for(int n=0;n<50000 && elapsed<470;n++)
            {
                string step=FlowFStep;
                if(stages.Count==0 || stages[stages.Count-1]!=step)
                {
                    stages.Add(step);
                    if(dt==.05f && stop=="")Console.WriteLine($"step={step} car={Car.Id} t={elapsed:F2} x={Car.Pose.x:F3} z={Car.Pose.z:F3} yaw={Car.Pose.yaw:F2} east={eastTask} west={westTask}");
                }
                if(step=="error")
                {
                    Check(stop=="denied" && flowFError==(denyError || denyFastener?"repair":"wash") &&
                        (denyError || denyFastener ? westTask=="pending" && eastTask=="pending" && fleetD.Find(West).Metres==0 :
                          eastTask=="done" && westTask=="pending"),"flow failed "+flowFError+" after "+string.Join(",",stages));
                    return;
                }
                if(FlowFNext!="")
                {
                    Check(FlowFNext!=(string)West || eastTask=="done","premature wash dispatch");
                    HandoffF(dt);handoffs++;continue;
                }
                if(step=="done")break;
                Check(FlowFActive && FlowFProgress>=0 && FlowFProgress<=1,"inactive "+step);
                if(stop=="repair" && step=="repair" && job.time>14.5f ||
                   stop=="wash" && step=="wash" && washing.Wiping)
                {
                    PauseF(dt);
                    Send("flow_pause",",\"active\":true");Send("flow_exit");
                    Check(FlowFStep=="exit" && DriveDJobReturning && !FlowFPaused,"return from pause");
                    Send("flow_pause",",\"active\":true");
                    Until(()=>!FlowFActive,"return timeout",600,dt);
                    Check(!DriveDJob && DrivingD && vehicle.ArmActual==0 && !pvBrush &&
                        (stop=="wash"?westTask:eastTask)=="pending","incorrect cancelled receipt");
                    return;
                }
                if(stop=="" && FlowFProgress>.28f && paused.Add(step))PauseF(dt);
                if(step=="inspect_east" || step=="inspect_west")
                {
                    bool east=step=="inspect_east";
                    Check(Car.Id==Scout && Car.Pose.speed==0 && Car.Pose.x==(east?28:16) &&
                        Car.Pose.z==-350 && Car.Pose.yaw==0 && !fleetD.ClearRepair &&
                        westTask=="unknown" && eastTask==(east?"unknown":"pending"),"wrong target "+step);
                }
                if(n%23==0)
                {
                    DriveDProof();
                    Check(driveDStatus.flow && driveDStatus.flowStep==step && !driveDStatus.canInteract &&
                        !driveDStatus.canDepart && !driveDStatus.canScan && !driveDStatus.canRejoin,"leaked manual operation");
                }
                var prior=Car.Pose;
                Step(dt);elapsed+=dt;
                double dx=Car.Pose.x-prior.x,dz=Car.Pose.z-prior.z;
                Check(Sqrt(dx*dx+dz*dz)<16*dt+.0005,"jump "+step);
                Check(!Car.BlockedBy(Car.Pose,fleetD.Cars,.32f),"body collision "+step);
                Check(DriveDPath.ClearExit(Car.Id,Car.Pose),"apron "+step+" "+Car.Pose.x+" "+Car.Pose.z);
                if(step=="repair" || step=="wash")Check(state.speed==0,"SSE override");
            }
            string expected="intro,patrol,inspect_east,to_west,inspect_west,clear,repair_trip,repair_align,repair,wash_trip,wash_align,wash,finish,done";
            Check(stop=="" && string.Join(",",stages)==expected,"incomplete replay "+string.Join(",",stages));
            Check(paused.Count==13 && handoffs==(start==Scout?2:3),"pause coverage or handoffs");
            Check(eastTask=="done" && westTask=="done" && Site.Progress==1 && !DriveDJob,"tools unfinished");
            var scout=fleetD.Find(Scout);
            double distance=Sqrt(323*323+6.95*6.95)+28+12+36;
            Check(Abs(scout.Metres-distance)<.001 && scout.Pose.x==-20 && scout.Pose.z==-350,"wrong scout odometer");
            Console.WriteLine($"start={start} dt={dt:F6} secondsExcludingPausesAndHandoffs={elapsed:F3} mScout={scout.Metres:F3} handoffs={handoffs} paused={paused.Count} coverage={Site.Progress:F3}");
            Send("flow");
            Check(FlowFStep=="intro" && eastTask=="unknown" && westTask=="unknown" && Site.Progress==0,"stale replay");
            foreach(var car in fleetD.Cars)
                Check(car.Metres==0 && car.Pose.Equals(DriveDPath.Spawn(car.Id)),"stale slot "+car.Id);
            Send("flow_exit");Check(!FlowFActive && DrivingD,"handoff cancel");
            Keys("w");Step();Check(Car.Pose.speed>0,"manual hand-back");
        }

        void NegativesF()
        {
            Pick(West);
            Send("flow",",\"active\":true");Send("flow",id:East);Check(!FlowFActive,"malformed command");
            Send("flow");Until(()=>FlowFStep=="error","select timeout",160,.1f);
            Check(flowFError=="switch","missed owner timeout");Send("flow_exit");
            Pick(Scout);Send("flow");Until(()=>FlowFProgress>.1f && FlowFStep=="patrol","no patrol");
            var obstacle=Car.Pose;obstacle.z-=8;
            fleetD.Find(West).Pose=obstacle;
            Until(()=>FlowFStep=="error","ignored occupancy",100);
            Check(flowFError=="occupied" && !Car.BlockedBy(Car.Pose,fleetD.Cars,0),"collision");
            Send("flow");Apply(Scout,left:true);
            Check(FlowFStep=="error" && flowFError=="doors","missed door");
            Apply(Scout);Send("flow");Apply(Scout,source:"replay");
            Check(!DrivingD && !FlowFActive && !FlowFPaused && FlowFNext=="","retained source");
            Pick(Scout);Send("flow");Apply(East);
            Check(!DrivingD && !FlowFActive,"unrequested owner");
        }

        static void RunFlowF()
        {
            new CarBridge().Protocol();
            new CarBridge().Session();
            new CarBridge().Survey();
            new CarBridge().NegativesF();
            foreach(string start in new[]{West,East,Scout})
                new CarBridge().ReplayF(start,start==West?.05f:start==East?.1f:1f/60);
            new CarBridge().ReplayF(Scout,.1f,"repair");
            new CarBridge().ReplayF(Scout,.1f,"wash");
            new CarBridge{denyError=true}.ReplayF(Scout,.1f,"denied");
            new CarBridge{denyFastener=true}.ReplayF(Scout,.1f,"denied");
            new CarBridge{denyWet=true}.ReplayF(Scout,.1f,"denied");
            new CarBridge{denyGlass=true}.ReplayF(Scout,.1f,"denied");
            Console.WriteLine($"PASS {passed} assertions in {Time.frameCount} managed frame steps");
            Console.WriteLine("Flow F PASS");
        }
    }
}
