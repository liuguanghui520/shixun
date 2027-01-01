using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;
using static CarTwin.Runtime.Geometry;

namespace CarTwin.Runtime
{
    // Autumn uses its original stadium path. At the tower, the lead vehicle
    // integrates metres on its own lane, with a shared angle for the escorts.
    internal sealed class TestField
    {
        public const float Radius = 38f, Half = 62f;
        public const float Lap = 4*Half + Tau*Radius;
        const float Start = 2*Half - 32;
        readonly Transform car;
        readonly Transform site;
        readonly Material pavement,sky;
        readonly Camera camera;
        readonly Texture2D grain;
        readonly AutumnLand land;
        readonly AutumnForest forest;
        readonly GroveWind wind;
        readonly AutumnLeaves leaves;
        readonly SaltConvoy convoy;
        double angle;
        public float Phase => (float)angle;
        readonly float entry;
        static readonly int Pose = Shader.PropertyToID("_FieldCar");
        float wheelBase=3.085f;
        public void SetVehicle(string id)
        {
            wheelBase=SaltConvoy.WheelBase(id);
            if(Park==null)return;
            Park.Vehicle=id;
            convoy.Select(id);
        }
        float distance = Start, steer, kinematicSpeed, jointImpulse, jointAge = 10f;
        public float Metres { get; private set; }
        public float Heading { get; private set; }
        public bool Active => site.gameObject.activeSelf;
        internal bool HideUnderstorey {get;set;}
        public int DrawInstances => forest?.InstanceCount ?? Park?.Instances ?? 0;
        public int DrawCalls => forest?.DrawCalls ?? Park?.Calls ?? 0;
        public void SeekForReview(float metres)
        {
            if(Park!=null)
            {
                Metres=distance=metres;
                angle=Repeat(metres/SaltConvoy.Radius(Park.Vehicle),Tau);
                jointImpulse=0;
                jointAge=10;
                return;
            }
            distance=Repeat(entry+metres,Lap);
            Metres=metres;
            Point(distance,out _,out bool curve);
            steer=curve?Atan(wheelBase/Radius)*Rad2Deg:0;
            jointImpulse=0;
            jointAge=10;
        }

