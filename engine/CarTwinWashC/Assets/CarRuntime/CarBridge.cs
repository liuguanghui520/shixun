using System;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using UnityEngine.Scripting;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    [Preserve]
    public sealed partial class CarBridge : MonoBehaviour
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void CarTwinReady(string api,string buildId);
        [DllImport("__Internal")] static extern void CarTwinPresentation(int active);
        [DllImport("__Internal")] static extern void CarTwinMetrics(float fps,int width,int height,string api,int frameCount,
            [In] float[] samples,int count,float p95,float p99,int slow,float mean,int instances,int draws);
        [DllImport("__Internal")] static extern void CarTwinApplied(string vehicleId,double seq,float speed);
        [DllImport("__Internal")] static extern void CarTwinInput(out float yaw,out float pitch,out float zoom);
        [DllImport("__Internal")] static extern void CarTwinDispose();
        [DllImport("__Internal")] static extern void CarTwinCourse(int active,int tour,int aerial,float travel,float x,float z,float heading,float speed);
        readonly WebGpuCapture capture = new WebGpuCapture();
        string graphicsApi;
        bool closed;
#endif
        Camera view;
        UniversalRenderPipelineAsset urpAsset;
        float defaultShadowDistance=22f;
        int defaultCascades=1;
        Transform vehicleRoot;
        TestField track;
        GroveProbe probe;
        [Serializable] sealed class FieldOptions
        {
            public bool field=false, tour=false, aerial=false, autumn=false, intro=false;
        }
        FieldOptions scene=new FieldOptions();
        Telemetry displayed;
        PVVehicle vehicle;
        [Serializable] sealed class RSOptions
        {
            public string vehicleId="";
            public bool rearLeft=false,rearRight=false,tail=false,brush=false;
            public float arm=0,pan=0,tilt=0;
            public bool wing=false;
            public float steer=0;
            public string camera="normal";
        }
        string rsCamera="normal";
        float lookYaw,lookPitch,cabinZoom=1;
        Studio studio;
        PicturePipeline picture;
        DeckReflection mirror;
        TelemetryBoard instruments;
        Telemetry state = new Telemetry();
        long lastSequence=-1;
        float yaw=-52, pitch=13, zoom=1, desiredYaw=-52, desiredPitch=13, desiredZoom=1;
        int frames;
        double lastReport;
        bool presentation;
        AwakeFinish finish;
        int currentShot;
        float phase;
        readonly Telemetry hero = new Telemetry {vehicleId="CAR_002", engine=true, headlight=true, online=true};

        [Serializable] sealed class HeroFrame
        {
            public int shot=0;
            public float u=.67f, sweep=-1;
        }

        [Preserve]
        public void SetAwakeFrame(string json)
        {
            if(string.IsNullOrEmpty(json) || json.Length>200 || scene.field || opening) return;
            var f=new HeroFrame();
            try { JsonUtility.FromJsonOverwrite(json,f); }
            catch(ArgumentException) {return;}
            if(f.shot<0 || f.shot>3 || !Finite(f.u) || !Finite(f.sweep)) return;
            Shot(f.shot,Clamp01(f.u),Clamp(f.sweep,-1,1));
        }

        void Shot(int index,float t,float sweep)
        {
            if(index==0 && currentShot==0) return;
            bool changed=index!=currentShot;
            if(index>0 && currentShot==0)
            {
                picture.SetOutdoor(false);
                picture.SetTime(false);
                if(finish==null) finish=new AwakeFinish(state.vehicleId);
                finish.SetActive(true);
                instruments.SetVisible(false);
                vehicle.RouteSteer=vehicle.ManualSteer=0;
                vehicle.SetDynamics(false,0,0,0,false);
            }
            Shader.SetGlobalFloat("_AwakeShot",index);
            Shader.SetGlobalFloat("_AwakeSweep",index==3?sweep:-1);
            currentShot=index;
            phase=t;
            if(index>0)
            {
                if(changed)
                {
                    hero.vehicleId=state.vehicleId;
                    hero.headlight=index>=2;
                    vehicle.Apply(hero);
                    vehicle.Animate(hero,1f);
                }
                picture.FocusTarget=vehicleRoot.TransformPoint(AwakeLens.FrontFocus(state.vehicleId));
                AwakeLens.Frame(view,vehicleRoot,index,phase,state.vehicleId);
                UpdateShadowDistance(24f);
            }
            else
            {
                finish?.SetActive(false);
                vehicle.Apply(state);
                instruments.SetVisible(!presentation);
            }
            if(changed) picture.SetShot(index,phase);
            else studio.SetAwake(index,phase);
            if(index==0) { picture.SetTime(state.night); PositionCamera(); }
            if(changed) mirror.Changed(true);
        }
