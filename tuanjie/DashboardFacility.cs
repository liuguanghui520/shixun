using System;
using UnityEngine;
using UnityEngine.Scripting;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        [Serializable]
        sealed class DashboardFacilityShot
        {
            public bool enabled;
            public string id;
            public DashboardViewport frame;
            internal Bounds bounds;
        }

        DashboardFacilityShot dashboardFacilityShot;

#if UNITY_WEBGL && !UNITY_EDITOR
        [System.Runtime.InteropServices.DllImport("__Internal")]
        static extern void CarTwinDashboardFacilityPicked(string id);
#endif

        [Preserve]
        public void SetDashboardFacility(string json)
        {
            if (string.IsNullOrEmpty(json) || json.Length > 256) return;
            DashboardFacilityShot shot;
            try { shot = JsonUtility.FromJson<DashboardFacilityShot>(json); }
            catch (ArgumentException) { return; }
            if (shot == null) return;
            if (!shot.enabled)
            {
                dashboardFacilityShot = null;
                return;
            }
            if (!DashboardObjectInput || Site.Mode != "normal" || shot.frame == null || !shot.frame.Valid ||
                !Site.TryDashboardFacilityBounds(shot.id, out shot.bounds)) return;
            dashboardFacilityShot = shot;
        }

        static float ProjectedExtent(Vector3 extent, Vector3 axis) =>
            extent.x * Mathf.Abs(axis.x) + extent.y * Mathf.Abs(axis.y) + extent.z * Mathf.Abs(axis.z);

        bool DashboardFacilityFrame()
        {
            if (Site == null) return false;
            var shot = DashboardObjectInput && Site.Mode == "normal" ? dashboardFacilityShot : null;
            Site.DashboardFacilityId = shot?.id;
            if (shot == null) return false;

            var extent = shot.bounds.extents;
            var rotation = Quaternion.LookRotation(shot.id == "T01"
                ? new Vector3(-.46f,-.31f,.83f) : new Vector3(-.37f,-.68f,.63f));
            var right = rotation * Vector3.right;
            var up = rotation * Vector3.up;
            var forward = rotation * Vector3.forward;
            const float fov = 43f;
            float tanY = Mathf.Tan(fov * .5f * Mathf.Deg2Rad);
            float tanX = tanY * Mathf.Max(.1f, view.aspect);
            var frame = shot.frame;
            float shiftX = 2f * frame.x - 1f, shiftY = 1f - 2f * frame.y;
            float depth = ProjectedExtent(extent, forward);
            // Include the nearest corners and the perspective shift from the side panel.
            float width = (ProjectedExtent(extent, right) + Mathf.Abs(shiftX) * tanX * depth) / (tanX * frame.width);
            float height = (ProjectedExtent(extent, up) + Mathf.Abs(shiftY) * tanY * depth) / (tanY * frame.height);
            float distance = Mathf.Max(9f, depth + 1.16f * Mathf.Max(width, height));
            var shift = right * (distance * tanX * shiftX) + up * (distance * tanY * shiftY);
            view.transform.SetPositionAndRotation(shot.bounds.center - forward * distance - shift, rotation);
            view.fieldOfView = fov;
            view.nearClipPlane = Mathf.Clamp((distance - depth) * .04f, .09f, 4f);
            view.farClipPlane = distance + 7000f;
            UpdateShadowDistance(Mathf.Clamp(distance * .8f, 48f, 140f));
            return true;
        }
    }

    internal sealed partial class SolarPark
    {
        internal string DashboardFacilityId;

        internal string PickDashboardFacility(Ray ray, ref float limit) => works.PickDashboardFacility(ray, ref limit);

        internal bool TryDashboardFacilityBounds(string id, out Bounds bounds) => works.TryDashboardFacilityBounds(id, out bounds);
    }

    internal sealed partial class ElectricalWorks
    {
        internal bool TryDashboardFacilityBounds(string id, out Bounds bounds)
        {
            if (!string.IsNullOrEmpty(id))
                foreach (var batch in batches)
                    if (batch.TryDashboardFacilityBounds(id, out bounds)) return true;
            bounds = default;
            return false;
        }

        internal string PickDashboardFacility(Ray ray, ref float limit)
        {
            string picked = null;
            foreach (var batch in batches)
            {
                var hit = batch.PickDashboardFacility(ray, ref limit);
                if (hit != null) picked = hit;
            }
            return picked;
        }

        internal sealed partial class Batch
        {
            Vector3[] dashboardVertices;
            int[] dashboardTriangles;

            internal bool TryDashboardFacilityBounds(string id, out Bounds bounds)
            {
                for (int i = 0; i < plan.points.Length; ++i)
                {
                    if (plan.points[i].dashboardId != id) continue;
                    bounds = worldBounds[i];
                    return true;
                }
                bounds = default;
                return false;
            }

            internal string PickDashboardFacility(Ray ray, ref float limit)
            {
                string picked = null;
                for (int i = 0; i < plan.points.Length; ++i)
                {
                    var anchor = plan.points[i];
                    if (anchor.dashboardId == null || !worldBounds[i].IntersectRay(ray, out float entry) || entry > limit) continue;
                    if (dashboardVertices == null)
                    {
                        var mesh = models[2];
                        dashboardVertices = mesh.vertices;
                        dashboardTriangles = mesh.triangles;
                        mesh.UploadMeshData(true);
                    }
                    var local = new Ray(ray.origin - new Vector3(anchor.x, 0, anchor.z), ray.direction);
                    // Bounds reject whole devices. Triangles separate the yard from the equipment inside it.
                    for (int j = 0; j < dashboardTriangles.Length; j += 3)
                    {
                        var a = dashboardVertices[dashboardTriangles[j]];
                        var b = dashboardVertices[dashboardTriangles[j + 1]];
                        var c = dashboardVertices[dashboardTriangles[j + 2]];
                        if (!FacilityTriangleHit(local, a, b, c, out float distance) || distance >= limit) continue;
                        limit = distance;
                        picked = anchor.dashboardId;
                    }
                }
                return picked;
            }

            static bool FacilityTriangleHit(Ray ray, Vector3 a, Vector3 b, Vector3 c, out float distance)
            {
                distance = 0f;
                var ab = b - a;
                var ac = c - a;
                var cross = Vector3.Cross(ray.direction, ac);
                float determinant = Vector3.Dot(ab, cross);
                if (Mathf.Abs(determinant) < .000001f) return false;
                var fromA = ray.origin - a;
                float u = Vector3.Dot(fromA, cross) / determinant;
                if (u < 0f || u > 1f) return false;
                var side = Vector3.Cross(fromA, ab);
                float v = Vector3.Dot(ray.direction, side) / determinant;
                if (v < 0f || u + v > 1f) return false;
                distance = Vector3.Dot(ac, side) / determinant;
                return distance >= 0f;
            }
        }
    }
}
