using System;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        bool pvRearLeft,pvRearRight,pvTail,pvBrush;
        float pvArm,pvPan,pvTilt;
        Transform wheelPivot,doorPivot,tailPivot,brushPivot,panPivot,tiltPivot;
        string modelName;

        void BindVehicle(string id)
        {
            var next=new PVVehicle(vehicleRoot,id);
            finish?.Dispose();
            finish=null;
            vehicle?.Dispose();
            vehicle=next;
            vehicle.Woodland(scene.field && scene.autumn);
            var rig=vehicle.SprungBody.parent;
            modelName=vehicle.SprungBody.GetChild(0).name;
            wheelPivot=doorPivot=tailPivot=brushPivot=panPivot=tiltPivot=null;
            foreach(var node in rig.GetComponentsInChildren<Transform>(true))
                switch(node.name) {
                    case "Wheel_FL": wheelPivot=node; break;
                    case "Door_FL": doorPivot=node; break;
                    case "Tailgate": tailPivot=node; break;
                    case "PV10_Brush_Roll": brushPivot=node; break;
                    case "CameraPan": panPivot=node; break;
                    case "CameraTilt": tiltPivot=node; break;
                }
            foreach(var part in rig.GetComponentsInChildren<Renderer>(true))
            {
                if(!(part is MeshRenderer) && !(part is SkinnedMeshRenderer)) continue;
                if(part.gameObject.layer!=29) part.gameObject.layer=28;
                var materials=part.sharedMaterials;
                bool pane=materials.Length>0 && Array.TrueForAll(materials,m=>m && m.renderQueue>=3000);
                if(pane) part.shadowCastingMode=ShadowCastingMode.Off;
                else if(part.shadowCastingMode!=ShadowCastingMode.Off) part.shadowCastingMode=ShadowCastingMode.On;
                part.receiveShadows=true;
            }
            rsCamera="normal";
            lookYaw=lookPitch=pvPan=pvTilt=0;
            cabinZoom=desiredZoom=zoom=1;
            StowEquipment();
            studio.Vehicle(id);
        }

        void StowEquipment()
        {
            pvRearLeft=pvRearRight=pvTail=pvBrush=false;
            pvArm=0;
            vehicle.Equipment(false,false,false,0,false,pvPan,pvTilt);
        }

        // Local inspection state never becomes a vehicle command.
        void SetEquipment(RSOptions options)
        {
            bool parked=!DrivingD && state.speed==0 && !scene.tour && !opening;
            bool pickup=parked && state.vehicleId=="CAR_002";
            bool rover=state.vehicleId=="CAR_003";
            pvRearLeft=pickup && options.rearLeft;
            pvRearRight=pickup && options.rearRight;
            pvTail=pickup && options.tail;
            pvArm=parked && state.vehicleId=="CAR_001"?Clamp01(options.arm):0;
            if(Site!=null && (Site.Mode!="work" || track.Metres>.015f || (state.source!="sim" && state.source!="local")))
                pvArm=0;
            if(Site==null && vehicle.HoldsMirror) pvArm=0;
            pvBrush=pvArm>=.99f && options.brush;
            pvPan=rover?Clamp(options.pan,-180,180):0;
            pvTilt=rover?Clamp(options.tilt,-45,60):0;
            vehicle.Equipment(pvRearLeft,pvRearRight,pvTail,pvArm,pvBrush,pvPan,pvTilt);
        }

#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void CarTwinPV(string json);
        [Serializable] sealed class PVSnapshot
        {
            public string vehicleId,model;
            public int frameCount;
            public float armActual;
            public bool rearLeft,rearRight,tail,brush;
            public float speed,arm,pan,tilt,wheelAngle,doorAngle,tailAngle,brushAngle,brushX,panAngle,tiltAngle;
        }
        readonly PVSnapshot pvStatus=new PVSnapshot();
        bool pendingArmReport;
        static float Axis(Transform node,int axis) => node?DeltaAngle(0,node.localEulerAngles[axis]):0;
        void ReportVehicle()
        {
            var v=pvStatus;
            // SetField can report before Update in this frame. If the arm
            // has changed since then, publish the latest value next frame.
            if(state.vehicleId=="CAR_001" && v.vehicleId==state.vehicleId && v.frameCount==Time.frameCount)
            {
                if(v.armActual!=vehicle.ArmActual || v.arm!=pvArm || v.brush!=pvBrush) pendingArmReport=true;
                return;
            }
            pendingArmReport=false;
            v.vehicleId=state.vehicleId; v.model=modelName; v.speed=displayed.speed;
            v.frameCount=Time.frameCount; v.armActual=vehicle.ArmActual;
            v.rearLeft=pvRearLeft; v.rearRight=pvRearRight; v.tail=pvTail;
            v.arm=pvArm; v.brush=pvBrush; v.pan=pvPan; v.tilt=pvTilt;
            v.wheelAngle=Axis(wheelPivot,0); v.doorAngle=Axis(doorPivot,1);
            v.tailAngle=Axis(tailPivot,0); v.brushAngle=Axis(brushPivot,2);
            v.panAngle=-Axis(panPivot,1); v.tiltAngle=-Axis(tiltPivot,0);
            v.brushX=brushPivot?vehicleRoot.InverseTransformPoint(brushPivot.position).x:0;
            CarTwinPV(JsonUtility.ToJson(v));
        }
#endif
    }
}
