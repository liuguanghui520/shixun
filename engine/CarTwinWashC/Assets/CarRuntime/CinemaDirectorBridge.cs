using System;
using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Scripting;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        [Serializable] sealed class CinemaRequest
        {
            public string op="";
            public float time=-1;
        }

        double cinemaTime, cinemaReportAt;
        int cinemaLastCut,cinemaStartFrame;
        bool cinemaRunning, glintSelected;
#if UNITY_EDITOR
        // Set only by the local editor proof tool. No override in the player.
        int cinemaVariant=-1;
#endif

        bool InCinema => Site!=null && Site.Mode=="film";
        bool InGlint => Site!=null && Site.Mode=="glint";
        static bool Simulation(Telemetry t) => t.source=="local" || (t.source=="sim" && t.online);
        bool CinemaAvailable => !DrivingD && Site!=null && Simulation(state) && !scene.aerial && !opening &&
                                currentShot==0 && !InRepair && Site.Mode!="work";
        bool GlintAvailable => InGlint && CinemaAvailable && !scene.tour &&
            (SkyPhase==0 || SkyPhase==1) && picture!=null && picture.Tier==3 &&
            picture.Settings.reflections && picture.Settings.reflectionStrength>0;

#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void CarTwinCinema(float time,float duration,int shot,int playing);
        [DllImport("__Internal")] static extern void CarTwinGlint(float time,float duration,int playing);
        [DllImport("__Internal")] static extern void CarTwinCinemaRender(int tier,int frameCount,
            int grade,int qualityAA,int dither,int resolve,int passes,int format,float ev,
            int mirrorTower,int mirrorWidth,int mirrorHeight,int mirrorCount,
            int closeFocus,float focusStart,float focusEnd,float focusRadius);
        // Observe the actual station pipeline on the existing metrics cadence.
        // This is independent of the film camera and has no payload strings.
        void ReportCinemaRender()
        {
            if(closed || Site==null || picture==null)return;
            Vector4 stats=Shader.GetGlobalVector("_CinemaMirrorStats");
            CarTwinCinemaRender(picture.Tier,Time.frameCount,picture.FilmGrade?1:0,
                picture.FilmQualityAA?1:0,picture.FilmDither?1:0,picture.FilmResolve?1:0,
                picture.FilmPasses,picture.FilmHDRFormat,picture.FilmPhotographicEV,
                stats.x>.5f?1:0,Mathf.RoundToInt(stats.y),Mathf.RoundToInt(stats.z),Mathf.RoundToInt(stats.w),
                picture.FilmCloseFocus?1:0,picture.FilmFocusStart,picture.FilmFocusEnd,picture.FilmFocusRadius);
        }
