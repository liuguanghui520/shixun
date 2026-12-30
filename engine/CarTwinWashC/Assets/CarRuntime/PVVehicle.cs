using System;
using System.Collections.Generic;
using System.IO;
using UnityEngine;
using static UnityEngine.Mathf;
using Object = UnityEngine.Object;

namespace CarTwin.Runtime
{
    // The imported hierarchy is in Unity metres (+Z forward). Never convert
    // the baked quaternions a second time or apply a delta to a previous pose.
    internal sealed class PVVehicle : IVehicleView, IDisposable
    {
        readonly struct Pivot
        {
            readonly Transform node;
            readonly Quaternion rest;
            public Pivot(Transform t) { node=t; rest=t.localRotation; }
            public void Turn(Vector3 axis,float angle)
            {
                if(node) node.localRotation=rest*Quaternion.AngleAxis(angle,axis);
            }
        }

        enum Stroke { Ordinary, Lift, Crowd }

        sealed class Track
        {
            public Transform target;
            public Vector3[] positions;
            public Quaternion[] rotations;

            public Stroke stroke;
            public void Sample(float sample)
            {
                int i=Min(FloorToInt(sample),WashSamples-2);
                float f=sample-i;
                if(positions!=null)
                    target.localPosition=Vector3.LerpUnclamped(positions[i],positions[i+1],f);
                else
                    target.localRotation=Quaternion.SlerpUnclamped(rotations[i],rotations[i+1],f);
            }
        }

        const int WashSamples=101;
        static float Number(float x) => float.IsNaN(x) || float.IsInfinity(x) ? 0f : x;
        static float ReadNumber(BinaryReader reader)
        {
            float x=reader.ReadSingle();
            if(float.IsNaN(x) || float.IsInfinity(x))
                throw new InvalidDataException("Non-finite wash key");
            return x;
        }

        static Track[] ReadWash(Dictionary<string,Transform> nodes)
        {
            var asset=Resources.Load<TextAsset>("PV/WashMotion");
            if(!asset) throw new InvalidDataException("Missing PV/WashMotion.bytes");
            using(var reader=new BinaryReader(new MemoryStream(asset.bytes,false)))
            {
                int count=reader.ReadInt32(), samples=reader.ReadInt32();
                if(count<1 || count>32 || samples!=WashSamples)
                    throw new InvalidDataException("Invalid wash track count or sample count");
                var paths=new HashSet<string>();
                var result=new Track[count];
                for(int k=0;k<count;k++)
                {
                    string name=reader.ReadString();
                    byte type=reader.ReadByte();
                    if(type>1 || !name.StartsWith("PV10_",StringComparison.Ordinal) ||
                       !nodes.TryGetValue(name,out var target) || !paths.Add(name+":"+type))
                        throw new InvalidDataException("Invalid wash channel "+name);
                    var track=result[k]=new Track {target=target};
                    if(type==0)
                    {
                        track.positions=new Vector3[samples];
                        for(int j=0;j<samples;j++)
                            track.positions[j]=new Vector3(ReadNumber(reader),ReadNumber(reader),ReadNumber(reader));
                    }
                    else
                    {
                        // Keep each cylinder on its own linkage clock. Wrist, cassette,
                        // telescope and roller always follow the original clock.
                        switch(name)
                        {
                            case "PV10_Elevation": case "PV10_Leveller":
                            case "PV10_Lift_Barrel": case "PV10_Lift_Piston":
                                track.stroke=Stroke.Lift; break;
                            case "PV10_Upper_Pitch": case "PV10_Crowd_Barrel": case "PV10_Crowd_Piston":
                                track.stroke=Stroke.Crowd; break;
                        }
                        track.rotations=new Quaternion[samples];
                        for(int j=0;j<samples;j++)
                        {
                            var q=new Quaternion(ReadNumber(reader),ReadNumber(reader),
                                ReadNumber(reader),ReadNumber(reader));
                            float norm=Quaternion.Dot(q,q);
                            if(norm<.9f || norm>1.1f)
                                throw new InvalidDataException("Invalid wash rotation "+name);
                            track.rotations[j]=q.normalized;
                        }
                    }
                }
                if(reader.BaseStream.Position!=reader.BaseStream.Length ||
                   !paths.Contains("PV10_Slide:0") || !paths.Contains("PV10_Telescope:0") ||
                   !paths.Contains("PV10_Elevation:1") || !paths.Contains("PV10_Tilt:1"))
                    throw new InvalidDataException("Incomplete wash animation");
                return result;
            }
        }

