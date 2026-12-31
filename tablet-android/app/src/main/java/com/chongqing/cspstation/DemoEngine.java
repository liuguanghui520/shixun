package com.chongqing.cspstation;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayDeque;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.Locale;
import java.util.Map;
import java.util.Set;

/** 仅限离线演示。02、10 走全站道路中心线，虚拟车位不代表实车反馈。 */
final class DemoEngine {
    private static final String READY = "READY", RUNNING = "RUNNING", PAUSED = "PAUSED", ENDED = "ENDED";
    private static final String CREATED = "已建单", SENT = "已派单", MOVING = "前往目标",
            WORKING = "作业中", DONE = "已完成";
    private static final String IDLE = "待命", PATROL = "巡检中", VISIT = "巡检打卡", RETURN = "返回起点";

    private final Car patrol = new Car("V07", -3.89971, -184.558804);
    private final Car repair = new Car("V02", 0, -180);
    private final Car wash = new Car("V10", 6.498512, -175.279575);
    private final Car[] cars = {patrol, repair, wash};
    // 计划中每个镜位唯一，未结单时计划与轮次锁定，跨运行仍用原镜号找原单。
    private final Map<String, JSONObject> open = new HashMap<>();
    private final Map<String, JSONObject> stops = new HashMap<>();
    private JSONArray plan = new JSONArray(), orders = new JSONArray(), visits = new JSONArray();
    private String status = READY, runId = "";
    private int round = 1, lap = 1, index;
    private long version = 1, runCount, clock;
    private boolean sector;
    private int sectorTime;

    DemoEngine(JSONObject saved) {
        if (saved == null) {
            setPlan(SectorRoute.plan());
            return;
        }
        if (!Station.VERSION.equals(saved.optString("mapVersion"))) {
            throw new IllegalArgumentException("离线存档的镜场版本不匹配");
        }
        version = saved.optLong("version");
        round = saved.optInt("round");
        lap = saved.optInt("lap");
        index = saved.optInt("index");
        runCount = saved.optLong("runCount");
        runId = saved.optString("runId");
        clock = saved.optLong("clock");
        status = saved.optString("status");
        if (RUNNING.equals(status)) {
            status = PAUSED;
            version++;
        }
        setPlan(copy(saved.optJSONArray("plan")));
        orders = copy(saved.optJSONArray("orders"));
        visits = copy(saved.optJSONArray("visits"));
        for (int i = sector ? 1 : 0; i < cars.length; i++) cars[i].restore(saved.optJSONArray("cars").optJSONObject(i));
        sectorTime = saved.optInt("sectorTime");
        boolean hasLeg = !IDLE.equals(patrol.phase);
        if (index < 0 || (sector ? index > plan.length() || sectorTime < 0
                || sectorTime >= SectorRoute.next(index)
                || (index > 0 && sectorTime < SectorRoute.next(index - 1))
                : index >= plan.length() || hasLeg != PAUSED.equals(status))) {
            throw new IllegalArgumentException("离线巡检进度无效");
        }
        // 仅保存一次工单。按创建顺序重建索引和两条 FIFO，避免恢复后重复派单。
        for (int i = 0; i < orders.length(); i++) {
            JSONObject order = orders.optJSONObject(i);
            String state = order.optString("state");
            // 1.0 的该状态已记录作业完工。沿用当时的时间，保留历史，不补造到点。
            if ("待复检".equals(state)) {
                finish(order, order.optLong("updatedAt"), "旧版作业已完工，按原完工时间结单");
                version++;
                continue;
            }
            if (!DONE.equals(state)) open.put(order.optString("mirrorId"), order);
            if (CREATED.equals(state)) worker(order).queue.addLast(order);
        }
        // 只更新未启动的旧版出厂示例。自选路线、正在进行的任务和全部历史保留。
        if (!saved.has("workflow") && READY.equals(status) && open.isEmpty() && plan.length()==3
                && presetAt(0,"H00125","BROKEN") && presetAt(1,"H00866","DIRTY") && presetAt(2,"H01234","NORMAL")) {
            setPlan(SectorRoute.plan());
            prepare();
            version++;
        }
    }

    private boolean presetAt(int i,String id,String preset) {
        JSONObject row=plan.optJSONObject(i);
        return id.equals(row.optString("mirrorId")) && preset.equals(row.optString("preset"));
    }

