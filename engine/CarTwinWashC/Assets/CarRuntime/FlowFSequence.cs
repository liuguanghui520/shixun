using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // One local demonstration. The scene, bridge, dispatcher and visuals all
    // observe the same selected slot. No callback injects vehicle telemetry.
    public sealed partial class CarBridge
    {
        internal string FlowFStep => DrivingD?fleetD.FlowStep:"";
        internal bool FlowFActive => FlowFStep!="";
        internal bool FlowFPaused { get; private set; }
        internal string FlowFNext { get; private set; }="";
        string flowFError="";
        FlowFRoute flowFRoute;
        double flowFDeadline;
        float flowFClock;
        const float OpeningF=1.6f,ClosingF=2.6f;

        internal float FlowFProgress
        {
            get
            {
                if(FlowFNext!="")return FlowFStep=="intro"?0:1;
                switch(FlowFStep)
                {
                    case "intro":return Clamp01(flowFClock/OpeningF);
                    case "finish":return Clamp01(flowFClock/ClosingF);
                    case "inspect_east":case "inspect_west":return fleetD.TaskProgress;
                    case "repair_align":case "wash_align":return fleetD.Align?.Progress??0;
                    case "repair":case "wash":case "exit":return Clamp01(DriveDJobProgress);
                    case "done":return 1;
                    default:return flowFRoute?.Progress??0;
                }
            }
        }

        void StageFlowF(string step)
        {
            fleetD.FlowStep=step;
            flowFClock=0;
            flowFRoute=null;
            FlowFNext="";
            flowFDeadline=0;
            driveReportAt=0;
        }

        void ClearFlowF()
        {
            StageFlowF("");
            FlowFPaused=false;
            flowFError="";
        }

        void CommandFlowF(DriveDRequest cmd)
        {
            if(cmd.op=="flow" && (!FlowFActive || FlowFStep=="done" || FlowFStep=="error"))
            {
                if(!DriveDScene || DriveDJob || DriveDJobActive || leaveAfterD || fleetD.Docking || fleetD.Assisting)
                {ReportDriveD("busy");return;}
                if(!DriveDReady){ReportDriveD(state.engine?"doors":"power");return;}
                // The sole reset is behind the start curtain. Never reset the
                // convoy at a marker, camera transition or service hand-back.
                fleetD.End();
                fleetD=new DriveDFleet();
                washing.Reset();
                Site.Wash.Reset();
                eastTask=westTask="unknown";
                westPassA=westPassB=eastSeated=eastTurned=false;
                BindDriveD(true);
                ClearFlowF();
                StageFlowF("intro");
                if(state.vehicleId!="CAR_003")RequestFlowF("CAR_003");
                ReportDriveD();
                return;
            }
            if(cmd.op=="flow_pause" && FlowFNext=="" && FlowFStep!="done" &&
               FlowFStep!="exit" && FlowFStep!="error" && !DriveDJobReturning)
            {
                if(FlowFPaused!=cmd.active)
                {
                    // A completed tool may still be in its settled hold. Its
                    // motion clock is already stopped; freeze the hold below.
                    if(DriveDJob && (DriveDWash?washing.Active:job.time<24) && !PauseDriveDJob(cmd.active))
                    {ReportDriveD("blocked");return;}
                    FlowFPaused=cmd.active;
                }
                ReportDriveD();
                return;
            }
            // A neutral key heartbeat or release from the departing web
            // owner must not cancel a drive, a scanner, or an active handoff.
            if(cmd.op!="stop" && cmd.op!="keys")ReportDriveD("busy");
        }

        void RequestFlowF(string id)
        {
            fleetD.Release(true);
            FlowFNext=id;
            flowFDeadline=Time.realtimeSinceStartupAsDouble+12;
            driveReportAt=0;
        }

        // Called strictly after a matching ApplyState and the sim-only select
        // handshake. The new rig is installed before the next route can run.
        void SelectedFlowF()
        {
            if(FlowFStep=="error")return;
            if(state.vehicleId!=FlowFNext){ExitFlowF("switch");return;}
            if(!DriveDReady){ExitFlowF(state.engine?"doors":"power");return;}
            if(FlowFNext=="CAR_003" && FlowFStep=="intro")StageFlowF("intro");
            else if(FlowFNext=="CAR_002" && FlowFStep=="clear" && eastTask=="pending" && westTask=="pending")
                TripFlowF("repair_trip");
            else if(FlowFNext=="CAR_001" && FlowFStep=="repair" && eastTask=="done" && westTask=="pending")
                TripFlowF("wash_trip");
            else ExitFlowF("switch");
        }

        void TripFlowF(string step)
        {
            StageFlowF(step);
            flowFRoute=new FlowFRoute(state.vehicleId,step);
            if(!flowFRoute.Admits(fleetD.Selected.Pose))ExitFlowF("approach");
        }

        void ExitFlowF(string error)
        {
            if(DriveDJob)
            {
                if(FlowFStep=="exit")return;
                flowFError=error;
                FlowFPaused=false;
                StageFlowF("exit");
                StopDriveDJob();
                return;
            }
            fleetD.Release(true);
            ClearFlowF();
            if(error!="")
            {
                flowFError=error;
                StageFlowF("error");
            }
            else SetDriveDCamera();
        }

        // FinishDriveD has just adopted the measured final vehicle pose.
        // Only EndDriveEOrder can set "done", including the collar, 90-degree
        // lock, both wet passes, measured coating coverage and stowed brush.
        void FlowFReceipt()
        {
            if(FlowFStep=="exit"){ExitFlowF(flowFError);return;}
            if(FlowFStep=="repair")
            {
                if(eastTask=="done" && westTask=="pending")RequestFlowF("CAR_001");
                else ExitFlowF("repair");
            }
            else if(FlowFStep=="wash" && eastTask=="done" && westTask=="done")
                StageFlowF("finish");
            else ExitFlowF("wash");
        }

        void TickFlowF(float dt)
        {
            if(FlowFStep=="error" || FlowFStep=="done")return;
            if(FlowFNext!="")
            {
                if(Time.realtimeSinceStartupAsDouble>=flowFDeadline)ExitFlowF("switch");
                return;
            }
            if(DriveDJob && DriveDJobReturning && FlowFStep!="exit")ExitFlowF("interrupted");
            if(FlowFPaused || !(dt>0))return;
            flowFClock+=dt;
            if(DriveDJob)
            {
                // Normal withdrawal is governed solely by the existing job
                // controller. A broken clock cannot retain input indefinitely.
                if(FlowFStep=="exit")
                {
                    if(flowFClock>45)LeaveDriveD("blocked");
                }
                else if(flowFClock>(DriveDWash?85:36))ExitFlowF("timeout");
                return;
            }
            if(!DriveDReady){ExitFlowF(state.engine?"doors":"power");return;}
            if(flowFClock>150){ExitFlowF("timeout");return;}
            switch(FlowFStep)
            {
                case "intro":
                    if(flowFClock>=OpeningF)TripFlowF("patrol");
                    return;
                case "patrol":case "to_west":case "clear":case "repair_trip":case "wash_trip":
                    TravelFlowF(dt);
                    return;
                case "inspect_east":case "inspect_west":
                    ScanFlowF(dt);
                    return;
                case "repair_align":case "wash_align":
                    AlignFlowF(dt);
                    return;
                case "finish":
                    if(flowFClock>=ClosingF)StageFlowF("done");
                    return;
                default:ExitFlowF("interrupted");return;
            }
        }

        void TravelFlowF(float dt)
        {
            if(flowFRoute==null){ExitFlowF("approach");return;}
            var car=fleetD.Selected;
            car.Tick(0,0,false,dt,null,fleetD.Cars,false,flowFRoute);
            if(car.Obstructed){ExitFlowF("occupied");return;}
            if(!flowFRoute.Complete)return;
            switch(FlowFStep)
            {
                case "patrol":case "to_west":
                    StageFlowF(FlowFStep=="patrol"?"inspect_east":"inspect_west");
                    fleetD.BeginSurvey();
                    break;
                case "clear":
                    RequestFlowF("CAR_002");
                    break;
                default:
                    if(fleetD.Distance(DriveDTarget(car.Id),out _,out _)!=0 || car.Pose.speed!=0)
                    {ExitFlowF("approach");return;}
                    fleetD.BeginDock();
                    string result=fleetD.Plan(DriveDTarget(car.Id));
                    if(result!=""){ExitFlowF(result);return;}
                    StageFlowF(car.Id=="CAR_002"?"repair_align":"wash_align");
                    break;
            }
        }

        void ScanFlowF(float dt)
        {
            var car=fleetD.Selected;
            bool east=FlowFStep=="inspect_east";
            var target=FlowFRoute.Face(east?FlowFRoute.East:FlowFRoute.West);
            if(car.Id!="CAR_003" || !fleetD.Scanning || !FlowFRoute.Near(car.Pose,target) ||
               car.BlockedBy(car.Pose,fleetD.Cars,.32f) || !DriveDPath.ClearExit(car.Id,car.Pose) ||
               fleetD.ClearRepair || !east && eastTask!="pending")
            {ExitFlowF("scan");return;}
            if(!fleetD.Surveyed(dt))return;
            // Inspection marks a scripted condition in this simulation only.
            // The second mirror stays unknown until its own stationary survey.
            if(east)eastTask="pending";else westTask="pending";
            fleetD.Release(false);
            TripFlowF(east?"to_west":"clear");
        }

        void AlignFlowF(float dt)
        {
            if(fleetD.Align==null){ExitFlowF("approach");return;}
            if(fleetD.Align.Progress<1)
            {
                fleetD.Update(dt,Time.realtimeSinceStartupAsDouble,false);
                if(fleetD.Selected.Obstructed)ExitFlowF("occupied");
                return;
            }
            // Leave one frame for track.Drive to install the physical endpoint.
            // The job validates the actual transform to 0.5 mm and 0.002 deg.
            fleetD.Release(true);
            ownsJobD=true;
            if(!StartDriveDJob(fleetD.Selected.Id))
            {
                ownsJobD=false;
                ExitFlowF("blocked");
                return;
            }
            StageFlowF(DriveDWash?"wash":"repair");
        }
    }
}
