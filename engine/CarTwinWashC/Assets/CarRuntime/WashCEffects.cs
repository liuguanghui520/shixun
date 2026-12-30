using System;
using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using Object=UnityEngine.Object;

namespace CarTwin.Runtime
{
    // Owned solely by SolarPark. No serialized references, no sky, camera or
    // vehicle material mutation. The H00000 glass mask survives camera changes.
    internal sealed class WashCEffects : IDisposable
    {
        internal static readonly Vector3 Normal=new Vector3(0,.68f,-.73321206f);
        internal static readonly Vector3 Slope=new Vector3(0,.73321206f,.68f);
        internal static readonly Vector3 Bay=SolarPark.Trial+Vector3.up*3.5f;
        internal static readonly Vector3 Face=Bay+.35f*Normal;
        static readonly int Map=Shader.PropertyToID("_WashCMap"),Plate=Shader.PropertyToID("_WashCPlate");
        static readonly int Water=Shader.PropertyToID("_WashCWater");
        static readonly int Clock=Shader.PropertyToID("_WashCClock");
        static readonly int Drip=Shader.PropertyToID("_WashCTime");
        static readonly int Pressure=Shader.PropertyToID("_WashCPressure");
        static readonly int Nip=Shader.PropertyToID("_DriveENip");
        readonly WashCEffectsMask film=new WashCEffectsMask();
        readonly Texture2D mask;
        Transform mount;
        // Cleaner10 is split per material in the shipping Resources prefab.
        // Keep the full arrays for mixed-material exports as well.
        sealed class Coating
        {
            internal Renderer renderer;
            internal Material[] stock,soft;
        }
        readonly List<Coating> fibers=new List<Coating>(5);
        Material mist;
        Mesh sprayMesh;
        bool pending,pressed,emitting,disposed;
        float clock,throttle,pressure,drag;
        bool contactUniforms;
        int levels;
        internal float Progress=>film.Progress;

