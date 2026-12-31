package com.chongqing.cspstation;

import android.app.*;
import android.content.*;
import android.os.*;
import android.view.*;
import android.widget.*;
import org.json.*;
import java.util.*;
import static com.chongqing.cspstation.Views.*;

public final class MainActivity extends Activity {
    final Handler handler=new Handler(Looper.getMainLooper());
    Views v;
    private SharedPreferences prefs;
    private DemoEngine engine;
    PatrolDrive drive;
    DashboardMap screen;
    private TextView driveBar;
    JSONObject data;
    boolean remote,online,wide,pending,visible;
    int page;
    private long nextRender;
    private FrameLayout body;
    private MonitorPage devices,environment;
    private final LinearLayout[] tabs=new LinearLayout[4];
    private final String[] tabNames={"总览","设备","环境","工单"};

    private OrdersPage orders;
    private ConsolePages console;
    private Planner planner;
    private Toast lastToast;
    private String focus="";
    private int fromOrders=0;

    @Override public void onCreate(Bundle saved) {
        super.onCreate(saved);
        v=new Views(this);
        drive=new PatrolDrive(this);
        wide=getResources().getConfiguration().screenWidthDp>=834 &&
                getResources().getConfiguration().screenWidthDp>getResources().getConfiguration().screenHeightDp;
        prefs=getSharedPreferences("station.v1",MODE_PRIVATE);
        try {Station.load(this);}catch(Exception ex){
            TextView err=v.text("镜位数据不可用，请重新安装完整应用。",17,RED,true);
            v.pad(err,24,24);setContentView(err);return;
        }
        engine=new DemoEngine(null);
        JSONObject savedPlan=read("physicalPlan");
        if(savedPlan!=null)engine.savePlan(savedPlan.optJSONArray("plan"));
        data=engine.snapshot();
        // Retain planning data only. Never restore a simulated run or dispatch.
        JSONObject cached=read("pc");
        if(savedPlan==null&&cached!=null&&Station.VERSION.equals(cached.optString("mapVersion"))
                &&"roads-v4".equals(cached.optString("workflow"))&&cached.optJSONArray("plan")!=null){
            try{
                for(String k:new String[]{"plan","zones","selectedZone","workflow","sectorId"})
                    if(cached.has(k))data.put(k,cached.opt(k));
                data.put("selectedZone",prefs.getString("zone",data.optString("selectedZone","A")));
            }catch(JSONException ignored){}
        }
        screen=new DashboardMap(this,prefs.getString("serverBase",""));
        shell();
        if(saved!=null) focus=saved.getString("focus","");
        show(saved==null?0:saved.getInt("tab",0));
    }

