using System;
using UnityEngine;
using UnityEngine.Scripting;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        [Serializable]
        sealed class DashboardFleetRequest
        {
            public bool enabled;
            public bool showMarkers;
            public DashboardViewport frame;
        }

        DashboardViewport dashboardFleetViewport;
        bool dashboardFleetMarkers;
        float dashboardFleetAspect;
        float fleetX, fleetY, fleetWidth, fleetHeight;

#if UNITY_WEBGL && !UNITY_EDITOR
        [System.Runtime.InteropServices.DllImport("__Internal")]
        static extern void CarTwinDashboardFleetProjection(float originX, float originY, float east, float north);
#endif

        [Preserve]
        public void SetDashboardFleet(string json)
        {
            if (string.IsNullOrEmpty(json) || json.Length > 256) return;
            DashboardFleetRequest request;
            try { request = JsonUtility.FromJson<DashboardFleetRequest>(json); }
            catch (ArgumentException) { return; }
            if (request == null) return;
            if (!request.enabled)
            {
                ReleaseDashboardFleet();
                return;
            }
            if (Site == null || !track.DashboardSurvey || Site.Mode != "normal" ||
                request.frame == null || !request.frame.Valid) return;
            dashboardFleetViewport = request.frame;
            dashboardFleetMarkers = request.showMarkers;
            dashboardFleetAspect = 0f;
        }

        void ReleaseDashboardFleet()
        {
            if (dashboardFleetViewport == null) return;
            dashboardFleetViewport = null;
            dashboardFleetMarkers = false;
            if (Site != null) Site.DashboardFleetView = false;
            if (vehicleRoot) vehicleRoot.gameObject.SetActive(true);
        }

        bool DrawDashboardFleetView()
        {
            var frame = dashboardFleetViewport;
            if (frame == null) return false;
            if (Site == null || !track.DashboardSurvey || Site.Mode != "normal" || currentShot != 0 || DrivingD)
            {
                ReleaseDashboardFleet();
                return false;
            }
            Site.DashboardFleetView = true;
            if (vehicleRoot.gameObject.activeSelf) vehicleRoot.gameObject.SetActive(false);

            // At overview scale, a north-up projection on the survey plane aligns
            // all 64 clickable screen labels without loading 64 heavy vehicles.
            const float fov = 42f, extent = 1060f;
            float aspect = Mathf.Max(.1f, view.aspect);
            float halfHeight = extent / Mathf.Min(aspect * frame.width, frame.height);
            float halfWidth = halfHeight * aspect;
            float altitude = halfHeight / Mathf.Tan(fov * .5f * Mathf.Deg2Rad);
            var eye = new Vector3((1f - 2f * frame.x) * halfWidth, altitude, (2f * frame.y - 1f) * halfHeight);
            view.transform.SetPositionAndRotation(eye, Quaternion.LookRotation(Vector3.down, Vector3.forward));
            view.fieldOfView = fov;
            view.nearClipPlane = 2f;
            view.farClipPlane = altitude + 5000f;
            UpdateShadowDistance(42f);

            if (aspect != dashboardFleetAspect || fleetX != frame.x || fleetY != frame.y ||
                fleetWidth != frame.width || fleetHeight != frame.height)
            {
                dashboardFleetAspect = aspect;
                fleetX = frame.x; fleetY = frame.y; fleetWidth = frame.width; fleetHeight = frame.height;
#if UNITY_WEBGL && !UNITY_EDITOR
                var origin = view.WorldToViewportPoint(Vector3.zero);
                var east = view.WorldToViewportPoint(Vector3.right * 100f);
                var north = view.WorldToViewportPoint(Vector3.forward * 100f);
                CarTwinDashboardFleetProjection(origin.x, 1f - origin.y,
                    (east.x - origin.x) * .01f, (north.y - origin.y) * .01f);
#endif
            }
            return true;
        }
    }
}
