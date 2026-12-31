package com.chongqing.cspstation;

import android.os.SystemClock;
import java.io.*;
import java.net.*;
import java.util.concurrent.*;
import org.json.*;

/** Read-only feeds plus a transient drawing channel. No vehicle commands on this link. */
final class DashboardMap {
    private final ExecutorService worker=Executors.newFixedThreadPool(3);
    JSONObject monitor;
    private boolean posting;
    private long displayNext;
    private String session="";
    String displayError="";
    private final MainActivity host;
    private String base;
    private boolean busy;
    private long next,last,latest;
    DashboardOrders orders;
    private long orderLast, orderNext;
    private boolean loadingOrders;
    private String orderNotice="正在同步工单";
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
    boolean fresh(){return last!=0&&SystemClock.elapsedRealtime()-last<3000;}
    String monitorStatus(){
        if(!fresh())return monitor==null?notice:"同步中断 · 上次数据";
        return monitor==null?"请更新联调大屏":"大屏已同步";
    }
    String status(){
        return fresh()?"64 辆 · 位置估算":notice;
    }
    void close(){worker.shutdownNow();}
    void display(WorkRoute route,String id,double progress,boolean preview){
        long now=SystemClock.elapsedRealtime();
        if(worker.isShutdown()||posting||base.isEmpty())return;
        if(route==null&&session.isEmpty())return;
        if(route!=null&&(!fresh()||now<displayNext))return;
        if(session.isEmpty())session=java.util.UUID.randomUUID().toString();
        JSONObject doc=Views.obj("mapVersion",Station.VERSION,"session",session,"clear",route==null,
                "car",id,"progress",progress,"preview",preview,"path",route==null?null:route.path);
        if(route==null)session="";
        posting=true;displayNext=now+360;
        worker.execute(()->{
            String error="";
            HttpURLConnection c=null;
            try{
                byte[] bytes=doc.toString().getBytes("UTF-8");
                c=(HttpURLConnection)new URL(base+"/station/display-route").openConnection(Proxy.NO_PROXY);
                c.setInstanceFollowRedirects(false);c.setConnectTimeout(900);c.setReadTimeout(900);
                c.setRequestMethod("POST");c.setDoOutput(true);c.setFixedLengthStreamingMode(bytes.length);
                c.setRequestProperty("Content-Type","application/json");
                try(OutputStream out=c.getOutputStream()){out.write(bytes);}
                int code=c.getResponseCode();
                if(code!=200)error=code==409?"大屏展示忙":"大屏未接受路线";
            }catch(Exception ignored){error="路线同步中断";}
            finally{if(c!=null)c.disconnect();}
            String result=error;
            host.handler.post(()->{posting=false;displayError=result;});
        });
    }
    boolean ordersFresh(){return orders!=null&&SystemClock.elapsedRealtime()-orderLast<3000;}
    String orderStatus(){
        if(base.isEmpty())return "请设置大屏地址";
        if(ordersFresh())return "大屏已同步";
        return orders==null?orderNotice:"同步中断 · 显示上次工单";
    }
    private JSONObject fetch(String path,int limit) throws Exception {
        HttpURLConnection c=(HttpURLConnection)new URL(base+path).openConnection(Proxy.NO_PROXY);
        try{
            c.setUseCaches(false);c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(1100);c.setReadTimeout(1500);
            int code=c.getResponseCode();
            if(code==404)throw new FileNotFoundException();
            if(code!=200)throw new IOException();
            try(InputStream in=c.getInputStream()){
                ByteArrayOutputStream bytes=new ByteArrayOutputStream();
                byte[] block=new byte[8192];
                for(int n;(n=in.read(block))!=-1;){
                    if(bytes.size()+n>limit)throw new IOException();
                    bytes.write(block,0,n);
                }
                JSONObject frame=new JSONObject(bytes.toString("UTF-8"));
                if(!"DASHBOARD".equals(frame.getString("source"))||
                        !Station.VERSION.equals(frame.getString("mapVersion")))throw new IOException();
                return frame;
            }
        }finally{c.disconnect();}
    }
    private static long age(JSONObject frame) throws Exception {
        long age=frame.getLong("now")-frame.getLong("at");
        if(!frame.getBoolean("fresh")||age<0||age>=3000)throw new IOException();
        return age;
    }
    private void pollOrders(long now){
        if(loadingOrders||now<orderNext)return;
        loadingOrders=true;
        DashboardOrders previous=orders;
        worker.execute(()->{
            DashboardOrders incoming=null;
            long stamp=0;
            String notice="大屏未连接 · 自动重连中";
            try{
                JSONObject frame=fetch("/station/orders"+(previous==null?"":"?revision="+previous.revision),4194304);
                notice="等待大屏发布工单";
                stamp=now-age(frame);
                incoming=DashboardOrders.parse(frame,previous);
            }catch(FileNotFoundException e){notice="请更新电脑端大屏服务";}
            catch(Exception ignored){}
            DashboardOrders result=incoming;
            long at=stamp;
            String message=notice;
            host.handler.post(()->{
                if(worker.isShutdown())return;
                loadingOrders=false;
                long received=SystemClock.elapsedRealtime();
                orderNext=received+800;
                orderNotice=message;
                if(result!=null&&received-at<3000){
                    orders=result;orderLast=at;
                }
            });
        });
    }
    void poll(){
        long now=SystemClock.elapsedRealtime();
        if(base.isEmpty()||worker.isShutdown())return;
        pollOrders(now);
        if(busy||now<next)return;
        busy=true;
        worker.execute(()->{
            JSONObject frame=null;
            try{frame=fetch("/station/fleet?monitor=1",32768);}catch(Exception ignored){}
            JSONObject result=frame;
            host.handler.post(()->{
                if(worker.isShutdown())return;
                busy=false;
                long received=SystemClock.elapsedRealtime();
                next=received+120;
                try{
                    if(result==null)throw new IOException();
                    long age=age(result);
                    if(age+received-now>=3000)throw new IOException();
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
                    monitor=result.optJSONObject("monitor");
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
