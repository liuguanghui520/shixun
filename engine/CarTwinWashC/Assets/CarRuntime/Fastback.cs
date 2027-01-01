using UnityEngine;
using static UnityEngine.Mathf;
using static CarTwin.Runtime.Geometry;

namespace CarTwin.Runtime
{
    // Metres, Y up, +Z forward. The two front door surfaces are cut out of the shell.
    internal sealed class Fastback : IVehicleView
    {
        const float Front = 2.335f, Rear = -2.32f, Axle = 1.455f, Hub = .361f;
        const float Hinge = .92f, Post = -.51f, FrontGlass = .97f, BackGlass = -1.82f;
        readonly Material paint, glass, filter, black, trim, chrome, tyre, brake, lamp, tail, seat;
        readonly Material leather, stitch, instruments, sideTint, sideGlass, roofTint, roofGlass;
        readonly Transform[] doors = new Transform[2], wheels = new Transform[4];
        readonly Transform[] knuckles = new Transform[2];
        readonly Transform steering, speedNeedle;
        readonly Light[] beams = new Light[2];
        readonly float[] angle = new float[2];
        float roll;

        public Fastback(Transform root)
        {
            paint = VehicleFinish.Paint();
            glass = VehicleFinish.Glass("Glass_Laminated",out filter);
            sideGlass = VehicleFinish.Glass("Glass_Side",out sideTint);
            roofGlass = VehicleFinish.Glass("Glass_Panorama",out roofTint);
            black = VehicleFinish.Shared("Trim_Graphite");
            trim = VehicleFinish.Shared("Trim_Obsidian");
            chrome = VehicleFinish.Shared("Metal_SatinAlloy");
            tyre = VehicleFinish.Shared("Rubber_Tyre");
            brake = VehicleFinish.Shared("Brake_Caliper");
            lamp = VehicleFinish.Instance("Light_Head_Off");
            tail = VehicleFinish.Instance("Light_Tail_Off");
            seat = VehicleFinish.Shared("Leather_Seat");
            leather = VehicleFinish.Shared("Leather_Saddle");
            stitch = VehicleFinish.Shared("Leather_Piping");
            instruments = VehicleFinish.Instance("Display_Off");

            var shell = new Geometry();
            var windows = new Geometry();
            Deck(shell,Rear,BackGlass);
            Deck(shell,FrontGlass,Front);
            Canopy(shell,windows);
            Cabin(shell,root,out steering,out speedNeedle);
            Fascia(shell,1);
            Fascia(shell,-1);
            for (int s = -1; s<=1; s+=2)
            {
                Flank(shell,s,Rear,Post,99);
                Flank(shell,s,Hinge,Front,79);
                SideGlass(shell,windows,s,false);
                var door = new Geometry();
                var doorWindow = new Geometry();
                Flank(door,s,Post+.006f,Hinge-.005f,29);
                SideGlass(door,doorWindow,s,true);
                DoorDetails(door,s);
                int i = s<0 ? 0:1;
                var hinge = new Vector3(s*.89f,.58f,Hinge);
                doors[i] = door.Bake(s<0 ? "Left front door" : "Right front door",root,hinge);
                doorWindow.Bake("Drop glass",doors[i],hinge).localPosition=Vector3.zero;
                ForeAndAft(shell,root,s,i);
                for (int j=0; j<2; j++)
                {
                    float z = j == 0 ? Axle:-Axle;
                    WheelArch(shell,s,z);
                    var center = new Vector3(.836f*s, Hub,z);
                    var rim = new Geometry();
                    Wheel(rim,s);
                    var axle = Node(j==0 ? "Steering knuckle" : "Rear hub",root,center);
                    wheels[2*i+j] = rim.Bake("Wheel " + (2*i+j),axle);
                    // The caliper turns with the knuckle, never with the spinning rim.
                    var caliper = j==0 ? new Geometry() : shell;
                    caliper.Box(brake,(j==0 ? Vector3.zero : center)+new Vector3(.078f*s,0,-.143f),
                                new Vector3(.039f,.18f,.075f),Quaternion.Euler(-12,0,0));
                    if (j==0)
                    {
                        knuckles[i]=axle;
                        caliper.Bake("Front caliper",axle);
                    }
                }
            }
            shell.Bake("Monocoque",root);
            windows.Bake("Fixed glazing",root);
        }

