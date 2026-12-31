package com.chongqing.cspstation;

import android.os.Handler;
import android.os.Looper;
import org.json.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.UUID;
import java.util.concurrent.*;

/** Screen demo service over loopback or a trusted private LAN. No redirects, proxies, credentials or automatic command retries. */
final class Loopback {
    interface Listener { void result(JSONObject snapshot, String message, boolean rejected); }
    private final Listener listener;
    // A short write must never wait behind a large polling response on the LAN.
    private final ExecutorService executor=Executors.newCachedThreadPool();
    private final Handler main=new Handler(Looper.getMainLooper());
    private final android.content.SharedPreferences prefs;
    private volatile boolean closed;
    private boolean busy;
    private long epoch;
    static final String DEFAULT_BASE="http://127.0.0.1:5286";
    private final String base;
    // 只使用与当前道路和返程规则一致的电脑快照。
    static boolean fixedRoute(JSONObject data) {
        return data!=null && ("roads-v3".equals(data.optString("workflow"))||"roads-v4".equals(data.optString("workflow")));
    }
    Loopback(Listener listener,android.content.SharedPreferences prefs){
        this.listener=listener;
        this.prefs=prefs;
        String saved=prefs.getString("serverBase",DEFAULT_BASE);
        String checked;
        try{checked=normalizeBase(saved);}catch(IllegalArgumentException ex){checked=DEFAULT_BASE;}
        this.base=checked;
    }
    void stop(){closed=true;epoch++;executor.shutdownNow();}
    boolean busy(){return busy;}
    void cancelView(){epoch++;busy=false;}
    private long beginWrite(){
        if(busy)epoch++; // Make an in-flight read-only poll callback obsolete.
        busy=true;return epoch;
    }

