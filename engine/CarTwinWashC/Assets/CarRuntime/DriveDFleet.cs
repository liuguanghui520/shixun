using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed class DriveDFleet
    {
        internal readonly DriveDVehicle[] Cars={
            new DriveDVehicle("CAR_001"),new DriveDVehicle("CAR_002"),new DriveDVehicle("CAR_003")
        };
        internal DriveDVehicle Selected { get; private set; }
        internal bool Enabled { get; private set; }
        internal bool Armed { get; private set; }
        internal string FlowStep="";
        internal DriveDAlign Align { get; private set; }
        internal bool Waiting { get; private set; }
        internal bool Docking => Waiting || Align!=null;
        internal DriveDAlign Departure { get; private set; }
        internal bool Rejoining { get; private set; }
        internal bool Scanning { get; private set; }
        internal bool Assisting => Scanning || Departure!=null;
        const float SurveySeconds=3;
        float surveyTime;
        bool surveyAtRest;
        internal float TaskProgress => Scanning?Clamp01(surveyTime/SurveySeconds):(Departure?.Progress??0);
        // The display labels front/rear from this same signed speed.
        internal float Radar => DriveDPath.Clearance(Selected,Cars,Departure!=null);
        float throttle,turn;
        bool brake;
        double deadline;

        internal DriveDVehicle Find(string id) => id=="CAR_001"?Cars[0]:id=="CAR_002"?Cars[1]:Cars[2];
        internal void Bind(string id,bool selected)
        {
            var slot=Find(id);
            if(Selected!=slot || !Enabled || !Armed)Release(false);
            Selected=slot;
            Enabled=true;
            Armed=selected;
        }
        internal void End()
        {
            FlowStep="";
            Release(true);
            foreach(var c in Cars)c.Stop();
            Enabled=Armed=false;
        }
        internal void Release(bool all)
        {
            CancelAssist();
            ClearManual();
            if(all){Waiting=false;Align=null;}
            if(Selected!=null && (all || !Selected.Patrol && !Docking))Selected.Stop();
        }
        void ClearManual()
        {
            throttle=turn=0;
            brake=false;
            deadline=0;
        }
        internal void StopManual()
        {
            if(FlowStep=="" && Armed && !Docking && !Assisting && !Selected.Patrol)Release(false);
        }
        internal bool ResumePatrol()
        {
            if(!Selected.BeginPatrol())return false;
            ClearManual();
            return true;
        }
        internal void Input(bool w,bool a,bool s,bool d,bool hold,double now)
        {
            // A neutral key heartbeat is not a new driving intent. Never let
            // it cancel a survey, a departure or a background patrol.
            if(w || a || s || d || hold)
            {
                CancelAssist();
                Selected.TakeOver();
            }
            else if(Assisting || Selected.Patrol)return;
            throttle=(w?1:0)-(s?1:0);
            turn=(d?1:0)-(a?1:0);
            // A brief Space press (including touch down/up in one frame)
            // must still brake to rest. A new direction takes over at once.
            brake=hold || w && s || brake && !w && !a && !s && !d && Selected.Pose.speed!=0;
            deadline=(w || a || s || d || hold)?now+.45:0;
        }
        void CancelAssist()
        {
            Departure=null;
            Scanning=Rejoining=false;
            surveyTime=0;
            surveyAtRest=false;
        }
        internal void BeginSurvey()
        {
            Selected.TakeOver();
            throttle=turn=0;
            deadline=0;
            brake=Scanning=true;
            surveyTime=0;
            surveyAtRest=Selected.Pose.speed==0;
        }
        internal bool Surveyed(float dt)
        {
            if(!Scanning)return false;
            // Brake on the real wheel path. No scanning time is credited
            // before rest, or after an operator or telemetry interruption.
            if(Selected.Pose.speed!=0){surveyAtRest=false;surveyTime=0;return false;}
            if(!surveyAtRest){surveyAtRest=true;return false;}
            surveyTime+=Clamp(dt,0,.1f);
            return surveyTime>=SurveySeconds;
        }
        internal string Depart(UnityEngine.Vector3 west,bool rejoin)
        {
            var path=new DriveDAlign(Selected.Id,Selected.Pose,west,rejoin);
            if(!path.Valid)return "route";
            if(!Vacant(path))return "occupied";
            Release(false);
            Departure=path;
            Rejoining=rejoin;
            return "";
        }
        internal string HandBack()
        {
            bool merge=Rejoining;
            Release(false);
            return merge && !Selected.BeginPatrol()?"route":"";
        }
        bool Vacant(DriveDAlign action)
        {
            // The copy shares immutable geometry, never the live cursor.
            var path=action.Preview();
            var sample=Selected.Pose;
            while(path.Progress<1)
            {
                path.Step(ref sample,.04f);
                if(Selected.BlockedBy(sample,Cars,.32f))return false;
            }
            return true;
        }
        internal void BeginDock()
        {
            Selected.TakeOver();
            throttle=turn=0;
            deadline=0;
            brake=Waiting=true;
        }
        internal string Plan(UnityEngine.Vector3 target)
        {
            var action=new DriveDAlign(Selected.Id,Selected.Pose,target,Cars[0].Pose);
            if(!action.Valid){Release(true);return "approach";}
            if(!Vacant(action)){Release(true);return "occupied";}
            var sample=Selected.Pose;
            sample.x=target.x;sample.z=target.z;sample.yaw=target.y;
            // Also reserve the physical stowed vehicle's travel during
            // the job, including the pickup arrival and both wash lanes.
            bool wash=Selected.Id=="CAR_001";
            for(int k=0;k<=48;k++)
            {
                if(wash)
                {
                    sample.x=target.x-1.10f+k*.09f;
                    sample.z=target.z;
                    sample.yaw=-90;
                }
                else sample.x=target.x-k*.175f;
                if(Selected.BlockedBy(sample,Cars,.45f))
                {Release(true);return "occupied";}
            }
            Align=action;
            brake=Waiting=false;
            return "";
        }

        // Only release a stationary automatic departure after the preceding
        // car has merged. Fast cars must not close the gap at the Y junction.
        internal bool WaitAtGate(DriveDVehicle car)
        {
            var p=car.Pose;
            if(!car.Patrol || car.Phase!="join" || p.speed!=0 || Abs(p.x)>9 ||
               p.z<=-42 || p.z>=-21 || Cos(p.yaw*Deg2Rad)>-.75f)return false;
            foreach(var other in Cars)
            {
                if(other==car || !other.Patrol || other.Phase!="join" && other.Phase!="outbound")continue;
                var q=other.Pose;
                if(Abs(q.x)>10 || q.z < -70 || q.z>=-21 || Cos(q.yaw*Deg2Rad)>-.6f)continue;
                if(q.z<p.z || q.z==p.z && (q.speed>0 || string.CompareOrdinal(other.Id,car.Id)<0))return true;
            }
            return false;
        }
        internal void Update(float dt,double now,bool job)
        {
            if(deadline>0 && now>=deadline)StopManual();
            if(brake && deadline==0 && !Docking && !Scanning && Selected.Pose.speed==0)brake=false;
            foreach(var car in Cars)
            {
                if(WaitAtGate(car))continue;
                if(car!=Selected)
                {
                    if(car.Patrol)car.Tick(0,0,false,dt,null,Cars);
                }
                else if(!job && (Armed || car.Patrol))
                    car.Tick(throttle,turn,brake,dt,Align??Departure,Cars,Departure!=null);
            }
        }
        internal bool ClearRepair
        {
            get
            {
                if(Docking && Selected.Id=="CAR_002")return true;
                foreach(var car in Cars)
                {
                    var p=car.Pose;
                    if(p.x>=19 && p.x<=38 && p.z>=-349.7f && p.z<=-333)return true;
                }
                return false;
            }
        }

        internal float Distance(UnityEngine.Vector3 target,out float dx,out float dz)
        {
            var p=Selected.Pose;
            dx=dz=0;
            if(Selected.Id=="CAR_003")return -1;
            dx=Clamp(p.x,-5,5)-p.x;
            dz=Clamp(p.z,-355,-342)-p.z;
            float nearest=Sqrt(dx*dx+dz*dz);
            float x=target.x-p.x,z=target.z-p.z;
            float distance=Sqrt(x*x+z*z);
            if(distance-4>=nearest)return nearest;
            float reach=Max(0,distance-4);
            float factor=reach/Max(.001f,distance);
            dx=x*factor;dz=z*factor;
            return reach;
        }
    }
}
