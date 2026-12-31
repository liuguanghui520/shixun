package com.chongqing.cspstation;

import android.view.*;
import android.widget.*;
import org.json.*;
import static com.chongqing.cspstation.Views.*;

final class ConsolePages {
    final MainActivity host;
    final Views v;
    final boolean patrol;
    final LinearLayout root;
    final FieldMap map;
    private final TextView mode, current, detail, action, secondary, counter, hero;
    private final ProgressBar progress;
    private final LinearLayout timeline;
    private final TextView[] carStatus=new TextView[3];
    private final TextView[][] driveModes=new TextView[3][2];
    private final TextView[] zoneChoices=new TextView[5];
    private final LinearLayout zonePicker;
    private final TextView area,taskArea;
    private final String[] vehicles={"V07","V02","V10"};
    private String visitKey="",selection="";
    private boolean showingSector;

    ConsolePages(MainActivity context,boolean isPatrol){
        host=context;v=context.v;patrol=isPatrol;
        root=host.wide?v.row():v.col();
        FrameLayout mapLayer=new FrameLayout(host);
        map=new FieldMap(host);
        mapLayer.addView(map,new FrameLayout.LayoutParams(M,M));
        LinearLayout tools=v.row();v.pad(tools,9,9);
        taskArea=mapTool("任务",map::focusTask);
        area=mapTool("扇区",map::focusSector);
        tools.addView(taskArea);v.gap(tools,4);
        tools.addView(area);v.gap(tools,4);
        ImageView reset=v.tool(R.drawable.ic_reset,"查看全站",x->{map.resetView();selection="";host.locateAt("");bind();});
        tools.addView(reset,v.lp(42,42));
        mapLayer.addView(tools,new FrameLayout.LayoutParams(W,W,Gravity.TOP|Gravity.END));
        if(host.wide)root.addView(mapLayer,new LinearLayout.LayoutParams(0,M,1.15f));
        else root.addView(mapLayer,new LinearLayout.LayoutParams(M,0,patrol?.36f:.45f));
        LinearLayout panel=v.col();v.pad(panel,12,10);
        if(host.wide)root.addView(v.scroll(panel),new LinearLayout.LayoutParams(0,M,1));
        else root.addView(v.scroll(panel),new LinearLayout.LayoutParams(M,0,patrol?.64f:.55f));
        mode=v.text("",12,MUTED,false);mode.setOnClickListener(x->host.chooseSource());
        panel.addView(mode,v.lp(M,W));v.gap(panel,9);
        LinearLayout card=v.card(), headline=v.row();
        hero=v.text("",17,INK,true);headline.addView(hero,v.grow());
        counter=v.text("",13,TEAL,true);headline.addView(counter);
        card.addView(headline);
        v.gap(card,8);
        current=v.text("",14,INK,true);card.addView(current);
        v.gap(card,5);
        detail=v.text("",12,MUTED,false);detail.setLineSpacing(v.d(3),1);card.addView(detail);
        if(!patrol){
            final String[] zoneIds={"A","B","C","D","E"};
            zonePicker=v.row();v.gap(card,6);
            for(int i=0;i<zoneIds.length;i++){
                final String zoneId=zoneIds[i];
                TextView choice=v.button(zoneId+"区",false,x->host.selectZone(zoneId));
                zoneChoices[i]=choice;zonePicker.addView(choice,new LinearLayout.LayoutParams(0,W,1));
                if(i>0)((LinearLayout.LayoutParams)choice.getLayoutParams()).setMarginStart(v.d(5));
            }
            card.addView(zonePicker);zonePicker.setVisibility(View.GONE);
        }else zonePicker=null;
        progress=new ProgressBar(host,null,android.R.attr.progressBarStyleHorizontal);
        progress.setMax(1000);progress.setProgressTintList(android.content.res.ColorStateList.valueOf(TEAL));
        card.addView(progress,v.lp(M,14));
        v.gap(card,7);
        LinearLayout controls=v.row();
        action=v.button("开始巡检",true,x->primary());
        secondary=v.button("",false,x->second());
        controls.addView(action,v.grow());v.gap(controls,8);controls.addView(secondary,v.grow());
        card.addView(controls);panel.addView(card,v.lp(M,W));
        v.gap(panel,10);
        timeline=v.col();
        if(!patrol){
            LinearLayout fleet=v.card();
            for(int i=0;i<vehicles.length;i++){
                final String id=vehicles[i];LinearLayout row=v.row();row.setMinimumHeight(v.d(46));
                View dot=new View(host);dot.setBackground(v.bg(hue(id),5));row.addView(dot,v.lp(9,9));v.gap(row,8);
                row.addView(v.text(name(id),14,INK,true));v.gap(row,10);
                TextView info=v.text("",13,MUTED,false);info.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);carStatus[i]=info;
                row.addView(info,v.grow());
                if(i>0){
                    final String[] modes={"STANDBY","WORK"};
                    for(int m=0;m<2;m++){
                        final String mode=modes[m];
                        TextView choice=v.button(m==0?"待命":"工作",false,y->host.setVehicleMode(id,mode));
                        choice.setTextSize(12);choice.setMinimumWidth(v.d(48));choice.setMinimumHeight(v.d(36));v.pad(choice,7,4);
                        driveModes[i][m]=choice;row.addView(choice);v.gap(row,4);
                    }
                }
                row.addView(v.icon(R.drawable.ic_next,MUTED,5),v.lp(26,26));
                row.setOnClickListener(x->host.vehicle(id));row.setFocusable(true);fleet.addView(row);
                if(i<2){View line=new View(host);line.setBackgroundColor(BORDER);fleet.addView(line,v.lp(M,1));}
            }
            panel.addView(fleet,v.lp(M,W));
        }else{
            LinearLayout r=v.row();r.addView(v.text("本轮打卡",16,INK,true),v.grow());
            TextView all=v.button("巡检记录",false,x->visitsDialog());r.addView(all);panel.addView(r);
            v.gap(panel,6);panel.addView(timeline,v.lp(M,W));
        }
        map.setListener(id->{selection=id;host.locateAt(id);bind();});
    }

    private TextView mapTool(String label,Runnable action){
        TextView b=v.text(label,13,DARK,true);
        v.pad(b,10,9);b.setBackground(v.bg(0xf4ffffff,10));
        b.setFocusable(true);b.setOnClickListener(x->{
            selection="";host.locateAt("");action.run();bind();
        });
        return b;
    }

    void locate(String id){
        selection=id;host.locateAt(id);
        map.post(()->map.focus(id));
    }
    private void primary(){
        if(!host.active()&&!selection.isEmpty()&&!patrol){host.edit(selection);return;}
        String s=host.data.optString("status");
        host.act("RUNNING".equals(s)?"PAUSE":"PAUSED".equals(s)?"RESUME":"START");
    }
    private void second(){
        if(patrol)host.show(1);
        else if(!selection.isEmpty()){selection="";host.locateAt("");map.resetView();bind();}
        else host.show(1);
    }
    private String mirror(JSONArray a,int i){
        if(i<0||i>=a.length())return "—";
        return a.optJSONObject(i).optString("mirrorId");
    }
    void bind(){
        JSONObject d=host.data;map.bind(d);
        mode.setText(host.warning());mode.setTextColor(host.remote&&!host.online?AMBER:MUTED);
        JSONArray orders=d.optJSONArray("orders"),visits=d.optJSONArray("visits"),plan=d.optJSONArray("plan");
        boolean sector="S01-S02".equals(d.optString("sectorId")) || SectorRoute.isSector(plan);
        boolean enhanced="roads-v4".equals(d.optString("workflow"));
        if (sector!=showingSector && selection.isEmpty()){
            if (sector && patrol) map.focusTask();
            else if (!sector) map.resetView();
        }
        area.setVisibility(sector?View.VISIBLE:View.GONE);
        taskArea.setVisibility(sector?View.VISIBLE:View.GONE);
        showingSector=sector;
        int finished=0,open=0,flag=0;
        for(int i=0;i<orders.length();i++){
            JSONObject o=orders.optJSONObject(i);
            if(!"已完成".equals(o.optString("state")))open++;
            else if(o.optInt("round")==d.optInt("round"))finished++;
        }
        for(int i=0;i<plan.length();i++)if(!"NORMAL".equals(plan.optJSONObject(i).optString("current")))flag++;
        int n=enhanced?d.optInt("zoneTotal",1):plan.length();
        int idx=enhanced?d.optInt("zoneDone",0):Math.max(0,Math.min(d.optInt("index"),n));
        int lap=d.optInt("lap",1);
        String lane=car(d,"V07").optString("patrolLabel");
        if(lane.isEmpty()&&sector)lane="S01 至 S02 · 第 18–35 排";
        int nextIndex=enhanced?Math.max(0,Math.min(d.optInt("index"),nz(plan.length()-1))):idx%nz(n);
        String next=enhanced?(idx>=n?"片区检查完成 · 返回固定起点":"下一站 "+mirror(plan,nextIndex))
                :sector&&idx==n?"回到巡检起点":"下一站 "+mirror(plan,nextIndex);
        boolean running="RUNNING".equals(d.optString("status")),selected=!selection.isEmpty()&&!patrol;
        hero.setText(selected?selection:patrol?"第 "+lap+" 圈  ·  "+state(d):enhanced?zoneTitle(d):"全站任务");
        counter.setText(patrol?idx+" / "+n+(sector?" 镜":" 点"):selected?"已选镜位":state(d));
        progress.setVisibility(patrol?View.VISIBLE:View.GONE);
        progress.setProgress(n==0?0:idx*1000/n);
        if(selected){
            String val="未加入巡检路线";
            for(int i=0;i<n;i++)if(selection.equals(mirror(plan,i)))val="巡检点 "+(i+1)+"  ·  "+kind(plan.optJSONObject(i).optString("current"));
            current.setText(val);
            String status=host.canEdit()?"点击下方按钮编辑该点，或在地图上选取其他镜位":"本轮路线固定，可查看镜位与工单";
            for(int i=orders.length()-1;i>=0;i--){
                JSONObject o=orders.optJSONObject(i);
                if(o.optInt("round")==d.optInt("round")&&selection.equals(o.optString("mirrorId"))){status=o.optString("orderId")+"  ·  "+o.optString("state");break;}
            }
            detail.setText(status);
        }else if(patrol){
            String last="—";
            if(visits.length()>0){
                JSONObject t=visits.optJSONObject(visits.length()-1);
                if(t.optInt("round")==d.optInt("round"))last=t.optString("mirrorId");
            }
            current.setText((sector?lane:"上次到点  "+last)+"    "+next);
            String note=d.optString("message");
            detail.setText(!note.isEmpty()?note:(sector?"逐排巡检":"按序循环")+"   ·   "+open+" 张未结单   ·   本轮已完成 "+finished+" 单");
        }else{
            current.setText("异常 "+flag+"    未结工单 "+open+"    本轮已完成 "+finished);
            String zones=zoneLine(d);
            detail.setText((n==0?"等待同步路线":(sector?lane+"  ·  "+idx+"/"+n+" 镜":"固定路线 "+n+" 点")
                    +"   ·   第 "+lap+" 圈   ·   "+next)+(zones.isEmpty()?"":"\n"+zones));
        }
        if(zonePicker!=null){
            zonePicker.setVisibility(enhanced?View.VISIBLE:View.GONE);
            String chosen=d.optString("selectedZone","A");
            boolean canPick=enhanced&&host.enabled()&&!host.active();
            for(int i=0;i<zoneChoices.length;i++){
                boolean on=String.valueOf((char)('A'+i)).equals(chosen);
                zoneChoices[i].setText((on?"✓ ":"")+String.valueOf((char)('A'+i))+"区");
                zoneChoices[i].setBackground(v.bg(on?TEAL:SOFT,9));
                zoneChoices[i].setTextColor(on?WHITE:INK);
                zoneChoices[i].setEnabled(canPick);zoneChoices[i].setAlpha(canPick?1f:.58f);
                zoneChoices[i].setContentDescription((on?"当前片区 ":"选择片区 ")+String.valueOf((char)('A'+i)));
            }
        }
        if(!selected){
            hero.setText(patrol?"实车巡检":enhanced?zoneTitle(d):"全站任务");
            counter.setText(host.drive.driving()?"执行中":host.active()?"停车确认中":"待启动");
            current.setText(host.drive.engaged()?host.drive.message:"规划路线  ·  "+plan.length()+" 镜");
            detail.setText("平板直连华为云  ·  台架前进最长 60 秒  ·  不自动导航");
            progress.setVisibility(View.GONE);
        }
        action.setText(host.active()?"停车并停用":selected?"查看路线点":"开始巡检");
        secondary.setText(patrol?"查看路线":selected?"返回总览":host.canEdit()?"编辑路线":"查看路线");
        enable(action,!host.active()||host.drive.driving());
        enable(secondary,!host.active());
        if(patrol){
            String key=visits.length()+"/"+d.optInt("round")+"/"+(visits.length()==0?"":visits.optJSONObject(visits.length()-1).optString("visitId"));
            if(!key.equals(visitKey)){visitKey=key;renderList(timeline,visits,4);}
        }else for(int i=0;i<vehicles.length;i++){
            carStatus[i].setText(host.drive.label(vehicles[i]));
            if(i>0)for(int m=0;m<2;m++){
                TextView b=driveModes[i][m];
                b.setText(m==0?"停车":"工作");
                enable(b,m==0?host.drive.driving():!host.active());
            }
        }
    }
    private int nz(int n){return Math.max(1,n);}
    private String zoneTitle(JSONObject d){
        String chosen=d.optString("selectedZone","A");
        JSONArray zones=d.optJSONArray("zones");
        if(zones!=null)for(int i=0;i<zones.length();i++){
            JSONObject z=zones.optJSONObject(i);
            if(chosen.equals(z.optString("id")))return "已选 "+z.optString("name")+" · "+z.optString("rows");
        }
        return "已选 "+chosen+"区";
    }
    private String zoneLine(JSONObject d){
        JSONArray zones=d.optJSONArray("zones");
        if(zones==null||zones.length()==0)return "";
        StringBuilder out=new StringBuilder("分区工单  ");
        for(int i=0;i<zones.length();i++){
            JSONObject z=zones.optJSONObject(i);
            if(i>0)out.append("  ·  ");
            int found=z.optInt("discovered");
            out.append(z.optString("name")).append(' ');
            if(found==0)out.append("待巡检");
            else out.append("发现 ").append(found).append(" 单，完成 ").append(z.optInt("completed"));
            if(z.optInt("humanPending")>0)out.append("，待人工 ").append(z.optInt("humanPending"));
        }
        return out.toString();
    }
    private void visitsDialog(){
        JSONArray a=host.data.optJSONArray("visits");
        if(a.length()==0){host.toast("还没有到点记录");return;}
        android.app.AlertDialog.Builder b=new android.app.AlertDialog.Builder(host).setTitle("巡检记录 · "+a.length());
        b.setAdapter(new BaseAdapter(){
            public int getCount(){return a.length();}
            public Object getItem(int i){return a.optJSONObject(a.length()-1-i);}
            public long getItemId(int i){return i;}
            public View getView(int i,View old,ViewGroup parent){
                TextView t=old instanceof TextView?(TextView)old:v.text("",14,INK,false);
                JSONObject e=(JSONObject)getItem(i);
                v.pad(t,22,12);t.setText("第 "+e.optInt("round")+" 轮 · "+line(e));return t;
            }
        },(dialog,i)->selectVisit(a.optJSONObject(a.length()-1-i))).setNegativeButton("关闭",null).show();
    }
    private void selectVisit(JSONObject t){
        String id=t.optString("orderId");
        if(!id.isEmpty())host.order(id);else{host.locateAt(t.optString("mirrorId"));host.show(0);}
    }
    private String line(JSONObject visit){
        return "第 "+visit.optInt("lap")+" 圈   "+visit.optString("mirrorId")+"   "+clock(visit.optLong("at"))+"\n"+visit.optString("result")+"  "+visit.optString("orderId");
    }
    private void renderList(LinearLayout target,JSONArray a,int limit){
        target.removeAllViews();
        int round=host.data.optInt("round");
        if(a.length()==0||a.optJSONObject(a.length()-1).optInt("round")!=round){
            TextView t=v.text("07 按固定路线循环巡检。发现异常后，02 维修或 10 清洗，完工即关单。",13,MUTED,false);
            v.pad(t,4,14);target.addView(t);return;
        }
        for(int i=a.length()-1;i>=Math.max(0,a.length()-limit);i--){
            JSONObject event=a.optJSONObject(i);
            if(event.optInt("round")!=round)break;
            TextView label=v.text(line(event),13,INK,false);label.setBackground(v.bg(WHITE,12));label.setLineSpacing(v.d(5),1);
            v.pad(label,12,12);label.setOnClickListener(x->selectVisit(event));target.addView(label,v.lp(M,W));v.gap(target,6);
        }
    }
}