        static float Sq(float a) => a*a;
        static float Bell(float z, float position, float sigma) => Exp(-Sq((z-position)/sigma));
        static float Width(float z) => .923f + .064f*Bell(z,-Axle,.64f)+.052f*Bell(z,Axle,.60f)
                - .106f*Sq(Max(0,Abs(z)-1.75f)/.6f);
        static float Belt(float z) => .856f - .022f*z + .054f*Bell(z,-1.65f,.89f)
                + .064f*Bell(z,Axle,.52f) - .108f*Sq(Max(0,z-1.74f)/.62f)
                - .05f*Sq(Max(0,-z-1.95f)/.42f);
        static float Bend(float z) => .233f*Sq(Max(0,z-1.87f)/.465f)
                          - .168f*Sq(Max(0,-z-1.89f)/.43f);

        static Vector3 Side(int s, float z, float h)
        {
            float y = Lerp(.185f,Belt(z),h);
            float w = Width(z) - .046f*Sq(1-h) + .022f*Sin(h*PI)
                    - .023f*Sq(Max(0,h-.84f)/.16f) - .023f*Bell(h,.32f,.22f);
            return new Vector3(s*w,y,z-Bend(z));
        }
        static Vector3 Top(int s, float z) => Side(s,z,1);

        static Vector3 Bonnet(float z,float x)
        {
            var edge = Top(1,z);
            float t=Abs(x), crown=(1-x*x);
            float scoop = .033f * (Bell(t,.815f,.101f) - Bell(1,.815f,.101f));
            float nose = SmoothStep(0,1,InverseLerp(1,2.32f,Abs(z)));
            return new Vector3(x*edge.x,edge.y + .071f*crown + scoop*nose,
                               z - Bend(z)*Sq(x*x));
        }

        void Deck(Geometry g,float a,float b)
        {
            g.Grid(paint,46,32,(x,t)=>Bonnet(Lerp(a,b,t),2*x-1),Vector3.up);
            for(int s=-1;s<=1;s+=2)
            {
                int side=s;
                g.Tube(trim,.0045f,28,t=>Bonnet(Lerp(a,b,t),side*Lerp(.78f,.69f,t)) + Vector3.up*.002f);
            }
        }

        static float ArchHeight(float z)
        {
            float d=Abs(Abs(z)-Axle);
            if (d>=.421f) return .185f;
            if (d>.398f) return Lerp(Hub,.185f,(d-.398f)/.023f);
            return Hub+Sqrt(.398f*.398f-d*d);
        }
        static Vector3 Skin(int s,float z,float t)
        {
            float bottom = InverseLerp(.185f,Belt(z),ArchHeight(z));
            return Side(s,z,Lerp(bottom,1,t));
        }

        void Flank(Geometry g,int s,float a,float b,int steps)
        {
            var outwards=Vector3.right*s;
            g.Grid(paint,steps,15,(u,v)=>Skin(s,Lerp(a,b,u),v),outwards);
            g.Grid(black,steps,1,(u,v)=>Skin(s,Lerp(a,b,u),0)-outwards*(v*.19f),Vector3.down);
            g.Tube(paint,.009f,steps,u=>Side(s,Lerp(a,b,u),.86f)+outwards*.002f);
        }

        void WheelArch(Geometry g,int s,float z)
        {
            Vector3 Lip(float t)
            {
                float a = Lerp(-.045f,PI+.045f,t);
                float zz = z+.4f*Cos(a);
                return Side(s,zz,InverseLerp(.185f,Belt(zz),Hub+.4f*Sin(a)));
            }
            var outwards = s*Vector3.right;
            g.Tube(black,.019f,47,Lip);
            g.Tube(paint,.012f,47,t=>Lip(t)+outwards*.014f+Vector3.up*.009f);
            g.Grid(black,48,1,(u,v)=>Lip(u)-outwards*(.28f*v),Vector3.down);
            g.Oval(black,new Vector3((z>0 ? .52f : .70f)*s,.414f,z),new Vector3(.022f,.34f,.405f));
        }

