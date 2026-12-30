using UnityEngine;
using UnityEngine.Rendering;

namespace CarTwin.Runtime
{
    // One reusable renderer, up to three lazily-built open strips. The
    // original ring and its material still belong to SolarPark.
    internal sealed class DriveDBayGuide
    {
        readonly Material strip;
        readonly GameObject ring;
        readonly MeshFilter filter;
        readonly Mesh[] trail=new Mesh[3];
        readonly float[] metres=new float[3];
        int current=-1;
        internal DriveDBayGuide(GameObject loop,Material paint)
        {
            ring=loop;
            strip=paint;
            var go=new GameObject("Drive D | gate and patrol",typeof(MeshFilter),typeof(MeshRenderer));
            go.layer=ring.layer;
            go.transform.SetParent(ring.transform.parent,false);
            filter=go.GetComponent<MeshFilter>();
            var mr=go.GetComponent<MeshRenderer>();
            mr.sharedMaterial=paint;
            mr.shadowCastingMode=ShadowCastingMode.Off;
            mr.receiveShadows=false;
            mr.lightProbeUsage=LightProbeUsage.Off;
            mr.reflectionProbeUsage=ReflectionProbeUsage.Off;
            go.SetActive(false);
        }

        static Mesh Ribbon(string id,out float length)
        {
            float[] path=DriveDPatrol.Guide(id);
            length=0;
            if(path==null || path.Length<4 || (path.Length&1)!=0)return null;
            int count=0;
            var p=new Vector3[path.Length/2];
            for(int i=0;i<path.Length;i+=2)
            {
                var v=new Vector3(path[i],.014f,path[i+1]);
                if(count==0 || (v-p[count-1]).sqrMagnitude>.000001f)p[count++]=v;
            }
            if(count<2)return null;
            var verts=new Vector3[2*count];
            var uv=new Vector2[2*count];
            var tris=new int[6*(count-1)];
            for(int i=0;i<count;i++)
            {
                int j=i*2;
                Vector3 prev=i>0?p[i]-p[i-1]:p[1]-p[0];
                Vector3 next=i+1<count?p[i+1]-p[i]:prev;
                if(i>0)length+=prev.magnitude;
                Vector3 tangent=prev.normalized+next.normalized;
                if(tangent.sqrMagnitude<.0001f)tangent=next;
                var side=Vector3.Cross(Vector3.up,tangent.normalized)*.28f;
                verts[j]=p[i]-side;
                verts[j+1]=p[i]+side;
                uv[j]=new Vector2(length,0);
                uv[j+1]=new Vector2(length,1);
                if(i+1==count)break;
                int k=6*i;
                tris[k]=j; tris[k+1]=j+2; tris[k+2]=j+1;
                tris[k+3]=j+1; tris[k+4]=j+2; tris[k+5]=j+3;
            }
            var m=new Mesh{name="Patrol | "+id};
            if(verts.Length>=65535)m.indexFormat=IndexFormat.UInt32;
            m.vertices=verts;
            m.uv=uv;
            m.triangles=tris;
            m.UploadMeshData(true);
            return m;
        }

        internal void Show(bool driving,bool visible,string id)
        {
            int slot=!driving ? -1 : id=="CAR_001"?0:id=="CAR_002"?1:2;
            if(slot!=current)
            {
                if(slot>=0 && !trail[slot])trail[slot]=Ribbon(id,out metres[slot]);
                filter.sharedMesh=slot<0?null:trail[slot];
                // Patrol U is already in metres, ring U is normalized.
                strip.SetFloat("_Length",slot<0?360f*Mathf.PI:1f);
                current=slot;
            }
            bool useRing=slot<0 && visible;
            bool show=slot>=0 && visible && metres[slot]>0;
            if(ring.activeSelf!=useRing)ring.SetActive(useRing);
            if(filter.gameObject.activeSelf!=show)filter.gameObject.SetActive(show);
        }
        internal void Dispose()
        {
            if(filter)Object.Destroy(filter.gameObject);
            foreach(var m in trail)if(m)Object.Destroy(m);
        }
    }
}