    JSONObject snapshot() {
        return snapshot(false);
    }

    JSONObject exportState() {
        return snapshot(true);
    }

    private JSONObject snapshot(boolean saving) {
        JSONArray fleet = new JSONArray();
        for (Car car : cars) fleet.put(sector && car==patrol ?
                SectorRoute.vehicle(sectorTime,index,status) : car.view(saving));
        JSONObject result = obj("mapVersion", Station.VERSION, "version", version, "round", round,
                "lap", lap, "runId", runId, "status", status, "index", index, "plan", copy(plan),
                "cars", fleet, "orders", copy(orders), "visits", copy(visits));
        set(result, "workflow", "roads-v3");
        if (sector) set(result, "sectorId", "S01-S02", "sectorTime", sectorTime);
        if (saving) set(result, "clock", clock, "runCount", runCount);
        return result;
    }

    private static JSONObject point(String mirror, String preset) {
        return obj("mirrorId", mirror, "preset", preset, "current", preset);
    }

    private void setPlan(JSONArray next) {
        plan = next;
        sector = SectorRoute.isSector(next);
        stops.clear();
        for (int i = 0; i < plan.length(); i++) {
            JSONObject row = plan.optJSONObject(i);
            stops.put(row.optString("mirrorId"), row);
        }
    }

    private String editError() {
        if (!open.isEmpty()) return "尚有未结工单，请按原路线继续巡检，等待作业车完工";
        if (RUNNING.equals(status) || PAUSED.equals(status)) return "请先结束当前巡检";
        return null;
    }

    String savePlan(JSONArray ordered) {
        String error = editError();
        if (error != null) return error;
        if (ordered == null || ordered.length() == 0) return "请至少添加一个巡检点";
        if (ordered.length() > Station.COUNT) return "巡检点数量超过全站镜位数";
        Set<String> seen = new HashSet<>();
        JSONArray next = new JSONArray();
        boolean changed = ordered.length() != plan.length();
        for (int i = 0; i < ordered.length(); i++) {
            JSONObject row = ordered.optJSONObject(i);
            if (row == null) return "第 " + (i + 1) + " 个巡检点无效";
            String id = row.optString("mirrorId"), preset = row.optString("preset");
            if (Station.parse(id) < 0) return "镜号须为 H00000 至 H25593";
            if (!seen.add(id)) return "镜位 " + id + " 重复，请只保留一次";
            if (!"NORMAL".equals(preset) && !"BROKEN".equals(preset) && !"DIRTY".equals(preset)) {
                return "请为 " + id + " 选择正常、破损或污渍";
            }
            next.put(point(id, preset));
            if (!changed) {
                JSONObject old = plan.optJSONObject(i);
                changed = !id.equals(old.optString("mirrorId")) || !preset.equals(old.optString("preset"));
            }
        }
        // 重存相同预设不能把已完工的镜位改回异常。
        if (!changed) return null;
        if (!runId.isEmpty()) round++;
        setPlan(next);
        prepare();
        version++;
        return null;
    }

    private void prepare() {
        status = READY;
        runId = "";
        sectorTime = 0;
        patrol.reset();
        lap = 1;
        index = 0;
    }

    String action(String verb) {
        if (verb == null) return "未知巡检操作";
        switch (verb) {
            case "START":
                if (RUNNING.equals(status) || PAUSED.equals(status)) return "当前巡检已启动";
                status = RUNNING;
                runId = "R-" + (++runCount);
                lap = 1;
                index = 0;
                sectorTime = 0;
                if (!sector) nextLeg();
                break;
            case "PAUSE":
                if (!RUNNING.equals(status)) return "当前没有运行中的巡检";
                status = PAUSED;
                break;
            case "RESUME":
                if (!PAUSED.equals(status)) return "当前巡检未暂停";
                status = RUNNING;
                break;
            case "END":
                if (!RUNNING.equals(status) && !PAUSED.equals(status)) return "当前没有巡检任务";
                status = ENDED;
                patrol.release();
                // 未结束的作业继续保留到下次 START。已完成任务的车沿路回库。
                break;
            case "RESET":
                String error = editError();
                if (error != null) return error;
                round++;
                prepare();
                for (Car car : cars) if (!RETURN.equals(car.phase)) car.reset();
                for (int i = 0; i < plan.length(); i++) {
                    JSONObject row = plan.optJSONObject(i);
                    set(row, "current", row.optString("preset"));
                }
                break;
            default:
                return "未知巡检操作";
        }
        if (RUNNING.equals(status)) clock = Math.max(clock, System.currentTimeMillis());
        version++;
        return null;
    }