#if ENABLE_LEGACY_INPUT_MANAGER && (!UNITY_WEBGL || UNITY_EDITOR)
        Vector3 lastMouse;
#endif

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Launch()
        {
            if (!FindObjectOfType<CarBridge>())
                new GameObject("CarBridge").AddComponent<CarBridge>();
        }

        void Awake()
        {
            view=Geometry.Node("Inspection camera",transform,Vector3.zero).gameObject.AddComponent<Camera>();
            view.tag="MainCamera";
            view.fieldOfView=31;
            view.nearClipPlane=.075f;
            view.farClipPlane=100;
            urpAsset=(QualitySettings.renderPipeline ?? GraphicsSettings.currentRenderPipeline) as UniversalRenderPipelineAsset;
            if(urpAsset!=null)
            {
                defaultShadowDistance=urpAsset.shadowDistance;
                defaultCascades=urpAsset.shadowCascadeCount;
            }
            studio=new Studio(transform,view);
            vehicleRoot=Geometry.Node("Vehicle",transform,Vector3.zero);
            BindVehicle(state.vehicleId);
            instruments=new TelemetryBoard(view);
            mirror=new DeckReflection(transform,vehicleRoot,view);
            picture=new PicturePipeline(transform,view,studio,mirror);
            vehicle.Apply(state);
            PresentTelemetry();
            PositionCamera();
        }

        void Start()
        {
            lastReport=Time.realtimeSinceStartupAsDouble;
#if UNITY_WEBGL && !UNITY_EDITOR
            WebGLInput.captureAllKeyboardInput=false;
            graphicsApi=SystemInfo.graphicsDeviceType.ToString();
            CarTwinReady(graphicsApi,Application.buildGUID);
#endif
        }

        static bool Finite(float v) => !float.IsNaN(v) && !float.IsInfinity(v);

        void UpdateShadowDistance(float target)
        {
            if(urpAsset!=null && Abs(urpAsset.shadowDistance-target)>.25f)
                urpAsset.shadowDistance=target;
        }

        void PresentTelemetry()
        {
            if(DrivingD){PresentDriveD();return;}
            displayed=state;
            if(scene.field && scene.tour)
            {
                // Only the local exhibition car receives this velocity. Never touch
                // the telemetry sequence, applied event or server's vehicle state.
                displayed=state.ForTour();
            }
            if(displayed.speed>0 && (pvRearLeft || pvRearRight || pvTail || pvArm>0 || pvBrush))
                StowEquipment();
            instruments.Show(displayed);
        }

        [Preserve]
        public void SetField(string json)
        {
            if(string.IsNullOrWhiteSpace(json) || json.Length>512) return;
            FieldOptions next;
            try { next=JsonUtility.FromJson<FieldOptions>(json); }
            catch(ArgumentException) { return; }
            if(next==null) return;
            if(DrivingD)
            {
                if(!next.field || next.autumn)LeaveDriveD("scene");
                else if(next.tour || next.aerial || next.intro){ReportDriveD("busy");return;}
            }
            if(washing.Active)
            {
                if(!next.field || next.autumn)DiscardWash();
                else
                {
                    if(next.tour || next.aerial || next.intro)washing.Stop();
                    ReportWash("reserved");
                    return;
                }
            }
            ReleaseInspection();
            if(opening) EndOpening();
            if(currentShot>0 && next.field) Shot(0,0,-1);
            next.tour=next.tour && next.field && state.engine && !state.leftDoor && !state.rightDoor &&
                      (!next.autumn || state.source=="local" || state.online && state.source=="sim" && state.speed==0);
            next.aerial=next.aerial && next.field;
            if(InCinema && (!next.field || next.autumn || next.aerial || next.intro))LeaveCinema();
            if(glintSelected && (!next.field || next.autumn || next.aerial || next.intro || next.tour))StopGlint();
            if(InRepair&&(!next.field||next.tour||next.autumn||next.aerial))LeaveRepair();
            bool enteringStation=next.field && !next.autumn;
            if(state.vehicleId=="CAR_001" && enteringStation!=(Site!=null))
            {
                StowEquipment();
                if(enteringStation) vehicle.PrepareStation();
            }
            bool swap=next.field && track!=null && track.Autumn!=next.autumn;
            if(swap){track.Dispose();track=null;}
            bool environmentChanged=next.field!=scene.field || swap;
            bool cameraChanged=next.aerial!=scene.aerial || environmentChanged;
            scene=next;
            if(environmentChanged)
            {
                vehicle.Woodland(next.field && next.autumn);
                if(next.field && probe==null) probe=new GroveProbe(transform);
                if(track==null) track=new TestField(transform,vehicleRoot,view,studio.Contact,next.autumn);
                track.SetVehicle(state.vehicleId);
                track.SetActive(next.field);
                track.Lighting(state.night);
                picture.SetOutdoor(next.field,next.autumn);
                if(!next.field) vehicle.RouteSteer=0;
                if(rsCamera=="normal" && state.view=="orbit")
                {
                    bool grove=next.field && next.autumn;
                    pitch=desiredPitch=grove?9f:next.field?6.5f:13;
                    if(next.autumn) yaw=desiredYaw=grove?160:-52;
                }
            }
            if(Site?.Route!=null && !Site.Route.IsLoop && scene.tour && track.Metres>=Site.Route.Length-.001f)track.RestartTrip();
            ApplySun();
            if(cameraChanged) zoom=desiredZoom=1;
            bool dyn=picture!=null && picture.Dynamics;
            if(next.field)
            {
                if(DrivingD)track.Drive(fleetD,state.headlight,state.engine,DriveDJob);
                else if(!HoldWashD())track.Step(0,0,state.headlight,state.engine,VisualNight,dyn,vehicle);
            }
            else vehicle.SetDynamics(false,0f,0f,0f,VisualNight);
            PresentTelemetry();
            PositionCamera();
            if(next.intro) Awakening("play");
            ReportCourse();
        }

        [Preserve]
        public void SetRS(string json)
        {
            if(string.IsNullOrWhiteSpace(json) || json.Length>512) return;
            RSOptions options;
            try { options=JsonUtility.FromJson<RSOptions>(json); }
            catch(ArgumentException) { return; }
            if(options==null || !Finite(options.steer) || !Finite(options.pan) || !Finite(options.tilt) ||
               !Finite(options.arm) || (!string.IsNullOrEmpty(options.vehicleId) && options.vehicleId!=state.vehicleId)) return;
            if(washing.Active || washOwned || DriveDJob)return;
            ReleaseInspection();
            string mode=options.camera;
            if(mode!="normal" && mode!="cockpit" && mode!="top" && mode!="rear3") return;
            if(InCinema && mode!=rsCamera)LeaveCinema();
            if(opening && (mode!=rsCamera || vehicle.Flap!=options.wing || Abs(manualAtStart-options.steer)>.001f))
                EndOpening();
            SetEquipment(options);
            vehicle.Flap=options.wing;
            if(!opening) vehicle.ManualSteer=DrivingD || state.vehicleId=="CAR_003"?0:Clamp(options.steer,state.vehicleId=="CAR_001"?-18:-22,state.vehicleId=="CAR_001"?18:22);
            mirror.Changed(true);
            if(mode==rsCamera) return;
            rsCamera=mode;
            lookYaw=lookPitch=0;
            cabinZoom=desiredZoom=1;
            SetView(state.view);
        }

        void SetView(string preset)
        {
            if(rsCamera=="top") { desiredYaw=-90; desiredPitch=89.8f; }
            else if(rsCamera=="rear3") { desiredYaw=-137; desiredPitch=11; }
            else switch(preset)
            {
                case "front": desiredYaw=0; desiredPitch=8; break;
                case "side": desiredYaw=-90; desiredPitch=6; break;
                case "rear": desiredYaw=-180; desiredPitch=9; break;
                default:
                    bool grove=scene.field && scene.autumn;
                    desiredYaw=grove?160:-52;
                    desiredPitch=grove?9:scene.field?6.5f:13;
                    break;
            }
            desiredZoom=1;
        }

        void ReportCourse()
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            ReportVehicle();
            var p=vehicleRoot.position;
            CarTwinCourse(scene.field?1:0,scene.tour?1:0,scene.aerial?1:0,
                track?.Metres??0,p.x,p.z,track?.Heading??0,displayed.speed);
