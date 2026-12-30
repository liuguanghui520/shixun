using System;
using System.IO;
using UnityEngine;
using static UnityEngine.Mathf;
using Object = UnityEngine.Object;

namespace CarTwin.Runtime
{
    // Coordinates are in the original stowed brush frame, below PV10_Tilt.
    // Keep both children of Coupler_Release: the 39 jets never spin with the pile.
    internal sealed class WashCMechanism : IDisposable
    {
        const string Folder="WashC/Mechanism/Guide";
        const int LinkCount=36, FlexCount=44, Parts=11;
        const float ZeroV=-1.76970747f, ZeroN=.95619404f, Fine=-.019619675f;
        readonly Transform head,root;
        readonly Vector3 initial;
        readonly Quaternion rotation;
        readonly Material coat;
        readonly Transform[] node=new Transform[Parts];
        readonly Mesh[] geometry=new Mesh[Parts];
        readonly Texture2D[] maps=new Texture2D[3];
        readonly FlexSet chain,feed;
        bool closed;
        float oldZ=-99, oldY=-99, oldTurn=-99, oldChain=-99;

        static Transform Child(Transform parent,string name)
        {
            Transform p=new GameObject("WCM_"+name).transform;
            p.SetParent(parent,false);
            p.gameObject.layer=parent.gameObject.layer;
            return p;
        }

        static Texture2D Image(string key,bool linear)
        {
            var asset=Resources.Load<TextAsset>(Folder+key);
            var map=new Texture2D(2,2,TextureFormat.RGBA32,true,linear)
                {name="WashC_"+key,wrapMode=TextureWrapMode.Clamp,anisoLevel=4,filterMode=FilterMode.Trilinear};
            if(!asset || !map.LoadImage(asset.bytes,true) || map.width!=1024 || map.height!=1024)
            {
                Object.Destroy(map);
                throw new InvalidDataException("WashC map "+key);
            }
            return map;
        }

        sealed class Record
        {
            internal readonly string name;
            internal readonly Vector3[] p,n;
            internal readonly Vector2[] uv;
            internal readonly int[] index;
            internal Record(BinaryReader br)
            {
                int len=br.ReadInt32(),vc=br.ReadInt32(),tc=br.ReadInt32();
                if(len<1 || len>24 || vc<3 || vc>65000 || tc<1 || tc>60000)
                    throw new InvalidDataException("WashC vertex table.");
                name=System.Text.Encoding.ASCII.GetString(br.ReadBytes(len));
                p=new Vector3[vc];n=new Vector3[vc];uv=new Vector2[vc];index=new int[3*tc];
                for(int i=0;i<vc;++i)
                {
                    p[i]=new Vector3(br.ReadSingle(),br.ReadSingle(),br.ReadSingle());
                    n[i]=new Vector3(br.ReadSingle(),br.ReadSingle(),br.ReadSingle());
                    uv[i]=new Vector2(br.ReadSingle(),br.ReadSingle());
                }
                for(int j=0;j<index.Length;++j)index[j]=br.ReadInt32();
            }
            internal Mesh Rigid(Transform t,Material m)
            {
                var mesh=new Mesh{name="WCM_"+name,vertices=p,normals=n,uv=uv,triangles=index};
                mesh.RecalculateTangents();mesh.UploadMeshData(true);
                t.gameObject.AddComponent<MeshFilter>().sharedMesh=mesh;
                t.gameObject.AddComponent<MeshRenderer>().sharedMaterial=m;
                return mesh;
            }
        }

        // An entire set of articulated links shares a single renderable.
        // No per-frame Instantiate, GetComponent, Mesh.vertices or allocations.
        sealed class FlexSet
        {
            internal readonly Mesh mesh;
            readonly Vector3[] p,n;
            readonly Vector4[] t,t0;
            readonly Record r;
            internal FlexSet(Transform root,Record data,int count,Material coat)
            {
                r=data;
                Transform link=Child(root,r.name);
                int size=r.p.Length;
                p=new Vector3[count*size];n=new Vector3[p.Length];t=new Vector4[p.Length];
                Vector2[] uv=new Vector2[p.Length];
                int[] tri=new int[count*r.index.Length];
                for(int j=0;j<count;++j)
                {
                    Array.Copy(r.p,0,p,size*j,size);
                    Array.Copy(r.n,0,n,size*j,size);
                    Array.Copy(r.uv,0,uv,size*j,size);
                    for(int i=0;i<r.index.Length;++i)tri[j*r.index.Length+i]=size*j+r.index[i];
                }
                mesh=new Mesh{name="WCM_"+r.name};
                mesh.MarkDynamic();
                mesh.vertices=p;mesh.normals=n;mesh.uv=uv;mesh.triangles=tri;
                mesh.RecalculateTangents();t0=mesh.tangents;
                link.gameObject.AddComponent<MeshFilter>().sharedMesh=mesh;
                link.gameObject.AddComponent<MeshRenderer>().sharedMaterial=coat;
            }
            internal void Set(int index,Vector3 at,Quaternion q,float scale=1)
            {
                int j=index*r.p.Length;
                for(int i=0;i<r.p.Length;++i,++j)
                {
                    Vector3 local=r.p[i];local.z*=scale;
                    p[j]=at+q*local;n[j]=q*r.n[i];
                    Vector3 tangent=q*(Vector3)t0[i];
                    t[j]=new Vector4(tangent.x,tangent.y,tangent.z,t0[i].w);
                }
            }
            internal void Submit()
            {
                mesh.SetVertices(p);mesh.SetNormals(n);mesh.SetTangents(t);
                mesh.RecalculateBounds();
            }
        }

