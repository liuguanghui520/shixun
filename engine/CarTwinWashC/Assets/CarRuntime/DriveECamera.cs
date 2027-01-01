using System.Collections.Generic;
using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        // Independent of telemetry.view, RS camera, field flags and station mode.
        // These values survive selection changes and the entire F sequence.
        string DriveECameraKey { get; set; } = "follow";
        Vector3 driveELens=new Vector3(0,14,1), driveEGoal=new Vector3(0,14,1);
        float driveEClearPitch;
        bool driveEDiscardDrag;

        void DriveEResetCamera()
        {
            DriveECameraKey="follow";
            driveELens=driveEGoal=new Vector3(0,14,1);
            SetDriveDCamera();
        }

        // Existing rebind / hand-back hook. Only transient geometry belongs
        // to the outgoing vehicle. Never use the old preset's yaw or zoom.
        void SetDriveDCamera()
        {
            driveELens=driveEGoal;
            driveEClearPitch=0;
            driveEMirrorCacheValid=false;
            driveEDiscardDrag=true;
        }

        void DriveESetCamera(string key)
        {
            if(!DrivingD || !fleetD.Armed || !DriveDScene || fleetD.Docking || DriveDJob || DriveDJobActive)return;
            switch(key)
            {
                case "follow":DriveEResetCamera();return; // also re-centre when already following
                case "orbit":driveEGoal=new Vector3(state.vehicleId=="CAR_003"?125:-125,15,1);break;
                case "aerial":driveEGoal=new Vector3(0,72,1);break;
                case "cockpit":case "front":case "rear":case "roof":
                    driveEGoal=new Vector3(0,0,1);break;
                case "fleet":driveEGoal=new Vector3(0,29,1);break;
                case "site":driveEGoal=new Vector3(-29,51,1);break;
                default:return;
            }
            DriveECameraKey=key;
            SetDriveDCamera();
        }

        void DriveECameraInput(float dx,float dy,float wheel)
        {
            // Discard pointer deltas queued for the previous lens before a cut.
            if(driveEDiscardDrag){driveEDiscardDrag=false;return;}
            if(!fleetD.Armed || !Finite(dx) || !Finite(dy) || !Finite(wheel))return;
            float factor=Exp(Clamp(wheel*.0011f,-1,1));
            switch(DriveECameraKey)
            {
                case "cockpit":case "front":case "rear":case "roof":
                    driveEGoal.x=Clamp(driveEGoal.x-dx*.15f,-52,52);
                    driveEGoal.y=Clamp(driveEGoal.y-dy*.14f,-34,21);
                    driveEGoal.z=Clamp(driveEGoal.z*factor,.67f,1.26f);
                    return;
            }
            bool aerial=DriveECameraKey=="aerial", fleet=DriveECameraKey=="fleet", site=DriveECameraKey=="site";
            driveEGoal.x=DeltaAngle(0,driveEGoal.x+dx*.30f);
            driveEGoal.y=Clamp(driveEGoal.y+dy*.21f,aerial?42:site?25:fleet?17:4,89);
            driveEGoal.z=Clamp(driveEGoal.z*factor,fleet?.82f:site?.36f:.49f,aerial?5f:site?1.65f:2.35f);
        }

        bool DriveECameraFrame(bool wash,bool rover)
        {
            if(!DrivingD || Site==null || Site.Mode!="normal" || inspecting || opening ||
               DriveDJob || DriveDJobActive || fleetD.Docking)return false;
            float dt=Clamp(Time.unscaledDeltaTime,0,.1f);
            float k=1-Exp(-dt*14);
            driveELens.x=LerpAngle(driveELens.x,driveEGoal.x,k);
            driveELens.y=Lerp(driveELens.y,driveEGoal.y,k);
            driveELens.z=Lerp(driveELens.z,driveEGoal.z,k);
            switch(DriveECameraKey)
            {
                case "cockpit":PVCabin(wash,rover,false,driveELens.x,driveELens.y,driveELens.z);break;
                case "front":case "rear":case "roof":DriveEMountedFrame(wash,rover);break;
                case "fleet":case "site":DriveEWideFrame(DriveECameraKey=="site",dt);break;
                default:DriveEBoomFrame(wash,rover,dt);break;
            }
            return true;
        }

        void DriveEMountedFrame(bool wash,bool rover)
        {
            // +Z is the nose. Look directly out from the body, without
            // mirroring the rear image, moving a servo or hiding geometry.
            bool rear=DriveECameraKey=="rear", roof=DriveECameraKey=="roof";
            Vector3 mount;
            if(roof)mount=wash?new Vector3(0,4.12f,1.52f):
                rover?new Vector3(0,1.19f,.24f):new Vector3(0,2.04f,.58f);
            else if(rear)mount=wash?new Vector3(0,1.42f,-3.16f):
                rover?new Vector3(0,.40f,-.55f):new Vector3(0,.98f,-2.74f);
            else mount=wash?new Vector3(0,1.27f,4.06f):
                rover?new Vector3(0,.39f,.56f):new Vector3(0,.86f,2.74f);
            var rotation=Quaternion.Euler((roof?12:rear?15:6)+driveELens.y,(rear?180:0)+driveELens.x,0);
            view.transform.SetPositionAndRotation(pvCameraBody.TransformPoint(mount),pvCameraBody.rotation*rotation);
            view.nearClipPlane=rover?.012f:.025f;
            view.fieldOfView=(view.aspect<1.1f?83:rear?75:65)*driveELens.z;
            instruments.Frame(view);
            UpdateShadowDistance(roof?39:28);
        }

        // Local conservative hulls, including mirrors, tool overhang and the
        // robot's mast. Used in both real-pose fleet framing and boom clearance.
        static Bounds DriveEHull(string id)
        {
            if(id=="CAR_001")return new Bounds(new Vector3(0,2,.45f),new Vector3(2.80f,4.10f,7.20f));
            if(id=="CAR_003")return new Bounds(new Vector3(0,.55f,.04f),new Vector3(.80f,1.14f,1.14f));
            return new Bounds(new Vector3(0,.96f,0),new Vector3(2.40f,2.02f,5.46f));
        }

        void DriveEWideFrame(bool site,float dt)
        {
            float aspect=Max(.25f,view.aspect), elevation=driveELens.y;
            var cars=fleetD.Cars;
            if(!site)
            {
                // Open the vertical angle gradually as the platoon separates.
                float span=0;
                for(int i=0;i<cars.Length;++i)
                    for(int j=0;j<i;++j)
                    {
                        float x=cars[i].Pose.x-cars[j].Pose.x, z=cars[i].Pose.z-cars[j].Pose.z;
                        span=Max(span,x*x+z*z);
                    }
                elevation=Lerp(elevation,82f,.83f*SmoothStep(0,1,InverseLerp(26,240,Sqrt(span))));
            }
            float fov=Lerp(site?46:43,80,InverseLerp(1,.32f,aspect));
            float angle=site?elevation:Max(elevation,driveEClearPitch-28*dt);
            var eye=DriveEWideEye(site,angle,fov,aspect,out var rotation);
            if(!site && DriveEFleetBlocked(eye))
            {
                // Turning around the convoy at the gate could otherwise put
                // the eye inside the tower. Re-fit all three boxes after tilt.
                float low=angle, high=89;
                if(driveEClearPitch>angle &&
                   !DriveEFleetBlocked(DriveEWideEye(false,driveEClearPitch,fov,aspect,out _)))
                {
                    angle=driveEClearPitch;
                    eye=DriveEWideEye(false,angle,fov,aspect,out rotation);
                }
                else if(!DriveEFleetBlocked(DriveEWideEye(false,high,fov,aspect,out _)))
                {
                    for(int i=0;i<7;i++)
                    {
                        float m=.5f*(low+high);
                        if(DriveEFleetBlocked(DriveEWideEye(false,m,fov,aspect,out _)))low=m;
                        else high=m;
                    }
                    angle=high;
                    eye=DriveEWideEye(false,angle,fov,aspect,out rotation);
                }
            }
            driveEClearPitch=angle>elevation?angle:0;
            float range=site?eye.magnitude:Vector3.Distance(eye,vehicleRoot.position);
            view.nearClipPlane=Clamp(.003f*range,.09f,12);
            view.farClipPlane=Max(7000,eye.magnitude+3500);
            view.fieldOfView=fov;
            view.transform.SetPositionAndRotation(eye,rotation);
            instruments.Frame(view);
            UpdateShadowDistance(site?44:Clamp(range+22,48,120));
        }

        Vector3 DriveEWideEye(bool site,float angle,float fov,float aspect,out Quaternion rotation)
        {
            rotation=Quaternion.Euler(angle,driveELens.x,0);
            var fit=new PVFrame(rotation,Tan(.5f*fov*Deg2Rad),aspect,.86f,.79f,.78f);
            if(site)
            {
                // Circumscribe the 990 m ring and include the southern spur.
                for(int i=0;i<16;++i)
                {
                    float a=i*PI/8;
                    fit.Point(new Vector3(1030*Sin(a),0,1030*Cos(a)));
                }
                fit.Point(new Vector3(0,250,0));
                fit.Point(new Vector3(0,0,-1250));
                return fit.Eye(driveELens.z,80);
            }
            foreach(var car in fleetD.Cars)
            {
                var p=car.Pose;
                var hull=DriveEHull(car.Id);
                if(car==fleetD.Selected && (state.leftDoor || state.rightDoor))
                    hull.Expand(new Vector3(2.1f,0,0));
                var center=new Vector3(p.x,0,p.z);
                var heading=Quaternion.Euler(0,p.yaw,0);
                var lo=hull.min;var hi=hull.max;
                for(int i=0;i<8;++i)
                    fit.Point(center+heading*new Vector3((i&1)==0?lo.x:hi.x,
                        (i&2)==0?lo.y:hi.y,(i&4)==0?lo.z:hi.z));
            }
            var eye=fit.Eye(1.14f*driveELens.z,1);
            // Long portrait pull-backs must respect the station LOD cutoffs.
            var back=rotation*Vector3.back;
            eye-=back*Max(0,Vector3.Dot(eye,back)-9400);
            return fit.Contain(eye);
        }

        bool DriveEFleetBlocked(Vector3 eye)
        {
            foreach(var car in fleetD.Cars)
            {
                var p=car.Pose;
                var center=new Vector3(p.x,DriveEHull(car.Id).center.y,p.z);
                foreach(var box in driveEPlant)if(DriveEHit(box,center,eye))return true;
            }
            return false;
        }

        void DriveEBoomFrame(bool wash,bool rover,float dt)
        {
            bool aerial=DriveECameraKey=="aerial", follow=DriveECameraKey=="follow";
            Vector3 origin=vehicleRoot.position;
            float aspect=Max(.25f,view.aspect);
            float fov=Lerp(aerial?49:rover?48:51,76,InverseLerp(1,.32f,aspect));
            float tangent=Tan(.5f*fov*Deg2Rad);
            float heading=driveELens.x;
            float desired=driveELens.y;
            if(follow)
            {
                // Apply the ramp lift only near the southern entrance.
                float ramp=(1-InverseLerp(10,18,Abs(origin.x)))*
                           (1-InverseLerp(3,14,Abs(origin.z+26)));
                desired=Min(89,desired+13*ramp);
            }
            Vector3 pivot=vehicleRoot.TransformPoint(DriveEHull(state.vehicleId).center);
            Vector3 Frame(float angle,float yawOffset,out Quaternion facing)
            {
                var local=Quaternion.Euler(angle,yawOffset,0);
                var fit=new PVFrame(local,tangent,aspect,.85f,presentation?.83f:.55f,presentation?.83f:.69f);
                fit.Body(state.vehicleId);
                PVTools(ref fit,wash,rover);
                facing=vehicleRoot.rotation*local;
                if(aerial)
                {
                    float distance=(rover?15:wash?39:34)*driveELens.z;
                    return vehicleRoot.TransformPoint(fit.Contain(vehicleRoot.InverseTransformPoint(pivot)+
                        local*Vector3.back*distance));
                }
                float dolly=driveELens.z*(follow?(rover?2.1f:1.09f):1);
                return vehicleRoot.TransformPoint(fit.Eye(dolly,rover?.10f:wash?.48f:.31f));
            }

            // Clear obstructions immediately. Return to the requested angle
            // gradually, without feeding the correction back into mouse input.
            float elevation=Max(desired,driveEClearPitch-28*dt);
            var eye=Frame(elevation,heading,out var rotation);
            if(DriveEBlocked(pivot,eye))
            {
                bool solved=false;
                float low=elevation;
                // On a stationary obstruction retain the last clear tilt.
                // Re-solving from scratch every frame would cause a shimmer.
                if(driveEClearPitch>elevation)
                {
                    var prior=Frame(driveEClearPitch,heading,out var priorRotation);
                    if(!DriveEBlocked(pivot,prior))
                    {
                        eye=prior;rotation=priorRotation;elevation=driveEClearPitch;
                        solved=true;
                    }
                }
                for(int i=1;!solved && i<=4 && low<89;i++)
                {
                    float high=Lerp(elevation,89,i*.25f);
                    var test=Frame(high,heading,out _);
                    if(DriveEBlocked(pivot,test)){low=high;continue;}
                    for(int j=0;j<4;j++)
                    {
                        float m=.5f*(low+high);
                        if(DriveEBlocked(pivot,Frame(m,heading,out _)))low=m;
                        else high=m;
                    }
                    elevation=high;
                    eye=Frame(elevation,heading,out rotation);
                    solved=true;
                    break;
                }
                // The pickup finishes underneath the level east dish. An
                // overhead ray may never clear it. Look in from the open side.
                if(!solved && Site.DriveDRepairClearance &&
                   (origin-DriveDSite.Repair).sqrMagnitude<36)
                {
                    var toPin=DriveDSite.Repair-origin;
                    float side=Atan2(toPin.x,toPin.z)*Rad2Deg-vehicleRoot.eulerAngles.y;
                    var lowEye=Frame(Min(34,desired),side,out var lowRotation);
                    if(!DriveEBlocked(pivot,lowEye)){eye=lowEye;rotation=lowRotation;}
                }
            }
            driveEClearPitch=elevation>desired?elevation:0;
            eye.y=Max(eye.y,.18f);
            view.nearClipPlane=rover?.028f:.10f;
            view.fieldOfView=fov;
            view.transform.SetPositionAndRotation(eye,rotation);
            instruments.Frame(view,rover);
            float distanceToCar=Vector3.Distance(origin,eye);
            UpdateShadowDistance(aerial?Clamp(distanceToCar+18,48,98):Clamp(distanceToCar+14,18,48));
        }

        // The station draws procedural meshes without physics colliders. Use
        // finite sight segments, conservative plant envelopes and local dish
        // transforms. Tall silhouettes follow the Drive D pavement survey.
        static Bounds DriveEBlock(float x0,float x1,float z0,float z1,float height)
        {
            return new Bounds(new Vector3((x0+x1)*.5f,height*.5f,(z0+z1)*.5f),
                new Vector3(x1-x0+.24f,height+.24f,z1-z0+.24f));
        }
        static readonly Bounds[] driveEPlant={
            DriveEBlock(-17.8f,17.8f,-18.2f,14.5f,13), DriveEBlock(-12,12,-12,12,247),
            DriveEBlock(-4.2f,4.2f,-20.65f,-18,1.4f), DriveEBlock(-.65f,5.3f,11,53.3f,12),
            DriveEBlock(-60.9f,62.6f,49,101.8f,25), DriveEBlock(-71.6f,-50.4f,-60.8f,-42.4f,10),
            DriveEBlock(-95,-69.4f,-18.8f,-5.6f,10), DriveEBlock(-60.8f,-45.2f,-4.3f,12.2f,10),
            DriveEBlock(65.4f,106.6f,-61.5f,16.8f,12)
        };
        static bool DriveEHit(Bounds box,Vector3 a,Vector3 b)
        {
            var delta=b-a;
            return box.Contains(a) || box.Contains(b) ||
                (box.IntersectRay(new Ray(a,delta),out float d) && d*d<delta.sqrMagnitude);
        }

        // The ring lamp positions follow DriveDPathBounds. Guard the eye
        // against entering a post, but let distant posts cross the view.
        static bool DriveEAtLamp(Vector3 eye)
        {
            if(eye.y>12)return false;
            float r=Sqrt(eye.x*eye.x+eye.z*eye.z);
            float ring=r<76?27.9f:r<158?126:r<273?190:r<451?355.65f:
                r<651?545.65f:r<875?755.65f:995.65f;
            float margin=eye.y>7?1.65f:.70f;
            if(Abs(r-ring)>margin)return false;
            float step=2*PI/(r<76?8:r<158?24:r<273?48:32);
            float azimuth=(Floor(Atan2(eye.x,eye.z)/step)+.5f)*step;
            float dx=eye.x-ring*Sin(azimuth), dz=eye.z-ring*Cos(azimuth);
            return dx*dx+dz*dz<margin*margin;
        }

        // Reuse a small working set as the driver moves. No repeated full
        // survey scan for orbit, zoom, sky changes or individual boom probes.
        readonly List<int> driveENearMirrors=new List<int>(160);
        bool driveEMirrorCacheValid;
        Vector3 driveEMirrorAnchor;
        bool DriveEBlocked(Vector3 a,Vector3 b)
        {
            if(DriveEAtLamp(b))return true;
            foreach(var car in fleetD.Cars)
            {
                if(car==fleetD.Selected)continue;
                var p=car.Pose;
                var center=new Vector3(p.x,0,p.z);
                var inverse=Quaternion.Euler(0,-p.yaw,0);
                var hull=DriveEHull(car.Id);
                hull.Expand(.25f);
                if(DriveEHit(hull,inverse*(a-center),inverse*(b-center)))return true;
            }
            float radius=a.x*a.x+a.z*a.z;
            if(radius<180*180)
                foreach(var box in driveEPlant)if(DriveEHit(box,a,b))return true;
            if(radius<90*90)return false;
            if(!driveEMirrorCacheValid || (a-driveEMirrorAnchor).sqrMagnitude>16*16)
            {
                driveENearMirrors.Clear();
                for(int i=0;i<Site.MirrorCount;i++)
                    if((Site.MirrorCentre(i)-a).sqrMagnitude<64*64)driveENearMirrors.Add(i);
                driveEMirrorAnchor=a;
                driveEMirrorCacheValid=true;
            }
            if(driveENearMirrors.Count==0)return false;
            Vector3 sun=RenderSettings.sun?-RenderSettings.sun.transform.forward:new Vector3(.69f,1,-1.04f).normalized;
            int flags=Site.BayFlags;
            var ab=b-a;
            float inv=1/Max(.0001f,ab.sqrMagnitude);
            foreach(int i in driveENearMirrors)
            {
                Vector3 pin=Site.MirrorCentre(i),pivot=pin+Vector3.up*3.5f;
                Vector3 nearest=a+ab*Clamp01(Vector3.Dot(pivot-a,ab)*inv);
                if((pivot-nearest).sqrMagnitude>20)continue;
                if(DriveEHit(new Bounds(pin+Vector3.up*1.8f,new Vector3(1.32f,3.8f,1.32f)),a,b))return true;
                Vector3 n=DriveDSite.Normal(i,flags,pin,sun,VisualNight);
                Vector3 right=new Vector3(-n.z,0,n.x);
                var inverse=right.sqrMagnitude<1e-9f?Quaternion.identity:
                    Quaternion.Inverse(Quaternion.LookRotation(Vector3.Cross(right,n),n));
                var dish=new Bounds(new Vector3(0,.12f,0),new Vector3(6.3f,1.12f,5.3f));
                if(DriveEHit(dish,inverse*(a-pivot),inverse*(b-pivot)))return true;
            }
            return false;
        }
    }
}
