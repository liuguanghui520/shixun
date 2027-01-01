using System.Runtime.InteropServices;
using UnityEngine;
using UnityEngine.Scripting;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
#if UNITY_WEBGL && !UNITY_EDITOR
        [DllImport("__Internal")] static extern void CarTwinOpening(int active,float time,float speed,int shot,float sweep);
#endif
        const float Duration=11.2f;
        bool opening;
        float clock, manualAtStart, sweepPosition;
        int lastCue,preRoll;
        static float Ease(float a,float b,float t)
        {
            float x=Clamp01((t-a)/(b-a));
            return x*x*x*(x*(x*6-15)+10);
        }

        [Preserve]
        public void Awakening(string action)
        {
            if(action=="skip") { EndOpening(); return; }
            if(action!="play" || opening) return;
            clock=0;
            if(!scene.field || !scene.tour || scene.aerial || currentShot!=0 ||
               !state.engine || state.speed!=0 || state.leftDoor || state.rightDoor ||
               state.source!="sim" || !state.online ||
               rsCamera!="normal" || state.view!="orbit")
            {
                OpeningEvent();
                return;
            }
            manualAtStart=vehicle.ManualSteer;
            opening=true;
            lastCue=-1;
            displayed=state.ForTour();
            displayed.speed=0;
            // Pay the two cold WebGPU pipeline costs under the loading cover.
            // Render a real stationary road view, then a black studio exposure.
            // Only publish frame zero when both pipelines have been presented.
            instruments.SetVisible(false);
            preRoll=6;
        }

        void Soundstage(float start,float end,int number)
        {
            float u=Clamp01((clock-start)/(end-start));
            // Slow push with eased handles. Keep movement across the two black cuts.
            float motion=.45f*u+.55f*u*u*(3-2*u);
            sweepPosition=number==3 && clock>=6.2f && clock<=7.1f ? (clock-6.2f)/.9f : -1;
            Shot(number,motion,sweepPosition);
            if(number==2) vehicle.IntroLights(Ease(3.0f,4.12f,clock));
            float fadeIn=number==1?.68f:number==2?.42f:.46f;
            float fadeOut=number==3?.4f:.36f;
            picture.Aperture(Ease(start+.026f,start+fadeIn,clock)*(1-Ease(end-fadeOut,end-.026f,clock)));
        }

        void TickOpening(float dt)
        {
            if(preRoll>0)
            {
                --preRoll;
                if(preRoll==3)
                {
                    track.Suspend(true);
                    vehicle.Woodland(false);
                    Soundstage(0,2.6f,1);
                }
                if(preRoll!=0) return;
                dt=0;
            }
            clock=Min(Duration,clock+dt);
            if(clock<2.6f) Soundstage(0,2.6f,1);
            else if(clock<5.3f) Soundstage(2.6f,5.3f,2);
            else if(clock<8) Soundstage(5.3f,8,3);
            else
            {
                if(currentShot!=0) ReturnToRoad();
                picture.Aperture(Ease(8.025f,8.61f,clock));
                float u=Clamp01((clock-8.8f)/(Duration-8.8f));
                // The preview alone supplies velocity to both the route and wheel integrator.
                displayed.speed=state.TourSpeed*u*u*(3-2*u);
                if(state.headlight && clock<8.82f) vehicle.IntroLights(Ease(8.23f,8.77f,clock));
                if(clock>=Duration) { EndOpening(); return; }
            }
            int cue=FloorToInt(clock*30);
            if(cue!=lastCue) { lastCue=cue; OpeningEvent(); }
        }

        void ReturnToRoad()
        {
            sweepPosition=-1;
            Shot(0,0,-1);
            vehicle.ManualSteer=manualAtStart;
            picture.SetOutdoor(true,scene.autumn);
            track.Suspend(false);
            vehicle.Woodland(scene.autumn);
            track.Lighting(state.night);
            track.Step(0,0,state.headlight,state.engine,state.night,picture.Dynamics,vehicle);
            instruments.SetVisible(false);
        }

        // Interpolate a vehicle-relative boom, not two world positions. At the
        // zenith the up vector is explicitly the car nose, so roll stays defined.
        void FrameHomecoming()
        {
            AwakeLens.Homecoming(view,vehicleRoot,state.vehicleId,Ease(9.92f,Duration,clock));
        }

        void EndOpening()
        {
            if(!opening) return;
            if(currentShot!=0) ReturnToRoad();
            preRoll=0;
            opening=false;
            vehicle.Apply(state);
            picture.Aperture(1);
            instruments.SetVisible(!presentation);
            PresentTelemetry();
            PositionCamera();
            OpeningEvent();
        }

        void OpeningEvent()
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            if(!closed) CarTwinOpening(opening?1:0,clock,displayed.speed,currentShot,sweepPosition);
#endif
        }
    }
}
