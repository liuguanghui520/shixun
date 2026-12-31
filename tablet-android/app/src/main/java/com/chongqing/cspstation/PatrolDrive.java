package com.chongqing.cspstation;

import android.app.AlertDialog;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.WindowManager;
import android.widget.*;
import static com.chongqing.cspstation.Views.*;

/** Foreground physical execution for one explicitly confirmed patrol run. */
final class PatrolDrive {
    private final MainActivity host;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private static volatile DriveControl core;
    private static volatile boolean loading,missing;
    private final String[] ids=DriveControl.IDS;
    private AlertDialog dialog;
    private String pending="";
    private long deadline;
    private boolean vary,fixed18;
    String message="";

    PatrolDrive(MainActivity activity){
        host=activity;
        if(core==null&&!loading){
            loading=true;
            new Thread(()->{
                try{
                    IoTCloud cloud=new IoTCloud(CloudAccount.load(activity.getApplicationContext()));
                    java.io.File file=new java.io.File(activity.getNoBackupFilesDir(),"drive.log");
                    java.util.concurrent.ExecutorService log=java.util.concurrent.Executors.newSingleThreadExecutor();
                    DriveControl instance=new DriveControl(cloud,line->log.execute(()->{
                        try(java.io.FileWriter out=new java.io.FileWriter(file,file.length()<512000)){
                            out.write(line+"\n");
                        }catch(java.io.IOException ignored){}
                    }));
                    instance.monitor();
                    core=instance;
                }catch(Exception e){missing=true;}
                finally{loading=false;}
            },"iotda-account").start();
        }
    }
    boolean engaged(){return !pending.isEmpty()||core!=null&&!core.activeCar().isEmpty();}
    boolean driving(){return !pending.isEmpty()||core!=null&&core.driving();}
    String label(String id){
        if(core==null)return missing?"请配置华为云凭据":"正在连接华为云";
        long at=core.reported(id);
        return core.label(id)+(at>0?" · "+clock(at):"");
    }
    String source(){
        if(core==null)return missing?"未配置华为云":"连接华为云";
        int count=0;
        for(String id:ids){
            long age=System.currentTimeMillis()-core.reported(id);
            if(age>=0&&age<=5000)count++;
        }
        return "华为云 · "+count+"/3 上报";
    }
    void clear(){
        if(core!=null)core.clear();
        message="";host.driveStatus();
    }
    void stop(String reason){
        pending="";
        if(core!=null)core.stop(reason);
        refresh();
    }
    void refresh(){
        if(core!=null){
            core.visible(host.visible);
            if(!pending.isEmpty()){
                if(!host.visible||SystemClock.elapsedRealtime()>=deadline)pending="";
                else if(host.hasWindowFocus()){
                    String id=pending;pending="";
                    if(!core.begin(id,vary,fixed18))host.toast("车况已变化，请重新确认");
                }
            }
            if(core.driving()&&host.visible&&host.hasWindowFocus())core.pulse();
            message=core.status();
        }
        if(engaged())host.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else host.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        host.driveStatus();
    }
    void hide(){
        if(dialog!=null)dialog.dismiss();
        stop("平板切后台");
        if(core!=null)core.visible(false);
    }
    void close(){
        if(dialog!=null)dialog.dismiss();
        ui.removeCallbacksAndMessages(null);
    }

    void choose(String preferred){
        if(engaged()||dialog!=null)return;
        Views v=host.v;
        LinearLayout box=v.col();v.pad(box,22,8);
        RadioGroup group=new RadioGroup(host);
        RadioButton[] options=new RadioButton[3];
        String[] names={"07 巡检车  ·  PWM 10–14%","02 维修车  ·  PWM 12–16%",
                "10 清洗车  ·  1–2 档，断网可能持续转动"};
        for(int i=0;i<3;i++){
            RadioButton b=options[i]=new RadioButton(host);
            b.setId(101+i);b.setText(names[i]);group.addView(b);
            if(ids[i].equals(preferred))group.check(101+i);
        }
        if(group.getCheckedRadioButtonId()<101)group.check(101);
        box.addView(group);
        box.addView(v.text("仅限架空台架。所选车前进最长 60 秒。地图只作规划，不能导航。失联请立即断电。",14,RED,true));
        CheckBox variable=new CheckBox(host);
        variable.setText("自动变速 · 每 8 秒切换高低档");
        box.addView(variable);
        CheckBox boost=new CheckBox(host);
        boost.setText("仅 07 · 18% 定档测试（关闭自动变速）");
        boost.setVisibility(group.getCheckedRadioButtonId()==101?android.view.View.VISIBLE:android.view.View.GONE);
        boost.setFilterTouchesWhenObscured(true);
        box.addView(boost);
        CheckBox safety=new CheckBox(host);
        safety.setText("已架空、无人触轮、无其他控制器，现场可立即断电");
        safety.setFilterTouchesWhenObscured(true);
        box.addView(safety);
        dialog=new AlertDialog.Builder(host).setTitle("巡检任务  ·  华为云实车")
                .setView(v.scroll(box)).setNegativeButton("取消",null)
                .setPositiveButton("确认驱动实车",null).create();
        AlertDialog window=dialog;
        window.setOnShowListener(ignored->{
            Button ok=window.getButton(AlertDialog.BUTTON_POSITIVE);
            ok.setFilterTouchesWhenObscured(true);ok.setEnabled(false);
            group.setOnCheckedChangeListener((g,id)->{
                boost.setChecked(false);safety.setChecked(false);
                boost.setVisibility(id==101?android.view.View.VISIBLE:android.view.View.GONE);
            });
            boost.setOnCheckedChangeListener((b,on)->{
                safety.setChecked(false);
                if(on)variable.setChecked(false);
                variable.setEnabled(!on);
            });
            variable.setOnCheckedChangeListener((b,on)->safety.setChecked(false));
            Runnable poll=new Runnable(){
                public void run(){
                    if(!window.isShowing()||host.isDestroyed())return;
                    for(int i=0;i<3;i++)options[i].setText(names[i]+"\n"+label(ids[i]));
                    String car=ids[group.getCheckedRadioButtonId()-101];
                    boolean ready=core!=null&&core.ready(car);
                    if(!ready)safety.setChecked(false);
                    safety.setEnabled(ready);
                    ok.setEnabled(ready&&safety.isChecked());
                    ui.postDelayed(this,200);
                }
            };
            poll.run();
            window.setOnDismissListener(d->{ui.removeCallbacks(poll);dialog=null;});
            ok.setOnClickListener(x->{
                String id=ids[group.getCheckedRadioButtonId()-101];
                if(!host.visible||engaged()||!safety.isChecked()||core==null||!core.ready(id))return;
                fixed18=id.equals("V07")&&boost.isChecked();
                vary=variable.isChecked()&&!fixed18;
                pending=id;
                deadline=SystemClock.elapsedRealtime()+900;
                window.dismiss();
            });
        });
        window.show();
    }
}
