using System;
using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;

namespace CarTwin.Runtime {
 // Progressive stratification of the actual field. Split a populated angular
 // cell, never an empty wedge. Child cells inherit the parent's winning ray.
 internal sealed class SolsticeVolume : IDisposable {
    const float Y=232f, Pivot=3.5f, Rise=Y-Pivot, Radius=8.95f;
    readonly Mesh[] samples=new Mesh[3];
    readonly Material shaft;
    readonly MaterialPropertyBlock drawState=new MaterialPropertyBlock();
    float level=-1f;
    public int Active {get;private set;}

    static float Hash(int h) {
        unchecked {
            uint v=(uint)(h+737);v^=v>>16;v*=0x7feb352d;v^=v>>15;v*=0x846ca68b;v^=v>>16;
            return (v&0xffffff)*(1f/16777216);
        }
    }

    struct Source {
        public float bearing,rise,rank;
    }
    struct Cell {
        public int begin,count,winner;
        public bool radial;
        public float score;
    }
    // Scratch storage is constructor-local. Coordinates, representatives and
    // flutter phases remain fixed when changing size, camera or sunlight.
    sealed class Partition {
        readonly Vector3[] field;
        readonly Source[] src;
        readonly int[] order;
        readonly float[] keys;
        readonly Cell[] cells=new Cell[428];
        int count;
        public Partition(Vector3[] centres) {
            field=centres;
            src=new Source[centres.Length];
            order=new int[src.Length];keys=new float[src.Length];
            int valid=0;
            // Neither moving work bay can represent a whole bundle.
            for(int i=0;i<src.Length;i++){
                if(i==DriveDSite.WashId || i==DriveDSite.RepairId)continue;
                var p=field[i];float r=Sqrt(p.x*p.x+p.z*p.z);
                if(r<25f)continue;
                src[i]=new Source{bearing=Atan2(p.x,p.z),rise=Atan2(Rise-p.y,r),rank=Hash(i*5849)};
                order[valid++]=i;
            }
            if(valid>0)cells[count++]=Measure(0,valid);
        }
        Cell Measure(int start,int n){
            float l=4f,r=-4f,b=2f,t=0f,peak=-1f;int best=0;
            for(int j=start;j<start+n;j++){
                int i=order[j];var a=src[i];
                l=Min(l,a.bearing);r=Max(r,a.bearing);
                b=Min(b,a.rise);t=Max(t,a.rise);
                if(a.rank>peak){best=i;peak=a.rank;}
            }
            float dx=(r-l)*Cos(.5f*(t+b)),dy=(t-b)*.81f;
            return new Cell{begin=start,count=n,winner=best,radial=dy>dx,
                score=n>1?(dx*dx+dy*dy+.00002f)*Sqrt(n):0f};
        }
        public Mesh Refine(int budget){
            while(count<budget){
                int pick=0;
                for(int j=1;j<count;j++)if(cells[j].score>cells[pick].score)pick=j;
                var leaf=cells[pick];
                if(leaf.count<2)break;
                for(int k=leaf.begin;k<leaf.begin+leaf.count;k++){
                    var s=src[order[k]];
                    keys[k]=leaf.radial?s.rise:s.bearing;
                }
                Array.Sort(keys,order,leaf.begin,leaf.count);
                int split=Clamp(RoundToInt(leaf.count*(.39f+.22f*Hash(count*137))),1,leaf.count-1);
                cells[pick]=Measure(leaf.begin,split);
                cells[count++]=Measure(leaf.begin+split,leaf.count-split);
            }
            // A short tapered prism is a conservative raster bound. Drawing
            // back faces only also handles a camera *inside* a beam or on axis.
            var bounds=new Vector3[count*8];
            var origin=new Vector3[count*8];
            var path=new Vector4[count*8];
            var shape=new Vector4[count*8];
            var indices=new int[count*36];
            int[] box={0,2,1,0,3,2,4,5,6,4,6,7,0,1,5,0,5,4,1,2,6,1,6,5,2,3,7,2,7,6,3,0,4,3,4,7};
            float scale=Sqrt(428f/Max(count,1));
            float sum=0;
            for(int k=0;k<count;k++){
                var c=cells[k];
                sum+=c.count*(.82f+.36f*Hash(c.winner*1619));
            }
            float norm=0f;
            for(int k=0;k<count;k++)norm+=cells[k].count;
            norm/=Max(sum,1f)*56f;
            for(int k=0;k<count;k++){
                var c=cells[k];int id=c.winner;
                var p=field[id]+Vector3.up*Pivot;
                var flat=new Vector3(p.x,0,p.z);
                float r=flat.magnitude;
                float a=Hash(id*1901),b=Hash(id*517),f=Hash(id*1619);
                // Same slant loss and panel centre as the resolved flux map.
                // One deterministic angular sample inside the footprint.
                // Taper the entire offset distribution before the lower header;
                // clipping the endpoint itself would pile energy on one line.
                float centreY=HeliosFlux.PanelCentre(r);
                float y=centreY+(a+b-1f)*Min(1.83f,centreY-223.25f);
                var tip=flat*(Radius/r)+Vector3.up*y;
                Vector3 dir=p-tip;
                float length=dir.magnitude;dir/=length;
                var lateral=new Vector3(-dir.z,0,dir.x).normalized;
                var across=Vector3.Cross(dir,lateral);
                float reach=Min(length,166f+76f*b+51f*a);
                // Angular second moment of the actual mirrors represented
                // by this axis. The tangent-plane chart has its cut at the
                // edge of the partition. Compute this only at mesh creation.
                Source principal=src[id];
                float azimuthScale=Cos(principal.rise),squared=0f;
                for(int u=c.begin;u<c.begin+c.count;u++){
                    Source s=src[order[u]];
                    float bx=(s.bearing-principal.bearing)*azimuthScale;
                    float by=s.rise-principal.rise;
                    squared+=bx*bx+by*by;
                }
                float angular=Sqrt(squared/Max(1,c.count));
                float width=angular/scale;
                float coherence=1f-SmoothStep(0f,1f,InverseLerp(.022f,.082f,width));
                float sigma=(1.08f+.00083f*length+.36f*b)*(.69f+.31f*scale);
                // The finite internal envelope keeps micro-slope and
                // multi-mirror angular width separate from the source size.
                float spread=Min(.034f,(.00465f+.0021f*f)*scale+.156f*angular);
                float weight=norm*c.count*(.82f+.36f*f)*Exp(-.00031f*length);
                for(int j=0;j<8;j++){
                    int v=8*k+j;
                    float s=j<4?0f:reach;
                    var corner=lateral*((j%4==0||j%4==3)?-1f:1f)+across*((j&2)==0?-1f:1f);
                    bounds[v]=tip+dir*s+corner*(3.46f*(sigma+s*spread)+.18f);
                    origin[v]=tip;
                    path[v]=new Vector4(dir.x,dir.y,dir.z,reach);
                    shape[v]=new Vector4(sigma,spread,weight,coherence);
                }
                for(int j=0;j<36;j++)indices[k*36+j]=k*8+box[j];
            }
            var mesh=new Mesh{name="Cinema | finite mirror bundles "+count};
            mesh.SetVertices(bounds);mesh.SetUVs(0,path);mesh.SetUVs(1,shape);mesh.SetUVs(2,origin);
            mesh.SetTriangles(indices,0,true);
            mesh.UploadMeshData(true);
            return mesh;
        }
    }

