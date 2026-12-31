package com.chongqing.cspstation;

import android.app.Activity;
import android.os.*;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.*;
import java.nio.charset.StandardCharsets;
import java.util.UUID;
import java.util.concurrent.*;
import java.util.concurrent.atomic.AtomicLong;
import org.json.JSONObject;
import static com.chongqing.cspstation.Views.*;

/** Separate USB session. No access to Station, patrol data, cloud accounts or demo commands. */
public final class ManualActivity extends Activity {
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService normal=Executors.newSingleThreadExecutor(), safety=Executors.newSingleThreadExecutor();
    private static final AtomicLong sequence=new AtomicLong();
    private static final String client=UUID.randomUUID().toString().replace("-","");
    private Views v;
    private EditText pin;
    private TextView status,board,link,verify,enable,arm,stop,off,confirm;
    private final TextView[] cars=new TextView[3],moves=new TextView[4];
    private String car="",stage="idle",nonce="",code="";
    private boolean live,connected,pressed,polling,writing,stopping,issued,confirmed;
    private long epoch,validUntil;
    private static final String[] ids={"07","10","02"};
    private final Runnable poll=new Runnable(){
        public void run(){
            if(!live||!connected)return;
            if(!writing&&!pressed&&!polling&&!stopping)send("state");
            ui.postDelayed(this,300);
        }
    };
    private void row(LinearLayout parent, TextView... cells){
        LinearLayout r=v.row();
        for(TextView t:cells){
            if(r.getChildCount()>0)v.gap(r,6);
            r.addView(t,v.grow());
        }
        parent.addView(r,v.lp(M,W));v.gap(parent,8);
    }
    private void allow(TextView t,boolean yes){t.setEnabled(yes);t.setAlpha(yes?1f:.48f);}
    private void update(){
        boolean ok=live&&connected&&!writing&&!stopping&&!pressed;
        boolean idle=stage.equals("idle");
        for(int i=0;i<3;i++){
            boolean chosen=ids[i].equals(car);
            cars[i].setBackground(v.bg(chosen?TEAL:SOFT,10));cars[i].setTextColor(chosen?WHITE:TEAL);
            allow(cars[i],idle&&!issued&&!writing&&!stopping);
        }
        allow(link,!car.isEmpty()&&!writing&&!stopping&&idle&&!issued);
        allow(verify,ok&&idle);allow(enable,ok&&stage.equals("verified"));
        allow(arm,ok&&(stage.equals("enabled")&&confirmed||car.equals("02")&&stage.equals("verified")));
        for(TextView t:moves)allow(t,pressed||ok&&stage.equals("armed")&&confirmed);
        allow(stop,!code.isEmpty()&&!stopping);allow(off,!code.isEmpty()&&!stopping);
        confirm.setVisibility(!car.equals("02")&&stage.equals("stopped")?View.VISIBLE:View.GONE);
        allow(confirm,ok);
        pin.setEnabled(idle&&!issued&&!writing);
    }
    @Override public void onCreate(Bundle bundle){
        super.onCreate(bundle);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE|WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        v=new Views(this);
        LinearLayout body=v.col();v.pad(body,15,12);body.setBackgroundColor(BG);
        TextView title=v.text("台架手动控制",21,DARK,true);
        row(body,title,v.button("退出控制",false,x->finish()));
        TextView warning=v.text("实车入口  ·  仅限固定架空台架，现场须能立即断动力。禁止人员接近车轮。",14,RED,true);
        body.addView(warning);v.gap(body,10);
        LinearLayout panels=getResources().getConfiguration().screenWidthDp>=700?v.row():v.col();
        LinearLayout setup=v.card(),drive=v.card();
        boolean wide=panels.getOrientation()==LinearLayout.HORIZONTAL;
        panels.addView(setup,wide?v.grow():v.lp(M,W));
        if(wide)v.gap(panels,12);else v.gap(panels,8);
        panels.addView(drive,wide?v.grow():v.lp(M,W));
        body.addView(panels);
        String[] names={"07 巡检","10 清洗","02 维修"};
        for(int i=0;i<3;i++){
            final int which=i;
            cars[i]=v.button(names[i],false,x->{
                if(!stage.equals("idle")||issued)return;
                epoch++;connected=false;polling=false;car=ids[which];code=nonce="";
                status.setText(car+" 号 · 请配对并核验");
                board.setText(car.equals("02")?"固定 16% · 主板输出不能证明车轮转动":
                    car.equals("10")?"核验会发送非动力座舱探测，不能验证轮速":"只接受 07 V1 待命反馈");
                update();
            });
        }
        row(setup,cars);
        pin=new EditText(this);pin.setSingleLine();pin.setSaveEnabled(false);
        pin.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD);
        pin.setHint("电脑显示的 16 位配对码");pin.setTextSize(15);
        setup.addView(pin,v.lp(M,50));
        link=v.button("配对",true,x->{
            String raw=pin.getText().toString().trim().toUpperCase(java.util.Locale.ROOT);
            if(!raw.matches("[A-F0-9]{16}")){pin.setError("请输入本次手动网关配对码");return;}
            code=raw;epoch++;polling=false;connected=false;send("state");
        });
        verify=v.button("核验所选车",false,x->send("verify"));
        row(setup,link,verify);
        status=v.text("选择车号后输入手动网关配对码",15,DARK,true);setup.addView(status);
        v.gap(setup,8);board=v.text("尚无板端反馈",14,MUTED,false);setup.addView(board);
        v.gap(setup,8);setup.addView(v.text("现场结果须人工确认。未确认停车时请立即使用现场断动力装置。",13,RED,true));
        enable=v.button("手动启用",false,x->send("enable"));
        arm=v.button("授权一次",false,x->send("arm"));
        row(drive,enable,arm);
        drive.addView(v.text("按住仅点动一次，松手请求停车。07、10 转向会同时前进。",13,INK,false));
        v.gap(drive,8);
        String[] directions={"forward","back","left","right"},labels={"前进","后退","向左","向右"};
        for(int i=0;i<4;i++){
            final String direction=directions[i];
            TextView t=moves[i]=v.button(labels[i],true,null);
            t.setMinHeight(v.d(55));t.setFilterTouchesWhenObscured(true);
            t.setOnTouchListener((view,event)->{
                int a=event.getActionMasked();
                if(a==MotionEvent.ACTION_DOWN){
                    if(!pressed&&confirmed&&stage.equals("armed")&&connected&&!writing&&!stopping){
                        view.getParent().requestDisallowInterceptTouchEvent(true);
                        pressed=true;send(direction);
                    }
                }else if(a==MotionEvent.ACTION_UP||a==MotionEvent.ACTION_CANCEL||
                    a==MotionEvent.ACTION_POINTER_DOWN||event.getX()<0||event.getX()>view.getWidth()
                    ||event.getY()<0||event.getY()>view.getHeight()){
                    if(pressed)halt("stop");
                }
                return true;
            });
        }
        row(drive,moves[0],moves[1]);row(drive,moves[2],moves[3]);
        stop=v.button("停止点动",true,x->halt("stop"));stop.setBackground(v.bg(RED,12));
        off=v.button("停用车辆",false,x->halt("off"));off.setTextColor(RED);
        row(drive,stop,off);
        confirm=v.button("我已现场确认车轮停稳",false,x->send("confirm"));
        drive.addView(confirm,v.lp(M,W));
        drive.addView(v.text("02 停止点动后还要点「停用车辆」，等待停用与输出归零。07、10 停车时同时提交关闭引擎。",13,MUTED,false));
        setContentView(v.scroll(body));update();
    }
    private void halt(String action){
        pressed=false;
        if(code.isEmpty()||stopping)return;
        send(action);
    }
    private void send(String action){
        final boolean read=action.equals("state"),brake=action.equals("stop")||action.equals("off");
        if(!brake&&!read&&(!connected||writing||stopping||SystemClock.elapsedRealtime()>=validUntil)){
            pressed=false;status.setText("状态已过期，请刷新后再操作");return;
        }
        if(brake){stopping=true;epoch++;writing=polling=false;connected=false;}
        else if(read)polling=true;
        else{writing=true;issued=true;epoch++;polling=false;}
        final long ticket=epoch,seq=sequence.incrementAndGet();
        final String id=car,key=code,challenge=nonce;
        if(!read){status.setText(brake?"停车请求中，等待核对":"请求处理中，未确认");nonce="";}
        update();
        (brake?safety:normal).execute(()->{
            JSONObject result=null;
            try{
                JSONObject req=new JSONObject().put("client",client).put("seq",seq).put("car",id)
                    .put("action",action).put("nonce",challenge);
                result=post(req,key);
            }catch(Exception ignored){}
            final JSONObject response=result;
            ui.post(()->{
                if(ticket!=epoch||isDestroyed())return;
                if(read)polling=false;else if(brake)stopping=false;else writing=false;
                if(response==null||response.optLong("seq")!=seq||!id.equals(response.optString("car"))){
                    boolean needStop=!brake&&(pressed||stage.equals("armed")||stage.equals("enabled")||
                        action.equals("arm")||action.equals("enable"));
                    connected=false;pressed=false;
                    status.setText(response==null?"通信中断，结果未知。请现场核对":response.optString("error","回执异常"));
                    board.setText("未确认，请检查台架与网关");
                    if(!needStop&&!brake&&stage.equals("idle"))issued=false;
                    if(needStop)halt("stop");
                    else if(!brake&&issued&&live){ui.postDelayed(()->{if(live&&ticket==epoch&&!connected)send("state");},900);}
                    update();return;
                }
                stage=response.optString("stage");nonce=response.optString("nonce");
                confirmed=response.optBoolean("confirmed",false);
                validUntil=SystemClock.elapsedRealtime()+720;
                connected=true;issued=!stage.equals("idle");
                String label=stage.equals("armed")?"已申请单次授权":stage.equals("enabled")?"启用请求已提交":
                    stage.equals("moving")?"点动中":stage.equals("fault")?"请现场断动力":stage.equals("verified")?"已核验":
                    stage.equals("stopped")?(id.equals("02")?"请停用并核对":"请核对是否停稳"):"已配对";
                status.setText(id+" 号 · "+label+"\n"+response.optString("note"));
                board.setText(response.optString("feedback"));
                ui.removeCallbacks(poll);
                if(live)ui.postDelayed(poll,300);
                update();
            });
        });
    }
    private static JSONObject post(JSONObject q,String key)throws Exception{
        HttpURLConnection c=(HttpURLConnection)new URL("http://127.0.0.1:5291/manual").openConnection(Proxy.NO_PROXY);
        try{
            c.setInstanceFollowRedirects(false);c.setUseCaches(false);c.setConnectTimeout(650);c.setReadTimeout(3800);
            c.setRequestMethod("POST");c.setDoOutput(true);c.setRequestProperty("Authorization","Bearer "+key);
            c.setRequestProperty("Content-Type","application/json");c.setRequestProperty("Connection","close");
            byte[] bytes=q.toString().getBytes(StandardCharsets.UTF_8);
            c.setFixedLengthStreamingMode(bytes.length);
            try(OutputStream os=c.getOutputStream()){os.write(bytes);}
            int status=c.getResponseCode();
            try(InputStream in=status==200?c.getInputStream():c.getErrorStream()){
                ByteArrayOutputStream b=new ByteArrayOutputStream();byte[] chunk=new byte[512];int n;
                while((n=in.read(chunk))!=-1){if(b.size()+n>4096)throw new IOException();b.write(chunk,0,n);}
                return new JSONObject(b.toString("UTF-8"));
            }
        }finally{c.disconnect();}
    }
    private void leave(){
        ui.removeCallbacks(poll);
        if(issued||pressed||writing)halt("stop");
    }
    @Override protected void onResume(){super.onResume();live=true;update();if(!code.isEmpty()&&!stopping)send("state");}
    @Override public void onWindowFocusChanged(boolean focus){super.onWindowFocusChanged(focus);if(!focus&&issued)leave();}
    @Override protected void onPause(){live=false;leave();super.onPause();}
    @Override protected void onDestroy(){ui.removeCallbacksAndMessages(null);normal.shutdownNow();safety.shutdown();super.onDestroy();}
}