        static readonly int BaseColor=Shader.PropertyToID("_BaseColor");
        static readonly int Emission=Shader.PropertyToID("_EmissionColor");
        internal enum Lamp { Head, Tail, Display, Marker, Warning, Status, Prism }

        internal sealed class Emitter
        {
            public readonly Material material;
            readonly Lamp kind;
            readonly Color on,off,glow;
            readonly bool hasColor,hasEmission;

            public Emitter(Material source,Lamp role,bool own=true)
            {
                kind=role;
                // The driver owns the live material. An escort only borrows
                // the source colours and writes its renderer-local block.
                if(own)material=new Material(source) {name=source.name};
                hasColor=source.HasProperty(BaseColor);
                hasEmission=source.HasProperty(Emission);
                on=hasColor ? source.GetColor(BaseColor) : Color.white;
                glow=hasEmission ? source.GetColor(Emission) : Color.black;
                if(own && hasEmission) material.EnableKeyword("_EMISSION");
                if(role==Lamp.Head)
                {
                    off=new Color(.235f,.274f,.307f,on.a);
                    if(glow.maxColorComponent<.02f) glow=new Color(2.5f,3.25f,4.3f);
                }
                else if(role==Lamp.Tail)
                {
                    off=on*.39f;
                    if(glow.maxColorComponent<.02f) glow=new Color(1.55f,.02f,.015f);
                }
                else
                {
                    off=on*(role==Lamp.Display?.18f:.52f);
                    if(glow.maxColorComponent<.001f) glow=on*.5f;
                }
                off.a=on.a;
            }

            public void Drive(bool head,bool engine,float power,bool working,
                              bool brake,bool beacon,MaterialPropertyBlock block=null)
            {
                float value;
                switch(kind)
                {
                    case Lamp.Head: value=head?power:0; break;
                    case Lamp.Tail: value=head?power:(engine?.38f:0); break;
                    case Lamp.Prism:
                    case Lamp.Marker: value=head?power:0; break;
                    case Lamp.Warning: value=engine && working?1:0; break;
                    default: value=engine?1:0; break;
                }
                bool stop=brake && kind==Lamp.Tail,warning=beacon && kind==Lamp.Prism;
                Color color=Color.LerpUnclamped(off,on,stop || warning?1f:value);
                Color light=glow*(stop?2.35f:warning?1.95f:value);
                if(block!=null)
                {
                    if(hasColor)block.SetColor(BaseColor,color);
                    // _EmissionColor is already in linear HDR from the
                    // source. A property-block colour would convert it again.
                    if(hasEmission)block.SetVector(Emission,light);
                }
                else if(material)
                {
                    if(hasColor)material.SetColor(BaseColor,color);
                    if(hasEmission)material.SetColor(Emission,light);
                }
            }
        }

        internal static bool LampKind(string name,out Lamp role)
        {
            switch(name)
            {
                case "Light_Head_On": role=Lamp.Head; return true;
                case "Light_Tail_On": role=Lamp.Tail; return true;
                case "Display_On":
                case "PV10_Cabin_LCD":
                case "PV10_Cabin_Readout": role=Lamp.Display; return true;
                case "Amber_Marker": role=Lamp.Marker; return true;
                case "Observer_Amber_Prism": role=Lamp.Prism; return true;
                case "Warning_LED": role=Lamp.Warning; return true;
                case "Observer_Status_LED": role=Lamp.Status; return true;
                default: role=default; return false;
            }
        }