        static Vector3 Roof(float x,float t)
        {
            float z = Lerp(-.953f,.028f,t);
            float y = 1.338f+.029f*Sin(PI*t)+.011f*t;
            return new Vector3(x*(.669f+.023f*Sin(PI*t)),y+.058f*(1-x*x),z);
        }
        static Vector3 Screen(bool front,float x,float t)
        {
            var a=Bonnet(front?FrontGlass:BackGlass,x);
            var b=Roof(x,front?1:0);
            return Vector3.Lerp(a,b,t) + Vector3.up * (.056f*Sin(PI*t))
                + Vector3.forward*((front?1:-1)*.082f*(1-x*x)*Sin(PI*t));
        }
        static void Glaze(Geometry panes,Material glass,Material filter,int cols,int rows,System.Func<float,float,Vector3> shape,Vector3 outward)
        {
            if (filter) panes.Grid(filter,cols,rows,shape,outward);
            panes.Grid(glass,cols,rows,shape,outward);
        }

        void Canopy(Geometry g,Geometry panes)
        {
            for(int i=0;i<2;i++)
            {
                bool front=i==1;
                Glaze(panes,glass,filter,36,16,(u,v)=>Screen(front,u*2-1,v),Vector3.up);
                g.Tube(trim,.014f,32,t=>Screen(front,t*2-1,0));
                g.Tube(paint,.018f,32,t=>Screen(front,t*2-1,1));
                for(int s=-1;s<=1;s+=2)
                {
                    int side=s;
                    g.Tube(paint,front?.034f:.048f,22,t=>Screen(front,side,t));
                    g.Tube(trim,.016f,22,t=>Screen(front,side*.943f,t));
                }
            }
            // Cut a real opening into the roof. The narrow return flanges, gaskets
            // and headliner are opaque but nothing sits directly behind the pane.
            const float rail=.84f, lip=.07f;
            Glaze(panes,roofGlass,roofTint,24,18,(u,v)=>Roof(Lerp(-rail,rail,u),Lerp(lip,1-lip,v)),Vector3.up);
            for(int s=-1;s<=1;s+=2)
            {
                int side=s;
                float edge=side<0 ? 0 : 1;
                float inner=side<0 ? lip : 1-lip;
                Vector3 Rail(float u,float v) => Roof(side*Lerp(rail,1,u),v);
                Vector3 Header(float u,float v) => Roof(Lerp(-rail,rail,u),Lerp(edge,inner,v));
                g.Grid(paint,4,22,Rail,Vector3.up);
                g.Grid(paint,24,3,Header,Vector3.up);
                g.Grid(black,4,22,(u,v)=>Rail(u,v)-Vector3.up*.023f,Vector3.down);
                g.Grid(black,24,3,(u,v)=>Header(u,v)-Vector3.up*.023f,Vector3.down);
                g.Tube(trim,.014f,20,t=>Rail(0,Lerp(lip,1-lip,t)));
                g.Tube(trim,.014f,24,t=>Header(t,1));
                g.Tube(black,.022f,22,t=>Rail(1,t)-Vector3.up*.012f);
            }
            g.Oval(paint,new Vector3(0,1.405f,-.91f),new Vector3(.039f,.067f,.108f));
        }

        static Vector3 Pane(int s,bool door,float u,float v)
        {
            var basePoint = Top(s,Lerp(door?Post:BackGlass,door?FrontGlass:Post,u));
            float roofT = Lerp(door?.445f:0,door?1:.445f,u);
            return Vector3.Lerp(basePoint,Roof(s,roofT),v) + Vector3.up*(.056f*Sin(PI*v));
        }
        void SideGlass(Geometry g,Geometry panes,int s,bool door)
        {
            Vector3 n = Vector3.right*s;
            Glaze(panes,sideGlass,sideTint,22,12,(u,v)=>Pane(s,door,u,v),n);
            g.Tube(trim,.022f,22,t=>Pane(s,door,t,0));
            g.Tube(chrome,.008f,22,t=>Pane(s,door,t,0)+n*.018f);
            g.Tube(paint,.026f,22,t=>Pane(s,door,t,1));
            g.Tube(trim,.016f,12,t=>Pane(s,door,door?1:0,t));
            g.Grid(trim,3,10,(u,v)=>Pane(s,door,door?.06f*u:1-.09f*u,v)+n*.008f,n);
            g.Grid(black,3,10,(u,v)=>Pane(s,door,door?.06f*u:1-.09f*u,v)-n*.012f,-n);
            g.Tube(black,.018f,16,t=>Pane(s,door,door?0:1,t));
        }

