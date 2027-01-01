using System;
using static System.Math;

namespace CarTwin.Runtime
{
    internal static partial class DriveDPath
    {
        // Stowed swept boxes include the cab mirrors and the front case.
        // axes: local right=(c,-s), forward=(s,c). A trailing 4 cm allowance
        // covers float quantisation and small suspension displacements.
        readonly struct Box
        {
            internal readonly double x, z, c, s, w, l, dx, dz;
            internal Box(string id, DriveDPose pose)
            {
                bool truck = id == "CAR_001", robot = id == "CAR_003";
                double angle = pose.yaw * Rad;
                c = Cos(angle);
                s = Sin(angle);
                x = pose.x + (truck ? .451 * s : 0);
                z = pose.z + (truck ? .451 * c : 0);
                w = truck ? 1.386 : robot ? .389 : 1.178;
                l = truck ? 3.571 : robot ? .535 : 2.703;
                dx = w * Abs(c) + l * Abs(s);
                dz = l * Abs(c) + w * Abs(s);
            }

            internal bool Hits(double x0, double z0, double x1, double z1)
            {
                if (x + dx < x0 || x - dx > x1 || z + dz < z0 || z - dz > z1) return false;
                double u = .5 * (x1 - x0), v = .5 * (z1 - z0);
                double a = x - x0 - u, b = z - z0 - v;
                return Abs(a * c - b * s) <= w + u * Abs(c) + v * Abs(s) &&
                       Abs(a * s + b * c) <= l + u * Abs(s) + v * Abs(c);
            }

            internal bool Disc(double cx, double cz, double radius)
            {
                double a = cx - x, b = cz - z;
                double u = Max(0, Abs(a * c - b * s) - w);
                double v = Max(0, Abs(a * s + b * c) - l);
                return u * u + v * v <= radius * radius;
            }

            internal bool Separates(in Box b, double dot, double cross, double gap)
            {
                double u = b.x - x, v = b.z - z;
                return Abs(u * c - v * s) > w + dot * b.w + cross * b.l + gap ||
                       Abs(u * s + v * c) > l + cross * b.w + dot * b.l + gap;
            }

            internal bool At(double side, double forward) =>
                Pavement(x + side * c + forward * s, z - side * s + forward * c);
        }

        internal static bool Overlap(string idA, DriveDPose a, string idB, DriveDPose b, float extra = 0f)
        {
            if (!Known(idA) || !Known(idB) || !Valid(a) || !Valid(b) || !Finite(extra)) return true;
            double gap = Max(0, extra);
            if (Abs(a.x - b.x) > 9 + gap || Abs(a.z - b.z) > 9 + gap) return false;
            Box p = new Box(idA, a), q = new Box(idB, b);
            double dot = Abs(p.s * q.s + p.c * q.c);
            double cross = Abs(p.s * q.c - p.c * q.s);
            return !p.Separates(q, dot, cross, gap) && !q.Separates(p, dot, cross, gap);
        }

        // StationGround / anchors.csv. Keep the driveable envelope on the
        // central slab, the eight spokes and five rings. Other surveyed posts
        // fall outside these ribbons; the relocated service bays are explicit.
        static bool Pavement(double x, double z)
        {
            double r = Sqrt(x * x + z * z);
            if (r <= 139) return true;
            double ax = Abs(x), az = Abs(z);
            if (r > 1020 && !(z < 0 && ax <= 5.1 && z >= -1250)) return false;
            double ray = Min(Min(ax, az), Abs(ax - az) * .7071067811865476);
            if (ray <= 5.1) return true;
            if (z < -337 && z > -365 &&
                ((x >= -14 && x <= 10) || (x >= -26 && x < -10 && z < -344.7 && z > -355.5) ||
                 (x >= 10 && x <= 42 && z >= -354 && z <= -337))) return true;

            double arc = r < 265 ? Abs(r - 180) - 8 :
                         Min(Min(Abs(r - 350), Abs(r - 540)), Min(Abs(r - 750), Abs(r - 990))) - 4.5;
            if (arc <= .1) return true;
            // The circular return curb at each crossing has a 7 m fillet.
            double a = 12 - ray, b = 7 - arc;
            return a > 0 && b > 0 && a * a + b * b >= 49;
        }

