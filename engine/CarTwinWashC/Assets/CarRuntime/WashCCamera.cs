using UnityEngine;

namespace CarTwin.Runtime
{
    // All points are actual scene metres. These cuts are keyed to motion
    // phases; neither camera motion nor a pause can advance the controller.
    internal static class WashCCamera
    {
        internal static string Automatic(string phase,float t)
        {
            switch(phase)
            {
                case "rotateL": case "rotateR": case "lowerL": case "raiseR":
                    return "rotate";
                case "seatL": case "up": return phase=="up" && t>.29f ? "follow":"contact";
                case "seatR": case "down": return phase=="down" && t>.73f ? "contact":"follow";
                case "unseatR": return "contact";
                case "unseatL": return "follow";
                case "stowL": return t<.50f ? "rotate":"top";
                case "shift": return "top";
                case "extendR": return t<.51f ? "top":"wide";
                case "stowR": return "rotate";
                case "home": return t<.56f ? "wide":"reflect";
                case "done": return "reflect";
                default:return "wide";
            }
        }
        internal static bool TryFrame(string camera,string phase,float phaseT,
            Vector3 rollCenter,Vector3 rollAxis,out Vector3 focus,out Vector3 offset,out float fov)
        {
            focus=WashCEffects.Face;
            offset=new Vector3(14.30f,7.2f,-5.4f);
            fov=45;
            if(camera=="manual")return false;
            string shot=camera=="auto"?Automatic(phase,phaseT):camera;
            // Fixed sight lines for the driving manoeuvre and cleared glass;
            // neither is coupled to a hidden, parked or missing brush.
            if(shot=="top")
            {
                focus+=new Vector3(-1.12f,-1.39f,-4.04f);
                offset=new Vector3(-.06f,17.8f,-2.27f);
                fov=50;
                return true;
            }
            if(shot=="reflect")
            {
                focus.y+=.14f;
                offset=new Vector3(.08f,7.9f,-1.85f);
                fov=43;
                return true;
            }
            Vector3 n=WashCEffects.Normal,v=WashCEffects.Slope,x=new Vector3(1,0,0);
            Vector3 p=rollCenter-focus;
            float u=p.x,d=Vector3.Dot(p,n),s=Vector3.Dot(p,v);
            bool onPlate=Mathf.Abs(u)<3.3f && Mathf.Abs(s)<2.85f && d>.44f && d<.95f;
            float side=u>0?1:-1;
            // The close shot looks obliquely along a real glass tangent away
            // from both the coupler and end plates. Fall back to a safe wide
            // view if the head is inside the truck, including a manual cut.
            if(shot=="contact" && onPlate && Mathf.Abs(rollAxis.x)>.999f)
            {
                focus=rollCenter+.84f*side*x-.35f*n+.31f*v;
                offset=.62f*side*x+.49f*n+2.21f*v;
                fov=35;
                return true;
            }
            if(shot=="follow" && onPlate)
            {
                focus=rollCenter-.13f*n-v*(.16f*s);
                offset=side*2.88f*x+3.62f*n+1.91f*v;
                fov=46;
                return true;
            }
            if(shot=="rotate" && Mathf.Abs(u)<4 && Mathf.Abs(s)<4 && d>.31f && d<2.8f)
            {
                focus=rollCenter+.12f*n;
                offset=side*3.85f*x+3.43f*n+2.34f*v;
                fov=44;
                return true;
            }
            focus+=new Vector3(-1.30f,-1.82f,-4.16f);
            return true;
        }
    }
}
