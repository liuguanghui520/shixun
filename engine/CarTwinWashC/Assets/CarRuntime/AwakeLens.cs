using UnityEngine;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // Project in vehicle space (+Z nose). Each of the four frustum planes
    // constrains the camera independently. Solving the two opposing pairs
    // also centres a deployed tool or an overhang, with no renderer queries.
    internal struct PVFrame
    {
        readonly Vector3 right, up, back;
        readonly float w, top, bottom;
        float l, r, high, low, front, rear;

        public PVFrame(Quaternion rotation, float tanV, float aspect, float width, float above, float below)
        {
            right=rotation*Vector3.right;
            up=rotation*Vector3.up;
            back=rotation*Vector3.back;
            w=tanV*aspect*width;
            top=tanV*above;
            bottom=tanV*below;
            l=r=high=low=front=rear=float.NegativeInfinity;
        }

        public void Point(Vector3 p)
        {
            float depth=Vector3.Dot(p,back);
            float x=Vector3.Dot(p,right), y=Vector3.Dot(p,up);
            r=Max(r,x+w*depth);
            l=Max(l,-x+w*depth);
            high=Max(high,y+top*depth);
            low=Max(low,-y+bottom*depth);
            front=Max(front,depth);
            rear=Max(rear,-depth);
        }

        public void Box(float x0,float x1,float y0,float y1,float z0,float z1)
        {
            for(int k=0;k<8;++k)
                Point(new Vector3((k&1)==0?x0:x1,(k&2)==0?y0:y1,(k&4)==0?z0:z1));
        }

        // Segmented extents of the delivered GLBs. Keep the narrow mirror,
        // antenna and lifting gear tips separate from the lower body.
        public void Body(string id)
        {
            if(id=="CAR_003")
            {
                Box(-.35f,.35f,0,.34f,-.425f,.425f);
                Box(-.216f,.216f,.13f,.55f,-.495f,.495f);
                Box(-.31f,.31f,.24f,.49f,-.09f,.09f);
                Box(-.34f,.34f,.89f,1.05f,-.492f,-.309f);
                Box(-.13f,.13f,1.01f,1.075f,-.47f,-.45f);
                Box(-.169f,.169f,.54f,.857f,.28f,.496f);
            }
            else if(id=="CAR_001")
            {
                Box(-1.16f,1.16f,.41f,1.55f,-3.09f,3.09f);
                Box(-1.16f,1.16f,0,1.20f,-2.56f,2.56f);
                Box(-1.10f,1.10f,1.4f,2.96f,.40f,2.88f);
                Box(-1.35f,1.35f,1.7f,2.61f,1.70f,2.51f);
                Box(-.89f,.89f,.38f,1.64f,3.04f,3.99f);
                Box(-1.16f,1.16f,1.25f,2.78f,-3.08f,.47f);
                Box(-.54f,.85f,2.54f,3.96f,-1.92f,1.38f);
            }
            else
            {
                Box(-.94f,.94f,.30f,1.28f,-2.67f,2.67f);
                Box(-.94f,.94f,0,.78f,-1.82f,2.07f);
                Box(-.87f,.87f,1.21f,1.87f,-1.02f,.95f);
                Box(-1.14f,1.14f,1.07f,1.48f,.70f,1.21f);
            }
        }

        public Vector3 Eye(float zoom,float clearance)
        {
            float depth=Max((l+r)/Max(.0001f,2*w),(high+low)/(top+bottom));
            float middle=(front-rear)*.5f;
            float d=Max(front+clearance,middle+(depth-middle)*zoom);
            // A non-symmetric vertical gate leaves the telemetry strip clear.
            // The subject remains the dolly centre at non-default zoom.
            float y=(high-low+(bottom-top)*depth)*.5f;
            return right*((r-l)*.5f)+up*y+back*d;
        }

        // An aerial view has an explicit centre on the road. Preserve the
        // lateral composition and retreat along the optic axis just enough
        // to fit a wide tool, even at the shortest permitted boom length.
        public Vector3 Contain(Vector3 eye)
        {
            float x=Vector3.Dot(eye,right), y=Vector3.Dot(eye,up);
            float required=Max(Max(r-x,l+x)/w,Max((high-y)/top,(low+y)/bottom));
            return eye+back*Max(0,required-Vector3.Dot(eye,back));
        }
    }

    internal static class AwakeLens
    {
        // 36 x 20.25 mm photographic gate. The same shot-local progress is
        // used in the still-frame examiner and the real-time opening.
        const float HalfDiagonal=20.6522f;

        public static Vector3 FrontFocus(string vehicleId)
        {
            if(vehicleId=="CAR_001") return new Vector3(0,1.025f,3.90f);
            if(vehicleId=="CAR_003") return new Vector3(0,.755f,.493f);
            return new Vector3(0,.65f,2.659f);
        }

        public static void Frame(Camera camera, Transform vehicle, int shot, float u, string vehicleId="CAR_002")
        {
            if(!camera || !vehicle || shot<1 || shot>3) return;
            float t=Clamp01(u);
            float aspect=camera.aspect;
            if(!(aspect>0) || float.IsInfinity(aspect)) aspect=16f/9;
            bool wash=vehicleId=="CAR_001", rover=vehicleId=="CAR_003";
            bool profile=shot==1, detail=shot==3;
            float lens=profile?72f:detail?39f:54f;
            float tanV=HalfDiagonal/(lens*Sqrt(1f+aspect*aspect));
            // Protect the 24 m stage shadow range on narrow canvases.
            float minH=detail?.052f:wash?.285f:rover?.058f:.213f;
            tanV=Max(tanV,minH/aspect);
            if(!detail) tanV=Max(tanV,wash?.153f:rover?.045f:.098f);
            float azimuth=profile?-90f:detail?Lerp(-7,-3,t):Lerp(-45,-38,t);
            if(wash) azimuth=-azimuth;
            float pitch=profile?Lerp(3.2f,2.2f,t):detail?Lerp(4.2f,2.7f,t):Lerp(2,4,t);
            Quaternion rotation=Quaternion.Euler(pitch,180+azimuth,0);
            float width=detail?Lerp(.84f,.913f,t):Lerp(.776f,.827f,t);
            float height=detail?Lerp(.85f,.92f,t):Lerp(.755f,.814f,t);
            var fit=new PVFrame(rotation,tanV,aspect,width,height,height);
            if(!detail) fit.Body(vehicleId);
            else if(wash)
            {
                // Front reservoir, its stainless carrier and the two lamp pods.
                fit.Box(-.83f,.83f,.50f,1.54f,3.37f,3.985f);
                fit.Box(-1.12f,1.12f,.66f,1.23f,3.02f,3.09f);
            }
            else if(rover)
            {
                // The movable visible/thermal head, plinth and lower lidar.
                fit.Box(-.17f,.17f,.524f,.856f,.294f,.50f);
                fit.Box(-.09f,.09f,.411f,.54f,.425f,.482f);
            }
            else
            {
                fit.Box(-.9f,.9f,.45f,1.22f,2.29f,2.56f);
                fit.Box(-.51f,.51f,.39f,1.19f,2.52f,2.668f);
            }
            camera.nearClipPlane=rover?.017f:.065f;
            camera.fieldOfView=2*Atan(tanV)*Rad2Deg;
            camera.transform.SetPositionAndRotation(vehicle.TransformPoint(fit.Eye(1,.12f)),vehicle.rotation*rotation);
        }

        // Called in place of the original fixed 9.45 m boom. Fit every
        // intermediate angle as the top shot tips into the live chase lens.
        public static void Homecoming(Camera camera,Transform vehicle,string vehicleId,float blend)
        {
            if(blend>=1) return;
            var cam=camera.transform;
            float t=Clamp01(blend);
            Quaternion follow=Quaternion.Inverse(vehicle.rotation)*cam.rotation;
            Quaternion rotation=Quaternion.Slerp(Quaternion.LookRotation(Vector3.down,Vector3.forward),follow,t);
            float aspect=Max(.25f,camera.aspect);
            float fov=Lerp(39,camera.fieldOfView,t);
            var fit=new PVFrame(rotation,Tan(fov*Deg2Rad*.5f),aspect,.83f,.80f,.80f);
            fit.Body(vehicleId);
            var eye=fit.Eye(1,.16f);
            // Carry the final eye offset in camera axes while the rig rotates.
            // Blending world positions here would pan past a narrow portrait gate.
            Vector3 target=rotation*(Quaternion.Inverse(follow)*vehicle.InverseTransformPoint(cam.position));
            float settle=SmoothStep(0,1,InverseLerp(.74f,1,t));
            var guard=new PVFrame(rotation,Tan(fov*Deg2Rad*.5f),aspect,.92f,.90f,.91f);
            guard.Body(vehicleId);
            eye=guard.Contain(Vector3.Lerp(eye,target,settle));
            camera.fieldOfView=fov;
            cam.SetPositionAndRotation(vehicle.TransformPoint(eye),vehicle.rotation*rotation);
        }
    }
}