#endif
        void ReportCinema()
        {
            cinemaLastCut=CinemaDirector.Cut((float)cinemaTime);
            cinemaReportAt=Time.unscaledTimeAsDouble+.125;
#if UNITY_WEBGL && !UNITY_EDITOR
            // Numeric ABI only. No temporary UTF-8 buffers, JSON or per-frame managed allocations.
            CarTwinCinema((float)cinemaTime,CinemaDirector.Duration,cinemaLastCut,cinemaRunning?1:0);
#endif
        }
        void ReportGlint()
        {
            cinemaReportAt=Time.unscaledTimeAsDouble+.125;
#if UNITY_WEBGL && !UNITY_EDITOR
            CarTwinGlint((float)cinemaTime,GlintLens.Duration,cinemaRunning?1:0);
#endif
        }
        // The two views are mutually exclusive. Reuse the film clock, never
        // dispatch film progress for this one-shot move. The three orbit
        // controls retain the last position when the viewer takes over.
        void StopGlint()
        {
            if(!glintSelected)return;
            glintSelected=cinemaRunning=false;
            cinemaTime=0;
            ReportGlint();
        }
        void GlintControl(CinemaRequest cmd)
        {
            if(!GlintAvailable){StopGlint();return;}
            switch(cmd.op){
                case "glintPlay": cinemaTime=0;cinemaRunning=true;break;
                case "glintPause":
                    if(!glintSelected)return;
                    cinemaRunning=false;break;
                case "glintSeek":
                    if(!Finite(cmd.time) || cmd.time<0)return;
                    cinemaTime=Mathf.Min(cmd.time,GlintLens.Duration);
                    cinemaRunning=false;break;
                default:return;
            }
            glintSelected=true;
            cinemaStartFrame=Time.frameCount;
            PoseGlint();
            ReportGlint();
        }
        void PoseGlint()
        {
            GlintLens.Move((float)cinemaTime,SkyPhase,view.aspect,picture.Settings.lightAngle,
                out sweep,out lift,out scale);
        }
        void EnterCinema()
        {
            if(!CinemaAvailable)return;
            StopGlint();
            if(!InCinema)
            {
                Site.Mode="film";
                cinemaTime=0;
                cinemaStartFrame=Time.frameCount;
                cinemaRunning=true;
                instruments.SetVisible(false);
            }
            ReportCinema();
        }
        void LeaveCinema()
        {
            if(!InCinema)return;
            cinemaRunning=false;
            Site.Mode="normal";
            ReportCinema();
        }
        [Preserve] public void SetCinema(string json)
        {
            if((!InCinema && !InGlint) || !CinemaAvailable || string.IsNullOrWhiteSpace(json) || json.Length>128)return;
            var cmd=new CinemaRequest();
            try { JsonUtility.FromJsonOverwrite(json,cmd); }
            catch(ArgumentException){return;}
            if(InGlint){GlintControl(cmd);return;}
            switch(cmd.op)
            {
                case "play":
                    if(cinemaTime>=CinemaDirector.Duration)cinemaTime=0;
                    cinemaRunning=true;break;
                case "pause": cinemaRunning=false;break;
                case "seek":
                    if(!Finite(cmd.time) || cmd.time<0)return;
                    cinemaTime=Mathf.Clamp(cmd.time,0,CinemaDirector.Duration);
                    cinemaRunning=false;break;
                case "restart": cinemaRunning=true;cinemaTime=0;break;
                default:return;
            }
            cinemaStartFrame=Time.frameCount;
            ReportCinema();
        }
        void TickCinema(float seconds)
        {
            if(glintSelected){
                if(!GlintAvailable){StopGlint();return;}
                if(!cinemaRunning || Time.frameCount==cinemaStartFrame)return;
                cinemaTime=System.Math.Min(GlintLens.Duration,cinemaTime+seconds);
                PoseGlint();
                if(cinemaTime>=GlintLens.Duration)cinemaRunning=false;
                if(!cinemaRunning || Time.unscaledTimeAsDouble>=cinemaReportAt)ReportGlint();
                return;
            }
            if(!InCinema)return;
            if(!CinemaAvailable){LeaveCinema();return;}
            if(cinemaRunning && Time.frameCount!=cinemaStartFrame)
            {
                cinemaTime+=seconds;
                if(cinemaTime>=CinemaDirector.Duration)cinemaTime-=CinemaDirector.Duration;
            }
            if(cinemaLastCut!=CinemaDirector.Cut((float)cinemaTime) || Time.unscaledTimeAsDouble>=cinemaReportAt)
                ReportCinema();
        }
        void CinemaFrame()
        {
            int index=-1;
#if UNITY_EDITOR
            index=cinemaVariant;
#endif
            var shot=CinemaDirector.At((float)cinemaTime,view.aspect,track.Phase,index);
            Vector3 delta=shot.target-shot.eye;
            view.transform.SetPositionAndRotation(shot.eye,Quaternion.LookRotation(delta,Vector3.up));
            view.nearClipPlane=shot.near;
            view.farClipPlane=delta.magnitude+7000f;
            view.fieldOfView=shot.fov;
            if(urpAsset!=null)
            {
                int count=picture.Tier>=2?2:1;
                if(urpAsset.shadowCascadeCount!=count)urpAsset.shadowCascadeCount=count;
            }
            UpdateShadowDistance(shot.shadow);
            instruments.Frame(view,true);
        }
    }
}
