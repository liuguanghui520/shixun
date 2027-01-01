using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        // Scene nodes are resolved once on each model change. The articulated
        // points below then follow the actual pose, including closing travel.
        Transform pvCameraBody,pvCameraFL,pvCameraFR,pvCameraRL,pvCameraRR,pvCameraGate;
        Transform pvCameraHead,pvCameraElbow,pvCameraWrist,pvCameraRGB,pvCameraIR,pvCameraTilt;
        string pvCameraId;
        float pvOrbitOffset,pvElevationOffset;

        void BindPVFrame(Transform t)
        {
            switch(t.name)
            {
                case "Door_FL": pvCameraFL=t; break;
                case "Door_FR": pvCameraFR=t; break;
                case "Door_RL": pvCameraRL=t; break;
                case "Door_RR": pvCameraRR=t; break;
                case "Tailgate": pvCameraGate=t; break;
                case "PV10_Coupler_Release": pvCameraHead=t; break;
                case "PV10_Knuckle": pvCameraElbow=t; break;
                case "PV10_Wrist": pvCameraWrist=t; break;
                case "OpticalAxis_RGB": pvCameraRGB=t; break;
                case "OpticalAxis_Thermal": pvCameraIR=t; break;
                case "CameraTilt": pvCameraTilt=t; break;
            }
            for(int i=0;i<t.childCount;++i) BindPVFrame(t.GetChild(i));
        }

        void PreparePVCamera()
        {
            var body=vehicle.SprungBody!=null?vehicle.SprungBody:vehicleRoot;
            if(pvCameraId==state.vehicleId && body==pvCameraBody) return;
            pvCameraId=state.vehicleId;
            pvCameraBody=body;
            pvCameraFL=pvCameraFR=pvCameraRL=pvCameraRR=pvCameraGate=null;
            pvCameraHead=pvCameraElbow=pvCameraWrist=pvCameraRGB=pvCameraIR=pvCameraTilt=null;
            BindPVFrame(body);
        }

        void PVCabin(bool wash,bool rover,bool autumn,float pan,float tilt,float lens)
        {
            bool narrow=view.aspect<1.1f;
            Vector3 eye;
            Quaternion facing;
            if(rover)
            {
                // Virtual view midway between the two optical axes. Using the
                // live nodes allows the view to track the servos while driving.
                if(pvCameraRGB && pvCameraIR)
                {
                    facing=pvCameraRGB.rotation;
                    eye=(pvCameraRGB.position+pvCameraIR.position)*.5f;
                }
                else if(pvCameraTilt)
                {
                    facing=pvCameraTilt.rotation;
                    eye=pvCameraTilt.TransformPoint(new Vector3(0,.001f,.111f));
                }
                else
                {
                    facing=pvCameraBody.rotation*Quaternion.Euler(-Clamp(pvTilt,-45,60),-Clamp(pvPan,-180,180),0);
                    eye=pvCameraBody.TransformPoint(new Vector3(0,.754f,.382f))+
                        facing*new Vector3(0,.001f,.111f);
                }
                eye+=facing*Vector3.forward*.018f;
                view.nearClipPlane=.012f;
                view.fieldOfView=(narrow?75f:53f)*lens;
            }
            else
            {
                // Driver eye offsets measured from the steering-wheel hubs in
                // the review rig, converted from glTF -Z to Unity +Z.
                Vector3 wheel=wash?new Vector3(-.485f,1.88f,1.60f):new Vector3(-.404f,1.076f,.5775f);
                Vector3 seat=wheel+(wash?new Vector3(.175f,.37f,-.58f):new Vector3(.154f,.338f,-.513f));
                Vector3 aim=wheel+(wash?new Vector3(.33f,-.13f,.14f):new Vector3(.274f,-.043f,.13f));
                // The pickup's low sight line crosses its wiper and binnacle
                // below -5 degrees. Retain the console view only in the studio.
                if(scene.field) aim=seat+new Vector3(narrow?.02f:.045f,wash?-.12f:-.06f,1);
                else if(narrow) aim.x=seat.x+.025f;
                eye=pvCameraBody.TransformPoint(seat);
                facing=pvCameraBody.rotation*Quaternion.LookRotation(aim-seat);
                view.nearClipPlane=.018f;
                view.fieldOfView=(narrow?84f:wash?75f:68f)*lens;
            }
            view.transform.SetPositionAndRotation(eye,facing*Quaternion.Euler(tilt,pan,0));
            instruments.Frame(view,true);
            UpdateShadowDistance(autumn?42f:wash?18f:12f);
        }

        void PVDoor(ref PVFrame fit,Transform hinge,bool open,int side,bool wash,bool rear)
        {
            if(hinge)
            {
                // Outer trailing edge and the projecting mirror on the front doors.
                var m=vehicleRoot.worldToLocalMatrix*hinge.localToWorldMatrix;
                float end=wash?-1.36f:rear?-.94f:-1.13f;
                fit.Point(m.MultiplyPoint3x4(new Vector3(side*.075f,wash?-.38f:-.16f,end)));
                fit.Point(m.MultiplyPoint3x4(new Vector3(side*.045f,wash?1.18f:1.02f,end)));
                if(!rear) fit.Point(m.MultiplyPoint3x4(new Vector3(side*(wash?.36f:.25f),.58f,-.31f)));
            }
            else if(open)
            {
                float edge=side*(wash?2.27f:rear?1.78f:1.91f);
                float z=wash?1.18f:rear?-.69f:.34f;
                fit.Point(new Vector3(edge,wash?1.08f:.5f,z));
                fit.Point(new Vector3(edge,wash?2.75f:1.78f,z));
            }
        }

        void PVTools(ref PVFrame fit,bool wash,bool rover)
        {
            if(rover)
            {
                // Includes the 76 mm forward overhang during a pan.
                fit.Box(-.191f,.191f,.61f,.893f,.19f,.573f);
                return;
            }
            PVDoor(ref fit,pvCameraFL,state.leftDoor,-1,wash,false);
            PVDoor(ref fit,pvCameraFR,state.rightDoor,1,wash,false);
            if(!wash)
            {
                PVDoor(ref fit,pvCameraRL,pvRearLeft,-1,false,true);
                PVDoor(ref fit,pvCameraRR,pvRearRight,1,false,true);
                if(pvCameraGate)
                {
                    var m=vehicleRoot.worldToLocalMatrix*pvCameraGate.localToWorldMatrix;
                    for(int s=-1;s<=1;s+=2)
                        fit.Point(m.MultiplyPoint3x4(new Vector3(s*.79f,.49f,-.062f)));
                }
                else if(pvTail) fit.Box(-.79f,.79f,.69f,.91f,-3.02f,-2.5f);
                return;
            }
            if(pvCameraHead && pvCameraElbow && pvCameraWrist)
            {
                // Fit the non-spinning coupler. Using the roller itself would
                // pulse the framing on every turn of the bristles.
                Matrix4x4 toLocal=vehicleRoot.worldToLocalMatrix;
                var m=toLocal*pvCameraHead.localToWorldMatrix;
                for(int k=0;k<8;k++)
                    fit.Point(m.MultiplyPoint3x4(new Vector3((k&1)==0?-.59f:.59f,
                        (k&2)==0?-.52f:.70f,(k&4)==0?-1.77f:1.77f)));
                Vector3 p=toLocal.MultiplyPoint3x4(pvCameraElbow.position);
                fit.Box(p.x-.37f,p.x+.37f,p.y-.34f,p.y+.39f,p.z-.40f,p.z+.40f);
                p=toLocal.MultiplyPoint3x4(pvCameraWrist.position);
                fit.Box(p.x-.32f,p.x+.32f,p.y-.31f,p.y+.32f,p.z-.32f,p.z+.32f);
            }
            else if(pvArm>.0001f)
            {
                // Conservative full sweep while a replacement rig is loading.
                fit.Box(-.17f,7.06f,.71f,5.18f,-3.62f,1.55f);
            }
        }

        // A single south-side shot during the reversing manoeuvre. Look
        // north from above the first row of dishes; frame the two bays and
        // the whole moving car, not the direction of the steering wheel.
        bool DriveDBayFrame()
        {
            // The brake, alignment and tool shots share one lock. They never
            // change the driver's saved camera or consume its orbit controls.
            if(!DrivingD || !fleetD.Docking || DriveDJob || Site==null)return false;
            var p=fleetD.Selected.Pose;
            float middle=DriveDSite.Wash.x+DriveDSite.Repair.x;
            float x=.5f*Min(p.x+DriveDSite.Repair.x-1,Max(middle,p.x+DriveDSite.Wash.x));
            x-=.3f*Max(0,-349-p.z);
            float z=Clamp((p.z+DriveDSite.Wash.z)*.5f-.6f,-351,-344);
            float aspect=Max(.25f,view.aspect);
            float tanV=.355f/Clamp(aspect/1.4f,.5f,1);
            float back=26;
            // At 45 degrees, local up and depth are the sum and difference
            // of world height and northing. Bounds are independent of yaw.
            void Frame(float cx,float cz,float width,float height,float depth)
            {
                const float k=.70710678f;
                float high=height-2, far=cz-z+depth, near=cz-z-depth;
                back=Max(back,(Abs(cx-x)+width)/(.88f*tanV*aspect)-k*(near-high));
                back=Max(back,k*((far+high)/(.74f*tanV)-far+high));
                back=Max(back,k*((2-near)/(.74f*tanV)-near-2));
            }
            Frame(.5f*middle,DriveDSite.Wash.z,9.1f,6.5f,3.2f);
            bool wash=state.vehicleId=="CAR_001";
            float half=wash?4.4f:3.2f;
            Frame(p.x,p.z,half,wash?4f:2.3f,half);
            var aim=new Vector3(x,2,z);
            var rotation=Quaternion.Euler(45f,0,0);
            view.nearClipPlane=.12f;
            view.fieldOfView=2*Atan(tanV)*Rad2Deg;
            view.transform.SetPositionAndRotation(aim+rotation*Vector3.back*back,rotation);
            UpdateShadowDistance(Clamp(back+20,48,110));
            instruments.Frame(view,false);
            return true;
        }

        void PositionPVCamera()
        {
            if(urpAsset!=null)
            {
                int count=scene.field && currentShot==0 && picture.Tier>=2?2:1;
                if(urpAsset.shadowCascadeCount!=count) urpAsset.shadowCascadeCount=count;
            }
            if(currentShot!=0)
            {
                AwakeLens.Frame(view,vehicleRoot,currentShot,phase,state.vehicleId);
                if(currentShot==3) picture.FocusPlate();
                return;
            }
            if(DriveDBayFrame())return;
            PreparePVCamera();
            bool wash=state.vehicleId=="CAR_001", rover=state.vehicleId=="CAR_003";
            if(DriveECameraFrame(wash,rover))return;
            bool autumn=scene.field && scene.autumn;
            if(inspecting && inspection=="verge")
            {
                ReviewFrame();
                return;
            }
            if(inspecting?inspection=="cockpit":rsCamera=="cockpit" && !scene.aerial)
            {
                PVCabin(wash,rover,autumn,lookYaw,lookPitch,cabinZoom);
                return;
            }
            bool aerial=inspecting?inspection=="aerial":scene.aerial;
            bool wide=inspecting && inspection=="wide";
            bool orbit=rsCamera=="normal" && state.view=="orbit" && !aerial && !inspecting;
            bool showSide=orbit && !autumn && !DrivingD;
            // Move to the tool side of the cleaner without reversing drag.
            float weight=1-Exp(-10*Min(.1f,Time.unscaledDeltaTime));
            pvOrbitOffset=Lerp(pvOrbitOffset,showSide?(wash?90f:rover?16f:0):0,weight);
            pvElevationOffset=Lerp(pvElevationOffset,showSide?(wash?5f:rover?6f:0):0,weight);
            float angle=yaw+pvOrbitOffset;
            float elevation=Clamp(pitch+pvElevationOffset,3,89.8f);
            float fov=autumn?43f:scene.field?37f:31f;
            float dolly=zoom;
            if(inspecting)
            {
                if(inspection=="side") {angle=97; elevation=5; fov=36;}
                else if(inspection=="trail") {angle=-169; elevation=4; fov=39;}
                else if(wide) {angle=160; elevation=3; fov=50;}
                else if(aerial) {angle=-169; elevation=73; fov=54;}
                else {angle=160; elevation=9;}
                dolly=wide?1.43f:1f;
            }
            if(aerial && !inspecting) {elevation=Min(84,48+pitch); angle=yaw;}
            Quaternion rotation=Quaternion.Euler(elevation,180+angle,0);
            float aspect=Max(.25f,view.aspect);
            view.nearClipPlane=rover?.028f:scene.field?.12f:.075f;
            Vector3 eye;
            if(aerial)
            {
                float height=rover?11f:wash?39f:34f;
                eye=Vector3.up*(rover?.52f:wash?1.72f:.96f)+rotation*Vector3.back*
                    (height*Max(1f,.765f/Max(.38f,aspect))*dolly);
                var guard=new PVFrame(rotation,Tan(fov*Deg2Rad*.5f),aspect,.864f,
                    presentation?.83f:aspect<1.18f?.43f:.495f,presentation?.83f:.69f);
                guard.Body(state.vehicleId);
                PVTools(ref guard,wash,rover);
                eye=guard.Contain(eye);
            }
            else
            {
                float width=presentation?.884f:.84f;
                float top=presentation?.832f:aspect<1.18f?.43f:.497f;
                float bottom=presentation?.832f:.656f;
                if(autumn && (orbit || inspecting))
                {
                    top=presentation?.65f:.427f;
                    bottom=presentation?.79f:.685f;
                }
                float tanV=Tan(fov*Deg2Rad*.5f);
                eye=Vector3.zero;
                // The indoor cove starts at 18 m. Widen the gate instead of
                // pushing through it on portrait displays or long zoom-outs.
                for(int pass=0;pass<5;++pass)
                {
                    var fit=new PVFrame(rotation,tanV,aspect,width,top,bottom);
                    fit.Body(state.vehicleId);
                    PVTools(ref fit,wash,rover);
                    eye=fit.Eye(dolly,rover?.092f:wash?.48f:.31f);
                    if(wide) eye=fit.Contain(eye-rotation*Vector3.right*(.17f*eye.magnitude*tanV*aspect));
                    if(scene.field || pass==4) break;
                    float radius=Sqrt(eye.x*eye.x+eye.z*eye.z);
                    if(radius<17.01f) break;
                    tanV*=1+(radius-17f)/14.6f;
                }
                fov=2*Atan(tanV)*Rad2Deg;
            }
            view.fieldOfView=fov;
            float actualDist=eye.magnitude;
            if(aerial) UpdateShadowDistance(Clamp(actualDist+18,48,85));
            else if(autumn) UpdateShadowDistance(Clamp(actualDist+36,40,63));
            else if(scene.field) UpdateShadowDistance(Clamp(actualDist+14,18,43));
            else UpdateShadowDistance(Clamp(actualDist+(wash?8f:5.5f),11.5f,35));
            view.transform.SetPositionAndRotation(vehicleRoot.TransformPoint(eye),vehicleRoot.rotation*rotation);
            instruments.Frame(view,rover);
        }
    }
}
