using UnityEngine;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        readonly WashCControl dashboardWash = new WashCControl();
        PVVehicle dashboardWashVehicle;
        SolarPark dashboardWashSite;
        int dashboardWashMirror;
        float dashboardWashProgress, dashboardWashDelta, dashboardWashBlend;
        Vector3 dashboardWashPin;
        Quaternion dashboardWashBearing;

        bool DriveDashboardWash()
        {
            var job = dashboardPose?.job;
            if (!DashboardFollowing || job?.phase != "wash" || !vehicle.HasWashTool || !brushPivot ||
                job.mirror < 0 || job.mirror >= Site.MirrorCount)
            {
                ReleaseDashboardWash();
                return false;
            }

            var arrival = new Vector3(dashboardPose.x, 0, dashboardPose.z);
            var pin = Site.MirrorCentre(job.mirror);
            var approach = arrival - pin;
            if (approach.sqrMagnitude > 64f || approach.sqrMagnitude < 1f)
            {
                ReleaseDashboardWash();
                return false;
            }

            float progress = Mathf.Clamp01(job.progress);
            if (dashboardWashVehicle != vehicle || dashboardWashSite != Site ||
                dashboardWashMirror != job.mirror || progress < dashboardWashProgress)
            {
                ReleaseDashboardWash();
                dashboardWashVehicle = vehicle;
                dashboardWashSite = Site;
                dashboardWashMirror = job.mirror;
                dashboardWashPin = pin;
                float bearing = Vector3.SignedAngle(Vector3.back, approach, Vector3.up);
                dashboardWashBearing = Quaternion.Euler(0, bearing, 0);
                dashboardWashProgress = progress;
            }

            dashboardWashDelta = Mathf.Min(.35f, (progress - dashboardWashProgress) * WashCControl.TotalSeconds);
            dashboardWashProgress = progress;
            dashboardWash.SampleDashboard(progress);

            // Keep the stock path and mechanisms in their measured frame. Rotate the
            // whole bay about the surveyed mirror and join it from the simulated road.
            var lane = new WashCLane(dashboardWash.Current);
            dashboardWashBlend = dashboardWash.Phase == "dock"
                ? ServiceRig.Ease(0f, .9f, dashboardWash.PhaseT)
                : dashboardWash.Phase == "home" ? 1f - ServiceRig.Ease(.4f, 1f, dashboardWash.PhaseT) : 1f;
            if (progress >= 1f) dashboardWashBlend = 0f;
            var point = pin + dashboardWashBearing * (new Vector3(lane.X, 0, lane.Z) - SolarPark.Trial);
            var rotation = dashboardWashBearing * Quaternion.Euler(0, lane.Yaw, 0);
            vehicleRoot.SetPositionAndRotation(Vector3.Lerp(arrival, point, dashboardWashBlend),
                Quaternion.Slerp(Quaternion.Euler(0, dashboardPose.yaw, 0), rotation, dashboardWashBlend));
            vehicle.SetDynamics(false, 0f, 0f, 0f, VisualNight);
            vehicle.PoseWashC(dashboardWash, lane);
            var panel = dashboardWashBearing * Quaternion.LookRotation(WashCEffects.Slope, WashCEffects.Normal);
            Site.PoseDashboardWashMirror(job.mirror, panel, dashboardWashBlend);
            return true;
        }

        void DashboardWashFeedback()
        {
            var face = dashboardWashPin + dashboardWashBearing * (WashCEffects.Face - SolarPark.Trial);
            var toBay = Quaternion.Inverse(dashboardWashBearing);
            var point = toBay * (BrushCenter - face);
            var axis = toBay * BrushAxis;
            var pose = dashboardWash.Current;
            bool contact = dashboardWash.Wiping && Mathf.Abs(Vector3.Dot(point, WashCEffects.Normal) - .496f) <= .0015f &&
                Mathf.Abs(axis.x) > .99999f && Mathf.Abs(Vector3.Dot(axis, WashCEffects.Normal)) < .0005f &&
                Mathf.Abs(point.x - pose.lane) < .003f &&
                Mathf.Abs(Vector3.Dot(point, WashCEffects.Slope) - (5f * pose.lift - 2.5f)) < .003f;
            Site.Wash.Frame(dashboardWashDelta, contact, dashboardWashDelta <= 0f, dashboardWash.Spray,
                dashboardWash.Running, BrushCenter, BrushAxis, brushPivot, picture.Tier, dashboardWashBearing, face);
        }

        void ReleaseDashboardWash()
        {
            if (dashboardWashVehicle == null) return;
            if (dashboardWashVehicle == vehicle && vehicle.HasWashTool) vehicle.EndWashC();
            if (dashboardWashSite == Site)
            {
                Site.PoseDashboardWashMirror(-1, Quaternion.identity, 0f);
                Site.Wash.Frame(0f, false, false, false, false, Vector3.zero, Vector3.forward);
            }
            dashboardWashVehicle = null;
            dashboardWashSite = null;
            dashboardWash.Reset();
        }

        void DashboardWashCamera(ref Vector3 eye, ref Vector3 focus)
        {
            var bearing = dashboardWashBearing;
            var pivot = dashboardWashPin + Vector3.up * 3.5f;
            var workFocus = Vector3.Lerp(vehicleRoot.position + Vector3.up * 1.9f, pivot, .53f);
            var workEye = workFocus + bearing * new Vector3(7.8f, 4.5f, -9.5f);
            eye = Vector3.Lerp(eye, workEye, dashboardWashBlend);
            focus = Vector3.Lerp(focus, workFocus, dashboardWashBlend);
        }
    }

    internal sealed partial class SolarPark
    {
        int dashboardMirror = -1, overriddenMirror = -1;
        Quaternion dashboardPanel;
        float dashboardTilt;
        Matrix4x4 trackingPose;

        internal void PoseDashboardWashMirror(int index, Quaternion panel, float tilt)
        {
            dashboardMirror = index;
            dashboardPanel = panel;
            dashboardTilt = tilt;
        }

        void OrientWithDashboardWash()
        {
            // Restore the native tracking pose before updating the sun's orientation.
            if (overriddenMirror >= 0) poses[overriddenMirror] = trackingPose;
            overriddenMirror = dashboardMirror;
            Orient();
            if (overriddenMirror < 0) return;
            trackingPose = poses[overriddenMirror];
            var rotation = Quaternion.Slerp(trackingPose.rotation, dashboardPanel, dashboardTilt);
            var pivot = centres[overriddenMirror] + Axle;
            poses[overriddenMirror] = Matrix4x4.TRS(pivot - rotation * Axle, rotation, Vector3.one);
        }
    }
}