        readonly List<Emitter> emitters=new List<Emitter>();
        readonly Light[] beams=new Light[2], spills=new Light[2];
        readonly bool cleaner,observer;
        readonly Transform rig,body,roller,sensorPivot;
        readonly Pivot steering,needle,tailgate,panAxis,tiltAxis;
        readonly Pivot[] doors=new Pivot[4], wheels=new Pivot[4], knuckles=new Pivot[2];
        readonly float[] openings=new float[4], angles=new float[4];
        readonly float radius,wheelbase,steerLimit;
        readonly Vector3 rollCenter;
        readonly Track[] tracks;
        readonly WashCMechanism washTool;
        WashCControl service;
        WashCLane previousLane;
        readonly double[] laneDegrees=new double[4];
        readonly float[] laneOrigin=new float[4];
        internal double WashWheelDegrees => .5*(laneDegrees[2]+laneDegrees[3]);
        internal bool HasWashTool => cleaner && tracks!=null && washTool!=null && !disposed;
        Quaternion rollerBase;
        bool disposed,online=true,engine,headlight,night,woodland,working;
        bool leftRear,rightRear,gate,brush;
        float armGoal,arm,spin,panGoal,pan,tiltGoal,tilt,gateOpen;
        float lightPower=1f,steer,previousHeading;
        float roll,pitch,heave,rollGoal,pitchGoal,heaveGoal;

        public Transform SprungBody => body;
        public bool Flap; // Legacy SetRS payload. The three PV bodies have no flap.
        public float ManualSteer,RouteSteer;
        readonly DriveEVisual signals=new DriveEVisual(false);
        DriveDVehicle slot;
        DriveEVisual.Ride ride;
        bool driveDynamics,braking,beacon,surveyReturn;
        internal DriveDVehicle DriveSlot
        {
            get => slot;
            set
            {
                if(value==slot)return;
                signals.Restore();
                if(value==null)ride?.Park();
                slot=value;
                ride=DriveEVisual.For(value);
                roll=pitch=heave=rollGoal=pitchGoal=heaveGoal=0;
                body.localPosition=Vector3.zero;
                body.localRotation=Quaternion.identity;
                DriveLamps();
            }
        }
        internal void ObserveDriveD(float dt)
        {
            if(slot==null)return;
            slot.Observe(angles,steer,dt);
            // Wash/repair travel is measured after Animate. Never feed it
            // back into suspension or turn the service hubs a second time.
            ride.Lock();
            if(service==null || !service.Paused)ride.Direction(slot.Pose.speed);
            DriveLamps();
        }

        void DriveLamps()
        {
            bool stop=ride!=null && ride.Braking;
            bool amber=ride!=null && ride.Beacon;
            if(braking!=stop || beacon!=amber)
            {
                braking=stop;beacon=amber;
                UpdateLights();
            }
            if(ride!=null)signals.Lights(ride);
        }
        public bool ReadyToDrive => arm==0f && gateOpen==0f &&
            openings[0]==0f && openings[1]==0f && openings[2]==0f && openings[3]==0f;

        static Transform Child(Transform parent,string name,Vector3 position)
        {
            var t=new GameObject(name).transform;
            t.SetParent(parent,false);
            t.localPosition=position;
            return t;
        }

