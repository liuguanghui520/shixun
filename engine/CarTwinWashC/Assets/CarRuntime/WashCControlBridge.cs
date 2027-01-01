using System;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;
using UnityEngine;
using UnityEngine.Scripting;

namespace CarTwin.Runtime
{
    // Fixed, flat, type-checked local presentation protocol. Reject partial
    // settings, duplicate/extra keys and non-finite numbers before any action.
    internal sealed class WashCRequest
    {
        static readonly Regex token=new Regex(
            "\\G\\s*\"(op|camera|loop|spray|rate)\"\\s*:\\s*(\"[A-Za-z]+\"|true|false|(?:0|[1-9][0-9]*)(?:\\.[0-9]+)?(?:[Ee][+-]?[0-9]+)?)\\s*([,}])");
        internal string op,camera;
        internal float rate;
        internal bool spray,loop;
        internal static WashCRequest Parse(string json)
        {
            if(string.IsNullOrEmpty(json)||json.Length>256)return null;
            string s=json.Trim();
            if(s.Length<2||s[0]!='{'||s[s.Length-1]!='}')return null;
            int mask=0,k=1;
            var r=new WashCRequest();
            while(k<s.Length)
            {
                Match m=token.Match(s,k);
                if(!m.Success||m.Index!=k)return null;
                k+=m.Length;
                if((m.Groups[3].Value=="}")!=(k==s.Length))return null;
                string key=m.Groups[1].Value, val=m.Groups[2].Value;
                int bit=key=="op"?1:key=="camera"?2:key=="rate"?4:key=="loop"?8:16;
                if((mask&bit)!=0)return null;
                mask|=bit;
                if(bit<4)
                {
                    if(val[0]!='"')return null;
                    var text=val.Substring(1,val.Length-2);
                    if(bit==1)r.op=text;else r.camera=text;
                }
                else if(bit==4)
                {
                    if(!float.TryParse(val,NumberStyles.Float,CultureInfo.InvariantCulture,out r.rate) ||
                       !(r.rate>=.5f && r.rate<=2f))return null;
                }
                else
                {
                    if(val!="true" && val!="false")return null;
                    if(bit==8)r.loop=val=="true";else r.spray=val=="true";
                }
            }
            switch(r.op)
            {
                case "settings": return mask==29?r:null;
                case "camera":
                    if(mask!=3)return null;
                    switch(r.camera)
                    {
                        case "auto":case "manual":case "wide":case "rotate":
                        case "contact":case "follow":case "top":case "reflect":return r;
                        default:return null;
                    }
                case "start":case "stop":case "pause":case "resume":case "reset":return mask==1?r:null;
                default:return null;
            }
        }
    }