    public SolsticeVolume(Vector3[] centres) {
        shaft=new Material(Resources.Load<Material>("SolsticeBeam"));
        var field=new Partition(centres);
        samples[0]=field.Refine(84);
        samples[1]=field.Refine(208);
        samples[2]=field.Refine(428);
    }
    public void Draw(Camera camera,int tier,int phase,float strength) {
        Active=0;
        if(strength<.001f || phase<0 || phase>=2 || !camera) {level=-1f;return;}
        var delta=new Vector3(0,Y,0)-camera.transform.position;
        float d=delta.magnitude;
        if(d<6 || Vector3.Dot(camera.transform.forward,delta)<-344f)return;
        float near=tier>=3?SmoothStep(0,1,InverseLerp(84,142,d)):0;
        float far=tier<2?1:SmoothStep(0,1,InverseLerp(762,1118,d));
        float target=(1f+near)*(1f-far);
        // Blend two adjacent nested partitions. Rate limits apply even to
        // instant quality changes; weight is applied AFTER optical compression.
        level=level<0 ? target : MoveTowards(level,target,Min(.14f,Time.unscaledDeltaTime*5.4f));
        int lo=Min(1,FloorToInt(level));
        float k=SmoothStep(0,1,level-lo);
        float gain=strength*SmoothStep(0,1,InverseLerp(6f,16f,d));
        Submit(lo,gain,1f-k);
        Submit(lo+1,gain,k);
    }
    void Submit(int index,float power,float blend){
        if(blend<.0001f)return;
        var selected=samples[index];
        drawState.SetFloat("_Power",power);
        drawState.SetFloat("_Partition",blend);
        // Camera-specific draws are consumed by the first RT request on
        // this camera. Layer 25 is main/capture only, excluded by both probes.
        Graphics.DrawMesh(selected,Matrix4x4.identity,shaft,25,null,0,drawState,ShadowCastingMode.Off,false,null,LightProbeUsage.Off);
        Active+=selected.vertexCount/8;
    }
    public void Dispose(){foreach(var m in samples)UnityEngine.Object.Destroy(m);UnityEngine.Object.Destroy(shaft);}
 }
}
