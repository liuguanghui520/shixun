package com.chongqing.cspstation;

import android.view.*;
import android.widget.*;
import org.json.*;
import static com.chongqing.cspstation.Views.*;

final class ConsolePages {
    final MainActivity host;
    final Views v;
    private final RoutePanel routes;
    private final ScrollView summaryPanel;
    final LinearLayout root;
    final FieldMap map;
    private final TextView mode, current, detail, action, secondary, counter, hero;
    private final TextView orderSummary,orderInfo;

    private final TextView[] carStatus=new TextView[3];
    private final TextView[][] driveModes=new TextView[3][2];
    private final TextView[] zoneChoices=new TextView[5];
    private final LinearLayout zonePicker;
    private final TextView area,taskArea;
    private final String[] vehicles={"V07","V02","V10"};
    private String selection="";


    ConsolePages(MainActivity context){
        host=context;v=context.v;
        root=host.wide?v.row():v.col();
        FrameLayout mapLayer=new FrameLayout(host);
        map=new FieldMap(host);
        mapLayer.addView(map,new FrameLayout.LayoutParams(M,M));
        LinearLayout tools=v.row();v.pad(tools,16,12);
        taskArea=mapTool("任务",map::focusTask);
        area=mapTool("扇区",map::focusSector);
        tools.addView(taskArea);v.gap(tools,4);
        tools.addView(area);v.gap(tools,4);
        ImageView reset=v.tool(R.drawable.ic_reset,"查看全站",x->{map.resetView();selection="";host.locateAt("");bind();});
        tools.addView(reset,v.lp(44,44));
        mapLayer.addView(tools,new FrameLayout.LayoutParams(W,W,Gravity.TOP|Gravity.END));
        if(host.wide)root.addView(mapLayer,new LinearLayout.LayoutParams(0,M,1.32f));
        else root.addView(mapLayer,new LinearLayout.LayoutParams(M,0,.45f));
        LinearLayout panel=v.col();v.pad(panel,host.wide?24:16,20);
        summaryPanel=v.scroll(panel);
        routes=new RoutePanel(host,map,this::closeRoutes);
        for(View page:new View[]{summaryPanel,routes.root}){
            root.addView(page,host.wide?new LinearLayout.LayoutParams(0,M,1):new LinearLayout.LayoutParams(M,0,.55f));
        }
        routes.root.setVisibility(View.GONE);
        mode=v.text("",14,MUTED,false);mode.setOnClickListener(x->host.chooseSource());
        mode.setMinHeight(v.d(44));v.pad(mode,16,0);mode.setBackground(v.bg(WHITE,99));v.feedback(mode,99);
        FrameLayout.LayoutParams badge=new FrameLayout.LayoutParams(W,W,Gravity.BOTTOM|Gravity.END);
        badge.setMargins(0,0,v.d(16),v.d(12));mapLayer.addView(mode,badge);
        LinearLayout card=v.col(), headline=v.row();
        hero=v.text("",28,INK,true);headline.addView(hero,v.grow());
        counter=v.text("",14,MUTED,true);headline.addView(counter);
        card.addView(headline);v.gap(card,8);
        current=v.text("",17,INK,false);card.addView(current);
        detail=v.text("",14,MUTED,false);card.addView(detail);
        {
            final String[] zoneIds={"A","B","C","D","E"};
            zonePicker=v.row();v.gap(card,16);
            for(int i=0;i<zoneIds.length;i++){
                final String zoneId=zoneIds[i];
                TextView choice=v.utility(zoneId+"区",x->host.selectZone(zoneId));
                v.pad(choice,2,4);zoneChoices[i]=choice;zonePicker.addView(choice,new LinearLayout.LayoutParams(0,W,1));
                if(i>0)((LinearLayout.LayoutParams)choice.getLayoutParams()).setMarginStart(v.d(5));
            }
            card.addView(zonePicker);zonePicker.setVisibility(View.GONE);
        }
        v.gap(card,16);
        LinearLayout controls=v.row();
        action=v.button("开始巡检",true,x->primary());
        secondary=v.button("",false,x->second());
        controls.addView(action,v.grow());v.gap(controls,8);controls.addView(secondary,v.grow());
        card.addView(controls);panel.addView(card,v.lp(M,W));
        v.gap(panel,20);
        {
            LinearLayout fleet=v.card();
            fleet.addView(v.text("实车状态",19,INK,true));v.gap(fleet,4);
            for(int i=0;i<vehicles.length;i++){
                final String id=vehicles[i];LinearLayout row=v.row();row.setMinimumHeight(v.d(66));
                TextView number=v.text(id.substring(1),15,WHITE,true);number.setGravity(Gravity.CENTER);
                number.setBackground(v.bg(hue(id),99));row.addView(number,v.lp(36,36));v.gap(row,12);
                LinearLayout meta=v.col();
                meta.addView(v.text(name(id).substring(3),17,INK,true));
                carStatus[i]=v.text("",14,MUTED,false);meta.addView(carStatus[i]);
                row.addView(meta,v.grow());
                if(i>0){
                    final String[] modes={"STANDBY","WORK"};
                    for(int m=0;m<2;m++){
                        final String mode=modes[m];
                        TextView choice=v.utility(m==0?"停车":"工作",y->host.setVehicleMode(id,mode));
                        choice.setMinimumWidth(v.d(52));
                        driveModes[i][m]=choice;row.addView(choice);v.gap(row,4);
                    }
                }
                row.addView(v.icon(R.drawable.ic_next,MUTED,5),v.lp(26,26));
                row.setOnClickListener(x->host.vehicle(id));v.feedback(row,8);fleet.addView(row);
                if(i<2){View line=new View(host);line.setBackgroundColor(BORDER);fleet.addView(line,v.lp(M,1));}
            }
            panel.addView(fleet,v.lp(M,W));
        }
        v.gap(panel,16);
        LinearLayout summary=v.row();summary.setBackground(v.bg(TILE,18));v.pad(summary,20,16);
        LinearLayout stats=v.col();orderSummary=v.text("",19,WHITE,true);stats.addView(orderSummary);
        orderInfo=v.text("",14,0xffcccccc,false);v.gap(stats,4);stats.addView(orderInfo);
        summary.addView(stats,v.grow());summary.addView(v.text("查看工单",15,SKY,true));
        summary.addView(v.icon(R.drawable.ic_next,SKY,3),v.lp(22,22));
        summary.setOnClickListener(x->host.show(3));v.feedback(summary,18);panel.addView(summary);
        map.setListener(id->{selection=id;host.locateAt(id);bind();});
    }

