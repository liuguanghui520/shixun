using System.Collections.Generic;
using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // RS uses authored pivots and shared static finishes. Only interactive slots are instanced.
    internal sealed class RSVehicle : IVehicleView, System.IDisposable
    {
        readonly struct Pivot
        {
            readonly Transform node;
            readonly Quaternion rest;
            public Pivot(Transform t) { node=t; rest=t.localRotation; }
            public void Rotate(Vector3 axis,float degrees) =>
                node.localRotation=rest*Quaternion.AngleAxis(degrees,axis);
        }

        readonly Transform modelTransform;
        readonly Pivot left,right,knuckleL,knuckleR,steering,needle,wing,fl,fr,rl,rr;
        readonly Material paint=VehicleFinish.Instance("Paint_GuardsRed");
        readonly Material head=VehicleFinish.Instance("Light_Head_On");
        readonly Material tail=VehicleFinish.Instance("Light_Tail_On");
        readonly Material display=VehicleFinish.Instance("Display_On");
        readonly List<Material> glass=new List<Material>();
        const float ProjectorZ=2.225f;
        readonly Light[] beams=new Light[2];
        readonly Light[] tailSpill=new Light[2];
        static readonly Vector3 RollCenter=new Vector3(0f,.33f,0f);
        static readonly int EmissionId=Shader.PropertyToID("_EmissionColor");
        static readonly int BaseColorId=Shader.PropertyToID("_BaseColor");
        static readonly int CullId=Shader.PropertyToID("_Cull");
        readonly Color headOff=VehicleFinish.Shared("Light_Head_Off").GetColor(BaseColorId);
        Color headOn,headEmission,tailEmission;
        float lampPower=1f;
        float leftOpen,rightOpen,deflection,steer,frontRoll,rearRoll;
        bool isOnline=true,isHeadlight,isEngine,isNight,dynamicsEnabled,woodland;
        float targetRoll,targetPitch,targetHeave;
        float currentRoll,currentPitch,currentHeave;
        public Transform SprungBody => modelTransform;
        public bool Flap;
        public float ManualSteer,RouteSteer;

        public RSVehicle(Transform root)
        {
            var source=Resources.Load<GameObject>("RS/GT3RS");
            if(!source) throw new System.InvalidOperationException("Missing RS/GT3RS prefab");
            var model=Object.Instantiate(source,root,false);
            modelTransform=model.transform;
            var nodes=new Dictionary<string,Transform>();
            foreach(var t in model.GetComponentsInChildren<Transform>(true)) nodes[t.name]=t;
            Pivot Find(string name) => new Pivot(nodes[name]);
            left=Find("Door_L"); right=Find("Door_R"); wing=Find("Wing_Flap");
            var knuckleNodeFL=nodes["Knuckle_FL"];
            var knuckleNodeFR=nodes["Knuckle_FR"];
            var knuckleNodeRL=nodes["Knuckle_RL"];
            var knuckleNodeRR=nodes["Knuckle_RR"];
            knuckleL=new Pivot(knuckleNodeFL); knuckleR=new Pivot(knuckleNodeFR);
            steering=Find("SteeringWheel"); needle=Find("SpeedNeedle");
            fl=Find("Wheel_FL"); fr=Find("Wheel_FR"); rl=Find("Wheel_RL"); rr=Find("Wheel_RR");
            var slots=new Dictionary<string,Material> {
                {paint.name,paint},{head.name,head},{tail.name,tail},{display.name,display}
            };
            var panes=new Dictionary<string,Material[]>();
            int windows=0;
            foreach(var r in model.GetComponentsInChildren<MeshRenderer>(true))
            {
                var mats=r.sharedMaterials;
                if(mats.Length==1 && (mats[0].name=="Glass_Laminated" || mats[0].name=="Glass_Side"))
                {
                    var key=mats[0].name;
                    if(!panes.TryGetValue(key,out var pair))
                    {
                        var gloss=VehicleFinish.Glass(key,out var filter);
                        pair=panes[key]=new[]{filter,gloss};
                        glass.AddRange(pair);
                    }
                    // One submesh per pane, transmission before additive reflection on all windows.
                    r.sharedMaterial=pair[0];
                    var layer=Geometry.Node("Glass highlights",r.transform,Vector3.zero).gameObject;
                    layer.AddComponent<MeshFilter>().sharedMesh=r.GetComponent<MeshFilter>().sharedMesh;
                    layer.AddComponent<MeshRenderer>().sharedMaterial=pair[1];
                    ++windows;
                    continue;
                }
                bool changed=false;
                for(int i=0;i<mats.Length;i++)
                    if(slots.TryGetValue(mats[i].name,out var instance)) { mats[i]=instance; changed=true; }
                if(changed) r.sharedMaterials=mats;
            }
            // Detach all four unsprung knuckle/wheel assemblies to vehicleRoot after material binding.
            knuckleNodeFL.SetParent(root,true);
            knuckleNodeFR.SetParent(root,true);
            knuckleNodeRL.SetParent(root,true);
            knuckleNodeRR.SetParent(root,true);
            for(int i=0;i<2;i++)
            {
                int side=i==0?-1:1;
                var socket=Geometry.Node("RS projector "+i,modelTransform,new Vector3(.653f*side,.589f,ProjectorZ));
                socket.localRotation=Quaternion.Euler(13,side*6,0);
                var b=beams[i]=socket.gameObject.AddComponent<Light>();
                b.type=LightType.Spot; b.spotAngle=54f; b.innerSpotAngle=25f;
                b.range=44f; b.color=Studio.Rgb(0xc8eaff); b.intensity=6.5f; b.shadows=LightShadows.None;

                var tailNode=Geometry.Node("RS tail spill "+i,modelTransform,new Vector3(.52f*side,.56f,-2.28f));
                var t=tailSpill[i]=tailNode.gameObject.AddComponent<Light>();
                t.type=LightType.Point; t.range=3.6f; t.color=Studio.Rgb(0xff162a);
                t.intensity=.15f; t.shadows=LightShadows.None; t.enabled=false;
            }
            Debug.Log($"[RS] GT3 RS 992 ready: {nodes.Count} nodes, {windows} layered panes");
        }

        public void Woodland(bool active)
        {
            if(woodland==active) return;
            woodland=active;
            // The foremost splitter reaches +2.286 m. Start the entire forward
            // cone clear of it, in body space so this holds under pitch/roll.
            foreach(var b in beams)
            {
                var socket=b.transform;
                var p=socket.localPosition;
                p.z=active?2.32f:ProjectorZ;
                socket.localPosition=p;
            }
            UpdateLights();
        }

        void UpdateLights()
        {
            foreach(var b in beams)
            {
                b.enabled=isHeadlight && lampPower>0f;
                b.intensity=(isNight?14.5f:woodland?1.1f:6.5f)*lampPower;
            }
            // AutumnRoad already projects a full-width _TailGlow from the car
            // pose, day and night. The two unshadowed points only light the
            // bumper from inside. Keep the original emitters and road pass.
            bool tailOn=!woodland && isOnline && (isHeadlight || isEngine);
            float tailIntensity=woodland?0f:isNight?(isHeadlight?2.4f:.95f):.15f;
            foreach(var t in tailSpill)
            {
                t.enabled=tailOn && lampPower>0f;
                t.intensity=tailIntensity*lampPower;
            }
        }

        public void SetDynamics(bool enabled,float lateralG,float longitudinalG,float jointImpulse,bool night)
        {
            bool nightChanged=night!=isNight;
            isNight=night;
            if(nightChanged) UpdateLights();
            dynamicsEnabled=enabled;
            if(enabled)
            {
                targetRoll=Clamp(lateralG*2.1f,-1.45f,1.45f);
                // Left-handed +X rotation pitches the nose down (dive). Braking (longG < 0) gives positive pitch.
                targetPitch=Clamp(-longitudinalG*1.35f,-0.75f,0.75f);
                targetHeave=Clamp(jointImpulse,-0.008f,0.008f);
            }
            else
            {
                targetRoll=0f;
                targetPitch=0f;
                targetHeave=0f;
            }
        }

        public void Apply(Telemetry s)
        {
            VehicleFinish.ApplyPreset(paint,s.vehicleId=="CAR_002"?"Paint_GuardsRed":
                s.vehicleId=="CAR_003"?"Paint_Silver":"Paint_OceanBlue");
            paint.SetFloat(CullId,0);
            // A normal Apply (including a skip or replay) owns the entire light
            // state again. Copy the authored endpoints, never a faded sample.
            VehicleFinish.SetLights(head,tail,s);
            lampPower=1f;
            if(s.headlight)
            {
                headOn=head.GetColor(BaseColorId);
                headEmission=head.GetColor(EmissionId);
                tailEmission=tail.GetColor(EmissionId);
            }
            VehicleFinish.ApplyPreset(display,s.engine?"Display_On":"Display_Off");
            head.SetFloat(CullId,0);
            tail.SetFloat(CullId,0);
            display.SetFloat(CullId,0);
            isOnline=s.online;
            isHeadlight=s.headlight;
            isEngine=s.engine;
            UpdateLights();
        }

        // Call after Apply with the hero headlights on. The director supplies
        // the ramp. One perceptual drive controls both HDR emitters and spills.
        public void IntroLights(float amount)
        {
            if(!isHeadlight) return;
            float drive=float.IsNaN(amount) ? 0f : Clamp01(amount);
            float power=drive*drive;
            if(power==lampPower) return;
            lampPower=power;
            head.SetColor(BaseColorId,Color.LerpUnclamped(headOff,headOn,drive));
            head.SetColor(EmissionId,headEmission*power);
            tail.SetColor(EmissionId,tailEmission*power);
            UpdateLights();
        }

        public void Animate(Telemetry s,float dt)
        {
            if(isOnline!=s.online) { isOnline=s.online; UpdateLights(); }
            float k=1f-Exp(-dt*7.5f);
            float kHeave=1f-Exp(-dt*18f);
            currentRoll=Lerp(currentRoll,targetRoll,k);
            currentPitch=Lerp(currentPitch,targetPitch,k);
            currentHeave=Lerp(currentHeave,targetHeave,kHeave);
            if(!dynamicsEnabled && Abs(currentRoll)<1e-4f && Abs(currentPitch)<1e-4f && Abs(currentHeave)<1e-5f)
            {
                currentRoll=currentPitch=currentHeave=0f;
                modelTransform.localRotation=Quaternion.identity;
                modelTransform.localPosition=Vector3.zero;
            }
            else
            {
                Quaternion q=Quaternion.Euler(currentPitch,0f,currentRoll);
                modelTransform.localRotation=q;
                modelTransform.localPosition=RollCenter-q*RollCenter+new Vector3(0f,currentHeave,0f);
            }
            leftOpen=MoveTowards(leftOpen,s.leftDoor?1:0,dt*1.62f);
            rightOpen=MoveTowards(rightOpen,s.rightDoor?1:0,dt*1.62f);
            left.Rotate(Vector3.up,SmoothStep(0,64,leftOpen));
            right.Rotate(Vector3.up,-SmoothStep(0,64,rightOpen));
            deflection=MoveTowards(deflection,Flap?1:0,dt*2.3f);
            wing.Rotate(Vector3.right,-SmoothStep(0,26,deflection));
            steer=MoveTowards(steer,Abs(ManualSteer)>.01f?ManualSteer:RouteSteer,dt*92);
            knuckleL.Rotate(Vector3.up,steer); knuckleR.Rotate(Vector3.up,steer);
            steering.Rotate(Vector3.forward,-steer*10.5f);
            float speed=s.online && s.engine?s.speed:0;
            needle.Rotate(Vector3.forward,-250*Clamp01(speed/240f));
            if(speed<=0) return;
            float travelled=speed*dt/3.6f;
            frontRoll=Repeat(frontRoll+travelled/.35025f*Rad2Deg,360);
            rearRoll=Repeat(rearRoll+travelled/.3672f*Rad2Deg,360);
            fl.Rotate(Vector3.right,frontRoll); fr.Rotate(Vector3.right,frontRoll);
            rl.Rotate(Vector3.right,rearRoll); rr.Rotate(Vector3.right,rearRoll);
        }

        public void Dispose()
        {
            foreach(var m in glass) Object.Destroy(m);
            Object.Destroy(paint); Object.Destroy(head); Object.Destroy(tail); Object.Destroy(display);
        }
    }
}
