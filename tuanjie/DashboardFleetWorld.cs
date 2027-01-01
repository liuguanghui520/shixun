using System;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Scripting;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        const int DashboardFleetSize = 64;

        [Serializable]
        sealed class DashboardFleetPose
        {
            public int unit, model;
            public float x, z, yaw;
        }

        [Serializable]
        sealed class DashboardFleetSnapshot
        {
            public DashboardFleetPose[] poses;
        }

        struct FleetVehicle
        {
            public int model;
            public Vector3 position, target;
            public float yaw, targetYaw;
        }

        readonly FleetVehicle[] worldFleetVehicles = new FleetVehicle[DashboardFleetSize];
        bool worldFleetReceived;
        readonly Matrix4x4[][] fleetBodies = CreateFleetBatches();
        readonly Matrix4x4[][] fleetMarkers = CreateFleetBatches();
        readonly int[] fleetBodyCounts = new int[3], fleetMarkerCounts = new int[3];
        readonly Mesh[] fleetBodyMeshes = new Mesh[3];
        Mesh fleetMarkerMesh;
        Material fleetBodyMaterial, fleetMarkerMaterial;
        MaterialPropertyBlock fleetMarkerInk;
        static readonly int FleetTint = Shader.PropertyToID("_FleetTint");
        static readonly int FleetDepth = Shader.PropertyToID("_FleetDepth");
        static readonly int FleetWriteDepth = Shader.PropertyToID("_FleetWriteDepth");
        static readonly Color[] FleetTints = {
            new Color(.36f,.78f,1f), new Color(1f,.74f,.30f), new Color(.37f,.97f,.72f)
        };

        static Matrix4x4[][] CreateFleetBatches() => new[] {
            new Matrix4x4[DashboardFleetSize], new Matrix4x4[DashboardFleetSize], new Matrix4x4[DashboardFleetSize]
        };

        [Preserve]
        public void SetDashboardFleetSnapshot(string json)
        {
            if (Site == null || !track.DashboardSurvey || string.IsNullOrEmpty(json) || json.Length > 8000) return;
            DashboardFleetSnapshot snapshot;
            try { snapshot = JsonUtility.FromJson<DashboardFleetSnapshot>(json); }
            catch (ArgumentException) { return; }
            if (snapshot?.poses == null || snapshot.poses.Length > DashboardFleetSize) return;

            ulong present = 0;
            foreach (var pose in snapshot.poses)
            {
                if (pose == null || pose.unit < 1 || pose.unit > DashboardFleetSize || pose.model < 1 || pose.model > 3 ||
                    !(Mathf.Abs(pose.x) <= 6000 && Mathf.Abs(pose.z) <= 6000 && Mathf.Abs(pose.yaw) <= 360)) continue;
                int i = pose.unit - 1;
                ref var car = ref worldFleetVehicles[i];
                var target = new Vector3(pose.x, 0, pose.z);
                if (car.model != pose.model || (target - car.position).sqrMagnitude > 625f)
                {
                    car.position = target;
                    car.yaw = pose.yaw;
                }
                car.model = pose.model;
                car.target = target;
                car.targetYaw = pose.yaw;
                present |= 1UL << i;
            }
            for (int i = 0; i < DashboardFleetSize; ++i)
                if ((present & (1UL << i)) == 0) worldFleetVehicles[i].model = 0;
            worldFleetReceived = present != 0;
        }

        void BuildDashboardFleetGeometry()
        {
            var template = Resources.Load<Material>("DashboardFleetWorld");
            if (!template || !template.shader.isSupported) return;
            fleetBodyMaterial = new Material(template);
            fleetMarkerMaterial = new Material(template);
            fleetMarkerMaterial.EnableKeyword("FLEET_MARKER");
            fleetMarkerMaterial.renderQueue = (int)RenderQueue.Overlay;
            fleetMarkerMaterial.SetInt(FleetDepth, (int)CompareFunction.Always);
            fleetMarkerMaterial.SetInt(FleetWriteDepth, 0);
            fleetMarkerInk = new MaterialPropertyBlock();
            for (int i = 0; i < fleetBodyMeshes.Length; ++i)
            {
                var asset = Resources.Load<TextAsset>("DashboardFleet/" + (i + 1));
                var pack = new ElectricalWorks.Batch.Packed(asset, 0x33415650u);
                fleetBodyMeshes[i] = pack.Read("Dashboard vehicle " + (i + 1));
                pack.End(asset.name);
                Resources.UnloadAsset(asset);
            }
            fleetMarkerMesh = new Mesh {
                name = "Dashboard vehicle markers",
                vertices = new[] { Vector3.zero, Vector3.zero, Vector3.zero, Vector3.zero },
                uv = new[] { Vector2.zero, Vector2.right, Vector2.up, Vector2.one },
                triangles = new[] { 0, 1, 2, 1, 3, 2 },
                bounds = new Bounds(Vector3.zero, Vector3.one * 80f)
            };
            fleetMarkerMesh.UploadMeshData(true);
        }

        void DrawDashboardWorldFleet(float dt)
        {
            if (!DashboardObjectInput) return;
            bool world = worldFleetReceived && Site.Mode != "work" && !InRepair && !FlowFActive;
            if (world && !fleetBodyMaterial) BuildDashboardFleetGeometry();
            world &= fleetBodyMaterial != null;
            int featured = world && DashboardFollowing && dashboardTracking ? dashboardPose.unit : 0;
            bool showRig = dashboardFleetViewport == null && (!world || DashboardFollowing && dashboardTracking);
            if (vehicleRoot.gameObject.activeSelf != showRig) vehicleRoot.gameObject.SetActive(showRig);
            if (!world) return;

            Array.Clear(fleetBodyCounts, 0, fleetBodyCounts.Length);
            Array.Clear(fleetMarkerCounts, 0, fleetMarkerCounts.Length);
            float blend = 1f - Mathf.Exp(-20f * dt);
            bool showMarkers = dashboardFleetViewport == null || dashboardFleetMarkers;
            for (int i = 0; i < DashboardFleetSize; ++i)
            {
                ref var car = ref worldFleetVehicles[i];
                if (car.model == 0) continue;
                car.position = Vector3.Lerp(car.position, car.target, blend);
                car.yaw = Mathf.LerpAngle(car.yaw, car.targetYaw, blend);
                if (i + 1 == featured) continue;

                var position = car.position;
                position.y = Site.DashboardVehicleGround(position.x, position.z);
                var screen = view.WorldToViewportPoint(position + Vector3.up);
                if (screen.z <= view.nearClipPlane || screen.z >= view.farClipPlane ||
                    screen.x < -.08f || screen.x > 1.08f || screen.y < -.08f || screen.y > 1.08f) continue;
                int model = car.model - 1;
                var rotation = Quaternion.Euler(0, car.yaw, 0);
                if (screen.z <= (car.model == 3 ? 60f : 145f))
                {
                    position.y += .035f - fleetBodyMeshes[model].bounds.min.y;
                    fleetBodies[model][fleetBodyCounts[model]++] = Matrix4x4.TRS(position, rotation, Vector3.one);
                }
                else if (showMarkers)
                {
                    position.y += 2f;
                    fleetMarkers[model][fleetMarkerCounts[model]++] = Matrix4x4.TRS(position, rotation, Vector3.one);
                }
            }
            for (int model = 0; model < 3; ++model)
            {
                DrawFleetBatch(fleetBodyMeshes[model], fleetBodyMaterial, fleetBodies[model], fleetBodyCounts[model], null);
                fleetMarkerInk.SetColor(FleetTint, FleetTints[model]);
                DrawFleetBatch(fleetMarkerMesh, fleetMarkerMaterial, fleetMarkers[model], fleetMarkerCounts[model], fleetMarkerInk);
            }
        }

        void DrawFleetBatch(Mesh mesh, Material material, Matrix4x4[] matrices, int count, MaterialPropertyBlock ink)
        {
            if (count == 0) return;
            if (SystemInfo.supportsInstancing)
                Graphics.DrawMeshInstanced(mesh, 0, material, matrices, count, ink, ShadowCastingMode.Off, false, 0, view, LightProbeUsage.Off);
            else
                for (int i = 0; i < count; ++i)
                    Graphics.DrawMesh(mesh, matrices[i], material, 0, view, 0, ink, ShadowCastingMode.Off, false, null, LightProbeUsage.Off);
        }

        void DisposeDashboardWorldFleet()
        {
            foreach (var mesh in fleetBodyMeshes) if (mesh) Destroy(mesh);
            if (fleetMarkerMesh) Destroy(fleetMarkerMesh);
            if (fleetBodyMaterial) Destroy(fleetBodyMaterial);
            if (fleetMarkerMaterial) Destroy(fleetMarkerMaterial);
        }
    }

    internal sealed partial class SolarPark
    {
        internal float DashboardVehicleGround(float x, float z) => terrain.Height(x, z);
    }
}
