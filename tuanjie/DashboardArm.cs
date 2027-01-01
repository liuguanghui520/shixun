using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed partial class ServiceRig
    {
        Mesh dashboardRail;
        Material dashboardRailMaterial;
        Vector3? contactAtSeat;

        internal void DrawDashboard(Transform body, Vector3 target, float progress)
        {
            // The dashboard has already driven to its own work point. Start the
            // Flow F clip at the end of its approach and use only the moving rig.
            float time = Lerp(4.65f, 24f, progress);
            if (!contactAtSeat.HasValue)
            {
                SampleArm(Matrix4x4.identity, 14.9f);
                contactAtSeat = m[6].MultiplyPoint3x4(Vector3.right * .19f);
            }
            var mount = body.localToWorldMatrix * Matrix4x4.Translate(pos[0]);
            var unitTarget = mount.inverse.MultiplyPoint3x4(target);
            var contact = contactAtSeat.Value;
            float yaw = DeltaAngle(Atan2(contact.x, contact.z) * Rad2Deg,
                                   Atan2(unitTarget.x, unitTarget.z) * Rad2Deg);
            var reach = unitTarget - Quaternion.Euler(0f, yaw, 0f) * contact;

            // Raise the post first, extend the rails, then lower toward the
            // target. In reverse order the rig clears the vehicle before folding.
            float lift = Ease(4.65f, 6.6f, time) * (1f - Ease(21.7f, 24f, time));
            float slew = Ease(6.6f, 9.2f, time) * (1f - Ease(19.6f, 22f, time));
            float extend = Ease(6.7f, 9.5f, time) * (1f - Ease(18.8f, 21.7f, time));
            float lower = Ease(8.8f, 12.7f, time) * (1f - Ease(17.6f, 19.4f, time));
            float postHeight = Max(.38f, reach.y) * lift;
            if (reach.z > 1.2f) postHeight = Max(postHeight, 1.55f * lift);
            var rail = new Vector3(reach.x * extend, 0f, reach.z * extend);
            var slide = rail + Vector3.up * Lerp(postHeight, reach.y, lower);
            var jointBase = mount * Matrix4x4.TRS(slide, Quaternion.Euler(0f, yaw * slew, 0f), Vector3.one);
            SampleArm(jointBase, time);

            var delta = m[6].MultiplyPoint3x4(Vector3.right * .19f) - target;
            surface.SetVector(TipId, new Vector4(delta.x, delta.y, delta.z, Angle));
            float focus = Ease(8.1f, 9.4f, time) * (1f - Ease(17.6f, 18.5f, time));
            float scan = Ease(9.3f, 9.85f, time) * (1f - Ease(12.2f, 12.8f, time));
            surface.SetVector(Signals, new Vector4(focus, Ease(16.05f, 16.15f, time), scan, time));
            for (int i = 0; i < 9; i++) DrawAxial(parts[0, i], m[i], 28);

            var raised = Vector3.up * postHeight;
            DrawDashboardRail(mount, Vector3.zero, raised, .24f);
            DrawDashboardRail(mount, raised, raised + rail * .43f, .22f);
            DrawDashboardRail(mount, raised + rail * .39f, raised + rail * .77f, .17f);
            DrawDashboardRail(mount, raised + rail * .73f, raised + rail, .13f);
            DrawDashboardRail(mount, raised + rail, slide, .13f);
        }

        void DrawDashboardRail(Matrix4x4 mount, Vector3 from, Vector3 to, float width)
        {
            var direction = to - from;
            float length = direction.magnitude;
            if (length <= .012f) return;
            PrepareDashboardSupport();
            var beam = Matrix4x4.TRS((from + to) * .5f, Quaternion.FromToRotation(Vector3.up, direction),
                new Vector3(width, length + .03f, width));
            Graphics.DrawMesh(dashboardRail, mount * beam, dashboardRailMaterial, 28);
        }

        internal void PrepareDashboardSupport()
        {
            if (dashboardRail) return;
            dashboardRailMaterial = Resources.Load<Material>("StationMetal");
            var geometry = new Geometry();
            geometry.Box(dashboardRailMaterial, Vector3.zero, Vector3.one);
            var node = geometry.Bake("Dashboard repair support mesh", null);
            dashboardRail = node.GetComponent<MeshFilter>().sharedMesh;
            node.gameObject.SetActive(false);
            Object.Destroy(node.gameObject);
        }
    }
}
