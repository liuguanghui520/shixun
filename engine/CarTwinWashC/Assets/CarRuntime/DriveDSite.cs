using UnityEngine;

namespace CarTwin.Runtime
{
    // Drive D overlay on the unmodified CSP1 survey. Coordinates in Unity metres.
    internal static class DriveDSite
    {
        internal const int WashId=0, SpareId=2265, RepairId=2266;
        internal static readonly Vector3 Wash=new Vector3(16f,0f,-340.65f);
        internal static readonly Vector3 Repair=new Vector3(28f,0f,-340.65f);
        internal static readonly Vector3 Spare=new Vector3(61f,0f,-155.6f);
        internal static readonly Vector3 WashOffset=new Vector3(6.4f,0f,-174f);
        internal static readonly Vector3 RepairOffset=new Vector3(18.4f,0f,-174f);
        internal static readonly Vector3 South=new Vector3(0f,.68f,-.73321206f).normalized;
        internal static readonly Vector3 Night=new Vector3(0f,.99863f,-.05234f).normalized;

        internal static Vector3 Position(int index,Vector3 surveyed)
        {
            switch(index)
            {
                case WashId: return Wash;
                case RepairId: return Repair;
                case SpareId: return Spare;
                default: return surveyed;
            }
        }

        // Only two mirrors can lose tracking. The independent flags are shared
        // by orientation, projected shadows and receiver irradiance binning.
        internal const int West=1, East=2, Level=4;
        internal static Vector3 Normal(int id,int flags,Vector3 pin,Vector3 sun,bool dark)
        {
            if(id==RepairId && (flags & Level)!=0)return Vector3.up;
            if(id==WashId && (flags & West)!=0 || id==RepairId && (flags & East)!=0)return South;
            if(dark)return Night;
            return (sun+(new Vector3(0,228.5f,0)-pin).normalized).normalized;
        }

        // Distance from the swept junction and the two approach lanes for scatter.
        static float Box(float x,float z,float cx,float cz,float rx,float rz)
            => Mathf.Max(Mathf.Abs(x-cx)-rx,Mathf.Abs(z-cz)-rz);

        internal static float Apron(float x,float z)
        {
            float junction=Box(x,z,-2f,-351f,12f,14f);
            float lane=Box(x,z,26f,-345.5f,16f,8.5f);
            float west=Box(x,z,-18f,-350.1f,8f,5.4f);
            float radial=Box(x,z,0f,-343f,7.5f,23f);
            return Mathf.Min(Mathf.Min(radial,west),Mathf.Min(junction,lane));
        }
    }
}