    boolean returning() {
        return RETURN.equals(repair.phase) || RETURN.equals(wash.phase);
    }

    /** 同时推进三车，按最近的阶段边界切分增量。一次 tick 可以跨越多个到点或圈次。 */
    void tick(long millis) {
        if (millis <= 0 || PAUSED.equals(status)) return;
        if (!RUNNING.equals(status)) {
            if (!returning()) return;
            for (Car c : cars) {
                if (c == patrol || !RETURN.equals(c.phase)) continue;
                c.advance((int) Math.min(millis, c.remaining()));
                if (c.remaining() == 0) c.release();
            }
            version++;
            return;
        }
        while (millis > 0) {
            int step = sector ? SectorRoute.next(index)-sectorTime : patrol.remaining();
            if (!IDLE.equals(repair.phase)) step = Math.min(step, repair.remaining());
            if (!IDLE.equals(wash.phase)) step = Math.min(step, wash.remaining());
            step = (int) Math.min(step, millis);
            clock += step;
            millis -= step;
            for (Car car : cars) car.advance(step);
            // 同一毫秒到点和完工时先按原单打卡，随后由作业车结单。
            if (sector) {
                sectorTime += step;
                if (sectorTime == SectorRoute.next(index)) {
                    if (index < plan.length()) arrive();
                    else {
                        // 最后一镜后走完剩余排和 S01 回程，回到起点才递增圈次。
                        sectorTime = 0;
                        index = 0;
                        lap++;
                    }
                }
            } else if (patrol.remaining() == 0) advancePatrol();
            advanceWorker(repair);
            advanceWorker(wash);
        }
        version++;
    }

    private void nextLeg() {
        String mirror = plan.optJSONObject(index).optString("mirrorId");
        int p = Station.parse(mirror) * 2;
        // 单点循环（或恰在第一站重新启动）先返回起点，避免原地重复打卡。
        boolean sameStop = VISIT.equals(patrol.phase) && plan.length() == 1;
        boolean startingHere = IDLE.equals(patrol.phase)
                && patrol.x == Station.points[p] && patrol.y == Station.points[p + 1];
        if (sameStop || startingHere) {
            patrol.travel("", RETURN);
        } else {
            patrol.travel(mirror, PATROL);
        }
    }

    private void advancePatrol() {
        if (PATROL.equals(patrol.phase)) {
            arrive();
            patrol.begin(VISIT);
        } else {
            nextLeg();
        }
    }

    private void arrive() {
        JSONObject row = plan.optJSONObject(index);
        String mirror = row.optString("mirrorId"), type = row.optString("current");
        String visitId = "V-" + (visits.length() + 1);
        String result = "正常";
        JSONObject order = open.get(mirror);
        if (order != null) {
            result = "已有工单 · " + order.optString("state");
        } else if (!"NORMAL".equals(type)) {
            boolean broken = "BROKEN".equals(type);
            result = broken ? "发现破损" : "发现污渍";
            String id = String.format(Locale.ROOT, "WO-%04d", orders.length() + 1);
            order = obj("orderId", id, "round", round, "mirrorId", mirror, "type", type,
                    "vehicle", broken ? repair.id : wash.id, "createdAt", clock,
                    "discoveryVisitId", visitId, "history", new JSONArray());
            transition(order, CREATED, "07 " + result);
            orders.put(order);
            open.put(mirror, order);
            worker(order).queue.addLast(order);
        }
        visits.put(obj("visitId", visitId, "runId", runId, "lap", lap, "round", round,
                "mirrorId", mirror, "at", clock, "result", result,
                "orderId", order == null ? "" : order.optString("orderId")));
        if (++index == plan.length() && !sector) {
            lap++;
            index = 0;
        }
    }

    private Car worker(JSONObject order) {
        return repair.id.equals(order.optString("vehicle")) ? repair : wash;
    }

