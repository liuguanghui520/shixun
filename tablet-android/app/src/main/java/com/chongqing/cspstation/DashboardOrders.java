package com.chongqing.cspstation;

import java.io.IOException;
import java.util.*;
import org.json.*;

/** Immutable projection of the dashboard. Never copied into the local route or driving state. */
final class DashboardOrders {
    enum Status {
        pending("待处理"), active("执行中"), help("待人工处理"), done("已完成"), skipped("已跳过");
        final String label;
        Status(String label){this.label=label;}
        boolean open(){return this!=done && this!=skipped;}
    }
    enum Fault {
        heat("设备过热"), part("零件损坏"), angle("角度偏差"), dust("镜面积灰"), other("其他故障");
        final String label;
        Fault(String label){this.label=label;}
    }
    static final class Item {
        final int id,priority;
        final String mirror,vehicle,issue;
        final Fault fault;
        final Status status;
        final boolean pinned;
        final long created,updated;

        Item(JSONObject row) throws JSONException, IOException {
            id=row.getInt("id");
            mirror=row.getString("device");
            vehicle=row.isNull("vehicle")?"":row.getString("vehicle");
            priority=row.getInt("priority");
            pinned=row.getBoolean("pin");
            created=row.getLong("created");
            updated=row.getLong("updated");
            status=Status.valueOf(row.getString("status"));
            fault=Fault.valueOf(row.getString("type"));
            int part=row.optInt("part",0);
            if(id<=0||Station.parse(mirror)<0||priority<1||priority>4||created<=0||updated<=0||
                    part<0||part>3||(!vehicle.isEmpty()&&!vehicle.matches("V(0[1-9]|[1-5][0-9]|6[0-4])")))
                throw new IOException("工单字段无效");
            issue=fault.label+(fault==Fault.part&&part>0?" · 零件 "+part:"");
        }
    }
    final String revision;
    final List<Item> rows;
    final int open;
    private DashboardOrders(String revision,List<Item> rows,int open){
        this.revision=revision;this.rows=Collections.unmodifiableList(rows);this.open=open;
    }
    static DashboardOrders parse(JSONObject frame,DashboardOrders previous) throws JSONException, IOException {
        String revision=frame.getString("revision");
        if(!revision.matches("[a-f0-9-]{36}"))throw new IOException("工单版本无效");
        if(previous!=null&&revision.equals(previous.revision))return previous;
        JSONArray data=frame.getJSONArray("orders");
        List<Item> items=new ArrayList<>(data.length());
        int last=0,open=0;
        for(int i=0;i<data.length();i++){
            Item item=new Item(data.getJSONObject(i));
            if(item.id<=last)throw new IOException("工单序号无效");
            last=item.id;
            if(item.status.open())open++;
            items.add(item);
        }
        Collections.reverse(items);
        return new DashboardOrders(revision,items,open);
    }
}