        public TestField(Transform root,Transform vehicle,Camera view,Texture2D contact,bool autumn)
        {
            camera=view;
            car=vehicle;
            site=Node(autumn?"Golden Autumn":"Solar tower",root,Vector3.zero);
            site.gameObject.SetActive(false);
            entry=autumn ? Lap*.5f-24 : Start;
            grain=Aggregate();
            if(autumn)
            {
                land=new AutumnLand(site,grain,contact);
                pavement=land.Road;
                forest=new AutumnForest();
                wind=new GroveWind();
                leaves=new AutumnLeaves(site);
                return;
            }
            pavement=new Material(Resources.Load<Material>("StationGround"));
            sky=new Material(Resources.Load<Material>("StationSky"));
            pavement.SetTexture("_NoiseTex",grain);
            pavement.SetTexture("_Contact",contact);
            sky.SetTexture("_NoiseTex",grain);

            // The cube is camera-centred in the vertex shader. Its far depth keeps
            // the real vehicle and ground in front, even in offscreen PNG exports.
            var backdrop = new Geometry();
            backdrop.Box(sky,Vector3.zero,Vector3.one*12000);
            var dome=backdrop.Bake("Sierra",site).GetComponent<MeshRenderer>();
            dome.gameObject.layer=26;
            dome.localBounds=new Bounds(Vector3.zero,Vector3.one*18000);
            dome.shadowCastingMode=ShadowCastingMode.Off;
            Park=new SolarPark(site,camera,pavement);
            convoy=new SaltConvoy(site,pavement);
        }
        internal SolarPark Park {get;}
        internal Transform FlowFPickup => convoy?.FlowFPickup;
        public bool Autumn => land!=null;
        public void RestartTrip()=>Metres=kinematicSpeed=0;
        internal void Drive(DriveDFleet fleet,bool lights,bool engineOn,bool service)
        {
            convoy.Drive(fleet);
            if(service)return;
            var pose=fleet.Selected.Pose;
            Heading=Repeat(pose.yaw,360f);
            car.SetPositionAndRotation(new Vector3(pose.x,0,pose.z),Quaternion.Euler(0,Heading,0));
            pavement.SetVector(Pose,new Vector4(pose.x,pose.z,Sin(Heading*Deg2Rad),Cos(Heading*Deg2Rad)));
            pavement.SetFloat("_Beams",lights?1:0);
            pavement.SetFloat("_TailGlow",lights?1f:(engineOn?.45f:0f));
        }
        public void RepairStop(Vector3 center,bool lights,bool engineOn)
        {
            Heading=270;
            car.SetPositionAndRotation(center,Quaternion.Euler(0,-90,0));
            pavement.SetVector(Pose,new Vector4(center.x,center.z,-1,0));
            pavement.SetFloat("_Beams",lights?1:0);
            pavement.SetFloat("_TailGlow",lights?1f:(engineOn?.45f:0f));
        }
        public void WashPosition(WashCLane lane,bool lights,bool engineOn)
        {
            Heading=Repeat(lane.Yaw,360f);
            var center=new Vector3(lane.X,0,lane.Z);
            car.SetPositionAndRotation(center,Quaternion.Euler(0,Heading,0));
            pavement.SetVector(Pose,new Vector4(lane.X,lane.Z,Sin(lane.Yaw*Deg2Rad),Cos(lane.Yaw*Deg2Rad)));
            pavement.SetFloat("_Beams",lights?1:0);
            pavement.SetFloat("_TailGlow",lights?1f:(engineOn?.45f:0f));
        }
        public void Dock()
        {
            if(Park==null)return;
            angle=0;
            distance=Metres=steer=kinematicSpeed=jointImpulse=0;
            jointAge=10f;
            convoy.Move(0,0);
        }
        static Texture2D Aggregate()
        {
            const int n=512;
            var tex=new Texture2D(n,n,TextureFormat.RGBA32,true,true) {
                name="Concrete aggregate",wrapMode=TextureWrapMode.Repeat,
                filterMode=FilterMode.Trilinear,anisoLevel=4
            };
            var values=new Color32[n*n];
            uint seed=1179;
            byte Next()
            {
                seed ^= seed<<13;
                seed ^= seed>>17;
                seed ^= seed<<5;
                return (byte)(seed>>24);
            }
            for(int i=0;i<values.Length;i++) values[i]=new Color32(Next(),Next(),Next(),Next());
            tex.SetPixels32(values);
            tex.Apply(true,true);
            return tex;
        }

        internal static Vector3 Point(float s,out float yaw,out bool bend)
        {
            float side=1;
            if(s>=Lap*.5f) { side=-1; s-=Lap*.5f; }
            bend=s>2*Half;
            float theta=bend?(s-2*Half)/Radius:0;
            yaw=theta*Rad2Deg+(side<0?180:0);
            return new Vector3(-side*Radius*Cos(theta),0,
                side*(bend?Half+Radius*Sin(theta):s-Half));
        }

        public void SetActive(bool field)
        {
            if(field==Active) return;
            site.gameObject.SetActive(field);
            Shader.SetGlobalFloat("_AutumnActive",field && land!=null?1:0);
            camera.farClipPlane=field?(Autumn?1300:9000):100;
            camera.nearClipPlane=field?.12f:.075f;
            Reset();
        }

        public void Suspend(bool hold)
        {
            // Temporarily use the soundstage without resetting lap distance.
            site.gameObject.SetActive(!hold);
            Shader.SetGlobalFloat("_AutumnActive",!hold && land!=null?1:0);
            camera.farClipPlane=hold?100:(Autumn?1300:9000);
            if(hold) car.SetPositionAndRotation(Vector3.zero,Quaternion.identity);
        }

        public void Reset()
        {
            distance=entry; Dock();
            Metres=steer=Heading=kinematicSpeed=jointImpulse=0;
            jointAge=10f;
            pavement.SetFloat("_TailGlow",0f);
            car.SetPositionAndRotation(Vector3.zero,Quaternion.identity);
        }

