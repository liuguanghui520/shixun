package com.chongqing.cspstation;

import org.json.*;
import java.util.*;

/** Strictly read-only projection of the existing 5233 BoardView. No order or demo mutation. */
final class BoardData {
    static final long TTL=6000;
    final String message;
    final long at;
    final Map<String,Integer> fields=new LinkedHashMap<>();
    private BoardData(String msg,long stamp){message=msg;at=stamp;}
    private static long number(Object o){return o instanceof Long||o instanceof Integer?((Number)o).longValue():-1;}
    private static JSONObject unique(JSONArray list,String id){
        if(list==null)return null;
        JSONObject match=null;
        for(int i=0;i<list.length();i++){
            JSONObject o=list.optJSONObject(i);
            if(o!=null&&id.equals(o.optString("id"))){
                if(match!=null)return null;
                match=o;
            }
        }
        return match;
    }
    static BoardData parse(JSONObject root,long now){
        BoardData invalid=new BoardData("数据源不匹配，请核对 5233 只读服务",0);
        if(root==null||!"cloud".equals(root.optString("source"))||!Boolean.FALSE.equals(root.opt("testDevice")))return invalid;
        long server=number(root.opt("now"));
        if(server<=0||Math.abs(now-server)>TTL)return new BoardData("时间无效，请核对手机和电脑时间",0);
        JSONObject car=unique(root.optJSONArray("cars"),"V02");
        if(car==null)return invalid;
        String state=car.optString("status");
        if("waiting".equals(state)||"unconfigured".equals(state))return new BoardData("等待 02 实板网关上报",0);
        if("stale".equals(state))return new BoardData("反馈过期",0);
        if(!"fresh".equals(state))return new BoardData("暂无有效反馈",0);
        JSONObject ctrl=root.optJSONObject("control");
        if(ctrl==null||!"V02".equals(ctrl.optString("vehicle"))||ctrl.optJSONArray("commands")==null||
                ctrl.optJSONArray("commands").length()!=0)return invalid;
        JSONObject service=unique(car.optJSONArray("services"),"RepairCar");
        if(service==null)return invalid;
        long at=number(service.opt("at"));
        if(!Boolean.FALSE.equals(service.opt("stale"))||at<=0||at>server||at>now||now-at>TTL||server-at>TTL)
            return new BoardData("反馈过期或时间无效",0);
        JSONObject f=service.optJSONObject("fields");if(f==null)return invalid;
        BoardData value=new BoardData("收到有效上报",at);
        for(String k:new String[]{"CAN 在线","车辆已启用","运动标志","急停标志","任务标志","工单号","剩余任务数","维修状态码","维修结果码"}){
            long num=number(f.opt(k));
            long limit=k.equals("工单号")?Integer.MAX_VALUE:k.equals("剩余任务数")?65535:k.endsWith("码")?255:1;
            if(num>=0&&num<=limit)value.fields.put(k,(int)num);
        }
        return value.fields.isEmpty()?invalid:value;
    }
}