    private void transition(JSONObject order, String state, String detail) {
        transitionAt(order, state, detail, clock);
    }

    private static void transitionAt(JSONObject order, String state, String detail, long at) {
        set(order, "state", state, "updatedAt", at);
        order.optJSONArray("history").put(obj("at", at, "state", state, "detail", detail));
    }

    private void finish(JSONObject order, long at, String detail) {
        String mirror = order.optString("mirrorId");
        transitionAt(order, DONE, detail, at);
        open.remove(mirror);
        JSONObject stop = stops.get(mirror);
        if (stop != null && order.optInt("round") == round) set(stop, "current", "NORMAL");
    }

    private void advanceWorker(Car car) {
        if (!IDLE.equals(car.phase) && car.remaining() == 0) {
            JSONObject order = open.get(car.target);
            String task = car == repair ? "维修" : "清洗";
            switch (car.phase) {
                case SENT:
                    car.begin(MOVING);
                    transition(order, MOVING, "沿站内道路驶向 " + car.path.road + " 停靠点");
                    break;
                case MOVING:
                    car.begin(WORKING);
                    transition(order, WORKING, "已到 " + car.path.road + " 最近停靠点，开始" + task);
                    break;
                case WORKING:
                    finish(order, clock, car.id.substring(1) + " " + task + "演示完工，工单已完成");
                    car.release();
                    if (car.queue.isEmpty()) car.goHome();
                    break;
                case RETURN:
                    car.release();
                    break;
            }
        }
        // 检查本车 FIFO，不等待其他车型。返程中接到新单，从当前路段重新规划。
        if ((IDLE.equals(car.phase) || RETURN.equals(car.phase)) && !car.queue.isEmpty()) {
            JSONObject next = car.queue.removeFirst();
            car.orderId = next.optString("orderId");
            car.target = next.optString("mirrorId");
            car.path = RoadRouter.toMirror(car.x, car.y, car.target);
            car.begin(SENT);
            transition(next, SENT, car.id.substring(1) + " 接收演示任务");
        }
    }

    private static final class Car {
        final String id;
        final double homeX, homeY;
        final ArrayDeque<JSONObject> queue = new ArrayDeque<>();
        double x, y, startX, startY, endX, endY;
        String phase, target, orderId;
        RoadRouter.Path path;
        int elapsed;

        Car(String id, double homeX, double homeY) {
            this.id = id;
            this.homeX = homeX;
            this.homeY = homeY;
            reset();
        }

        void reset() {
            x = homeX;
            y = homeY;
            queue.clear();
            release();
        }

        void release() {
            orderId = target = "";
            path = null;
            begin(IDLE);
        }

        void goHome() {
            path = RoadRouter.toHome(x, y, homeX, homeY);
            begin(RETURN);
        }

        void begin(String phase) {
            this.phase = phase;
            elapsed = 0;
        }

        int duration() {
            switch (phase) {
                case SENT: case VISIT: return 1000;
                case WORKING: return "V02".equals(id) ? 10000 : 4000;
                case RETURN: case MOVING:
                    return path == null ? 6000 : Math.max(1, (int) Math.ceil(path.length * 1000 / 75));
                case PATROL: return 6000;
                default: return 0;
            }
        }

        int remaining() {
            return duration() - elapsed;
        }

        boolean travelling() {
            return PATROL.equals(phase) || RETURN.equals(phase) || MOVING.equals(phase);
        }

        void travel(String mirror, String phase) {
            target = mirror;
            startX = x;
            startY = y;
            int p = Station.parse(mirror) * 2;
            endX = p < 0 ? homeX : Station.points[p];
            endY = p < 0 ? homeY : Station.points[p + 1];
            begin(phase);
        }

        void advance(int millis) {
            if (IDLE.equals(phase)) return;
            elapsed += millis;
            if (!travelling()) return;
            double t = (double) elapsed / duration();
            if (path != null) {
                double[] location = path.at(t);
                x = location[0];
                y = location[1];
                return;
            }
            double fraction = t * t * (3 - 2 * t);
            x = remaining() == 0 ? endX : startX + fraction * (endX - startX);
            y = remaining() == 0 ? endY : startY + fraction * (endY - startY);
        }

