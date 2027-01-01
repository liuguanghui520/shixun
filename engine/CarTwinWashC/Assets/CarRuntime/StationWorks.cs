using UnityEngine;
using UnityEngine.Rendering;
using static UnityEngine.Mathf;
namespace CarTwin.Runtime {
    // The new campus meshes are managed by ElectricalWorks. Site furniture is grouped into static draws, not
    // thousands of separate objects, and avoids every rolling envelope.
    internal static class StationWorks {
        public static void Build(Transform site){
            var sand=Studio.Lit("Sandstone",0xb79879,0,.16f);
            var ceramic=Studio.Lit("Warm enamel",0xe2e2d8,.19f,.53f);
            var ink=Studio.Lit("Graphite",0x34444e,.32f);
            var gold=Studio.Lit("ID / ochre",0xe79531);
            var g=new Geometry();
            void Box(Material m,float x,float y,float z,float w,float h,float d)=>g.Box(m,new Vector3(x,y,z),new Vector3(w,h,d));
            void Commit(string title){
                var r=g.Bake(title,site).GetComponent<MeshRenderer>();
                r.shadowCastingMode=ShadowCastingMode.On;r.receiveShadows=true;
                g=new Geometry();
            }
            // Directional bollards along the trunk road.
            foreach(int a in new[]{-1,1}) for(int j=-3;j<=3;j++){
                float x=j*7+1.8f;
                if(j==0)continue;
                float z=a*4.26f;
                Box(ink,x,.36f,z,.104f,.73f,.104f);
                Box(ceramic,x,.56f,z,.108f,.184f,.109f);
                Box(gold,x,.711f,z,.115f,.059f,.113f);
            }
            Commit("Road studs");
            var rng=new System.Random(1223);
            float R()=>(float)rng.NextDouble();
            var basalt=Studio.Lit("Wind-polished shale",0x766154,.037f,.26f);
            var quartz=Studio.Lit("Quartz",0xd5bd9a,0,.22f);
            var clay=Studio.Lit("Oxide",0x8c6349,0,.27f);
            for(int i=0;i<4200;i++){
                float x=(R()-.5f)*(i<1900?180:90),z=(R()-.5f)*(i<1900?180:31);
                if(Abs(x)<4.42f||Abs(z)<4.42f||Abs(Abs(x)-48)<3.31f||Abs(Abs(z)-48)<3.31f)continue;
                if((x>61 && z>9)||(x< -9 && z>56)||(x< -17 && z< -60)||(Abs(x)<64 && Abs(Abs(z)-24)<1.25f))continue;
                float h=.017f+.125f*Pow(R(),4);
                float ax=R()*6.28f;
                var m=i%9==0?quartz:i%3==0?basalt:i%5==0?clay:sand;
                var top=new Vector3(x+h*.20f,h*(.46f+.45f*R()),z-h*.19f);
                var origin=new Vector3(x,0,z);
                Vector3 Edge(float a)=>origin+new Vector3(Cos(a)*h*(.69f+R()*.5f),-.018f,Sin(a)*h*.78f);
                var start=Edge(ax);
                var prev=start;
                for(int j=1;j<=5;j++){
                    var next=j==5?start:Edge(ax+j*PI*.4f);
                    g.Facet(m,prev,next,top);
                    prev=next;
                }
            }
            Commit("Talus • shoulder");
        }
    }
}
