using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;
using static UnityEngine.Mathf;
using static CarTwin.Runtime.Geometry;

namespace CarTwin.Runtime
{
    internal sealed class Studio
    {
        static Shader lit;
        readonly Light key, fill, rim;
        readonly UniversalAdditionalLightData keyData;
        readonly StudioEnvironment environment;
        readonly Texture2D contact;
        readonly Transform interior;
        Transform soundstage;
        int shot;
        float progress;
        // The capture camera follows the same active rig as RenderSettings.sun.
        // Bind to the actual view so that the mirror camera cannot become a source.
        internal static Camera AwakeView { get; private set; }
        static readonly int FrameId=Shader.PropertyToID("_CarLightFrame");
        static readonly int SatinId=Shader.PropertyToID("_AwakeSatin");
        static Vector3 stageFrame;
        static int revision;

        // PicturePipeline rebinds the ordinary frame on each cut. Publish the
        // absolute rig position once in LateUpdate, before *both* cameras draw.
        // Never accumulate a yaw or multiply last frame's reflection strength.
        internal static int PrepareCapture(Camera source)
        {
            if(AwakeView!=source) return 0;
            Vector4 current=Shader.GetGlobalVector(FrameId);
            if(current.x!=stageFrame.x || current.y!=stageFrame.y || current.z!=stageFrame.z)
                Shader.SetGlobalVector(FrameId,new Vector4(stageFrame.x,stageFrame.y,stageFrame.z,current.w));
            return revision;
        }
        public Texture2D Contact => contact;
        public bool Outdoor { get; private set; }
        bool woodland;
        public bool Woodland => woodland && Outdoor;
        readonly Material floor, inlay, edge, cyan, wall, panels;
        readonly Camera camera;
        int tier=1;
        bool shadows=true, reflections=true, night;
        float strength=1, angle;
        public static Color Rgb(int hex) => new Color32((byte)(hex>>16),(byte)(hex>>8),(byte)hex,255);

        public static Material Lit(string name, int color,float metal=0,float smooth=.42f)
        {
            if (!lit) lit=Shader.Find("Universal Render Pipeline/Lit");
            if (!lit) throw new System.InvalidOperationException("Keep Universal Render Pipeline/Lit in the build.");
            var m=new Material(lit){name=name};
            m.SetColor("_BaseColor",Rgb(color));
            m.SetFloat("_Metallic",metal);
            m.SetFloat("_Smoothness",smooth);
            return m;
        }

        public static void Emit(Material m, Color level)
        {
            m.EnableKeyword("_EMISSION");
            m.globalIlluminationFlags=MaterialGlobalIlluminationFlags.None;
            m.SetColor("_EmissionColor",level);
        }

        public Studio(Transform root,Camera view)
        {
            camera=view;
            camera.clearFlags=CameraClearFlags.SolidColor;
            RenderSettings.skybox=null;
            RenderSettings.ambientMode=AmbientMode.Trilight;
            RenderSettings.defaultReflectionMode=DefaultReflectionMode.Custom;
            environment=new StudioEnvironment();
            RenderSettings.fog=false;
            key=Sun(root,"Key");
            fill=Sun(root,"Side fill");
            rim=Sun(root,"Rear rim");
            keyData=key.GetComponent<UniversalAdditionalLightData>();
            if (!keyData) keyData=key.gameObject.AddComponent<UniversalAdditionalLightData>();
            keyData.usePipelineSettings=false;
            key.shadowNearPlane=.15f;
            RenderSettings.sun=key;
            floor=Lit("Satin ceramic",0x9da9b6,.055f,.44f);
            edge=Lit("Graphite rim",0x3b4858,.53f,.63f);
            inlay=Lit("Brushed index marks",0x697b8b,.33f,.49f);
            wall=Lit("Cyclorama",0x98a6b8,0,.17f);
            cyan=Lit("Guide lights",0x1c7583,.13f,.43f);
            panels=Lit("Studio strip lights",0xa2adbc,.06f,.43f);
            contact=new Texture2D(ContactSize,ContactSize,TextureFormat.RGBA32,true,true) {
                name="PV chassis and tyre occlusion", wrapMode=TextureWrapMode.Clamp,
                filterMode=FilterMode.Trilinear
            };
            Vehicle("CAR_002");
            floor.SetTexture("_BaseMap",contact);
            interior=Node("Indoor stage",root,Vector3.zero);
            Set(interior);
            RotateRig();
            Lighting(false);
        }

        static Light Sun(Transform root,string name)
        {
            Transform t=Node(name,root,Vector3.zero);
            var light=t.gameObject.AddComponent<Light>();
            light.type=LightType.Directional;
            light.shadows=LightShadows.None;
            return light;
        }

