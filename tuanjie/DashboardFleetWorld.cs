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
        readonly Matrix4x4[][] distantFleetBodies = CreateFleetBatches();
        readonly int[] fleetBodyCounts = new int[3], distantFleetBodyCounts = new int[3];
        readonly Mesh[] fleetBodyMeshes = new Mesh[3], distantFleetMeshes = new Mesh[3];
        Material fleetBodyMaterial;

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
            for (int i = 0; i < fleetBodyMeshes.Length; ++i)
            {
                fleetBodyMeshes[i] = LoadFleetMesh((i + 1).ToString());
                distantFleetMeshes[i] = LoadFleetMesh((i + 1) + "-far");
            }
        }

        static Mesh LoadFleetMesh(string name)
        {
            var asset = Resources.Load<TextAsset>("DashboardFleet/" + name);
            var pack = new ElectricalWorks.Batch.Packed(asset, 0x33415650u);
            var mesh = pack.Read("Dashboard vehicle " + name);
            pack.End(asset.name);
            Resources.UnloadAsset(asset);
            return mesh;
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
            Array.Clear(distantFleetBodyCounts, 0, distantFleetBodyCounts.Length);
            float blend = 1f - Mathf.Exp(-20f * dt);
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
                position.y += .035f - fleetBodyMeshes[model].bounds.min.y;
                var transform = Matrix4x4.TRS(position, Quaternion.Euler(0, car.yaw, 0), Vector3.one);
                if (screen.z <= (car.model == 3 ? 60f : 145f))
                    fleetBodies[model][fleetBodyCounts[model]++] = transform;
                else
                    distantFleetBodies[model][distantFleetBodyCounts[model]++] = transform;
            }
            for (int model = 0; model < 3; ++model)
            {
                DrawFleetBatch(fleetBodyMeshes[model], fleetBodies[model], fleetBodyCounts[model]);
                DrawFleetBatch(distantFleetMeshes[model], distantFleetBodies[model], distantFleetBodyCounts[model]);
            }
        }

        void DrawFleetBatch(Mesh mesh, Matrix4x4[] matrices, int count)
        {
            if (count == 0) return;
            if (SystemInfo.supportsInstancing)
                Graphics.DrawMeshInstanced(mesh, 0, fleetBodyMaterial, matrices, count, null, ShadowCastingMode.Off, false, 0, view, LightProbeUsage.Off);
            else
                for (int i = 0; i < count; ++i)
                    Graphics.DrawMesh(mesh, matrices[i], fleetBodyMaterial, 0, view, 0, null, ShadowCastingMode.Off, false, null, LightProbeUsage.Off);
        }

        void DisposeDashboardWorldFleet()
        {
            foreach (var mesh in fleetBodyMeshes) if (mesh) Destroy(mesh);
            foreach (var mesh in distantFleetMeshes) if (mesh) Destroy(mesh);
            if (fleetBodyMaterial) Destroy(fleetBodyMaterial);
        }
    }

    internal sealed partial class SolarPark
    {
        internal float DashboardVehicleGround(float x, float z) => terrain.Height(x, z);
    }
}
