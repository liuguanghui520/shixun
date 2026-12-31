package com.chongqing.cspstation;

import android.app.Activity;
import android.os.*;
import android.widget.*;
import java.io.*;
import java.net.*;
import java.util.concurrent.*;
import org.json.*;
import static com.chongqing.cspstation.Views.*;

/** A foreground, GET-only panel. No device credentials or order transitions. */
public final class VehicleActivity extends Activity {
    final Handler ui=new Handler(Looper.getMainLooper());
    final ExecutorService executor=Executors.newSingleThreadExecutor();
    final TextView[] state=new TextView[2], values=new TextView[2];
    final String[] ids={"V02","V10"}, services={"RepairCar","CleanVehicle"};
    final String[][] labels={{"车辆已启用","急停标志","运动标志","任务标志","工单号","CAN 在线","设备温度 ℃","风扇输出"},
                             {"作业模式","水泵","滚刷","臂态","滚刷 rpm","水位 %","水压 MPa","清洁剂 %"}};
    int epoch;
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        Views v=new Views(this);
        LinearLayout root=v.col();root.setBackgroundColor(BG);v.pad(root,16,14);
        root.addView(v.button("‹  返回",false,x->finish()),v.lp(W,W));
        v.gap(root,12); root.addView(v.text("华为云实车状态",23,DARK,true));
        v.gap(root,4);root.addView(v.text("只读 · 上报时间为北京时间 · 与虚拟巡检、演示工单分开",13,MUTED,false));
        for(int i=0;i<2;i++){
            LinearLayout c=v.card(); v.gap(root,10);root.addView(c);
            c.addView(v.text(i==0?"02    维修车":"10    清洗车",18,INK,true));
            v.gap(c,6);state[i]=v.text("等待读取",14,AMBER,true);c.addView(state[i]);
            v.gap(c,6);values[i]=v.text("",15,INK,false);values[i].setLineSpacing(v.d(5),1);c.addView(values[i]);
        }
        v.gap(root,10); root.addView(v.text("设备上报超过 6 秒会隐藏数值。无读数时请检查电脑双车授权窗口、USB 5286 转发与车端热点。",13,MUTED,false));
        setContentView(v.scroll(root));
    }
    private void clear(int i,String why){
        state[i].setTextColor(AMBER);state[i].setText(why);values[i].setText("暂无有效读数");
    }
    private void render(JSONObject data,int gen){
        long now=System.currentTimeMillis();
        for(int i=0;i<2;i++){
            final int index=i;
            if(data==null){clear(i,"未连接电脑 5286 车况服务");continue;}
            try {
                if(!"IoTDA".equals(data.getString("source"))||!data.getBoolean("readOnly"))throw new JSONException("source");
                long server=data.getLong("now");
                if(Math.abs(now-server)>6000){clear(i,"请同步平板与电脑时钟");continue;}
                JSONArray rows=data.getJSONArray("rows");
                JSONObject row=rows.getJSONObject(i);
                if(rows.length()!=2||!ids[i].equals(row.getString("id"))||!services[i].equals(row.getString("service")))throw new JSONException("binding");
                long stamp=row.getLong("at");
                java.text.SimpleDateFormat fmt=new java.text.SimpleDateFormat("MM-dd HH:mm:ss",java.util.Locale.CHINA);
                fmt.setTimeZone(java.util.TimeZone.getTimeZone("Asia/Shanghai"));
                String at=stamp>0?"  ·  "+fmt.format(new java.util.Date(stamp)):"";
                if(!row.getBoolean("fresh")){clear(i,row.optString("message")+at);continue;}
                if(stamp<=0||stamp>server||server-stamp>6000||now-stamp>6000){clear(i,"上报过期"+at);continue;}
                JSONObject f=row.getJSONObject("fields");StringBuilder text=new StringBuilder();
                int count=0;
                for(String k:labels[i])if(f.has(k)&&!f.isNull(k)){
                    if(count>0)text.append(count%2==0?"\n":"        ");
                    text.append(k).append("  ").append(f.getString(k)); count++;
                }
                if(count==0){clear(i,"无有效属性");continue;}
                state[i].setText("上报有效"+at);state[i].setTextColor(BLUE);values[i].setText(text);
                values[i].setTag(stamp);
                ui.postDelayed(()->{if(epoch==gen&&Long.valueOf(stamp).equals(values[index].getTag()))clear(index,"上报过期"+at);},
                   Math.max(0,stamp+6000-Math.max(now,server)));
            }catch(Exception bad){clear(i,"车况数据不匹配");}
        }
    }
    private void query(int gen){
        executor.execute(()->{
            HttpURLConnection c=null;JSONObject data=null;
            try {
                c=(HttpURLConnection)new URL("http://127.0.0.1:5286/station/vehicles").openConnection(Proxy.NO_PROXY);
                c.setUseCaches(false);c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(1600);c.setReadTimeout(1800);
                if(c.getResponseCode()!=200)throw new IOException();
                try(InputStream in=c.getInputStream();ByteArrayOutputStream out=new ByteArrayOutputStream()){
                    byte[] buf=new byte[2048];int n;
                    while((n=in.read(buf))!=-1){if(n+out.size()>16384)throw new IOException();out.write(buf,0,n);}
                    data=new JSONObject(out.toString("UTF-8"));
                }
            }catch(Exception ignored){}finally{if(c!=null)c.disconnect();}
            JSONObject result=data;
            ui.post(()->{if(gen==epoch){render(result,gen);ui.postDelayed(()->query(gen),1300);}});
        });
    }
    @Override protected void onStart(){super.onStart();query(++epoch);}
    @Override protected void onStop(){epoch++;ui.removeCallbacksAndMessages(null);for(int i=0;i<2;i++)clear(i,"读取已暂停");super.onStop();}
    @Override protected void onDestroy(){executor.shutdownNow();super.onDestroy();}
}
