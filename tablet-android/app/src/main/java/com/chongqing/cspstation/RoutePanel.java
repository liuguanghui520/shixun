package com.chongqing.cspstation;

import android.os.SystemClock;
import android.view.*;
import android.widget.*;
import java.util.*;
import org.json.*;
import static com.chongqing.cspstation.Views.*;

final class RoutePanel {
    final ScrollView root;
    private final MainActivity host;
    private final Views v;
    private final FieldMap map;
    private final ArrayList<String> points=new ArrayList<>();
    private final TextView title,undo,clear,recommended,original,itinerary,preview,start,legacy;
    private final TextView[] cars=new TextView[3];
    private WorkRoute[] options;
    private WorkRoute selected;
    private int choice;
    private String car="V07";
    private boolean rehearsing,linked;
    private double progress;
    private long last;
    private double x,y;

    RoutePanel(MainActivity h,FieldMap field,Runnable close){
        host=h;v=h.v;map=field;
        LinearLayout body=v.col();v.pad(body,h.wide?24:16,20);
        root=v.scroll(body);
        LinearLayout head=v.row();
        head.addView(v.text("作业路线",26,INK,true),v.grow());
        head.addView(v.utility("返回总览",b->close.run()));body.addView(head);v.gap(body,16);
        LinearLayout group=v.row();
        for(int i=0;i<cars.length;i++){
            String id=DriveControl.IDS[i];
            if(i>0)v.gap(group,8);
            cars[i]=v.utility(name(id),b->{car=id;origin();compute();});
            group.addView(cars[i],v.grow());
        }
        body.addView(group);v.gap(body,16);
        LinearLayout panel=v.card(),bar=v.row();
        title=v.text("",17,INK,true);bar.addView(title,v.grow());
        undo=v.utility("撤销",b->{if(!points.isEmpty()){points.remove(points.size()-1);compute();}});
        clear=v.utility("清空",b->{points.clear();compute();});
        bar.addView(undo);v.gap(bar,8);bar.addView(clear);panel.addView(bar);v.gap(panel,12);
        recommended=option(0);original=option(1);
        panel.addView(recommended,v.lp(M,W));v.gap(panel,8);panel.addView(original,v.lp(M,W));
        itinerary=v.text("",16,INK,false);panel.addView(itinerary,v.lp(M,W));body.addView(panel);
        v.gap(body,16);LinearLayout controls=v.row();
        preview=v.button("大屏预演",false,b->{
            if(rehearsing)stopPreview();
            else if(!host.active()&&selected!=null&&host.screen.fresh()){
                progress=0;last=SystemClock.elapsedRealtime();rehearsing=true;
            }
            bind();
        });
        start=v.button("启动实车",true,b->{
            if(host.drive.driving())host.drive.stop("平板停车");
            else if(!host.active()&&!rehearsing&&selected!=null)host.drive.choose(car);
        });
        controls.addView(preview,v.grow());v.gap(controls,8);controls.addView(start,v.grow());
        body.addView(controls);v.gap(body,12);
        legacy=v.utility("查看原巡检计划",b->host.show(4));body.addView(legacy,v.lp(M,W));
    }
    private TextView option(int index){
        TextView t=v.text("",16,INK,true);t.setMinHeight(v.d(52));v.pad(t,12,6);
        t.setOnClickListener(b->{choice=index;select();});v.feedback(t,11);return t;
    }
    private void origin(){
        JSONObject c=car(host.data,car);
        x=c.optDouble("x",0);y=c.optDouble("y",0);
    }
    void open(String mirror){
        origin();
        if(Station.parse(mirror)>=0&&!points.contains(mirror)&&points.size()<WorkRoute.LIMIT)points.add(mirror);
        compute();
    }
    void close(){
        stopPreview();
        map.plan(linked?selected:null,null);
    }
    private void addPoint(String id){
        if(rehearsing||host.active())return;
        if(points.contains(id)){host.toast("该镜位已加入");return;}
        if(points.size()>=WorkRoute.LIMIT){host.toast("一条路线最多 10 个点");return;}
        if(points.isEmpty())origin();
        points.add(id);compute();
    }
    private void compute(){
        options=points.isEmpty()?null:WorkRoute.build(x,y,points);
        choice=0;select();
    }
    private void select(){
        selected=options==null?null:options[choice];
        map.plan(selected,this::addPoint);
        boolean alternative=selected!=null&&options[0]!=options[1];
        recommended.setVisibility(selected==null?View.GONE:View.VISIBLE);
        original.setVisibility(alternative?View.VISIBLE:View.GONE);
        if(selected!=null){
            recommended.setText("推荐路线     "+options[0].distance());
            original.setText("点选顺序     "+options[1].distance());
            style(recommended,choice==0);style(original,choice==1);
        }
        itinerary.setText(selected==null?"点击地图添加作业点":android.text.TextUtils.join("  →  ",selected.stops));
        v.pad(itinerary,0,12);
        bind();
    }
    private void style(TextView t,boolean on){
        t.setSelected(on);t.setTextColor(on?BLUE:INK);
        t.setBackground(v.outline(on?SOFT:WHITE,11,on?BLUE:BORDER));
    }
    void stopPreview(){
        if(rehearsing){rehearsing=false;host.screen.display(null,car,0,false);}
    }
    void link(String id){
        if(root.getVisibility()!=View.VISIBLE||selected==null)return;
        stopPreview();
        if(!id.equals(car)){car=id;origin();compute();}
        progress=0;last=SystemClock.elapsedRealtime();linked=true;
    }
    void tick(long now){
        if(linked&&!host.drive.driving()){
            linked=false;
            if(root.getVisibility()!=View.VISIBLE)map.plan(null,null);
        }
        if(rehearsing&&!host.screen.fresh())stopPreview();
        if(rehearsing||linked){
            if(rehearsing||car.equals(host.drive.movingCar()))
                progress+=Math.min(250,now-last)/(rehearsing?25000d:45000d);
            last=now;
            if(rehearsing&&progress>1.08)stopPreview();
        }
        host.screen.display(rehearsing||linked?selected:null,car,Math.min(1,progress),rehearsing);
    }
    void bind(){
        if(root.getVisibility()!=View.VISIBLE)return;
        boolean editing=!rehearsing&&!host.active();
        boolean usable=selected!=null&&selected.length>1;
        String label=points.size()+" 个作业点";
        if(linked||rehearsing)label=host.screen.displayError.isEmpty()?
                (rehearsing?"预演 ":"联动 ")+(int)Math.min(100,progress*100)+"%":host.screen.displayError;
        title.setText(label);
        for(int i=0;i<cars.length;i++){
            boolean on=DriveControl.IDS[i].equals(car);
            if(cars[i].getTag()==null||cars[i].isSelected()!=on){style(cars[i],on);cars[i].setTag(on);}
            enable(cars[i],editing);
        }
        enable(clear,editing&&selected!=null);enable(undo,editing&&selected!=null);
        enable(recommended,editing);enable(original,editing);enable(legacy,editing);
        preview.setText(rehearsing?"停止预演":"大屏预演");
        enable(preview,rehearsing||editing&&usable&&host.screen.fresh());
        start.setText(host.active()?"停车并停用":"启动实车");
        enable(start,editing&&usable||host.drive.driving());
    }
}
