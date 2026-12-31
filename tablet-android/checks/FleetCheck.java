package com.chongqing.cspstation;
import org.json.*;
public final class FleetCheck {
    static final long NOW=1798598650000L;
    static JSONObject fixture()throws Exception{
        JSONObject f=new JSONObject().put("CAN 在线",1).put("任务标志",1).put("工单号",7).put("模拟温度",28);
        JSONObject s=new JSONObject().put("id","RepairCar").put("at",NOW-100).put("stale",false).put("fields",f);
        JSONObject v=new JSONObject().put("id","V02").put("status","fresh").put("services",new JSONArray().put(s));
        return new JSONObject().put("cars",new JSONArray().put(v)).put("now",NOW).put("source","cloud")
            .put("testDevice",false).put("control",new JSONObject().put("vehicle","V02").put("commands",new JSONArray()));
    }
    static void reject(JSONObject o){assert BoardData.parse(o,NOW).fields.isEmpty();}
    public static void main(String[] args)throws Exception{
        BoardData d=BoardData.parse(fixture(),NOW);
        assert d.fields.size()==3&&d.fields.get("工单号")==7&&!d.fields.containsKey("模拟温度");
        reject(fixture().put("source","demo"));reject(fixture().put("testDevice",true));
        reject(fixture().put("now",NOW-6100));
        JSONObject o=fixture();o.getJSONObject("control").getJSONArray("commands").put("Drive");reject(o);
        o=fixture();o.getJSONArray("cars").getJSONObject(0).put("id","V10");reject(o);
        o=fixture();o.getJSONArray("cars").getJSONObject(0).getJSONArray("services").getJSONObject(0).put("at",NOW-6001);reject(o);
        o=fixture();o.getJSONArray("cars").getJSONObject(0).getJSONArray("services").getJSONObject(0).put("stale",true);reject(o);
        o=fixture();o.getJSONArray("cars").put(o.getJSONArray("cars").getJSONObject(0));reject(o);
        System.out.println("Board projection OK: valid, demo, test device, clock, controls, wrong car, old, stale, duplicate");
    }
}