        void DoorDetails(Geometry g,int s)
        {
            var n = Vector3.right*s;
            g.Grid(black,22,8,(u,v)=>Side(s,Lerp(Post,Hinge,u),v)-n*.089f,-n);
            foreach(float z in new[]{Post,Hinge})
            {
                g.Grid(trim,2,14,(u,v)=>Side(s,z,v)-n*(.091f*u),z==Post?Vector3.back:Vector3.forward);
                g.Tube(black,.007f,14,t=>Side(s,z,t)+n*.001f);
            }
            g.Grid(black,22,1,(u,v)=>Top(s,Lerp(Post,Hinge,u))-n*.09f*v,Vector3.up);
            Pad(g,leather,new Vector3(s*.837f,.602f,.117f),new Vector3(.031f,.112f,.507f));
            Pad(g,seat,new Vector3(s*.803f,.536f,.135f),new Vector3(.049f,.038f,.403f));
            g.Line(instruments,.004f,new Vector3(s*.818f,.735f,-.31f),new Vector3(s*.818f,.735f,.594f));
            g.Line(chrome,.014f,new Vector3(s*.8f,.696f,.23f),new Vector3(s*.8f,.696f,.395f));
            var handle=Side(s,-.307f,.734f);
            g.Oval(trim,handle+n*.003f,new Vector3(.016f,.029f,.116f));
            g.Oval(chrome,handle+n*.014f,new Vector3(.013f,.014f,.095f));
            g.Line(trim,.033f,Top(s,.672f),new Vector3(1.024f*s,.975f,.663f));
            g.Oval(trim,new Vector3(1.063f*s,.988f,.664f),new Vector3(.126f,.061f,.093f));
            g.Oval(paint,new Vector3(1.063f*s,1.008f,.674f),new Vector3(.125f,.053f,.089f));
            g.Oval(chrome,new Vector3(1.063f*s,.989f,.606f),new Vector3(.094f,.041f,.016f));
            g.Line(lamp,.007f,new Vector3(1.05f*s,.993f,.756f),new Vector3(1.17f*s,.993f,.71f));
        }

        // A rounded, slightly squared section gives thin upholstery panels continuous
        // shoulders. Keep this geometry in the parent batch, with no per-seat renderer.
        static void Pad(Geometry g,Material surface,Vector3 at,Vector3 half,float tilt=0)
        {
            var pose=Quaternion.Euler(tilt,0,0);
            float RoundCorner(float x) => Abs(x)<.00001f ? 0 : Sign(x)*Sqrt(Abs(x));
            g.Grid(surface,20,10,(u,v)=>{
                float a=Tau*u, b=PI*(v-.5f);
                float w=RoundCorner(Cos(b));
                var unit=new Vector3(w*RoundCorner(Cos(a)),RoundCorner(Sin(b)),w*RoundCorner(Sin(a)));
                return at + pose*Vector3.Scale(half,unit);
            },pose*Vector3.left,true);
        }

        void Seat(Geometry g,float x,bool front)
        {
            float z=front ? -.249f : -1.041f;
            float height=front ? .683f : .656f;
            float angle=front ? -13 : -16;
            var frame=Quaternion.Euler(angle,0,0);
            var center=new Vector3(x,height,z);
            Vector3 At(float side,float up,float depth) => center+frame*new Vector3(side,up,depth);

            // A dark shell behind a separate leather insert and two raised bolsters.
            Pad(g,seat,center,new Vector3(.263f,.28f,.079f),angle);
            Pad(g,leather,At(0,.004f,.075f),new Vector3(.19f,.254f,.035f),angle);
            Pad(g,black,new Vector3(x,.344f,z+.244f),new Vector3(.269f,.068f,.285f));
            Pad(g,leather,new Vector3(x,.422f,z+.243f),new Vector3(.224f,.05f,.252f),-4);
            for (int sign=-1;sign<=1;sign+=2)
            {
                float edge=.214f*sign;
                Pad(g,leather,At(edge,.005f,.071f),new Vector3(.054f,.25f,.073f),angle);
                Pad(g,seat,new Vector3(x+edge,.443f,z+.218f),new Vector3(.05f,.058f,.226f),-5);
                g.Line(stitch,.0032f,At(edge,-.19f,.143f),At(edge,.193f,.143f));
                g.Line(chrome,.009f,At(sign*.069f,.25f,0),At(sign*.069f,.354f,0));
            }
            float top=front ? .407f : .359f;
            var pad=At(0,top,0);
            Pad(g,seat,pad,new Vector3(.151f,.104f,.080f),angle);
            Pad(g,leather,At(0,top,.039f),new Vector3(.146f,.101f,.062f),angle);
            g.Line(stitch,.003f,At(-.106f,top+.015f,.101f),At(.106f,top+.015f,.101f));
            if (!front) return;
            for (int rib=0;rib<4;rib++)
            {
                float y=rib*.069f-.12f;
                g.Tube(stitch,.0024f,12,t=>At(.302f*(t-.5f),y+.017f*Sq(t*2-1),.11f));
            }
        }