    public sealed partial class CarBridge
    {
        readonly WashCControl washing=new WashCControl();
        double nextWashReport;
        bool washOwned,contactC,sprayingC;
        string pendingWashView;
        static readonly Vector3 WashNormal=new Vector3(0,.68f,-.733212f).normalized;
        static readonly Vector3 WashSlope=Vector3.Cross(Vector3.right,WashNormal);
        static readonly Vector3 WashFace=SolarPark.Trial+Vector3.up*3.5f+.35f*WashNormal;
        Vector3 BrushCenter => brushPivot?brushPivot.position:Vector3.zero;
        Vector3 BrushAxis => brushPivot?brushPivot.forward:Vector3.forward;
        bool AtWash => Site!=null && Site.Mode=="work" && state.vehicleId=="CAR_001";
        bool SafeWash => AtWash && currentShot==0 && !opening && !scene.tour && !scene.aerial &&
            state.speed==0f && state.engine && !state.leftDoor && !state.rightDoor && Simulation(state) &&
            (DrivingD ? DriveDJob && DriveDJobActive : track.Metres<=.015f) && vehicle.HasWashTool && brushPivot;
        bool CanStartWash => SafeWash && !washing.Active && !washOwned && vehicle.ReadyToDrive &&
            !pvBrush && pvArm==0f;
#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void CarWashC(string json);
#endif
        [Serializable]
        sealed class WashCReport
        {
            public string vehicleId,phase,camera,reason,trialMode;
            public bool glintAfter;
            public int frameCount;
            public bool active,paused,loop,spray,brush,contact,sprayActual,manualReady;
            public float phaseT,rate,progress,armActual,seat01,lift01,turn01,laneU,distanceM,carYaw,wheelDegrees,spinDegrees,rpm;
            public Vector3 rollerCenter,rollerAxis,carRoot;
        }
        readonly WashCReport washStatus=new WashCReport();
        string WashSnapshot(string reason)
        {
            var v=washStatus;
            var p=washing.Current;
            v.vehicleId=state.vehicleId;v.frameCount=Time.frameCount;v.phase=washing.Phase;
            v.phaseT=washing.PhaseT;v.active=washing.Active;v.paused=washing.Paused;
            v.loop=washing.Loop;v.spray=washing.Spray;v.rate=washing.Rate;v.camera=washing.Camera;
            v.trialMode=Site?.TrialMode??"";v.glintAfter=Site!=null && Site.WashGlint && v.trialMode=="glint";
            v.progress=Site?.Wash?.Progress??0f;v.armActual=vehicle?.ArmActual??0f;
            v.brush=washing.Running;v.reason=reason;
            v.contact=contactC&&washing.Wiping;v.sprayActual=sprayingC&&v.contact;
            v.spinDegrees=washing.Spin;v.rpm=(float)washing.Rpm;
            v.seat01=p.seat;v.lift01=p.lift;v.turn01=p.turn;v.laneU=p.lane;
            v.rollerCenter=BrushCenter;v.rollerAxis=BrushAxis;v.manualReady=CanStartWash;
            v.distanceM=Vector3.Dot(BrushCenter-WashFace,WashNormal);
            v.carRoot=vehicleRoot.position;v.carYaw=vehicleRoot.eulerAngles.y;
            v.wheelDegrees=(float)(vehicle?.WashWheelDegrees??0);
            return JsonUtility.ToJson(v);
        }
#if UNITY_EDITOR
        public string WashCProof() => WashSnapshot("");
#endif
        void ReportWash(string reason="")
        {
            nextWashReport=Time.unscaledTimeAsDouble+.125;
#if UNITY_WEBGL && !UNITY_EDITOR
            CarWashC(WashSnapshot(reason));
#endif
        }
        [Preserve]
        public void SetWashC(string json)
        {
            if(!AtWash)return;
            var request=WashCRequest.Parse(json);
            if(request==null){ReportWash("invalid");return;}
            if(FlowFActive)
            {
                if(request.op=="stop")ExitFlowF("interrupted");
                else ReportWash("reserved");
                return;
            }
            if(DrivingD)
            {
                if(!DriveDJobActive){ReportWash("blocked");return;}
                // Never allow the standalone replay or loop controls to take
                // over a single, reserved manoeuvre started with F.
                if(request.op=="stop"){StopDriveDJob();return;}
                if(request.op!="camera" && request.op!="pause" && request.op!="resume")
                {ReportWash("reserved");return;}
            }
            switch(request.op)
            {
                case "settings":
                    washing.Rate=request.rate;washing.Loop=request.loop;washing.Spray=request.spray;
                    break;
                case "camera":
                    washing.Camera=request.camera;
                    sweep=lift=0;scale=1;
                    break;
                case "start":
                    if(!CanStartWash){ReportWash("blocked");return;}
                    if(washing.Phase=="done")Site.Wash.Reset();
                    pendingWashView=null;
                    washing.Start();
                    sweep=lift=0;scale=1;
                    break;
                case "pause":
                    if(!washing.Pause(true)){ReportWash("blocked");return;}
                    break;
                case "resume":
                    if(!SafeWash || !washing.Pause(false)){ReportWash("blocked");return;}
                    break;
                case "stop": washing.Stop(); break;
                case "reset":
                    if(washing.Active||washOwned){ReportWash("blocked");return;}
                    washing.Reset();Site.Wash.Reset();
                    break;
            }
            ReportWash();
        }

