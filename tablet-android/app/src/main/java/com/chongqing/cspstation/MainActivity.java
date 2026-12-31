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
    private DashboardMap screen;
    private TextView driveBar;
    JSONObject data;
    boolean remote,online,wide,pending,visible;
    int page;
    private long nextRender;
    private FrameLayout body;
    private TextView source,title;
    private final LinearLayout[] tabs=new LinearLayout[4];
    private final String[] tabNames={"总览","路线","巡检","工单"};
    private final String[] titles={"光热协同","镜位与路线","固定路线巡检","工单中心"};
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
        wide=getResources().getConfiguration().screenWidthDp>=600 &&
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
        LinearLayout root=v.col();root.setBackgroundColor(BG);
        LinearLayout top=v.row();v.pad(top,14,4);top.setBackgroundColor(DARK);
        ImageView logo=new ImageView(this);logo.setImageResource(R.drawable.ic_station);
        top.addView(logo,v.lp(34,34));v.gap(top,6);
        title=v.text("",19,WHITE,true);top.addView(title,v.grow());
        source=v.text("",12,WHITE,true);source.setGravity(Gravity.CENTER);
        v.pad(source,11,6);source.setMinHeight(v.d(38));source.setOnClickListener(x->chooseSource());
        source.setFocusable(true);top.addView(source);
        root.addView(top,v.lp(M,wide?50:56));
        driveBar=v.button("",true,x->{
            if(drive.driving()){
                drive.stop("平板停车");
            }else if(!drive.engaged()){drive.clear();}
        });
        driveBar.setFilterTouchesWhenObscured(true);
        root.addView(driveBar,v.lp(M,W));driveStatus();
        LinearLayout holder=wide?v.row():v.col(), nav=wide?v.col():v.row();
        nav.setBackgroundColor(WHITE);v.pad(nav,5,4);
        body=new FrameLayout(this);
        int[] icons={R.drawable.ic_overview,R.drawable.ic_plan,R.drawable.ic_patrol,R.drawable.ic_orders};
        for(int i=0;i<tabs.length;i++){
            LinearLayout t=v.col();t.setGravity(Gravity.CENTER);
            t.addView(v.icon(icons[i],MUTED,1),v.lp(24,24));
            TextView label=v.text(tabNames[i],12,MUTED,true);label.setGravity(Gravity.CENTER);
            t.addView(label,v.lp(M,20));tabs[i]=t;
            final int n=i;t.setFocusable(true);t.setOnClickListener(x->{
                if(n==3&&orders!=null){if(page==3)orders.back();else orders=null;}
                show(n);
            });
            nav.addView(t,wide?v.fill():new LinearLayout.LayoutParams(0,M,1f));
        }
        if(wide){holder.addView(nav,v.lp(70,M));holder.addView(body,new LinearLayout.LayoutParams(0,M,1f));}
        else {holder.addView(body,v.fill());holder.addView(nav,v.lp(M,62));}
        root.addView(holder,v.fill());setContentView(root);
    }
    void driveStatus(){
        if(driveBar==null)return;
        driveBar.setVisibility(drive.message.isEmpty()?View.GONE:View.VISIBLE);
        driveBar.setBackground(v.bg(drive.engaged()?RED:DARK,0));
        driveBar.setText(drive.message+(drive.driving()?"     点击立即停车":drive.engaged()?"":"     关闭"));
    }
    void show(int n){
        int old=page;page=n;
        title.setText(titles[n]);
        for(int i=0;i<4;i++){
            int tint=i==page?TEAL:MUTED;
            tabs[i].setBackground(v.bg(i==page?SOFT:WHITE,11));
            ((ImageView)tabs[i].getChildAt(0)).setColorFilter(tint);
            ((TextView)tabs[i].getChildAt(1)).setTextColor(tint);
            tabs[i].setSelected(i==page);
        }
        body.removeAllViews();
        console=null;
        View content;
        if(n==3){
            if(old!=3)fromOrders=old;
            if(orders==null)orders=new OrdersPage(this,new OrdersPage.Listener(){
                @Override public void onLocate(String id){focus=id;show(0);}
                @Override public void onHumanConfirm(String id){humanConfirm(id);}
            });
            content=orders;
        }else if(n==1){
            if(planner==null)planner=new Planner(this);
            content=planner;
        }else{
            console=new ConsolePages(this,n==2);
            content=console.root;
            if(!focus.isEmpty()&&n==0)console.locate(focus);
        }
        body.addView(content,new FrameLayout.LayoutParams(M,M));render();
    }
    void locateAt(String id){focus=id;}
    void vehicle(String car){orders=null;show(3);orders.openVehicle(car);}
    void order(String id){orders=null;show(3);orders.openOrder(id);}
    void edit(String id){show(1);planner.select(id,true);}
    boolean enabled(){return !drive.engaged();}
    boolean active(){return drive.engaged();}
    boolean hasOpen(){
        JSONArray a=data.optJSONArray("orders");
        if(a!=null)for(int i=0;i<a.length();i++)if(!"已完成".equals(a.optJSONObject(i).optString("state")))return true;
        return false;
    }
    boolean canEdit(){return !active()&&!hasOpen()&&enabled()&&!"roads-v4".equals(data.optString("workflow"));}
    void refreshMap(){if(visible&&console!=null)console.map.bind(data);}
    String warning(){return "华为云直连  ·  "+screen.status()+"  ·  "+screen.address();}
    private void render(){
        if(body==null)return;
        source.setText(drive.source()+"  ⌄");
        source.setBackground(v.bg(0xff22564e,14));
        if(console!=null)console.bind();
        if(page==3&&orders!=null)orders.bind(data);
        if(page==1&&planner!=null)planner.bind();
    }
    private final Runnable clockTick=new Runnable(){
        @Override public void run(){
            if(!visible||data==null)return;
            long now=SystemClock.elapsedRealtime();
            drive.refresh();
            screen.poll();
            if(now>=nextRender){nextRender=now+700;render();}
            handler.postDelayed(this,110);
        }
    };
    void act(String verb){
        if(drive.engaged())drive.stop("平板停车");
        else drive.choose("V07");
    }
    void saveRoute(JSONArray plan){
        if(!canEdit())return;
        String error=engine.savePlan(plan);
        if(error!=null){toast(error);return;}
        data=engine.snapshot();
        prefs.edit().putString("physicalPlan",obj("plan",plan).toString()).apply();
        storeDraft(null);planner=null;toast("规划路线已保存");show(2);
    }
    void humanConfirm(String orderId){toast("请在工单来源处确认");}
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
        StringBuilder info=new StringBuilder("平板独立登录华为云 IoTDA。大屏只读取车辆上报。");
        for(String id:DriveControl.IDS)info.append("\n\n").append(name(id)).append("   ").append(drive.label(id));
        info.append("\n\n").append(screen.status()).append("  ").append(screen.address());
        new AlertDialog.Builder(this).setTitle("实车状态").setMessage(info)
                .setNeutralButton("设置大屏地址",(d,w)->editMap()).setPositiveButton("关闭",null).show();
    }
    private void editMap(){
        EditText input=new EditText(this);input.setSingleLine(true);
        input.setText(screen.address());input.setHint("192.168.1.20:5286");
        new AlertDialog.Builder(this).setTitle("大屏地址 · 只读地图位置").setView(input)
                .setNegativeButton("取消",null).setPositiveButton("保存",(d,w)->{
                    try{
                        String base=DashboardMap.address(input.getText().toString());
                        prefs.edit().putString("serverBase",base).apply();
                        screen.close();screen=new DashboardMap(this,base);render();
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