        public PVVehicle(Transform root,string vehicleId)
        {
            cleaner=vehicleId=="CAR_001";
            observer=vehicleId=="CAR_003";
            string key=cleaner?"Cleaner10":observer?"Observer07":"Pickup02";
            radius=cleaner?.58975f:observer?.168f:.38815f;
            wheelbase=cleaner?3.9f:observer?.512f:3.085f;
            steerLimit=cleaner?18f:observer?30f:22f;
            rollCenter=Vector3.up*radius;
            previousHeading=root.eulerAngles.y;
            var prefab=Resources.Load<GameObject>("PV/"+key);
            if(!prefab) throw new InvalidOperationException("Missing PV/"+key+" prefab");

            // This owned rig also contains the unsprung nodes, so a switch can
            // hide and destroy the entire old instance without touching root.
            rig=Child(root,key+" Rig",Vector3.zero);
            try
            {
                body=Child(rig,"SprungBody",Vector3.zero);
                var model=Object.Instantiate(prefab,body,false);
                model.name=key;
                var nodes=new Dictionary<string,Transform>(StringComparer.Ordinal);
                foreach(var t in model.GetComponentsInChildren<Transform>(true))
                    if(!nodes.ContainsKey(t.name)) nodes.Add(t.name,t);
                Transform Need(string name)
                {
                    if(!nodes.TryGetValue(name,out var t))
                        throw new InvalidDataException(key+" is missing pivot "+name);
                    return t;
                }
                BindLamps(model);
                var sides=new[]{"FL","FR","RL","RR"};
                for(int i=0;i<sides.Length;i++)
                {
                    string side=sides[i];
                    var wheel=Need("Wheel_"+side);
                    var unsprung=observer?wheel:Need("Knuckle_"+side);
                    unsprung.SetParent(rig,true);
                    wheels[i]=new Pivot(wheel);
                    if(!observer && i<2) knuckles[i]=new Pivot(unsprung);
                    if(!observer && (i<2 || !cleaner)) doors[i]=new Pivot(Need("Door_"+side));
                }
                if(observer)
                {
                    panAxis=new Pivot(Need("CameraPan"));
                    sensorPivot=Need("CameraTilt");
                    tiltAxis=new Pivot(sensorPivot);
                }
                else
                {
                    steering=new Pivot(Need("SteeringWheel"));
                    needle=new Pivot(Need("SpeedNeedle"));
                    if(!cleaner) tailgate=new Pivot(Need("Tailgate"));
                }
                if(cleaner)
                {
                    roller=Need("PV10_Brush_Roll");
                    rollerBase=roller.localRotation;
                    try { tracks=ReadWash(nodes); }
                    catch(Exception ex) when(ex is IOException || ex is InvalidDataException ||
                                            ex is FormatException || ex is ArgumentException)
                    {
                        Debug.LogError("[PV] Cleaner10 locked in transport pose. "+ex.Message);
                    }
                    if(tracks!=null) washTool=new WashCMechanism(roller);
                }
                CreateLights();
                UpdateLights();
                Debug.Log($"[PV] {key} ready, {nodes.Count} nodes, {emitters.Count} emitters, {tracks?.Length??0} tracks");
            }
            catch
            {
                Dispose();
                throw;
            }
        }

        void BindLamps(GameObject model)
        {
            var copies=new Dictionary<Material,Emitter>();
            foreach(var renderer in model.GetComponentsInChildren<Renderer>(true))
            {
                var slots=renderer.sharedMaterials;
                bool changed=false;
                for(int i=0;i<slots.Length;i++)
                {
                    var source=slots[i];
                    signals.Bind(renderer,i,source);
                    if(!source || !LampKind(source.name,out var role)) continue;
                    if(!copies.TryGetValue(source,out var emitter))
                    {
                        emitter=new Emitter(source,role);
                        copies.Add(source,emitter);
                        emitters.Add(emitter);
                    }
                    slots[i]=emitter.material;
                    changed=true;
                }
                if(changed) renderer.sharedMaterials=slots;
            }
        }