    private static final class Rejected extends IOException {
        final int code;
        Rejected(int code,String msg){super(msg);this.code=code;}
    }
    /** Accept an explicit HTTP address only on loopback or a private IPv4 LAN address. */
    static String normalizeBase(String raw){
        if(raw==null)throw new IllegalArgumentException("请输入大屏地址");
        String value=raw.trim();
        if(value.isEmpty())throw new IllegalArgumentException("请输入大屏地址");
        if(!value.contains("://"))value="http://"+value;
        URI uri;
        try{uri=new URI(value);}catch(Exception ex){throw new IllegalArgumentException("地址格式不正确");}
        if(!"http".equalsIgnoreCase(uri.getScheme())||uri.getRawUserInfo()!=null||uri.getHost()==null||
                (uri.getRawPath()!=null&&!uri.getRawPath().isEmpty()&&!"/".equals(uri.getRawPath()))||
                uri.getRawQuery()!=null||uri.getRawFragment()!=null)
            throw new IllegalArgumentException("只填 IP:端口，例如 192.168.1.20:5286");
        int port=uri.getPort();
        if(port<1||port>65535)throw new IllegalArgumentException("端口范围应为 1 至 65535");
        String host=uri.getHost().toLowerCase(Locale.ROOT);
        if(!allowedHost(host))throw new IllegalArgumentException("只允许本机或私有局域网 IPv4 地址");
        return "http://"+host+":"+port;
    }
    private static boolean allowedHost(String host){
        if("localhost".equals(host))return true;
        String[] p=host.split("\\.",-1);
        if(p.length!=4)return false;
        int[] n=new int[4];
        try{
            for(int i=0;i<4;i++)n[i]=Integer.parseInt(p[i]);
        }catch(NumberFormatException ex){return false;}
        for(int v:n)if(v<0||v>255)return false;
        return n[0]==127 || n[0]==10 || (n[0]==192&&n[1]==168) ||
                (n[0]==172&&n[1]>=16&&n[1]<=31);
    }
    private JSONObject exchange(String method, String path, JSONObject body) throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL(base+path).openConnection(Proxy.NO_PROXY);
        try{
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setConnectTimeout(2500); c.setReadTimeout(6000);
            c.setRequestMethod(method);
            c.setRequestProperty("Accept","application/json");
            if(body!=null){
                c.setDoOutput(true);
                byte[] data=body.toString().getBytes(StandardCharsets.UTF_8);
                c.setFixedLengthStreamingMode(data.length);
                c.setRequestProperty("Content-Type","application/json; charset=utf-8");
                try(OutputStream out=c.getOutputStream()){out.write(data);}
            }
            int code=c.getResponseCode();
            ByteArrayOutputStream buf=new ByteArrayOutputStream();
            try(InputStream in=code>=400?c.getErrorStream():c.getInputStream()){
                if(in!=null){
                    byte[] chunk=new byte[16384];int n;
                    while((n=in.read(chunk))!=-1){
                        if(buf.size()+n>12*1024*1024) throw new IOException();
                        buf.write(chunk,0,n);
                    }
                }
            }
            JSONObject response=new JSONObject(buf.toString("UTF-8"));
            if(code<200||code>=300)throw new Rejected(code,response.optString("error","服务拒绝请求"));
            return response;
        }finally{c.disconnect();}
    }
    private static JSONObject valid(JSONObject data) throws Exception {
        if(!Station.VERSION.equals(data.optString("mapVersion")))throw new Rejected(409,"地图版本不一致，请检查联调服务");
        if(!"DEMO".equals(data.optString("source")))throw new Rejected(409,"只支持本机演示数据");
        if(!fixedRoute(data))throw new Rejected(409,"请启动 1.2.0 配套道路联调服务");
        for(String field:new String[]{"plan","cars","orders","visits"}) data.getJSONArray(field);
        if(data.getJSONArray("cars").length()!=3||!data.has("version")||
            !data.getString("status").matches("READY|RUNNING|PAUSED|ENDED"))throw new IOException();
        java.util.Set<String> cars=new java.util.HashSet<>();
        for(int i=0;i<3;i++){
            String id=data.getJSONArray("cars").getJSONObject(i).getString("id");
            if(!id.matches("V02|V07|V10")||!cars.add(id)) throw new IOException();
        }
        for(int i=0;i<data.getJSONArray("plan").length();i++)
            if(Station.parse(data.getJSONArray("plan").getJSONObject(i).getString("mirrorId"))<0)throw new IOException();
        return data;
    }
    void poll(){send(null,null,null);}
    void send(String action,JSONArray plan,JSONObject current){
        if(closed)return;
        if(action==null&&busy)return;
        final long ticket=action==null?epoch:beginWrite();
        busy=true;
        final String planString=plan==null?null:plan.toString();
        final String run=current==null?"":current.optString("runId");
        final long version=current==null?0:current.optLong("version");
        executor.execute(()->{
            JSONObject answer=null;String message=null;boolean error=false;
            try{
                String pending=prefs.getString("pending","");
                if(!pending.isEmpty()){
                    try{
                        JSONObject receipt=exchange("GET","/requests/"+pending,null);
                        if(!"APPLIED".equals(receipt.optString("status"))) throw new IOException();
                        message="上次操作已确认";
                    }catch(Rejected ex){
                        if(ex.code!=404)throw ex;
                        message="上次操作结果未知，请核对最新状态。未重发";error=true;
                    }
                    prefs.edit().remove("pending").commit();
                    if(action!=null){message="已刷新，请核对状态再操作";error=true;}
                }
                if(action==null||!pending.isEmpty()){
                    answer=valid(exchange("GET","/station/snapshot",null));
                }else{
                    String req=UUID.randomUUID().toString();
                    JSONObject body=new JSONObject().put("requestId",req).put("version",version);
                    String method="POST",path;
                    if(planString!=null){
                        method="PUT";path="/plans/default";
                        body.put("mapVersion",Station.VERSION).put("plan",new JSONArray(planString));
                    }else if("START".equals(action)){
                        path="/patrol-runs";
                    }else{
                        String id=run.matches("[A-Za-z0-9_-]+")?run:"current";
                        path="/patrol-runs/"+id+"/actions";
                        body.put("action",action);
                    }
                    if(!prefs.edit().putString("pending",req).commit()) throw new IOException();
                    answer=valid(exchange(method,path,body));
                    prefs.edit().remove("pending").commit();
                    message=planString==null?"操作已确认":"路线已保存";
                }
            }catch(Rejected ex){
                if(ex.code>=400&&ex.code<500)prefs.edit().remove("pending").commit();
                error=true;message=ex.getMessage();
            }catch(Exception ex){error=true;message=action==null?"未连接大屏服务":"结果未确认，重连后核对，操作不会自动重发";}
            final JSONObject result=answer;final String note=message;final boolean failed=error;
            main.post(()->{
                if(closed||ticket!=epoch)return;
                busy=false;listener.result(result,note,failed);
            });
        });
    }

    /** Human confirmation for a failed repair order. The same pending receipt protects retries. */
    void actOnOrder(String orderId,String action,JSONObject current){
        if(closed)return;
        if(orderId==null||!orderId.matches("[A-Za-z0-9._:-]{1,128}")){
            main.post(()->listener.result(null,"工单号无效",true));return;
        }
        final long ticket=beginWrite();
        final long version=current==null?0:current.optLong("version");
        executor.execute(()->{
            JSONObject answer=null;String message=null;boolean error=false;
            try{
                String pending=prefs.getString("pending","");
                if(!pending.isEmpty()){
                    try{
                        JSONObject receipt=exchange("GET","/requests/"+pending,null);
                        if(!"APPLIED".equals(receipt.optString("status"))) throw new IOException();
                        message="上次操作已确认";
                    }catch(Rejected ex){
                        if(ex.code!=404)throw ex;
                        message="上次操作结果未知，请核对最新状态。未重发";error=true;
                    }
                    prefs.edit().remove("pending").commit();
                    message="已刷新，请核对状态再操作";error=true;
                }
                if(!pending.isEmpty()){
                    answer=valid(exchange("GET","/station/snapshot",null));
                }else{
                    String req=UUID.randomUUID().toString();
                    JSONObject body=new JSONObject().put("requestId",req).put("version",version)
                            .put("action",action).put("orderId",orderId);
                    if(!prefs.edit().putString("pending",req).commit()) throw new IOException();
                    answer=valid(exchange("POST","/orders/"+orderId+"/actions",body));
                    prefs.edit().remove("pending").commit();
                    message="人工已查看并确认，工单按人工处置结单";
                }
            }catch(Rejected ex){
                if(ex.code>=400&&ex.code<500)prefs.edit().remove("pending").commit();
                error=true;message=ex.getMessage();
            }catch(Exception ex){error=true;message="人工确认结果未确认，请重连后核对";}
            final JSONObject result=answer;final String note=message;final boolean failed=error;
            main.post(()->{
                if(closed||ticket!=epoch)return;
                busy=false;listener.result(result,note,failed);
            });
        });
    }

    /** Choose the one zone for the next enhanced patrol run. */
    void selectZone(String zoneId,JSONObject current){
        if(closed)return;
        if(zoneId==null||!zoneId.matches("[A-E]")){
            main.post(()->listener.result(null,"片区编号无效",true));return;
        }
        final long ticket=beginWrite();
        final long version=current==null?0:current.optLong("version");
        executor.execute(()->{
            JSONObject answer=null;String message=null;boolean error=false;
            try{
                String pending=prefs.getString("pending","");
                if(!pending.isEmpty()){
                    try{
                        JSONObject receipt=exchange("GET","/requests/"+pending,null);
                        if(!"APPLIED".equals(receipt.optString("status"))) throw new IOException();
                        message="上次操作已确认";
                    }catch(Rejected ex){
                        if(ex.code!=404)throw ex;
                        message="上次操作结果未知，请核对最新状态。未重发";error=true;
                    }
                    prefs.edit().remove("pending").commit();
                    message="已刷新，请核对状态再操作";error=true;
                }
                if(!pending.isEmpty()){
                    answer=valid(exchange("GET","/station/snapshot",null));
                }else{
                    String req=UUID.randomUUID().toString();
                    JSONObject body=new JSONObject().put("requestId",req).put("version",version)
                            .put("action","SELECT_ZONE").put("zoneId",zoneId);
                    if(!prefs.edit().putString("pending",req).commit()) throw new IOException();
                    answer=valid(exchange("POST","/zones/"+zoneId+"/select",body));
                    prefs.edit().remove("pending").commit();
                    message="片区已选择，启动后只巡检该区域";
                }
            }catch(Rejected ex){
                if(ex.code>=400&&ex.code<500)prefs.edit().remove("pending").commit();
                error=true;message=ex.getMessage();
            }catch(Exception ex){error=true;message="片区选择未确认，请重连后核对";}
            final JSONObject result=answer;final String note=message;final boolean failed=error;
            main.post(()->{
                if(closed||ticket!=epoch)return;
                busy=false;listener.result(result,note,failed);
            });
        });
    }

    /** Switch 02 or 10 between holding the fixed point and accepting work. */
    void setVehicleMode(String vehicleId,String mode,JSONObject current){
        if(closed)return;
        if(vehicleId==null||!vehicleId.matches("V02|V10")||mode==null||!mode.matches("STANDBY|WORK")){
            main.post(()->listener.result(null,"车辆模式参数无效",true));return;
        }
        final long ticket=beginWrite();
        final long version=current==null?0:current.optLong("version");
        executor.execute(()->{
            JSONObject answer=null;String message=null;boolean error=false;
            try{
                String pending=prefs.getString("pending","");
                if(!pending.isEmpty()){
                    try{
                        JSONObject receipt=exchange("GET","/requests/"+pending,null);
                        if(!"APPLIED".equals(receipt.optString("status"))) throw new IOException();
                        message="上次操作已确认";
                    }catch(Rejected ex){
                        if(ex.code!=404)throw ex;
                        message="上次操作结果未知，请核对最新状态。未重发";error=true;
                    }
                    prefs.edit().remove("pending").commit();
                    message="已刷新，请核对状态再操作";error=true;
                }
                if(!pending.isEmpty()){
                    answer=valid(exchange("GET","/station/snapshot",null));
                }else{
                    String req=UUID.randomUUID().toString();
                    JSONObject body=new JSONObject().put("requestId",req).put("version",version)
                            .put("driveMode",mode).put("vehicleId",vehicleId);
                    if(!prefs.edit().putString("pending",req).commit()) throw new IOException();
                    answer=valid(exchange("POST","/vehicles/"+vehicleId+"/mode",body));
                    prefs.edit().remove("pending").commit();
                    message="WORK".equals(mode)?"已切换为工作，有工单立即出发":"已切换为待命，留在或返回固定点";
                }
            }catch(Rejected ex){
                if(ex.code>=400&&ex.code<500)prefs.edit().remove("pending").commit();
                error=true;message=ex.getMessage();
            }catch(Exception ex){error=true;message="车辆模式切换未确认，请重连后核对";}
            final JSONObject result=answer;final String note=message;final boolean failed=error;
            main.post(()->{
                if(closed||ticket!=epoch)return;
                busy=false;listener.result(result,note,failed);
            });
        });
    }
}
