using System;
using UnityEngine;
using UnityEngine.Scripting;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        [Serializable]
        sealed class DashboardMirrorShot
        {
            public bool enabled;
            public int mirror = -1;
            public float x, y, width, height;
        }

        DashboardMirrorShot dashboardMirrorShot;

        [Preserve]
        public void SetDashboardMirror(string json)
        {
            if (string.IsNullOrEmpty(json) || json.Length > 256) return;
            DashboardMirrorShot shot;
            try { shot = JsonUtility.FromJson<DashboardMirrorShot>(json); }
            catch (ArgumentException) { return; }
            if (shot == null) return;
            if (!shot.enabled)
            {
                dashboardMirrorShot = null;
                return;
            }
            if (Site == null || !track.DashboardSurvey || Site.Mode != "normal" ||
                shot.mirror < 0 || shot.mirror >= Site.MirrorCount ||
                !(shot.x > 0f && shot.x < 1f && shot.y > 0f && shot.y < 1f) ||
                !(shot.width >= .2f && shot.width <= 1f && shot.height >= .2f && shot.height <= 1f)) return;

            dashboardPose = null;
            dashboardTracking = false;
            ReleaseDashboardWash();
            dashboardMirrorShot = shot;
        }

        bool DashboardMirrorFrame()
        {
            if (Site == null) return false;
            var shot = dashboardMirrorShot;
            if (shot == null || !track.DashboardSurvey || Site.Mode != "normal" || currentShot != 0 || DrivingD ||
                shot.mirror >= Site.MirrorCount)
            {
                Site.DashboardFocusMirror = -1;
                return false;
            }

            // Frame the surveyed mirror in the visible part of the canvas while leaving
            // the order drawer open. The glass centre stays under the dashboard marker.
            Site.DashboardFocusMirror = shot.mirror;
            var focus = Site.DashboardMirrorSurface(shot.mirror, 0f, 0f);
            var normal = Site.DashboardMirrorNormal(shot.mirror);
            var outward = Vector3.ProjectOnPlane(normal, Vector3.up);
            if (outward.sqrMagnitude < .001f) outward = Site.MirrorCentre(shot.mirror).normalized;
            if (outward.sqrMagnitude < .001f) outward = Vector3.back;
            outward.Normalize();
            var direction = (normal + Vector3.up * .65f + outward * .28f +
                Vector3.Cross(Vector3.up, outward) * .38f).normalized;
            var rotation = Quaternion.LookRotation(-direction);
            const float fov = 43f;
            float aspect = Mathf.Max(.1f, view.aspect);
            float tangent = Mathf.Tan(fov * .5f * Mathf.Deg2Rad);
            float distance = Mathf.Max(10f, 4f / (tangent * Mathf.Min(aspect * shot.width, shot.height)));
            float halfHeight = distance * tangent;
            var centreShift = rotation * new Vector3((2f * shot.x - 1f) * halfHeight * aspect,
                (1f - 2f * shot.y) * halfHeight, 0f);
            view.transform.SetPositionAndRotation(focus + direction * distance - centreShift, rotation);
            view.fieldOfView = fov;
            view.nearClipPlane = .09f;
            view.farClipPlane = 7000f;
            UpdateShadowDistance(54f);
            return true;
        }
    }
}