        void CreateLights()
        {
            float x=cleaner?.975f:observer?.118f:.694f;
            float y=cleaner?.874f:observer?.329f:.925f;
            // Put the cleaner cones just beyond the tank shoulders. Neither
            // their hot cores nor the red spills should illuminate bodywork.
            float z=cleaner?3.55f:observer?.518f:2.694f;
            float back=cleaner?-3.193f:observer?-.574f:-2.79f;
            for(int i=0;i<2;i++)
            {
                int sign=i==0?-1:1;
                var socket=Child(body,"PV projector "+i,new Vector3(sign*x,y,z));
                socket.localRotation=Quaternion.Euler(observer?9:11,sign*(cleaner?7:5),0);
                var b=beams[i]=socket.gameObject.AddComponent<Light>();
                b.type=LightType.Spot;
                b.range=observer?13:44;
                b.spotAngle=cleaner?45:54;
                b.innerSpotAngle=24;
                b.color=new Color32(202,233,255,255);
                b.shadows=LightShadows.None;

                var aft=Child(body,"PV tail spill "+i,new Vector3(sign*x,y*.91f,back));
                var t=spills[i]=aft.gameObject.AddComponent<Light>();
                t.type=LightType.Spot;
                aft.localRotation=Quaternion.Euler(36,180-sign*8,0);
                t.range=observer?1.65f:4f;
                t.spotAngle=103;
                t.innerSpotAngle=48;
                t.color=new Color32(255,23,38,255);
                t.shadows=LightShadows.None;
            }
        }

        void UpdateLights()
        {
            foreach(var e in emitters) e.Drive(headlight,engine,lightPower,working,braking,beacon);
            float headPower=(night?14.5f:woodland?1.1f:6.5f)*lightPower;
            float tailPower=(night?(headlight?2.4f:.95f):.15f)*lightPower;
            for(int i=0;i<2;i++)
            {
                var b=beams[i];
                b.enabled=headlight && lightPower>0f;
                b.intensity=headPower*(observer?.16f:1f);
                var t=spills[i];
                // AutumnRoad supplies its own tail illumination.
                t.enabled=!woodland && online && (headlight || engine || braking) && lightPower>0f;
                t.intensity=(braking && night?Max(tailPower,3.6f):tailPower)*(observer?.16f:1f);
            }
        }

        public void Woodland(bool active)
        {
            if(disposed || woodland==active) return;
            woodland=active;
            UpdateLights();
        }

        public void Apply(Telemetry state)
        {
            if(disposed) return;
            headlight=state.headlight;
            engine=state.engine;
            online=state.online;
            night=state.night;
            lightPower=1f;
            UpdateLights();
        }

        public void IntroLights(float amount)
        {
            if(disposed || !headlight) return;
            float f=Clamp01(Number(amount));
            if(lightPower==f*f) return;
            lightPower=f*f;
            UpdateLights();
        }

        public void Equipment(bool rearLeft,bool rearRight,bool tail,float arm,bool brush,float pan,float tilt)
        {
            if(disposed) return;
            leftRear=!cleaner && !observer && rearLeft;
            rightRear=!cleaner && !observer && rearRight;
            gate=!cleaner && !observer && tail;
            armGoal=tracks==null?0f:Clamp01(Number(arm));
            this.brush=brush && armGoal>=.99f;
            panGoal=Clamp(Number(pan),-180,180);
            tiltGoal=Clamp(Number(tilt),-45,60);
        }

        public void SetDynamics(bool enabled,float lateralG,float longitudinalG,float jointImpulse,bool night)
        {
            if(disposed) return;
            driveDynamics=enabled;
            if(this.night!=night) { this.night=night; UpdateLights(); }
            // Small limits protect the tyre/arch clearance of the short rover.
            float gain=observer?.48f:cleaner?.85f:1f;
            rollGoal=enabled?gain*Clamp(Number(lateralG)*2.1f,-1.45f,1.45f):0;
            pitchGoal=enabled?gain*Clamp(-Number(longitudinalG)*1.35f,-.75f,.75f):0;
            heaveGoal=enabled?gain*Clamp(Number(jointImpulse),-.008f,.008f):0;
        }