        // A linear occlusion mask is independent of the directional shadow. The four
        // tyre patches stay grounded when shadow maps are disabled or the rig rotates.
        const int ContactSize=256;
        readonly Color32[] contactPixels=new Color32[ContactSize*ContactSize];
        string contactVehicle;
        public void Vehicle(string id)
        {
            if(contactVehicle==id) return;
            contactVehicle=id;
            bool truck=id=="CAR_001", rover=id=="CAR_003";
            // Front half-track, front Z, rear half-track, rear Z, all in metres.
            Vector4 axles=truck ? new Vector4(.91f,1.96f,.91f,-1.94f) :
                rover ? new Vector4(.283f,.256f,.283f,-.256f) : new Vector4(.7675f,1.6675f,.775f,-1.4175f);
            // Half-width, half-length, contact patch half-width and depth.
            Vector4 box=truck ? new Vector4(1.11f,3.08f,.195f,.15f) :
                rover ? new Vector4(.306f,.471f,.062f,.048f) : new Vector4(.912f,2.60f,.1325f,.108f);
            // Match PVVehicle's projector origins and rear spills.
            Vector4 lamps=truck ? new Vector4(.975f,.874f,3.55f,-3.193f) :
                rover ? new Vector4(.118f,.329f,.518f,-.574f) : new Vector4(.694f,.925f,2.694f,-2.79f);
            float span=truck?10.8f:rover?1.8f:8.8f;
            Shader.SetGlobalVector("_PVAxles",axles);
            Shader.SetGlobalVector("_PVBody",box);
            Shader.SetGlobalVector("_PVLamps",lamps);
            Shader.SetGlobalVector("_PVRoad",new Vector4(1/span,rover?.29f:1f,rover?.40f:1f,rover?.43f:1f));
            float uv=7.2f/span;
            floor.SetTextureScale("_BaseMap",new Vector2(uv,uv));
            floor.SetTextureOffset("_BaseMap",new Vector2(.5f-.5f*uv,.5f-.5f*uv));
            float Sq(float a) => a*a;
            for(int j=0;j<ContactSize;j++)
            {
                float z=((j+.5f)/ContactSize-.5f)*span;
                float z2=Sq(z/box.y), dz=(z-(z>0?axles.y:axles.w))/box.w;
                float edge=1-SmoothStep(0,1, (Abs(z)/span-.42f)*12.5f);
                for(int i=0;i<ContactSize;i++)
                {
                    float x=Abs(((i+.5f)/ContactSize-.5f)*span);
                    float shape=Sq(Sq(x/box.x))+z2*z2*z2;
                    float body=(truck?.53f:.66f)*Exp(-shape*.85f)+.225f*Exp(-shape*.275f);
                    if(truck) body+=.26f*Exp(-Sq(Sq(x/.72f))-Sq((z-3.47f)/.57f));
                    float dx=(x-(z>0?axles.x:axles.z))/box.z;
                    float tyre=.79f*Exp(-Sq(Sq(dx))-Sq(dz))+.36f*Exp(-Sq(dx*.59f)-Sq(dz*.39f));
                    float value=Lerp(1,Max(.015f,(1-body)*(1-tyre)),edge);
                    contactPixels[j*ContactSize+i]=new Color(value,value,value,1);
                }
            }
            contact.SetPixels32(contactPixels);
            contact.Apply(true,false);
        }

