using System;
using UnityEngine;
using UnityEngine.Scripting;
using static UnityEngine.Mathf;
namespace CarTwin.Runtime
{
    public sealed partial class CarBridge
    {
        [Serializable] sealed class ReviewRequest {public float metres=-1; public string view=""; public int study=0; }
        bool inspecting;
        string inspection;
        float previousMetres;
        readonly float[] ms=new float[1024], sorted=new float[1024];
        int recorded, slow;
        float total;
        double prevTime;

        [Preserve]
        public void InspectGrove(string json)
        {
            if(!scene.autumn || !scene.field || !scene.tour || !presentation || opening || track==null ||
               state.source!="sim" || !state.online || state.speed!=0 || currentShot!=0 ||
               string.IsNullOrEmpty(json) || json.Length>128) return;
            var r=new ReviewRequest();
            try {JsonUtility.FromJsonOverwrite(json,r);} catch (ArgumentException) {return;}
            if(r.view=="resume"){ReleaseInspection();return;}
            if(!Finite(r.metres)||r.metres<0||r.metres>TestField.Lap) return;
            if(r.view!="chase" && r.view!="side" && r.view!="aerial" && r.view!="cockpit" &&
               r.view!="wide" && r.view!="verge" && r.view!="trail") return;
            if(!inspecting) previousMetres=track.Metres;
            inspecting=true;
            inspection=r.view;
            // Debug opt-outs exist only for held, simulated, UI-free shots.
            int mask=Clamp(r.study,0,31);
            Shader.SetGlobalVector("_GroveStudy",new Vector4(mask&1,(mask>>1)&1,(mask>>2)&1,(mask>>3)&1));
            track.HideUnderstorey=(mask&16)!=0;
            track.SeekForReview(r.metres);
            track.Step(state.TourSpeed,0,displayed.headlight,true,displayed.night,picture.Dynamics,vehicle);
            PositionCamera();
            ReportCourse();
        }
        void ReleaseInspection()
        {
            if(!inspecting) return;
            inspecting=false;
            Shader.SetGlobalVector("_GroveStudy",Vector4.zero);
            track.HideUnderstorey=false;
            track.SeekForReview(previousMetres);
        }
        void ReviewFrame()
        {
            Vector3 p=new Vector3(2.4f,2.06f,-6.78f),target=new Vector3(0,1.16f,.3f);
            float fov=43;
            switch(inspection)
            {
                case "side": p=new Vector3(6.85f,1.01f,-.84f);target=new Vector3(0,1.21f,.11f); fov=36; break;
                case "aerial":p=new Vector3(-4f,35,-9); target=new Vector3(-2,0,1.6f); fov=54;break;
                case "wide":p=new Vector3(2.2f,2.55f,-9.1f); target=new Vector3(-2.6f,2.45f,4); fov=50;break;
                case "trail":p=new Vector3(-1.25f,1.34f,-6.38f);target=new Vector3(-.2f,1.37f,.45f);fov=39;break;
                case "verge":p=new Vector3(-3.85f,.64f,-1);target=new Vector3(-7.35f,.83f,3.2f);fov=47;break;
            }
            view.nearClipPlane=.09f;
            view.fieldOfView=fov;
            view.transform.SetPositionAndRotation(vehicleRoot.TransformPoint(p),
                vehicleRoot.rotation*Quaternion.LookRotation(target-p,Vector3.up));
            instruments.Frame(view);
            UpdateShadowDistance(inspection=="aerial"?68:48);
        }

        void SampleTiming()
        {
            double now=Time.realtimeSinceStartupAsDouble;
            float t=(float)((now-prevTime)*1000);
            if(prevTime>0 && recorded<ms.Length)
            {
                sorted[recorded]=ms[recorded]=t;
                total+=t;
                recorded++;
                if(t>33) slow++;
            }
            prevTime=now;
        }

        void ReportTimings(float rate)
        {
#if UNITY_WEBGL && !UNITY_EDITOR
            Array.Sort(sorted,0,recorded);
            CarTwinMetrics(rate,Screen.width,Screen.height,graphicsApi,Time.frameCount,ms,recorded,
                sorted[Max(0,CeilToInt(.95f*recorded)-1)],sorted[Max(0,CeilToInt(.99f*recorded)-1)],
                slow,total/Max(1,recorded),track?.DrawInstances??0,track?.DrawCalls??0);
#endif
            recorded=slow=0;
            total=0;
        }
    }
}