        JSONObject view(boolean saving) {
            JSONArray route = new JSONArray();
            if (path != null) {
                route = path.json();
            } else if (travelling()) {
                route.put(xy(startX, startY)).put(xy(endX, endY));
            }
            int progress = duration() == 0 ? 0 : elapsed * 100 / duration();
            JSONObject car = obj("id", id, "x", x, "y", y, "phase", phase, "target", target,
                    "orderId", orderId, "progress", progress, "control", "AUTO",
                    "feedback", "DEMO", "reportedAt", 0, "route", route);
            if (path != null && !target.isEmpty()) {
                set(car, "stopRoad", path.road, "stopGapM", path.gap);
            }
            set(car,"elapsed",elapsed,"duration",duration());
            if (saving) set(car, "roadVersion", 1);
            return car;
        }

        void restore(JSONObject car) {
            x = car.optDouble("x");
            y = car.optDouble("y");
            target = car.optString("target");
            orderId = car.optString("orderId");
            phase = car.optString("phase");
            elapsed = car.optInt("elapsed", -1);
            if (!"V07".equals(id)) restoreRoad(car);
            // 活动阶段必须有剩余时间，否则 tick 无法消耗下一个增量。
            boolean allowed = IDLE.equals(phase) || ("V07".equals(id)
                    ? PATROL.equals(phase) || VISIT.equals(phase) || RETURN.equals(phase)
                    : SENT.equals(phase) || MOVING.equals(phase) || WORKING.equals(phase) || RETURN.equals(phase));
            if (!id.equals(car.optString("id")) || !allowed || elapsed < 0
                    || (IDLE.equals(phase) ? elapsed != 0 : remaining() <= 0)) {
                throw new IllegalArgumentException("离线车辆进度无效：" + id);
            }
            if (travelling() && path == null) {
                JSONArray path = car.optJSONArray("route");
                startX = path.optJSONArray(0).optDouble(0);
                startY = path.optJSONArray(0).optDouble(1);
                endX = path.optJSONArray(1).optDouble(0);
                endY = path.optJSONArray(1).optDouble(1);
            }
        }

        private void restoreRoad(JSONObject car) {
            if (IDLE.equals(phase)) {
                // 旧版车会停在镜心。已结束的车恢复到原车位，历史单保留。
                x = homeX;
                y = homeY;
                return;
            }
            if (car.optInt("roadVersion") == 1) {
                path = new RoadRouter.Path(car.optJSONArray("route"), car.optString("stopRoad"),
                        car.optDouble("stopGapM", 0));
                return;
            }
            // 旧版快照的路线是穿越镜场的直线，升级时保留阶段和该阶段进度比例。
            path = RoadRouter.toMirror(homeX, homeY, target);
            int oldDuration = MOVING.equals(phase) ? 5000 : WORKING.equals(phase) ? 6000 : 1000;
            if (elapsed < 0 || elapsed >= oldDuration) throw new IllegalArgumentException("旧作业车进度无效");
            elapsed = (int) ((long) elapsed * duration() / oldDuration);
            double[] pos = path.at(WORKING.equals(phase) ? 1 :
                    MOVING.equals(phase) ? (double) elapsed / duration() : 0);
            x = pos[0];
            y = pos[1];
        }
    }

    private static JSONArray xy(double x, double y) {
        return new JSONArray().put((Object) x).put((Object) y);
    }

    private static JSONObject obj(Object... pairs) {
        JSONObject result = new JSONObject();
        set(result, pairs);
        return result;
    }

    private static void set(JSONObject dest, Object... pairs) {
        try {
            for (int i = 0; i < pairs.length; i += 2) dest.put((String) pairs[i], pairs[i + 1]);
        } catch (JSONException e) {
            throw new IllegalStateException("演示数据格式错误", e);
        }
    }

    // 快照不共享可变对象，也不在每一帧把全部历史记录转成字符串再解析。
    private static JSONArray copy(JSONArray src) {
        JSONArray result = new JSONArray();
        for (int i = 0; i < src.length(); i++) {
            JSONObject row = src.optJSONObject(i);
            JSONObject clone = new JSONObject();
            Iterator<String> keys = row.keys();
            while (keys.hasNext()) {
                String key = keys.next();
                Object value = row.opt(key);
                set(clone, key, value instanceof JSONArray ? copy((JSONArray) value) : value);
            }
            result.put(clone);
        }
        return result;
    }
}
