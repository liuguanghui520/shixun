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
            public float x;
            public float z;
            public float yaw;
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
            if (string.IsNullOrEmpty(json) || json.Length > 200) return;
            DashboardPose pose;
            try { pose = JsonUtility.FromJson<DashboardPose>(json); }
            catch (ArgumentException) { return; }
            if (pose == null) return;
            if (!pose.enabled)
            {
                dashboardPose = null;
                dashboardTracking = false;
                return;
            }
            if (!(Mathf.Abs(pose.x) <= 4000f && Mathf.Abs(pose.z) <= 4000f) || !Finite(pose.yaw)) return;
            pose.yaw %= 360f;
            dashboardPose = pose;
        }

        bool DashboardFollowing => dashboardPose != null && Site != null &&
            Site.Mode == "normal" && state.vehicleId == "CAR_002" && currentShot == 0 && !DrivingD;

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
            view.transform.SetPositionAndRotation(eye, Quaternion.LookRotation(focus - eye));
            view.nearClipPlane = .09f;
            view.farClipPlane = 7000f;
            view.fieldOfView = 48f;
            UpdateShadowDistance(68f);
            return true;
        }
    }
}
