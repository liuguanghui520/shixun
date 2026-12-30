using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed partial class ServiceRig
    {
        // In the normal drive renderer the cabinet only exists in repair
        // mode. During the story keep it and the stowed arm independently
        // visible. Do not sample Pose or mutate the repair receipt/history.
        internal void DrawFlowF(Vector3 eye,Transform pickup,bool repaired)
        {
            int index=repaired?7*(frames-1):0;
            var tip=Vector3.zero;
            if(pickup && (eye-pickup.position).sqrMagnitude<120*120)
            {
                float d=(eye-pickup.position).sqrMagnitude;
                int lod=d>23*23?2:d>8*8?1:0;
                var arm=pickup.localToWorldMatrix*Matrix4x4.Translate(pos[0]);
                DrawAxial(parts[lod,0],arm,28);
                for(int i=1;i<=6;i++)
                {
                    arm*=Matrix4x4.TRS(pos[i],Quaternion.AngleAxis(samples[index+i-1],axes[i]),Vector3.one);
                    DrawAxial(parts[lod,i],arm,28);
                }
                DrawAxial(parts[lod,7],arm,28);
                DrawAxial(parts[lod,8],arm,28);
                tip=arm.MultiplyPoint3x4(Vector3.right*.19f);
                if(lod==0)
                {
                    if(!driver)MakeRetainer();
                    var rest=arm*Matrix4x4.Rotate(Quaternion.AngleAxis(90f,Vector3.up));
                    DrawAxial(hub,rest,28);
                    DrawAxial(ram,rest,28);
                    DrawAxial(driver,rest,28);
                }
            }
            float distance=(eye-Socket).sqrMagnitude;
            int detail=distance>35*35?2:distance>12*12?1:0;
            Vector3 delta=tip-Socket;
            float lockAngle=repaired?90f:0f;
            surface.SetVector(TipId,new Vector4(delta.x,delta.y,delta.z,lockAngle));
            surface.SetVector(Signals,new Vector4(0,repaired?1:0,0,repaired?24:0));
            var anchor=Matrix4x4.Translate(Socket);
            DrawAxial(parts[detail,9],anchor,0);
            DrawAxial(parts[detail,10],anchor*Matrix4x4.Rotate(Quaternion.AngleAxis(-lockAngle,Vector3.forward)),0);
            DrawAxial(parts[detail,11],anchor,0);
            DrawAxial(parts[detail,12],Matrix4x4.Translate(DriveDSite.Repair),0);
            if(detail==0)
            {
                if(!driver)MakeRetainer();
                DrawAxial(keeper,anchor,0);
                DrawAxial(screw,anchor,0);
            }
        }
    }

    public sealed partial class CarBridge
    {
        // Resolve the real plate on the same flags used by SolarPark. Both
        // service mirrors normally face south. The east plate levels for
        // vehicle clearance and remains level while the pickup is parked.
        Vector3 FlowFPlate(bool east)
        {
            if(!east)return WashCEffects.Face;
            var pin=DriveDSite.Repair;
            var n=DriveDSite.Normal(DriveDSite.RepairId,Site.BayFlags,pin,
                RenderSettings.sun?-RenderSettings.sun.transform.forward:Vector3.up,VisualNight);
            return pin+Vector3.up*3.5f+n*.35f;
        }

        void FlowFVisualFrame()
        {
            vehicle.FlowFAim=null;
            if(!FlowFActive || !DrivingD || Site==null || state.vehicleId!="CAR_003")return;
            bool east=FlowFStep=="inspect_east";
            if(!east && FlowFStep!="inspect_west")return;
            // Scan a strip inside the aperture on the selected plate only.
            // Settle over the east lock housing or the west glass centre.
            // PVVehicle converts this to a rate-limited physical yaw/tilt.
            float u=Clamp01(FlowFProgress);
            float s=SmoothStep(0,1,InverseLerp(.08f,.72f,u));
            float settle=SmoothStep(0,1,InverseLerp(.68f,.94f,u));
            var face=FlowFPlate(east);
            var slope=east && (Site.BayFlags&DriveDSite.Level)!=0 ? Vector3.forward : WashCEffects.Slope;
            var sweep=face+Vector3.right*Lerp(-1.85f,1.85f,s)+slope*Lerp(.74f,-.77f,s);
            vehicle.FlowFAim=Vector3.Lerp(sweep,east?ServiceRig.Socket:face,settle);
        }

        // Snapshot after placing the lens. Use the canvas coordinate system,
        // not CSS pixels or the browser's window. Never pin off-screen points
        // to a viewport edge, nor label the sky during a vehicle hand-off.
        void FlowFAnchors(out Vector3 east,out Vector3 west)
        {
            east=west=Vector3.zero;
            if(!FlowFActive || !DrivingD || !view || Site==null || !Site.FlowFVisual ||
               !string.IsNullOrEmpty(FlowFNext) || FlowFStep=="error" || FlowFStep=="exit" ||
               FlowFStep=="intro" || flowFLensId!=state.vehicleId || !flowFShowPlates)return;
            east=FlowFProject(FlowFPlate(true));
            west=FlowFProject(FlowFPlate(false));
        }

        Vector3 FlowFProject(Vector3 point)
        {
            var eye=view.transform.position;
            if(eye.z>DriveDSite.Wash.z || (point-eye).sqrMagnitude>42f*42f)return Vector3.zero;
            var p=view.WorldToViewportPoint(point);
            if(!Finite(p.x) || !Finite(p.y) || !Finite(p.z) || p.z<=view.nearClipPlane ||
               p.z>=view.farClipPlane || p.x<.025f || p.x>.975f || p.y<.04f || p.y>.96f)
                return Vector3.zero;
            return new Vector3(p.x,1f-p.y,1f);
        }
    }
}
