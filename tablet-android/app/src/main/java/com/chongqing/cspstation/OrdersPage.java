package com.chongqing.cspstation;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.Menu;
import android.view.View;
import android.view.ViewGroup;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.Locale;

/** Read-only projection of the shared snapshot. All calls come from the UI thread. */
final class OrdersPage extends FrameLayout {
    interface Listener {
        void onLocate(String mirrorId);
        void onHumanConfirm(String orderId);
    }

    private static final int BG = 0xfff1f5f3, WHITE = 0xffffffff, PINE = 0xff103e38;
    private static final int GREEN = 0xff097566, BLUE = 0xff256bb5, ORANGE = 0xffba591b;
    private static final int INK = 0xff142d2a, MUTED = 0xff526b66, LINE = 0xffdae6e1;
    private static final int MATCH = ViewGroup.LayoutParams.MATCH_PARENT;
    private static final int WRAP = ViewGroup.LayoutParams.WRAP_CONTENT;
    private static final int PAGE_SIZE = 10;
    private static final String DONE = "已完成";
    private static final String HUMAN = "待人工确认";
    private static final String[] CARS = {"", "V02", "V10"};
    private static final String[] TYPES = {"", "BROKEN", "DIRTY"};
    private static final String[] STATES = {"", "已建单", "已派单", "前往目标", "作业中", HUMAN, DONE};

