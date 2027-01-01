using System;
using System.Collections.Generic;
using static System.Math;
using static CarTwin.Runtime.DriveDPath;

namespace CarTwin.Runtime
{
    // Parameterised by the distance of the rear axle, not the vehicle origin
    // or elapsed wall time. Geometry can be shared; progress is per vehicle.
    internal sealed class DriveDPatrol
    {
        const double Spacing = .4, U = 15, Gate = 46.15, Bend = 14;
        readonly string id;
        readonly Chassis car;
        readonly Node[] loop;
        static Node[] truck, pickup, observer;
        Node[] entry;
        double cursor, join;
        int laps;
        bool running, undo, countReturn, oldCountReturn;
        double oldCursor;
        int oldLaps;
        DriveDPose oldPose;
        string oldPhase;
        internal int Laps => laps;
        internal string Phase { get; private set; } = "";

        struct Node
        {
            internal double x, z, a, k, s, limit;
            internal string phase;
            internal Node(double x, double z, string phase)
            {
                this.x = x; this.z = z; this.phase = phase;
                a = k = s = limit = 0;
            }
        }

        internal DriveDPatrol(string id)
        {
            if (!Known(id)) throw new ArgumentException("Unknown station vehicle", nameof(id));
            this.id = id;
            car = new Chassis(id);
            if (id == "CAR_001") loop = truck ?? (truck = Circuit(car));
            else if (id == "CAR_002") loop = pickup ?? (pickup = Circuit(car));
            else loop = observer ?? (observer = Circuit(car));
        }

        static double Delta(double a) => a - Round(a / (2 * PI)) * (2 * PI);
        static double Norm(double x, double z) => Sqrt(x*x + z*z);
        static double End(Node[] path) => path[path.Length-1].s;

        // Entry and exit tangencies are computed for the rear radius that
        // puts the ROOT on the surveyed 180 m circle. South -> west -> north
        // -> east -> south -> gate. The western hardstand avoids the parking
        // stops east of CSP 01. Start the cyclic array exactly at the U apex.
        static Node[] Circuit(Chassis car)
        {
            double radius = Sqrt(Ring * Ring - car.Rear * car.Rear);
            double offset = Lane + Bend;
            double alpha = Asin(offset / (radius - Bend));
            double straight = (radius - Bend) * Cos(alpha);
            double corner = PI * .5 + alpha;
            double sweep = 2 * PI - 2 * alpha;
            double uCentre = -Lane - U;
            var raw = new List<Node>(3800);
            void Append(double length, Func<double,Node> at)
            {
                int n = (int)Ceiling(length / Spacing);
                for (int i = 0; i < n; ++i) raw.Add(at((double)i / n));
            }
            void ReturnBend(double begin) => Append(U * PI * .5, t =>
                new Node(uCentre - U * Cos(begin + t * PI * .5),
                         -Gate + U * Sin(begin + t * PI * .5), "turn"));

            ReturnBend(PI * .5);
            Append(straight - Gate, t => new Node(-Lane, -Gate - (straight-Gate)*t, "outbound"));
            Append(Bend * corner, t => new Node(-offset + Bend * Cos(corner*t),
                                                  -straight - Bend * Sin(corner*t), "outbound"));
            Append(radius * sweep, t => new Node(-radius * Sin(alpha + t*sweep),
                                                  -radius * Cos(alpha + t*sweep), "ring"));
            Append(Bend * corner, t => new Node(offset - Bend * Cos(corner*(1-t)),
                                                 -straight - Bend * Sin(corner*(1-t)), "inbound"));
            const double lead = 106;
            Append(straight - lead, t => new Node(Lane, -straight + (straight-lead)*t, "inbound"));
            // Parallel ends with zero first and second lateral derivatives.
            Append(lead - Gate, t => new Node(Lane - (2*Lane + 2*U)*t*t*t*(10 + t*(-15 + 6*t)),
                                               -lead + (lead-Gate)*t, "turn"));
            ReturnBend(0);

            // Symmetric moving average of the raw joins eases the steering
            // transition without a discontinuity of position or heading.
            int count = raw.Count;
            Node[] route = new Node[count + 1];
            for (int i = 0; i < count; ++i)
            {
                double x = 0, z = 0;
                for (int j = -4; j <= 4; ++j)
                {
                    Node q = raw[(i+j+count) % count];
                    x += q.x; z += q.z;
                }
                route[i] = new Node(x/9, z/9, raw[i].phase);
            }
            for (int i = 0; i < count; ++i)
            {
                Node p = route[(i+count-1)%count], q = route[i], r = route[(i+1)%count];
                double a = Atan2(q.x-p.x, q.z-p.z), b = Atan2(r.x-q.x, r.z-q.z);
                double u = Norm(q.x-p.x, q.z-p.z), v = Norm(r.x-q.x, r.z-q.z);
                route[i].a = a + Delta(b-a) * u / (u+v);
                route[i].k = 2 * Sin(Delta(b-a)) / Norm(r.x-p.x, r.z-p.z);
            }
            route[count] = route[0];
            Measure(route, car, car.Cruise);
            // Propagate the braking curve through the last/first seam.
            Measure(route, car, route[0].limit);
            return route;
        }

