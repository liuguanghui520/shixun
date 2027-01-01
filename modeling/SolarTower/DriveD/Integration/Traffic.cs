using System;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        static readonly string[] Orders={"123","132","213","231","312","321"};

        // Use the bridge to arm each car with a short interval, just like
        // three rapid selections in the driver's panel. No injected poses.
        static void Launch(string order,int gap,int frames,ref int departures,ref double minimum,ref int fewestLaps)
        {
            var d=new CarBridge();
            foreach(char id in order)
            {
                d.Pick("CAR_00"+id);
                d.Send("patrol",",\"active\":true");
                for(int i=0;i<gap;i++)d.Step();
            }
            var cars=d.fleetD.Cars;
            var previous=new double[3];
            for(int i=0;i<frames;i++)
            {
                d.Step();
                for(int k=0;k<3;k++)
                {
                    var car=cars[k];
                    if(car.BlockedBy(car.Pose,cars,0))throw new Exception("cross-car overlap");
                    if(i==frames-1800)previous[k]=car.Metres;
                }
            }
            foreach(var c in cars)
            {
                minimum=Math.Min(minimum,c.Metres);
                fewestLaps=Math.Min(fewestLaps,c.Laps);
                Check(c.Patrol && c.Metres>=70,"blocked merge "+order+" gap="+gap+" car="+c.Id);
                if(frames>=12000)
                    Check(c.Laps>=1 && c.Metres-previous[Array.IndexOf(cars,c)]>70,
                          "stationary before finish "+order+" gap="+gap+" car="+c.Id);
            }
            departures++;
        }

        static void Toggle()
        {
            int before=passed;
            foreach(string order in Orders)
            {
                var d=new CarBridge();
                d.Pick("CAR_00"+order[0]);d.Send("patrol",",\"active\":true");
                d.Step();
                d.Pick("CAR_00"+order[1]);d.Send("patrol",",\"active\":true");
                d.Step();
                Check(d.fleetD.WaitAtGate(d.Car),"second departure not reserved");
                d.Keys("w");d.Step();
                Check(!d.Car.Patrol && d.Car.Pose.speed>0,"second driver remains locked");
                d.Keys("b");d.Step();
                for(int i=0;i<6;i++)
                {
                    d.Send("patrol",",\"active\":true");d.Step();
                    Check(d.fleetD.WaitAtGate(d.Car),"blocked car advanced");
                    d.Send("patrol",",\"active\":false");d.Step();
                }
                d.Send("patrol",",\"active\":true");
                var c=d.Car;
                // Check that the reason appears after the operation acknowledgement.
                for(int i=0;i<18;i++)d.Step();
                d.DriveDProof();
                Check(d.driveDStatus.reason=="yield" && d.driveDStatus.patrol && d.driveDStatus.speed==0,"yield feedback");
                d.Pick("CAR_00"+order[0]);d.Send("patrol",",\"active\":false");d.Step();
                Check(c.Patrol && c.Pose.speed>0,"second car not released");
            }
            Console.WriteLine($"Departure handover and toggles {passed-before} checks");
        }

        // Counter-flow at the western turning area. Exercise both update
        // orders and every vehicle pairing, including starts inside the box.
        static void Cross(float dt)
        {
            int trials=0,wait=0;
            float longest=0;
            foreach(string order in Orders)
            foreach(int first in new[]{0,1})
            for(int offset=-30;offset<=30;offset+=2)
            {
                var south=new DriveDVehicle("CAR_00"+order[0]);
                var north=new DriveDVehicle("CAR_00"+order[1]);
                south.Pose=new DriveDPose{x=-1.65f,z=-67+offset,yaw=180};
                north.Pose=new DriveDPose{x=1.65f,z=-111,yaw=0};
                var pair=new[]{south,north};
                Check(south.BeginPatrol() && north.BeginPatrol(),"counter-flow entry");
                int idle=0;
                bool reached=false,held=false;
                for(int i=0;i*dt<60;i++)
                {
                    for(int j=0;j<2;j++)
                    {
                        var c=pair[(first+j)%2];
                        double m=c.Metres,u=c.WheelDegrees;
                        var p=c.Pose;
                        c.Tick(0,0,false,dt,null,pair);
                        if(c.Obstructed || c.Yielding)
                        {
                            held=true;
                            if(c.Metres!=m || c.WheelDegrees!=u || p.x!=c.Pose.x || p.z!=c.Pose.z ||
                               p.yaw!=c.Pose.yaw || c.Pose.speed!=0)throw new Exception("motion during yield");
                        }
                    }
                    if(south.BlockedBy(south.Pose,pair,0))throw new Exception("counter-flow overlap");
                    idle=north.Pose.speed==0 && south.Pose.speed==0?idle+1:0;
                    if(idle>=5)throw new Exception("mutual stop");
                    if(south.Pose.z< -113 && north.Pose.x< -10)
                    {
                        longest=Math.Max(longest,(i+1)*dt);
                        reached=true;
                        break;
                    }
                }
                Check(reached,"counter-flow timeout");
                trials++;
                if(held)wait++;
            }
            Console.WriteLine($"Crossing dt={dt:F6} cases={trials} waited={wait} maximum={longest:F3}s");
        }

        static void Traffic()
        {
            Toggle();
            foreach(int frames in new[]{1200,12000})
            {
                int count=0,minimumLaps=int.MaxValue;
                double minimum=double.PositiveInfinity;
                int[] gaps=frames==1200?new[]{0,1,5,10,15,20,25,30,40,60,90,150,240}:new[]{0,5,25,240};
                foreach(string order in Orders)
                foreach(int gap in gaps)
                    Launch(order,gap,frames,ref count,ref minimum,ref minimumLaps);
                Console.WriteLine($"Concurrent {frames/20}s cases={count} minimum distance={minimum:F3} m minimum laps={minimumLaps}");
            }
            foreach(float dt in new[]{1f/10,1f/25,1f/60})Cross(dt);
        }
    }
}