    private final Listener listener;
    private final SimpleDateFormat clock = new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.CHINA);
    private JSONObject snapshot;
    private JSONArray orders, cars, visits;

    OrdersPage(Context context, Listener listener) {
        super(context);
        this.listener = listener;
        setBackgroundColor(BG);
        addView(new Index());
        top().refresh();
    }

    void bind(JSONObject snapshot) {
        this.snapshot = snapshot;
        orders = array(snapshot, "orders");
        cars = array(snapshot, "cars");
        visits = array(snapshot, "visits");
        top().refresh();
    }

    void openVehicle(String id) { show("vehicle", id, true); }
    void openOrder(String orderId) { show("order", orderId, true); }

    boolean back() {
        if (getChildCount() <= 1) return false;
        removeViewAt(getChildCount() - 1);
        top().setVisibility(VISIBLE);
        top().refresh();
        return true;
    }

    private Sheet top() { return (Sheet) getChildAt(getChildCount() - 1); }

    // External links start at the index. Following links within the page preserves
    // the previous scroll view, and a link back to an open item reuses that view.
    private void show(String kind, String id, boolean external) {
        if (TextUtils.isEmpty(id)) return;
        String key = kind + "/" + id;
        if (external && getChildCount() > 2) removeViews(2, getChildCount() - 2);
        for (int i = getChildCount() - 1; i > 0; i--) {
            Sheet page = (Sheet) getChildAt(i);
            if (key.equals(page.key)) {
                if (page != top()) removeViews(i + 1, getChildCount() - i - 1);
                page.setVisibility(VISIBLE);
                page.refresh();
                return;
            }
        }
        if (external && getChildCount() > 1) removeViewAt(1);
        Sheet next = "vehicle".equals(kind) ? new Vehicle(id) : new Order(id);
        top().setVisibility(GONE);
        addView(next);
        next.refresh();
    }

    private abstract class Sheet extends ScrollView {
        final LinearLayout body = column();
        final String key;
        final String title;

        Sheet(String key, String title) {
            super(OrdersPage.this.getContext());
            this.key = key;
            this.title = title;
            setClipToPadding(false);
            addView(body, new FrameLayout.LayoutParams(MATCH, WRAP));
            if (!key.isEmpty()) {
                TextView back = label("‹  返回" + top().title, 15, GREEN, true);
                back.setGravity(Gravity.CENTER_VERTICAL);
                back.setMinimumHeight(dp(48));
                action(back, v -> back());
                body.addView(back, params(WRAP, WRAP, 0));
            }
        }

        @Override protected void onMeasure(int widthSpec, int heightSpec) {
            int side = Math.max(dp(16), (MeasureSpec.getSize(widthSpec) - dp(740)) / 2);
            body.setPadding(side, key.isEmpty() ? dp(14) : 0, side, dp(28));
            super.onMeasure(widthSpec, heightSpec);
        }

        abstract void refresh();
    }

    private final class Index extends Sheet {
        private final TextView current, history, carFilter, typeFilter, stateFilter, reset, summary;
        private final Feed feed;
        private int car, type, state;

        Index() {
            super("", "工单中心");
            LinearLayout tabs = line();
            tabs.setBackground(round(0xffdfeae5, 14, 0));
            pad(tabs, 4, 4);
            body.addView(tabs);
            current = segment(tabs, v -> selectState(0));
            history = segment(tabs, v -> selectState(STATES.length - 1));

            LinearLayout filters = line();
            add(body, filters, 12);
            carFilter = filter(filters, "执行车辆", new String[]{"全部车辆", "02 维修车", "10 清洗车"}, 0);
            typeFilter = filter(filters, "异常类型", new String[]{"全部类型", "破损", "污渍"}, 1);
            stateFilter = filter(filters, "工单状态", new String[]{"全部状态", "已建单", "已派单", "前往目标", "作业中", HUMAN, DONE}, 2);

            LinearLayout bar = line();
            body.addView(bar);
            summary = label("", 13, MUTED, false);
            summary.setGravity(Gravity.CENTER_VERTICAL);
            summary.setMinimumHeight(dp(48));
            flex(bar, summary);
            reset = label("清除筛选", 14, GREEN, true);
            reset.setMinimumHeight(dp(48));
            reset.setGravity(Gravity.CENTER);
            action(reset, v -> {
                car = type = 0;
                selectState(isHistory() ? STATES.length - 1 : 0);
            });
            bar.addView(reset);
            feed = new Feed(this);
            body.addView(feed);
            switchTabs();
        }

        private TextView segment(LinearLayout parent, OnClickListener click) {
            TextView button = label("", 15, PINE, true);
            button.setMinimumHeight(dp(48));
            button.setGravity(Gravity.CENTER);
            action(button, click);
            flex(parent, button);
            return button;
        }

        private TextView filter(LinearLayout parent, String title, String[] options, int field) {
            TextView button = button("", WHITE, INK);
            button.setTextSize(14);
            pad(button, 3, 5);
            button.setBackground(round(WHITE, 11, LINE));
            action(button, v -> {
                PopupMenu popup = new PopupMenu(getContext(), v);
                int selected = field == 0 ? car : field == 1 ? type : state;
                for (int i = 0; i < options.length; i++) {
                    popup.getMenu().add(Menu.NONE, i, i, options[i]);
                }
                popup.getMenu().setGroupCheckable(Menu.NONE, true, true);
                popup.getMenu().findItem(selected).setChecked(true);
                popup.setOnMenuItemClickListener(item -> {
                    int index = item.getItemId();
                    if (field == 0) car = index;
                    if (field == 1) type = index;
                    selectState(field == 2 ? index : state);
                    return true;
                });
                popup.show();
            });
            button.setTag(title);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, MATCH, 1);
            lp.leftMargin = field == 0 ? 0 : dp(6);
            parent.addView(button, lp);
            return button;
        }

        private boolean isHistory() { return DONE.equals(STATES[state]); }

        private void selectState(int index) {
            state = index;
            switchTabs();
            feed.page = 0;
            scrollTo(0, 0);
            refresh();
        }

        private void switchTabs() {
            for (TextView tab : new TextView[]{current, history}) {
                boolean active = (tab == history) == isHistory();
                tab.setSelected(active);
                tab.setTextColor(active ? WHITE : PINE);
                tab.setBackground(active ? round(PINE, 11, 0) : null);
            }
            filterLabel(carFilter, car == 0 ? "全部车辆" : carName(CARS[car]));
            filterLabel(typeFilter, type == 0 ? "全部类型" : fault(TYPES[type]));
            filterLabel(stateFilter, state == 0 ? "全部状态" : STATES[state]);
            reset.setVisibility(car != 0 || type != 0 || state != 0 && !isHistory() ? VISIBLE : GONE);
        }

        private void filterLabel(TextView button, String value) {
            button.setText(value + " ⌄");
            button.setContentDescription(button.getTag() + "，" + value + "，点按筛选");
        }

        @Override void refresh() {
            ArrayList<JSONObject> matches = new ArrayList<>();
            int closed = 0, active = 0;
            for (int i = length(orders) - 1; i >= 0; i--) {
                JSONObject o = orders.optJSONObject(i);
                if (o == null) continue;
                String stage = str(o, "state");
                boolean done = DONE.equals(stage);
                if (done) closed++; else active++;
                if (done != isHistory() || state != 0 && !STATES[state].equals(stage)) continue;
                if (car != 0 && !CARS[car].equals(str(o, "vehicle"))) continue;
                if (type != 0 && !TYPES[type].equals(str(o, "type"))) continue;
                matches.add(o);
            }
            put(current, "当前工单  " + active);
            put(history, "历史工单  " + closed);
            put(summary, "共 " + matches.size() + " 单  ·  最新建单在前");
            boolean filtered = reset.getVisibility() == VISIBLE;
            String empty = isHistory() ? "暂无历史工单" : "暂无当前工单";
            String tip = isHistory() ? "02 维修或 10 清洗完工后，工单自动转入历史记录。"
                    : "07 号按固定路线循环巡检。发现破损或污渍后，可在这里跟踪工单。";
            if (filtered) {
                empty = "没有匹配的工单";
                tip = "请调整车辆、类型或状态筛选条件。";
            }
            feed.update(matches, orders == null ? "等待工单数据" : empty, orders == null ? "" : tip);
        }
    }

    /** Keep the same scroll view, filters and row views across two updates per second. */
    private final class Feed extends LinearLayout {
        final ArrayList<Tile> tiles = new ArrayList<>();
        final LinearLayout rows = column(), empty = card(), pager = line();
        final TextView noRows = label("", 17, INK, true);
        final TextView hint = label("", 14, MUTED, false);
        final TextView previous, count, next;
        int page;

        Feed(Sheet owner) {
            super(OrdersPage.this.getContext());
            setOrientation(VERTICAL);
            addView(rows);
            pad(empty, 22, 30);
            noRows.setGravity(Gravity.CENTER);
            hint.setGravity(Gravity.CENTER);
            empty.addView(noRows);
            add(empty, hint, 8);
            addView(empty);
            previous = button("上一页", WHITE, GREEN);
            next = button("下一页", WHITE, GREEN);
            count = label("", 14, MUTED, true);
            count.setGravity(Gravity.CENTER);
            pager.addView(previous);
            flex(pager, count);
            pager.addView(next);
            addView(pager);
            action(previous, v -> turn(owner, -1));
            action(next, v -> turn(owner, 1));
        }

        private void turn(Sheet owner, int delta) {
            page += delta;
            owner.refresh();
            owner.scrollTo(0, owner instanceof Index ? 0 : getTop());
        }

        void update(ArrayList<JSONObject> data, String title, String tip) {
            int pages = (data.size() + PAGE_SIZE - 1) / PAGE_SIZE;
            page = Math.max(0, Math.min(page, pages - 1));
            int start = page * PAGE_SIZE;
            int size = Math.min(PAGE_SIZE, data.size() - start);
            empty.setVisibility(size == 0 ? VISIBLE : GONE);
            pager.setVisibility(pages > 1 ? VISIBLE : GONE);
            if (size == 0) {
                put(noRows, title);
                put(hint, tip);
                hint.setVisibility(tip.isEmpty() ? GONE : VISIBLE);
            }
            if (pages > 1) {
                put(count, (page + 1) + " / " + pages);
                enable(previous, page > 0);
                enable(next, page + 1 < pages);
            }
            while (tiles.size() < size) tiles.add(new Tile(rows));
            for (int i = 0; i < tiles.size(); i++) {
                Tile tile = tiles.get(i);
                tile.panel.setVisibility(i < size ? VISIBLE : GONE);
                if (i < size) tile.update(data.get(start + i));
            }
        }
    }

    private final class Tile {
        final LinearLayout panel = card();
        final TextView mirror = label("", 19, PINE, true), state = badge();
        final TextView task = label("", 14, MUTED, true);
        final TextView number = label("", 14, INK, false), time = label("", 13, MUTED, false);
        String id;
        long timestamp = -1;

        Tile(LinearLayout parent) {
            LinearLayout head = line();
            flex(head, mirror);
            head.addView(state);
            panel.addView(head);
            add(panel, task, 5);
            add(panel, number, 6);
            LinearLayout foot = line();
            flex(foot, time);
            foot.addView(label("详情  ›", 14, GREEN, true));
            add(panel, foot, 5);
            action(panel, v -> show("order", id, false));
            LinearLayout.LayoutParams lp = params(MATCH, WRAP, 0);
            lp.bottomMargin = dp(10);
            parent.addView(panel, lp);
        }

        void update(JSONObject order) {
            id = str(order, "orderId");
            String vehicle = str(order, "vehicle"), stage = str(order, "state");
            put(mirror, or(str(order, "mirrorId"), "镜位待确认"));
            String badge = HUMAN.equals(stage) ? "⚠ 待人工确认" : or(stage, "待同步");
            tintBadge(state, badge, stateColor(stage));
            put(task, carName(vehicle) + "   ·   " + fault(str(order, "type")) + priorityText(order) + roundText(order));
            if (task.getCurrentTextColor() != hue(vehicle)) task.setTextColor(hue(vehicle));
            put(number, or(id, "单号待同步"));
            long at = order.optLong("updatedAt", 0);
            if (at != timestamp) {
                timestamp = at;
                put(time, "更新  " + date(at));
            }
            enable(panel, !id.isEmpty());
        }
    }

    private final class Order extends Sheet {
        private final String id;
        private final LinearLayout summary = card(), events = card();
        private final TextView missing = label("当前快照中未找到该工单", 16, MUTED, false);
        private final TextView number = label("", 15, MUTED, false), mirror = label("", 23, PINE, true);
        private final TextView stage = badge(), location = label("", 13, MUTED, false);
        private final TextView fault = label("", 15, INK, true), created = label("", 14, MUTED, false);
        private final TextView vehicle = button("", 0xffe3f2ec, GREEN), locate = button("定位镜位", GREEN, WHITE);
        private final TextView completion = label("", 15, INK, true);
        private final TextView human = button("人工已查看并确认", 0xffffe4cc, 0xff8b3f10);
        private final Progress progress = new Progress();
        private String previousEvents;

        Order(String id) {
            super("order/" + id, "工单详情");
            this.id = id;
            body.addView(missing);
            body.addView(summary);
            summary.addView(number);
            LinearLayout head = line();
            flex(head, mirror);
            head.addView(stage);
            add(summary, head, 10);
            add(summary, location, 3);
            add(summary, fault, 12);
            add(summary, created, 6);
            add(summary, progress, 14);
            add(summary, completion, 12);
            add(summary, human, 12);
            action(human, v -> listener.onHumanConfirm(id));
            LinearLayout tools = line();
            flex(tools, vehicle);
            gap(tools);
            flex(tools, locate);
            add(summary, tools, 16);
            add(body, events, 12);
        }

        @Override void refresh() {
            JSONObject order = find(orders, "orderId", id);
            missing.setVisibility(order == null ? VISIBLE : GONE);
            summary.setVisibility(order == null ? GONE : VISIBLE);
            events.setVisibility(order == null ? GONE : VISIBLE);
            if (order == null) {
                put(missing, id + (orders == null ? "\n等待工单数据" : "\n当前快照中未找到该工单"));
                return;
            }
            String mid = str(order, "mirrorId"), carId = str(order, "vehicle");
            String state = str(order, "state"), type = str(order, "type");
            boolean done = DONE.equals(state);
            boolean waitHuman = HUMAN.equals(state);
            put(number, "原单号  " + id + roundText(order));
            put(mirror, or(mid, "镜位待确认"));
            tintBadge(stage, waitHuman ? "⚠ 待人工确认" : or(state, "待同步"), stateColor(state));
            put(location, mirrorPosition(mid));
            put(fault, fault(type) + "   ·   07 巡检车发现   ·   " + carName(carId) + "执行");
            put(created, "建单时间  " + date(order.optLong("createdAt", 0)));
            put(vehicle, carName(carId) + "  ›");
            if (vehicle.getCurrentTextColor() != hue(carId)) vehicle.setTextColor(hue(carId));
            enable(vehicle, !carId.isEmpty());
            actionOnce(vehicle, carId, v -> show("vehicle", carId, false));
            linkMirror(locate, mid);

            // Only the matching order may display the vehicle's current progress.
            JSONObject car = find(cars, "id", carId);
            boolean assigned = id.equals(str(car, "orderId")) && !mid.isEmpty() && mid.equals(str(car, "target"));
            String work = operation(carId);
            if (done) {
                progress.update(work + "进度", -1, "已完工");
            } else if ("作业中".equals(state) || "前往目标".equals(state)) {
                progress.update("虚拟" + ("作业中".equals(state) ? work : "行驶") + "进度",
                        assigned ? car.optInt("progress", -1) : -1, "暂无进度");
            } else {
                progress.update(work + "阶段", -1, or(state, "待同步"));
            }
            put(completion, done ? "结单时间  " + date(order.optLong("updatedAt", 0))
                    : waitHuman ? "02 现场维修失败，已申报人工；车辆已释放继续接单。请人工查看后确认。"
                    : (assigned ? parking(car) : "") + carName(carId) + "完工后自动关单");
            human.setVisibility(waitHuman ? VISIBLE : GONE);
            int color = done ? GREEN : waitHuman ? ORANGE : MUTED;
            if (completion.getCurrentTextColor() != color) completion.setTextColor(color);

            JSONArray history = array(order, "history");
            String key = history == null ? "" : history.toString();
            if (!key.equals(previousEvents)) {
                previousEvents = key;
                events.removeAllViews();
                events.addView(label("工单时间线", 17, PINE, true));
                if (length(history) == 0) add(events, label("暂无流转记录", 14, MUTED, false), 12);
                for (int i = 0; i < length(history); i++) {
                    JSONObject event = history.optJSONObject(i);
                    if (event != null) timelineRow(events, event, i + 1 == history.length());
                }
            }
        }
    }

    private static String parking(JSONObject car) {
        String road = str(car,"stopRoad");
        double gap = value(car,"stopGapM");
        if (road.isEmpty()) return "";
        String prefix = "作业中".equals(str(car,"phase")) ? "已停靠 " : "计划停靠 ";
        return prefix + road + (Double.isFinite(gap) ? String.format(java.util.Locale.ROOT,"  ·  距镜心 %.1f 米",gap) : "") + "\n";
    }

    private void timelineRow(LinearLayout parent, JSONObject event, boolean last) {
        String state = str(event, "state"), detail = str(event, "detail");
        LinearLayout row = line();
        row.setGravity(Gravity.TOP);
        LinearLayout track = column();
        track.setGravity(Gravity.CENTER_HORIZONTAL);
        View dot = new View(getContext());
        dot.setBackground(round(stateColor(state), 5, 0));
        track.addView(dot, params(dp(10), dp(10), 6));
        if (!last) {
            View stroke = new View(getContext());
            stroke.setBackgroundColor(LINE);
            track.addView(stroke, params(dp(2), MATCH, 3));
        }
        row.addView(track, params(dp(12), MATCH, 0));
        LinearLayout text = column();
        text.setPadding(dp(12), 0, 0, last ? 0 : dp(14));
        text.addView(label(HUMAN.equals(state) ? "⚠ 待人工确认" : or(state, "状态待同步"), 15, INK, true));
        add(text, label(date(event.optLong("at", 0)), 13, MUTED, false), 2);
        if (!detail.isEmpty()) add(text, label(detail, 14, MUTED, false), 4);
        flex(row, text);
        add(parent, row, parent.getChildCount() == 1 ? 14 : 0);
    }

    private final class Vehicle extends Sheet {
        private final String id;
        private final boolean patrol;
        private final TextView phase = badge(), feedback = badge();
        private final TextView control = label("", 14, MUTED, true), position = label("", 14, MUTED, false);
        private final TextView target = label("", 17, INK, true), task = label("", 14, INK, false);
        private final TextView locate = button("定位镜位", GREEN, WHITE);
        private final TextView report = label("", 14, MUTED, false);
        private final TextView recent = label("", 14, INK, false);
        private final TextView queue = label("", 16, PINE, true);
        private final Progress progress = new Progress();
        private final Route route;
        private final Feed feed;

        Vehicle(String id) {
            super("vehicle/" + id, "车辆详情");
            this.id = id;
            patrol = "V07".equals(id);
            LinearLayout info = card(), head = line();
            flex(head, label(carName(id), 22, hue(id), true));
            head.addView(phase);
            info.addView(head);
            add(info, control, 6);
            add(info, position, 6);
            add(info, target, 16);
            add(info, task, 5);
            add(info, progress, 12);
            route = new Route(hue(id));
            info.addView(route, params(MATCH, dp(122), 10));
            add(info, locate, 12);
            body.addView(info);

            LinearLayout real = card(), feedbackHead = line();
            flex(feedbackHead, label("实车反馈", 16, PINE, true));
            feedbackHead.addView(feedback);
            real.addView(feedbackHead);
            add(real, report, 8);
            add(body, real, 12);
            if (patrol) {
                LinearLayout last = card();
                last.addView(label("最近一次巡检", 16, PINE, true));
                add(last, recent, 6);
                add(body, last, 12);
            }
            add(body, queue, 20);
            feed = new Feed(this);
            add(body, feed, 10);
        }

        @Override void refresh() {
            JSONObject car = find(cars, "id", id);
            String phaseName = str(car, "phase"), ownership = str(car, "control");
            String mid = str(car, "target"), oid = str(car, "orderId");
            boolean pc = "PC".equals(ownership);
            boolean returning = "返回起点".equals(phaseName);
            String statusNow = str(snapshot,"status");
            boolean suspended = !"待命".equals(phaseName) && ("PAUSED".equals(statusNow)
                    || ("ENDED".equals(statusNow)&&!returning&&!phaseName.isEmpty()));
            tintBadge(phase, suspended?"已暂停":or(phaseName, "待同步"), hue(id));
            String driveMode = str(car, "mode");
            put(control, pc ? "电脑操控中" : "AUTO".equals(ownership)
                    ? (patrol ? or(str(car,"patrolLabel"),"固定路线循环巡检")
                    : "WORK".equals(driveMode) ? "工作模式  ·  有单立即出发，无单原地停靠"
                    : "STANDBY".equals(driveMode) ? "待命模式  ·  留在或返回固定点" : "沿路行驶") : "控制归属待同步");
            if (control.getCurrentTextColor() != (pc ? ORANGE : MUTED)) control.setTextColor(pc ? ORANGE : MUTED);
            put(position, "虚拟位置  " + coordinates(value(car, "x"), value(car, "y")));
            if (patrol) {
                JSONArray plan = array(snapshot, "plan");
                int index = snapshot == null ? -1 : snapshot.optInt("index", -1);
                String status = str(snapshot, "status");
                if (index == length(plan) && index>0 && "S01-S02".equals(str(snapshot,"sectorId"))) {
                    mid="";
                    put(target,"本圈已巡完，沿 S01 返回巡检起点");
                } else if (mid.isEmpty() && index >= 0 && index < length(plan) && !"ENDED".equals(status)) {
                    mid = str(plan.optJSONObject(index), "mirrorId");
                    put(target, "计划下一站  " + or(mid, "待确认"));
                } else {
                    put(target, mid.isEmpty() ? "暂无巡检目标" : "巡检目标  " + mid);
                }
                String lap = snapshot == null ? "" : str(snapshot, "lap");
                String points = index >= 0 && index <= length(plan) && length(plan) > 0
                        ? "   ·   已巡 " + index + "/" + length(plan) + " 点" : "";
                put(task, runStatus(status) + (lap.isEmpty() ? "" : "   ·   第 " + lap + " 圈") + points);
                JSONObject visit = length(visits) == 0 ? null : visits.optJSONObject(visits.length() - 1);
                put(recent, visit == null ? "暂无巡检记录" : str(visit, "mirrorId") + "   ·   "
                        + str(visit, "result") + "\n" + date(visit.optLong("at", 0)) + roundText(visit));
            } else {
                put(target, returning ? "沿道路返回 "+id.substring(1)+" 号车固定点"
                        : mid.isEmpty() ? ("等单中".equals(phaseName)?"无工单，原地停靠":"暂无作业目标") : operation(id) + "目标  " + mid);
                put(task, returning ? "正在返回固定点" : "等单中".equals(phaseName) ? "工作模式  ·  等待新工单，不自动返航"
                        : oid.isEmpty() ? "当前未关联工单" : parking(car)+"当前工单  "+oid);
            }
            linkMirror(locate, mid);
            locate.setVisibility(mid.isEmpty() ? GONE : VISIBLE);
            boolean idle = car == null || "待命".equals(phaseName) || "等单中".equals(phaseName) || phaseName.isEmpty();
            progress.setVisibility(idle ? GONE : VISIBLE);
            if (!idle) progress.update(returning ? "返程进度" : "虚拟阶段进度", car.optInt("progress", -1), "暂无进度");
            route.update(car);
            showFeedback(car);

            ArrayList<JSONObject> pending = new ArrayList<>();
            for (int i = 0; i < length(orders); i++) {
                JSONObject o = orders.optJSONObject(i);
                String state = str(o, "state");
                if (o != null && !DONE.equals(state) && (patrol
                        ? o.optInt("round") == snapshot.optInt("round")
                        : id.equals(str(o, "vehicle")))) {
                    pending.add(o);
                }
            }
            put(queue, (patrol ? "本轮上报的未结工单" : "关联工单") + "  " + pending.size());
            feed.update(pending, orders == null ? "等待工单数据" : patrol ? "本轮暂无未结工单" : "暂无关联工单", "");
        }

        private void showFeedback(JSONObject car) {
            String source = str(car, "feedback");
            long at = car == null ? 0 : car.optLong("reportedAt", 0);
            String note = at > 0 ? "最后上报  " + date(at) : "尚无上报时间";
            if ("DEMO".equals(source)) {
                tintBadge(feedback, "仅演示", BLUE);
                note = "未接入实车。位置与阶段进度来自虚拟镜场。";
            } else if ("STALE".equals(source)) {
                tintBadge(feedback, "反馈过期", ORANGE);
                note += "\n实车执行未确认";
            } else if ("FRESH".equals(source) && at > 0) {
                tintBadge(feedback, "反馈有效", GREEN);
                note += "\n虚拟进度与实车执行情况分别记录。";
            } else {
                tintBadge(feedback, "MISSING".equals(source) || source.isEmpty() ? "暂无回报" : "有效性待确认", MUTED);
                note += "\n实车执行未确认";
            }
            put(report, note);
        }
    }

    private final class Progress extends LinearLayout {
        final TextView title = label("", 14, MUTED, false), value = label("", 15, PINE, true);
        final ProgressBar bar;

        Progress() {
            super(OrdersPage.this.getContext());
            setOrientation(VERTICAL);
            LinearLayout head = line();
            flex(head, title);
            head.addView(value);
            addView(head);
            bar = new ProgressBar(getContext(), null, android.R.attr.progressBarStyleHorizontal);
            bar.setProgressTintList(ColorStateList.valueOf(GREEN));
            bar.setProgressBackgroundTintList(ColorStateList.valueOf(LINE));
            bar.setMax(100);
            addView(bar, params(MATCH, dp(9), 6));
        }

        void update(String label, int percent, String fallback) {
            boolean valid = percent >= 0 && percent <= 100;
            put(title, label);
            put(value, valid ? percent + "%" : fallback);
            bar.setVisibility(valid ? VISIBLE : GONE);
            if (valid && bar.getProgress() != percent) bar.setProgress(percent);
        }
    }

    /** Draw only the supplied virtual path, north up. Never fabricate a route from a target. */
    private final class Route extends View {
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final int color;
        private JSONArray points;
        private double x, y;

        Route(int color) {
            super(OrdersPage.this.getContext());
            this.color = color;
            setBackground(round(BG, 12, 0));
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeJoin(Paint.Join.ROUND);
        }

        void update(JSONObject car) {
            points = array(car, "route");
            x = value(car, "x");
            y = value(car, "y");
            boolean valid = length(points) >= 2;
            for (int i = 0; valid && i < points.length(); i++) {
                JSONArray p = points.optJSONArray(i);
                valid = p != null && Double.isFinite(p.optDouble(0)) && Double.isFinite(p.optDouble(1));
            }
            setVisibility(valid ? VISIBLE : GONE);
            if (valid) {
                setContentDescription("虚拟路线，共 " + points.length() + " 个路径点，上北右东");
                invalidate();
            }
        }

        @Override protected void onDraw(Canvas canvas) {
            if (length(points) < 2) return;
            double xmin = Double.POSITIVE_INFINITY, ymin = xmin, xmax = -xmin, ymax = -xmin;
            boolean located = Double.isFinite(x) && Double.isFinite(y);
            for (int i = 0; i < points.length(); i++) {
                JSONArray p = points.optJSONArray(i);
                double a = p.optDouble(0), b = p.optDouble(1);
                xmin = Math.min(xmin, a); xmax = Math.max(xmax, a);
                ymin = Math.min(ymin, b); ymax = Math.max(ymax, b);
            }
            if (located) {
                xmin = Math.min(xmin, x); xmax = Math.max(xmax, x);
                ymin = Math.min(ymin, y); ymax = Math.max(ymax, y);
            }
            double scale = Math.min((getWidth() - dp(36)) / Math.max(1, xmax - xmin),
                    (getHeight() - dp(56)) / Math.max(1, ymax - ymin));
            double left = (getWidth() - scale * (xmin + xmax)) / 2;
            double bottom = (getHeight() + dp(20) + scale * (ymin + ymax)) / 2;
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(MUTED);
            paint.setTextSize(dp(12));
            canvas.drawText("虚拟路线  ·  上北右东", dp(12), dp(20), paint);
            path.reset();
            float a = 0, b = 0;
            for (int i = 0; i < points.length(); i++) {
                JSONArray p = points.optJSONArray(i);
                a = (float) (left + scale * p.optDouble(0));
                b = (float) (bottom - scale * p.optDouble(1));
                if (i == 0) path.moveTo(a, b); else path.lineTo(a, b);
            }
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(dp(3));
            paint.setColor(color);
            canvas.drawPath(path, paint);
            canvas.drawCircle(a, b, dp(6), paint);
            if (located) {
                a = (float) (left + scale * x);
                b = (float) (bottom - scale * y);
                paint.setStyle(Paint.Style.FILL);
                paint.setColor(WHITE);
                canvas.drawCircle(a, b, dp(9), paint);
                paint.setColor(color);
                canvas.drawCircle(a, b, dp(6), paint);
            }
        }
    }

    private static JSONArray array(JSONObject o, String key) { return o == null ? null : o.optJSONArray(key); }
    private static int length(JSONArray a) { return a == null ? 0 : a.length(); }
    private static String str(JSONObject o, String k) { return o == null || o.isNull(k) ? "" : o.optString(k, ""); }
    private static double value(JSONObject o, String k) { return o == null ? Double.NaN : o.optDouble(k); }
    private static String or(String s, String fallback) { return s.isEmpty() ? fallback : s; }

    private static JSONObject find(JSONArray data, String key, String id) {
        if (!id.isEmpty()) for (int i = length(data) - 1; i >= 0; i--) {
            JSONObject item = data.optJSONObject(i);
            if (id.equals(str(item, key))) return item;
        }
        return null;
    }

    private String date(long time) { return time <= 0 ? "—" : clock.format(new Date(time)); }

    private static String roundText(JSONObject o) {
        int round = o.optInt("round", 0);
        return round > 0 ? "   ·   第 " + round + " 轮" : "";
    }

    private static String priorityText(JSONObject o) {
        String p = str(o, "priority");
        return p.isEmpty() ? "" : "   ·   " + p;
    }

    private static String coordinates(double x, double y) {
        if (!Double.isFinite(x) || !Double.isFinite(y)) return "位置待同步";
        return String.format(Locale.CHINA, "%s %.1f m   %s %.1f m",
                x < 0 ? "西" : "东", Math.abs(x), y < 0 ? "南" : "北", Math.abs(y));
    }

    private static String mirrorPosition(String id) {
        int i = Station.parse(id);
        return i < 0 || !Station.ready ? "镜位坐标待确认"
                : coordinates(Station.points[i * 2], Station.points[i * 2 + 1]);
    }

    private static String runStatus(String status) {
        switch (status) {
            case "RUNNING": return "巡检中";
            case "PAUSED": return "已暂停";
            case "ENDED": return "已结束";
            case "READY": return "待启动";
            default: return "待同步";
        }
    }

    private static String carName(String id) {
        switch (id) {
            case "V02": return "02 维修车";
            case "V10": return "10 清洗车";
            case "V07": return "07 巡检车";
            default: return or(id, "车辆待确认");
        }
    }

    private static int hue(String id) {
        return "V02".equals(id) ? ORANGE : "V10".equals(id) ? GREEN : "V07".equals(id) ? BLUE : MUTED;
    }

    private static String operation(String id) {
        return "V02".equals(id) ? "维修" : "V10".equals(id) ? "清洗" : "作业";
    }

    private static String fault(String type) {
        return "BROKEN".equals(type) ? "破损" : "DIRTY".equals(type) ? "污渍" : or(type, "类型待确认");
    }

    private static int stateColor(String state) {
        switch (state) {
            case DONE: case "作业中": return GREEN;
            case "前往目标": case "已派单": return BLUE;
            case HUMAN: return ORANGE;
            default: return MUTED;
        }
    }

    private int dp(int v) { return Math.round(v * getResources().getDisplayMetrics().density); }

    private GradientDrawable round(int color, int radius, int stroke) {
        GradientDrawable shape = new GradientDrawable();
        shape.setCornerRadius(dp(radius));
        shape.setColor(color);
        if (stroke != 0) shape.setStroke(dp(1), stroke);
        return shape;
    }

    private void pad(View v, int x, int y) { v.setPadding(dp(x), dp(y), dp(x), dp(y)); }

    private LinearLayout.LayoutParams params(int width, int height, int margin) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(width, height);
        lp.topMargin = dp(margin);
        return lp;
    }

    private void add(LinearLayout parent, View view, int margin) {
        parent.addView(view, params(MATCH, WRAP, margin));
    }

    private void flex(LinearLayout parent, View view) {
        parent.addView(view, new LinearLayout.LayoutParams(0, WRAP, 1f));
    }

    private void gap(LinearLayout parent) {
        parent.addView(new View(getContext()), params(dp(8), 1, 0));
    }

    private LinearLayout line() {
        LinearLayout row = new LinearLayout(getContext());
        row.setGravity(Gravity.CENTER_VERTICAL);
        return row;
    }

    private LinearLayout column() {
        LinearLayout column = new LinearLayout(getContext());
        column.setOrientation(LinearLayout.VERTICAL);
        return column;
    }

    private LinearLayout card() {
        LinearLayout card = column();
        card.setBackground(round(WHITE, 16, LINE));
        pad(card, 16, 15);
        return card;
    }

    private TextView label(String text, int size, int color, boolean bold) {
        TextView view = new TextView(getContext());
        view.setTextSize(TypedValue.COMPLEX_UNIT_SP, size);
        view.setTextColor(color);
        view.setText(text);
        if (bold) view.setTypeface(Typeface.DEFAULT_BOLD);
        return view;
    }

    private TextView button(String text, int bg, int color) {
        TextView view = label(text, 15, color, true);
        view.setGravity(Gravity.CENTER);
        view.setMinimumHeight(dp(48));
        view.setBackground(round(bg, 12, 0));
        pad(view, 10, 9);
        return view;
    }

    private TextView badge() {
        TextView view = label("", 13, MUTED, true);
        view.setMaxWidth(dp(122));
        pad(view, 10, 5);
        view.setGravity(Gravity.CENTER);
        return view;
    }

    private void tintBadge(TextView view, String text, int color) {
        if (TextUtils.equals(text, view.getText()) && view.getCurrentTextColor() == color) return;
        view.setText(text);
        view.setTextColor(color);
        view.setBackground(round(color == GREEN ? 0xffe3f2ec : color == BLUE ? 0xffe8f1fc
                : color == ORANGE ? 0xffffefe3 : BG, 10, 0));
    }

    private static void put(TextView view, String text) {
        if (!TextUtils.equals(view.getText(), text)) view.setText(text);
    }

    private static void enable(View view, boolean enabled) {
        if (view.isEnabled() == enabled) return;
        view.setEnabled(enabled);
        view.setAlpha(enabled ? 1 : .5f);
    }

    private void action(View view, OnClickListener click) {
        view.setOnClickListener(click);
        view.setFocusable(true);
        view.setForeground(new RippleDrawable(ColorStateList.valueOf(0x22097566), null, round(WHITE, 12, 0)));
    }

    private void actionOnce(View view, String key, OnClickListener click) {
        if (key.equals(view.getTag())) return;
        view.setTag(key);
        action(view, click);
    }

    private void linkMirror(TextView view, String id) {
        boolean valid = Station.parse(id) >= 0 && listener != null;
        enable(view, valid);
        actionOnce(view, id, v -> {
            if (valid) listener.onLocate(id);
        });
    }
}