        void Spring(float dt)
        {
            float k=1-Exp(-dt*7.5f);
            roll=Lerp(roll,rollGoal,k);
            pitch=Lerp(pitch,pitchGoal,k);
            heave=Lerp(heave,heaveGoal,1-Exp(-dt*18f));
            if(Abs(roll)<1e-4f && Abs(pitch)<1e-4f && Abs(heave)<1e-5f &&
               rollGoal==0 && pitchGoal==0 && heaveGoal==0)
                roll=pitch=heave=0;
            Quaternion q=Quaternion.Euler(pitch,0,roll);
            body.localRotation=q;
            body.localPosition=rollCenter-q*rollCenter+Vector3.up*heave;
        }

        // Select the trajectory only at rest. A camera change can ask for stow
        // mid-stroke, but must never replace the pose on the way back.
        bool mirrorWash;
        internal float ArmActual => arm;
        internal bool HoldsMirror => cleaner && mirrorWash && arm>0f;
        internal void SelectWash(bool bay) { if(arm==0f) mirrorWash=bay; }
        // An ordinary deployed pose is not valid beside H00000. Use the
        // existing instant travel stow before activating the station.
        internal void PrepareStation() { if(!mirrorWash && arm>0f) Wash(0f,true); }

        internal void PoseWashC(WashCControl active,WashCLane lane)
        {
            if(service==null)
            {
                previousLane=new WashCLane(default);
                for(int i=0;i<4;i++) { laneDegrees[i]=0;laneOrigin[i]=angles[i]; }
            }
            service=active;mirrorWash=true;
            ManualSteer=RouteSteer=roll=pitch=heave=rollGoal=pitchGoal=heaveGoal=0;
            body.localPosition=Vector3.zero;body.localRotation=Quaternion.identity;
            steer=(float)(.5*(lane.Steer(0)+lane.Steer(1)));
            steering.Turn(Vector3.forward,-steer*10.5f);
            for(int i=0;i<4;i++)
            {
                laneDegrees[i]+=lane.Travel(previousLane,i)*180/Math.PI/WashCLane.Radius;
                if(i<2)knuckles[i].Turn(Vector3.up,(float)lane.Steer(i));
                angles[i]=Repeat(laneOrigin[i]+(float)laneDegrees[i],360f);
                wheels[i].Turn(Vector3.right,angles[i]);
            }
            previousLane=lane;
        }
        internal void EndWashC()
        {
            if(service==null)return;
            service=null;armGoal=0;brush=false;
            Wash(0f,true);
        }

        void Wash(float dt,bool moving)
        {
            if(tracks==null) return;
            bool automatic=service!=null;
            var position=automatic?service.Current:default;
            float next=automatic?position.arm:moving?0f:MoveTowards(arm,armGoal,dt*.25f);
            bool running=!moving && brush && next>=.99f;
            if(next!=arm)
            {
                arm=next;
                float sample=arm*(WashSamples-1);
                float lift=sample,crowd=sample;
                if(mirrorWash && sample>42f)
                {
                    // Ease the outer boom to 16.863 degrees, then lower the
                    // shoulder to 20.571 degrees. The brush clears H00000 by
                    // 0.5 mm at its 500 mm envelope, parallel to the glass.
                    const float span=52.305223f-42f;
                    float u=Min(sample-42f,2f*span);
                    crowd=42f+u*(1f-.25f*u/span);
                    if(sample>59f) lift=SmoothStep(59f,automatic?48f:37.223113f,InverseLerp(59f,85f,sample));
                }
                roller.localRotation=rollerBase;
                foreach(var channel in tracks) channel.Sample(channel.stroke==Stroke.Lift?lift:
                    channel.stroke==Stroke.Crowd?crowd:sample);
                rollerBase=roller.localRotation;
            }
            if(automatic) spin=service.Spin;
            else if(running) spin=Repeat(spin+dt*600f,360);
            if(arm<=.90f) spin=0;
            float weight=SmoothStep(0,1,InverseLerp(.90f,.99f,arm));
            roller.localRotation=rollerBase*Quaternion.AngleAxis(-spin*weight,Vector3.forward);
            washTool?.Frame(arm,automatic,position.lift,position.turn,position.seat,position.lane);
            bool active=arm>.001f;
            if(working!=active) { working=active; UpdateLights(); }
        }

