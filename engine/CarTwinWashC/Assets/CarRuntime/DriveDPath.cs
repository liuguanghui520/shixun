using System;

namespace CarTwin.Runtime
{
    // All poses are vehicle origins. Only distances returned by Step use the
    // rear axle (track midpoint for the fixed-hub inspection robot).
    internal struct DriveDPose
    {
        public float x, z, yaw, speed, steer;
    }

    internal static partial class DriveDPath
    {
        internal const double Rad = Math.PI / 180.0;
        internal const double Lane = 1.65;
        internal const double Ring = 180.0;

        internal static bool Known(string id) =>
            id == "CAR_001" || id == "CAR_002" || id == "CAR_003";

        internal static DriveDPose Spawn(string id)
        {
            if (!Known(id)) throw new ArgumentException("Unknown station vehicle", nameof(id));
            // Keep the CSP 01 entrance clear. Each driver has a straight
            // sightline to the southern crossing, even from the outside bay.
            double x = id == "CAR_001" ? -5.35 : id == "CAR_002" ? 4.70 : 6.95;
            return new DriveDPose { x = (float)x, z = -27f,
                yaw = (float)(180.0 + Math.Atan2(x, 350 - 27) / Rad) };
        }

        internal static bool Finite(float v) => !float.IsNaN(v) && !float.IsInfinity(v);

        internal static bool Valid(DriveDPose p) =>
            Finite(p.x) && Finite(p.z) && Finite(p.yaw) && Finite(p.speed) && Finite(p.steer);

        internal static double Limit(double v, double lo, double hi) =>
            v < lo ? lo : v > hi ? hi : v;

        internal static double Approach(double v, double goal, double change) =>
            v + Limit(goal - v, -change, change);

        internal static float Heading(double degrees)
        {
            degrees %= 360.0;
            return (float)(degrees < 0.0 ? degrees + 360.0 : degrees);
        }

        // Same pivots, locks and fixed-hub convention as PVVehicle.RunningGear.
        // The front axle centre has a smaller lock than the inner knuckle.
        internal readonly struct Chassis
        {
            internal readonly double Rear, Wheelbase, MaxK, Lock, MaxSpeed, ReverseSpeed,
                                     Cruise, Accel, Decel, Coast, TurnRate, Lateral;

            internal Chassis(string id)
            {
                bool truck = id == "CAR_001", skid = id == "CAR_003";
                Rear = truck ? 1.94 : skid ? 0.0 : 1.4175;
                Wheelbase = truck ? 3.9 : skid ? .512 : 3.085;
                double halfTrack = truck ? .91 : skid ? 0.0 : .7675;
                double innerLock = truck ? 18 : skid ? 30 : 22;
                MaxK = 1 / (Wheelbase / Math.Tan(innerLock * Rad) + halfTrack);
                Lock = Math.Atan(Wheelbase * MaxK) / Rad;
                MaxSpeed = (truck ? 40 : skid ? 16 : 54) / 3.6;
                ReverseSpeed = (truck ? 12 : skid ? 7 : 16) / 3.6;
                Cruise = (truck ? 28 : skid ? 12 : 36) / 3.6;
                Accel = truck ? 1.65 : skid ? 1.32 : 2.8;
                Decel = truck ? 4.6 : skid ? 3.2 : 5.8;
                Coast = truck ? 1.0 : skid ? 1.58 : 1.25;
                TurnRate = truck ? 37 : skid ? 80 : 54;
                Lateral = truck ? 1.55 : skid ? 1.35 : 2.10;
            }
        }
    }
}
