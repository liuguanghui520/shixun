// Managed integration probe. The actual bridge, route, vehicle slots, wash
// clock and docking solver are compiled from CarTwinWashC on every run.
// Below are headless adapters for the frame clock and scene objects only.
using System;
using UnityEngine;
using static System.Math;
namespace CarTwin.Runtime
{
    static class Time { public static int frameCount; public static double unscaledTimeAsDouble,realtimeSinceStartupAsDouble; }
    static class JsonUtility { public static string ToJson(object value)=>""; }
    sealed class Telemetry {
        internal string vehicleId,source="sim",view="orbit";
        internal bool online=true,engine=true,leftDoor,rightDoor,headlight;
        internal float speed;
        internal Telemetry ForTour()=>(Telemetry)MemberwiseClone();
    }
    static class ServiceRig {
        internal static Vector3 Stop=>DriveDSite.Repair+new Vector3(-1.42f,0,-1.9f);
    }
    sealed class Actor {
        internal bool ReadyToDrive=true,HasWashTool=true;
        internal float ArmActual,ManualSteer,RouteSteer;
        internal DriveDVehicle DriveSlot;
        internal void SelectWash(bool value){}
        internal void ObserveDriveD(float dt){}
        internal void SetDynamics(bool a,float b,float c,float d,bool e){}
        internal void EndWashC(){}
    }
    sealed class Stand {
        internal bool DriveDStations,DriveDRepairClearance,WashClearance,WashGlint;
        internal string Mode="normal";
        internal Stand Wash=>this;
        internal void Frame(params object[] args){}
        internal void Reset(){}
    }
    sealed class Road {
        internal Vector3 position,eulerAngles;
        internal void Dock(){}
        internal void WashPosition(WashCLane lane,bool a,bool b){
            position=new Vector3(lane.X,0,lane.Z);
            eulerAngles=new Vector3(0,lane.Yaw,0);
        }
        internal void Drive(DriveDFleet fleet,bool a,bool b,bool locked){
            if(locked)return;
            var p=fleet.Selected.Pose;
            position=new Vector3(p.x,0,p.z);
            eulerAngles=new Vector3(0,p.yaw,0);
        }
    }
    sealed class Dummy {
        internal bool aerial,tour,playing;
        internal float time;
        internal int Tier,stage;
        internal void Show(Telemetry s){}
    }
    public sealed partial class CarBridge
    {
        readonly Dummy scene=new Dummy(),job=new Dummy(),picture=new Dummy(),instruments=new Dummy();
        readonly Stand Site=new Stand();
        readonly Road track=new Road();
        readonly Actor vehicle=new Actor();
        readonly WashCControl washing=new WashCControl();
        Road vehicleRoot=>track;
        bool AtWash=>Site.Mode=="work";
        bool InRepair=>Site.Mode=="repair";
        bool SafeWash=>AtWash && state.engine && !state.leftDoor && !state.rightDoor;
        bool AllowedRepair()=>state.vehicleId=="CAR_002" && state.engine && !state.leftDoor && !state.rightDoor;
        bool Simulation(Telemetry value)=>value.source=="sim" || value.source=="local";
        bool opening,inspecting,washOwned,pvRearLeft,pvRearRight,pvTail,pvBrush,VisualNight,contactC,sprayingC;
        int currentShot;
        bool brushPivot=true;
        float pvArm,sweep,lift,scale,reportIn;
        Vector3 BrushCenter,BrushAxis;
        string pendingWashView;
        Telemetry displayed,state;
        void SetDriveDCamera(){}
        void PresentTelemetry(){}
        void SetView(string preset){}
        void StowEquipment(){}
        void ReportWash(string reason=""){}
        void StartRepair(){job.time=0;job.playing=true;}
        void Apply(string id,bool engine=true,bool left=false,bool right=false,string source="sim",bool online=true,float speed=0)
        {
            bool swap=state!=null && state.vehicleId!=id;
            var v=new Telemetry {vehicleId=id,engine=engine,leftDoor=left,rightDoor=right,source=source,online=online,speed=speed};
            AcceptDriveD(v);
            state=v;
            if(DrivingD && swap)BindDriveD(false);
            if(DrivingD)PresentDriveD();
        }
        void Send(string op,string extra="",string id=null) =>
            SetDriveD("{\"vehicleId\":\""+(id??state.vehicleId)+"\",\"op\":\""+op+"\""+extra+"}");
        void Pick(string id){Apply(id);Send("select");Check(DrivingD && fleetD.Armed,"select "+id);}
        void Keys(string held="")
        {
            string flags="";
            foreach(string name in new[]{"w","a","s","d","brake"})
                flags+=",\""+name+"\":"+(held.Contains(name=="brake"?"b":name)?"true":"false");
            Send("keys",flags);
        }
        DriveDVehicle Car=>fleetD.Selected;
        void Step(float dt=.05f)
        {
            Time.unscaledTimeAsDouble+=dt;
            Time.realtimeSinceStartupAsDouble+=dt;
            Time.frameCount++;
            TickDriveD(dt,true);
            if(DriveDWash)
            {
                washing.Tick(dt);
                track.WashPosition(new WashCLane(washing.Current),false,true);
                vehicle.ArmActual=washing.Current.arm;
            }
            if(InRepair)
            {
                TickDriveDRepair(dt);
                float u=Min(1,job.time/4.65f);
                float d=8.4f*u*u*u*(10+u*(-15+6*u));
                track.position=ServiceRig.Stop+new Vector3(8.4f-d,0,0);
                track.eulerAngles=new Vector3(0,-90,0);
            }
            FinishDriveD(dt);
        }
        void Until(Func<bool> ok,string name,int n=5000,float dt=.05f)
        {
            while(n-->0 && !ok())Step(dt);
            Check(ok(),name+" "+driveReason+" @"+Car.Pose.x+","+Car.Pose.z);
        }
        static int passed;
        static void Check(bool value,string message)
        {
            if(!value)throw new InvalidOperationException(message);
            passed++;
        }
        void Approach(string id,float dt)
        {
            Pick(id);
            for(int k=0;Car.Pose.z>-349 && k*dt<120;k++)
            {
                if(k%Max(1,(int)(.1f/dt))==0)Keys("w");
                Step(dt);
            }
            Check(Car.Pose.z<=-349,"straight approach blocked "+id+" z"+Car.Pose.z);
            Check(!DriveDCanUse(DriveDRange(out _,out _)),"approach limit");
            Keys("b");Keys();Step(dt);
            Console.WriteLine($"{id} approach dt={dt:F5} x={Car.Pose.x:F4} z={Car.Pose.z:F4}");
            Check(DriveDCanUse(DriveDRange(out _,out _)),"cannot interact");
        }
        void Job(bool abort,float dt)
        {
            string id=state.vehicleId;
            Send("interact");
            Until(()=>DriveDJob,id+" alignment",5000,dt);
            var goal=DriveDTarget(id);
            Check(Abs(Car.Pose.x-goal.x)<.03f && Abs(Car.Pose.z-goal.z)<.03f,"job handoff");
            Until(()=>DriveDJobProgress>.20f,"job running",5000,dt);
            Send("pause",",\"active\":true");
            float t=DriveDJobProgress,repairClock=job.time,washClock=washing.PhaseT;
            Step(dt);Step(dt);Step(dt);
            Check(DriveDJobPaused && job.time==repairClock && washing.PhaseT==washClock &&
                  Abs(DriveDJobProgress-t)<1e-7,"pause");
            Send("pause",",\"active\":false");
            if(abort)Send("exit");
            Until(()=>!DriveDJob,"return to driving",16000,dt);
            Check(DrivingD && !fleetD.Docking && Car.Pose.speed==0 && Site.Mode=="normal","return");
            var before=Car.Pose;
            Step(dt);
            Check(Abs(Car.Pose.x-before.x)+Abs(Car.Pose.z-before.z)<.001f,"teleport");
            Console.WriteLine($"{id} handback abort={abort} at {Car.Pose.x:F4} {Car.Pose.z:F4}");
        }
        void Workflow(bool bypass,float dt)
        {
            Approach("CAR_001",dt);
            Job(false,dt);
            if(!bypass)
            {
                for(int i=0;Car.Pose.x>-18 && i*dt<12;i++)
                {
                    if(i%Max(1,(int)(.1f/dt))==0)Keys("w");
                    Step(dt);
                }
                Keys("b");Step(dt);
                Check(Car.Pose.x<=-18,"westward blocked");
            }
            var truck=Car.Pose;
            Approach("CAR_002",dt);
            Job(!bypass,dt);
            Check(fleetD.Cars[0].Pose.Equals(truck),"parked truck moved");
            Pick("CAR_003");
            Car.Pose=new DriveDPose{x=0,z=-350,yaw=180};
            Send("interact");Step(dt);
            Check(!fleetD.Docking && !DriveDJob && DriveDRange(out _,out _)==-1,"observer work");
        }
        void Cases()
        {
            const string a="CAR_001",b="CAR_002",c="CAR_003";
            Pick(a);
            var stash=Car.Pose;
            Send("keys",",\"w\":true",a);
            Send("keys",",\"w\":true,\"a\":false,\"s\":false,\"d\":false,\"brake\":false",c);
            Step();
            Check(Car.Pose.Equals(stash),"malformed or stale recipient");
            Keys("w");Step();
            Check(Car.WheelDegrees>0,"wheel advance");
            Apply(a,speed:119);
            Check(state.speed==0 && Car.Pose.speed<2,"SSE speed override");
            for(int i=0;i<10;i++)Step();
            Check(Car.Pose.speed==0,"heartbeat timeout");
            Keys("s");Step();
            Check(Car.Pose.speed<0,"reverse speed");
            Send("stop");Check(Car.Pose.speed==0,"blur stop");
            foreach(int lockId in new[]{0,1,2})
            {
                Apply(a,lockId!=0,lockId==1,lockId==2);
                var p=Car.Pose;
                Keys("w");Step();
                Check(Car.Pose.Equals(p),"interlock "+lockId);
            }
            Apply(a);
            Send("patrol",",\"active\":true");
            Check(Car.Patrol,"start patrol");
            Pick(b);
            var held=Car.Pose;
            for(int i=0;i<30;i++)Step();
            Check(fleetD.Cars[0].Pose.speed>0 && Car.Pose.Equals(held),"switch patrol");
            Pick(a);
            Keys("w");Step();Check(!Car.Patrol && Car.Pose.speed>0,"manual override");
            Send("patrol",",\"active\":true");Check(Car.Patrol,"resume patrol");
            Keys("b");Step();Check(!Car.Patrol && Car.Pose.speed==0,"brake override");
            Apply(a,source:"replay");Send("select");
            Check(!DrivingD,"replay");
            Apply(a,source:"local",online:false);Send("select");
            Check(!DrivingD,"local");
            Apply(a,online:false);Send("select");Check(!DrivingD,"offline sim");
            Pick(b);
            Car.Pose=new DriveDPose{z=-350,yaw=180};
            fleetD.Cars[0].Pose=new DriveDPose{x=27.1f,z=-342.55f,yaw=-90};
            var pos=Car.Pose;Send("interact");Step();
            Check(!fleetD.Docking && !DriveDJob && driveReason=="occupied" && Car.Pose.Equals(pos),"occupied");
            fleetD.Cars[0].Pose=DriveDPath.Spawn(a);
            Send("interact");Step();Step();
            Check(fleetD.Docking,"begin position");
            Send("exit");var handback=Car.Pose;Step();
            Check(!fleetD.Docking && Car.Pose.x==handback.x && Car.Pose.z==handback.z,"exit approach");
            Car.Pose=new DriveDPose{z=-350,yaw=180};
            Send("interact");Step();Step();
            fleetD.Cars[0].Pose=Car.Pose;
            Step();
            Check(!fleetD.Docking && driveReason=="occupied","dynamic obstruction");
            Pick(a);Car.Pose=new DriveDPose{z=-350,yaw=180};
            fleetD.Cars[1].Pose=DriveDPath.Spawn(b);
            Job(true,.05f);
            Send("off");
            Check(!DrivingD && !Site.DriveDStations,"off");
        }
        void LoopAndStop(string id)
        {
            Pick(id);Send("patrol",",\"active\":true");
            Until(()=>Car.Laps>=1,"lap "+id,24000,.1f);
            Check(Car.Metres>1000,"lap distance");
            Console.WriteLine($"{id} lap={Car.Laps} s={Car.Metres:F2} m");
            var other=id=="CAR_003"?fleetD.Cars[0]:fleetD.Cars[2];
            other.Pose=Car.Pose;
            var held=Car.Pose;double metres=Car.Metres,turns=Car.WheelDegrees;
            for(int i=0;i<8;i++)Step();
            Check(Car.Patrol && Car.Pose.speed==0 && Car.Pose.x==held.x && Car.Pose.z==held.z &&
                Car.WheelDegrees==turns && Car.Metres==metres,"patrol rejection");
            other.Pose=DriveDPath.Spawn(other.Id);
            Step();
            Check(Car.Patrol && Car.Pose.speed>0 && Car.Pose.speed<1,"patrol release");
        }
        void Concurrent()
        {
            foreach(var id in new[]{"CAR_001","CAR_002","CAR_003"})
            {
                Pick(id);
                Send("patrol",",\"active\":true");
                for(int i=0;i<25;i++)Step();
            }
            int count=0;
            for(int i=0;i<12000;i++)
            {
                Step();
                foreach(var c in fleetD.Cars)
                {
                    if(c.BlockedBy(c.Pose,fleetD.Cars,0))throw new Exception("cross-car overlap");
                    if(c.Obstructed)count++;
                }
            }
            Console.WriteLine("Concurrent 600s blocked frames="+count);
            foreach(var c in fleetD.Cars)
            {
                Console.WriteLine($"  {c.Id} {c.Laps} at {c.Pose.x:F1} {c.Pose.z:F1} {c.Phase} s={c.Metres:F1} v={c.Pose.speed:F1}");
            }
            foreach(var c in fleetD.Cars)Check(c.Patrol && c.Laps>=1,"parallel route "+c.Id);
        }
        void Protocol()
        {
            string basic="{\"vehicleId\":\"CAR_001\",\"op\":\"select\"}";
            foreach(string bad in new[]{null,"",basic.Replace("001","005"),basic.Replace("select","enable"),
                    basic.Replace("select","keys"),basic.Replace("select","patrol"),
                    basic.Replace("select","pause"),basic.Replace("}"," , }"),
                    basic.Replace("}",",\"w\":true}"),basic.Replace("}",",\"op\":\"exit\"}"),
                    basic.Replace("}",",\"active\":\"true\"}"),basic+basic,
                    basic.Replace("}",",\"speed\":1}"),basic.PadRight(257)})
                Check(DriveDRequest.Parse(bad)==null,"invalid command was accepted");
            Pick("CAR_001");
            foreach(string source in new[]{"sim","device","local","replay"})
            {
                Apply("CAR_001",source:source);Send("select");
                Check(DrivingD==(source=="sim"),"source");
            }
            Pick("CAR_002");
            Keys("w");Step();
            var old=Car;
            Apply("CAR_003");
            Keys("w");Step();
            Check(!fleetD.Armed && old.Pose.speed==0 && Car.Metres==0,"unarmed swap");
            Send("select");Keys("w");Step();
            Check(Car.Metres>0,"armed swap");
            Send("off");Keys("w");
            Check(!DrivingD,"late key");
        }
        static void Main()
        {
            new CarBridge().Protocol();
            new CarBridge().Cases();
            foreach(var id in new[]{"CAR_001","CAR_002","CAR_003"})new CarBridge().LoopAndStop(id);
            foreach(float dt in new[]{.1f,1f/24,1f/60,1f/165})
                foreach(bool bypass in new[]{true,false})new CarBridge().Workflow(bypass,dt);
            new CarBridge().Concurrent();
            Traffic();
            Console.WriteLine($"PASS {passed} assertions in {Time.frameCount} managed frame steps");
        }
    }
}
