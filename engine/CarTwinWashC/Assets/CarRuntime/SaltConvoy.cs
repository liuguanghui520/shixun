using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // Escorts take their local motion from DriveDFleet. They have no telemetry,
    // scene lights or commands. Only the driver owns a live dashboard.
    internal sealed class SaltConvoy
    {
        const string Pickup = "CAR_002", Cleaner = "CAR_001", Observer = "CAR_003";
        readonly Transform parent;
        readonly Material ground;
        readonly Escort[] fleet = new Escort[3];
        internal Transform FlowFPickup => fleet[0]?.VisibleBody;
        DriveDVehicle driver;
        DriveEVisual.Ride driverRide;
        bool fleetDynamics=true;
        static readonly int First = Shader.PropertyToID("_EscortA");
        static readonly int Second = Shader.PropertyToID("_EscortB");
        static readonly int Size = Shader.PropertyToID("_EscortSize");

        public SaltConvoy(Transform site, Material pavement)
        {
            parent = site;
            ground = pavement;
        }

        public static float Radius(string id) => id == Cleaner ? 175.4f : id == Observer ? 184.6f : 180f;
        public static float WheelBase(string id) => id == Cleaner ? 3.9f : id == Observer ? .512f : 3.085f;

        // Phase is an angle in radians. The metre offsets are measured on
        // each vehicle's own arc, so these poses remain seamless at 2 pi.
        public static Vector3 Pose(string id, float phase, out float yaw)
        {
            float r = Radius(id);
            float s = id == Cleaner ? -6.5f : id == Observer ? 3.9f : 0f;
            float t = phase + s/r;
            yaw = -90f + t*Rad2Deg;
            return new Vector3(-r*Sin(t), 0f, -r*Cos(t));
        }

        public void Select(string selected)
        {
            for (int i=0; i<3; i++)
            {
                string id = i==0 ? Pickup : i==1 ? Cleaner : Observer;
                if (id == selected)
                {
                    fleet[i]?.Remove();
                    fleet[i] = null;
                }
                else if (fleet[i] == null) fleet[i] = new Escort(parent, id);
            }
        }

        public void Move(float phase, float deltaPhase)
        {
            driverRide?.Park();
            driver=null;
            driverRide=null;
            foreach (var vehicle in fleet) vehicle?.Move(phase, deltaPhase);
        }

        public void Drive(DriveDFleet states)
        {
            if(driver!=states.Selected)
            {
                if(driverRide!=null)driverRide.Survey=-1;
                driver=states.Selected;
                driverRide=DriveEVisual.For(driver);
            }
            if(driverRide!=null)
                driverRide.Survey=states.Scanning && driver.Id==Observer?states.TaskProgress:-1;
            foreach(var escort in fleet)
                if(escort!=null)escort.Drive(states.Find(escort.Id));
        }

        public void Frame(string mode, Vector3 eye, Vector3 focus)
        {
            bool first = true;
            Vector4 sizes = Vector4.zero;
            // DrawNature follows PVVehicle.Animate. Share the accepted delta
            // including inspection freezes, not a second animation clock.
            if(driverRide!=null && mode!="work" && mode!="repair")fleetDynamics=driverRide.Dynamics;
            foreach (var vehicle in fleet)
            {
                if (vehicle == null) continue;
                if(vehicle.Independent && driverRide!=null)
                    vehicle.Body(driverRide.Delta,fleetDynamics);
                bool show = vehicle.Independent || mode != "repair" && mode != "work" && (mode != "normal" || !vehicle.Covers(eye, focus));
                vehicle.Show(show);
                if (!show) continue;
                ground.SetVector(first ? First : Second, vehicle.Footprint);
                if (first) { sizes.x=vehicle.Size.x; sizes.y=vehicle.Size.z; }
                else       { sizes.z=vehicle.Size.x; sizes.w=vehicle.Size.z; }
                first = false;
            }
            ground.SetVector(Size, sizes);
        }

        sealed class Escort
        {
            readonly string id;
            internal string Id => id;
            readonly Transform[] hubs=new Transform[2];
            readonly Quaternion[] hubRest=new Quaternion[2],ringSteer=new Quaternion[2];
            bool independent;
            internal bool Independent => independent;
            internal Transform VisibleBody => independent && go.activeSelf ? body : null;
            readonly GameObject go;
            readonly Transform root,body,steering,needle;
            readonly Quaternion steeringRest,needleRest;
            readonly DriveEVisual signals=new DriveEVisual(true);
            DriveDVehicle slot;
            DriveEVisual.Ride ride;
            int posedFrame=-1;
            readonly Transform[] wheels = new Transform[4];
            readonly Quaternion[] rest = new Quaternion[4];
            readonly float[] angles = new float[4], rollPerRadian = new float[4];
            readonly Bounds hull;
            public readonly Vector3 Size;
            public Vector4 Footprint { get; private set; }

            public Escort(Transform parent, string id)
            {
                this.id = id;
                bool truck = id == Cleaner, rover = id == Observer;
                string name = truck ? "Cleaner10" : rover ? "Observer07" : "Pickup02";
                go = new GameObject("Escort " + name);
                root = go.transform;
                root.SetParent(parent,false);
                body=new GameObject("SprungBody").transform;
                body.SetParent(root,false);
                var model=Object.Instantiate(Resources.Load<GameObject>("PV/"+name),body,false);
                model.name=name;
                Size = truck ? new Vector3(2.30f,3.95f,7.062f) :
                    rover ? new Vector3(.698f,1.074f,.990f) : new Vector3(1.92f,1.88f,5.28f);
                hull = new Bounds(new Vector3(0,Size.y*.5f,truck?.45f:0), Size + Vector3.one*.46f);

                // The imported pivot tree keeps callipers on their knuckles.
                // Determine rolling radius and half-track from the baked axles.
                float radius = Radius(id);
                foreach (var t in go.GetComponentsInChildren<Transform>(true))
                {
                    int i;
                    switch (t.name)
                    {
                        case "SteeringWheel": steering=t; steeringRest=t.localRotation; continue;
                        case "SpeedNeedle": needle=t; needleRest=t.localRotation; continue;
                        case "Wheel_FL": i=0; break;
                        case "Wheel_FR": i=1; break;
                        case "Wheel_RL": i=2; break;
                        case "Wheel_RR": i=3; break;
                        default: continue;
                    }
                    wheels[i]=t;
                    Transform hub = rover ? t : t.parent;
                    // Keep the axle centres on the same rigid frame as the
                    // selected rig. Only the sprung model may lean or dive.
                    hub.SetParent(root,true);
                    rest[i]=t.localRotation;
                    float path = radius - hub.localPosition.x;
                    if (!rover && i<2)
                    {
                        hubs[i]=hub;
                        hubRest[i]=hub.localRotation;
                        float baseLength = WheelBase(id);
                        hub.localRotation *= Quaternion.AngleAxis(Atan2(baseLength,path)*Rad2Deg,Vector3.up);
                        ringSteer[i]=hub.localRotation;
                        path = Sqrt(path*path + baseLength*baseLength);
                    }
                    rollPerRadian[i] = path*Rad2Deg / Max(.01f,hub.localPosition.y);
                }
                foreach (var part in go.GetComponentsInChildren<MeshRenderer>(true))
                {
                    if (part.gameObject.layer!=29) part.gameObject.layer=28;
                    var mat = part.sharedMaterial;
                    if (mat && mat.renderQueue>=3000) part.shadowCastingMode=ShadowCastingMode.Off;
                    part.receiveShadows=true;
                    var slots=part.sharedMaterials;
                    for(int k=0;k<slots.Length;k++)signals.Bind(part,k,slots[k]);
                }
                Move(0,0);
            }

            public void Move(float phase, float deltaPhase)
            {
                if(independent)
                {
                    independent=false;
                    ride?.Park();
                    slot=null;ride=null;posedFrame=-1;
                    signals.Restore();
                    body.localPosition=Vector3.zero;
                    body.localRotation=Quaternion.identity;
                    if(steering)steering.localRotation=steeringRest;
                    if(needle)needle.localRotation=needleRest;
                    for(int i=0;i<2;i++)if(hubs[i])hubs[i].localRotation=ringSteer[i];
                }
                Vector3 p=Pose(id,phase,out float yaw);
                root.SetPositionAndRotation(p,Quaternion.Euler(0,yaw,0));
                Footprint=new Vector4(p.x,p.z,Sin(yaw*Deg2Rad),Cos(yaw*Deg2Rad));
                if (deltaPhase==0) return;
                for (int i=0;i<4;i++)
                {
                    angles[i]=Repeat(angles[i]+deltaPhase*rollPerRadian[i],360f);
                    wheels[i].localRotation=rest[i]*Quaternion.AngleAxis(angles[i],Vector3.right);
                }
            }

            internal void Drive(DriveDVehicle car)
            {
                independent=true;
                if(slot!=car)
                {
                    slot=car;ride=DriveEVisual.For(car);
                    posedFrame=-1;
                }
                var p=car.Pose;
                root.SetPositionAndRotation(new Vector3(p.x,0,p.z),Quaternion.Euler(0,p.yaw,0));
                if(steering)steering.localRotation=steeringRest*Quaternion.AngleAxis(-p.steer*10.5f,Vector3.forward);
                if(needle)
                {
                    float dial=id==Cleaner?-256*Clamp01(Abs(p.speed)/40f):-250*Clamp01(Abs(p.speed)/240f);
                    needle.localRotation=needleRest*Quaternion.AngleAxis(dial,Vector3.forward);
                }
                Footprint=new Vector4(p.x,p.z,Sin(p.yaw*Deg2Rad),Cos(p.yaw*Deg2Rad));
                for(int i=0;i<4;i++)
                {
                    if(i<2 && hubs[i])
                        hubs[i].localRotation=hubRest[i]*Quaternion.AngleAxis(car.Hubs[i],Vector3.up);
                    angles[i]=car.Wheels[i];
                    wheels[i].localRotation=rest[i]*Quaternion.AngleAxis(angles[i],Vector3.right);
                }
            }

            internal void Body(float dt,bool dynamics)
            {
                if(ride==null || posedFrame==Time.frameCount)return;
                posedFrame=Time.frameCount;
                ride.Advance(slot,dt,dynamics);
                ride.Pose(body);
                signals.Lights(ride);
            }

            // Only normal orbit inspection may temporarily hide an obstructing
            // escort. Test the actual segment, not the infinite view ray.
            public bool Covers(Vector3 eye,Vector3 focus)
            {
                var origin=root.InverseTransformPoint(eye);
                var target=root.InverseTransformPoint(focus);
                var delta=target-origin;
                return hull.Contains(origin) ||
                    (hull.IntersectRay(new Ray(origin,delta),out float d) && d*d<delta.sqrMagnitude);
            }

            public void Show(bool active)
            {
                if (go.activeSelf!=active) go.SetActive(active);
            }

            public void Remove()
            {
                Show(false);
                Object.Destroy(go);
            }
        }
    }
}
