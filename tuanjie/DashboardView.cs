using System;
using UnityEngine;
using UnityEngine.Scripting;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        [Serializable]
        sealed class DashboardPose
        {
            public bool enabled;
            public string vehicleId;
            public int unit;
            public float x;
            public float z;
            public float yaw;
            public float routeProgress;
            public bool showRoute;
            public DashboardJob job;
        }

        [Serializable]
        sealed class DashboardJob
        {
            public int mirror;
            public string phase;
            public float progress;
            public float height;
        }

        DashboardPose dashboardPose;
        bool dashboardAnnounced;
        bool dashboardTracking;
        Vector3 dashboardPosition;
        float dashboardYaw;

#if UNITY_WEBGL && !UNITY_EDITOR
        [System.Runtime.InteropServices.DllImport("__Internal")]
        static extern void CarTwinDashboardReady();
#endif

        [Preserve]
        public void SetDashboardPose(string json)
        {
            if (string.IsNullOrEmpty(json) || json.Length > 384) return;
            DashboardPose pose;
            try { pose = JsonUtility.FromJson<DashboardPose>(json); }
            catch (ArgumentException) { return; }
            if (pose == null) return;
            if (!pose.enabled)
            {
                dashboardPose = null;
                ReleaseDashboardWash();
                dashboardTracking = false;
                return;
            }
            if (pose.vehicleId != state.vehicleId) return;
            string phase;
            switch (pose.vehicleId)
            {
                case "CAR_001": phase = "wash"; break;
                case "CAR_002": phase = "repair"; break;
                case "CAR_003": phase = "scan"; break;
                default: return;
            }
            if (!(Mathf.Abs(pose.x) <= 4000f && Mathf.Abs(pose.z) <= 4000f) || !Finite(pose.yaw)) return;
            pose.yaw %= 360f;
            if (!Finite(pose.routeProgress)) pose.routeProgress = 0f;
            var work = pose.job;
            if (work != null && (!Finite(work.progress) || work.phase != phase ||
                (phase == "repair" && !(work.height >= 1f && work.height <= 3f)))) pose.job = null;
            if (pose.job == null) ReleaseDashboardWash();
            dashboardMirrorShot = null;
            dashboardPose = pose;
        }

        bool DashboardFollowing => dashboardPose != null && Site != null &&
            Site.Mode == "normal" && state.vehicleId == dashboardPose.vehicleId && currentShot == 0 && !DrivingD;

        bool DashboardScanPoint(out int mirror, out float progress)
        {
            mirror = -1;
            progress = 0f;
            var job = dashboardPose?.job;
            if (!DashboardFollowing || !dashboardTracking || job?.phase != "scan" ||
                job.mirror < 0 || job.mirror >= Site.MirrorCount ||
                (Site.MirrorCentre(job.mirror) - dashboardPosition).sqrMagnitude > 64f) return false;
            mirror = job.mirror;
            progress = Mathf.Clamp01(job.progress);
            return true;
        }

        void DashboardScanFrame()
        {
            if (!DashboardScanPoint(out var mirror, out var progress)) return;
            // Sweep across the visible aperture, settle at centre and park the gimbal
            // within the scan phase. Position and camera share the simulation clock.
            float sweep = ServiceRig.Ease(.18f, .65f, progress);
            float settle = ServiceRig.Ease(.65f, .82f, progress);
            float u = Mathf.Lerp(Mathf.Lerp(-1.85f, 1.85f, sweep), 0f, settle);
            float v = Mathf.Lerp(Mathf.Lerp(.74f, -.77f, sweep), 0f, settle);
            vehicle.DashboardScanAim = Site.DashboardMirrorSurface(mirror, u, v);
            vehicle.DashboardScanWeight = ServiceRig.Ease(0f, .18f, progress) *
                (1f - ServiceRig.Ease(.82f, 1f, progress));
        }

        bool DashboardRepairPoint(out Vector3 target, out float progress)
        {
            target = Vector3.zero;
            progress = 0f;
            if (!DashboardFollowing || !dashboardTracking || dashboardPose.job?.phase != "repair") return false;
            var work = dashboardPose.job;
            if (work.mirror < 0 || work.mirror >= Site.MirrorCount) return false;
            var mirror = Site.MirrorCentre(work.mirror);
            var approach = dashboardPosition - mirror;
            if (approach.sqrMagnitude > 64f) return false;
            target = mirror + approach.normalized * .18f + Vector3.up * work.height;
            progress = Mathf.Clamp01(work.progress);
            return true;
        }

        bool DrawDashboardRepair()
        {
            if (!DashboardRepairPoint(out var target, out var progress)) return false;
            Site.Arm.DrawDashboard(vehicle.SprungBody, target, progress);
            return true;
        }

        float? UpdateDashboardPose(out float turn)
        {
            turn = 0f;
            vehicle.DashboardScanAim = null;
            if (!DashboardFollowing)
            {
                dashboardTracking = false;
                return null;
            }

            // The survey uses east/north. The station mesh uses Unity X/Z in metres.
            var target = new Vector3(dashboardPose.x, 0, dashboardPose.z);
            var previous = dashboardPosition;
            float previousYaw = dashboardYaw;
            bool snap = !dashboardTracking || (target - previous).sqrMagnitude > 625f;
            float blend = snap ? 1f : 1f - Mathf.Exp(-22f * Time.unscaledDeltaTime);
            dashboardPosition = Vector3.Lerp(dashboardPosition, target, blend);
            dashboardYaw = Mathf.LerpAngle(dashboardYaw, dashboardPose.yaw, blend);
            dashboardTracking = true;
            if (dashboardWashVehicle != null) return 0f;
            vehicleRoot.SetPositionAndRotation(dashboardPosition, Quaternion.Euler(0, dashboardYaw, 0));
            DashboardScanFrame();

            if (snap) return 0f;
            turn = Mathf.DeltaAngle(previousYaw, dashboardYaw);
            var direction = Quaternion.Euler(0, previousYaw + turn * .5f, 0) * Vector3.forward;
            return Vector3.Dot(dashboardPosition - previous, direction);
        }

        bool DashboardFrame()
        {
            if (!dashboardAnnounced && Site != null)
            {
                dashboardAnnounced = true;
#if UNITY_WEBGL && !UNITY_EDITOR
                CarTwinDashboardReady();
#endif
            }
            if (DashboardFacilityFrame()) return true;
            if (DrawDashboardFleetView()) return true;
            if (DashboardMirrorFrame()) return true;
            if (DrawDashboardRouteView()) return true;
            if (!DashboardFollowing || !dashboardTracking) return false;

            var facing = Quaternion.Euler(0, dashboardYaw, 0);
            bool observer = state.vehicleId == "CAR_003";
            var eye = dashboardPosition + facing * (observer ? new Vector3(.95f, 1.45f, -2.8f) : new Vector3(2.8f, 4.4f, -8.5f));
            var focus = dashboardPosition + facing * (observer ? new Vector3(0, .45f, .35f) : new Vector3(0, 1.3f, 1.2f));
            if (observer && DashboardScanPoint(out var mirror, out var scan))
            {
                var centre = Site.MirrorCentre(mirror);
                var toward = (centre - dashboardPosition).normalized;
                var workEye = dashboardPosition - toward * 2.25f + Vector3.Cross(Vector3.up, toward) * 2.2f + Vector3.up * 1.7f;
                var workFocus = Vector3.Lerp(dashboardPosition + Vector3.up * .45f,
                    Site.DashboardMirrorSurface(mirror, 0f, 0f), .34f);
                float blend = ServiceRig.Ease(0f, .23f, scan) * (1f - ServiceRig.Ease(.74f, 1f, scan));
                eye = Vector3.Lerp(eye, workEye, blend);
                focus = Vector3.Lerp(focus, workFocus, blend);
            }
            else if (dashboardWashVehicle != null) DashboardWashCamera(ref eye, ref focus);
            else if (DashboardRepairPoint(out var target, out var progress))
            {
                var along = Vector3.ProjectOnPlane(target - dashboardPosition, Vector3.up).normalized;
                var workFocus = Vector3.Lerp(vehicle.SprungBody.TransformPoint(new Vector3(0f, 1.2f, -1.28f)), target, .55f);
                float blend = ServiceRig.Ease(0f, .16f, progress) * (1f - ServiceRig.Ease(.76f, 1f, progress));
                var workEye = workFocus - along * 2.6f - Vector3.Cross(Vector3.up, along) * 6.4f + Vector3.up * 3.1f;
                eye = Vector3.Lerp(eye, workEye, blend);
                focus = Vector3.Lerp(focus, workFocus, blend);
            }
            view.transform.SetPositionAndRotation(eye, Quaternion.LookRotation(focus - eye));
            view.nearClipPlane = observer ? .06f : .09f;
            view.farClipPlane = 7000f;
            view.fieldOfView = 48f;
            UpdateShadowDistance(68f);
            return true;
        }
    }
}