        void Cabin(Geometry g,Transform root,out Transform wheel,out Transform needle)
        {
            g.Box(black,new Vector3(0,.216f,-.03f),new Vector3(1.659f,.125f,2.04f));
            g.Box(black,new Vector3(0,.216f,-.03f),new Vector3(.984f,.124f,3.95f));
            // Rear parcel shelf and inner quarters close the body below the windows.
            g.Grid(black,32,3,(u,v)=>Vector3.Lerp(Bonnet(BackGlass,2*u-1),
                   new Vector3((2*u-1)*.858f,.82f,-1.081f),v),Vector3.up);
            g.Box(black,new Vector3(0,.515f,-1.139f),new Vector3(1.605f,.61f,.095f));
            Pad(g,trim,new Vector3(0,.355f,.029f),new Vector3(.144f,.115f,.594f));
            Pad(g,leather,new Vector3(0,.486f,-.193f),new Vector3(.125f,.047f,.20f));
            Pad(g,chrome,new Vector3(0,.476f,.172f),new Vector3(.091f,.007f,.124f));
            Pad(g,black,new Vector3(0,.487f,.172f),new Vector3(.082f,.008f,.116f));
            Pad(g,seat,new Vector3(0,.519f,.196f),new Vector3(.043f,.029f,.061f));
            for(int s=-1;s<=1;s+=2)
            {
                Seat(g,.43f*s,true);
                Seat(g,.399f*s,false);
                var n=Vector3.right*s;
                Vector3 Liner(float u) => Top(s,Lerp(BackGlass,Post,u));
                g.Grid(seat,26,2,(u,v)=>Liner(u)-n*(v*.129f),Vector3.up);
                g.Grid(black,26,3,(u,v)=>Vector3.Lerp(Liner(u)-n*.129f,
                       new Vector3(s*.78f,.25f,Liner(u).z),v),-n);
                g.Tube(black,.026f,16,t=>Pane(s,false,.972f,t)-n*.022f);
                g.Line(black,.019f,new Vector3(s*.685f,1.192f,-.537f),
                        new Vector3(s*.73f,.472f,-.427f));
                g.Box(trim,new Vector3(s*.724f,.86f,-.488f),new Vector3(.039f,.068f,.053f));
                g.Box(black,new Vector3(.855f*s,.172f,0),new Vector3(.114f,.089f,2.15f));
                g.Line(chrome,.009f,new Vector3(s*.916f,.198f,-.971f), new Vector3(s*.916f,.198f,.972f));
            }
            // Inside rear-view mirror, mounted below the windscreen header.
            g.Line(black,.013f,new Vector3(0,1.371f,.044f),new Vector3(0,1.25f,.122f));
            Pad(g,trim,new Vector3(0,1.244f,.112f),new Vector3(.126f,.036f,.022f));
            Pad(g,chrome,new Vector3(0,1.244f,.090f),new Vector3(.114f,.028f,.004f));
            needle=Dashboard(g,root);
            wheel=SteeringWheel(g,root);
        }