        void Set(Transform root)
        {
            var g=new Geometry();
            Vector3 Radial(float angle,float radius,float y) =>
                new Vector3(Sin(angle)*radius,y,Cos(angle)*radius);
            void Ring(Material m,float r0,float r1,float y0,float y1)
            {
                var guide=Abs(y0-y1)>.001f ? (r0>8?Vector3.forward:Vector3.back) : Vector3.up;
                g.Grid(m,160,1,(a,t)=>Radial(a*Tau,Lerp(r0,r1,t),Lerp(y0,y1,t)),guide,true);
            }
            // Square UVs preserve the tyre contact patches even at grazing angles.
            g.Grid(floor,64,64,(u,v)=>{
                float x=u*2-1, z=v*2-1;
                return new Vector3(3.6f*x,0,3.6f*z);
            },Vector3.up);
            Ring(edge,3.38f,3.61f,.002f,.002f);
            Ring(inlay,3.46f,3.475f,.006f,.006f);
            Ring(cyan,3.514f,3.548f,.006f,.006f);
            Ring(inlay,2.87f,2.88f,.003f,.003f);
            Ring(inlay,3.26f,3.269f,.003f,.003f);
            Ring(wall,3.6f,21,.001f,.001f);
            for(int i=0;i<120;i++)
            {
                float angle=Tau*i/120;
                bool major=i%10==0;
                g.Box(major?cyan:inlay,Radial(angle,3.147f,.005f),
                    new Vector3(major?.044f:.014f,.006f,major?.178f:.066f),
                    Quaternion.Euler(0,angle*Rad2Deg,0));
            }
            for(int i=0;i<4;i++)
            {
                float a=(i+.5f)*PI*.5f;
                g.Grid(cyan,21,1,(u,v)=>Radial(a+.385f*(u-.5f),2.894f+.039f*v,.006f),Vector3.up);
            }
            // Seamless cove and recessed light panels around the full orbit.
            g.Grid(wall,132,20,(u,v)=>Radial(u*Tau,18+3*Sin(v*PI*.5f),
                    .003f+3*(1-Cos(v*PI*.5f))),Vector3.forward,true);
            Ring(wall,21,21,3,19);
            Ring(panels,20.985f,20.985f,3.1f,3.23f);
            for(int i=0;i<40;i++)
            {
                float a=Tau*i/40;
                g.Box(i%4==0?panels:inlay,Radial(a,20.96f,6.1f),
                    new Vector3(i%4==0?.24f:.027f,5.68f,.042f),Quaternion.Euler(0,a*Rad2Deg,0));
            }
            var deck=g.Bake("Measurement deck",root).GetComponent<MeshRenderer>();
            // The cove shares this renderer. Let it receive the vehicle's shadow
            // but never cast a wall-sized shadow over the whole car.
            deck.shadowCastingMode=ShadowCastingMode.Off;
            deck.receiveShadows=true;
        }

        public void SetQuality(int tier,bool shadows,bool reflections,float reflectionStrength,float lightAngle)
        {
            tier=Clamp(tier,0,2);
            reflectionStrength=float.IsNaN(reflectionStrength) ? 1 : Clamp(reflectionStrength,0,2);
            lightAngle=float.IsNaN(lightAngle) ? 0 : Clamp(lightAngle,-180,180);
            bool relight=angle!=lightAngle || this.reflections!=reflections || strength!=reflectionStrength;
            if (angle!=lightAngle)
            {
                angle=lightAngle;
                RotateRig();
            }
            if (this.tier!=tier || this.shadows!=shadows)
            {
                this.tier=tier;
                this.shadows=shadows;
                ConfigureLights();
            }
            if (this.reflections!=reflections || strength!=reflectionStrength)
            {
                this.reflections=reflections;
                strength=reflectionStrength;
                RenderSettings.reflectionIntensity=reflections ? strength : 0;
            }
            if(shot!=0 && relight) AnimateRig();
        }

        public void SetOutdoor(bool value,bool autumn=false)
        {
            Outdoor=value;
            woodland=value && autumn;
            if(value) shot=0;
            SelectStage();
            RotateRig();
            Lighting(night);
        }

        // 0 restores the currently selected viewing environment. No screen fade
        // or plate lighting here. The timeline owns both independently.
        public void SetAwake(int shot,float u)
        {
            int next=shot>=1 && shot<=3 ? shot : 0;
            float t=float.IsNaN(u) ? .5f : Clamp01(u);
            if(this.shot==next && (next==0 || progress==t)) return;
            bool change=this.shot!=next;
            this.shot=next;
            progress=t;
            if(next!=0)
            {
                Outdoor=woodland=false;
                camera.clearFlags=CameraClearFlags.SolidColor;
            }
            if(change) SelectStage();
            RotateRig();
            if(change) Lighting(night);
            else AnimateRig();
        }

        void SelectStage()
        {
            bool awake=shot!=0;
            if(awake && !soundstage)
            {
                // Reuse the registered planar shader. This opaque receiver also
                // works if the mirror render texture is unavailable.
                var baseCoat=new Material(Resources.Load<Material>("CarDeckMirror")) {
                    name="Awakening / charcoal satin",renderQueue=(int)RenderQueue.Geometry
                };
                baseCoat.SetFloat("_Stage",1f);
                baseCoat.SetFloat("_DeckWrite",1f);
                var plane=new Geometry();
                plane.Grid(baseCoat,1,1,(u,v)=>new Vector3((u-.5f)*40f,0,(v-.5f)*40f),Vector3.up);
                soundstage=plane.Bake("Awakening / seamless floor",interior.parent);
                soundstage.GetComponent<MeshRenderer>().receiveShadows=true;
            }
            if(awake) AwakeView=camera;
            else if(AwakeView==camera)
            {
                AwakeView=null;
                Shader.SetGlobalVector(SatinId,Vector4.zero);
            }
            if(soundstage) soundstage.gameObject.SetActive(awake);
            // All rings, ticks, walls and luminous geometry share this root.
            interior.gameObject.SetActive(!Outdoor && !awake);
        }

