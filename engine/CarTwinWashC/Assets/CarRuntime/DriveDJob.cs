using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        // Private to the active presentation. Neither telemetry nor route
        // distance is used as a substitute for arriving at the actual bay.
        string driveDOwner;
        bool driveDReturning;
        float driveDRepairTravel,driveDSettle;
        bool DriveDJobActive => driveDOwner!=null;
        bool DriveDWash => driveDOwner=="CAR_001";
        bool DriveDJobReturning => driveDReturning || (DriveDWash && washing.Aborting);
        bool DriveDJobPaused => DriveDJobActive && !DriveDJobReturning &&
            (DriveDWash ? washing.Paused : !job.playing && job.time<24);
        float DriveDJobProgress => !DriveDJobActive ? 0 :
            DriveDWash ? washing.Progress : job.time/24;
        static readonly string[] RepairStages={
            "arrival","bed","reach","insert","turn","withdraw","stow","done"
        };
        string DriveDJobPhase => !DriveDJobActive ? "" : DriveDWash ? washing.Phase :
            driveDReturning ? "abort" : RepairStages[job.stage];

        Vector3 DriveDTarget(string id)
        {
            if(id=="CAR_001")
            {
                var entry=new WashCLane(default);
                return new Vector3(entry.X,entry.Yaw,entry.Z);
            }
            if(id=="CAR_002")return ServiceRig.Stop+new Vector3(8.4f,-90,0);
            return Vector3.zero;
        }

        // Retain the standalone work view at the translated lane entrance.
        // The ordinary convoy still belongs to ring 01 and must not pull this
        // truck back during idle, or overwrite the last frame of the job.
        bool HoldWashD()
        {
            if(!AtWash || washing.Active || (DrivingD && !DriveDWash))return false;
            track.WashPosition(new WashCLane(default),state.headlight,state.engine);
            vehicle.SelectWash(true);
            if(!SafeWash && pvArm>0)StowEquipment();
            vehicle.RouteSteer=0;
            return true;
        }

        bool StartDriveDJob(string id)
        {
            if(!DrivingD || !DriveDJob || DriveDJobActive || Site==null || Site.Mode!="normal" ||
               id!=state.vehicleId || (id!="CAR_001" && id!="CAR_002") ||
               currentShot!=0 || opening || scene.tour || scene.aerial || !Simulation(state) ||
               state.speed!=0 || !state.engine || state.leftDoor || state.rightDoor ||
               pvRearLeft || pvRearRight || pvTail || pvArm!=0 || pvBrush ||
               !vehicle.ReadyToDrive || washing.Active || washOwned)return false;
            Vector3 goal=DriveDTarget(id);
            Vector3 error=vehicleRoot.position-new Vector3(goal.x,0,goal.z);
            if(!(error.sqrMagnitude<=.0005f*.0005f &&
                 Abs(DeltaAngle(vehicleRoot.eulerAngles.y,goal.y))<=.002f))return false;
            if(id=="CAR_001" && (!vehicle.HasWashTool || !brushPivot))return false;
            if(id=="CAR_002" && !AllowedRepair())return false;

            driveDOwner=id;
            driveDReturning=false;
            driveDRepairTravel=driveDSettle=0;
            BeginDriveEOrder();
            sweep=lift=0;scale=1;
            if(DriveDWash)
            {
                Site.Mode="work";
                Site.WashClearance=true;Site.WashGlint=false;
                pendingWashView=null;
                washing.Loop=false;washing.Camera="auto";washing.Spray=true;washing.Rate=1;
                if(washing.Phase=="done" || Site.Wash.Progress>=1)Site.Wash.Reset();
                washing.Start();
                ReportWash();
            }
            else
            {
                Site.Mode="repair";
                StartRepair();
                job.stage=0;
            }
            return true;
        }

        bool PauseDriveDJob(bool pause)
        {
            if(!DriveDJobActive || DriveDJobReturning)return false;
            if(DriveDWash)
            {
                if((!pause && !SafeWash) || !washing.Pause(pause))return false;
                ReportWash();
            }
            else
            {
                if(job.time>=24 || job.playing!=pause || !AllowedRepair())return false;
                job.playing=!pause;
                reportIn=0;
            }
            if(FlowFActive)FlowFPaused=pause;
            return true;
        }

        void StopDriveDJob()
        {
            if(!DriveDJobActive || DriveDJobReturning)return;
            driveDReturning=true;
            if(DriveDWash)
            {
                washing.Stop();
                ReportWash("returning");
            }
            else
            {
                job.playing=true;
                reportIn=0;
            }
        }

        // ServiceMotion has identical stowed arms at t=0..5 and t=24.
        // Before turning the lock, retrace the insertion with the wheels
        // stationary. Once turning has started, finish and withdraw along the
        // recorded trajectory. Never jump the tip or rotate it across the slot.
        void TickDriveDRepair(float dt)
        {
            if(!job.playing || !driveDReturning && !vehicle.ReadyToDrive)return;
            if(driveDReturning && job.time<15)
            {
                if(job.time>5)job.time=Max(5,job.time-dt);
                if(job.time<=5)job.playing=false;
            }
            else
            {
                job.time=Min(24,job.time+dt);
                if(job.time>=24)job.playing=false;
            }
            if(!job.playing)reportIn=0;
        }

        // Called after the current frame's physical pose, wash and arm
        // feedback. Only then may the driver adopt the measured wheel phase.
        void DriveDJobStep(float dt)
        {
            if(!DriveDJobActive)return;
            if(!DrivingD || !DriveDJob || state.vehicleId!=driveDOwner ||
               (DriveDWash ? !AtWash : !InRepair))
            {
                CancelDriveDJob();
                return;
            }
            ObserveDriveEOrder();
            if(DriveDWash)
            {
                if(washing.Active || washOwned || vehicle.ArmActual!=0 || pvBrush)return;
                if(washing.Phase!="done")driveDReturning=true;
            }
            else if(job.playing || (job.time<24 && !(driveDReturning && job.time<=5)))return;
            // Keep the washed-plate reflection or the locked cabinet in view.
            // A stop request skips this hold, but never skips physical stow.
            if(!driveDReturning)
            {
                driveDSettle+=dt;
                if(driveDSettle<(DriveDWash?2.1f:.5f))return;
            }
            ReleaseDriveDJob(true);
        }

        // Forced disposal only (vehicle, source or field has been replaced).
        // Never use track.Dock or replay an approach on the replacement car.
        void CancelDriveDJob()
        {
            if(!DriveDJobActive)return;
            if(DriveDWash)
            {
                washing.Reset();
                washOwned=contactC=sprayingC=false;
                vehicle?.EndWashC();
                if(vehicle!=null)StowEquipment();
                Site?.Wash.Frame(0,false,false,false,false,BrushCenter,BrushAxis,brushPivot,picture.Tier);
                ReportWash("released");
            }
            ReleaseDriveDJob();
        }

        void ReleaseDriveDJob(bool finished=false)
        {
            EndDriveEOrder(finished);
            if(Site!=null)
            {
                if(Site.Mode=="work" || Site.Mode=="repair")Site.Mode="normal";
                Site.WashClearance=Site.WashGlint=false;
            }
            pendingWashView=null;
            job.playing=driveDReturning=false;
            driveDOwner=null;
            sweep=lift=0;scale=1;
        }
    }
}
