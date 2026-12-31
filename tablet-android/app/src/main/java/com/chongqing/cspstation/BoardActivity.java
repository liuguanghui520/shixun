package com.chongqing.cspstation;

import android.app.Activity;
import android.os.*;
import android.widget.*;
import java.io.*;
import java.net.*;
import java.util.concurrent.*;
import java.util.Map;
import org.json.JSONObject;
import static com.chongqing.cspstation.Views.*;

/** A separate foreground-only window. Never connects to 5220 or to the command API. */
public final class BoardActivity extends Activity {
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService reader=Executors.newSingleThreadExecutor();
    private TextView state,details;
    private int generation;
    private long stamp;
    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        Views v=new Views(this);
        LinearLayout root=v.col();root.setBackgroundColor(BG);v.pad(root,16,18);
        TextView back=v.button("‹  返回演示",false,x->finish());root.addView(back,v.lp(W,W));
        v.gap(root,16);root.addView(v.text("实板车况 · 只读",23,DARK,true));
        v.gap(root,6);root.addView(v.text("仅从电脑 5233 读取设备反馈，独立于演示工单。",13,MUTED,false));
        v.gap(root,16);LinearLayout c=v.card();c.addView(v.text("02  维修车",18,INK,true));
        v.gap(c,8);state=v.text("",15,AMBER,true);c.addView(state);
        v.gap(c,10);details=v.text("",15,INK,false);details.setLineSpacing(v.d(7),1);c.addView(details);
        root.addView(c);v.gap(root,12);
        LinearLayout rest=v.card();rest.addView(v.text("07  巡检车       尚未接入",15,MUTED,true));
        v.gap(rest,14);rest.addView(v.text("10  清洗车       尚未接入",15,MUTED,true));
        root.addView(rest);v.gap(root,14);
        TextView help=v.text("使用原实板看板的 5233 只读接口。请先确认电脑看板已运行，接好 USB 转发并同步两端时钟。超过 6 秒的上报自动隐藏。此页不发送指令，也不会生成或关闭工单。",13,MUTED,false);
        help.setLineSpacing(v.d(4),1);root.addView(help);setContentView(v.scroll(root));
    }
    private void clear(String hint){
        stamp=0;state.setTextColor(AMBER);state.setText(hint);details.setText("暂无有效读数");
    }
    private void show(BoardData result){
        if(result==null){clear("未连接 5233 只读看板");return;}
        if(result.at==0){clear(result.message);return;}
        stamp=result.at;
        state.setText(result.message+"  ·  "+clock(stamp));state.setTextColor(TEAL);
        StringBuilder text=new StringBuilder();
        for(Map.Entry<String,Integer> e:result.fields.entrySet()){
            if(text.length()>0)text.append('\n');
            text.append(e.getKey()).append("    ").append(e.getValue());
        }
        details.setText(text);
        ui.postDelayed(()->{if(stamp==result.at)clear("反馈已过期");},Math.max(0,stamp+BoardData.TTL-System.currentTimeMillis()));
    }
    private void query(int epoch){
        reader.execute(()->{
            BoardData data=null;
            HttpURLConnection c=null;
            try{
                c=(HttpURLConnection)new URL("http://127.0.0.1:5233/api/state").openConnection(Proxy.NO_PROXY);
                c.setUseCaches(false);c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(1800);c.setReadTimeout(2000);
                c.setRequestProperty("Accept","application/json");
                if(c.getResponseCode()!=200)throw new IOException();
                try(InputStream in=c.getInputStream(); ByteArrayOutputStream bytes=new ByteArrayOutputStream()){
                    byte[] buf=new byte[4096];int n;
                    while((n=in.read(buf))!=-1){
                        if(bytes.size()+n>131072)throw new IOException();
                        bytes.write(buf,0,n);
                    }
                    data=BoardData.parse(new JSONObject(bytes.toString("UTF-8")),System.currentTimeMillis());
                }
            }catch(Exception ignored){}finally{if(c!=null)c.disconnect();}
            BoardData result=data;
            ui.post(()->{if(epoch==generation){show(result);ui.postDelayed(()->query(epoch),1700);}});
        });
    }
    @Override protected void onStart(){super.onStart();clear("正在读取 5233 只读看板");query(++generation);}
    @Override protected void onStop(){generation++;ui.removeCallbacksAndMessages(null);clear("已停止读取");super.onStop();}
    @Override protected void onDestroy(){reader.shutdownNow();super.onDestroy();}
}