        public int Mood {get;private set;}=-1;
        public void SolarMood(int phase) {
            Mood=phase;
            RotateRig();
            ConfigureLights();
        }

        void RotateRig()
        {
            // World +Y rotation takes +Z towards +X. The paint shader rotates its
            // sampling direction inversely, so no cubemap needs rebuilding here.
            var yaw=Quaternion.AngleAxis(angle,Vector3.up);
            if(shot!=0)
            {
                // Directions are from the luminaire to the car. The left key
                // rolls towards the nose as the second shot turns into it.
                float travel=SmoothStep(-1,1,progress);
                float pan=shot==1 ? 121+2*travel : shot==2 ? 137+8*travel : 148;
                key.transform.rotation=yaw*Quaternion.Euler(shot==3 ? 28 : shot==2 ? 41-2*travel : 41,pan,0);
                fill.transform.rotation=yaw*Quaternion.Euler(17,shot==1 ? 164 : -138,0);
                rim.transform.rotation=yaw*Quaternion.Euler(shot==1 ? 18+4*travel : 23,shot==1 ? -66 : -39,0);
                return;
            }
            // Aim through the trees towards the opening bend, so the first
            // chase view looks into light filtered through the canopy.
            key.transform.rotation=yaw*(woodland?Quaternion.LookRotation(new Vector3(-.52f,-.39f,.75f)):
                Outdoor ? Quaternion.LookRotation(Mood==1 ?
                    new Vector3(.97f,-.42f,.20f) : new Vector3(-.69f,-1,1.04f)) : Quaternion.Euler(43,151,0));
            fill.transform.rotation=yaw*Quaternion.Euler(18,68,0);
            rim.transform.rotation=yaw*Quaternion.Euler(24,-49,0);
        }

        static float Rise(float t,float start,float end) => SmoothStep(0,1,(t-start)/(end-start));

        // Time is shot-local. Reveals are physical lamp levels, independent
        // of the director's black transitions, and can be scrubbed backwards.
        static Vector4 Cue(int index,float t,out float yaw,out float floorLevel)
        {
            if(index==1)
            {
                float rimUp=Rise(t,.015f,.225f);
                float body=Rise(t,.145f,.515f);
                float wheels=Rise(t,.285f,.635f);
                yaw=Lerp(-4f,1.8f,Rise(t,.06f,.8f));
                floorLevel=.10f+.90f*wheels;
                return new Vector4(.046f+1.035f*body,.014f+.227f*wheels,
                    .43f+.81f*rimUp-.24f*body,.085f+.13f*rimUp+.62f*body);
            }
            if(index==2)
            {
                float travel=Rise(t,.01f,.99f);
                float crest=4f*travel*(1f-travel);
                yaw=Lerp(-10.5f,7.5f,travel);
                floorLevel=.88f;
                return new Vector4(1.035f+.112f*crest,.235f,.79f+.074f*crest,.72f+.083f*crest);
            }
            yaw=-3.5f;
            floorLevel=.72f;
            return new Vector4(.94f,.265f,.29f,.495f);
        }

        void AnimateRig()
        {
            Vector4 levels=Cue(shot,progress,out float yaw,out float floorLevel);
            key.intensity=levels.x;
            fill.intensity=levels.y;
            rim.intensity=levels.z;
            float dir=(angle+yaw)*Deg2Rad;
            float gain=reflections ? strength*levels.w : 0f;
            stageFrame=new Vector3(Cos(dir),Sin(dir),gain);
            Shader.SetGlobalVector(SatinId,new Vector4(shot,floorLevel,0f,0f));
            unchecked { ++revision; }
        }

