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
        sealed class DashboardRoutePoint
        {
            public float x, y;
        }

        [Serializable]
        sealed class DashboardRouteFrame
        {
            public float x = .5f, y = .5f, width = 1f, height = 1f;

            internal bool Valid => x > 0f && x < 1f && y > 0f && y < 1f &&
                width >= .2f && width <= 1f && height >= .2f && height <= 1f;
        }

        [Serializable]
        sealed class DashboardRouteRequest
        {
            public bool enabled;
            public string vehicleId;
            public DashboardRouteFrame frame;
            public DashboardRoutePoint[] points;
        }

        string dashboardRouteVehicle;
        DashboardRouteFrame dashboardRouteFrame = new DashboardRouteFrame();
        Mesh dashboardRouteMesh, dashboardRouteMarker;
        Material dashboardRouteMaterial;
        MaterialPropertyBlock dashboardRouteInk;
        Bounds dashboardRouteBounds;
        Vector3 dashboardRouteEnd;

        static readonly int RouteWidth = Shader.PropertyToID("_RouteWidth");
        static readonly int RouteProgress = Shader.PropertyToID("_RouteProgress");
        static readonly int RouteMarker = Shader.PropertyToID("_RouteMarker");
        static readonly int RouteTint = Shader.PropertyToID("_RouteTint");

        [Preserve]
        public void SetDashboardRoute(string json)
        {
            if (string.IsNullOrEmpty(json) || json.Length > 800000) return;
            DashboardRouteRequest route;
            try { route = JsonUtility.FromJson<DashboardRouteRequest>(json); }
            catch (ArgumentException) { return; }
            if (route == null) return;
            if (!route.enabled)
            {
                dashboardRouteVehicle = null;
                ReplaceDashboardRoute(null);
                return;
            }
            if (Site == null || !track.DashboardSurvey || Site.Mode != "normal" || route.vehicleId != state.vehicleId) return;
            if (route.vehicleId != dashboardRouteVehicle) ReplaceDashboardRoute(null);
            dashboardRouteVehicle = route.vehicleId;
            if (route.frame != null && route.frame.Valid) dashboardRouteFrame = route.frame;
            if (route.points != null) ReplaceDashboardRoute(route.points);
        }

        void ReplaceDashboardRoute(DashboardRoutePoint[] points)
        {
            if (dashboardRouteMesh) Destroy(dashboardRouteMesh);
            dashboardRouteMesh = null;
            if (points == null || points.Length < 2 || points.Length > 10000) return;

            // Preserve the survey polyline. Consecutive duplicate vertices do not
            // contribute length or a visible corner in the ground ribbon.
            var path = new List<Vector3>(points.Length);
            foreach (var point in points)
            {
                if (point == null || !(Mathf.Abs(point.x) <= 4000f && Mathf.Abs(point.y) <= 4000f)) return;
                var p = new Vector3(point.x, .09f, point.y);
                if (path.Count == 0 || (path[path.Count - 1] - p).sqrMagnitude > .00000001f) path.Add(p);
            }
            if (path.Count < 2) return;

            var vertices = new Vector3[path.Count * 2];
            var uv = new Vector2[vertices.Length];
            var lateral = new Vector2[vertices.Length];
            var triangles = new int[(path.Count - 1) * 6];
            float length = 0f;
            dashboardRouteBounds = new Bounds(path[0], Vector3.zero);
            dashboardRouteEnd = path[path.Count - 1];
            for (int i = 0; i < path.Count; i++)
            {
                var p = path[i];
                dashboardRouteBounds.Encapsulate(p);
                var before = i > 0 ? p - path[i - 1] : path[1] - p;
                var after = i + 1 < path.Count ? path[i + 1] - p : before;
                if (i > 0) length += before.magnitude;
                var tangent = before.normalized + after.normalized;
                var side = Vector3.Cross(Vector3.up, tangent.sqrMagnitude > .0001f ? tangent.normalized : after.normalized);
                int j = 2 * i;
                vertices[j] = vertices[j + 1] = p;
                uv[j] = new Vector2(length, 0f);
                uv[j + 1] = new Vector2(length, 1f);
                lateral[j] = new Vector2(-side.x, -side.z);
                lateral[j + 1] = -lateral[j];
                if (i + 1 == path.Count) break;
                int k = i * 6;
                triangles[k] = j;
                triangles[k + 1] = j + 2;
                triangles[k + 2] = j + 1;
                triangles[k + 3] = j + 1;
                triangles[k + 4] = j + 2;
                triangles[k + 5] = j + 3;
            }
            dashboardRouteMesh = new Mesh {
                name = "Dashboard route",
                vertices = vertices, uv = uv, uv2 = lateral, triangles = triangles
            };
            var drawBounds = dashboardRouteBounds;
            drawBounds.Expand(96f);
            dashboardRouteMesh.bounds = drawBounds;
            dashboardRouteMesh.UploadMeshData(true);
        }

        bool DrawDashboardRouteView()
        {
            if (dashboardRouteVehicle == null || dashboardRouteVehicle != state.vehicleId ||
                !DashboardFollowing || !dashboardTracking) return false;

            Vector3 car = vehicleRoot.position;
            var bounds = dashboardRouteMesh ? dashboardRouteBounds : new Bounds(car, Vector3.zero);
            bounds.Encapsulate(car);
            Vector3 focus = bounds.center;
            Vector3 direction = new Vector3(0f, .95f, -.31f).normalized;
            Quaternion rotation = Quaternion.LookRotation(-direction);
            const float fov = 46f;
            float aspect = Mathf.Max(.1f, view.aspect);
            var frame = dashboardRouteFrame;
            float tangent = Mathf.Tan(fov * .5f * Mathf.Deg2Rad);
            float distance = Mathf.Max(16f, 1.25f * Mathf.Max(
                (bounds.extents.x + 5f) / (aspect * frame.width),
                (bounds.extents.z + 5f) / frame.height) / tangent + .35f * bounds.extents.z);
            float halfHeight = distance * tangent;
            var shift = rotation * new Vector3((2f * frame.x - 1f) * halfHeight * aspect,
                (1f - 2f * frame.y) * halfHeight, 0f);
            view.transform.SetPositionAndRotation(focus + direction * distance - shift, rotation);
            view.fieldOfView = fov;
            view.nearClipPlane = Mathf.Clamp(distance * .002f, .08f, 6f);
            view.farClipPlane = distance + 7000f;
            UpdateShadowDistance(Mathf.Clamp(distance * .6f, 36f, 96f));

            if (!dashboardRouteMaterial)
            {
                var shader = Resources.Load<Shader>("DashboardRoute");
                if (shader == null) return true;
                dashboardRouteMaterial = new Material(shader);
                dashboardRouteInk = new MaterialPropertyBlock();
                dashboardRouteMarker = new Mesh {
                    name = "Dashboard route marker",
                    vertices = new[] {new Vector3(-1,0,-1), new Vector3(1,0,-1), new Vector3(-1,0,1), new Vector3(1,0,1)},
                    uv = new[] {Vector2.zero,Vector2.right,Vector2.up,Vector2.one},
                    triangles = new[] {0,2,1,1,2,3}
                };
                dashboardRouteMarker.UploadMeshData(true);
            }
            float width = Mathf.Clamp(distance * .004f, .26f, 38f);
            if (dashboardRouteMesh && dashboardPose.showRoute)
            {
                dashboardRouteInk.SetFloat(RouteMarker, 0f);
                dashboardRouteInk.SetFloat(RouteWidth, width);
                dashboardRouteInk.SetFloat(RouteProgress, Mathf.Max(0f, dashboardPose.routeProgress));
                DrawRouteMesh(dashboardRouteMesh, Matrix4x4.identity);
                DrawRouteMarker(dashboardRouteEnd + Vector3.up * .05f, width * 1.75f, new Color(1f,.67f,.17f));
            }
            DrawRouteMarker(car + Vector3.up * .16f, Mathf.Max(1.2f, width * 2.4f), new Color(1f,1f,1f));
            return true;
        }

        void DrawRouteMarker(Vector3 position, float radius, Color tint)
        {
            dashboardRouteInk.SetFloat(RouteMarker, 1f);
            dashboardRouteInk.SetColor(RouteTint, tint);
            DrawRouteMesh(dashboardRouteMarker, Matrix4x4.TRS(position, Quaternion.identity, new Vector3(radius,1,radius)));
        }

        void DrawRouteMesh(Mesh mesh, Matrix4x4 transform)
        {
            Graphics.DrawMesh(mesh, transform, dashboardRouteMaterial, 0, view, 0, dashboardRouteInk,
                ShadowCastingMode.Off, false, null, LightProbeUsage.Off);
        }

        void DisposeDashboardRoute()
        {
            ReplaceDashboardRoute(null);
            if (dashboardRouteMarker) Destroy(dashboardRouteMarker);
            if (dashboardRouteMaterial) Destroy(dashboardRouteMaterial);
        }
    }
}
