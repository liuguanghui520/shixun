using UnityEngine;
using UnityEngine.Scripting;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime {
 public sealed partial class CarBridge {
    [System.Serializable] sealed class SolarShot { public string view="normal";public bool guide=true; }
    float sweep,lift,scale=1;
    SolarPark Site => scene.field && !scene.autumn ? track?.Park:null;
    [Preserve] public void SetStation(string json) {
        if(Site==null || string.IsNullOrEmpty(json) || json.Length>1536)return;
        SolarShot shot; try {shot=JsonUtility.FromJson<SolarShot>(json);} catch(System.ArgumentException){return;}
        if(shot==null)return;
        // In Drive D only physical arrival may transfer ownership. In
        // particular, a delayed "normal" must not tear down a live job.
        if(DrivingD && (DriveDJob || DriveDJobActive || shot.view!="normal"))return;
        if(washing.Active && shot.view!="work")
        {
            pendingWashView=json;
            washing.Stop();
            ReportWash("returning");
            return;
        }
        if(shot.view=="film"){EnterCinema();return;}
        Site.Guide=shot.guide;
        switch(shot.view){
            case "repair":if(!AllowedRepair())return;break;
            case "work":if(state.vehicleId!="CAR_001" || scene.tour || state.speed!=0)return;break;
            case "fleet":case "yard":case "tower":case "focus":case "receiver":case "island":case "office":
            case "normal":case "block":case "detail":case "glint":case "back":case "site":break;
            default:return;
        }
        if(shot.view!=Site.Mode){
            StopGlint();
            if(InCinema)LeaveCinema();
            sweep=lift=0;scale=1;
            if(Site.Mode=="repair")LeaveRepair();
            if(shot.view=="repair")StartRepair();
            if(shot.view=="work"){
                track.Dock();
                track.WashPosition(new WashCLane(default),state.headlight,state.engine);
                nextWashReport=0;
            }
            if(Site.Mode=="work" && pvArm>0)StowEquipment();
        }
        Site.Mode=shot.view;
    }
    bool StationOrbit(float dx,float dy,float dz){
        if(DrivingD && Site!=null){
            // F owns the complete transition. A drag here must not silently
            // put the automatic wash camera in manual mode.
            if(!DriveDJob && !DriveDJobActive && !fleetD.Docking && Site.Mode=="normal")
                DriveECameraInput(dx,dy,dz);
            return true;
        }
        if(Site==null||Site.Mode=="normal")return false;
        if(InCinema)return true;
        if(AtWash && (washing.Active || washing.Camera!="auto" || washing.Phase=="done") &&
            washing.Camera!="manual" && (dx!=0 || dy!=0 || dz!=0))
        {
            washing.Camera="manual";sweep=lift=0;scale=1;ReportWash();
        }
        if(glintSelected && (dx!=0 || dy!=0 || dz!=0))StopGlint();
        sweep+=dx*.28f;lift=Clamp(lift+dy*.22f,-80,85);scale=Clamp(scale*Exp(dz*.0011f),.32f,2.4f);return true;
    }
    bool StationFrame(){
        if(Site==null || currentShot!=0 || Site.Mode=="normal")return false;
        if(InCinema){CinemaFrame();return true;}
        Vector3 focus,offset;float fov=38,cap=74;
        bool glint=Site.Mode=="glint";
        switch(Site.Mode){
            case "repair":RepairFrame(out focus,out offset,out fov,out cap); break;
            case "yard":focus=new Vector3(86,3,-22);offset=new Vector3(-49,45,-57);fov=48;cap=118;break;
            case "office":focus=new Vector3(-61,2.5f,-51);offset=new Vector3(-14,6,-21);fov=38;break;
            case "site":focus=new Vector3(156,0,-283);offset=new Vector3(674,1356,-1227);fov=43.5f;cap=44;break;
            case "tower":focus=new Vector3(0,120,0);offset=new Vector3(-164,60,-337);fov=43;cap=44;break;
            case "focus":focus=new Vector3(0,222,0);offset=new Vector3(-80,-52,-148);fov=32;cap=60;break;
            case "receiver":focus=new Vector3(0,231,0);offset=new Vector3(30,9,-52);fov=38;cap=99;break;
            case "island":focus=new Vector3(0,7,77);offset=new Vector3(88,58,-91);fov=46;cap=149;break;
            case "block":focus=new Vector3(0,2,-200);offset=new Vector3(-64,129,-127);fov=51;cap=43;break;
            case "work":
                if(Site.WashGlint && Site.TrialMode=="glint")
                {
                    glint=true;sweep=lift=0;scale=1;
                    goto case "glint";
                }
                if(AtWash && (washing.Active || washing.Camera!="auto" || washing.Phase=="done") &&
                    washing.Camera!="manual" &&
                    WashCCamera.TryFrame(washing.Camera,washing.Phase,washing.PhaseT,BrushCenter,BrushAxis,
                        out focus,out offset,out fov))
                {sweep=lift=0;scale=1;break;}
                focus=SolarPark.Trial+new Vector3(-1.6f,2,-5.35f);offset=new Vector3(-11,7,-11);fov=46;break;
            case "glint":{
                Light source=RenderSettings.sun;
                var sun=source ? -source.transform.forward : new Vector3(.69f,1,-1.04f).normalized;
                GlintLens.Frame(SolarPark.Trial+Vector3.up*3.5f,sun,SkyPhase,
                    view.aspect,scale,out focus,out offset,out fov);
                cap=Clamp(offset.magnitude+20f,26f,60f);
                break;
            }
            case "detail":focus=SolarPark.Trial+Vector3.up*3.08f;offset=SkyPhase==1?new Vector3(-7.8f,6.7f,-4.9f):new Vector3(6,7,-8);fov=43;break;
            case "back":focus=SolarPark.Trial+Vector3.up*2.64f;offset=SkyPhase==1?new Vector3(4,-1.8f,-7):new Vector3(-5,-1.8f,7);fov=44;break;
            default:
                var q=Quaternion.Euler(0,track.Phase*Rad2Deg,0);
                focus=q*new Vector3(1.6f,1.05f,-180);
                offset=q*new Vector3(-11,6.5f,-21);fov=35;break;
        }
        float wide=Max(1,1.53f/view.aspect);
        var rot=Quaternion.LookRotation(-offset);
        float pitch0=Asin(offset.y/offset.magnitude)*Rad2Deg;
        rot=Quaternion.Euler(Clamp(pitch0+lift,-32,89),rot.eulerAngles.y+sweep,0);
        // A focal-length change at a fixed eye keeps the reflection on the glass.
        // The other station views retain their original dolly zoom.
        var eye=glint ? (sweep==0 && lift==0 ? focus+offset : focus-rot*Vector3.forward*offset.magnitude) :
            focus-rot*Vector3.forward*offset.magnitude*scale*Min(2.4f,wide);
        eye.y=Max(.18f,eye.y);
        view.transform.SetPositionAndRotation(eye,Quaternion.LookRotation(focus-eye));
        view.nearClipPlane=glint?.12f:InRepair?Clamp(offset.magnitude*scale*.029f,.003f,.11f):offset.magnitude>100?1.4f:Min(.56f,Max(.045f,offset.magnitude*scale*.019f));
        view.farClipPlane=Vector3.Distance(eye,focus)+7000;
        view.fieldOfView=fov;
        if(urpAsset!=null){
            int cascades=picture.Tier>=2 && cap>15?2:1;
            if(urpAsset.shadowCascadeCount!=cascades)urpAsset.shadowCascadeCount=cascades;
        }
        if(Site.Mode=="repair")cap=Min(cap,Max(offset.magnitude*scale+5f,6f));
        else if(Site.Mode=="detail" || Site.Mode=="back" || Site.Mode=="work")
            cap=Clamp(offset.magnitude*scale+20f,26f,60f);
        UpdateShadowDistance(cap);
        instruments.Frame(view,true);
        return true;
    }
 }

 // A camera-only optical solution. No heliostat pose or lighting state is written.
 internal static class GlintLens {
    internal const float Duration=8f;
    static float DistanceFor(float aspect)=>8.7f+3.15f*Clamp01((1.2f-aspect)/.7f);
    // Small physical orbit plus a lens pull. Position, aim and mirror
    // incidence always pass through the same camera path as a manual drag.
    internal static void Move(float time,int phase,float aspect,float lightAngle,
                              out float yaw,out float pitch,out float zoom){
        float t=Clamp01(time/Duration);
        float u=t*t*(3f-2f*t), bow=4f*u*(1f-u);
        // A custom azimuth can make the reflection oblique enough to run
        // off the outer edge. Blend into a smaller, inward-biased orbit.
        float arc=8.7f/DistanceFor(aspect);
        float bias=SmoothStep(0f,1f,Abs(lightAngle)/55f);
        bool gold=phase==1;
        yaw=Lerp((gold?-.38f-2.37f*u:.18f+2.38f*u)*arc,(gold?1:-1)*(1.62f-.66f*u),bias);
        pitch=Lerp((gold?-.51f*bow:-1.18f-.21f*bow)*arc,-1.2f-.18f*bow,bias);
        zoom=Lerp(.98f,.71f,u);
    }
    internal static void Frame(Vector3 pivot,Vector3 sun,int phase,float aspect,float scale,
                               out Vector3 focus,out Vector3 offset,out float fov){
        bool parked=phase==2;
        Vector3 receiver=new Vector3(0,232,0);
        Vector3 n=parked ? new Vector3(0,.99863f,-.05234f).normalized :
            (sun+(receiver-pivot).normalized).normalized;
        Vector3 right=new Vector3(-n.z,0,n.x);
        right=right.sqrMagnitude<1e-9f?Vector3.right:right.normalized;
        Vector3 down=Vector3.Cross(n,right);
        Vector3 center=pivot+.35f*n;
        float distance=DistanceFor(aspect);
        Vector3 eye,pin;
        if(parked){
            // The parked mirror is almost horizontal. Photograph the actual
            // night sky and fixtures instead of aiming along a daylight ray.
            eye=center+new Vector3(.46f,.765f,-.45f).normalized*(distance+1.2f);
            pin=center;
        }else{
            // Choose a position inside a facet, clear of its mullions.
            // Reflect a ray from the visible 9 m receiver wall at that point.
            pin=center+(phase==1?2.12f*right-.70f*down:-2.10f*right+.65f*down);
            Vector3 wall=receiver+9f*new Vector3(pin.x,0,pin.z).normalized;
            eye=pin+distance*Vector3.Reflect((pin-wall).normalized,n);
        }

        // Perspective skews the frame of a tilted mirror. Centre the four
        // projected corners, then fit both dimensions for the actual viewport.
        Vector3 ray=(center-eye).normalized;
        float extent=0;
        for(int step=0;step<3;step++){
            Vector3 x=Vector3.Cross(Vector3.up,ray).normalized;
            Vector3 y=Vector3.Cross(ray,x);
            float left=100,bottom=100,top=-100,edge=-100;
            for(int k=0;k<4;k++){
                Vector3 v=center-eye+((k&1)==0?-3:3)*right+((k&2)==0?-2.5f:2.5f)*down;
                float inv=1f/Max(.1f,Vector3.Dot(ray,v));
                float u=Vector3.Dot(x,v)*inv, w=Vector3.Dot(y,v)*inv;
                left=Min(left,u); edge=Max(edge,u); bottom=Min(bottom,w); top=Max(top,w);
            }
            if(step<2)ray=(ray+.5f*((left+edge)*x+(bottom+top)*y)).normalized;
            else extent=Max(Max(-left,edge)/Max(.35f,aspect),Max(-bottom,top));
        }
        // At long focal lengths progressively bias the framing toward the
        // receiver while leaving enough of the shaft to show its direction.
        Vector3 subject=Vector3.Lerp(ray,(pin-eye).normalized,Clamp01(1-scale)*.78f).normalized;
        offset=-subject*(center-eye).magnitude;
        focus=eye-offset;
        fov=Clamp(2*Rad2Deg*Atan(1.10f*extent*scale),8,78);
    }
 }
}