        public void Lighting(bool night)
        {
            if(land!=null) Shader.SetGlobalFloat("_AutumnNight",night?1:0);
            else Park.Lighting(night);
        }

        public void DrawNature(int tier,float speed,float dt)
        {
            if(!Active)return;
            if(Park!=null){
                float h=Park.Vehicle=="CAR_001"?1.8f:Park.Vehicle=="CAR_003"?.52f:.96f;
                convoy.Frame(Park.Mode,camera.transform.position,car.position+Vector3.up*h);
                Park.Draw(tier,car,speed);
                return;
            }
            wind.Tick(car.position,car.rotation,speed,tier);
            forest.Draw(camera,tier,HideUnderstorey);
            leaves.Tick(car.position,car.rotation,speed,dt,tier);
        }

        public float Limit(float speed,bool tour,float dt)
        {
            if(Park==null || !tour)return speed;
            return Min(speed,kinematicSpeed+dt*16);
        }
        public void Step(float speed,float dt,bool lights,bool engineOn,bool night,bool dynamics,PVVehicle model)
        {
            float prevDistance=distance;
            float travel=speed*dt/3.6f;
            Metres+=travel;
            float yaw,signedRadius;
            bool curve;
            Vector3 center;
            if(Park==null){
                signedRadius=Radius;
                distance=Repeat(distance+travel,Lap);
                center=Point(distance,out yaw,out curve);
            }else{
                signedRadius=SaltConvoy.Radius(Park.Vehicle);
                float delta=travel/signedRadius;
                angle=(angle+delta)%Tau;
                distance=Repeat(distance+travel,Tau*signedRadius);
                center=SaltConvoy.Pose(Park.Vehicle,Phase,out yaw);
                curve=true;
                convoy.Move(Phase,delta);
            }
            Heading=Repeat(yaw,360f);
            car.SetPositionAndRotation(center,Quaternion.Euler(0,Heading,0));
            if(land!=null) Shader.SetGlobalVector("_AutumnSubject",new Vector4(center.x,.72f,center.z,1));
            steer=MoveTowards(steer,curve?Atan(wheelBase/signedRadius)*Rad2Deg:0,dt*21);
            model.RouteSteer=steer;
            pavement.SetVector(Pose,new Vector4(center.x,center.z,Sin(yaw*Deg2Rad),Cos(yaw*Deg2Rad)));
            pavement.SetFloat("_Beams",lights?1:0);
            pavement.SetFloat("_TailGlow",lights?1f:(engineOn?.45f:0f));

            float longG=0f;
            if(dt>1e-4f)
            {
                float rate=speed>=kinematicSpeed?28f:44f;
                float nextKinSpeed=MoveTowards(kinematicSpeed,speed,dt*rate);
                longG=((nextKinSpeed-kinematicSpeed)/3.6f/dt)/9.81f;
                kinematicSpeed=nextKinSpeed;
                if(travel>0f && Floor(prevDistance/6f)!=Floor((prevDistance+travel)/6f))
                {
                    jointImpulse=.0012f*Clamp01(speed/60f);
                    jointAge=0f;
                }
                jointAge+=dt;
            }
            else
            {
                kinematicSpeed=speed;
            }
            float vMps=speed/3.6f;
            float latG=curve?(vMps*vMps)/(signedRadius*9.81f):0f;
            if(Abs(model.ManualSteer)>.01f && speed>.1f)
                latG+=(model.ManualSteer/15f)*.22f*Clamp01(speed/60f);
            float heaveOffset=jointAge<1.2f?jointImpulse*Exp(-jointAge/.18f)*Cos(jointAge*36f):0f;
            model.SetDynamics(dynamics,latG,longG,heaveOffset,night);
        }

        public void Dispose()
        {
            Shader.SetGlobalFloat("_AutumnActive",0);
            if(land==null) Object.Destroy(pavement);
            Park?.Dispose();
            Object.Destroy(site.gameObject);
            land?.Dispose();
            forest?.Dispose();
            wind?.Dispose();
            leaves?.Dispose();
            Object.Destroy(sky);
            Object.Destroy(grain);
        }
    }
}
