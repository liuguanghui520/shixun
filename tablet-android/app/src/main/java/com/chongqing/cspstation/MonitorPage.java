package com.chongqing.cspstation;

import android.view.*;
import android.widget.*;
import java.text.SimpleDateFormat;
import java.util.*;
import org.json.*;
import static com.chongqing.cspstation.Views.*;

final class MonitorPage {
    private static final String[] IDS={"V02","V07","V10"};
    private static final String[][] METRICS={{"设备温度","风扇输出","剩余任务"},{"巡检圈次","驱动占空比","风速"},
            {"水位","水压","清洁剂"},{"环境温度","相对湿度","辐照度"}};
    private static final String[][] UNITS={{" ℃"," %"," 项"},{" 圈"," %"," m/s"},{" %"," MPa"," %"},{" ℃"," %"," W/m²"}};
    private final MainActivity host;
    private final Views v;
    private final boolean env;
    final ScrollView root;
    private final TextView link;
    private final TextView[] status=new TextView[3],source=new TextView[3],value=new TextView[3];
    private final TextView[][] metrics=new TextView[3][3];
    private final SimpleDateFormat stamp=new SimpleDateFormat("MM-dd  HH:mm:ss",Locale.CHINA);
    private LinearLayout faults;
    private TextView count,can,inspection;
    private DashboardOrders book;
    private String lastOrderStatus="";
    MonitorPage(MainActivity h,boolean environment){
        host=h;v=h.v;env=environment;
        stamp.setTimeZone(TimeZone.getTimeZone("Asia/Shanghai"));
        LinearLayout page=v.col();v.pad(page,h.wide?32:16,24);
        root=v.scroll(page);
        LinearLayout top=v.row();
        top.addView(v.text(env?"场区环境":"设备状态",28,INK,true),v.grow());
        link=v.utility("",x->host.chooseSource());link.setMinHeight(v.d(48));top.addView(link);
        page.addView(top);v.gap(page,20);
        if(env)environment(page);
        else devices(page);
    }
    private void environment(LinearLayout page){
        LinearLayout sheet=v.card();
        for(int i=0;i<3;i++){
            if(i>0)v.rule(sheet);
            LinearLayout row=v.row();
            row.setMinimumHeight(v.d(host.wide?156:140));
            LinearLayout title=v.col();
            title.addView(v.text(METRICS[3][i],19,INK,true));
            source[i]=v.text("",16,MUTED,false);status[i]=v.text("",15,MUTED,false);
            value[i]=v.text("",host.wide?40:28,INK,true);
            value[i].setGravity(Gravity.CENTER_VERTICAL|Gravity.END);
            if(host.wide){
                row.addView(title,v.grow());row.addView(value[i],new LinearLayout.LayoutParams(0,W,1.4f));
                LinearLayout origin=v.col();origin.setGravity(Gravity.END);
                source[i].setGravity(Gravity.END);status[i].setGravity(Gravity.END);
                origin.addView(source[i]);v.gap(origin,6);origin.addView(status[i]);
                row.addView(origin,new LinearLayout.LayoutParams(0,W,1.25f));
            }else{
                v.gap(title,10);title.addView(source[i]);title.addView(status[i]);
                row.addView(title,v.grow());row.addView(value[i]);
            }
            sheet.addView(row,v.lp(M,W));
        }
        page.addView(sheet,v.lp(M,W));
    }
    private TextView location(LinearLayout parent){
        TextView view=v.text("",16,BLUE,true);
        view.setMinHeight(v.d(48));view.setOnClickListener(x->host.locateOrder((String)x.getTag()));
        v.feedback(view,8);parent.addView(view,v.lp(M,W));return view;
    }
    private void devices(LinearLayout page){
        boolean split=host.wide&&host.getResources().getConfiguration().screenWidthDp>=1050;
        LinearLayout body=split?v.row():v.col();body.setGravity(Gravity.TOP);
        page.addView(body,v.lp(M,W));
        LinearLayout cars=v.card(),mirrors=v.card();
        body.addView(cars,split?new LinearLayout.LayoutParams(0,W,1.18f):v.lp(M,W));
        v.gap(body,20);body.addView(mirrors,split?v.grow():v.lp(M,W));
        for(int i=0;i<3;i++){
            if(i>0)v.rule(cars);
            final String id=IDS[i];
            LinearLayout block=v.col();v.pad(block,0,14);
            LinearLayout title=v.row();title.addView(v.text(name(id),19,INK,true),v.grow());
            status[i]=v.text("",14,MUTED,false);title.addView(status[i]);
            title.addView(v.icon(R.drawable.ic_next,BLUE,4),v.lp(26,26));
            block.addView(title);v.gap(block,16);
            LinearLayout data=v.row();block.addView(data);
            for(int m=0;m<3;m++){
                LinearLayout col=v.col();col.addView(v.text(METRICS[i][m],14,MUTED,false));v.gap(col,4);
                metrics[i][m]=v.text("",17,INK,true);col.addView(metrics[i][m]);data.addView(col,v.grow());
            }
            block.setOnClickListener(x->host.vehicle(id));v.feedback(block,8);cars.addView(block);
        }
        can=location(cars);inspection=location(cars);
        LinearLayout header=v.row();count=v.text("",19,INK,true);header.addView(count,v.grow());
        header.addView(v.utility("查看工单",x->host.show(3)));mirrors.addView(header);
        faults=v.col();mirrors.addView(faults);
    }
    private String number(Object n,String unit){
        if(!(n instanceof Number)||!Double.isFinite(((Number)n).doubleValue()))return "—";
        return new java.text.DecimalFormat("0.##").format(n)+unit;
    }
    private String state(String key){
        switch(key){
            case "fresh":return "已上报";
            case "stale":return "上报超时";
            case "offline":return "设备离线";
            case "error":return "连接异常";
            case "unconfigured":return "未绑定";
            default:return "等待上报";
        }
    }
    private void location(TextView t,String label,String id){
        t.setVisibility(Station.parse(id)<0?View.GONE:View.VISIBLE);
        t.setTag(id);t.setText(label+"    "+id+"    定位");
    }
    void bind(){
        DashboardMap screen=host.screen;
        JSONObject data=screen.monitor;
        link.setText(screen.monitorStatus());
        link.setTextColor(screen.fresh()&&data!=null?BLUE:AMBER);
        JSONArray rows=data==null?null:data.optJSONArray(env?"environment":"devices");
        if(env&&screen.fresh()&&data!=null&&
                (rows==null||rows.optJSONObject(0)==null&&rows.optJSONObject(1)==null&&rows.optJSONObject(2)==null)){
            link.setText("大屏未发布环境读数");link.setTextColor(AMBER);
        }
        for(int i=0;i<3;i++){
            JSONObject row=rows==null?null:rows.optJSONObject(i);
            long at=row==null?0:row.optLong("at");
            String time=at>0?stamp.format(new Date(at)):"";
            if(env){
                String src=row==null?"":row.optString("source");
                value[i].setText(number(row==null?null:row.opt("value"),UNITS[3][i]));
                source[i].setText(row==null?"暂无数据":"weather".equals(src)?
                        data.optString("point")+" · 气象"+(i==2?" DNI":""):src+" 上报");
                status[i].setText(time.isEmpty()?"":(screen.fresh()?"":"上次 · ")+time+" 北京时间");
            }else{
                if(row!=null&&!IDS[i].equals(row.optString("id")))row=null;
                String key=row==null?"waiting":row.optString("status");
                status[i].setText((!screen.fresh()&&row!=null?"上次 · ":"")+state(key)+"   "+time);
                status[i].setTextColor("fresh".equals(key)?MUTED:AMBER);
                JSONArray values=row==null?null:row.optJSONArray("values");
                for(int m=0;m<3;m++)metrics[i][m].setText(number(values==null?null:values.opt(m),UNITS[i][m]));
            }
        }
        if(env)return;
        location(can,"CAN 故障",data==null?"":data.optString("fault"));
        location(inspection,"巡检镜位",data==null?"":data.optString("inspection"));
        if(book==screen.orders&&lastOrderStatus.equals(screen.orderStatus()))return;
        book=screen.orders;lastOrderStatus=screen.orderStatus();faults.removeAllViews();
        Map<String,DashboardOrders.Item> open=new LinkedHashMap<>();
        if(book!=null)for(DashboardOrders.Item item:book.rows)if(item.status.open())open.putIfAbsent(item.mirror,item);
        count.setText(screen.ordersFresh()?"仿真故障镜位  "+open.size():screen.orderStatus());
        if(open.isEmpty()&&book!=null)faults.addView(v.text("暂无未结故障",17,MUTED,false));
        int shown=0;
        for(DashboardOrders.Item item:open.values()){
            if(++shown>10)break;
            v.rule(faults);
            LinearLayout line=v.row();line.setMinimumHeight(v.d(60));
            line.addView(v.text(item.mirror,17,INK,true),v.grow());
            line.addView(v.text(item.issue,15,MUTED,false),new LinearLayout.LayoutParams(0,W,1.5f));
            line.addView(v.text("定位",15,BLUE,true));
            line.setOnClickListener(x->host.locateOrder(item.mirror));v.feedback(line,8);
            faults.addView(line);
        }
    }
}
