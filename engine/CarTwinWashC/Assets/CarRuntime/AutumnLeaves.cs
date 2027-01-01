using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime
{
    // Metres, seconds and radians. Each tier extends the same particle pool, so
    // changing quality leaves the existing trajectories and colours untouched.
    internal sealed class AutumnLeaves
    {
        const int Sectors=24, LitterPerCell=330, Count=400;
        const float Range=26f;
        static readonly int[] End={100,184,292,Count}, Trails={20,36,60,84};
        readonly int[] wakeSlot=new int[84];
        readonly float[] opacity=new float[4];
        readonly Mesh[] litter=new Mesh[Sectors];
        readonly Material gold;
        readonly Transform eye;
        readonly Mesh moving;
        readonly Slot[] slots=new Slot[Count];
        readonly Airborne[] air=new Airborne[Count];
        readonly Vertex[] vertices;
        Vector3 previous;
        uint seed=0x7194cb5u;
        int nextWake, drawn;
        float clock, debris;

        enum Species { Maple, Birch, Beech }

        struct Vertex
        {
            public Vector3 p,n;
        }

        struct Slot
        {
            public Blade blade;
            public int start,indexEnd;
            public bool wake;
        }

        struct Airborne
        {
            public Vector3 p,v,drift;
            public Vector2 groundSlope;
            public float soilDelay;
            public float phase,rate,spin,age,size,yaw,landed,flutter,lift;
        }

        float Roll()
        {
            seed^=seed<<13;
            seed^=seed>>17;
            seed^=seed<<5;
            return (seed>>8)*(1f/16777216f);
        }

        static float Ease(float t)
        {
            t=Clamp01(t);
            return t*t*(3-2*t);
        }

        // Blade coordinates are in millimetres. Bake raised vein normals and a
        // warm, pale rib colour into the same opaque, two-sided flora material.
        sealed class Blade
        {
            public readonly Species species;
            public readonly Vertex[] shape;
            public readonly Color32[] colour;
            public readonly int[] face;
            readonly float curl,twist;
            int used,indices;

            public Blade(Species kind,int variant,bool detailed)
            {
                species=kind;
                curl=(variant==0?.11f:variant==1?.23f:.34f)*(detailed?1:.64f);
                twist=variant==0?.052f:variant==1?-.117f:.146f;
                int cols=detailed?5:3;
                int nv=kind==Species.Maple?1+(detailed?2:1)*Rim:Rows*cols+1;
                int nt=kind==Species.Maple?(detailed?3:1)*Rim:(2*Rows-1)*(cols-1);
                shape=new Vertex[nv+6];
                colour=new Color32[shape.Length];
                face=new int[3*(nt+4)];
                if(kind==Species.Maple) Maple(detailed);
                else Oval(cols,kind==Species.Birch);
                Stem(kind==Species.Maple?nv-Rim/2:cols/2,kind==Species.Maple?36:17);
                float low=float.MaxValue;
                for(int i=0;i<shape.Length;i++)
                {
                    low=Min(low,shape[i].p.y);
                    shape[i].n.Normalize();
                }
                for(int i=0;i<shape.Length;i++) shape[i].p.y-=low;
            }

            int Point(float x,float z,float ridge,float tone,bool vein=false)
            {
                float h=Abs(x)*curl+x*z*twist*.027f+z*z*(curl*.0041f)+ridge;
                float skew=x*(1+twist*Sign(x)*.41f)+z*z*.0035f*twist;
                shape[used].p=new Vector3(skew,h,z)*.001f;
                colour[used]=vein ? new Color32(255,255,247,0) :
                    new Color32((byte)(tone*249),(byte)(tone*213),(byte)(tone*146),0);
                return used++;
            }

            void Tri(int a,int b,int c)
            {
                face[indices++]=a; face[indices++]=b; face[indices++]=c;
                Vector3 normal=Vector3.Cross(shape[b].p-shape[a].p,shape[c].p-shape[a].p);
                // Small triangles at the serrations need the same normal
                // weight as the wider panels on either side of the midrib.
                normal*=1f/Max(1e-10f,normal.magnitude);
                shape[a].n+=normal; shape[b].n+=normal; shape[c].n+=normal;
            }

            // Five major veins radiate from the base of the sugar maple.
            const int Rim=32;
            static readonly Vector2[] Edge={
                new Vector2(0,65),new Vector2(8,39),new Vector2(16,45),
                new Vector2(13,24),new Vector2(20,28),new Vector2(15,13),
                new Vector2(34,33),new Vector2(49,40),new Vector2(43,22),
                new Vector2(55,24),new Vector2(46,12),new Vector2(23,-1),
                new Vector2(57,-4),new Vector2(44,-13),new Vector2(48,-20),
                new Vector2(17,-20),new Vector2(0,-24)
            };

            void Maple(bool detailed)
            {
                Point(0,-12,2.7f,1,true);
                for(int ring=detailed?0:1;ring<2;ring++)
                for(int i=0;i<Rim;i++)
                {
                    int j=Min(i,Rim-i);
                    Vector2 t=Edge[j];
                    float r=ring==0?.53f:1;
                    bool rib=j==0 || j==7 || j==12;
                    float fold=rib?2.8f:Sin(i*1.76f)*1.25f;
                    Point(t.x*r*(i<=Rim/2?1:-1),-12+(t.y+12)*r,fold,
                        .79f+.17f*Cos(i*2.06f),rib && ring==0);
                }
                for(int j=0;j<Rim;j++)
                {
                    int a=j+1,b=(j+1)%Rim+1;
                    Tri(0,a,b);
                    if(!detailed) continue;
                    Tri(a,a+Rim,b+Rim);
                    Tri(a,b+Rim,b);
                }
            }

            // A triangular, doubly toothed birch and a longer, wavy-margined
            // beech. The paired rows carry the oblique secondary veins.
            const int Rows=13;
            void Oval(int cols,bool birch)
            {
                for(int row=0;row<Rows;row++)
                {
                    float u=row/(float)Rows;
                    bool raised=(row&1)==1;
                    float width=birch?26*Pow(Sin(PI*(.045f+.955f*u)),.72f)*(1.34f-.86f*u)
                                     :31*Pow(Sin(PI*(.035f+.965f*u)),.77f);
                    float z=(birch?-28:-38)+(birch?68:85)*u;
                    for(int j=0;j<cols;j++)
                    {
                        float x=2f*j/(cols-1)-1;
                        float side=Abs(x);
                        float tooth=side==1?(raised?1:-1)*(birch?1.85f:.68f):0;
                        float lift=side*width*(birch?.29f:.38f);
                        bool rib=x==0;
                        Point(x*(width+tooth),z+lift+(x*Sin(row*2.1f)*.61f),
                            rib?1.64f:raised?1.12f:-.38f,rib?.98f:raised?.96f:.72f,rib && raised);
                        if(row==0 || j==0) continue;
                        int d=used-1;
                        Tri(d-cols-1,d-1,d);
                        Tri(d-cols-1,d,d-cols);
                    }
                }
                int tip=Point(0,birch?40:47,2.4f,.86f);
                for(int i=tip-cols;i<tip-1;i++) Tri(i,tip,i+1);
            }

            void Stem(int baseVertex,float length)
            {
                Vector3 root=shape[baseVertex].p;
                for(int i=0;i<3;i++)
                {
                    float x=(i*i)*twist*6, width=1.06f-.21f*i;
                    float z=root.z*1000-i*length*.5f;
                    int a=Point(x-width,z,.75f,.51f);
                    Point(x+width,z,.75f,.51f);
                    if(i==0)
                    {
                        shape[a].p=root-Vector3.right*(width*.001f);
                        shape[a+1].p=root+Vector3.right*(width*.001f);
                        continue;
                    }
                    Tri(a-2,a-1,a+1); Tri(a-2,a+1,a);
                }
            }
        }

        // One immutable colour stream and one interleaved position/normal
        // stream. Only the visible prefix of the latter crosses to the GPU.
        const MeshUpdateFlags Fast=MeshUpdateFlags.DontRecalculateBounds|MeshUpdateFlags.DontValidateIndices;

        sealed class Batch
        {
            public readonly Vertex[] data;
            readonly Color32[] colours;
            readonly ushort[] indices;
            public int used,faces;

            public Batch(int size)
            {
                data=new Vertex[size];
                colours=new Color32[size];
                indices=new ushort[size*6];
            }

            public int Append(Blade blade,float tone,float light)
            {
                int start=used;
                float green=blade.species==Species.Birch?.55f+.34f*tone:
                            blade.species==Species.Beech?.125f+.225f*tone:.29f+.45f*tone;
                float blue=blade.species==Species.Beech?.041f:.018f+.04f*tone;
                for(int i=0;i<blade.colour.Length;i++)
                {
                    Color32 c=blade.colour[i];
                    bool stem=i>=blade.colour.Length-6;
                    colours[used++]=new Color32((byte)(c.r*light),(byte)(c.g*(stem?.32f:green)*light),
                        (byte)(c.b*(stem?.1f:blue)*light),0);
                }
                for(int i=0;i<blade.face.Length;i++) indices[faces++]=(ushort)(start+blade.face[i]);
                return start;
            }

            public Mesh Bake(Transform parent,Material gold,string name,bool dynamic)
            {
                var mesh=new Mesh { name=name };
                if(dynamic) mesh.MarkDynamic();
                mesh.SetVertexBufferParams(used,
                    new VertexAttributeDescriptor(VertexAttribute.Position,VertexAttributeFormat.Float32,3),
                    new VertexAttributeDescriptor(VertexAttribute.Normal,VertexAttributeFormat.Float32,3),
                    new VertexAttributeDescriptor(VertexAttribute.Color,VertexAttributeFormat.UNorm8,4,1));
                mesh.SetVertexBufferData(data,0,0,used,0,Fast);
                mesh.SetVertexBufferData(colours,0,0,used,1,Fast);
                mesh.SetIndexBufferParams(faces,IndexFormat.UInt16);
                mesh.SetIndexBufferData(indices,0,0,faces,Fast);
                mesh.subMeshCount=1;
                mesh.SetSubMesh(0,new SubMeshDescriptor(0,faces) { vertexCount=used });
                if(!dynamic)
                {
                    mesh.RecalculateBounds();
                    mesh.UploadMeshData(true);
                }
                Transform child=Geometry.Node(name,parent,Vector3.zero);
                child.gameObject.AddComponent<MeshFilter>().sharedMesh=mesh;
                var renderer=child.gameObject.AddComponent<MeshRenderer>();
                renderer.sharedMaterial=gold;
                renderer.shadowCastingMode=dynamic?ShadowCastingMode.On:ShadowCastingMode.Off;
                renderer.receiveShadows=true;
                renderer.lightProbeUsage=LightProbeUsage.Off;
                renderer.reflectionProbeUsage=ReflectionProbeUsage.Off;
                used=faces=0;
                return mesh;
            }
        }

        public AutumnLeaves(Transform parent)
        {
            var camera=Camera.main;
            eye=camera?camera.transform:null;
            gold=new Material(Resources.Load<Material>("AutumnFlora")) { name="Autumn | detached leaves" };
            gold.SetTexture("_MainTex",Texture2D.whiteTexture);
            gold.SetColor("_Tint",Color.white);
            gold.SetFloat("_Kind",3);
            var shapes=new Blade[18];
            int largest=0;
            for(int i=0;i<shapes.Length;i++)
            {
                shapes[i]=new Blade((Species)(i/3%3),i%3,i>=9);
                largest=Max(largest,shapes[i].shape.Length);
            }
            var batch=new Batch(Count*largest);
            for(int s=0;s<Sectors;s++)
            {
                Windrow(batch,shapes,s);
                litter[s]=batch.Bake(parent,gold,"Windrow "+s,false);
            }
            int slot=0, trail=0;
            for(int k=0;k<End.Length;k++)
            {
                int firstWake=End[k]-Trails[k]+trail;
                while(slot<End[k])
                {
                    bool wake=slot>=firstWake;
                    if(wake) wakeSlot[trail++]=slot;
                    Blade blade=shapes[9+SpeciesOffset(Roll())+(int)(3*Roll())];
                    int start=batch.Append(blade,Roll(),.75f+.24f*Roll());
                    slots[slot++]=new Slot { blade=blade,start=start,indexEnd=batch.faces,wake=wake };
                }
            }
            vertices=batch.data;
            System.Array.Clear(vertices,0,vertices.Length);
            moving=batch.Bake(parent,gold,"Tumbling autumn leaves",true);
        }

        static int SpeciesOffset(float sample) => sample<.56f?0:sample<.82f?3:6;

        static Vector3 Lane(float metres,float offset)
        {
            float s=Repeat(metres,TestField.Lap);
            float side=1;
            if(s>=TestField.Lap*.5f) { side=-1; s-=TestField.Lap*.5f; }
            float theta=Max(0,s-2*TestField.Half)/TestField.Radius;
            float r=TestField.Radius+offset;
            return new Vector3(-side*r*Cos(theta),0,side*(Min(s-TestField.Half,TestField.Half)+r*Sin(theta)));
        }

        // The shoulder is triangulated on the 0.8 m grid in AutumnLand.
        // Match its diagonal so the leaves sit on the rendered surface.
        static float Soil(Vector3 p,out Vector2 slope)
        {
            slope=Vector2.zero;
            float end=Max(0,Abs(p.z)-TestField.Half);
            if(Abs(Sqrt(p.x*p.x+end*end)-TestField.Radius)<3.02f) return 0;
            if(Abs(p.x)>52 || Abs(p.z)>112) return AutumnLand.Height(p.x,p.z);
            float x=Floor(p.x*1.25f)*.8f,z=Floor(p.z*1.25f)*.8f;
            float a=AutumnLand.Height(x+.8f,z),b=AutumnLand.Height(x,z+.8f);
            if(p.x-x+p.z-z<.8f)
            {
                float h=AutumnLand.Height(x,z);
                slope=new Vector2(a-h,b-h)*1.25f;
                return h+slope.x*(p.x-x)+slope.y*(p.z-z);
            }
            else
            {
                float h=AutumnLand.Height(x+.8f,z+.8f);
                slope=new Vector2(h-b,h-a)*1.25f;
                return h+slope.x*(p.x-x-.8f)+slope.y*(p.z-z-.8f);
            }
        }

        void Windrow(Batch batch,Blade[] shapes,int sector)
        {
            int i=0;
            while(i<LitterPerCell)
            {
                float start=(sector+Roll())*TestField.Lap/Sectors;
                float side=Roll()<.5f?-1:1;
                float spread=Roll(),band=Roll();
                // Small scattered groups between wheel tracks, longer drifts
                // on the windward verge. Patches are shared across cell seams.
                float edge=band<.16f?.48f*Roll():band<.36f?1.48f+1.91f*Roll():
                           3.98f+.31f*Sin(start*.29f+side)+.58f*Roll();
                int clump=band<.16f?1+(int)(Roll()*3):band<.36f?3+(int)(7*Roll()):9+(int)(19*Roll());
                int family=SpeciesOffset(Roll());
                float heading=Roll()*Geometry.Tau;
                for(int j=0;j<clump && i<LitterPerCell;j++,i++)
                {
                    float along=start+(Roll()+Roll()-1)*(.53f+spread*2.34f);
                    float offset=side*(edge+(Roll()+Roll()-1)*(.17f+spread*.53f));
                    var p=Lane(along,offset);
                    float y=Soil(p,out Vector2 slope);
                    p.y=y+.0017f+Roll()*(band<.36f?.0012f:.0047f);
                    int group=Roll()<.71f?family:SpeciesOffset(Roll());
                    Blade b=shapes[group+(int)(Roll()*3)];
                    int v=batch.Append(b,Roll(),.42f+.37f*Roll());
                    float yaw=heading+(Roll()+Roll()-1)*3.4f;
                    Place(batch.data,v,b,p,yaw,0,0,.72f+.46f*Roll(),slope);
                }
            }
        }

        static void Place(Vertex[] dst,int start,Blade blade,Vector3 p,float yaw,float pitch,float roll,
                          float scale,Vector2 slope)
        {
            // Build the moving frame once per blade. The ground gradient
            // rotates the folded blade as it loses its pitch on contact.
            float cy=Cos(yaw), sy=Sin(yaw), cx=Cos(pitch), sx=Sin(pitch), cz=Cos(roll), sz=Sin(roll);
            var u=new Vector3(cy*cz+sy*sx*sz,cx*sz,-sy*cz+cy*sx*sz);
            var v=new Vector3(-cy*sz+sy*sx*cz,cx*cz,sy*sz+cy*sx*cz);
            var w=new Vector3(sy*cx,-sx,cy*cx);
            if(slope.x!=0 || slope.y!=0)
            {
                Vector3 up=new Vector3(-slope.x,1,-slope.y).normalized;
                Vector3 right=new Vector3(1,slope.x,0).normalized;
                Vector3 front=Vector3.Cross(right,up);
                u=right*u.x+up*u.y+front*u.z;
                v=right*v.x+up*v.y+front*v.z;
                w=right*w.x+up*w.y+front*w.z;
            }
            var shape=blade.shape;
            for(int i=0;i<shape.Length;i++)
            {
                ref Vertex src=ref shape[i];
                ref Vertex d=ref dst[start+i];
                var t=src.p;
                var n=src.n;
                d.p.x=p.x+scale*(u.x*t.x+v.x*t.y+w.x*t.z);
                d.p.y=p.y+scale*(u.y*t.x+v.y*t.y+w.y*t.z);
                d.p.z=p.z+scale*(u.z*t.x+v.z*t.y+w.z*t.z);
                d.n.x=u.x*n.x+v.x*n.y+w.x*n.z;
                d.n.y=u.y*n.x+v.y*n.y+w.y*n.z;
                d.n.z=u.z*n.x+v.z*n.y+w.z*n.z;
            }
        }

        Airborne Launch(Vector3 p,Vector3 velocity,Vector3 drift,float lift)
        {
            return new Airborne {
                p=p,v=velocity,drift=drift,lift=lift,rate=3.4f+Roll()*4.1f,phase=Roll()*Geometry.Tau,
                size=.76f+Roll()*.48f,spin=(Roll()<.5f?-1:1)*(.7f+Roll()*2.8f),yaw=Roll()*Geometry.Tau,
                flutter=.49f+1.57f*Roll()
            };
        }

        Airborne Shed(Vector3 position,Vector3 forward,Vector3 right,bool entering,bool reset)
        {
            // Recycle outliers on the leading arc. Replacements for settled
            // leaves enter under the canopy, never at eye height nearby.
            float angle=(Roll()-.5f)*(entering?2.54f:Geometry.Tau);
            float r=entering?24.8f:3.4f+18*Sqrt(Roll());
            var p=position+(right*Sin(angle)+forward*Cos(angle))*r;
            float height=(entering || reset) ? .33f+7.8f*Roll() : 7.1f+3.4f*Roll();
            p.y=height+Max(0,AutumnLand.Height(p.x,p.z));
            float phi=Roll()*Geometry.Tau;
            var a=Launch(p,new Vector3(.56f,-.79f,.28f),new Vector3(Cos(phi),0,Sin(phi)),0);
            a.soilDelay=Min(.84f,(height-.24f)*.26f);
            if(reset) a.age=.7f;
            return a;
        }

        void Wake(Vector3 position,Vector3 right,Vector3 forward,float speed,float lift,float dt,int capacity)
        {
            // A pressure pulse lifts litter from the tyre paths. Spacing is
            // proportional to travel, with a limit below the pool turnover.
            float rate=Min(31f,2.55f*speed*lift)*(capacity/84f);
            debris+=rate*dt;
            while(debris>=1)
            {
                debris-=1;
                float lag=debris/rate;
                float side=Roll()<.5f?-1:1;
                var outward=right*side;
                var p=position+outward*(.82f+Roll()*.83f)-forward*(2.85f+speed*lag);
                p.y=.037f;
                var v=forward*(Min(speed,41)*(.093f+.18f*Roll()))+
                      outward*(.63f+2.03f*Roll())*lift+Vector3.up*(lift*(2.45f+4.25f*Roll()));
                // After a tier change the old cursor may point at a live
                // particle. Never replace one that is still in view.
                for(int attempt=0;attempt<capacity;attempt++)
                {
                    int slot=wakeSlot[nextWake%capacity];
                    nextWake=(nextWake+1)%capacity;
                    if(air[slot].size!=0) continue;
                    air[slot]=Launch(p,v,outward,lift);
                    air[slot].age=lag-dt;
                    break;
                }
            }
        }

        void Advance(ref Airborne a,Species species,bool wake,Vector3 position,Vector3 right,
                     Vector3 forward,float lift,float dt,float wave,float sway)
        {
            float gust=Sin(clock*1.42f-a.p.x*.47f-a.p.z*.28f);
            float mass=species==Species.Birch?.84f:species==Species.Beech?1.13f:1;
            // A tipped blade falls faster, then glides as it flattens.
            float sink=(.61f+.45f*Abs(wave))*(.84f+.16f*a.size)*mass;
            var target=new Vector3(.56f+.37f*gust,-sink+.15f*gust,.27f+.18f*gust);
            target+=a.drift*(sway*(.38f+.18f*a.flutter));
            if(wake)
            {
                float eddy=Max(0,1-a.age*.66f)*a.lift;
                float q=a.age*5.15f+a.phase*.35f;
                target+=eddy*(a.drift*(1.43f*Cos(q))+Vector3.up*(1.19f*Sin(q)));
            }
            float drag=wake?2.38f:5.9f/mass;
            // Integrated exponential drag, including displacement. A frame
            // after the soundstage may be appreciably longer than its neighbours.
            float response=1-Exp(-drag*dt);
            Vector3 slip=a.v-target;
            a.p+=target*dt+slip*(response/drag);
            a.v-=slip*response;
            if(a.p.y>position.y+2.7f) return;
            Vector3 delta=a.p-position;
            float across=Vector3.Dot(delta,right), along=Vector3.Dot(delta,forward);
            float near=Ease((3.2f-Abs(across))*.57f)*Ease((2.7f-delta.y)*.93f);
            if(near<=0 || along>8.4f || along<-5) return;
            float pressure=lift*near*Ease((8.4f-along)*.21f)*Ease((along+5)*.22f);
            float side=across<0?-1:1;
            a.v+=dt*pressure*(right*(side*18)+Vector3.up*10+forward*6);
            // A swept, low approach has already been pushed by the bow wave.
            // Clamp any remaining intrusion inside the invisible body margin.
            if(Abs(along)<2.55f && Abs(across)<1.23f && delta.y<1.62f)
            {
                a.p+=right*(side*1.23f-across);
                a.v+=right*(side*Max(0,1.22f-side*Vector3.Dot(a.v,right)));
            }
        }

        void Fly(int i,Vector3 position,Vector3 right,Vector3 forward,Vector3 camera,
                 float dt,float lift,float strength,bool reset)
        {
            ref Slot slot=ref slots[i];
            ref Airborne a=ref air[i];
            bool wake=slot.wake;
            if(wake && a.size==0) return;
            Vector3 delta=a.p-position;
            bool far=delta.x*delta.x+delta.z*delta.z>=Range*Range;
            if(wake)
            {
                if(a.age>=2.6f || far || a.landed>1.32f)
                {
                    System.Array.Clear(vertices,slot.start,slot.blade.shape.Length);
                    a=default;
                    return;
                }
            }
            else if(reset || a.size==0 || far || a.landed>1.32f)
                a=Shed(position,forward,right,!reset && far && a.size>0,reset);

            // Only integrate the part of the frame since the tyre passed.
            if(a.age<0) { dt=Max(0,dt+a.age); a.age=0; }
            a.age+=dt;
            float cycle=a.age*a.rate+a.phase;
            float wave=Sin(cycle),sway=Cos(cycle*.73f+a.phase*.31f);
            float tumble=1;
            Vector2 slope=Vector2.zero;
            if(a.landed>0)
            {
                a.landed+=dt;
                tumble=0;
                slope=a.groundSlope;
            }
            else
            {
                Advance(ref a,slot.blade.species,wake,position,right,forward,lift,dt,wave,sway);
                // Probe sparsely high above the road. Retain full-rate
                // contact at low clearance and cache the settled tangent.
                a.soilDelay-=dt;
                if(a.soilDelay<=0)
                {
                    float floor=Soil(a.p,out slope)+.002f;
                    float gap=a.p.y-floor;
                    if(gap<=0)
                    {
                        a.p.y=floor;
                        a.landed=Max(.0001f,dt);
                        a.groundSlope=slope;
                    }
                    else a.soilDelay=Min(wake?.13f:.84f,(gap-.24f)*.26f);
                    tumble=Ease(gap*5.55f);
                    slope*=1-tumble;
                }
            }
            float roll=(wave*a.flutter+.47f*sway)*tumble;
            float pitch=(.92f*sway+.21f*wave)*tumble;
            if(wake) roll+=a.lift*2.72f*Sin(a.age*8+a.phase)*tumble*Max(0,1-a.age*.51f);
            a.yaw+=a.spin*dt*tumble*(1+.32f*wave+a.lift*1.3f);
            float fade=Ease(a.age*(wake?11:2.22f))*Ease((1.32f-a.landed)*1.84f);
            if(wake) fade*=Ease((2.6f-a.age)*2);
            delta=a.p-position;
            float range=Sqrt(delta.x*delta.x+delta.z*delta.z);
            fade*=Ease((Range-range)*.21f);
            if(range<4.5f)
            {
                float outside=Max(Abs(Vector3.Dot(delta,right))-1.24f,Abs(Vector3.Dot(delta,forward))-2.56f);
                fade*=Ease(Max(outside,delta.y-1.64f)*1.15f);
            }
            float eye2=(a.p-camera).sqrMagnitude;
            if(eye2<6.25f) fade*=Ease((Sqrt(eye2)-.83f)*.60f);
            Place(vertices,slot.start,slot.blade,a.p,a.yaw,pitch,roll,a.size*fade*strength,slope);
        }

        public void Tick(Vector3 position,Quaternion rotation,float speedKmh,float dt,int tier)
        {
            tier=Clamp(tier,0,3);
            dt=Clamp(dt,0,.1f);
            clock+=dt;
            Vector3 right=rotation*Vector3.right,forward=rotation*Vector3.forward;
            Vector3 camera=eye?eye.position:position+Vector3.up;
            float speed=Max(0,speedKmh)/3.6f;
            float lift=Ease((speed-1.55f)/12.6f);
            bool reset=drawn==0 || (position-previous).sqrMagnitude>196;
            previous=position;
            if(reset)
            {
                System.Array.Clear(air,0,air.Length);
                System.Array.Clear(vertices,0,vertices.Length);
                debris=0;
                nextWake=0;
            }
            Wake(position,right,forward,speed,lift,dt,Trails[tier]);
            int count=0;
            for(int k=0;k<End.Length;k++)
            {
                float target=k<=tier?1:0;
                opacity[k]=reset?target:MoveTowards(opacity[k],target,dt*2.25f);
                if(opacity[k]<=0) break;
                float strength=Ease(opacity[k]);
                for(;count<End[k];count++) Fly(count,position,right,forward,camera,dt,lift,strength,reset);
            }

            ref Slot last=ref slots[count-1];
            int size=last.start+last.blade.shape.Length;
            if(count<drawn)
            {
                System.Array.Clear(air,count,drawn-count);
                System.Array.Clear(vertices,size,vertices.Length-size);
            }
            var bounds=new Bounds(position+Vector3.up*4,new Vector3(54,32,54));
            moving.SetVertexBufferData(vertices,0,0,size,0,Fast);
            if(count!=drawn)
            {
                // The prefix can stay unchanged for a full lap. Its stored
                // bounds cover the circuit while the mesh tracks the car.
                var sub=new SubMeshDescriptor(0,last.indexEnd) {
                    vertexCount=size,
                    bounds=new Bounds(Vector3.up*4,new Vector3(134,32,258))
                };
                moving.SetSubMesh(0,sub,Fast);
                drawn=count;
            }
            moving.bounds=bounds;
        }

        public void Dispose()
        {
            Object.Destroy(moving);
            Object.Destroy(gold);
            foreach(var batch in litter) Object.Destroy(batch);
        }
    }
}