        // Retain the old scene and wait for the safe return on ordinary view
        // changes. A new car, field or external source instead destroys the
        // presentation immediately. Never replay a command into a new owner.
        void DiscardWash()
        {
            if(DriveDJobActive && AtWash){CancelDriveDJob();return;}
            pendingWashView=null;
            bool report=washing.Active||washOwned;
            washing.Reset();washOwned=contactC=sprayingC=false;
            if(report)
            {
                vehicle?.EndWashC();StowEquipment();
                if(track!=null && Site!=null)
                {
                    track.WashPosition(new WashCLane(default),state.headlight,state.engine);
                    Site.WashClearance=Site.WashGlint=false;
                    Site.Wash.Frame(0,false,false,false,false,BrushCenter,BrushAxis,brushPivot,picture.Tier);
                }
                ReportWash("released");
            }
        }
        bool DriveWash(float dt)
        {
            if(!washing.Active)return false;
            if(!SafeWash)washing.Stop();
            string before=washing.Phase;
            washing.Tick(dt);
            if(washing.Phase!=before || washing.NewCycle) nextWashReport=0;
            if(washing.NewCycle)Site.Wash.Reset();
            WashCLane point=new WashCLane(washing.Current);
            track.WashPosition(point,state.headlight,state.engine);
            vehicle.SetDynamics(false,0,0,0,VisualNight);
            vehicle.PoseWashC(washing,point);
            pvArm=washing.Current.arm;pvBrush=washing.Running;washOwned=true;
            return true;
        }
        void WashFeedback(float dt)
        {
            if(Site==null)return;
            var p=washing.Current;
            Vector3 o=BrushCenter-WashFace;
            float d=Vector3.Dot(o,WashNormal);
            // Coverage must follow the actual rotating head, never the
            // timeline alone. Reject a detached, wrong or tilted transform.
            contactC=washing.Wiping && brushPivot && Mathf.Abs(d-.496f)<=.0015f &&
                Mathf.Abs(Vector3.Dot(BrushAxis,Vector3.right))>.99999f &&
                Mathf.Abs(Vector3.Dot(BrushAxis,WashNormal))<.0005f &&
                Mathf.Abs(o.x-p.lane)<.003f &&
                Mathf.Abs(Vector3.Dot(o,WashSlope)-(5*p.lift-2.5f))<.003f;
            sprayingC=contactC && washing.Spray;
            Site.Wash.Frame(washOwned?washing.Delta:dt,contactC,washing.Paused,sprayingC,
                            washing.Running,BrushCenter,BrushAxis,brushPivot,picture.Tier);
            bool finished=washOwned&&!washing.Active;
            if(finished)
            {
                vehicle.EndWashC();washOwned=false;StowEquipment();
            }
            // One hard cut after a complete, non-looping cycle only. The
            // optics, geometry and capture must all see the same real pose.
            Site.WashClearance=vehicle.HoldsMirror || washing.Active;
            Site.WashGlint=!FlowFActive && !Site.WashClearance && washing.Phase=="done" &&
                (washing.Camera=="auto" || washing.Camera=="reflect") && CanStartWash &&
                (SkyPhase==0 || SkyPhase==1) && picture.Tier>=3 &&
                picture.Settings.reflections && picture.Settings.reflectionStrength>0;
            if(finished)
            {
                ReportWash();
                string viewRequest=pendingWashView;pendingWashView=null;
                if(!string.IsNullOrEmpty(viewRequest))SetStation(viewRequest);
            }
            else if(AtWash && Time.unscaledTimeAsDouble>=nextWashReport)ReportWash();
        }
    }
}
