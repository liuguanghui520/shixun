using System;
using static CarTwin.Runtime.DriveDPath;

namespace CarTwin.Runtime
{
    internal static class DriveDMotion
    {
        // Signed axle travel in metres. The bridge can still reject this
        // proposal against another car before integrating the four hubs.
        internal static float Step(string id, ref DriveDPose pose, float throttle,
                                   float turn, bool brake, float dt)
        {
            if (!Known(id) || !Valid(pose) || !Finite(dt) || dt <= 0) return 0;
            Chassis car = new Chassis(id);
            double gas = !brake && Finite(throttle) ? Limit(throttle, -1, 1) : 0;
            double wheel = Finite(turn) ? Limit(turn, -1, 1) : 0;
            double speed = Limit(pose.speed / 3.6, -car.ReverseSpeed, car.MaxSpeed);
            double steer = Limit(pose.steer, -car.Lock, car.Lock);
            double yaw = pose.yaw * Rad;
            double x = pose.x - car.Rear * Math.Sin(yaw);
            double z = pose.z - car.Rear * Math.Cos(yaw);
            // Bound a resumed background frame. At 54 km/h one slice is at
            // most 12.5 cm, smaller than even the narrowest post footprint.
            double time = Math.Min(dt, .25);
            int slices = (int)Math.Ceiling(time * 120 - 1e-5);
            if (slices <= 0) return 0;
            double h = time / slices, total = 0;
            for (int i = 0; i < slices; ++i)
            {
                double v = speed;
                if (brake || gas * v < 0)
                    speed = Approach(v, 0, car.Decel * h);
                else if (gas == 0)
                    speed = Approach(v, 0, car.Coast * h);
                else
                    speed = Approach(v, gas * (gas > 0 ? car.MaxSpeed : car.ReverseSpeed),
                                      car.Accel * h * (gas > 0 ? 1 : .75));

                double travel = .5 * (v + speed) * h;
                // Stop at the exact zero crossing rather than rolling for
                // the unused part of the last braking slice.
                if (speed == 0 && v != 0)
                    travel = .5 * v * Math.Min(h, Math.Abs(v) / (brake || gas != 0 ? car.Decel : car.Coast));
                double k = Math.Min(car.MaxK, (car.Lateral * 1.95) / Math.Max(.01, speed * speed));
                double goal = wheel * Math.Atan(k * car.Wheelbase) / Rad;
                double next = Approach(steer, goal, car.TurnRate * (wheel == 0 ? 1.32 : 1) * h);
                double change = travel * Math.Tan((steer + next) * .5 * Rad) / car.Wheelbase;
                steer = next;
                if (travel == 0) continue;

                // Exact constant-curvature integral at the mean rack angle.
                double half = change * .5;
                double chord = travel * (Math.Abs(half) < 1e-7 ? 1 : Math.Sin(half) / half);
                double nx = x + Math.Sin(yaw + half) * chord;
                double nz = z + Math.Cos(yaw + half) * chord;
                double angle = yaw + change;
                DriveDPose test = new DriveDPose {
                    x = (float)(nx + car.Rear * Math.Sin(angle)),
                    z = (float)(nz + car.Rear * Math.Cos(angle)),
                    yaw = Heading(angle / Rad)
                };
                if (!Allowed(id, test))
                {
                    speed = 0;
                    // No drive pulses into a blocked bumper. The rack may
                    // still move while the driver prepares to back away.
                    steer = Approach(steer, wheel * car.Lock, car.TurnRate * h * (slices - i - 1));
                    break;
                }
                x = nx;
                z = nz;
                yaw = angle;
                pose.x = test.x;
                pose.z = test.z;
                pose.yaw = test.yaw;
                total += travel;
            }
            pose.speed = (float)(speed * 3.6);
            pose.steer = (float)steer;
            return (float)total;
        }
    }
}
