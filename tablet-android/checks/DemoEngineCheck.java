package com.chongqing.cspstation;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** JVM 入口由 RunCheck 预先加载 Station.points。无文件、设备、网络或真实计时依赖。 */
public final class DemoEngineCheck {
    private static final String A = "H00125", B = "H00866", C = "H01234";
    private static final String[] STATES = {"已建单", "已派单", "前往目标", "作业中", "已完成"};

    public static void main(String[] args) {
        try {
            planAndActions();
            roadsAndSector();
            queueAndReroute();
            legacy();
            System.out.println("Passed roads, stops, queues, return, resume, migration, sector 2x559");
        } catch (JSONException e) {
            throw new AssertionError(e);
        }
    }

    private static void check(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static void success(String reason) {
        check(reason == null, "操作意外失败 " + reason);
    }

    private static void reject(String reason) {
        check(reason != null && !reason.isEmpty(), "无效操作应返回原因");
    }

    private static JSONObject point(String id, String preset) throws JSONException {
        return new JSONObject().put("mirrorId", id).put("preset", preset);
    }

    private static JSONObject row(JSONObject s, String array, int n) {
        return s.optJSONArray(array).optJSONObject(n);
    }

    private static String state(JSONObject s, int n) {
        return row(s, "orders", n).optString("state");
    }

    private static JSONObject car(JSONObject s, String id) {
        for (int i = 0; i < 3; i++) {
            JSONObject car = row(s, "cars", i);
            if (id.equals(car.optString("id"))) return car;
        }
        throw new AssertionError("缺少 " + id);
    }

    private static void planAndActions() throws JSONException {
        DemoEngine e = new DemoEngine(null);
        JSONObject initial = e.snapshot();
        check("READY".equals(initial.optString("status")) && initial.optInt("version") == 1
                && Station.VERSION.equals(initial.optString("mapVersion")), "初始快照");
        for (String id : new String[]{"V07", "V02", "V10"}) {
            JSONObject v = car(initial, id);
            check("AUTO".equals(v.optString("control")) && "DEMO".equals(v.optString("feedback"))
                    && v.optLong("reportedAt") == 0 && v.optJSONArray("route").length() == 0, id);
        }
        for (String verb : new String[]{null, "X", "END", "PAUSE", "RESUME"}) reject(e.action(verb));
        reject(e.savePlan(null));
        reject(e.savePlan(new JSONArray()));
        reject(e.savePlan(new JSONArray().put(17)));
        for (String id : new String[]{"", "125", "H25594", "H0012", "h00125", "H００００１"}) {
            reject(e.savePlan(new JSONArray().put(point(id, "NORMAL"))));
        }
        reject(e.savePlan(new JSONArray().put(point(A, "UNKNOWN"))));
        reject(e.savePlan(new JSONArray().put(point(B, "NORMAL")).put(point(B, "DIRTY"))));
        e.tick(90000);
        check(initial.toString().equals(e.snapshot().toString()), "失败操作及待命期间不改变状态");
        JSONArray input = new JSONArray().put(point("H25593", "NORMAL").put("current", "DIRTY"))
                .put(point("H00000", "BROKEN"));
        success(e.savePlan(input));
        input.optJSONObject(0).put("preset", "DIRTY");
        JSONObject s = e.snapshot();
        check(s.optJSONArray("orders").length() == 0 && s.optJSONArray("visits").length() == 0
                && "NORMAL".equals(row(s, "plan", 0).optString("current"))
                && "NORMAL".equals(row(s, "plan", 0).optString("preset")), "保存只接收镜号与预设，独立持有");
        success(e.action("START"));
        reject(e.action("START"));
        reject(e.savePlan(input));
        reject(e.action("RESET"));
        e.tick(6000);
        check("H25593".equals(row(e.snapshot(), "visits", 0).optString("mirrorId"))
                && e.snapshot().optJSONArray("orders").length() == 0, "保持自定义顺序");
        e.tick(35000);
        s = e.snapshot();
        check(s.optJSONArray("visits").length() == 6 && s.optJSONArray("orders").length() == 1,
                "自定义路线连续三圈");
        for (int i = 0; i < 6; i++) {
            check((i % 2 == 0 ? "H25593" : "H00000").equals(row(s, "visits", i).optString("mirrorId")),
                    "作业车完工不改变固定路线");
        }
    }

    private static void roadCar(JSONObject car, double length, double stopX, double stopY) {
        JSONArray path=car.optJSONArray("route");
        check("R02".equals(car.optString("stopRoad")) && Math.abs(car.optDouble("stopGapM")-12)<.002,
                "两处边缘镜均应在 R02 停靠");
        check(path.length()>100, "必须按弧线采样");
        RoadRouter.Path r=new RoadRouter.Path(path,"R02",12);
        check(Math.abs(r.length-length)<.04, "路线长度应与全站 route.js 独立计算一致 "+r.length);
        double[] end=r.at(1);
        check(Math.hypot(end[0]-stopX,end[1]-stopY)<.01,"停车点不在道路投影");
        for(int j=0;j<=500;j++){
            double[] p=r.at(j/500.0);
            double radius=Math.hypot(p[0],p[1]);
            double angle=Math.atan2(p[0],p[1]);
            double radial=radius*Math.abs(Math.sin(angle-Math.rint(angle/(Math.PI/4))*Math.PI/4));
            // 起始车位在 R01 路幅内；其余路线必须落在中心线上，弧段离散误差小于 2 cm。
            check((j<6&&Math.abs(radius-180)<=8.001)||Math.abs(radius-180)<.02||
                  Math.abs(radius-350)<.02||radial<.02,"出现路外直线");
        }
    }

    private static void atHome(JSONObject s) {
        for(String id:new String[]{"V02","V10"}){
            JSONObject c=car(s,id);
            boolean repair=id.equals("V02");
            check("待命".equals(c.optString("phase"))&&c.optString("orderId").isEmpty()
                && Math.hypot(c.optDouble("x")-(repair?0:6.498512),c.optDouble("y")-(repair?-180:-175.279575))<1e-6,
                id+" 未回到独立起点");
        }
    }

    private static void roadsAndSector() throws JSONException {
        DemoEngine e=new DemoEngine(null);
        JSONObject s=e.snapshot();
        check(SectorRoute.isSector(s.getJSONArray("plan"))&&s.getJSONArray("orders").length()==0,"默认扇区");
        success(e.action("START"));
        e.tick(8000);
        s=e.snapshot();
        check(s.getJSONArray("orders").length()==2,"首排两端发现两单");
        check(row(s,"orders",0).getString("mirrorId").equals("H02360")
             &&row(s,"orders",1).getString("mirrorId").equals("H02336"),"边缘异常");
        roadCar(car(s,"V02"),751.788,16.30579,349.61997);
        roadCar(car(s,"V10"),604.451,238.55546,256.10797);
        check("前往目标".equals(state(s,0))&&"前往目标".equals(state(s,1)),"行车中不得提前作业");
        success(e.action("PAUSE"));
        String paused=e.exportState().toString();
        e.tick(20000);
        check(paused.equals(e.exportState().toString()),"暂停时巡检和作业车均静止");
        e=new DemoEngine(new JSONObject(paused));
        check(e.snapshot().getInt("sectorTime")==8000,"重启恢复同排同里程");
        success(e.action("RESUME"));
        e.tick(8000);
        s=e.snapshot();
        for(int i=0;i<2;i++){
            JSONObject c=car(s,i==0?"V02":"V10");
            check("作业中".equals(state(s,i))&&Math.abs(Math.hypot(c.getDouble("x"),c.getDouble("y"))-350)<.001,"到路边后才作业");
        }
        e.tick(4000);
        s=e.snapshot();
        check("作业中".equals(state(s,0))&&"已完成".equals(state(s,1))&&"返回起点".equals(car(s,"V10").getString("phase")),"10 先完工即独立返程");
        e.tick(3000);
        s=e.snapshot();
        for(int i=0;i<2;i++){
            check("已完成".equals(state(s,i))&&"返回起点".equals(car(s,i==0?"V02":"V10").getString("phase")),"空闲返程");
            JSONArray history=row(s,"orders",i).getJSONArray("history");
            check(history.length()==STATES.length,"无额外工单状态");
            for(int j=0;j<STATES.length;j++)check(history.getJSONObject(j).getString("state").equals(STATES[j]),"工单状态");
        }
        DemoEngine stopped=new DemoEngine(new JSONObject(e.exportState().toString()));
        success(stopped.action("END"));
        stopped.tick(25000);
        atHome(stopped.snapshot());
        e.tick(10000); atHome(e.snapshot());
        e.tick(SectorRoute.lapTime()-33001);
        s=e.snapshot();
        check(s.getInt("index")==559&&s.getInt("lap")==1&&"返回起点".equals(car(s,"V07").getString("phase")),"07 回到起点才算一圈");
        e=new DemoEngine(new JSONObject(e.exportState().toString()));
        success(e.action("RESUME"));
        e.tick(1);
        check(e.snapshot().getInt("lap")==2&&e.snapshot().getInt("index")==0,"下一圈从起点开始");
        e.tick(SectorRoute.lapTime());
        s=e.snapshot();
        check(s.getJSONArray("visits").length()==1118&&s.getJSONArray("orders").length()==2,"两圈无漏打卡或重复单");
        for(int i=0;i<1118;i++){
            JSONObject v=row(s,"visits",i);
            check(v.getString("mirrorId").equals(row(s,"plan",i%559).getString("mirrorId"))&&v.getInt("lap")==1+i/559,"顺序和圈次");
            if(i>=559)check("正常".equals(v.getString("result")),"下一圈应正常");
        }
        success(e.action("END")); success(e.action("RESET"));
        check(e.snapshot().getJSONArray("orders").length()==2&&"DIRTY".equals(row(e.snapshot(),"plan",24).getString("current")),"保留历史恢复边缘异常");
    }

    private static void queueAndReroute() throws JSONException {
        // 两台车分别在已有排队和已走上回程路时接到新任务。
        for(int offset:new int[]{1,4}){
            DemoEngine e=new DemoEngine(null);
            JSONArray p=new JSONArray().put(point("H02360","BROKEN"));
            for(int i=1;i<offset;i++)p.put(point(Station.label(2360-i),"NORMAL"));
            p.put(point("H02336","BROKEN"));
            success(e.savePlan(p));success(e.action("START"));
            e.tick(33999);
            JSONObject before=e.snapshot();
            JSONObject from=car(before,"V02");
            if(offset==1)check(!"返回起点".equals(from.optString("phase"))&&!"已建单".equals(state(before,1)),"排队任务不可先回基地");
            else check("返回起点".equals(from.optString("phase")),"最后一单完成应返程");
            e.tick(1);
            JSONObject after=e.snapshot(),to=car(after,"V02");
            if(offset==4)check("已派单".equals(state(after,1))&&Math.hypot(to.getDouble("x")-from.getDouble("x"),to.getDouble("y")-from.getDouble("y"))<.1,"返程中接单不可跳位");
            e.tick(50000);
            JSONObject s=e.snapshot();
            atHome(s);
            check(s.getJSONArray("orders").length()==2&&"已完成".equals(state(s,1)),"同车队列执行完毕");
        }
    }

    private static void legacy() throws JSONException {
        DemoEngine e=new DemoEngine(null);
        JSONArray old=new JSONArray().put(point(A,"BROKEN")).put(point(B,"DIRTY")).put(point(C,"NORMAL"));
        success(e.savePlan(old));
        JSONObject ready=e.exportState();
        ready.remove("workflow");
        check(SectorRoute.isSector(new DemoEngine(ready).snapshot().getJSONArray("plan")),"旧版默认路线升级");
        success(e.action("START"));e.tick(60000);success(e.action("END"));
        JSONObject saved=e.exportState();
        JSONObject order=row(saved,"orders",0);
        order.put("state","待复检");
        row(order,"history",4).put("state","待复检");
        row(saved,"plan",0).put("current","BROKEN");
        DemoEngine converted=new DemoEngine(saved);
        JSONObject once=converted.exportState();
        check("已完成".equals(state(once,0))&&"NORMAL".equals(row(once,"plan",0).optString("current")),"旧已完工单恢复");
        check(row(new DemoEngine(once).snapshot(),"orders",0).getJSONArray("history").length()==6,"只迁移一次");
        check(once.getJSONArray("visits").length()==saved.getJSONArray("visits").length(),"不伪造到点");
    }
}