        // Optional one-frame world point. The free E survey and operator
        // saved angles are untouched when the demonstration relinquishes it.
        internal Vector3? FlowFAim;

        void Accessories(Telemetry state,float dt,bool moving)
        {
            if(observer)
            {
                // The optional simulation survey only steers the existing
                // gimbal while its fleet clock is advancing. It neither
                // issues a command nor infers a result from the rendered view.
                float nextTilt=tiltGoal;
                if(ride!=null && (FlowFAim.HasValue || ride.Survey>0) && online && engine)
                {
                    float cross=SmoothStep(0,1,InverseLerp(.63f,.88f,ride.Survey));
                    var aim=FlowFAim??Vector3.Lerp(WashCEffects.Bay,ServiceRig.Socket,cross);
                    var local=body.InverseTransformDirection(aim-sensorPivot.position);
                    float target=-Atan2(local.x,local.z)*Rad2Deg;
                    // The pan yoke is continuous. Store the equivalent
                    // angle inside the original manual range after the slew.
                    pan=DeltaAngle(0,MoveTowardsAngle(pan,target,dt*98f));
                    nextTilt=Clamp(Atan2(local.y,Sqrt(local.x*local.x+local.z*local.z))*Rad2Deg,-45,60);
                    surveyReturn=true;
                }
                else if(surveyReturn)
                {
                    // Preserve the operator's latest target across a scan.
                    // Crossing +/-180 during the sweep must not induce an
                    // almost complete extra revolution on the way back.
                    if(Abs(DeltaAngle(pan,panGoal))<=dt*98f)
                    {
                        pan=panGoal;
                        surveyReturn=false;
                    }
                    else pan=DeltaAngle(0,MoveTowardsAngle(pan,panGoal,dt*98f));
                }
                else pan=MoveTowards(pan,panGoal,dt*98f);
                tilt=MoveTowards(tilt,nextTilt,dt*73f);
                panAxis.Turn(Vector3.up,-pan);
                tiltAxis.Turn(Vector3.right,-tilt);
                return;
            }
            // The bridge may request an orderly stow at rest. A direct speed
            // update still fences equipment before the first moving frame.
            if(moving)
            {
                leftRear=rightRear=gate=brush=false;
                armGoal=0;
            }
            for(int i=0;i<(cleaner?2:4);i++)
            {
                bool open=i==0?state.leftDoor:i==1?state.rightDoor:i==2?leftRear:rightRear;
                openings[i]=moving?0f:MoveTowards(openings[i],open?1f:0f,dt*1.82f);
                doors[i].Turn(Vector3.up,(i%2==0?1:-1)*SmoothStep(0,54,openings[i]));
            }
            if(cleaner) Wash(dt,moving);
            else
            {
                gateOpen=moving?0f:MoveTowards(gateOpen,gate?1f:0f,dt*1.42f);
                tailgate.Turn(Vector3.right,-SmoothStep(0,90,gateOpen));
            }
        }

