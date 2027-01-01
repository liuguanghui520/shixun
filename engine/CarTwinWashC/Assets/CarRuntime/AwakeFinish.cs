using UnityEngine;

namespace CarTwin.Runtime
{
    // The fleet has no shared RS plate mesh. Light each vehicle's actual nose,
    // using the same point for the front sweep and camera focus.
    internal sealed class AwakeFinish : System.IDisposable
    {
        static readonly int Frame=Shader.PropertyToID("_AwakeFleet");
        readonly Vector4 settings;

        public AwakeFinish(string id)
        {
            var focus=AwakeLens.FrontFocus(id);
            // XY are height and forward offset, Z is the front light size
            // and W the softbox scale relative to the original studio.
            settings=id=="CAR_003" ? new Vector4(focus.y,focus.z,.43f,.36f) :
                     id=="CAR_001" ? new Vector4(focus.y,focus.z,2.05f,1.78f) :
                                      new Vector4(focus.y,focus.z,1.76f,1.18f);
        }
        public void SetActive(bool active) => Shader.SetGlobalVector(Frame,active?settings:Vector4.zero);
        public void Dispose() => SetActive(false);
    }
}
