using System;

namespace CarTwin.Runtime
{
    internal static partial class DriveDPath
    {
        // The return lane crosses the southbound lane near (-1.65,-91).
        // Admit from opposite stop lines, before the inbound car peels west.
        // Called only for two active patrol cars. Keep normal swept SAT as
        // the final protection against manual traffic and stopped obstacles.
        internal static bool YieldAtCrossing(string id, DriveDPose pose, string otherId, DriveDPose other)
        {
            if (pose.z < -113 || pose.z > -70 || pose.x < -10 || pose.x > 5 ||
                other.z < -113 || other.z > -70 || other.x < -10 || other.x > 5) return false;
            double a = Math.Cos(pose.yaw * Rad), b = Math.Cos(other.yaw * Rad);
            if (a*b >= 0 || Math.Abs(a) < .45 || Math.Abs(b) < .45) return false;
            bool south = a < 0;
            // + metres to the entry line; negative means already committed.
            double self = south ? pose.z + 76 : -107 - pose.z;
            double peer = south ? -107 - other.z : other.z + 76;
            if (self > 3 || peer > 3) return false;
            if (self <= 0 || peer <= 0)
            {
                if (self > 0) return true;
                if (peer > 0) return false;
                return !south; // simultaneous manual re-entry inside the box
            }
            // Prefer through traffic by half a metre. Compare the same two
            // scores from either side; the stable ID resolves an exact tie.
            double difference = self - peer + (south ? -.5 : .5);
            return difference > 0 || (difference == 0 && string.CompareOrdinal(id, otherId) > 0);
        }
    }
}