        // Fixture34. The nearest spoke on each light circle suffices: the
        // minimum chord is over 21 m, longer than a complete vehicle.
        static bool Lamp(in Box box, double r, double radius, int count)
        {
            if (Abs(r - radius) > 4.5) return false;
            double step = 2 * PI / count;
            double angle = (Floor(Atan2(box.x, box.z) / step) + .5) * step;
            return box.Disc(radius * Sin(angle), radius * Cos(angle), .52);
        }

        static bool Plant(in Box b)
        {
            // Bound the tower steps, southern plinth, gantry feet and headers.
            if (b.Hits(-17.8, -18.2, 17.8, 14.5) || b.Hits(-4.2, -20.65, 4.2, -18) ||
                b.Hits(-.65, 11, 5.3, 53.3) || b.Hits(-60.9, 49, 62.6, 101.8) ||
                b.Hits(-26, 43.3, -2, 44) || b.Hits(16, 43.3, 32, 44) ||
                b.Hits(-71.6, -60.8, -50.4, -42.4) || b.Hits(-95, -18.8, -69.4, -5.6) ||
                b.Hits(-60.8, -4.3, -45.2, 12.2) || b.Hits(65.4, -61.5, 106.6, 16.8) ||
                b.Hits(66, 43.3, 82, 44)) return true;
            // Parking stops, bollards and hydrants are lower than body height.
            if (b.Hits(20.85, -62.4, 21.27, -42.6) || b.Hits(32.73, -62.4, 33.15, -42.6) ||
                b.Disc(-74.42, -55.49, .76) || b.Disc(13.32, -18.11, .76) ||
                b.Disc(-15.16, -18.11, .76) || b.Disc(61.07, 53.05, .76) ||
                b.Disc(-60.73, 51.28, .76) || b.Disc(-46.67, -5.23, .76) ||
                b.Disc(-92.19, -18.04, .76) || b.Disc(91.88, -51.55, .76)) return true;
            return false;
        }

        internal static bool Allowed(string id, DriveDPose pose)
        {
            if (!Known(id) || !Valid(pose)) return false;
            Box b = new Box(id, pose);
            double r = Sqrt(b.x * b.x + b.z * b.z);
            if (r > 1251) return false;
            if (r < 135 && (Plant(b) || Lamp(b, r, 27.9, 8) || Lamp(b, r, 126, 24))) return false;
            if (r < 134) return true;
            if (Lamp(b, r, 190, 48) || Lamp(b, r, 355.65, 32) || Lamp(b, r, 545.65, 32) ||
                Lamp(b, r, 755.65, 32) || Lamp(b, r, 995.65, 32)) return false;
            if (b.z < -325 && b.z > -373 && b.x > -36 && b.x < 51)
            {
                // DriveDSite's two operating bays and the unshifted mirrors
                // bordering the apron. Only the pickup uses the level bay.
                // The parked pickup is 1.90 m south of the repair mast.
                // With its reflector horizontal, only the real 0.48 m half
                // base, cabinet and overhanging task light lie in its way.
                bool repair = id == "CAR_002" ? b.Hits(27.43, -341.34, 28.57, -340.08)
                                              : b.Disc(28, -340.65, 4.05);
                if (b.Disc(16, -340.65, 4.05) || repair ||
                    b.Disc(-12.73044, -337.76018, 4.05) || b.Disc(38.28259, -335.82502, 4.05) ||
                    b.Disc(-17.17, -361.593, 4.05) || b.Disc(12.83704, -361.77232, 4.05)) return false;
            }
            return b.At(-b.w, b.l) && b.At(b.w, b.l) && b.At(-b.w, -b.l) && b.At(b.w, -b.l) &&
                   b.At(-b.w, 0) && b.At(b.w, 0) && b.At(0, 0);
        }
    }
}
