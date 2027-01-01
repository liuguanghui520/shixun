using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    internal sealed partial class ServiceRig
    {
        // All five rigid parts share one axial convention. On the door, +Z is
        // into the cabinet from H. On the wrist it maps to J6's local +X.
        const float LeadMM=2.4f, ReleaseDegrees=300f;
        const float MouthMM=161f, SeatMM=3.25f;
        Mesh hub, ram, driver, keeper, screw;
        float retainerTime,slideMM,turn,outMM,takeUp;
        enum JointState { None, Ready, Opening, Released, Closing, Seated, Clear }
        JointState retainerState;
        internal bool RetainerSecured => retainerState==JointState.Clear;

        // Pose precedes FinishDriveD, which can release the job before Draw.
        // The absolute pose is seekable. Only the receipt needs a history.
        void UpdateRetainer(float t)
        {
            float delta=t-retainerTime;
            retainerTime=t;
            slideMM=turn=outMM=takeUp=0;
            // CarBridge advances at most 100 ms per step. A repeated pose
            // (pause) cannot advance the receipt, and reverse/seek clears it.
            if(t<=0f || delta<0f || delta>.101f)retainerState=JointState.None;
            if(t<13.86f)
            {
                if(t>0f && delta>0f)retainerState=JointState.Ready;
                return;
            }
            if(t>=16.74f)
            {
                if(retainerState==JointState.Seated && delta>0 && t<16.9f &&
                   Abs(Angle-90f)<.5f && Tip.z<Socket.z-.016f)
                    retainerState=JointState.Clear;
                return;
            }
            Vector3 error=(Tip-Socket)*1000f;
            float retreat=-error.z-6f;
            float planned=82f*(1f-Ease(13f,14.4f,t))+128f*Ease(16.35f,17.35f,t);
            const float axisLimit=.0005f;
            var spindle=SpindleFrame(WristFrame());
            bool aligned=error.x*error.x+error.y*error.y<=.08f*.08f &&
                Abs(retreat-planned)<.12f &&
                (spindle.MultiplyVector(Vector3.forward)-Vector3.forward).sqrMagnitude<axisLimit*axisLimit &&
                (spindle.MultiplyVector(Vector3.up)-Vector3.up).sqrMagnitude<axisLimit*axisLimit;
            if(!aligned)
            {
                retainerState=JointState.None;
                return;
            }
            // Opposing flats take up clearance AFTER insertion and release
            // it BEFORE withdrawal. X before 15 s seats the bolt in reverse.
            float engage=Ease(13.86f,14.39f,t)-Ease(14.78f,14.99f,t)
                        +Ease(16.10f,16.23f,t)-Ease(16.50f,16.74f,t);
            takeUp=.85f*(Ease(14.39f,14.42f,t)-Ease(14.76f,14.78f,t)
                         -Ease(16.23f,16.24f,t)+Ease(16.48f,16.50f,t));
            turn=ReleaseDegrees*(Ease(14.42f,14.76f,t)-Ease(16.24f,16.48f,t));
            outMM=LeadMM*turn/360f;
            // Tightening overlaps J6 withdrawal. Follow the measured tip
            // until torque is off. The second bearing carries half the stroke.
            float follow=t>16.35f ? Clamp(retreat,0f,3.5f) : 0f;
            slideMM=engage*(196f-MouthMM-SeatMM-outMM+follow);
            if(delta<=0f)return;

            // Sample both torque strokes inside their arcs, not at a single
            // keyframe. Measure the mouth plane against the moving bolt.
            bool driving=turn>1f && turn<ReleaseDegrees-1f &&
                Abs(MouthMM+slideMM-(196f+retreat)+SeatMM+outMM)<.12f;
            if(retainerState==JointState.Ready && driving && takeUp>0 && ErrorMM<.15f && Abs(Angle)<.5f)
                retainerState=JointState.Opening;
            else if(retainerState==JointState.Opening && outMM>1.999f && slideMM<.01f)
                retainerState=JointState.Released;
            else if(retainerState==JointState.Released && driving && takeUp<0 && Abs(Angle-90f)<.5f)
                retainerState=JointState.Closing;
            else if(retainerState==JointState.Closing && t>=16.48f && turn==0 && outMM==0 && Abs(Angle-90f)<.5f)
                retainerState=JointState.Seated;
        }

        Matrix4x4 WristFrame() => m[6]*Matrix4x4.Rotate(Quaternion.AngleAxis(90f,Vector3.up));
        Matrix4x4 SpindleFrame(Matrix4x4 wrist)
        {
            // Remove the bit's commanded roll from the independent spindle.
            // The return arc of motion.pose unwinds J6 after 18 s.
            float t=retainerTime;
            float roll=t<=18f ? Angle : 90f*Ease(8.20f,9.50f,9.5f-(t-18f)*4.5f/5.4f);
            return wrist*Matrix4x4.Rotate(Quaternion.AngleAxis(roll,Vector3.forward));
        }

        int DrawRetainer(bool active,int lod)
        {
            if(!active || lod!=0)return 0;
            if(!driver)MakeRetainer();
            var wrist=WristFrame();
            var spindle=SpindleFrame(wrist);
            float slide=slideMM*.001f;
            DrawAxial(hub,wrist,28);
            DrawAxial(ram,wrist*Matrix4x4.Translate(Vector3.forward*(slide*.5f)),28);
            DrawAxial(driver,spindle*Matrix4x4.TRS(Vector3.forward*slide,
                Quaternion.AngleAxis(turn+takeUp,Vector3.forward),Vector3.one),28);
            DrawAxial(keeper,m[9],0);
            DrawAxial(screw,m[9]*Matrix4x4.TRS(Vector3.back*(outMM*.001f),
                Quaternion.AngleAxis(turn,Vector3.forward),Vector3.one),0);
            return 5;
        }

        void DrawAxial(Mesh mesh,Matrix4x4 pose,int layer)
        {
            Graphics.DrawMesh(mesh,pose,surface,layer,null,0,null,ShadowCastingMode.On,true,
                null,LightProbeUsage.Off);
        }

        void DisposeRetainer()
        {
            retainerState=JointState.None;
            if(hub)Object.Destroy(hub);
            if(ram)Object.Destroy(ram);
            if(driver)Object.Destroy(driver);
            if(keeper)Object.Destroy(keeper);
            if(screw)Object.Destroy(screw);
            hub=ram=driver=keeper=screw=null;
        }

        void MakeRetainer()
        {
            var b=new AxialMesh();
            try
            {
                hub=b.Hub();
                ram=b.Ram();
                keeper=b.Keeper();
                screw=b.Screw();
                driver=b.Driver();
            }
            catch
            {
                DisposeRetainer();
                throw;
            }
        }

        // Initial construction only. Profiles use millimetres, run forward
        // on an outside wall, then back around a real open bore. Each ring's
        // finish belongs to the strip leading to the next ring.
        sealed class AxialMesh
        {
            const int N=48;
            const float Step=2f*PI/N,UV=.004f;
            const float Head=18.42f, SocketFlat=18.72f;
            const float Male=15.45f, Female=16.55f;
            // The windowed driver is the largest part at 1,212 quads.
            const int Capacity=1212;
            readonly List<Vector3> vertices=new List<Vector3>(4*Capacity);
            readonly List<Vector3> normals=new List<Vector3>(4*Capacity);
            readonly List<Vector2> tex=new List<Vector2>(4*Capacity);
            readonly List<Vector4> finish=new List<Vector4>(4*Capacity);
            readonly List<Color32> colours=new List<Color32>(4*Capacity);
            readonly List<int> indices=new List<int>(6*Capacity);

            // WorksPBR uses sRGB / AO in COLOR and normalized metal,
            // roughness, role byte and normal scale in TEXCOORD1.
            readonly struct Stock
            {
                public readonly Color32 colour;
                public readonly Vector4 pbr;
                public Stock(int rgb,float metal,float rough,int role,float strength,byte ao=255)
                {
                    colour=new Color32((byte)(rgb>>16),(byte)((rgb>>8)&255),(byte)(rgb&255),ao);
                    pbr=new Vector4(metal,rough,role/255f,strength);
                }
            }
            static readonly Stock Steel=new Stock(0xc6cdd2,.995f,.320f,15,.62f);
            static readonly Stock Satin=new Stock(0xdbe0e2,.968f,.404f,16,.54f);
            static readonly Stock Copper=new Stock(0xefa475,.987f,.326f,15,.55f);
            static readonly Stock Dark=new Stock(0x384552,.62f,.473f,13,.62f);
            static readonly Stock Bore=new Stock(0x293745,.67f,.446f,13,.42f,185);
            static readonly Stock Seal=new Stock(0x23292f,0,.798f,14,.71f,228);
            static readonly Stock Orange=new Stock(0xff981b,0,.324f,12,.39f);
            static readonly Stock Teal=new Stock(0x108793,0,.382f,12,.36f);

            enum Detail { Plain, Witness, Port, Teeth }
            readonly struct Ring
            {
                public readonly float z,r;
                public readonly Stock stock;
                public readonly bool hex;
                public readonly Detail detail;
                public Ring(float z,float radius,Stock stock,bool hex=false,Detail detail=Detail.Plain)
                {
                    this.z=z;r=radius;this.stock=stock;this.hex=hex;this.detail=detail;
                }
                public Vector3 Point(int i)
                {
                    // For a hexagon r is the apothem, corners at multiples of 60 degrees.
                    float radius=hex ? r/Cos((i%8-4)*Step) : r;
                    return At(i,radius,z);
                }
            }
            static Vector3 At(int i,float r,float z)
            {
                float a=(i%N)*Step;
                return new Vector3(r*Cos(a),r*Sin(a),z);
            }

            void Vertex(Vector3 p,Vector3 n,float u,float v,Stock s)
            {
                vertices.Add(p*.001f);
                normals.Add(n);
                tex.Add(new Vector2(u*UV,v*UV));
                colours.Add(s.colour);
                finish.Add(s.pbr);
            }

            // U follows the circumferential machining direction. Split hard
            // bevels, the six flats and opening walls at the strip boundaries.
            void Quad(Vector3 a,Vector3 b,Vector3 c,Vector3 d,Stock s,
                      float u=0f,float v=0f,bool round=false)
            {
                Vector3 n=Vector3.Cross(b-a,d-a).normalized;
                Vector3 na=n,nb=n;
                if(round)
                {
                    na=new Vector3(a.x,a.y,0f).normalized*(d.z-a.z);
                    nb=new Vector3(b.x,b.y,0f).normalized*(c.z-b.z);
                    na.z=nb.z=new Vector2(a.x,a.y).magnitude-new Vector2(d.x,d.y).magnitude;
                    na.Normalize();nb.Normalize();
                }
                int k=vertices.Count;
                float du=(b-a).magnitude,dv=(d-a).magnitude;
                Vertex(a,na,u,v,s);Vertex(b,nb,u+du,v,s);
                Vertex(c,nb,u+du,v+dv,s);Vertex(d,na,u,v+dv,s);
                indices.Add(k);indices.Add(k+1);indices.Add(k+2);
                indices.Add(k);indices.Add(k+2);indices.Add(k+3);
            }

            void Shell(params Ring[] rings)
            {
                float v=0;
                for(int j=0;j<rings.Length;j++)
                {
                    var a=rings[j];var b=rings[(j+1)%rings.Length];
                    float u=0;
                    for(int i=0;i<N;i++)
                    {
                        int sector=i%8;
                        Vector3 p=a.Point(i),q=a.Point(i+1);
                        Stock s=a.stock;
                        if(a.detail==Detail.Witness)
                        {
                            // A single orange line and a shorter opposing
                            // doublet make a sub-turn readable on both sides.
                            if(i==0 || i==1 || i==22 || i==25)s=Orange;
                            else if(i==23 || i==24 || i==47 || i==2)s=Dark;
                        }
                        if(a.detail==Detail.Teeth && sector%2==0)s=Dark;
                        if(a.detail!=Detail.Port || sector<2 || sector>=6)
                            Quad(p,q,b.Point(i+1),b.Point(i),s,u,v,!a.hex && !b.hex);
                        u+=(q-p).magnitude;
                    }
                    v+=(a.Point(0)-b.Point(0)).magnitude;
                }
            }

            Mesh Finish(string name)
            {
                var mesh=new Mesh { name="Drive E / "+name };
                try
                {
                    mesh.SetVertices(vertices);mesh.SetNormals(normals);
                    mesh.SetColors(colours);mesh.SetUVs(0,tex);mesh.SetUVs(1,finish);
                    mesh.SetTriangles(indices,0,true);
                    mesh.UploadMeshData(true);
                }
                catch
                {
                    Object.Destroy(mesh);
                    throw;
                }
                vertices.Clear();normals.Clear();tex.Clear();finish.Clear();
                colours.Clear();indices.Clear();
                return mesh;
            }

            public Mesh Hub()
            {
                // Back shoulder bears on tool01's annulus at X=138.
                // The 24 original grip ribs top out below R15.3.
                Shell(new Ring(134,20.35f,Satin),new Ring(134.6f,21.05f,Dark),
                      new Ring(136.5f,21.05f,Teal),new Ring(137.5f,21.05f,Steel),
                      new Ring(138,20.55f,Dark),new Ring(138,16.7f,Steel),
                      new Ring(157.6f,16.7f,Seal),new Ring(158.55f,16.7f,Satin),
                      new Ring(159,16.25f,Dark),new Ring(159,15.65f,Bore),
                      new Ring(139.15f,15.65f,Seal),new Ring(138.55f,14.82f,Seal),
                      new Ring(138,14.82f,Seal),new Ring(138,15.92f,Bore),
                      new Ring(136.5f,18.91f,Bore),new Ring(135.6f,19.52f,Bore),
                      new Ring(134,19.52f,Steel));
                return Finish("J6 thrust flange");
            }

            public Mesh Ram()
            {
                Shell(new Ring(138.45f,17.9f,Steel),new Ring(138.85f,18.3f,Dark),
                      new Ring(139.9f,18.3f,Copper),new Ring(141.35f,18.3f,Satin),
                      new Ring(154,18.3f,Teal),new Ring(155.7f,18.3f,Steel),
                      new Ring(158.8f,18.3f,Seal),new Ring(159.45f,18.3f,Satin),
                      new Ring(159.95f,17.8f,Steel),new Ring(159.95f,17.04f,Bore),
                      new Ring(139.85f,17.04f,Seal),new Ring(139.65f,16.85f,Seal),
                      new Ring(138.95f,16.85f,Seal),new Ring(138.75f,17.04f,Bore),
                      new Ring(138.45f,17.04f,Dark));
                return Finish("Sliding quill");
            }

            public Mesh Driver()
            {
                // Six through-windows in the round section leave the nose
                // unbroken. The hex broach starts 8 mm behind the mouth.
                const float a=144,b=150,outer=22.4f,inner=18.72f;
                Shell(new Ring(139,21.25f,Satin),new Ring(139.6f,21.85f,Dark),
                      new Ring(140.6f,21.85f,Teal),new Ring(142.5f,21.85f,Steel),
                      new Ring(143.05f,outer,Dark),new Ring(a,outer,Dark,false,Detail.Port),
                      new Ring(b,outer,Steel),new Ring(150.6f,outer,Dark,false,Detail.Teeth),
                      new Ring(151.9f,outer,Satin),new Ring(152.7f,23.2f,Dark,false,Detail.Witness),
                      new Ring(158.5f,23.2f,Steel),new Ring(159.1f,23.2f,Copper),
                      new Ring(160.5f,23.2f,Satin),new Ring(MouthMM,22.7f,Steel),
                      new Ring(MouthMM,SocketFlat+.46f,Satin,true),
                      new Ring(160.54f,SocketFlat,Steel,true),new Ring(153,SocketFlat,Bore,true),
                      new Ring(152,inner,Bore),new Ring(b,inner,Bore,false,Detail.Port),
                      new Ring(a,inner,Bore),new Ring(140.35f,inner,Seal),
                      new Ring(140.1f,18.48f,Seal),new Ring(139.45f,18.48f,Seal),
                      new Ring(139.2f,inner,Bore),new Ring(139,inner,Dark));
                for(int i=0;i<N;i+=8)
                {
                    int lo=i+2,hi=i+6;
                    for(int k=lo;k<hi;k++)
                    {
                        Quad(At(k,outer,a),At(k+1,outer,a),At(k+1,inner,a),At(k,inner,a),Steel);
                        Quad(At(k,inner,b),At(k+1,inner,b),At(k+1,outer,b),At(k,outer,b),Dark);
                    }
                    Quad(At(lo,inner,a),At(lo,inner,b),At(lo,outer,b),At(lo,outer,a),Dark);
                    Quad(At(hi,outer,a),At(hi,outer,b),At(hi,inner,b),At(hi,inner,a),Steel);
                }
                return Finish("Windowed six-point socket");
            }

            public Mesh Keeper()
            {
                // The rear lip sits against the 24 x 54 plate at H+6.
                // A counterbore behind the tapped section traps the tail.
                Shell(new Ring(-2,19.6f,Satin),new Ring(-1.45f,20.15f,Dark,false,Detail.Witness),
                      new Ring(.45f,20.15f,Teal),new Ring(1.35f,20.15f,Dark),
                      new Ring(4.3f,20.15f,Steel),new Ring(5.35f,19.1f,Seal),
                      new Ring(5.55f,18.65f,Seal),new Ring(6,18.65f,Seal),
                      new Ring(6,11.9f,Bore),new Ring(5.55f,11.9f,Bore),
                      new Ring(5.55f,17.6f,Bore),new Ring(2,17.6f,Steel),
                      new Ring(2,Female,Bore),new Ring(-1.66f,Female,Steel),
                      new Ring(-2,16.89f,Steel));
                Thread(true);
                return Finish("Captive threaded seat");
            }

            public Mesh Screw()
            {
                Shell(new Ring(-8.7f,Head-.62f,Satin,true),new Ring(-8.08f,Head,Copper,true),
                      new Ring(-2.48f,Head,Steel,true),new Ring(-2,Head-.48f,Dark,true),
                      new Ring(-2,Male,Steel),new Ring(4.3f,Male,Satin),
                      new Ring(4.3f,17.12f,Steel),new Ring(5.1f,17.12f,Dark),
                      new Ring(5.1f,14.42f,Bore),new Ring(-7.65f,14.42f,Steel),
                      new Ring(-8.7f,15.58f,Dark,false,Detail.Witness));
                Thread(false);
                return Finish("Hollow captive bolt");
            }

            // A positive roll as seen from outside loosens the bolt. Its
            // axial displacement cancels the azimuth change of the helix.
            // Offset the female ridge by half a pitch, preserving flank play.
            void Thread(bool female)
            {
                int first=female ? 19 : 0;
                int last=female ? 69 : 2*N;
                float root=female ? Female : Male,crest=female ? 15.84f : 16.24f;
                float z0=female ? 3.55f-LeadMM*.5f : 3.55f;
                float side=female ? -1f : 1f;
                for(int i=first;i<last;i++)
                {
                    float z=z0-LeadMM*i/N,w=z0-LeadMM*(i+1)/N;
                    Vector3 a=At(i,root,z-.54f*side),b=At(i+1,root,w-.54f*side);
                    Vector3 c=At(i,crest,z-.17f*side),d=At(i+1,crest,w-.17f*side);
                    Vector3 e=At(i,crest,z+.17f*side),f=At(i+1,crest,w+.17f*side);
                    Vector3 g=At(i,root,z+.54f*side),h=At(i+1,root,w+.54f*side);
                    float u=(i-first)*Step*root;
                    Quad(a,b,d,c,Steel,u);
                    Quad(c,d,f,e,Copper,u,.9f);
                    Quad(e,f,h,g,Satin,u,1.24f);
                    if(i==first)Quad(a,c,e,g,Dark);
                    if(i+1==last)Quad(b,h,f,d,Dark);
                }
            }
        }
    }
}