    private TextView mapTool(String label,Runnable action){
        TextView b=v.text(label,14,BLUE,true);
        v.pad(b,14,10);b.setMinHeight(v.d(44));b.setBackground(v.bg(WHITE,99));v.feedback(b,99);
        b.setFocusable(true);b.setOnClickListener(x->{
            selection="";host.locateAt("");action.run();bind();
        });
        return b;
    }

    void link(String car){routes.link(car);}
    void tick(long now){routes.tick(now);}
    void stopPreview(){routes.stopPreview();}
    private void openRoutes(){
        summaryPanel.setVisibility(View.GONE);
        routes.root.setVisibility(View.VISIBLE);
        routes.open(selection);
    }
    private void closeRoutes(){
        routes.close();
        routes.root.setVisibility(View.GONE);
        summaryPanel.setVisibility(View.VISIBLE);
        bind();
    }
    boolean back(){
        if(routes.root.getVisibility()!=View.VISIBLE)return false;
        closeRoutes();return true;
    }
    void locate(String id){
        if(routes.root.getVisibility()==View.VISIBLE)closeRoutes();
        selection=id;host.locateAt(id);
        map.post(()->map.focus(id));
    }
    private void primary(){
        if(!host.active()&&!selection.isEmpty()){openRoutes();return;}
        if(host.active())host.drive.stop("平板停车");else host.drive.choose("V07");
    }
    private void second(){
        if(!selection.isEmpty()){selection="";host.locateAt("");map.resetView();bind();}
        else openRoutes();
    }
    void bind(){
        JSONObject d=host.data;map.bind(d);
        mode.setText(host.screen.status());routes.bind();
        JSONArray plan=d.optJSONArray("plan");
        boolean sector="S01-S02".equals(d.optString("sectorId")) || SectorRoute.isSector(plan);
        boolean enhanced="roads-v4".equals(d.optString("workflow"));
        boolean choosing=routes.root.getVisibility()==View.VISIBLE;
        if(choosing)sector=false;
        area.setVisibility(sector?View.VISIBLE:View.GONE);
        taskArea.setVisibility(sector?View.VISIBLE:View.GONE);

        boolean selected=!selection.isEmpty();
        DashboardOrders book=host.screen.orders;
        orderSummary.setText(book==null?"大屏工单":book.open+" 张未结工单");
        orderInfo.setText(!host.screen.ordersFresh()?host.screen.orderStatus():
                "大屏仿真  ·  共 "+book.rows.size()+" 张  ·  已归档 "+(book.rows.size()-book.open)+" 张");
        if(selected){
            hero.setText(selection);counter.setText("已选镜位");
            String val="未加入巡检路线";
            for(int i=0;i<plan.length();i++)if(selection.equals(plan.optJSONObject(i).optString("mirrorId"))){
                val="巡检点 "+(i+1)+"  ·  "+kind(plan.optJSONObject(i).optString("current"));break;
            }
            current.setText(val);
            String status="";
            if(book!=null)for(DashboardOrders.Item item:book.rows)if(selection.equals(item.mirror)){
                status="大屏 #"+item.id+"  ·  "+item.issue+"  ·  "+item.status.label;break;
            }
            detail.setText(status);detail.setVisibility(status.isEmpty()?View.GONE:View.VISIBLE);
        }
        if(zonePicker!=null){
            zonePicker.setVisibility(enhanced?View.VISIBLE:View.GONE);
            String chosen=d.optString("selectedZone","A");
            boolean canPick=enhanced&&host.enabled()&&!host.active();
            for(int i=0;i<zoneChoices.length;i++){
                boolean on=String.valueOf((char)('A'+i)).equals(chosen);
                zoneChoices[i].setText((on?"✓ ":"")+String.valueOf((char)('A'+i))+"区");
                zoneChoices[i].setBackground(v.bg(on?BLUE:WHITE,8));
                zoneChoices[i].setTextColor(on?WHITE:INK);
                zoneChoices[i].setSelected(on);zoneChoices[i].setEnabled(canPick);zoneChoices[i].setAlpha(canPick?1f:.58f);
                zoneChoices[i].setContentDescription((on?"当前片区 ":"选择片区 ")+String.valueOf((char)('A'+i)));
            }
        }
        if(!selected){
            hero.setText(enhanced?zoneTitle(d):"全站任务");
            counter.setText(host.drive.driving()?"执行中":host.active()?"停车确认中":"待启动");
            current.setText(host.drive.engaged()?host.drive.message:
                    (sector?"北向至东北  ·  ":"")+"规划路线 "+plan.length()+" 镜");
            detail.setVisibility(View.GONE);

        }
        action.setText(host.active()?"停车并停用":selected?"加入作业路线":"启动实车");
        secondary.setText(selected?"返回总览":"规划路线");
        enable(action,!host.active()||host.drive.driving());
        enable(secondary,!host.active());
        for(int i=0;i<vehicles.length;i++){
            carStatus[i].setText(host.drive.label(vehicles[i]));
            if(i>0)for(int m=0;m<2;m++){
                TextView b=driveModes[i][m];
                enable(b,m==0?host.drive.driving():!host.active());
            }
        }
    }
    private String zoneTitle(JSONObject d){
        String chosen=d.optString("selectedZone","A");
        JSONArray zones=d.optJSONArray("zones");
        if(zones!=null)for(int i=0;i<zones.length();i++){
            JSONObject z=zones.optJSONObject(i);
            if(chosen.equals(z.optString("id")))return z.optString("name")+"  ·  "+z.optString("rows");
        }
        return "已选 "+chosen+"区";
    }
}