        Transform Dashboard(Geometry g,Transform root)
        {
            Pad(g,seat,new Vector3(0,.588f,.846f),new Vector3(.812f,.202f,.209f));
            Pad(g,black,new Vector3(0,.776f,.801f),new Vector3(.842f,.063f,.197f));
            g.Grid(black,30,2,(u,v)=>Vector3.Lerp(Bonnet(FrontGlass,2*u-1),
                   new Vector3((2*u-1)*.824f,.829f,.747f),v),Vector3.up);
            g.Line(chrome,.009f,new Vector3(-.78f,.716f,.624f),new Vector3(.78f,.716f,.624f));
            g.Line(instruments,.0045f,new Vector3(-.76f,.704f,.625f),new Vector3(.76f,.704f,.625f));
            // Centre display faces the occupants. Keep the moving gauge on a separate pivot.
            Pad(g,trim,new Vector3(0,.824f,.597f),new Vector3(.164f,.095f,.018f));
            g.Box(black,new Vector3(0,.824f,.577f),new Vector3(.302f,.162f,.006f));
            for (int k=0;k<4;k++)
            {
                float y=.779f+.03f*k;
                g.Line(instruments,.003f,new Vector3(-.122f,y,.572f),
                       new Vector3(-.041f+.019f*k,y,.572f));
            }
            g.Tube(instruments,.004f,20,t=>new Vector3(.072f+.046f*Cos(t*4.7f),
                                                         .834f+.046f*Sin(t*4.7f),.571f));
            Pad(g,trim,new Vector3(-.43f,.826f,.627f),new Vector3(.207f,.098f,.057f));
            var dial=new Vector3(-.43f,.823f,.561f);
            for (int side=-1;side<=1;side+=2)
            {
                var center=dial+Vector3.right*(side*.083f);
                g.Oval(black,center,new Vector3(.073f,.073f,.009f),16);
                g.Tube(instruments,.0035f,26,t=>center+new Vector3(.059f*Cos(3.82f-t*4.5f),
                                                                   .059f*Sin(3.82f-t*4.5f),-.011f));
            }
            var pointer=new Geometry();
            pointer.Line(brake,.0038f,Vector3.zero,new Vector3(0,.057f,0));
            var pivot=pointer.Bake("Speedometer pointer",root);
            pivot.localPosition=dial+new Vector3(-.083f,0,-.017f);
            return pivot;
        }

        Transform SteeringWheel(Geometry g,Transform root)
        {
            var hub=new Vector3(-.43f,.782f,.391f);
            g.Line(black,.037f,hub,hub+new Vector3(0,-.07f,.267f));
            var column=Node("Steering column",root,hub);
            column.localRotation=Quaternion.Euler(16,0,0);
            var wheel=new Geometry();
            // Rounded rim with a flattened lower grip. Its rotation axis is the tilted shaft.
            wheel.Grid(black,56,10,(u,v)=>{
                float a=Tau*u,b=Tau*v,r=.169f+.019f*Cos(b);
                return new Vector3(r*Cos(a),Max(Sin(a),-.864f)*r,.021f*Sin(b));
            },Vector3.right,true);
            for (int s=-1;s<=1;s+=2)
            {
                wheel.Line(seat,.022f,new Vector3(.054f*s,0,0),new Vector3(.163f*s,.014f,0));
                wheel.Line(chrome,.005f,new Vector3(.06f*s,-.015f,-.015f),new Vector3(.138f*s,-.005f,-.015f));
                Pad(wheel,trim,new Vector3(.094f*s,.006f,-.019f),new Vector3(.026f,.016f,.006f));
                wheel.Line(chrome,.008f,new Vector3(.025f*s,-.031f,0),new Vector3(.013f*s,-.147f,0));
            }
            Pad(wheel,black,Vector3.zero,new Vector3(.069f,.054f,.033f));
            wheel.Line(chrome,.004f,new Vector3(-.023f,.006f,-.034f),new Vector3(0,-.009f,-.034f));
            wheel.Line(chrome,.004f,new Vector3(.023f,.006f,-.034f),new Vector3(0,-.009f,-.034f));
            return wheel.Bake("Steering wheel",column);
        }

        // Front/rear fascia coordinates share the same curved boundary as the bonnet.
        static Vector3 End(int sign,float x,float h)
        {
            float z=sign>0?Front:Rear;
            var edge=Side(1,z,h);
            return new Vector3(x*edge.x,edge.y+.071f*(1-x*x)*h,
                z-Bend(z)*Sq(x*x)+sign*.032f*Sin(h*PI)*(1-x*x));
        }