        static void Measure(Node[] path, Chassis car, double terminal)
        {
            double metre = 0;
            for (int i = 0; i < path.Length; ++i)
            {
                Node q = path[i];
                if (i > 0)
                {
                    Node p = path[i-1];
                    double theta = Delta(q.a-p.a) * .5;
                    double arc = Abs(theta) < 1e-8 ? 1 : theta / Sin(theta);
                    metre += Norm(q.x-p.x, q.z-p.z) * arc;
                }
                path[i].s = metre;
                path[i].limit = Min(car.Cruise, Sqrt(car.Lateral / Max(1e-6, Abs(q.k))));
            }
            int end = path.Length-1;
            path[end].limit = Min(path[end].limit, terminal);
            for (int i = end-1; i >= 0; --i)
            {
                Node next = path[i+1];
                double cap = Sqrt(next.limit*next.limit + 2 * 1.45 * (next.s - path[i].s));
                path[i].limit = Min(path[i].limit, cap);
            }
        }

        static Node At(Node[] path, double s)
        {
            int lo = 0, hi = path.Length-1;
            while (hi-lo > 1)
            {
                int m = (lo+hi)/2;
                if (path[m].s <= s) lo = m; else hi = m;
            }
            Node a = path[lo], b = path[hi];
            double length = b.s-a.s, t = Limit((s-a.s)/length,0,1);
            double end = t*t*(3-2*t), l = t*(1-t)*(1-t)*length, r = -t*t*(1-t)*length;
            // Cubic tangent interpolation also keeps fractional frames on
            // the lane at low frame rates. Heading wraps on the short arc.
            a.x += (b.x-a.x)*end + l*Sin(a.a) + r*Sin(b.a);
            a.z += (b.z-a.z)*end + l*Cos(a.a) + r*Cos(b.a);
            a.a += Delta(b.a-a.a)*t;
            a.k += (b.k-a.k)*t;
            a.limit += (b.limit-a.limit)*t;
            return a;
        }

        DriveDPose Root(Node p, double v) => new DriveDPose {
            x = (float)(p.x + car.Rear*Sin(p.a)), z = (float)(p.z + car.Rear*Cos(p.a)),
            yaw = Heading(p.a/Rad), speed = (float)(v*3.6),
            steer = (float)(Atan(car.Wheelbase*p.k)/Rad)
        };

        // Quintic Hermite join. Position, tangent and signed curvature at
        // both ends match, so a straight approach starts with centred hubs.
        // Test the connector including the swept vehicle before committing.
        bool Connect(Node from, int index)
        {
            Node goal = loop[index];
            double dx = goal.x-from.x, dz = goal.z-from.z, length = Norm(dx,dz);
            if (length < 1 || length > 260 ||
                dx*Sin(from.a)+dz*Cos(from.a) < length*.52 ||
                dx*Sin(goal.a)+dz*Cos(goal.a) < length*.52) return false;
            int n = (int)Ceiling(length/.19);
            Node[] path = new Node[n+1];
            double ax = length*Sin(from.a), az = length*Cos(from.a);
            double tx = length*Sin(goal.a), tz = length*Cos(goal.a);
            double bx = .5*length*from.k*az, bz = -.5*length*from.k*ax;
            double fx = .5*length*goal.k*tz, fz = -.5*length*goal.k*tx;
            double cx = 10*dx-6*ax-4*tx-3*bx+fx, cz = 10*dz-6*az-4*tz-3*bz+fz;
            double mx = -15*dx+8*ax+7*tx+3*bx-2*fx, mz = -15*dz+8*az+7*tz+3*bz-2*fz;
            double ex = 6*dx-3*ax-3*tx-bx+fx, ez = 6*dz-3*az-3*tz-bz+fz;
            for (int j = 0; j <= n; ++j)
            {
                double t = (double)j/n;
                double vx = ax+t*(2*bx+t*(3*cx+t*(4*mx+5*t*ex)));
                double vz = az+t*(2*bz+t*(3*cz+t*(4*mz+5*t*ez)));
                double h = Norm(vx,vz);
                if (h < .48*length) return false;
                double ux = 2*bx+t*(6*cx+t*(12*mx+20*t*ex));
                double uz = 2*bz+t*(6*cz+t*(12*mz+20*t*ez));
                double k = (vz*ux-vx*uz)/(h*h*h);
                if (Abs(k) > car.MaxK + 1e-8) return false;
                path[j] = new Node(from.x+t*(ax+t*(bx+t*(cx+t*(mx+t*ex)))),
                                   from.z+t*(az+t*(bz+t*(cz+t*(mz+t*ez)))), "join")
                    { a = Atan2(vx,vz), k = k };
                if (!Allowed(id,Root(path[j],0))) return false;
            }
            Measure(path,car,goal.limit);
            entry = path;
            join = goal.s;
            cursor = -End(path);
            // Rejoining halfway round the island does not earn a lap.
            countReturn = goal.phase == "outbound" || (goal.phase == "turn" && join < End(loop)*.5);
            return true;
        }

