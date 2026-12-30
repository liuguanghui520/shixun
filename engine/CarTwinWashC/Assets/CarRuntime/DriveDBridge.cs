using System;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.Scripting;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // A flat, bounded whitelist keeps a malformed key packet from being
    // interpreted as a release, another vehicle or a command with defaults.
    internal sealed class DriveDRequest
    {
        static readonly Regex Field=new Regex(
            "\\G\\s*\"(vehicleId|op|w|a|s|d|brake|active)\"\\s*:\\s*(\"[A-Za-z0-9_]+\"|true|false)\\s*([,}])");
        internal string id,op;
        internal bool w,a,s,d,brake,active;

        internal static DriveDRequest Parse(string json)
        {
            if(string.IsNullOrEmpty(json) || json.Length>256)return null;
            var s=json.Trim();
            if(s.Length<2 || s[0]!='{' || s[s.Length-1]!='}')return null;
            int seen=0;
            var r=new DriveDRequest();
            for(int i=1;i<s.Length;)
            {
                var m=Field.Match(s,i);
                if(!m.Success || m.Index!=i)return null;
                i+=m.Length;
                if((m.Groups[3].Value=="}")!=(i==s.Length))return null;
                string key=m.Groups[1].Value,v=m.Groups[2].Value;
                int bit=key=="vehicleId"?1:key=="op"?2:key=="w"?4:key=="a"?8:key=="s"?16:
                    key=="d"?32:key=="brake"?64:128;
                if((seen&bit)!=0 || (bit<=2)!=(v[0]=='"'))return null;
                seen|=bit;
                bool yes=v=="true";
                switch(bit)
                {
                    case 1:r.id=v.Substring(1,v.Length-2);break;
                    case 2:r.op=v.Substring(1,v.Length-2);break;
                    case 4:r.w=yes;break;
                    case 8:r.a=yes;break;
                    case 16:r.s=yes;break;
                    case 32:r.d=yes;break;
                    case 64:r.brake=yes;break;
                    case 128:r.active=yes;break;
                }
            }
            if(!DriveDPath.Known(r.id))return null;
            switch(r.op)
            {
                case "keys":return seen==127?r:null;
                case "pause":case "patrol":case "flow_pause":return seen==131?r:null;
                case "flow":case "flow_exit":
                case "cam_follow":case "cam_orbit":case "cam_aerial":case "cam_cockpit":
                case "cam_front":case "cam_rear":case "cam_roof":case "cam_fleet":case "cam_site":
                case "depart":case "rejoin":case "scan":
                case "select":case "stop":case "interact":case "exit":case "off":return seen==3?r:null;
                default:return null;
            }
        }
    }

    public sealed partial class CarBridge
    {
        DriveDFleet fleetD;
        bool ownsJobD,leaveAfterD;
        bool DrivingD => fleetD!=null && fleetD.Enabled;
        bool DriveDJob => ownsJobD;
        double driveReportAt,driveArmUntil;
        int dialSpeedD;
        string driveReason="";
        double reasonUntil;
        static bool DriveDLocal(Telemetry value) => value!=null && value.online && value.source=="sim" &&
            DriveDPath.Known(value.vehicleId);
        bool DriveDReady => state.engine && !state.leftDoor && !state.rightDoor &&
            !pvRearLeft && !pvRearRight && !pvTail && pvArm==0 && !pvBrush && vehicle.ReadyToDrive;
        bool DriveDScene => Site!=null && Site.Mode=="normal" && !scene.aerial && !scene.tour &&
            !opening && currentShot==0 && !inspecting && !washing.Active && !washOwned && DriveDLocal(state);

        void PresentDriveD()
        {
            // Keep operator switches from the accepted snapshot, but never
            // write local velocity into the stored source or its seq counter.
            displayed=state.ForTour();
            displayed.source=state.source;
            displayed.speed=Abs(fleetD.Selected.Pose.speed);
            dialSpeedD=RoundToInt(displayed.speed);
            instruments.Show(displayed);
        }

        void BindDriveD(bool arm)
        {
            if(fleetD==null)fleetD=new DriveDFleet();
            bool entering=!DrivingD || !fleetD.Armed || fleetD.Selected.Id!=state.vehicleId;
            if(!DrivingD)track.Dock();
            fleetD.Bind(state.vehicleId,arm);
            driveArmUntil=arm?0:Time.realtimeSinceStartupAsDouble+10;
            BindDriveEOrders();
            vehicle.DriveSlot=fleetD.Selected;
            vehicle.ManualSteer=vehicle.RouteSteer=0;
            if(entering)
            {
                StowEquipment();
                SetDriveDCamera();
            }
            if(!DriveDReady)fleetD.Release(true);
            track.Drive(fleetD,state.headlight,state.engine,false);
            DriveDMirrors();
            PresentDriveD();
        }

        void DriveDMirrors()
        {
            Site.DriveDStations=DrivingD;
            Site.DriveDRepairClearance=DrivingD && (fleetD.ClearRepair || DriveDJob && state.vehicleId=="CAR_002");
        }

        void LeaveDriveD(string reason)
        {
            if(!DrivingD)return;
            if(DriveDJob)CancelDriveDJob();
            if(FlowFActive)ClearFlowF();
            ownsJobD=leaveAfterD=false;
            fleetD.End();
            driveArmUntil=0;
            DriveEResetCamera();
            vehicle.DriveSlot=null;
            vehicle.ManualSteer=vehicle.RouteSteer=0;
            if(Site!=null)
            {
                DriveDMirrors();
                track.Dock();
            }
            PresentTelemetry();
            SetView(state.view);
            ReportDriveD(reason);
        }

        void HaltDriveD()
        {
            if(FlowFActive){ExitFlowF("interrupted");return;}
            if(DriveDJob)StopDriveDJob();
            else fleetD.Release(true);
        }

        // The browser also sends stop and refreshes keys every 100 ms.
        // Losing focus must release manual input even if JS cannot run.
        void OnApplicationFocus(bool focused)
        {
            if(!focused && DrivingD && !DriveDJob)fleetD.StopManual();
        }
        void OnApplicationPause(bool paused)
        {
            if(paused && DrivingD && !DriveDJob)fleetD.StopManual();
        }

        // ApplyState is still the only owner of the live model identity.
        // Rebinding the model alone never arms a new keyboard recipient.
        void AcceptDriveD(Telemetry next)
        {
            if(!DrivingD)return;
            if(!DriveDLocal(next) || next.source!=state.source)
            {
                LeaveDriveD("source");
                return;
            }
            if(next.vehicleId!=state.vehicleId)
            {
                // An unrelated state packet may not inherit the sequence or
                // start a return on an unrelated vehicle.
                if(FlowFActive && next.vehicleId!=FlowFNext){LeaveDriveD("blocked");return;}
                if(leaveAfterD){LeaveDriveD("");return;}
                if(DriveDJob)CancelDriveDJob();
                ownsJobD=leaveAfterD=false;
                if(fleetD.Docking)fleetD.Release(true);
                fleetD.Bind(next.vehicleId,false);
            }
            else if(!next.engine || next.leftDoor || next.rightDoor)
            {
                if(FlowFActive)ExitFlowF(!next.engine?"power":"doors");
                else HaltDriveD();
            }
            next.speed=0;
        }

        float DriveDRange(out float dx,out float dz)
        {
            dx=dz=0;
            return !DrivingD || state.vehicleId=="CAR_003"?-1:
                fleetD.Distance(DriveDTarget(state.vehicleId),out dx,out dz);
        }
        bool DriveDCanUse(float distance) => distance==0 && DriveEAvailable &&
            state.vehicleId!="CAR_003" && Abs(fleetD.Selected.Pose.speed)<=5;

        [Preserve] public void SetDriveD(string json)
        {
            var cmd=DriveDRequest.Parse(json);
            if(cmd==null || state==null || cmd.id!=state.vehicleId)return;
            // The new identity is authoritative at ApplyState, not select.
            // OFF is valid even in that gap and idempotent after a lost ack.
            if(cmd.op=="off")
            {
                if(!DrivingD){ReportDriveD();return;}
                if(DriveDJob)
                {
                    leaveAfterD=true;
                    if(FlowFActive)ExitFlowF("");else StopDriveDJob();
                    ReportDriveD("returning");
                }
                else LeaveDriveD("");
                return;
            }
            if(!DriveDLocal(state))
            {
                if(DrivingD)LeaveDriveD("source");
                else if(cmd.op=="select")ReportDriveD("source");
                return;
            }
            if(cmd.op=="select")
            {
                // Ignore late/repeated arm acknowledgements. In particular
                // they must not re-anchor a job or clear a pending handoff.
                if(FlowFActive && fleetD.Armed){ReportDriveD();return;}
                if(!DriveDScene || DriveDJob || DrivingD && fleetD.Docking)
                {
                    if(DrivingD && !fleetD.Armed)LeaveDriveD("blocked");
                    else ReportDriveD("blocked");
                    return;
                }
                state.speed=0;
                BindDriveD(true);
                if(FlowFActive)SelectedFlowF();
                ReportDriveD();
                return;
            }
            if(cmd.op=="flow_exit" && FlowFActive)
            {
                ExitFlowF("");
                ReportDriveD();
                return;
            }
            if(!DrivingD || !fleetD.Armed || fleetD.Selected.Id!=cmd.id)return;
            if(cmd.op=="flow" || FlowFActive)
            {
                CommandFlowF(cmd);
                return;
            }
            if(cmd.op=="stop")
            {
                if(!DriveDJob)fleetD.StopManual();
                ReportDriveD();
                return;
            }
            if(cmd.op=="exit")
            {
                HaltDriveD();
                ReportDriveD();
                return;
            }
            if(cmd.op=="pause")
            {
                bool ok=DriveDJob && PauseDriveDJob(cmd.active);
                ReportDriveD(ok?"":"blocked");
                return;
            }
            if(DriveDJob || fleetD.Docking || !DriveDScene){ReportDriveD("busy");return;}
            if(cmd.op.StartsWith("cam_",StringComparison.Ordinal))
            {
                DriveESetCamera(cmd.op.Substring(4));
                ReportDriveD();
                return;
            }
            if(!DriveDReady)
            {
                fleetD.Release(true);
                ReportDriveD(state.engine?"doors":"power");
                return;
            }
            if(fleetD.Assisting && cmd.op!="keys"){ReportDriveD("busy");return;}
            switch(cmd.op)
            {
                case "keys":
                    fleetD.Input(cmd.w,cmd.a,cmd.s,cmd.d,cmd.brake,Time.realtimeSinceStartupAsDouble);
                    break;
                case "patrol":
                    if(!cmd.active)fleetD.Release(true);
                    else if(!fleetD.Selected.Patrol && !fleetD.ResumePatrol())
                    {ReportDriveD("route");return;}
                    break;
                case "depart":case "rejoin":
                    RequestDriveETrip(cmd.op=="rejoin");
                    return;
                case "scan":
                    if(!DriveECanScan){ReportDriveD("scan");return;}
                    fleetD.BeginSurvey();
                    break;
                case "interact":
                    if(!DriveDCanUse(DriveDRange(out _,out _))){ReportDriveD("range");return;}
                    fleetD.BeginDock();
                    break;
            }
            ReportDriveD();
        }

        void TickDriveD(float dt,bool dynamics)
        {
            if(!DrivingD)return;
            if(Site==null || !DriveDLocal(state)){LeaveDriveD("source");return;}
            if(!fleetD.Armed && Time.realtimeSinceStartupAsDouble>=driveArmUntil)
            {LeaveDriveD("blocked");return;}
            var car=fleetD.Selected;
            if(!DriveDJob && !DriveDScene){LeaveDriveD("scene");return;}
            if(FlowFActive)TickFlowF(dt);
            else MoveDriveD(car,dt);
            if(!DrivingD)return;
            DriveDMirrors();
            track.Drive(fleetD,state.headlight,state.engine,DriveDJob);
            displayed.speed=DriveDJob?0:Abs(car.Pose.speed);
            if(RoundToInt(displayed.speed)!=dialSpeedD)
            {
                dialSpeedD=RoundToInt(displayed.speed);
                instruments.Show(displayed);
            }
            if(!DriveDJob)vehicle.SetDynamics(dynamics,car.Lateral,car.Longitudinal,0,VisualNight);
        }

        void MoveDriveD(DriveDVehicle car,float dt)
        {
            if(!DriveDJob)
            {
                if(!DriveDReady)fleetD.Release(true);
                if(fleetD.Align!=null && fleetD.Align.Progress>=1)
                {
                    fleetD.Release(true);
                    ownsJobD=true;
                    if(!StartDriveDJob(car.Id))
                    {
                        ownsJobD=false;
                        ReportDriveD("blocked");
                    }
                    driveReportAt=0;
                }
            }
            fleetD.Update(dt,Time.realtimeSinceStartupAsDouble,DriveDJob);
            if((fleetD.Docking || fleetD.Departure!=null) && car.Obstructed)
            {
                fleetD.Release(true);
                ReportDriveD("occupied");
            }
            else if(fleetD.Scanning)StepDriveESurvey(dt);
            else if(fleetD.Departure!=null && fleetD.Departure.Progress>=1)
            {
                string result=fleetD.HandBack();
                ReportDriveD(result=="route"?"rejoin":result);
            }
            if(fleetD.Waiting && Abs(car.Pose.speed)<.001f)
            {
                ReportDriveD(fleetD.Plan(DriveDTarget(car.Id)));
            }
        }

        void FinishDriveD(float dt)
        {
            if(!DrivingD)return;
            if(DriveDJob)
            {
                DriveDJobStep(FlowFPaused?0:dt);
                var car=fleetD.Selected;
                var p=vehicleRoot.position;
                car.Pose.x=p.x;car.Pose.z=p.z;
                car.Pose.yaw=vehicleRoot.eulerAngles.y;
                vehicle.ObserveDriveD(dt);
                if(!DriveDJobActive)
                {
                    ownsJobD=false;
                    car.Stop();
                    if(leaveAfterD){LeaveDriveD("");return;}
                    if(FlowFActive)FlowFReceipt();
                    track.Drive(fleetD,state.headlight,state.engine,false);
                    SetDriveDCamera();
                    driveReportAt=0;
                }
                DriveDMirrors();
            }
        }

        // Project anchors only after PositionCamera has installed this frame.
        void AfterDriveDFrame()
        {
            if(DrivingD && fleetD.Armed && Time.unscaledTimeAsDouble>=driveReportAt)ReportDriveD(null);
        }

        [Serializable] sealed class DriveDCarReport
        {
            public string vehicleId,phase;
            public bool patrol;
            public int laps;
            public float x,z,yaw,speed,steer;
            public double metres,wheelDegrees;
        }
        [Serializable] sealed class DriveDReport
        {
            public string vehicleId,mode,phase,reason,prompt;
            public string camera,washTask,repairTask;
            public bool flow,flowPaused;
            public string flowStep,flowNext,flowError;
            public float flowProgress;
            public Vector3 flowEast,flowWest;
            public bool canDepart,canRejoin,canScan,departing,scanning;
            public float radar,taskProgress;
            public int frameCount,laps;
            public bool active,patrol,canInteract,paused;
            public float speed,distance,progress,dx,dz;
            public DriveDCarReport[] cars={new DriveDCarReport(),new DriveDCarReport(),new DriveDCarReport()};
        }
        readonly DriveDReport driveDStatus=new DriveDReport();

        string DriveDSnapshot()
        {
            var v=driveDStatus;
            v.vehicleId=state.vehicleId;
            v.frameCount=Time.frameCount;
            // An unarmed rebind still owns a live fleet until End().
            v.active=DrivingD;
            var selected=fleetD?.Selected;
            v.camera=DriveECameraKey;
            v.canDepart=DriveECanDepart;
            v.canRejoin=DriveECanRejoin;
            v.canScan=DriveECanScan;
            v.departing=v.active && fleetD.Departure!=null;
            v.scanning=v.active && fleetD.Scanning;
            v.taskProgress=v.active?fleetD.TaskProgress:0;
            v.washTask=westTask;
            v.repairTask=eastTask;
            v.flow=FlowFActive;
            v.flowPaused=FlowFPaused;
            v.flowStep=FlowFStep;
            v.flowNext=FlowFNext;
            v.flowError=flowFError;
            v.flowProgress=FlowFProgress;
            v.flowEast=v.flowWest=Vector3.zero;
            if(v.flow)FlowFAnchors(out v.flowEast,out v.flowWest);
            v.radar=v.active && fleetD.Armed && !DriveDJob?fleetD.Radar:-1;
            v.patrol=v.active && selected.Patrol;
            v.laps=selected?.Laps??0;
            v.speed=DrivingD?selected.Pose.speed:0;
            v.distance=DriveDRange(out v.dx,out v.dz);
            v.mode=!v.active?"off":DriveDJob?(v.vehicleId=="CAR_001"?"wash":"repair"):
                fleetD.Docking?"align":v.patrol?"patrol":"manual";
            v.canInteract=DriveDCanUse(v.distance);
            v.prompt=v.active && !v.flow && v.distance>=0 && v.distance<35 && !fleetD.Docking && !DriveDJob && !fleetD.Assisting?
                v.vehicleId=="CAR_001"?"wash":"repair":"";
            v.reason=Time.unscaledTimeAsDouble<reasonUntil?driveReason:
                v.patrol && (selected.Yielding || fleetD.WaitAtGate(selected))?"yield":
                v.active && selected.Obstructed?"occupied":"";
            v.progress=DriveDJob?Clamp01(DriveDJobProgress):DrivingD && fleetD.Align!=null?fleetD.Align.Progress:0;
            v.paused=DriveDJob && DriveDJobPaused;
            v.phase=DriveDJob?DriveDJobPhase:v.scanning?"scan":v.departing?(fleetD.Rejoining?"rejoin":"depart"):
                DrivingD && fleetD.Waiting?"brake":
                DrivingD && fleetD.Docking?"align":v.patrol?selected.Phase:"";
            for(int i=0;i<3;i++)
            {
                var slot=fleetD?.Cars[i];
                var r=v.cars[i];
                r.vehicleId=slot?.Id??(i==0?"CAR_001":i==1?"CAR_002":"CAR_003");
                var p=slot!=null?slot.Pose:DriveDPath.Spawn(r.vehicleId);
                r.x=p.x;r.z=p.z;r.yaw=p.yaw;r.speed=p.speed;r.steer=p.steer;
                r.metres=slot?.Metres??0;r.wheelDegrees=slot?.WheelDegrees??0;
                r.patrol=slot!=null && slot.Patrol;r.laps=slot?.Laps??0;r.phase=slot?.Phase??"";
            }
            return JsonUtility.ToJson(v);
        }
#if UNITY_EDITOR
        public string DriveDProof() => DriveDSnapshot();
#endif
#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void CarDriveD(string json);
#endif
        void ReportDriveD(string reason="")
        {
            if(reason!=null){driveReason=reason;reasonUntil=Time.unscaledTimeAsDouble+.8;}
            driveReportAt=Time.unscaledTimeAsDouble+.1;
#if UNITY_WEBGL && !UNITY_EDITOR
            if(!closed)CarDriveD(DriveDSnapshot());
#endif
        }
    }
}