        void Fascia(Geometry g,int s)
        {
            var n=Vector3.forward*s;
            g.Grid(paint,56,16,(u,v)=>End(s,2*u-1,v),n);
            void Section(Material m,float a,float b,float h0,float h1,float taper,float offset)
            {
                g.Grid(m,32,5,(u,v)=>End(s,Lerp(a,b,u)*Lerp(1,taper,v),Lerp(h0,h1,v))+n*offset,n);
            }
            Section(black,-.988f,.988f,.01f,.113f,1,.012f);
            g.Tube(trim,.025f,48,t=>End(s,t*2-1,.021f)+n*.023f);
            if (s>0)
            {
                Section(trim,-.64f,.64f,.115f,.474f,.74f,.009f);
                for(int i=0; i<6;i++)
                {
                    float h=.146f+.053f*i;
                    g.Tube(black,.008f,30,t=>End(s,(t*2-1)*(.59f-h*.31f),h)+n*.017f);
                }
                for (int j=-1;j<=1;j+=2)
                {
                    Section(black,j*.683f,j*.926f,.158f,.535f,.972f,.012f);
                    g.Tube(chrome,.009f,12,t=>End(s,j*Lerp(.706f,.904f,t),.188f+.159f*t)+n*.024f);
                    Vector3 Eye(float t,float h) => End(s,j*Lerp(.345f,.981f,t),.663f+.161f*t+h)+n*.015f;
                    g.Grid(trim,26,4,(u,v)=>Eye(u,Lerp(-.073f,.084f,v)*(.65f+.34f*Sin(PI*u))),n);
                    g.Tube(lamp,.013f,26,t=>Eye(t,.048f)+n*.011f);
                    g.Tube(lamp,.010f,8,t=>Eye(t*.13f,.048f-.09f*t)+n*.011f);
                    for(int i=0;i<4;i++)
                    {
                        float x=.305f+i*.155f;
                        g.Tube(lamp,.016f,6,t=>Eye(x+.077f*t,-.012f)+n*.012f);
                    }
                }
            }
            else
            {
                Section(black,-.88f,.88f,.086f,.232f,.821f,.013f);
                Section(trim,-.96f,.96f,.672f,.813f,1,.014f);
                g.Tube(tail,.012f,54,t=>End(s,(t*2-1)*.943f,.764f)+n*.028f);
                g.Tube(paint,.027f,48,t=>Bonnet(Rear,(t*2-1)*.93f)+new Vector3(0,.018f,-.029f));
                for(int i=-4;i<=4;i++)
                    g.Box(black,new Vector3(i*.119f,.242f,-2.34f),new Vector3(.02f,.094f,.152f));
                for(int j=-1;j<=1;j+=2)
                {
                    g.Tube(tail,.019f,22,t=>End(s,j*(.49f+.44f*t),.709f+.047f*t)+n*.024f);
                    g.Tube(tail,.01f,12,t=>End(s,j*(.702f+.14f*t),.292f)+n*.022f);
                }
            }
            var logo=End(s,0,s>0?.72f:.564f)+n*.018f;
            for(int j=-1;j<=1;j+=2)
                g.Line(chrome,.008f,logo-Vector3.up*.016f,logo+new Vector3(.064f*j,.019f,0));
            var plate=End(s,0,s>0?.33f:.373f)+n*.034f;
            g.Box(black,plate,new Vector3(.416f,.096f,.026f));
            for(int i=-3;i<=3;i++)
                g.Box(chrome,plate+new Vector3(.041f*i,0,s*.014f),new Vector3(.021f,.011f,.004f));
        }

        void ForeAndAft(Geometry g,Transform root,int s,int index)
        {
            var n=Vector3.right*s;
            g.Tube(trim,.021f,22,t=>Side(s,Lerp(Front,1.919f,t),.823f+.063f*t)+n*.005f);
            g.Tube(lamp,.009f,22,t=>Side(s,Lerp(Front,1.919f,t),.864f+.05f*t)+n*.017f);
            g.Tube(tail,.018f,22,t=>Side(s,Lerp(Rear,-1.914f,t),.758f+.063f*t)+n*.006f);
            g.Tube(black,.009f,16,t=>Side(s,Post,t));
            g.Tube(black,.009f,16,t=>Side(s,Hinge,t));
            g.Tube(black,.017f,18,t=>Top(s,Lerp(Post,Hinge,t))-n*.09f);
            var socket=Node("Projector "+s,root,new Vector3(s*.597f,.586f,2.349f));
            socket.localRotation=Quaternion.Euler(13,s*6,0);
            var light=socket.gameObject.AddComponent<Light>();
            light.type=LightType.Spot;
            light.spotAngle=49;
            light.innerSpotAngle=24;
            light.range=6.8f;
            light.color=Studio.Rgb(0xc8eaff);
            light.intensity=8;
            light.shadows=LightShadows.None;
            beams[index]=light;
        }