        void ConfigureLights()
        {
            key.shadows=shadows ? LightShadows.Soft : LightShadows.None;
            keyData.softShadowQuality=tier==0 ? SoftShadowQuality.Low :
                                      tier==1 ? SoftShadowQuality.Medium : SoftShadowQuality.High;
            key.shadowStrength=night ? .76f : .65f;
            key.shadowBias=.49f;
            key.shadowNormalBias=.32f;
            key.color=Rgb(night ? 0xe1eaff : 0xfff1df);
            key.intensity=night ? .72f : 1.20f;
            fill.color=Rgb(night ? 0xb9dbff : 0xdcecff);
            fill.intensity=(night ? .28f : .39f)+(tier==0 ? .08f : 0);
            rim.enabled=tier>0;
            rim.color=Rgb(night ? 0x72baff : 0xb6d9ff);
            rim.intensity=night ? .66f : .54f;
            contact.anisoLevel=tier==0 ? 1 : tier==1 ? 4 : 8;
            if(shot!=0)
            {
                key.shadowStrength=.74f;
                key.shadowBias=.32f;
                key.shadowNormalBias=.19f;
                key.color=Rgb(0xfff3e8);
                fill.color=Rgb(0xd6e5ff);
                rim.color=Rgb(0xd5e8ff);
                AnimateRig();
                return;
            }
            if (Outdoor)
            {
                key.shadowStrength=.87f;
                key.shadowNormalBias=.22f;
                key.color=Rgb(night ? 0xb2cfff : 0xffdfb3);
                key.intensity=night?.55f:1.93f;
                fill.color=Rgb(night ? 0xbedcff : 0xe3edff);
                fill.intensity=night?.28f:.57f;
                rim.color=Rgb(night ? 0x63acfa : 0xffe2c9);
                rim.intensity=night?.49f:.47f;
                if(!woodland && Mood>=0) {
                    key.shadowStrength=night?.74f:.94f;
                    key.shadowBias=.33f;
                    key.shadowNormalBias=.155f;
                    key.color=Rgb(night?0xa0c1f3:Mood==1?0xffd298:0xfff1db);
                    key.intensity=night?.43f:Mood==1?2.66f:2.12f;
                    fill.intensity=night?.22f:.34f;
                    rim.intensity=night?.27f:.32f;
                }
                if(woodland && !night)
                {
                    key.color=Rgb(0xffdea4);
                    key.intensity=2.18f;
                    fill.intensity=.36f;
                    rim.intensity=.38f;
                }
            }
        }

        public void Lighting(bool night)
        {
            this.night=night;
            ConfigureLights();
            if(shot!=0)
            {
                // Keep the HDR emitters in reflections only. Nothing luminous
                // sits in the camera frustum or behind the glass.
                RenderSettings.ambientSkyColor=Rgb(0x606977);
                RenderSettings.ambientEquatorColor=Rgb(0x393f4c);
                RenderSettings.ambientGroundColor=Rgb(0x22232a);
                RenderSettings.customReflectionTexture=environment.ForShot(shot);
                RenderSettings.reflectionIntensity=reflections ? strength : 0;
                camera.backgroundColor=Rgb(0x0b0d11);
                return;
            }
            RenderSettings.ambientSkyColor=Rgb(night ? 0x405572 : 0x9baabf);
            RenderSettings.ambientEquatorColor=Rgb(night ? 0x23334c : 0x737e8b);
            RenderSettings.ambientGroundColor=Rgb(night ? 0x101522 : 0x414b57);
            RenderSettings.customReflectionTexture=night ? environment.Night : environment.Day;
            RenderSettings.reflectionIntensity=reflections ? strength : 0;
            camera.backgroundColor=Rgb(night ? 0x080f1c : 0xa5b5c9);
            if(Outdoor)
            {
                RenderSettings.ambientSkyColor=Rgb(night?0x455780:0xcbdaf0);
                RenderSettings.ambientEquatorColor=Rgb(night?0x243349:0xb1b6c1);
                RenderSettings.ambientGroundColor=Rgb(night?0x141c2a:0x746e6a);
                RenderSettings.customReflectionTexture=Resources.Load<Cubemap>(night?"FieldNight":"FieldDay");
            }
            floor.SetColor("_BaseColor",Rgb(night ? 0x29364a : 0xa2afbd));
            edge.SetColor("_BaseColor",Rgb(night ? 0x2c3d53 : 0x485669));
            wall.SetColor("_BaseColor",Rgb(night ? 0x111c30 : 0x94a4b8));
            inlay.SetColor("_BaseColor",Rgb(night ? 0x556f85 : 0x677f96));
            cyan.SetColor("_BaseColor",Rgb(night ? 0x113f56 : 0x1e7e94));
            panels.SetColor("_BaseColor",Rgb(night ? 0x294661 : 0x9eafc2));
            Emit(cyan,night ? new Color(.014f,.55f,.91f) : new Color(.004f,.115f,.185f));
            Emit(panels,night ? new Color(.026f,.095f,.182f) : new Color(.135f,.175f,.228f));
            Emit(wall,night ? new Color(.0007f,.0015f,.004f) : new Color(.017f,.022f,.029f));
        }
    }
}