    JSONObject read(String key){
        try{String s=prefs.getString(key,"");return s.isEmpty()?null:new JSONObject(s);}catch(Exception ex){return null;}
    }
    void storeDraft(JSONArray list){
        String key=remote?"pcDraft":"draft";
        SharedPreferences.Editor e=prefs.edit();
        if(list==null)e.remove(key);else e.putString(key,obj("plan",list,"version",data.optLong("version")).toString());
        e.apply();
    }
    JSONObject readDraft(){return read(remote?"pcDraft":"draft");}
    private void shell(){
        LinearLayout rail=v.col();rail.setBackgroundColor(WHITE);v.pad(rail,8,12);
        int width=wide?88:72;
        ImageView logo=new ImageView(this);logo.setImageResource(R.drawable.ic_station);
        logo.setBackground(v.bg(DARK,11));logo.setClipToOutline(true);
        LinearLayout.LayoutParams brand=v.lp(44,44);brand.gravity=Gravity.CENTER_HORIZONTAL;
        rail.addView(logo,brand);v.gap(rail,24);
        LinearLayout root=v.col();root.setBackgroundColor(BG);
        driveBar=v.button("",true,x->{
            if(drive.driving()){
                drive.stop("平板停车");
            }else if(!drive.engaged()){drive.clear();}
        });
        driveBar.setFilterTouchesWhenObscured(true);
        root.addView(driveBar,v.lp(M,W));driveStatus();
        body=new FrameLayout(this);
        int[] icons={R.drawable.ic_overview,R.drawable.ic_devices,R.drawable.ic_weather,R.drawable.ic_orders};
        for(int i=0;i<tabs.length;i++){
            final int n=i;
            LinearLayout t=railItem(icons[i],tabNames[i]);
            t.setOnClickListener(x->{if(n==3&&orders!=null&&page==3)orders.back();show(n);});
            tabs[i]=t;rail.addView(t,v.lp(M,68));v.gap(rail,8);
        }
        rail.addView(new Space(this),v.fill());
        LinearLayout connection=railItem(R.drawable.ic_link,"连接");
        connection.setOnClickListener(x->chooseSource());rail.addView(connection,v.lp(M,68));
        LinearLayout frame=v.row();
        frame.addView(v.scroll(rail),v.lp(width,M));
        View divider=new View(this);divider.setBackgroundColor(BORDER);
        frame.addView(divider,new LinearLayout.LayoutParams(1,M));
        root.addView(body,v.fill());frame.addView(root,new LinearLayout.LayoutParams(0,M,1));
        setContentView(frame);
    }
    private LinearLayout railItem(int icon,String title){
        LinearLayout t=v.col();t.setGravity(Gravity.CENTER);
        t.addView(v.icon(icon,MUTED,0),v.lp(24,24));v.gap(t,4);
        TextView label=v.text(title,14,MUTED,true);
        label.setGravity(Gravity.CENTER);t.addView(label,v.lp(M,W));v.feedback(t,11);
        return t;
    }
    void driveStatus(){
        if(driveBar==null)return;
        driveBar.setVisibility(drive.message.isEmpty()?View.GONE:View.VISIBLE);
        driveBar.setBackground(v.bg(drive.engaged()?RED:DARK,0));
        driveBar.setText(drive.message+(drive.driving()?"     点击立即停车":drive.engaged()?"":"     关闭"));
    }
    void show(int n){
        int old=page;page=n;

        for(int i=0;i<tabs.length;i++){
            boolean on=i==(page==4?0:page);
            int tint=on?BLUE:MUTED;
            tabs[i].setBackground(v.bg(on?SOFT:0,11));
            ((ImageView)tabs[i].getChildAt(0)).setColorFilter(tint);
            ((TextView)tabs[i].getChildAt(2)).setTextColor(tint);
            tabs[i].setSelected(on);
        }
        if(console==null){
            console=new ConsolePages(this);
            if(!focus.isEmpty())console.locate(focus);
        }
        View content;
        if(n==3){
            if(old!=3)fromOrders=old;
            if(orders==null)orders=new OrdersPage(this);
            content=orders;
        }else if(n==4){
            if(planner==null)planner=new Planner(this);
            content=planner;
        }else if(n==1){
            if(devices==null)devices=new MonitorPage(this,false);
            content=devices.root;
        }else if(n==2){
            if(environment==null)environment=new MonitorPage(this,true);
            content=environment.root;
        }else content=console.root;
        if(content.getParent()!=body){
            body.removeAllViews();
            body.addView(content,new FrameLayout.LayoutParams(M,M));
        }
        render();
    }
    void locateAt(String id){focus=id;}
    void locateOrder(String id){show(0);console.locate(id);}
    void vehicle(String car){orders=null;show(3);orders.openVehicle(car);}
    void edit(String id){show(4);planner.select(id,true);}
    boolean enabled(){return !drive.engaged();}
    boolean active(){return drive.engaged();}
    boolean hasOpen(){
        JSONArray a=data.optJSONArray("orders");
        if(a!=null)for(int i=0;i<a.length();i++)if(!"已完成".equals(a.optJSONObject(i).optString("state")))return true;
        return false;
    }
    boolean canEdit(){return !active()&&!hasOpen()&&enabled()&&!"roads-v4".equals(data.optString("workflow"));}
    void refreshMap(){if(visible&&page==0&&console!=null)console.map.bind(data);}
    String warning(){return "华为云直连  ·  "+screen.status()+"  ·  "+screen.address();}
    private void render(){
        if(body==null)return;
        if(page==0)console.bind();
        if(page==1)devices.bind();
        if(page==2)environment.bind();
        if(page==3&&orders!=null)orders.bind();
        if(page==4&&planner!=null)planner.bind();
    }
    private final Runnable clockTick=new Runnable(){
        @Override public void run(){
            if(!visible||data==null)return;
            long now=SystemClock.elapsedRealtime();
            drive.refresh();
            screen.poll();console.tick(now);
            if(now>=nextRender){nextRender=now+700;render();}
            handler.postDelayed(this,110);
        }
    };
    void linkRoute(String car){console.link(car);}
    void saveRoute(JSONArray plan){
        if(!canEdit())return;
        String error=engine.savePlan(plan);
        if(error!=null){toast(error);return;}
        data=engine.snapshot();
        prefs.edit().putString("physicalPlan",obj("plan",plan).toString()).apply();
        storeDraft(null);planner=null;toast("规划路线已保存");show(0);
    }
    void selectZone(String zoneId){
        if(active())return;
        try{data.put("selectedZone",zoneId);}catch(JSONException ignored){return;}
        prefs.edit().putString("zone",zoneId).apply();render();
    }
    void setVehicleMode(String id,String mode){
        if("WORK".equals(mode)&&!active())drive.choose(id);
        else if("STANDBY".equals(mode)&&drive.driving())drive.stop("平板停车");
    }
    void chooseSource(){
        if(drive.engaged()){toast("请先停车并等待确认");return;}
        StringBuilder info=new StringBuilder(drive.source());
        for(String id:DriveControl.IDS)info.append("\n\n").append(name(id)).append("   ").append(drive.label(id));
        info.append("\n\n").append(screen.status()).append("  ").append(screen.address());
        new AlertDialog.Builder(this).setTitle("连接状态").setMessage(info)
                .setNeutralButton("设置大屏地址",(d,w)->editMap()).setPositiveButton("关闭",null).show();
    }
    private void editMap(){
        EditText input=new EditText(this);input.setSingleLine(true);
        input.setText(screen.address());input.setHint("192.168.1.20:5286");
        new AlertDialog.Builder(this).setTitle("大屏地址").setView(input)
                .setNegativeButton("取消",null).setPositiveButton("保存",(d,w)->{
                    try{
                        String base=DashboardMap.address(input.getText().toString());
                        prefs.edit().putString("serverBase",base).apply();
                        console.stopPreview();screen.close();screen=new DashboardMap(this,base);
                        data.remove("dashboardFleet");orders=null;show(page);
                    }catch(IllegalArgumentException e){toast(e.getMessage());}
                }).show();
    }
    void confirm(String t,String desc,String ok,Runnable action){
        new AlertDialog.Builder(this).setTitle(t).setMessage(desc).setNegativeButton("取消",null)
                .setPositiveButton(ok,(dlg,w)->action.run()).show();
    }
    void toast(String message){
        if(!visible&&isFinishing())return;
        if(lastToast!=null)lastToast.cancel();lastToast=Toast.makeText(this,message,Toast.LENGTH_SHORT);lastToast.show();
    }
    @Override public void onBackPressed(){
        if(page==3&&orders!=null&&orders.back())return;
        if(page==0&&console!=null&&console.back())return;
        if(page!=0){show(page==3&&fromOrders!=3?fromOrders:0);return;}
        super.onBackPressed();
    }
    @Override protected void onStart(){
        super.onStart();visible=true;
        if(data!=null){nextRender=0;render();handler.post(clockTick);}
    }
    @Override public void onWindowFocusChanged(boolean focus){
        super.onWindowFocusChanged(focus);
        if(!focus&&drive!=null&&drive.driving())drive.stop("平板失去焦点");
    }
    @Override protected void onPause(){
        if(console!=null)console.stopPreview();
        if(drive!=null)drive.hide();
        super.onPause();
    }
    @Override protected void onStop(){
        visible=false;handler.removeCallbacks(clockTick);
        super.onStop();
    }
    @Override protected void onSaveInstanceState(Bundle out){
        super.onSaveInstanceState(out);out.putInt("tab",page);out.putString("focus",focus);
    }
    @Override protected void onDestroy(){
        if(drive!=null)drive.close();
        if(screen!=null)screen.close();
        handler.removeCallbacksAndMessages(null);
        super.onDestroy();
    }
}
