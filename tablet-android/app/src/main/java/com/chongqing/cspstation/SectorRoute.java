package com.chongqing.cspstation;

import java.io.*;
import java.util.Arrays;
import org.json.*;

/** 07 的逐排巡检里程表。使用同一份实训场景轨迹，不把转弯点或回程点当作镜位。 */
final class SectorRoute {
    private static JSONArray samples, visits, segments, path;
    private static double[] distance;
    private static int[] times;
    private static int lapTime;
    private static final double SPEED=45.0;  // 仅用于压缩演示时间
    static void load(InputStream input) throws Exception {
        ByteArrayOutputStream out=new ByteArrayOutputStream();
        byte[] block=new byte[8192]; int length;
        while((length=input.read(block))!=-1)out.write(block,0,length);
        JSONObject source=new JSONObject(out.toString("UTF-8"));
        if(!Station.VERSION.equals(source.getString("mapVersion")))throw new IOException("扇区版本不匹配");
        samples=source.getJSONArray("samples");
        visits=source.getJSONArray("visits");
        segments=source.getJSONArray("segments");
        if(samples.length()!=3207 || visits.length()!=559 || segments.length()!=36) throw new IOException("扇区数据不完整");
        path=new JSONArray();
        distance=new double[samples.length()];
        for(int i=0;i<samples.length();i++){
            JSONArray p=samples.getJSONArray(i);
            distance[i]=p.getDouble(0);
            if(i>0 && distance[i]<=distance[i-1])throw new IOException("扇区轨迹里程异常");
            path.put(new JSONArray().put(p.getDouble(1)).put(p.getDouble(2)));
        }
        lapTime=ms(distance[distance.length-1]);
        times=new int[visits.length()];
        java.util.Set<String> once=new java.util.HashSet<>();
        for(int i=0;i<times.length;i++){
            JSONObject v=visits.getJSONObject(i);
            String id=v.getString("mirrorId");
            times[i]=ms(v.getDouble("sM"));
            JSONObject row=segments.getJSONObject(2*(row(i)-18));
            if(Station.parse(id)<0 || !once.add(id) || (i>0&&times[i]<=times[i-1])
                 || times[i]<ms(row.getDouble("startM")) || times[i]>ms(row.getDouble("endM")))
                throw new IOException("扇区打卡点异常");
        }
    }
    static JSONArray plan(){
        JSONArray result=new JSONArray();
        for(int i=0;i<visits.length();i++){
            JSONObject v=visits.optJSONObject(i);
            String preset=v.optString("preset");
            result.put(obj("mirrorId",v.optString("mirrorId"),"preset",preset,"current",preset));
        }
        return result;
    }
    static boolean isSector(JSONArray p){
        if(p==null||visits==null||p.length()!=visits.length())return false;
        for(int i=0;i<p.length();i++){
            JSONObject v=p.optJSONObject(i);
            if(v==null||!visits.optJSONObject(i).optString("mirrorId").equals(v.optString("mirrorId")))return false;
        }
        return true;
    }
    private static JSONObject obj(Object... args){
        JSONObject o=new JSONObject();
        try{for(int i=0;i<args.length;i+=2)o.put((String)args[i],args[i+1]);}
        catch(JSONException e){throw new IllegalArgumentException(e);}
        return o;
    }
    static JSONArray path(){return path;}
    static int row(int i){return visits.optJSONObject(i).optInt("row");}
    static int lapTime(){return lapTime;}
    private static int ms(double metres){return (int)Math.round(metres*1000/SPEED);}
    static int next(int idx){return idx<times.length?times[idx]:lapTime;}
    static JSONObject vehicle(int time,int index,String status){
        double m=Math.min(time*SPEED/1000.0,distance[distance.length-1]);
        int pos=Arrays.binarySearch(distance,m);
        int right=Math.min(distance.length-1,Math.max(1,pos<0?-pos-1:pos));
        JSONArray a=path.optJSONArray(right-1), b=path.optJSONArray(right);
        double t=(m-distance[right-1])/(distance[right]-distance[right-1]);
        double x=a.optDouble(0)+(b.optDouble(0)-a.optDouble(0))*t;
        double y=a.optDouble(1)+(b.optDouble(1)-a.optDouble(1))*t;
        int section=0;
        while(section+1<segments.length()&&m>=segments.optJSONObject(section).optDouble("endM"))section++;
        JSONObject segment=segments.optJSONObject(section);
        boolean returning=section==segments.length()-1,turn=(section%2==1&&!returning);
        int row=18+section/2;
        String label=returning?"沿 S01 回程":turn?"换排  "+row+" → "+(row+1):
                "第 "+row+" 排 · "+(row%2==0?"北 → 东北":"东北 → 北");
        boolean active="RUNNING".equals(status)||"PAUSED".equals(status);
        JSONArray route=new JSONArray();
        if(active)for(int i=segment.optInt("firstIndex");i<=segment.optInt("lastIndex");i++)route.put(path.optJSONArray(i));
        return obj("id","V07","x",x,"y",y,"patrolLabel",label,"row",row,"phase",!active?"待命":
                returning?"返回起点":turn?"换排":"巡检中","elapsed",time,"duration",lapTime,
                "target",index>=visits.length()?"":visits.optJSONObject(index).optString("mirrorId"),
                "orderId","","progress",time*100/lapTime,"control","AUTO","feedback","DEMO",
                "reportedAt",0,"route",route);
    }
}