        internal WashCEffects()
        {
            mask=new Texture2D(WashCEffectsMask.W,WashCEffectsMask.H,TextureFormat.R8,false,true) {
                name="H00000 • Clean and wet",wrapMode=TextureWrapMode.Clamp,filterMode=FilterMode.Bilinear
            };
            Reset();
        }
        void Upload()
        {
            mask.SetPixelData(film.Pixels,0);
            mask.Apply(false,false);
            Shader.SetGlobalTexture(Map,mask);
            Shader.SetGlobalVector(Plate,new Vector4(Bay.x,Bay.y,Bay.z,Progress>0?2:1));
            pending=false;
            throttle=0;
        }
        internal void Reset()
        {
            if(disposed)return;
            film.Clear();
            emitting=false;clock=pressure=drag=0;
            Upload();
            Shader.SetGlobalFloat(Drip,0);
            ClearHead();
        }
        void ClearHead()
        {
            contactUniforms=false;
            drag=0;
            Shader.SetGlobalFloat(Water,0);
            Shader.SetGlobalVector(Nip,Vector4.zero);
        }
        // Only the five pile materials are substituted and only at the face.
        static bool Pile(string id)
        {
            return id.StartsWith("PV10_PileBlue",StringComparison.Ordinal) ||
                   id.StartsWith("PV10_PileTips",StringComparison.Ordinal) ||
                   id.StartsWith("PV10_PileOcean",StringComparison.Ordinal) ||
                   id.StartsWith("PV10_PileAzure",StringComparison.Ordinal) ||
                   id.StartsWith("PV10_PileShadow",StringComparison.Ordinal);
        }
        void ReleaseHead()
        {
            foreach(var c in fibers)
            {
                if(c.renderer && pressed)c.renderer.sharedMaterials=c.stock;
                for(int i=0;i<c.soft.Length;i++)if(c.soft[i]!=c.stock[i])Object.Destroy(c.soft[i]);
            }
            fibers.Clear();mount=null;pressed=false;
        }
        void Bind(Transform roller)
        {
            ReleaseHead();
            if(!roller)return;
            mount=roller;
            var prototype=Resources.Load<Material>("WashCPile");
            if(!prototype){Debug.LogError("Missing WashCPile");return;}
            foreach(var r in roller.GetComponentsInChildren<Renderer>(true))
            {
                var mats=r.sharedMaterials;
                Material[] soft=null;
                for(int i=0;i<mats.Length;i++)
                {
                    var src=mats[i];
                    if(!src || !Pile(src.name))continue;
                    if(soft==null)soft=(Material[])mats.Clone();
                    var dst=new Material(prototype){name=src.name+" (wash contact)"};
                    dst.SetColor("_BaseColor",src.GetColor("_BaseColor"));
                    dst.SetFloat("_Smoothness",src.GetFloat("_Smoothness"));
                    soft[i]=dst;
                }
                if(soft!=null)fibers.Add(new Coating{renderer=r,stock=mats,soft=soft});
            }
            if(fibers.Count==0)Debug.LogError("WashC: roller pile unavailable");
        }
        // Positions encode billboard corner and emitter index, not world
        // points. The head's non-spinning parent is the nozzle-space frame.
        static Mesh MakeSpray(int bands)
        {
            int n=39*bands;
            Vector3[] p=new Vector3[4*n];
            int[] idx=new int[6*n];
            for(int i=0;i<n;i++)
            {
                int b=4*i,j=6*i;
                p[b]=new Vector3(-1,-1,i);p[b+1]=new Vector3(1,-1,i);
                p[b+2]=new Vector3(1,1,i);p[b+3]=new Vector3(-1,1,i);
                idx[j]=idx[j+3]=b;idx[j+1]=b+1;idx[j+2]=idx[j+4]=b+2;idx[j+5]=b+3;
            }
            var mesh=new Mesh{name="WashC • 39 jets",vertices=p,triangles=idx,
                bounds=new Bounds(Vector3.zero,new Vector3(6,5,5))};
            mesh.UploadMeshData(true);
            return mesh;
        }
        void DrawMist(int tier)
        {
            if(!mist)
            {
                var resource=Resources.Load<Material>("WashCSpray");
                if(!resource)return;
                mist=new Material(resource);
            }
            int bands=tier>=3?15:tier>=2?9:5;
            if(!sprayMesh || levels!=bands)
            {
                if(sprayMesh)Object.Destroy(sprayMesh);
                sprayMesh=MakeSpray(bands);levels=bands;
            }
            mist.SetFloat(Clock,clock);
            mist.SetFloat(Pressure,pressure);
            Graphics.DrawMesh(sprayMesh,mount.parent.localToWorldMatrix,mist,25,null,0,null,
                ShadowCastingMode.Off,false,null,LightProbeUsage.Off,null);
        }
        internal void Frame(float dt,bool contact,bool paused,bool spray,bool brush,
            Vector3 rollerCenter,Vector3 rollerAxis,Transform roller=null,int tier=3)
        {
            if(disposed)return;
            if(!ReferenceEquals(mount,roller))Bind(roller);
            Vector3 p=rollerCenter-Face;
            float u=p.x,v=Vector3.Dot(p,Slope),d=Vector3.Dot(p,Normal);
            float a=rollerAxis.x,b=Vector3.Dot(rollerAxis,Slope),z=Vector3.Dot(rollerAxis,Normal);
            bool atGlass=Mathf.Abs(d-.496f)<.00151f && Mathf.Abs(a)>.99998f && Mathf.Abs(z)<.00051f;
            bool touching=atGlass && contact && brush;
            // At full lateral alignment the head and spring guides already
            // share a plane. Switch to the optical tuft material ahead of
            // pressing, keeping the original transport appearance intact.
            bool close=fibers.Count>0 && d>.4f && d<.82f && Mathf.Abs(a)>.99998f && Mathf.Abs(z)<.00051f;
            if(pressed!=close)
            {
                foreach(var c in fibers)if(c.renderer)c.renderer.sharedMaterials=close?c.soft:c.stock;
                pressed=close;
            }
            if(!paused)emitting=touching && spray;
            if(!atGlass)emitting=false;
            // Only the GPU visual drains as the valve shuts. Never let
            // residual mist write a texel or advance measured coverage.
            if(!paused)pressure=Mathf.MoveTowards(pressure,emitting?1:0,Mathf.Max(0,dt)*(emitting?6:5));
            if(!mount || Mathf.Abs(d-.496f)>.15f || Mathf.Abs(a)<.99998f)pressure=0;
            // Compression is the measured loss of envelope radius in metres.
            // Brush rotation is about -forward, so drag at the tangent points
            // against sign(axis.x) * Slope. Preserve it on a paused frame.
            if(pressed)
            {
                float indent=Mathf.Clamp(.500f-d,0,.007f);
                if(!paused)drag=brush?Mathf.Sign(a):0f;
                Shader.SetGlobalVector(Nip,new Vector4(u,v,indent,drag));
                Shader.SetGlobalFloat(Water,pressure);
                contactUniforms=true;
            }
            else if(contactUniforms)ClearHead();
            bool wetBefore=film.Wet>0;
            pending|=film.Tick(dt,touching,paused,spray,u,v,a,b,d,z);
            if(!paused)
            {
                clock=film.Wet>0 || pressure>0 ? clock+Mathf.Max(0,dt) : 0;
                throttle+=Mathf.Max(0,dt);
            }
            if(film.Wet>0 || wetBefore)Shader.SetGlobalFloat(Drip,film.Wet>0?clock:0f);
            if(pending && (!touching || paused || throttle>=1f/30f)) Upload();
            if(pressure>0 && mount && mount.parent)DrawMist(tier);
        }
        public void Dispose()
        {
            if(disposed)return;
            disposed=true;
            Shader.SetGlobalVector(Plate,Vector4.zero);
            Shader.SetGlobalTexture(Map,null);
            Shader.SetGlobalFloat(Drip,0);
            ClearHead();
            ReleaseHead();
            Object.Destroy(mask);
            if(sprayMesh)Object.Destroy(sprayMesh);
            if(mist)Object.Destroy(mist);
        }
    }
}