        internal WashCMechanism(Transform roller)
        {
            head=roller.parent;
            if(head.name!="PV10_Coupler_Release" || head.parent.name!="PV10_Tilt")
                throw new InvalidDataException("WashC must be mounted at the original tilt joint.");
            initial=head.localPosition; rotation=head.localRotation;
            root=Child(head.parent,"Rail");
            root.localPosition=initial; root.localRotation=rotation;
            try
            {
                coat=new Material(Resources.Load<Material>(Folder+"Coat")){name="WashC_Powdercoat"};
                maps[0]=Image("Color",false);maps[1]=Image("Normal",true);maps[2]=Image("Surface",true);
                coat.SetColor("_BaseColor",Color.white);
                coat.SetTexture("_BaseMap",maps[0]);coat.SetTexture("_BumpMap",maps[1]);
                coat.SetTexture("_MetallicGlossMap",maps[2]);coat.SetTexture("_OcclusionMap",maps[2]);
                coat.EnableKeyword("_NORMALMAP");coat.EnableKeyword("_METALLICSPECGLOSSMAP");
                coat.EnableKeyword("_OCCLUSIONMAP");coat.SetFloat("_Smoothness",1f);coat.SetFloat("_Metallic",1f);
                var bytes=Resources.Load<TextAsset>(Folder+"Mesh");
                using(var ms=new MemoryStream(bytes.bytes,false))
                using(var br=new BinaryReader(ms))
                {
                    if(br.ReadUInt32()!=0x314d4357u || br.ReadInt32()!=Parts+2)
                        throw new InvalidDataException("WashC guide signature.");
                    for(int i=0;i<Parts;++i)
                    {
                        var group=new Record(br);
                        node[i]=Child(root,group.name);
                        geometry[i]=group.Rigid(node[i],coat);
                    }
                    chain=new FlexSet(root,new Record(br),4*LinkCount,coat);
                    feed=new FlexSet(root,new Record(br),FlexCount,coat);
                    if(ms.Position!=ms.Length)throw new InvalidDataException("Trailing WashC geometry.");
                }
                Frame(0,false,0,0,0,0);
            }
            catch {Dispose();throw;}
        }
        void LayChain(float dz)
        {
            const float pitch=.044f, bend=.052f, arc=PI*bend;
            float step=.25f*dz;
            float straight=(LinkCount*pitch-arc+step)*.5f;
            for(int i=0;i<4;++i)
            {
                float x=-.609f+i*.066f,z=-.49f+i*step;
                for(int j=0;j<LinkCount;++j)
                {
                    float w=(j+.5f)*pitch;
                    float a=Clamp((w-straight)/bend,0,PI);
                    float d=w<straight?w:w>straight+arc?straight-(w-straight-arc):straight+bend*Sin(a);
                    chain.Set(i*LinkCount+j,new Vector3(x,1.110f-bend*Cos(a),z+d),
                        Quaternion.AngleAxis(-a*Rad2Deg,Vector3.right));
                }
            }
            chain.Submit();
        }
        void Feed(float dy,float dz)
        {
            Vector3 last=Vector3.zero;
            for(int i=0;i<=FlexCount;++i)
            {
                float f=i/(float)FlexCount;
                float a=8*PI*f;
                Vector3 p=new Vector3(-.282f+.022f*Cos(a),Lerp(1.142f,.796f+dy,f),dz+.022f*Sin(a));
                if(i>0)
                {
                    Vector3 d=p-last;
                    feed.Set(i-1,(last+p)*.5f,Quaternion.LookRotation(d,Vector3.right),(d.magnitude+.004f)/.054f);
                }
                last=p;
            }
            feed.Submit();
        }
        internal void Frame(float armActual,bool wash,float lift01,float turn01,float seat01,float laneU)
        {
            if(closed)return;
            // The lane is the vehicle's physical movement, never added to the head twice.
            float turn=wash && armActual>=.99f ? Clamp01(turn01):0f;
            float release=SmoothStep(0,1,InverseLerp(0,.29f,turn));
            float swing=SmoothStep(0,1,InverseLerp(.26f,.88f,turn));
            float travel=SmoothStep(0,1,InverseLerp(.53f,1,turn));
            float dz=travel*(Lerp(-2.5f,2.5f,lift01)-ZeroV);
            float dy=release*(Lerp(.680f,.496f,seat01)-ZeroN);
            if(oldZ==dz && oldY==dy && oldTurn==turn)return;
            Quaternion trim=Quaternion.AngleAxis(Fine*release,Vector3.right);
            Vector3 offset=trim*new Vector3(0,dy,dz);
            Quaternion spin=trim*Quaternion.AngleAxis(90*swing,Vector3.up);
            head.localRotation=rotation*spin;
            head.localPosition=initial+rotation*offset;
            for(int j=1;j<=4;++j)node[j+1].localPosition=Vector3.forward*(j*.25f*offset.z);
            for(int j=1;j<=3;++j)node[5+j].localPosition=new Vector3(0,offset.y*j/3f,offset.z);
            node[9].localPosition=offset;
            node[10].localPosition=offset;node[10].localRotation=spin;
            if(oldChain!=offset.z){LayChain(offset.z);oldChain=offset.z;}
            Feed(offset.y,offset.z);
            oldZ=dz; oldY=dy; oldTurn=turn;
        }
        public void Dispose()
        {
            if(closed)return;
            closed=true;
            if(head){head.localPosition=initial;head.localRotation=rotation;}
            if(root){root.gameObject.SetActive(false);Object.Destroy(root.gameObject);}
            foreach(var mesh in geometry)if(mesh)Object.Destroy(mesh);
            if(chain!=null && chain.mesh)Object.Destroy(chain.mesh);
            if(feed!=null && feed.mesh)Object.Destroy(feed.mesh);
            if(coat)Object.Destroy(coat);
            foreach(var map in maps)if(map)Object.Destroy(map);
        }
    }
}

