using System;
using UnityEngine;
using UnityEngine.Scripting;
using System.Runtime.InteropServices;
using static UnityEngine.Mathf;
namespace CarTwin.Runtime {
 public sealed partial class CarBridge {
    [Serializable] sealed class RepairInput { public string op="",camera="";public float time=0; }
    [Serializable] sealed class RepairState {
        public float time,duration=24,angle,errorMM;
        public bool playing,engaged,reset;
        public int stage;
        public string camera="auto";
    }
#if UNITY_WEBGL && !UNITY_EDITOR
    [DllImport("__Internal")] static extern void CarTwinRepair(string json);
#endif
    readonly RepairState job=new RepairState();
    float reportIn,holdTime;
    bool InRepair=>Site!=null&&Site.Mode=="repair";
    bool AllowedRepair()=>Site!=null&&!scene.tour&&!scene.aerial&&!opening&&state.vehicleId=="CAR_002"&&state.speed==0&&
        state.engine&&!state.leftDoor&&!state.rightDoor&&!pvTail&&!pvRearLeft&&!pvRearRight&&
        (state.source=="local"||state.source=="sim"&&state.online);
    void StartRepair(){
        StowEquipment();job.time=reportIn=holdTime=0;job.playing=true;job.camera="auto";vehicle.ManualSteer=0;
    }
    void LeaveRepair(){
        if(!InRepair)return;
        if(DriveDJobActive){CancelDriveDJob();return;}
        job.playing=false;Site.Mode="normal";
        sweep=lift=0;scale=1;vehicle.RouteSteer=0;
        track.Dock();
    }
    [Preserve] public void SetRepair(string json){
        if(!InRepair||!AllowedRepair()||string.IsNullOrEmpty(json)||json.Length>600)return;
        RepairInput cmd;try{cmd=JsonUtility.FromJson<RepairInput>(json);}catch(ArgumentException){return;}
        if(cmd==null||!Finite(cmd.time))return;
        if(FlowFActive){
            if(cmd.op=="stop")ExitFlowF("interrupted");
            return;
        }
        if(DrivingD && cmd.op!="camera"){
            if(cmd.op=="stop")StopDriveDJob();
            else if(cmd.op=="pause"||cmd.op=="play")PauseDriveDJob(cmd.op=="pause");
            return;
        }
        switch(cmd.op){
            case "pause":job.playing=false;break;
            case "play":job.playing=true;if(job.time>=24)job.time=0;break;
            case "replay":job.time=0;job.playing=true;break;
            case "seek":job.time=Clamp(cmd.time,0,24);job.playing=false;break;
            case "camera":
                if(cmd.camera!="auto"&&cmd.camera!="wide"&&cmd.camera!="bed"&&cmd.camera!="tool")return;
                job.camera=cmd.camera;sweep=lift=0;scale=1;break;
            default:return;
        }
        reportIn=holdTime=0;
    }
    void TickRepair(float dt){
        if(DriveDJobActive)TickDriveDRepair(dt);
        else if(job.playing&&vehicle.ReadyToDrive){
            if(job.time>=24){
                holdTime+=dt;
                if(holdTime>=2.1f){job.time=0;holdTime=0;}
            }else job.time=Min(24,job.time+dt);
        }
        float t=job.time;
        float travel=ServiceRig.Drive(t);
        track.RepairStop(ServiceRig.Stop+Vector3.right*(8.4f-travel),displayed.headlight,displayed.engine);
        if(DriveDJobActive){
            vehicle.ServiceDelta(travel-driveDRepairTravel);
            driveDRepairTravel=travel;
        }else vehicle.ServicePose(travel);
        Site.Arm.Pose(vehicle.SprungBody,t);
        job.stage=t<5?0:t<9?1:t<13?2:t<14.4f?3:t<16.1f?4:t<18?5:t<23.4f?6:7;
        job.angle=Site.Arm.Angle;job.errorMM=Site.Arm.ErrorMM;
        job.engaged=t>=14.4f&&t<=16.35f&&job.errorMM<.15f;
        job.reset=t>=16.1f;
        reportIn-=dt;
        if(reportIn<=0){
#if UNITY_WEBGL && !UNITY_EDITOR
            CarTwinRepair(JsonUtility.ToJson(job));
#endif
            reportIn=.089f;
        }
    }
    void RepairFrame(out Vector3 focus,out Vector3 offset,out float fov,out float cap,string shot=null){
        float t=job.time;
        var socket=ServiceRig.Socket;
        var rear=vehicleRoot.position+new Vector3(1.64f,1.16f,.12f);
        var mount=vehicleRoot.position+new Vector3(1.42f,1.075f,.25f);
        string mode=shot??job.camera;
        if(mode=="auto")mode=t<4.66f?"arrival":t<7.27f?"bed":t<9.55f?"reach":t<13.35f?"tool":
                              t<15.91f?"insert":t<17.94f?"confirm":t<20.1f?"reach":t<22.9f?"bed":"wide";
        cap=15;fov=37;
        switch(mode){
            case "arrival":{
                float u=ServiceRig.Ease(0,4.85f,t);
                focus=vehicleRoot.position+new Vector3(.42f,1.30f,.42f);
                offset=Vector3.Lerp(new Vector3(-6.6f,1.66f,-6.84f),new Vector3(-4.9f,1.24f,-5.8f),u);
                cap=28;break;
            }
            case "bed":{
                float u=ServiceRig.Ease(5.5f,7.35f,t)*(1-ServiceRig.Ease(20,22.95f,t));
                focus=rear+new Vector3(.03f,.39f*u,.09f*u);
                offset=Vector3.Lerp(new Vector3(1.15f,1.32f,-1.16f),new Vector3(1.89f,.71f,-1.65f),u);
                fov=42;cap=7;break;
            }
            case "reach":{
                focus=Vector3.Lerp(mount,socket,.44f)+Vector3.up*.18f;
                offset=new Vector3(2.38f,.71f,-1.28f);fov=40;cap=8;break;
            }
            case "insert":{
                float u=ServiceRig.Ease(13.35f,16.1f,t);
                focus=socket+new Vector3(-.004f,.003f,-.031f);
                offset=Vector3.Lerp(new Vector3(.215f,.064f,-.163f),new Vector3(.164f,.038f,-.108f),u);
                fov=34;cap=2;break;
            }
            case "confirm":{
                // See around the wrist and keep both the top slot and the actual lamp in frame.
                float u=ServiceRig.Ease(15.91f,17.94f,t);
                focus=socket+new Vector3(-.091f,-.014f,-.019f);
                offset=Vector3.Lerp(new Vector3(-.144f,.133f,-.254f),new Vector3(-.201f,.196f,-.365f),u);
                fov=34;cap=3;break;
            }
            case "tool":{
                float u=ServiceRig.Ease(9.55f,13,t)*(1-ServiceRig.Ease(16.1f,17.9f,t));
                focus=socket+new Vector3(-.059f,-.024f,-.041f);
                offset=Vector3.Lerp(new Vector3(.435f,.165f,-.468f),new Vector3(.323f,.103f,-.314f),u);
                fov=36;cap=3;break;
            }
            default:
                focus=vehicleRoot.position+new Vector3(.48f,1.49f,.62f);
                offset=new Vector3(5.37f,2.18f,-4.90f);fov=36;cap=26;break;
        }
    }
 }
}
