using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        // Each shot is a function of the accepted chassis pose, the measured
        // service clock, or the actual inspection progress. There is no second
        // timeline, lag, or interpolation between two different vehicles.
        struct FlowFLens
        {
            internal Vector3 focus,boom;
            internal float fov,cap;
            internal FlowFLens(Vector3 point,Vector3 offset,float angle,float shadow=40)
            {focus=point;boom=offset;fov=angle;cap=shadow;}
        }
        string flowFLensId;
        bool flowFShowPlates;
        FlowFLens flowFWashHold;

        static FlowFLens FlowFMix(FlowFLens a,FlowFLens b,float t,float loft=0)
        {
            if(t<=0)return a;
            if(t>=1)return b;
            // Keep the horizon level. Interpolate sight lines, not Euler
            // angles, lifting the eye around the truck bed where necessary.
            var boom=Vector3.Lerp(a.boom,b.boom,t)+Vector3.up*(loft*4*t*(1-t));
            return new FlowFLens(Vector3.Lerp(a.focus,b.focus,t),boom,
                Lerp(a.fov,b.fov,t),Lerp(a.cap,b.cap,t));
        }

        bool FlowFCameraFrame()
        {
            bool active=FlowFActive && Site!=null && currentShot==0 && scene.field && !opening;
            if(Site!=null)Site.FlowFVisual=active;
            if(!active){flowFLensId=null;flowFShowPlates=false;return false;}
            flowFLensId=state.vehicleId;
            flowFShowPlates=true;
            Vector3 p=vehicleRoot.position;
            FlowFLens lens;
            if(FlowFStep=="finish" || FlowFStep=="done")
                lens=FlowFSummary(FlowFProgress);
            else if(InRepair || (FlowFStep=="repair" && state.vehicleId=="CAR_002"))
            {
                flowFShowPlates=false;
                lens=FlowFRepair(p,job.time);
            }
            else if(AtWash && DriveDJobActive)
            {
                flowFShowPlates= washing.Phase=="done" || washing.Phase=="home" && washing.PhaseT>.87f;
                if(washing.Aborting && flowFWashHold.fov>0)
                    lens=FlowFMix(flowFWashHold,FlowFWide(flowFWashHold.boom.x>0?1:-1),
                        ServiceRig.Ease(0,.62f,washing.PhaseT),.72f);
                else lens=flowFWashHold=FlowFWash(p);
            }
            else lens=FlowFRoad(p);

            // A wider vertical frustum on narrow canvases preserves the
            // measured close-up eye, unlike pulling it through a parked rig.
            float stretch=Clamp(1.46f/Max(.25f,view.aspect),1,3.2f);
            float angle=2*Atan(Tan(.5f*lens.fov*Deg2Rad)*stretch)*Rad2Deg;
            var eye=lens.focus+lens.boom;
            eye.y=Max(.22f,eye.y);
            view.transform.SetPositionAndRotation(eye,Quaternion.LookRotation(lens.focus-eye));
            view.nearClipPlane=Clamp(lens.boom.magnitude*.018f,.003f,.11f);
            view.farClipPlane=7000f+lens.boom.magnitude;
            view.fieldOfView=Min(angle,110f);
            if(urpAsset!=null)
            {
                int cascades=picture.Tier>=2 && lens.cap>15?2:1;
                if(urpAsset.shadowCascadeCount!=cascades)urpAsset.shadowCascadeCount=cascades;
            }
            UpdateShadowDistance(lens.cap);
            instruments.Frame(view,true);
            return true;
        }

        FlowFLens FlowFRoad(Vector3 p)
        {
            bool rover=state.vehicleId=="CAR_003", truck=state.vehicleId=="CAR_001";
            float leave=ServiceRig.Ease(27,54,-p.z);
            var aim=rover?new Vector3(0,.59f,-.84f):
                truck?new Vector3(0,1.85f,-1.4f):new Vector3(0,1.04f,-1.25f);
            // Start within the gate apron. The longer truck boom only
            // unfurls once there is enough room behind its tail.
            var start=rover?new Vector3(-.75f,2.36f,3.3f):
                truck?new Vector3(-2.15f,9.5f,4.2f):new Vector3(-2.2f,6.5f,4.25f);
            var chase=rover?new Vector3(-1.23f,1.95f,3.22f):
                truck?new Vector3(-2.53f,5.75f,10.25f):new Vector3(-2.35f,3.87f,8.2f);
            var radial=new FlowFLens(p+aim,Vector3.Lerp(start,chase,leave)-aim,
                rover?44:truck?54:50);
            if(FlowFStep=="intro" && rover)
            {
                var reveal=new FlowFLens(p+new Vector3(-1.6f,1,-.82f),
                    new Vector3(.88f,5.35f,5.55f),53);
                return FlowFMix(reveal,radial,ServiceRig.Ease(0,1,FlowFProgress));
            }
            // The long straight is staged by METRES, not a timer. Keep the
            // lateral excursion inside the radial road. Rise to see the first
            // ring and merge lanes before crossing the axis to the far shoulder.
            if(-p.z>54)
            {
                float s=-p.z;
                float shoulder=ServiceRig.Ease(54,rover?99:113,s);
                float crossing=ServiceRig.Ease(rover?108:118,174,s)*
                    (1-ServiceRig.Ease(181,rover?243:230,s));
                float swap=ServiceRig.Ease(137,204,s);
                float release=ServiceRig.Ease(rover?250:232,rover?306:265,s);
                var side=rover?new Vector3(-1.85f,1.34f,2.81f):
                    truck?new Vector3(-2.82f,4.27f,10.27f):new Vector3(-2.72f,2.74f,7.91f);
                side.x*=1-2*swap;
                var low=new FlowFLens(p+aim,side-aim,rover?43:truck?50:46);
                var high=new FlowFLens(p+new Vector3(0,.85f,-3.8f),
                    new Vector3(0,rover?12.6f:truck?18.6f:16.4f,rover?10.1f:14.2f),51);
                radial=FlowFMix(radial,FlowFMix(low,high,crossing),shoulder*(1-release));
            }
            // Start rising before the crossing. The camera sweeps west of the
            // road axis onto the open south side, without spinning on the
            // observer's zero-radius pivots or following reversing steering.
            float turn=ServiceRig.Ease(rover?306:265,344,-p.z);
            if(turn<=0)return radial;
            var apron=FlowFApron(p,rover,truck);
            var blend=FlowFMix(radial,apron,turn,rover?6.8f:8.3f);
            blend.boom.x-=(rover?3.3f:4.5f)*4*turn*(1-turn);
            return blend;
        }

        FlowFLens FlowFApron(Vector3 p,bool rover,bool truck)
        {
            if(!rover)
            {
                // Keep both the reversing path and the work side of the car
                // visible. Rise above the outer row on the deepest shunt.
                float high=ServiceRig.Ease(350,356,-p.z);
                var centre=truck?new Vector3(1.23f,1.62f,1.44f):new Vector3(.96f,1.26f,.94f);
                var offset=new Vector3(-8.8f,(truck?9.65f:8.7f)+high*4,-8.1f);
                return new FlowFLens(p+centre,offset-centre,truck?48:46);
            }
            float scan=FlowFStep=="inspect_east" || FlowFStep=="inspect_west" ?
                Sin(PI*FlowFProgress):0;
            scan*=scan;
            float bay=ServiceRig.Ease(2,15.9f,p.x);
            float away=FlowFStep=="clear"?1-ServiceRig.Ease(-6,15.9f,p.x):0;
            var aim=Vector3.Lerp(new Vector3(1.05f-2.1f*away,.65f,.23f),
                new Vector3(0,1.65f,2.85f),bay);
            var eye=Vector3.Lerp(new Vector3(-3.12f+5.85f*away,3.51f,-4.86f),
                new Vector3(-3.71f+.77f*scan,4.65f,-6.8f+.34f*scan),bay);
            return new FlowFLens(p+aim,eye-aim,Lerp(46,58,bay)-2*scan);
        }

        FlowFLens FlowFRepairShot(string key)
        {
            RepairFrame(out var centre,out var offset,out float angle,out float cap,key);
            return new FlowFLens(centre,offset,angle,Min(cap,Max(offset.magnitude+5,6)));
        }

        FlowFLens FlowFRepair(Vector3 p,float t)
        {
            // Blend between the established calibrated six-axis views on the
            // actual repair clock. Pass above the bit when crossing its axis.
            if(t<2.2f)return FlowFMix(FlowFApron(p,false,false),FlowFRepairShot("arrival"),
                ServiceRig.Ease(0,2.2f,t));
            if(t<5.55f)return FlowFMix(FlowFRepairShot("arrival"),FlowFRepairShot("bed"),
                ServiceRig.Ease(3.45f,5.55f,t),.68f);
            if(t<7.97f)return FlowFMix(FlowFRepairShot("bed"),FlowFRepairShot("reach"),
                ServiceRig.Ease(6.84f,7.97f,t));
            if(t<10.31f)return FlowFMix(FlowFRepairShot("reach"),FlowFRepairShot("tool"),
                ServiceRig.Ease(8.65f,10.31f,t),.16f);
            if(t<13.68f)return FlowFMix(FlowFRepairShot("tool"),FlowFRepairShot("insert"),
                ServiceRig.Ease(12.72f,13.68f,t));
            if(t<15.96f)return FlowFMix(FlowFRepairShot("insert"),FlowFRepairShot("confirm"),
                ServiceRig.Ease(15.07f,15.96f,t),.13f);
            if(t<18.87f)return FlowFMix(FlowFRepairShot("confirm"),FlowFRepairShot("reach"),
                ServiceRig.Ease(17.16f,18.87f,t),.36f);
            if(t<20.72f)return FlowFMix(FlowFRepairShot("reach"),FlowFRepairShot("bed"),
                ServiceRig.Ease(19.68f,20.72f,t));
            return FlowFMix(FlowFRepairShot("bed"),FlowFRepairShot("wide"),
                ServiceRig.Ease(21.85f,23.8f,t));
        }

        static FlowFLens FlowFSummary(float progress)
        {
            // Remain on the cleaned face instead of starting a new tower RT
            // capture. Both mirrors and the two parked crews fit this view.
            float rise=ServiceRig.Ease(0,1,progress);
            var mid=(DriveDSite.Wash+DriveDSite.Repair)*.5f;
            return new FlowFLens(mid+new Vector3(-2.25f,1.76f,-4.22f),
                new Vector3(-.55f+1.6f*rise,16.2f+1.51f*rise,-19.55f-.65f*rise),48,54);
        }

        static FlowFLens FlowFWide(float side)
        {
            return new FlowFLens(WashCEffects.Face+new Vector3(-1.30f,-1.82f,-4.16f),
                new Vector3(side*11.8f,7.2f,-6.4f),47);
        }

        FlowFLens FlowFBrush(float side,float detail)
        {
            // Same front-plane tangent and head offsets as WashCCamera.
            // Blend by actual sweep progress, never by a projected angle.
            var n=WashCEffects.Normal;
            var v=WashCEffects.Slope;
            var x=side*Vector3.right;
            var roll=BrushCenter;
            float h=Vector3.Dot(roll-WashCEffects.Face,v);
            var follow=new FlowFLens(roll-.13f*n-v*(.16f*h),2.88f*x+3.62f*n+1.91f*v,46,29);
            var contact=new FlowFLens(roll+.84f*x-.35f*n+.31f*v,.62f*x+.49f*n+2.21f*v,35,26);
            return FlowFMix(follow,contact,detail);
        }

        FlowFLens FlowFWash(Vector3 p)
        {
            // Use explicit phases so changing the wash rate, pausing at a
            // turn, or waiting at a shift cannot de-synchronise the camera.
            float t=washing.PhaseT;
            var top=new FlowFLens(WashCEffects.Face+new Vector3(-1.12f,-1.39f,-4.04f),
                new Vector3(-.06f,17.8f,-2.27f),50);
            var left=FlowFWide(-1);
            var right=FlowFWide(1);
            switch(washing.Phase)
            {
                case "dock":return FlowFMix(FlowFApron(p,false,true),left,ServiceRig.Ease(0,.65f,t));
                case "extendL":return left;
                case "rotateL":return FlowFMix(left,FlowFBrush(-1,0),ServiceRig.Ease(.09f,1,t));
                case "lowerL":return FlowFBrush(-1,0);
                case "seatL":return FlowFMix(FlowFBrush(-1,0),FlowFBrush(-1,.42f),ServiceRig.Ease(0,1,t));
                case "up":return FlowFBrush(-1,Lerp(.42f,1,ServiceRig.Ease(0,.14f,t))*
                    (1-ServiceRig.Ease(.26f,.52f,t)));
                case "unseatL":return FlowFBrush(-1,0);
                case "stowL":return FlowFMix(FlowFBrush(-1,0),top,ServiceRig.Ease(.25f,.70f,t),.85f);
                case "shift":return top;
                case "extendR":return FlowFMix(top,right,ServiceRig.Ease(.04f,.79f,t));
                case "rotateR":return FlowFMix(right,FlowFBrush(1,0),ServiceRig.Ease(.09f,1,t));
                case "raiseR":case "seatR":return FlowFBrush(1,0);
                case "down":return FlowFBrush(1,ServiceRig.Ease(.48f,.71f,t)*(1-ServiceRig.Ease(.79f,1,t)));
                case "unseatR":return FlowFBrush(1,0);
                case "stowR":return FlowFMix(FlowFBrush(1,0),right,ServiceRig.Ease(0,.51f,t),.55f);
                case "home":return FlowFMix(right,FlowFSummary(0),ServiceRig.Ease(.28f,1,t));
                case "done":return FlowFSummary(0);
                default:return left;
            }
        }
    }
}