#endif
        }

        [Preserve]
        public void SetPresentation(string value)
        {
            if (value!="0" && value!="1") return;
            presentation=value=="1";
            if(!presentation) ReleaseInspection();
            instruments.SetVisible(!presentation && !opening && currentShot==0 && !InCinema);
#if UNITY_WEBGL && !UNITY_EDITOR
            if (!presentation) capture.Cancel();
            CarTwinPresentation(presentation?1:0);
#endif
        }

        [Preserve]
        public void RequestCapture(string value)
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            if (presentation && !closed) capture.Request(value);
#endif
        }

        [Preserve]
        public void ApplyQuality(string json)
        {
            if (string.IsNullOrWhiteSpace(json) || json.Length>2048 || picture==null) return;
            var next=new PictureOptions();
            try { JsonUtility.FromJsonOverwrite(json,next); }
            catch(ArgumentException) { return; }
            if(next.Validate()){
                if(glintSelected && (next.tier!=picture.Tier || !next.reflections || next.reflectionStrength<=0 ||
                    next.lightAngle!=picture.Settings.lightAngle))StopGlint();
                picture.Configure(next);
            }
        }

        [Preserve]
        public void ApplyState(string json)
        {
            if (string.IsNullOrWhiteSpace(json) || json.Length>8192) return;
            Telemetry next;
            try { next=JsonUtility.FromJson<Telemetry>(json); }
            catch(ArgumentException) { return; }
            // A new vehicle may have an older last update. Local preview has its own counter.
            if(next==null || next.seq<0 ||
               (state.vehicleId==next.vehicleId && state.source==next.source && next.seq<=lastSequence) ||
               (next.vehicleId!="CAR_001" && next.vehicleId!="CAR_002" && next.vehicleId!="CAR_003") ||
               !Finite(next.speed) || !Finite(next.battery) || !Finite(next.temperature)) return;
            next.speed=Clamp(next.speed,0,999);
            next.battery=Clamp(next.battery,0,100);
            next.temperature=Clamp(next.temperature,-99,999);
            bool driveSwap=DrivingD && next.vehicleId!=state.vehicleId;
            AcceptDriveD(next);
            if(next.vehicleId!=state.vehicleId || next.source!=state.source)DiscardWash();
            else if(washing.Active && (!Simulation(next) || next.speed!=0 || !next.engine || next.leftDoor || next.rightDoor))
            {
                pendingWashView=null;
                washing.Stop();
            }
            if(InCinema && (next.vehicleId!=state.vehicleId || !Simulation(next)))LeaveCinema();
            if(glintSelected && (next.vehicleId!=state.vehicleId || !Simulation(next) || next.night))StopGlint();
            // Any new accepted snapshot takes priority over the intro, including
            // alerts carried in an otherwise unchanged simulation packet.
            if(opening) EndOpening();
            ReleaseInspection();
            if(scene.autumn && scene.tour && (!next.online || next.source!="sim")) scene.tour=false;
#if UNITY_WEBGL && !UNITY_EDITOR
            if (next.vehicleId!=state.vehicleId || next.source!=state.source) capture.Cancel();
#endif
            if(InRepair && (next.vehicleId!=state.vehicleId || next.source!=state.source))LeaveRepair();
            if(next.vehicleId!=state.vehicleId)
            {
                if(currentShot>0) Shot(0,0,-1);
                BindVehicle(next.vehicleId);
                track?.SetVehicle(next.vehicleId);
                mirror.Changed(true);
            }
            if (next.view!=state.view || next.vehicleId!=state.vehicleId)
            {
                SetView(next.view);
            }
            if(Site==null && next.night!=state.night)
            {
                picture.SetTime(next.night);
                track?.Lighting(next.night);
            }
            if(scene.field && !DrivingD && next.vehicleId!=state.vehicleId) track.Reset();
            if(scene.tour && (next.vehicleId!=state.vehicleId || next.leftDoor || next.rightDoor ||
                !next.engine || next.speed!=state.speed)) scene.tour=false;
            if(next.headlight!=state.headlight || next.engine!=state.engine ||
                next.vehicleId!=state.vehicleId) vehicle.Apply(next);
            mirror.Changed(next.leftDoor!=state.leftDoor || next.rightDoor!=state.rightDoor);
            lastSequence=next.seq;
            state=next;
            if(DrivingD && driveSwap)BindDriveD(false);
            ApplySun();
            PresentTelemetry();
#if UNITY_WEBGL && !UNITY_EDITOR
            CarTwinApplied(state.vehicleId,state.seq,state.speed);
#endif
        }

        void ReadInput()
        {
            float dx=0,dy=0,dz=0;
#if UNITY_WEBGL && !UNITY_EDITOR
            CarTwinInput(out dx,out dy,out dz);
#elif ENABLE_LEGACY_INPUT_MANAGER
            var mouse=Input.mousePosition;
            if(Input.GetMouseButton(0) && !Input.GetMouseButtonDown(0))
            {
                dx=mouse.x-lastMouse.x;
                dy=lastMouse.y-mouse.y;
            }
            lastMouse=mouse;
            dz=-Input.mouseScrollDelta.y*90;
#endif
            if(opening || inspecting || FlowFActive) return;
            if(StationOrbit(dx,dy,dz))return;
            if(rsCamera=="cockpit" && !scene.aerial)
            {
                lookYaw=Clamp(lookYaw-dx*.15f,-52,52);
                lookPitch=Clamp(lookPitch-dy*.14f,-34,21);
                cabinZoom=Clamp(cabinZoom*Exp(Clamp(dz*.0011f,-1,1)),.67f,1.26f);
                return;
            }
            desiredYaw+=dx*.32f;
            desiredPitch=Clamp(desiredPitch+dy*.21f,3,89.8f);
            desiredZoom=Clamp(desiredZoom*Exp(Clamp(dz*.0011f,-1,1)),scene.field?.49f:.64f,
                              scene.aerial?6f:scene.field?2.2f:1.54f);
        }

        void PositionCamera()
        {
            if(!FlowFCameraFrame() && !StationFrame()) { if(Site!=null) view.farClipPlane=7000; PositionPVCamera(); }
            picture.RepairLens(InRepair,job.camera,job.time,ServiceRig.Socket);
        }

        void Update()
        {
            float dt=Min(.1f,Time.unscaledDeltaTime);
            SampleTiming();
            if(opening) ReleaseInspection();
            if(inspecting) dt=0;
            TickCinema(dt);
            ReadInput();
            float k=1-Exp(-dt*10);
            yaw=LerpAngle(yaw,desiredYaw,k);
            pitch=Lerp(pitch,desiredPitch,k);
            zoom=Lerp(zoom,desiredZoom,k);
            bool dyn=picture!=null && picture.Dynamics;
            if(opening) TickOpening(dt);
            if(InRepair&&!AllowedRepair())
            {
                if(DriveDJob)StopDriveDJob();
                else LeaveRepair();
            }
            if(scene.tour && Site!=null){
                if(Site.Route!=null && !Site.Route.IsLoop && track.Metres>=Site.Route.Length-.001f){
                    scene.tour=false;PresentTelemetry();ReportCourse();
                } else {
                    displayed.speed=track.Limit(state.TourSpeed,true,dt);
                }
            }
            TickDriveD(dt,dyn);
            if(FlowFActive && FlowFPaused)dt=0;
            bool service=DriveWash(dt) || HoldWashD();
            if(!DrivingD && !service && scene.field && currentShot==0 && !InRepair)
                track.Step(displayed.online && displayed.engine?displayed.speed:0,dt,
                    displayed.headlight,displayed.engine,VisualNight,dyn,vehicle);
            else if(!DrivingD || DriveDJob)
                vehicle.SetDynamics(false,0f,0f,0f,VisualNight);
            if(!service && state.vehicleId=="CAR_001")
            {
                bool bay=Site!=null && Site.Mode=="work" && track.Metres<=.015f && currentShot==0 &&
                    state.speed==0 && !scene.tour && !opening && (state.source=="sim" || state.source=="local");
                if(!bay && pvArm>0f && (Site!=null || vehicle.HoldsMirror)) StowEquipment();
                vehicle.SelectWash(bay);
            }
#if UNITY_WEBGL && !UNITY_EDITOR
            float previousArm=vehicle.ArmActual;
#endif
            FlowFVisualFrame();
            vehicle.Animate(currentShot==0?displayed:hero,dt);
            WashFeedback(dt);
            if(InRepair)TickRepair(dt);
            FinishDriveD(dt);
            PositionCamera();
            AfterDriveDFrame();
            if(Site!=null && state.vehicleId=="CAR_002" && currentShot==0 && (!Site.FlowFVisual || InRepair))
                Site.Arm.Draw(view.transform.position,InRepair,vehicle.SprungBody);
            instruments.SetVisible(!presentation && !opening && !FlowFActive && currentShot==0 &&
                (Site==null || Site.Mode=="normal" && (DrivingD ?
                    !fleetD.Docking && !DriveDJob && DriveECameraKey=="cockpit" : rsCamera=="cockpit")));
            if(opening && currentShot==0) FrameHomecoming();
            if(Site!=null && currentShot==0){
                Site.Phase=SkyPhase; Site.Power=beamPower; Site.Facilities=plantLighting;
                Site.Optics.Frame(SkyPhase,picture.Settings,Site.TrialMode);
            }
            if(scene.field && currentShot==0)
                track.DrawNature(picture.Tier,!service && displayed.online && displayed.engine?displayed.speed:0,dt);
            // Escort suspension has now been applied. Follow its actual bed,
            // even when the active camera has handed off to a different car.
            if(Site!=null && Site.FlowFVisual && !InRepair)
                Site.Arm.DrawFlowF(view.transform.position,
                    state.vehicleId=="CAR_002"?vehicle.SprungBody:track.FlowFPickup,eastTask=="done");
            ++frames;
            double now=Time.realtimeSinceStartupAsDouble;
            if (now-lastReport>=1)
            {
#if UNITY_WEBGL && !UNITY_EDITOR
                ReportTimings((float)(frames/(now-lastReport)));
                ReportCinemaRender();
                ReportOptics();
                if(scene.field && currentShot==0) ReportCourse();
                else if(!scene.field && currentShot==0) ReportVehicle();
#endif
                frames=0;
                lastReport=now;
            }
#if UNITY_WEBGL && !UNITY_EDITOR
            // Arrival is a physical observation. Keep the regular report cadence,
            // adding one snapshot only on an otherwise unreported terminal frame.
            else if(currentShot==0 && state.vehicleId=="CAR_001" && (pendingArmReport ||
                    previousArm!=vehicle.ArmActual && (vehicle.ArmActual==0f || vehicle.ArmActual==1f)))
                ReportVehicle();
#endif
        }

        void LateUpdate()
        {
            mirror.Refresh((state.online && state.speed>0) || !vehicle.ReadyToDrive || pvBrush || state.vehicleId=="CAR_003");
            bool localSite=Site!=null && (Site.Mode=="normal" || Site.Mode=="fleet" ||
                Site.Mode=="repair" || Site.Mode=="work" ||
                (InCinema && cinemaLastCut==4 && (view.transform.position-vehicleRoot.position).sqrMagnitude<900));
            probe?.Tick(vehicleRoot.position,picture.Tier,VisualNight,
                currentShot==0 && scene.field && (scene.autumn || (localSite && SkyPhase!=3)) && picture.LocalReflections,Site!=null);
            if(Site!=null && currentShot==0)Site.Reflect(picture.Settings);
#if UNITY_WEBGL && !UNITY_EDITOR
            if (!closed) capture.Tick(view);
#endif
        }

#if UNITY_WEBGL && !UNITY_EDITOR
        void OnApplicationQuit() => CloseHost();

        void CloseHost()
        {
            if (closed) return;
            closed=true;
            capture.Cancel();
            CarTwinDispose();
        }
#endif

        void OnDestroy()
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            CloseHost();
#endif
            mirror?.Dispose();
            probe?.Dispose();
            finish?.Dispose();
            vehicle?.Dispose();
            picture?.Dispose();
            track?.Dispose();
            if(urpAsset!=null)
            {
                urpAsset.shadowDistance=defaultShadowDistance;
                urpAsset.shadowCascadeCount=defaultCascades;
            }
        }
    }
}
