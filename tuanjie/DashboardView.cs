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
            public float x;
            public float z;
            public float yaw;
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
            if (pose.vehicleId != state.vehicleId || (pose.vehicleId != "CAR_001" && pose.vehicleId != "CAR_002")) return;
            if (!(Mathf.Abs(pose.x) <= 4000f && Mathf.Abs(pose.z) <= 4000f) || !Finite(pose.yaw)) return;
            pose.yaw %= 360f;
            var work = pose.job;
            if (work != null && (!Finite(work.progress) ||
                (pose.vehicleId == "CAR_001" ? work.phase != "wash" :
                    work.phase != "repair" || !(work.height >= 1f && work.height <= 3f)))) pose.job = null;
            if (pose.job == null) ReleaseDashboardWash();
            dashboardPose = pose;
        }

        bool DashboardFollowing => dashboardPose != null && Site != null &&
            Site.Mode == "normal" && state.vehicleId == dashboardPose.vehicleId && currentShot == 0 && !DrivingD;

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
            if (!DashboardFollowing || !dashboardTracking) return false;

            var facing = Quaternion.Euler(0, dashboardYaw, 0);
            var eye = dashboardPosition + facing * new Vector3(2.8f, 4.4f, -8.5f);
            var focus = dashboardPosition + facing * new Vector3(0, 1.3f, 1.2f);
            if (dashboardWashVehicle != null) DashboardWashCamera(ref eye, ref focus);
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
            view.nearClipPlane = .09f;
            view.farClipPlane = 7000f;
            view.fieldOfView = 48f;
            UpdateShadowDistance(68f);
            return true;
        }
    }
}