        void Wheel(Geometry g,int s)
        {
            // Lathe the tyre and machined lip around the real axle.
            void Band(Material m,float x0,float r0,float x1,float r1)
            {
                Vector3 guide = new Vector3((r0-r1)*s,x0-x1,0);
                g.Grid(m,56,1,(u,v)=>{
                    float r=Lerp(r0,r1,v);
                    return new Vector3(s*Lerp(x0,x1,v),r*Cos(Tau*u),r*Sin(Tau*u));
                },guide,true);
            }
            Band(tyre,-.106f,.266f,-.119f,.333f);
            Band(tyre,-.119f,.333f,-.092f,.361f);
            Band(tyre,-.092f,.361f,.082f,.361f);
            Band(tyre,.082f,.361f,.111f,.352f);
            Band(tyre,.111f,.352f,.124f,.331f);
            Band(tyre,.124f,.331f,.124f,.281f);
            Band(tyre,.124f,.281f,.117f,.268f);
            Band(trim,.116f,.269f,.072f,.255f);
            Band(trim,.071f,.256f,.071f,.001f);
            Band(chrome,.117f,.274f,.126f,.266f);
            Band(chrome,.126f,.266f,.124f,.254f);
            Band(chrome,.123f,.253f,.108f,.246f);
            Band(seat,.074f,.211f,.074f,.052f);
            Band(trim,.121f,.067f,.131f,.056f);
            Band(trim,.131f,.056f,.131f,.0001f);
            Band(chrome,.133f,.03f,.133f,.026f);
            for (int i=0;i<5;i++)
            {
                float a=i*Tau/5;
                Vector3 At(float x, float r, float angle) =>
                    new Vector3(s*x,r*Cos(angle),r*Sin(angle));
                for(int j=-1;j<=1;j+=2)
                {
                    Vector3 Spoke(float u,float v) => At(.126f-.022f*Sin(PI*v),
                        Lerp(.046f,.259f,v),a+j*(.112f+.187f*v)+Lerp(-1,1,u)*Lerp(.153f,.046f,v)+.113f*v);
                    g.Grid(chrome,2,8,Spoke,s*Vector3.right);
                    g.Tube(trim,.008f,8,t=>Spoke(j>0?1:0,t)-Vector3.right*s*.006f);
                }
                g.Oval(chrome,At(.132f,.044f,a),Vector3.one*.0075f,8);
            }
        }

        public void Apply(Telemetry state)
        {
            VehicleFinish.Tint(paint,state.vehicleId);
            VehicleFinish.ApplyPreset(instruments,state.engine?"Display_On":"Display_Off");
            VehicleFinish.SetLights(lamp,tail,state);
            foreach(var b in beams) b.enabled=state.headlight;
        }

        // Positive yaw turns forward (+Z) towards the vehicle's right (+X).
        // Local X roll is applied to the child wheel in Animate, independently of yaw.
        public void Steer(float degrees)
        {
            if (float.IsNaN(degrees) || float.IsInfinity(degrees)) return;
            float yaw=Clamp(degrees,-38f,38f);
            var turn=Quaternion.AngleAxis(yaw,Vector3.up);
            knuckles[0].localRotation=knuckles[1].localRotation=turn;
            steering.localRotation=Quaternion.AngleAxis(-yaw*10.5f,Vector3.forward);
        }

        public void Animate(Telemetry state,float delta)
        {
            speedNeedle.localRotation=Quaternion.AngleAxis(Lerp(129,-129,Clamp01(state.speed/180f)),Vector3.forward);
            for(int i=0;i<2;i++)
            {
                bool open=i==0?state.leftDoor:state.rightDoor;
                angle[i]=MoveTowards(angle[i],open?1:0,delta*1.58f);
                doors[i].localRotation=Quaternion.Euler(0,(i==0?1:-1)*SmoothStep(0,64,angle[i]),0);
            }
            if (state.online && state.speed>0)
            {
                roll=Repeat(roll+state.speed/3.6f/Hub*Rad2Deg*delta,360);
                foreach(var wheel in wheels) wheel.localRotation=Quaternion.Euler(roll,0,0);
            }
        }
    }
}
