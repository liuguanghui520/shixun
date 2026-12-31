package com.chongqing.cspstation;

import android.app.AlertDialog;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.WindowManager;
import android.widget.*;
import static com.chongqing.cspstation.Views.*;
import com.chongqing.cspstation.DriveControl.Profile;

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
    private Profile profile;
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
    String movingCar(){return core==null?"":core.movingCar();}
    String label(String id){
        if(core==null)return missing?"请配置华为云凭据":"正在连接华为云";
        long at=core.reported(id);
        return core.label(id)+(at>0?" · "+clock(at):"");
    }
    String source(){
        if(core==null)return missing?"未配置华为云":"连接华为云";
        int count=0;
        for(String id:ids)if(core.fresh(id))count++;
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
                    if(!core.begin(id,profile))host.toast("车况已变化，请重新确认");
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

    private RadioButton mode(RadioGroup group,Profile profile,String label){
        RadioButton button=new RadioButton(host);
        button.setId(android.view.View.generateViewId());
        button.setTag(profile);button.setText(label);button.setFilterTouchesWhenObscured(true);
        group.addView(button);
        return button;
    }
    void choose(String preferred){
        if(engaged()||dialog!=null)return;
        Views v=host.v;
        LinearLayout box=v.col();v.pad(box,22,8);
        RadioGroup group=new RadioGroup(host);
        RadioButton[] options=new RadioButton[3];
        String[] names={"07 巡检车  ·  云控上限 "+DriveControl.maxPwm("V07")+"%",
                "02 维修车  ·  云控上限 "+DriveControl.maxPwm("V02")+"%",
                "10 清洗车  ·  1–2 档，断网可能持续转动"};
        for(int i=0;i<3;i++){
            RadioButton b=options[i]=new RadioButton(host);
            b.setId(101+i);b.setText(names[i]);group.addView(b);
            if(ids[i].equals(preferred))group.check(101+i);
        }
        if(group.getCheckedRadioButtonId()<101)group.check(101);
        box.addView(group);
        box.addView(v.text("仅限架空，最长 60 秒。轮子不转或失联立即停车断电。",16,RED,true));
        RadioGroup modes=new RadioGroup(host);
        RadioButton primary=mode(modes,Profile.CONTINUOUS,"");
        RadioButton alternate=mode(modes,Profile.TEST,"");
        box.addView(modes);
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
            Runnable levels=()->{
                String id=ids[group.getCheckedRadioButtonId()-101];
                int pwm=DriveControl.maxPwm(id);
                safety.setChecked(false);
                primary.setTag(pwm>0?Profile.CONTINUOUS:Profile.LOW);
                alternate.setTag(pwm>0?Profile.TEST:Profile.VARIABLE);
                primary.setText(pwm>0?"持续高动力 · "+pwm+"%，最长 60 秒":"低档 · 1 档");
                alternate.setText(pwm>0?"起转短测 · "+pwm+"%，发令 "+DriveControl.TEST_MS/1000+" 秒后请求停车":
                        "自动变速 · 1–2 档，每 8 秒切换");
                modes.check(primary.getId());
                ok.setText(pwm>0?"确认 "+id+" 以 "+pwm+"% 启动":"确认驱动实车");
            };
            levels.run();
            group.setOnCheckedChangeListener((g,id)->levels.run());
            modes.setOnCheckedChangeListener((g,id)->safety.setChecked(false));
            Runnable poll=new Runnable(){
                public void run(){
                    if(!window.isShowing()||host.isDestroyed())return;
                    for(int i=0;i<3;i++)options[i].setText(names[i]+"\n"+label(ids[i]));
                    String car=ids[group.getCheckedRadioButtonId()-101];
                    if(core!=null)core.select(car);
                    boolean ready=core!=null&&core.ready(car);
                    if(!ready)safety.setChecked(false);
                    safety.setEnabled(ready);
                    ok.setEnabled(ready&&safety.isChecked());
                    ui.postDelayed(this,200);
                }
            };
            poll.run();
            window.setOnDismissListener(d->{ui.removeCallbacks(poll);if(core!=null)core.select("");dialog=null;});
            ok.setOnClickListener(x->{
                String id=ids[group.getCheckedRadioButtonId()-101];
                if(!host.visible||engaged()||!safety.isChecked()||core==null||!core.ready(id))return;
                profile=(Profile)modes.findViewById(modes.getCheckedRadioButtonId()).getTag();
                host.linkRoute(id);
                pending=id;
                deadline=SystemClock.elapsedRealtime()+900;
                window.dismiss();
            });
        });
        window.show();
    }
}
