// Offline Drive E additions for the D managed probe. No Unity object creation.
using System;
using System.IO;
using UnityEngine;
using static System.Math;
namespace CarTwin.Runtime
{
    internal sealed partial class ServiceRig
    {
        static readonly float[] samplesOnDisk=Read();
        static float[] Read()
        {
            using(var f=new BinaryReader(File.OpenRead(Environment.GetCommandLineArgs()[1])))
            {
                if(f.ReadInt32()!=120 || f.ReadInt32()!=2881 || f.ReadInt32()!=7)
                    throw new InvalidDataException("service clock");
                float[] v=new float[2881*7];
                for(int k=0;k<v.Length;k++) v[k]=f.ReadSingle();
                if(f.BaseStream.Position!=f.BaseStream.Length)throw new InvalidDataException("extra samples");
                return v;
            }
        }
        internal ServiceRig(){hz=120;frames=2881;samples=samplesOnDisk;}
        // Unity's native AngleAxis/TRS aren't available in mono.exe. All service axes are unit vectors.
        static Quaternion AA(float angle,Vector3 u)
        {
            double a=angle*PI/360;
            float s=(float)Sin(a);
            return new Quaternion(u.x*s,u.y*s,u.z*s,(float)Cos(a));
        }
        static Matrix4x4 TRS(Vector3 p,Quaternion q,Vector3 scale)
        {
            if(scale!=Vector3.one)throw new Exception("unsupported scale");
            return Matrix4x4.Translate(p)*Matrix4x4.Rotate(q);
        }
        internal void At(Vector3 p,float time)=>Pose(TRS(p,AA(-90,Vector3.up),Vector3.one),time);
    }
    public sealed partial class CarBridge
    {
        const string West="CAR_001",East="CAR_002",Scout="CAR_003";
        string DriveECameraKey="follow";
        void DriveEResetCamera(){DriveECameraKey="follow";}
        void DriveESetCamera(string id){DriveECameraKey=id;}
        bool denyWet,denyError,denyFastener;
        void FeedWash()
        {
            // Coverage and contact are scene inputs, not a reconstructed GPU texture.
            contactC=washing.Wiping;
            sprayingC=contactC && (!denyWet || washing.Current.lane<0);
            if(washing.Phase=="done")Site.Wash.Progress=1;
        }
        void FeedRig()
        {
            float t=job.time;
            Site.Arm.At(track.position,denyFastener && t>=14.42f && t<=14.76f ? 14.41f : t);
            job.angle=Site.Arm.Angle;
            job.errorMM=denyError?.15f:Site.Arm.ErrorMM;
            job.engaged=t>=14.4f && t<=16.35f && job.errorMM<.15f;
            job.reset=t>=16.1f;
        }
        void Session()
        {
            Pick(West);
            foreach(string name in new[]{"follow","orbit","aerial","cockpit","front","rear","roof","fleet","site"})
            {
                Send("cam_"+name);
                DriveDProof();Check(driveDStatus.camera==name,"camera "+name);
                Send("cam_follow",",\"w\":true");
                Send("cam_follow",id:East);
                Send("cam_unknown");
                DriveDProof();Check(driveDStatus.camera==name,"reject malformed or stale camera");
            }
            Keys("w");Step();state.headlight=true;Apply(West);Step();
            Check(Car.Pose.speed>0,"headlight state preserves held key");
            OnApplicationFocus(false);Check(Car.Pose.speed==0,"lost focus");
            Keys("s");Step();OnApplicationPause(true);Check(Car.Pose.speed==0,"pause release");
            Apply(East);Keys("w");Step();
            Check(!fleetD.Armed && Car.Pose.speed==0,"disarmed after swap");
            Send("off",id:West);Check(DrivingD,"old recipient stopped rebound car");
            Send("off");DriveDProof();
            Check(!DrivingD && !driveDStatus.active && driveDStatus.mode=="off" && driveDStatus.vehicleId==East,"off during rebind");
            Send("off");Check(!DrivingD,"repeat off");
            Pick(East);Apply(Scout);
            for(int i=0;i<98;i++)Step(.1f);
            Check(DrivingD && !fleetD.Armed,"rebind guard early stop");
            for(int i=0;i<4;i++)Step(.1f);
            Check(!DrivingD,"rebind timeout");
        }
        void Place(string id)
        {
            Pick(id);
            Car.Pose=new DriveDPose{z=-350,yaw=180};
        }
        void Ranges()
        {
            Pick(East);
            Car.Pose=new DriveDPose{x=0,z=-120,yaw=180};
            DriveDProof();Check(driveDStatus.radar==40,"forward max");
            fleetD.Find(Scout).Pose=new DriveDPose{x=0,z=-112,yaw=180};
            DriveDProof();Check(driveDStatus.radar==40,"rear obstacle must not affect stopped radar");
            Car.Pose.speed=-1;
            DriveDProof();float rear=driveDStatus.radar;
            Check(rear>3 && rear<8,"reverse radar "+rear);
            fleetD.Find(Scout).Pose.z+=1;
            Check(Abs(fleetD.Radar-rear-1)<.011,"rear relative distance");
            Car.Pose.speed=1;Check(fleetD.Radar==40,"forward after reverse");
            fleetD.Find(Scout).Pose=Car.Pose;Check(fleetD.Radar==0,"occupied");
            Car.Pose.x=float.NaN;Check(fleetD.Radar==-1,"invalid");
            Console.WriteLine($"E radar backward {rear:F3} forward cap 40");
        }
        void Survey()
        {
            Place(Scout);
            Car.Pose.speed=5.01f;Send("scan");Check(!fleetD.Scanning,"too fast scan");
            Car.Pose.speed=5;Send("scan");Check(fleetD.Scanning,"boundary speed scan");
            Step();Check(fleetD.TaskProgress==0,"moving scan");
            Keys();Step();Check(fleetD.Scanning,"neutral cleared scan");
            Keys("w");Step();
            Check(!fleetD.Scanning && westTask=="unknown" && eastTask=="unknown","aborted scan");
            Place(Scout);Car.Pose.z=-341;Send("scan");Check(!fleetD.Scanning,"outside zone");
            Car.Pose.z=-350;Send("scan");
            for(int i=0;i<29;i++)Step(.1f);
            Check(fleetD.Scanning && westTask=="unknown" && eastTask=="unknown","early scan");
            Step(.1f);Step(.1f);
            DriveDProof();
            Check(!fleetD.Scanning && driveDStatus.taskProgress==0 && westTask=="pending" && eastTask=="pending","no scan result");
            Pick(West);Check(westTask=="pending" && eastTask=="pending","scan lost on switch");
            Send("scan");Check(!fleetD.Scanning,"wrong scanner");
        }
        void Complete(string id,float dt,bool positive=true)
        {
            Place(id);Job(false,dt);
            Check((id==West?westTask:eastTask)==(positive?"done":"pending"),
                "task "+id+" dt="+dt+" positive="+positive+" actual="+westTask+"/"+eastTask+
                " fastener="+Site.Arm.RetainerSecured+" seated="+eastSeated+" turned="+eastTurned);
        }
        void Abort(string id,float time,string op)
        {
            Place(id);Send("interact");
            Until(()=>DriveDJob,"align");
            Until(()=>id==East ? job.time>=time : washing.Wiping,"cancel point");
            Check((id==East?eastTask:westTask)=="active","job active");
            if(op=="source")Apply(id,source:"device");else Send(op);
            Until(()=>!DriveDJob,"finish abort");
            Check((id==East?eastTask:westTask)=="pending","false complete "+op+" t="+time);
            Check(DrivingD==(op=="exit"),"ownership after cancel");
        }
        void Trip(bool merge)
        {
            string id=Car.Id;
            DriveDProof();
            Check(driveDStatus.canDepart && driveDStatus.canRejoin,"handback disabled "+id+" @"+Car.Pose.x+","+Car.Pose.z);
            Send(merge?"rejoin":"depart");
            Check(fleetD.Departure!=null,"trip "+id+" "+merge+" rejected "+driveReason);
            float top=Car.Pose.x, progress=0;
            while(fleetD.Departure!=null)
            {
                Step();
                top=Max(top,Car.Pose.x);
                Check(!Car.Obstructed && !Car.BlockedBy(Car.Pose,fleetD.Cars,0),"blocked in trip "+id);
                Check(DriveDPath.ClearExit(id,Car.Pose),"exit escaped road "+id);
                if(fleetD.Departure!=null)
                {
                    Check(fleetD.TaskProgress>progress,"trip stalled "+id);
                    progress=fleetD.TaskProgress;
                }
            }
            if(id==East)Check(top>=34.9f,"pickup did not reverse out");
            if(merge)Check(Car.Patrol,"failed direct rejoin "+id);
            else Check(DriveDPath.AtLayby(Car.Pose),"wrong bay "+id);
            Console.WriteLine($"E trip {id} direct={merge} x={Car.Pose.x:F3} z={Car.Pose.z:F3} maxX={top:F3}");
        }
        void Departure()
        {
            Complete(East,.05f);
            var parked=Car.Pose;
            fleetD.Find(West).Pose=new DriveDPose{x=34,z=-342.55f,yaw=-90};
            Send("depart");Check(fleetD.Departure==null && driveReason=="occupied" && Car.Pose.Equals(parked),"occupied bay");
            fleetD.Find(West).Pose=DriveDPath.Spawn(West);
            Car.Pose.z+=.055f;DriveDProof();
            Check(!DriveDPath.ClearExit(East,Car.Pose) && !driveDStatus.canDepart && !driveDStatus.canRejoin,"bad handback clearance");
            Send("rejoin");Check(!fleetD.Assisting,"unsafe rejoin");
            Car.Pose=parked;Send("depart");Step();Keys();Step();
            Check(fleetD.Assisting,"neutral cancelled departure");
            Keys("b");Keys();Step();Check(!fleetD.Assisting,"short brake failed");
        }
        void Trio(string order,bool stressed=false)
        {
            foreach(char c in order)
            {
                string id="CAR_00"+c;
                if(id==Scout)Place(id);else Complete(id,.05f);
                Trip(false);
            }
            foreach(char c in order)
            {
                Pick("CAR_00"+c);
                DriveDProof();Check(driveDStatus.canRejoin,"rejoin disabled "+c);
                Send("rejoin");
                if(!fleetD.Assisting && driveReason=="occupied"){
                    var p=Car.Pose;double m=Car.Metres;
                    int retries=0;
                    while(!fleetD.Assisting && driveReason=="occupied" && retries++<24){
                        for(int step=0;step<10;step++)Step();
                        Check(Car.Pose.Equals(p) && Car.Metres==m,"occupied rejoin moved without permission");
                        Send("rejoin");
                    }
                    Console.WriteLine($"E rejoin {order} / {c} occupied, retries={retries}");
                }
                Check(fleetD.Assisting,"blocked layby "+c+" "+order+" "+driveReason);
                if(stressed){
                    for(int i=0;i<2400 && fleetD.Assisting;i++){
                        Step();
                        Check(!Car.BlockedBy(Car.Pose,fleetD.Cars,0),"vehicle overlap "+order);
                    }
                    if(!Car.Patrol){
                        Check(!fleetD.Assisting && Car.Pose.speed==0 && driveReason=="occupied","unexplained dropout "+order);
                        DriveDProof();
                        Console.WriteLine($"E stress {order}/{c} occupied at {Car.Pose.x:F4},{Car.Pose.z:F4} yaw={Car.Pose.yaw:F2} canRejoin={driveDStatus.canRejoin} canDepart={driveDStatus.canDepart} radar={driveDStatus.radar}");
                        var distances=new double[fleetD.Cars.Length];
                        for(int k=0;k<distances.Length;k++)distances[k]=fleetD.Cars[k].Metres;
                        foreach(var other in fleetD.Cars)
                            Console.WriteLine($"  {other.Id} {other.Pose.x:F3},{other.Pose.z:F3} v={other.Pose.speed:F2} patrol={other.Patrol}");
                        var stopped=Car.Pose;
                        for(int i=0;i<5000;i++){
                            Step();
                            Check(!Car.BlockedBy(Car.Pose,fleetD.Cars,0),"collision during wait");
                            Check(stopped.x==Car.Pose.x && stopped.z==Car.Pose.z && Car.Pose.speed==0,"stopped car moved");
                        }
                        for(int k=0;k<distances.Length;k++){
                            var other=fleetD.Cars[k];
                            Console.WriteLine($"  250s {other.Id} {other.Pose.x:F3},{other.Pose.z:F3} v={other.Pose.speed:F2} deltaM={other.Metres-distances[k]:F3} patrol={other.Patrol}");
                        }
                        DriveDProof();
                        var prior=Car.Pose;
                        Send("rejoin");
                        Console.WriteLine($"E stress {order}/{c} after 250s canRejoin={driveDStatus.canRejoin} accepted={fleetD.Assisting||Car.Patrol} reason={driveReason}");
                        if(!Car.Patrol && !fleetD.Assisting){
                            Check(Car.Pose.Equals(prior),"rejection moved vehicle");
                            Recover(order);
                        }
                        return;
                    }
                }else Until(()=>Car.Patrol,"layby rejoin "+c);
                for(int i=0;i<(stressed?120:600);i++)Step();
            }
            Console.WriteLine($"E trio {order} {(stressed?6:30)}s clear");
        }
        void Recover(string order)
        {
            var prior=Car.Pose;
            for(int i=0;i<28;i++){Keys("s");Step();Check(!Car.BlockedBy(Car.Pose,fleetD.Cars,0),"reverse overlap");}
            Keys("b");Keys();Until(()=>Car.Pose.speed==0,"reverse brake",80);
            for(int i=0;i<120;i++)Step();
            Console.WriteLine($"  reverse {Car.Pose.x:F3},{Car.Pose.z:F3} yaw={Car.Pose.yaw:F2} truck={fleetD.Find(West).Pose.z:F3}");
            int n=0;
            while(Abs(Mathf.DeltaAngle(Car.Pose.yaw,0))>13 && n<80){
                Keys(Mathf.DeltaAngle(Car.Pose.yaw,0)>0?"wd":"wa");Step();n++;
                Check(!Car.BlockedBy(Car.Pose,fleetD.Cars,0),"manual recovery overlap");
            }
            Keys("b");Keys();Until(()=>Car.Pose.speed==0,"manual brake",80);
            for(int i=0;i<10;i++)Step();
            DriveDProof();
            Console.WriteLine($"E recovery {order} {Car.Id} input={n*.05:F2}s at {Car.Pose.x:F4},{Car.Pose.z:F4} yaw={Car.Pose.yaw:F2} canRejoin={driveDStatus.canRejoin} radar={driveDStatus.radar}");
            Send("rejoin");
            for(int i=0;i<350;i++)Step();
            Console.WriteLine($"  result patrol={Car.Patrol} assisting={fleetD.Assisting} reason={driveReason} speed={Car.Pose.speed:F3} at {Car.Pose.x:F4},{Car.Pose.z:F4}");
            if(!Car.Patrol || Car.Pose.speed==0)recoveryFailures++;
        }
        static int recoveryFailures;
        void BrakeTap(string id,float rate)
        {
            Pick(id);Send("patrol",",\"active\":true");
            for(int i=0;i<125;i++)Step();
            float v=Car.Pose.speed;Check(v>10,"no initial patrol");
            Keys("b");Keys();Check(!Car.Patrol,"patrol takeover");
            int n=0;
            while(Car.Pose.speed>0 && n++<120){
                float v1=Car.Pose.speed;Step();
                Check(Abs(Car.Pose.speed-Max(0,v1-.05f*rate*3.6f))<.001f,"released brake rate "+id);
            }
            Check(!Car.Patrol && Car.Pose.speed==0 && n>=2,"incomplete tap "+id);
            var final=Car.Pose;Step();Check(Car.Pose.Equals(final),"creep after tap");
            Console.WriteLine($"E tap {id} initial={v:F3} km/h to zero rate={rate:F2} m/s² steps={n}");
        }
        void Pair(bool firstWest)
        {
            string first=firstWest?West:East, second=firstWest?East:West;
            Approach(first,.05f);Job(false,.05f);
            DriveDPose stationary=Car.Pose;
            Approach(second,.05f);Job(false,.05f);
            Check(fleetD.Find(first).Pose.Equals(stationary),"other handback moved");
            Check(westTask=="done" && eastTask=="done","joint order receipts");
            Trip(false);
            Check(fleetD.Find(first).Pose.Equals(stationary),"departure disturbed parked car");
            Pick(first);Trip(false);
            Place(Scout);Send("scan");
            Check(fleetD.Scanning,"rescan");
            Until(()=>!fleetD.Scanning,"rescan complete");
            Check(westTask=="done" && eastTask=="done","rescan discarded completion");
            Console.WriteLine("E paired work, parked handback, departures and rescan "+first+" -> "+second);
        }
        static void DriveETests()
        {
            new CarBridge().Session();
            new CarBridge().Ranges();
            new CarBridge().Survey();
            new CarBridge().BrakeTap(West,4.6f);
            new CarBridge().BrakeTap(East,5.8f);
            new CarBridge().BrakeTap(Scout,3.2f);
            foreach(float dt in new[]{.1f,1f/24,1f/60,1f/165})
                foreach(string id in new[]{West,East})new CarBridge().Complete(id,dt);
            new CarBridge{denyWet=true}.Complete(West,.05f,false);
            new CarBridge{denyError=true}.Complete(East,.05f,false);
            new CarBridge{denyFastener=true}.Complete(East,.05f,false);
            foreach(string op in new[]{"exit","off","source"})
            {
                new CarBridge().Abort(West,0,op);
                foreach(float t in new[]{14.5f,15.1f,16.65f,23.9f})new CarBridge().Abort(East,t,op);
            }
            new CarBridge().Departure();
            foreach(string id in new[]{West,East,Scout})
            {
                var q=new CarBridge();
                if(id==Scout)q.Place(id);else q.Complete(id,.05f);
                q.Trip(true);
            }
            foreach(string order in Orders)new CarBridge().Trio(order);
            new CarBridge().Pair(true);new CarBridge().Pair(false);
            foreach(string order in Orders)new CarBridge().Trio(order,true);
            Check(recoveryFailures==0,"unrecovered "+recoveryFailures);
            Console.WriteLine("E session, radar, orders, scan, cancellation, egress and patrol complete");
        }
    }
}
