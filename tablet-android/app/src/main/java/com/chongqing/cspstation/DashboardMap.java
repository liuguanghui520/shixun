package com.chongqing.cspstation;

import android.os.SystemClock;
import java.io.*;
import java.net.*;
import java.util.concurrent.*;
import org.json.*;

/** One-way map feed. No credentials, commands or control callbacks on this link. */
final class DashboardMap {
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private final MainActivity host;
    private String base;
    private boolean busy;
    private long next,last,latest;
    String notice="大屏位置连接中";

    DashboardMap(MainActivity activity,String address){
        host=activity;
        try{base=address(address);}catch(Exception e){base="";notice="请设置大屏地址";}
    }
    static String address(String raw){
        String base=Loopback.normalizeBase(raw);
        if(base.startsWith("http://127.")||base.startsWith("http://localhost:"))throw new IllegalArgumentException("请填写大屏的局域网地址");
        return base;
    }
    String address(){return base.replace("http://","");}
    String status(){
        return last!=0&&SystemClock.elapsedRealtime()-last<3000?"大屏已同步 64 辆 · 位置估算":notice;
    }
    void close(){worker.shutdownNow();}
    void poll(){
        long now=SystemClock.elapsedRealtime();
        if(busy||base.isEmpty()||now<next||worker.isShutdown())return;
        busy=true;
        worker.execute(()->{
            JSONObject frame=null;
            try{
                HttpURLConnection c=(HttpURLConnection)new URL(base+"/station/fleet").openConnection(Proxy.NO_PROXY);
                try{
                    c.setUseCaches(false);c.setInstanceFollowRedirects(false);
                    c.setConnectTimeout(1100);c.setReadTimeout(1100);
                    if(c.getResponseCode()!=200)throw new IOException();
                    try(InputStream in=c.getInputStream()){
                        ByteArrayOutputStream bytes=new ByteArrayOutputStream();
                        byte[] block=new byte[1024];
                        for(int n;(n=in.read(block))!=-1;){
                            if(bytes.size()+n>32768)throw new IOException();
                            bytes.write(block,0,n);
                        }
                        frame=new JSONObject(bytes.toString("UTF-8"));
                    }
                }finally{c.disconnect();}
            }catch(Exception ignored){}
            JSONObject result=frame;
            host.handler.post(()->{
                if(worker.isShutdown())return;
                busy=false;
                long received=SystemClock.elapsedRealtime();
                next=received+120;
                try{
                    if(result==null)throw new IOException();
                    long age=result.getLong("now")-result.getLong("at");
                    if(!"DASHBOARD".equals(result.getString("source"))||
                            !Station.VERSION.equals(result.getString("mapVersion"))||
                            !result.getBoolean("fresh")||age<0||age+received-now>=3000)throw new IOException();
                    JSONArray rows=result.getJSONArray("cars");
                    if(rows.length()!=64||result.getLong("at")<latest)throw new IOException();
                    for(int i=0;i<64;i++){
                        JSONObject src=rows.getJSONObject(i);
                        if(!FieldMap.fleetId(i+1).equals(src.getString("id")))throw new IOException();
                        String model=src.getString("model");
                        if(!"V07".equals(model)&&!"V02".equals(model)&&!"V10".equals(model))throw new IOException();
                        for(String k:new String[]{"x","y","deg"}){
                            double d=src.getDouble(k);
                            if(!Double.isFinite(d)||Math.abs(d)>2000)throw new IOException();
                        }
                    }
                    latest=result.getLong("at");
                    host.data.put("dashboardFleet",rows);
                    for(String id:DriveControl.IDS){
                        JSONObject src=rows.getJSONObject(Integer.parseInt(id.substring(1))-1);
                        Views.car(host.data,id).put("x",src.getDouble("x")).put("y",src.getDouble("y"))
                                .put("route",new JSONArray());
                    }
                    last=now-age;
                    notice="大屏坐标已过期";
                    host.refreshMap();
                }catch(Exception ignored){
                    notice=result==null?"大屏未连接 · 自动重连中":"等待大屏发布位置";
                    next=received+900;
                }
            });
        });
    }
}
