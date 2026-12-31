package com.chongqing.cspstation;

import java.io.*;
import java.net.*;
import java.time.Instant;
import java.nio.charset.StandardCharsets;
import java.util.function.BooleanSupplier;
import javax.net.ssl.HttpsURLConnection;
import org.json.*;

final class IoTCloud implements DriveControl.Transport {
    private static final String HOST="6ca531573a.st1.iotda-app.cn-north-4.myhuaweicloud.com";
    private static final String IAM="https://iam.cn-north-4.myhuaweicloud.com/v3/auth/tokens";
    private final String project,instance;
    private final JSONObject ids,auth;
    private volatile String token;
    private long refreshAt, retryAt;

    static JSONObject obj(Object... values) throws JSONException {
        JSONObject o=new JSONObject();
        for(int i=0;i<values.length;i+=2)o.put((String)values[i],values[i+1]);
        return o;
    }

    IoTCloud(JSONObject cfg) throws Exception {
        ids=cfg;
        project=cfg.getString("PROJECT");
        instance=cfg.getString("INSTANCE");
        JSONObject iam=cfg.getJSONObject("iam");
        if(!HOST.equals(cfg.getString("host"))||!"cn-north-4".equals(iam.getString("region"))
                ||!project.matches("[a-fA-F0-9]{32}")||!instance.matches("[a-zA-Z0-9_-]{0,128}"))
            throw new IOException();
        for(String id:DriveControl.IDS)if(!cfg.getString(id).matches("[A-Za-z0-9_-]{1,100}_CSP"+id.substring(1)+"Bridge01"))
            throw new IOException();
        JSONObject user=obj("domain",obj("name",iam.getString("domain")),"name",iam.getString("user"),
                "password",iam.getString("password"));
        auth=obj("auth",obj("identity",obj("methods",new JSONArray().put("password"),"password",obj("user",user)),
                "scope",obj("project",obj("id",project))));
    }

    static final class Failure extends IOException {
        Failure(String message){super(message);}
    }

    private HttpsURLConnection open(String url,int timeout) throws Exception {
        HttpsURLConnection c=(HttpsURLConnection)new URL(url).openConnection(Proxy.NO_PROXY);
        c.setInstanceFollowRedirects(false);
        c.setUseCaches(false);
        c.setConnectTimeout(timeout);
        c.setReadTimeout(timeout);
        c.setRequestProperty("Accept","application/json");
        return c;
    }

    private void post(HttpsURLConnection c, JSONObject doc, BooleanSupplier valid) throws Exception {
        byte[] data=doc.toString().getBytes(StandardCharsets.UTF_8);
        c.setRequestMethod("POST");
        c.setDoOutput(true);
        c.setFixedLengthStreamingMode(data.length);
        c.setRequestProperty("Content-Type","application/json");
        try(OutputStream out=c.getOutputStream()){
            if(!valid.getAsBoolean())throw new IOException();
            out.write(data);
        }
    }

    private JSONObject read(HttpsURLConnection c) throws Exception {
        try(InputStream in=c.getInputStream()){
            ByteArrayOutputStream buf=new ByteArrayOutputStream();
            byte[] b=new byte[4096];
            for(int n;(n=in.read(b))!=-1;){
                if(buf.size()+n>1024*1024)throw new IOException();
                buf.write(b,0,n);
            }
            return new JSONObject(buf.toString("UTF-8"));
        }
    }

    private synchronized String session() throws Exception {
        long now=System.currentTimeMillis();
        if(token!=null&&now<refreshAt)return token;
        if(now<retryAt)throw new Failure("IAM 等待重连");
        retryAt=now+10000;
        HttpsURLConnection c=open(IAM,7000);
        try{
            post(c,auth,()->true);
            int code=c.getResponseCode();
            if(code!=201){
                if(code==401||code==403)retryAt=now+60000;
                throw new Failure("IAM 登录失败 "+code);
            }
            String issued=c.getHeaderField("X-Subject-Token");
            JSONObject t=read(c).getJSONObject("token");
            long expiry=Instant.parse(t.getString("expires_at")).toEpochMilli();
            if(issued==null||issued.isEmpty()||!project.equals(t.getJSONObject("project").getString("id"))
                    ||expiry<now+10000)throw new Failure("IAM 令牌或系统时间异常");
            refreshAt=expiry-Math.min(300000,(expiry-now)/2);
            retryAt=0;
            return token=issued;
        }finally{c.disconnect();}
    }

    private static final class Reply {
        final JSONObject data;
        final long requested, date;
        Reply(JSONObject data,long requested,long date){
            this.data=data;this.requested=requested;this.date=date;
        }
    }

    private Reply exchange(String car,String path,JSONObject body,BooleanSupplier valid) throws Exception {
        String current=session();
        if(!valid.getAsBoolean())throw new IOException();
        HttpsURLConnection c=open("https://"+HOST+"/v5/iot/"+project+"/devices/"+ids.getString(car)+path,
                body==null?3500:1600);
        try{
            c.setRequestProperty("X-Auth-Token",current);
            if(!instance.isEmpty())c.setRequestProperty("Instance-Id",instance);
            long requested=DriveControl.now();
            if(body!=null)post(c,body,valid);
            int code=c.getResponseCode();
            if(code==401){synchronized(this){if(current.equals(token))token=null;}}
            if(code==429)throw new Failure("云端限流 (429)");
            if(code!=200)throw new Failure("IoTDA HTTP "+code);
            JSONObject result=read(c);
            if(body==null&&!ids.getString(car).equals(result.optString("device_id")))throw new Failure("设备不匹配");
            return new Reply(result,requested,c.getDate());
        }finally{c.disconnect();}
    }

    public DriveControl.Sample sample(String car) throws Exception {
        Reply r=exchange(car,"/shadow",null,()->true);
        return DriveControl.parse(car,r.data.getJSONArray("shadow"),r.date,r.requested);
    }

    public String device(String car) throws Exception {
        return exchange(car,"",null,()->true).data.optString("status");
    }

    public boolean send(String car,String cmd,JSONObject args,BooleanSupplier valid) throws Exception {
        String service=car.equals("V02")?"RepairCar":car.equals("V07")?"PatrolVehicle":"SmartCockpit";
        JSONObject reply=exchange(car,"/commands",obj("service_id",service,"command_name",cmd,"paras",args),valid)
                .data.getJSONObject("response");
        return reply.getInt("result_code")==0&&"success".equals(reply.getJSONObject("paras").optString("result"));
    }
}
