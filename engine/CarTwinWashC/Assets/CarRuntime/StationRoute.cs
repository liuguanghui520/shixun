using UnityEngine;
using System.Collections.Generic;
using static UnityEngine.Mathf;
namespace CarTwin.Runtime {
 // Route geometry is evaluated by travelled metres. Curves end exactly at
 // the two tangency points, including left turns across the 360 degree seam.
 internal sealed class StationRoute {
    struct Section {
        public Vector3 p,center,dir;
        public float start,length,turn;
    }
    readonly List<Section> sections=new List<Section>();
    public float Length {get;private set;}
    public float Radius {get;private set;}
    static bool Coord(int v){
        if(v>400 || v< -400)return false;
        int a=Abs(v)%200;
        return a==0||a==48||a==100||a==152;
    }
    public static StationRoute Parse(string text,string car){
        if(string.IsNullOrEmpty(text)||text.Length>1024)return null;
        var entries=text.Split(';');
        if(entries.Length<2||entries.Length>96)return null;
        var pts=new Vector3[entries.Length];
        for(int i=0;i<pts.Length;i++){
            var pair=entries[i].Split(',');
            if(pair.Length!=2||!int.TryParse(pair[0],out int x)||!int.TryParse(pair[1],out int z)||!Coord(x)||!Coord(z))return null;
            pts[i]=new Vector3(x,0,z);
            if(i==0)continue;
            var d=pts[i]-pts[i-1];
            if(d.x*d.z!=0 || (d.magnitude!=48 && d.magnitude!=52))return null;
            if(d.x!=0 && z==-48 && Min(pts[i].x,pts[i-1].x)==100)return null;
            if(d.x!=0 && z==48 && Min(pts[i].x,pts[i-1].x)==0 && car!="CAR_003")return null;
            if(i>1 && pts[i]==pts[i-2])return null;
        }
        return Compose(pts,14);
    }
    public bool IsLoop {get;private set;}
    public static StationRoute Aisle()
    {
        // The robot turns into the gap between rows 1 and 2. Its independent
        // wheels follow the instantaneous heading along the filleted corners.
        const float z=5.534f+(48-11.068f)*.1f;
        var r=Compose(new[]{new Vector3(11.5f,0,0),Vector3.zero,new Vector3(0,0,z),
            new Vector3(48,0,z),new Vector3(48,0,0),new Vector3(11.5f,0,0)},2.45f);
        r.IsLoop=true; return r;
    }
    static StationRoute Compose(Vector3[] pts,float radius)
    {
        var r=new StationRoute{Radius=radius};
        Vector3 current=pts[0];
        for(int i=1;i<pts.Length;i++){
            Vector3 from=(pts[i]-pts[i-1]).normalized;
            Vector3 to=i==pts.Length-1?from:(pts[i+1]-pts[i]).normalized;
            bool turn=Vector3.Dot(from,to)<.5f;
            var end=turn?pts[i]-r.Radius*from:pts[i];
            r.Add(current,end,from,Vector3.zero,0);
            if(turn){
                current=pts[i]+r.Radius*to;
                r.Add(end,current,from,end+r.Radius*to,Vector3.Cross(from,to).y);
            } else current=end;
        }
        return r;
    }
    void Add(Vector3 start,Vector3 end,Vector3 dir,Vector3 center,float turn){
        float d=turn==0?Vector3.Distance(start,end):PI*.5f*Radius;
        sections.Add(new Section{p=start,dir=dir,start=Length,length=d,turn=turn,center=center});Length+=d;
    }
    public Vector3 Sample(float s,out float yaw,out float turn){
        s=IsLoop?Repeat(s,Length):Clamp(s,0,Length);
        int j=0;while(j+1<sections.Count && sections[j+1].start<=s)j++;
        var e=sections[j];float d=s-e.start;turn=e.turn;
        float angle=turn*d/Radius*Rad2Deg;
        yaw=Atan2(e.dir.x,e.dir.z)*Rad2Deg+angle;
        return turn==0?e.p+e.dir*d:e.center+Quaternion.Euler(0,angle,0)*(e.p-e.center);
    }
 }
}
