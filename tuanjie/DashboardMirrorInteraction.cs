using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Scripting;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        [Serializable]
        sealed class DashboardClick
        {
            public float x, y;
        }

        [Serializable]
        sealed class DashboardMirrorMarkers
        {
            public SolarPark.DashboardMirrorMarker[] items;
        }

        bool DashboardObjectInput => Site != null && track.DashboardSurvey && currentShot == 0 && !DrivingD;

#if UNITY_WEBGL && !UNITY_EDITOR
        [System.Runtime.InteropServices.DllImport("__Internal")]
        static extern void CarTwinDashboardMirrorPicked(int mirror);
#endif

        [Preserve]
        public void PickDashboardMirror(string json) => HandleDashboardPick(json, false);

        [Preserve]
        public void PickDashboardObject(string json) => HandleDashboardPick(json, true);

        void HandleDashboardPick(string json, bool includeFacilities)
        {
            if (!DashboardObjectInput || string.IsNullOrEmpty(json) || json.Length > 128) return;
            DashboardClick click;
            try { click = JsonUtility.FromJson<DashboardClick>(json); }
            catch (ArgumentException) { return; }
            if (click == null || !(click.x >= 0 && click.x <= 1 && click.y >= 0 && click.y <= 1)) return;

            var point = new Vector2(click.x, 1f - click.y);
            int mirror = Site.PickDashboardMirrorMarker(point);
            string facility = null;
            if (mirror < 0)
            {
                Ray ray = view.ViewportPointToRay(point);
                float limit = view.farClipPlane / Vector3.Dot(ray.direction, view.transform.forward);
                if (includeFacilities) facility = Site.PickDashboardFacility(ray, ref limit);
                mirror = Site.PickDashboardMirror(ray, limit);
            }
#if UNITY_WEBGL && !UNITY_EDITOR
            if (mirror >= 0) CarTwinDashboardMirrorPicked(mirror);
            else if (facility != null) CarTwinDashboardFacilityPicked(facility);
#endif
        }

        [Preserve]
        public void SetDashboardMirrorMarkers(string json)
        {
            if (Site == null || !track.DashboardSurvey || string.IsNullOrEmpty(json) ||
                json.Length > Site.MirrorCount * 42 + 32) return;
            DashboardMirrorMarkers request;
            try { request = JsonUtility.FromJson<DashboardMirrorMarkers>(json); }
            catch (ArgumentException) { return; }
            if (request?.items != null && request.items.Length <= Site.MirrorCount)
                Site.ReplaceDashboardMirrorMarkers(request.items);
        }
    }

    internal sealed partial class SolarPark
    {
        [Serializable]
        internal sealed class DashboardMirrorMarker
        {
            public int mirror = -1;
            public int rgb;
        }

        const float DashboardMarkerRadius = .012f;
        static readonly int DashboardMarkerSize = Shader.PropertyToID("_DashboardMarkerSize");
        static readonly Vector2[] DashboardMarkerCorners = {
            new Vector2(-1,-1), new Vector2(1,-1), new Vector2(-1,1), new Vector2(1,1)
        };
        readonly List<int> dashboardMarkedMirrors = new List<int>();
        Mesh dashboardMarkerMesh;
        Material dashboardMarkerMaterial;

        Vector3 DashboardMarkerPosition(int mirror) => centres[mirror] + Vector3.up * 5.9f;

        internal int PickDashboardMirrorMarker(Vector2 point)
        {
            int picked = -1;
            float closest = DashboardMarkerRadius, depth = float.PositiveInfinity;
            foreach (int id in dashboardMarkedMirrors)
            {
                var pin = view.WorldToViewportPoint(DashboardMarkerPosition(id));
                if (pin.z < view.nearClipPlane || pin.z > view.farClipPlane) continue;
                float distance = Mathf.Abs(pin.x - point.x) * view.aspect + Mathf.Abs(pin.y - point.y);
                if (distance > closest || (distance == closest && pin.z >= depth)) continue;
                closest = distance;
                depth = pin.z;
                picked = id;
            }
            return picked;
        }

        internal int PickDashboardMirror(Ray ray, float limit)
        {
            if (!ready) return -1;
            // Intersect the oriented dish bounds in nearby render tiles only on a click.
            int picked = -1;
            var dish = meshes[2,1].bounds;
            foreach (var tile in tiles)
            {
                if (!tile.bounds.IntersectRay(ray, out float entry) || entry > limit) continue;
                foreach (int id in tile.ids)
                {
                    var pose = poses[id];
                    var inverseRotation = pose.transpose;
                    var local = new Ray(inverseRotation.MultiplyVector(ray.origin - (Vector3)pose.GetColumn(3)),
                        inverseRotation.MultiplyVector(ray.direction));
                    if (!dish.IntersectRay(local, out float distance) || distance >= limit) continue;
                    limit = distance;
                    picked = id;
                }
            }
            return picked;
        }

        internal void ReplaceDashboardMirrorMarkers(DashboardMirrorMarker[] items)
        {
            if (dashboardMarkerMesh) UnityEngine.Object.Destroy(dashboardMarkerMesh);
            dashboardMarkerMesh = null;
            dashboardMarkedMirrors.Clear();
            if (items.Length == 0) return;
            if (!dashboardMarkerMaterial)
            {
                var shader = Resources.Load<Shader>("DashboardMirrorMarker");
                if (!shader || !shader.isSupported) return;
                dashboardMarkerMaterial = new Material(shader);
                dashboardMarkerMaterial.SetFloat(DashboardMarkerSize, DashboardMarkerRadius * 2f);
            }

            var vertices = new List<Vector3>(items.Length * 4);
            var corners = new List<Vector2>(items.Length * 4);
            var colors = new List<Color32>(items.Length * 4);
            var indices = new List<int>(items.Length * 6);
            foreach (var item in items)
            {
                if (item == null || item.mirror < 0 || item.mirror >= MirrorCount || item.rgb < 0 || item.rgb > 0xffffff) continue;
                dashboardMarkedMirrors.Add(item.mirror);
                int first = vertices.Count;
                var position = DashboardMarkerPosition(item.mirror);
                var color = new Color32((byte)(item.rgb >> 16), (byte)(item.rgb >> 8), (byte)item.rgb, 255);
                foreach (var corner in DashboardMarkerCorners)
                {
                    vertices.Add(position);
                    corners.Add(corner);
                    colors.Add(color);
                }
                indices.Add(first); indices.Add(first + 1); indices.Add(first + 2);
                indices.Add(first + 1); indices.Add(first + 3); indices.Add(first + 2);
            }
            if (vertices.Count == 0) return;

            // Expand the quads in clip space to keep a stable marker size as the camera zooms.
            dashboardMarkerMesh = new Mesh { name = "Dashboard mirror markers", indexFormat = IndexFormat.UInt32 };
            dashboardMarkerMesh.SetVertices(vertices);
            dashboardMarkerMesh.SetUVs(0, corners);
            dashboardMarkerMesh.SetColors(colors);
            dashboardMarkerMesh.SetTriangles(indices, 0);
            var bounds = dashboardMarkerMesh.bounds;
            bounds.Expand(80f);
            dashboardMarkerMesh.bounds = bounds;
            dashboardMarkerMesh.UploadMeshData(true);
        }

        internal void DrawDashboardMirrorMarkers()
        {
            if (dashboardMarkerMesh)
                Graphics.DrawMesh(dashboardMarkerMesh, Matrix4x4.identity, dashboardMarkerMaterial,
                    0, view, 0, null, ShadowCastingMode.Off, false, null, LightProbeUsage.Off);
        }

        void DisposeDashboardMirrorMarkers()
        {
            if (dashboardMarkerMesh) UnityEngine.Object.Destroy(dashboardMarkerMesh);
            if (dashboardMarkerMaterial) UnityEngine.Object.Destroy(dashboardMarkerMaterial);
        }
    }
}
