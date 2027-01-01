using Unity.Collections;
using UnityEngine;
using UnityEngine.Rendering;
using System.IO;
using static UnityEngine.Mathf;
namespace CarTwin.Runtime {
 // Packed meshes are in the local space of their own joint. Reflection through Y=Z
 // changes the handedness of angular rotations, not just the order of XYZ.
 internal sealed partial class ServiceRig {
    readonly Mesh[,] parts=new Mesh[3,13];
    readonly float[] samples;
    readonly int hz,frames;
    readonly Material surface;
    readonly float[] q=new float[7];
    readonly Matrix4x4[] m=new Matrix4x4[13];
    static readonly Vector3[] pos={new Vector3(.25f,.811f,-1.42f),Vector3.zero,new Vector3(0,.264f,-.19f),
       new Vector3(.78f,0,0),new Vector3(.515f,0,.19f),new Vector3(.125f,0,0),new Vector3(.1f,0,0)};
    static readonly Vector3[] axes={Vector3.zero,Vector3.down,Vector3.forward,Vector3.forward,Vector3.left,Vector3.forward,Vector3.left};
    static readonly int Signals=Shader.PropertyToID("_RepairSignals");
    static readonly int TipId=Shader.PropertyToID("_CinemaTip");
    public static readonly Vector3 Socket=DriveDSite.Repair+new Vector3(.139f,1.646f,-.342f);
    public static readonly Vector3 Stop=DriveDSite.Repair+new Vector3(-1.42f,0,-1.90f);
    public Vector3 Tip {get;private set;}
    public float Angle=>q[6];
    public float ErrorMM {get;private set;}
    public ServiceRig(Material mat){
        surface=mat;
        var data=Resources.Load<TextAsset>("Works/ServiceMotion");
        if(!data)throw new InvalidDataException("Missing service motion");
        try{
            var bytes=data.GetData<byte>();
            if(!System.BitConverter.IsLittleEndian || bytes.Length<12 || (bytes.Length&3)!=0)
                throw new InvalidDataException("Service motion layout");
            var header=bytes.Reinterpret<int>(1);
            hz=header[0];frames=header[1];
            if(hz!=120||frames!=hz*24+1||header[2]!=7||header.Length!=3+frames*7)
                throw new InvalidDataException("Service timebase");
            samples=new float[frames*7];
            NativeArray<float>.Copy(bytes.Reinterpret<float>(1),3,samples,0,samples.Length);
        }finally{Resources.UnloadAsset(data);}
        data=Resources.Load<TextAsset>("Works/ServiceRig");
        if(!data)throw new InvalidDataException("Missing service rig");
        try{
            var pack=new ElectricalWorks.Batch.Packed(data,0x314D5241u);
            for(int l=0;l<3;l++)for(int p=0;p<13;p++)parts[l,p]=pack.Read("Arm L"+l+" body"+p);
            pack.End("Service rig");
        }catch{
            foreach(var mesh in parts)if(mesh)Object.Destroy(mesh);
            throw;
        }finally{Resources.UnloadAsset(data);}
    }
    public static float Ease(float begin,float end,float t){
        float u=Clamp01((t-begin)/(end-begin));return u*u*u*(10+u*(-15+6*u));
    }
    public static float Drive(float t)=>8.4f*Ease(0,4.65f,t);
    public void Pose(Transform body,float time){
        float step=Clamp(time*hz,0,frames-1);
        int k=Min(frames-2,FloorToInt(step));
        for(int j=0;j<7;j++)q[j]=Lerp(samples[7*k+j],samples[7*k+7+j],step-k);
        m[0]=body.localToWorldMatrix*Matrix4x4.Translate(pos[0]);
        for(int i=1;i<=6;i++)m[i]=m[i-1]*Matrix4x4.TRS(pos[i],Quaternion.AngleAxis(q[i-1],axes[i]),Vector3.one);
        m[7]=m[8]=m[6];
        m[9]=m[11]=Matrix4x4.Translate(Socket);
        m[10]=Matrix4x4.TRS(Socket,Quaternion.AngleAxis(-Angle,Vector3.forward),Vector3.one);
        m[12]=Matrix4x4.Translate(DriveDSite.Repair);
        Tip=m[6].MultiplyPoint3x4(Vector3.right*.19f);
        Vector3 rel=Tip-Socket;
        surface.SetVector(TipId,new Vector4(rel.x,rel.y,rel.z,Angle));
        ErrorMM=Vector3.Distance(Tip,Socket-Vector3.forward*.006f)*1000;
        float focus=Ease(8.1f,9.4f,time)*(1-Ease(17.6f,18.5f,time));
        float scan=Ease(9.3f,9.85f,time)*(1-Ease(12.2f,12.8f,time));
        surface.SetVector(Signals,new Vector4(focus, Ease(16.05f,16.15f,time),scan, time));
        UpdateRetainer(time);
    }
    public int Draw(Vector3 eye,bool active,Transform body){
        int lod=0;
        if(!active){
            float d=(eye-body.position).sqrMagnitude;
            if(d>120*120)return 0;
            lod=d>23*23?2:d>8*8?1:0;
            Pose(body,0);
        }
        int n=active?13:9;
        for(int i=0;i<n;i++)Graphics.DrawMesh(parts[lod,i],m[i],surface,i<9?28:0,null,0,null,
            ShadowCastingMode.On,true,null,LightProbeUsage.Off);
        n+=DrawRetainer(active,lod);
        return n;
    }
    public void Dispose(){
        DisposeRetainer();
        foreach(var mesh in parts)if(mesh)Object.Destroy(mesh);
    }
 }
}