        void RunningGear(float speed,float dt)
        {
            if(DriveSlot!=null)
            {
                var c=DriveSlot;
                previousHeading=rig.eulerAngles.y;
                steer=RouteSteer=c.Pose.steer;
                if(!observer)
                {
                    steering.Turn(Vector3.forward,-steer*10.5f);
                    needle.Turn(Vector3.forward,cleaner?-256*Clamp01(Abs(speed)/40f):-250*Clamp01(Abs(speed)/240f));
                    for(int i=0;i<2;i++)knuckles[i].Turn(Vector3.up,c.Hubs[i]);
                }
                for(int i=0;i<4;i++)
                {
                    angles[i]=c.Wheels[i];
                    wheels[i].Turn(Vector3.right,angles[i]);
                }
                return;
            }
            float request=Abs(ManualSteer)>.01f?ManualSteer:RouteSteer;
            steer=MoveTowards(steer,Clamp(Number(request),-steerLimit,steerLimit),dt*92f);
            float travel=speed*dt/3.6f;
            float curvature=Tan(steer*Deg2Rad)/wheelbase;
            if(observer)
            {
                // Fixed hubs: the actual path heading controls skid steering
                // when available. A stationary turntable uses the command.
                float heading=rig.eulerAngles.y;
                float dyaw=DeltaAngle(previousHeading,heading)*Deg2Rad;
                previousHeading=heading;
                if(travel>.0001f && Abs(dyaw)>.000001f && Abs(ManualSteer)<=.01f)
                    curvature=Clamp(dyaw/travel,-1.15f,1.15f);
            }
            else
            {
                steering.Turn(Vector3.forward,-steer*10.5f);
                needle.Turn(Vector3.forward,cleaner?-256*Clamp01(speed/40f):-250*Clamp01(speed/240f));
            }
            for(int i=0;i<4;i++)
            {
                float halfTrack=observer?.283f:cleaner?.91f:i<2?.7675f:.775f;
                float ratio=1f+(i%2==0?1:-1)*halfTrack*curvature;
                if(!observer && i<2)
                {
                    float offset=wheelbase*curvature;
                    float yaw=Atan2(offset,ratio)*Rad2Deg;
                    knuckles[i].Turn(Vector3.up,Clamp(yaw,-steerLimit,steerLimit));
                    ratio=Sqrt(ratio*ratio+offset*offset);
                }
                if(travel==0f) continue;
                angles[i]=Repeat(angles[i]+travel*ratio*Rad2Deg/radius,360f);
                wheels[i].Turn(Vector3.right,angles[i]);
            }
        }

        public void ServicePose(float metres) => ServiceTravel(metres,false);
        internal void ServiceDelta(float deltaMetres) => ServiceTravel(deltaMetres,true);
        void ServiceTravel(float metres,bool incremental)
        {
            if(observer || cleaner)return;
            ManualSteer=RouteSteer=steer=roll=pitch=heave=0;
            body.localPosition=Vector3.zero;body.localRotation=Quaternion.identity;
            steering.Turn(Vector3.forward,0);
            for(int i=0;i<4;i++){
                if(i<2)knuckles[i].Turn(Vector3.up,0);
                angles[i]=Repeat((incremental?angles[i]:0f)+metres*Rad2Deg/radius,360);
                wheels[i].Turn(Vector3.right,angles[i]);
            }
        }
        public void Animate(Telemetry state,float delta)
        {
            if(disposed) return;
            float dt=Max(0f,Number(delta));
            if(engine!=state.engine || headlight!=state.headlight || online!=state.online)
            {
                engine=state.engine;
                headlight=state.headlight;
                online=state.online;
                UpdateLights();
            }
            float speed=online && engine?Number(state.speed):0;
            if(ride!=null)
            {
                ride.Head=headlight;
                ride.Engine=engine;
                ride.Advance(slot,dt,driveDynamics,service!=null && service.Paused);
                if(service!=null || !ReadyToDrive)ride.Lock();
                DriveLamps();
            }
            if(service!=null)
            {
                // Automatic wash owns suspension, steering and all four hubs
                // until fully parked. A stale speed must not roll them twice.
                Wash(dt,false);
                return;
            }
            Accessories(state,dt,Abs(speed)>.001f);
            if(ride!=null)ride.Pose(body);
            else Spring(dt);
            RunningGear(speed,dt);
        }

        public void Dispose()
        {
            if(disposed) return;
            disposed=true;
            signals.Restore();
            washTool?.Dispose();
            if(rig)
            {
                rig.gameObject.SetActive(false);
                Object.Destroy(rig.gameObject);
            }
            foreach(var e in emitters) if(e.material) Object.Destroy(e.material);
            emitters.Clear();
        }
    }
}
