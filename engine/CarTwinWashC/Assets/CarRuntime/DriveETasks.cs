using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        // Per simulation, never sent to the vehicle API. Switching the active
        // model does not reset the condition of either mirror. A new park does.
        string westTask="unknown",eastTask="unknown";
        bool westPassA,westPassB,eastSeated,eastTurned;
        System.WeakReference<SolarPark> inspectedPark;

        void BindDriveEOrders()
        {
            if(inspectedPark==null || !inspectedPark.TryGetTarget(out var previous) || previous!=Site)
            {
                westTask=eastTask="unknown";
                inspectedPark=new System.WeakReference<SolarPark>(Site);
            }
            else if(westTask=="done" && Site.Wash.Progress<1)westTask="pending";
        }

        void BeginDriveEOrder()
        {
            if(DriveDWash)
            {
                westPassA=westPassB=false;
                westTask="active";
            }
            else
            {
                eastSeated=eastTurned=false;
                eastTask="active";
            }
        }

        // Called after WashFeedback / TickRepair, not at command dispatch.
        // Even the last displayed frame of an abort is not proof of success.
        void ObserveDriveEOrder()
        {
            if(DriveDJobReturning || DriveDJobPaused)return;
            if(DriveDWash)
            {
                if(!contactC || !sprayingC || !washing.Wiping)return;
                if(washing.Current.lane<0)westPassA=true;
                else westPassB=true;
            }
            else if(job.engaged && job.errorMM<.15f)
            {
                if(!job.reset && Abs(job.angle)<.5f)eastSeated=true;
                if(eastSeated && job.reset && Abs(job.angle-90)<.5f)eastTurned=true;
            }
        }

        void EndDriveEOrder(bool finished)
        {
            bool ok=finished && !DriveDJobReturning && DrivingD && DriveDLocal(state);
            if(DriveDWash)
            {
                bool clean=ok && westPassA && westPassB && Site!=null && Site.Wash.Progress>=1 &&
                    washing.Phase=="done" && !washOwned && vehicle.ArmActual==0 && !pvBrush;
                westTask=clean?"done":"pending";
            }
            else
            {
                bool reset=ok && eastSeated && eastTurned && job.reset && job.time>=24 && !job.playing &&
                    Site!=null && Site.Arm!=null && Site.Arm.RetainerSecured;
                eastTask=reset?"done":"pending";
            }
        }

        bool DriveEAvailable => DrivingD && !FlowFActive && fleetD.Armed && !DriveDJob && !DriveDJobActive &&
            !fleetD.Docking && !fleetD.Selected.Patrol && !fleetD.Assisting &&
            DriveDScene && DriveDReady && !leaveAfterD;
        bool DriveECanScan => DriveEAvailable && state.vehicleId=="CAR_003" &&
            DriveDPath.SurveyArea(fleetD.Selected.Pose) && Abs(fleetD.Selected.Pose.speed)<=5;
        // The pose tolerance only identifies a hand-back. In particular,
        // the cabinet-side pickup clearance is smaller than that tolerance.
        // Both buttons must clear the actual footprint before showing.
        bool DriveECanDepart => DriveEAvailable && DriveDPath.AtHandback(state.vehicleId,fleetD.Selected.Pose) &&
            DriveDPath.ClearExit(state.vehicleId,fleetD.Selected.Pose);
        bool DriveECanRejoin => DriveEAvailable && (DriveDPath.AtHandback(state.vehicleId,fleetD.Selected.Pose) ||
            DriveDPath.NearCircuit(fleetD.Selected.Pose)) && DriveDPath.ClearExit(state.vehicleId,fleetD.Selected.Pose);

        void RequestDriveETrip(bool join)
        {
            if(!(join?DriveECanRejoin:DriveECanDepart))
            {
                ReportDriveD(join?"rejoin":"depart");
                return;
            }
            var car=fleetD.Selected;
            // At a service hand-back, always clear the mirror before giving
            // the patrol its own measured northbound run-in. At the shoulder
            // pull left first to avoid other parked vehicles on that side.
            if(!join || DriveDPath.AtHandback(car.Id,car.Pose) || DriveDPath.AtLayby(car.Pose))
            {
                string reason=fleetD.Depart(DriveDTarget("CAR_001"),join);
                ReportDriveD(reason=="route"?(join?"rejoin":"depart"):reason);
                return;
            }
            ReportDriveD(fleetD.ResumePatrol()?"":"rejoin");
        }

        void StepDriveESurvey(float dt)
        {
            var car=fleetD.Selected;
            if(car.Id!="CAR_003" || car.Obstructed || !DriveDPath.SurveyArea(car.Pose))
            {
                fleetD.Release(false);
                ReportDriveD("scan");
                return;
            }
            if(!fleetD.Surveyed(dt))return;
            // A local survey reads the simulated coating and the service
            // receipt. No image recognition, and no synthetic completion.
            if(westTask!="done" || Site.Wash.Progress<1)westTask="pending";
            if(eastTask!="done" || !eastTurned)eastTask="pending";
            fleetD.Release(false);
            ReportDriveD();
        }
    }
}