        internal bool Start(DriveDPose pose)
        {
            running = undo = false;
            Phase = "";
            if (!Allowed(id,pose) || pose.speed < -.01f) return false;
            double a = pose.yaw*Rad;
            var from = new Node(pose.x-car.Rear*Sin(a),pose.z-car.Rear*Cos(a),"join")
                { a = a, k = Tan(Limit(pose.steer,-car.Lock,car.Lock)*Rad)/car.Wheelbase };
            bool gate = Abs(pose.x) <= 9 && pose.z > -42 && pose.z < -21 && Cos(a) < -.75;
            bool north = pose.z < -181 && pose.z >= -365 && Abs(pose.x) <= 5 && Cos(a) > .96;
            int nearest = -1;
            double best = double.MaxValue;
            for (int i = 0; i < loop.Length-1; ++i)
            {
                Node p = loop[i];
                if (gate && (p.phase != "outbound" || p.z > -59)) continue;
                if (north && (p.phase != "inbound" || p.z < -160)) continue;
                double dot = Cos(p.a - a);
                if (dot < .54) continue;
                double dx = p.x-from.x, dz = p.z-from.z;
                double cost = dx*dx + dz*dz + 64*(1-dot);
                if (cost < best) { nearest=i; best=cost; }
            }
            if (nearest < 0 || (!gate && !north && best > 144)) return false;
            // Prefer enough run-in to avoid a small-radius kink. Already
            // aligned cars can re-enter very close to an imminent corner.
            int count = loop.Length-1;
            for (int trial = 0; trial < 8; ++trial)
            {
                int advance = trial==0 ? 0 : trial==1 ? 4 : trial==2 ? 9 :
                              trial==3 ? 15 : trial==4 ? 23 : trial==5 ? 32 : trial==6 ? 45 : 60;
                if (!gate && !north && advance == 0) continue;
                int index = (nearest + (int)Round(advance / Spacing)) % count;
                if (!Connect(from,index)) continue;
                running = true;
                laps = 0;
                Phase = "join";
                return true;
            }
            return false;
        }

        Node Current() => cursor < 0 ? At(entry,cursor+End(entry)) : At(loop,cursor);

        internal float Step(ref DriveDPose pose, float dt)
        {
            if (!running || !Finite(dt) || dt <= 0 || !Valid(pose)) return 0;
            undo = true;
            oldPose = pose; oldLaps = laps; oldPhase = Phase; oldCursor = cursor;
            oldCountReturn = countReturn;
            double speed = Max(0,pose.speed/3.6), total = 0;
            double remaining = Min(.25,dt);
            while (remaining > 1e-9)
            {
                double h = Min(remaining,1.0/30);
                Node node = Current();
                double next = Approach(speed, node.limit, h * (speed > node.limit ? 2.2 : car.Accel*.82));
                double d = (speed+next)*.5*h;
                bool entering = cursor < 0;
                cursor += d;
                if (entering && cursor >= 0) cursor += join;
                if (cursor >= End(loop))
                {
                    cursor -= End(loop);
                    if (countReturn) ++laps;
                    countReturn = true;
                }
                total += d; speed = next; remaining -= h;
            }
            Node finish = Current();
            pose = Root(finish,speed);
            Phase = finish.phase;
            if (!Allowed(id,pose)) { Reject(ref pose); return 0; }
            return (float)total;
        }

        // Called by the fleet before committing wheel odometry. A blocked
        // car retries the exact same route position, never a later frame.
        internal void Reject(ref DriveDPose pose)
        {
            if (!undo) return;
            cursor = oldCursor; laps = oldLaps; Phase = oldPhase;
            countReturn = oldCountReturn;
            pose = oldPose; pose.speed = 0;
            undo = false;
        }

        internal static float[] Guide(string id)
        {
            var route = new DriveDPatrol(id);
            if (!route.Start(Spawn(id))) return Array.Empty<float>();
            double approach = End(route.entry), circuit = End(route.loop);
            int n = (int)Ceiling(approach/.45), m = (int)Ceiling(circuit/.45);
            float[] result = new float[2*(n+m+1)];
            for (int i = 0; i <= n+m; ++i)
            {
                double s = route.join + circuit*(i-n)/m;
                Node p = i < n ? At(route.entry,approach*i/n) : At(route.loop,s%circuit);
                DriveDPose pose = route.Root(p,0);
                result[2*i] = pose.x;
                result[2*i+1] = pose.z;
            }
            return result;
        }
    }
}
