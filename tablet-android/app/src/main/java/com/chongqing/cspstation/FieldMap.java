package com.chongqing.cspstation;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.DashPathEffect;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PathMeasure;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.view.MotionEvent;
import android.view.ScaleGestureDetector;
import android.view.View;
import android.view.ViewConfiguration;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;

/** 全站和路线编辑共用。中心坐标为东、北（米），scale 为像素/米。 */
final class FieldMap extends View {
    interface Listener { void onSelect(String mirrorId); }

    private static final int DARK=Views.INK, GREEN=Views.WASH, BLUE=Views.BLUE,
            ORANGE=Views.SERVICE, RED=Views.RED, SLATE=Views.MUTED, WHITE=Views.WHITE;
    private static final int FIELD=0xffe9edf2, ROAD_EDGE=0xffc7cfd9, MIRROR=0xff8696a8,
            PANEL=0xff596f88, SEAM=0xffdbe4ef;
    private static final float FIELD_RADIUS = 1020f;
    private static final int[] METERS = {500, 200, 100, 50, 20, 10, 5, 2, 1};
    private final float dp;
    private final int slop;
    private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint type = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final DashPathEffect dashed;
    private final Path preview = new Path(), patrolLine = new Path();
    private final Path symbol = new Path();
    private final ArrayList<Road> roads = new ArrayList<>();
    private final ArrayList<Badge> stops = new ArrayList<>();
    static String fleetId(int n){return n<10?"V0"+n:"V"+n;}
    private static Car[] roster(){
        Car[] all=new Car[64];
        all[0]=new Car("V07",BLUE);all[1]=new Car("V02",ORANGE);all[2]=new Car("V10",GREEN);
        int index=3;
        for(int n=1;n<=64;n++)if(n!=7&&n!=2&&n!=10)all[index++]=new Car(fleetId(n),BLUE);
        return all;
    }
    private final Car[] cars=roster();
    private final Badge selection = new Badge();
    private final ArrayList<Badge> placed = new ArrayList<>();
    private final RectF tower = new RectF(), target = new RectF(), toolbar = new RectF();
    private final float[] visible = new float[Station.COUNT * 2];
    private float towerX, towerY, centerX, centerY, fit, scale;
    private int count, lastMeters;
    private String scaleLabel;
    private Listener listener;
    private Listener pointPicker;
    private WorkRoute work;
    private final Path workLine=new Path();
    void plan(WorkRoute route,Listener picker){
        pointPicker=picker;
        if(work!=route){
            work=route;
            readPath(workLine,work==null?null:work.path);
        }
        invalidate();
    }
    private boolean notifying;
    private final ScaleGestureDetector pinch;
    private float lastX, lastY;
    private boolean dragging, multi;
    private boolean sector, smoothing;
    private int tracked = -1;
    private int viewMode; // 0 全站，1 任务，2 扇区，3 手动
    private final float[] interpolated = new float[2];

    private static final class Road {
        final float width, x, y, radius;
        final Path path = new Path();

        Road(JSONObject item) {
            width = (float) item.optDouble("w");
            x = (float) item.optDouble("x");
            y = (float) item.optDouble("y");
            radius = (float) item.optDouble("r", 0);
            readPath(path, item.optJSONArray("pts"));
        }
    }

    private static class Badge {
        final RectF box = new RectF();
        int mirror = -1, color, order;
        String text = "";
        float x, y;
        boolean offscreen;
    }

    private static final class Car extends Badge {
        final String id;
        final int index;
        float heading,priorX,priorY;
        boolean published;
        long blend,received;
        final Path route = new Path();
        final PathMeasure measure = new PathMeasure();
        float east, north, drawX, drawY, progress, before, display;
        long changed, frame;
        int target = -1, duration;
        String phase = "", section = "";
        boolean present, moving, work;

        Car(String id, int color) {
            this.id = id;
            this.index=Integer.parseInt(id.substring(1))-1;
            this.color = color;
            text = id.substring(1);
        }
    }

    FieldMap(Context context) {
        super(context);
        dp = getResources().getDisplayMetrics().density;
        slop = ViewConfiguration.get(context).getScaledTouchSlop();
        dashed = new DashPathEffect(new float[] {5 * dp, 3 * dp}, 0);
        type.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        type.setTextAlign(Paint.Align.CENTER);
        type.setTextSize(11 * dp);
        pen.setStrokeJoin(Paint.Join.ROUND);
        selection.color = BLUE;
        for (int i = 0; i < Station.roads.length(); i++) {
            JSONObject item = Station.roads.optJSONObject(i);
            if (item == null) continue;
            String kind = item.optString("kind");
            if ("ring".equals(kind) || "road".equals(kind)) {
                roads.add(new Road(item));
            } else if ("tower".equals(item.optString("asset"))) {
                towerX = (float) item.optDouble("x");
                towerY = (float) item.optDouble("y");
            }
        }
        pinch = new ScaleGestureDetector(context, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            private float east, north;

            @Override public boolean onScaleBegin(ScaleGestureDetector detector) {
                tracked = -1;
                viewMode = 3;
                east = worldX(detector.getFocusX());
                north = worldY(detector.getFocusY());
                return true;
            }

            @Override public boolean onScale(ScaleGestureDetector detector) {
                scale = clamp(scale * detector.getScaleFactor(), fit, 7 * dp);
                centerX = east - (detector.getFocusX() - getWidth() / 2f) / scale;
                centerY = north + (detector.getFocusY() - getHeight() / 2f) / scale;
                constrain();
                return true;
            }
        });
        pinch.setQuickScaleEnabled(false);
        setClickable(true);
        setContentDescription("全站镜场，点按密集区域放大，点按镜位或路线编号选中，双指缩放");
    }

    void setListener(Listener l) { listener = l; }

    // 快照可能复用 JSON 对象。提取本次绘图用的值，保留手势、视角和选中镜位。
    void bind(JSONObject snapshot) {
        JSONArray plan = snapshot == null ? null : snapshot.optJSONArray("plan");
        sector = plan != null && SectorRoute.isSector(plan);
        if (sector && patrolLine.isEmpty()) readPath(patrolLine, SectorRoute.path());
        count = 0;
        JSONArray orders = snapshot == null ? null : snapshot.optJSONArray("orders");
        boolean liveFindings = snapshot != null && "roads-v4".equals(snapshot.optString("workflow")) && orders != null;
        if (liveFindings) {
            int round = snapshot.optInt("round", 1);
            for (int i = 0; i < orders.length(); i++) {
                JSONObject order = orders.optJSONObject(i);
                if (order == null || order.optInt("round", round) != round) continue;
                String stage = order.optString("state"), kind = order.optString("type");
                if ("已完成".equals(stage)) continue;
                int color = "待人工确认".equals(stage) ? RED : "BROKEN".equals(kind) ? ORANGE : "DIRTY".equals(kind) ? GREEN : SLATE;
                if (color == SLATE) continue;
                int mirror = Station.parse(order.optString("mirrorId"));
                if (mirror < 0) continue;
                if (stops.size() == count) stops.add(new Badge());
                Badge b = stops.get(count++);
                if (b.color != color || b.mirror != mirror || b.order != i + 1) {
                    b.mirror = mirror;
                    b.order = i + 1;
                    b.color = color;
                    b.text = Station.label(mirror) + (color == RED ? " 待人工" : color == ORANGE ? " 破损" : " 污渍");
                }
            }
        }
        for (int i = 0; !liveFindings && plan != null && i < plan.length(); i++) {
            JSONObject point = plan.optJSONObject(i);
            if (point == null) continue;
            int mirror = Station.parse(point.optString("mirrorId"));
            if (mirror < 0) continue;
            String state = point.optString("current", point.optString("preset"));
            int color = "BROKEN".equals(state) ? ORANGE : "DIRTY".equals(state) ? GREEN : SLATE;
            // 扇区内仅标异常，轨迹取每一排的实际采样点，不能用镜心代替车道。
            if (sector && color == SLATE) continue;
            if (stops.size() == count) stops.add(new Badge());
            Badge b = stops.get(count++);
            if (b.color != color || b.order != i + 1 || b.mirror != mirror) {
                b.mirror = mirror;
                b.order = i + 1;
                b.color = color;
                b.text = (sector ? Station.label(mirror) : String.valueOf(i + 1))
                        + (color == ORANGE ? " 破损" : color == GREEN ? " 污渍" : "");
            }
        }

        JSONArray fleet = snapshot == null ? null : snapshot.optJSONArray("cars");
        JSONArray poses = snapshot == null ? null : snapshot.optJSONArray("dashboardFleet");
        long now = android.os.SystemClock.uptimeMillis();
        for (Car car : cars) {
            boolean known = car.present;
            car.present = false;
            JSONObject pose=poses==null?null:poses.optJSONObject(car.index);
            if(pose!=null&&car.id.equals(pose.optString("id"))){
                float x=(float)pose.optDouble("x"),y=(float)pose.optDouble("y");
                if(!car.published||!known||x!=car.east||y!=car.north){
                    boolean nearby=known&&car.published&&now-car.received<1400
                            &&Math.hypot(x-car.drawX,y-car.drawY)<25;
                    car.priorX=nearby?car.drawX:x;car.priorY=nearby?car.drawY:y;
                    car.blend=nearby?Math.min(350,now-car.received):0;
                    car.received=now;
                    car.east=x;car.north=y;
                }
                car.heading=(float)pose.optDouble("deg",0);
                car.color=Views.hue(pose.optString("model"));
                car.published=car.present=true;
                car.frame=0;car.route.rewind();
                continue;
            }
            car.published=false;
            for (int i = 0; fleet != null && i < fleet.length(); i++) {
                JSONObject data = fleet.optJSONObject(i);
                if (data == null || !car.id.equals(data.optString("id"))) continue;
                car.east = (float) data.optDouble("x");
                car.north = (float) data.optDouble("y");
                car.present = Float.isFinite(car.east) && Float.isFinite(car.north);
                String phase = data.optString("phase");
                String section = data.optString("patrolLabel");
                int target = Station.parse(data.optString("target"));
                int duration = data.optInt("duration");
                boolean same = known && phase.equals(car.phase) && car.duration == duration
                        && (car == cars[0] && sector ? section.equals(car.section) : target == car.target);
                car.phase = phase;
                car.section = section;
                car.target = target;
                car.duration = duration;
                car.work = "作业中".equals(phase) && target >= 0 && car != cars[0];
                car.moving = car == cars[0] ? sector : "返回起点".equals(phase) || "前往目标".equals(phase);
                car.text = car.id.substring(1) + (car.work ? (car == cars[1] ? " 维修" : " 清洗")
                        : "返回起点".equals(phase) ? " 返程" : "");
                JSONArray path = car.work ? null : data.optJSONArray("route");
                readPath(car.route, path);
                float fraction = duration > 0 && data.has("elapsed")
                        ? data.optInt("elapsed") / (float) duration : data.optInt("progress") / 100f;
                // 07 的本地时钟按全圈计时，联调时钟按单排计时。统一取当前弧段上的实测投影。
                if (car == cars[0] && sector) fraction = along(path,car.east,car.north);
                boolean running = "RUNNING".equals(snapshot.optString("status"))
                        || ("ENDED".equals(snapshot.optString("status")) && "返回起点".equals(phase));
                if (!same || !running || car.progress != fraction) {
                    // 仅在收到的同一路段内补帧，按弧长通过弯点。暂停或切段时锁定快照坐标。
                    car.frame = same && running && fraction > car.progress && now-car.changed < 1200
                            ? Math.min(550, now-car.changed) : 0;
                    car.before = car.frame == 0 ? fraction : car.progress;
                    car.progress = fraction;
                    car.changed = now;
                }
                if (car.frame > 0 && car.moving && !car.route.isEmpty()) car.measure.setPath(car.route, false);
                break;
            }
        }
        invalidate();
    }

    private static void readPath(Path path, JSONArray coords) {
        path.rewind();
        boolean start = true;
        for (int i = 0; coords != null && i < coords.length(); i++) {
            JSONArray pair = coords.optJSONArray(i);
            if (pair == null) continue;
            float x = (float) pair.optDouble(0), y = (float) pair.optDouble(1);
            if (!Float.isFinite(x) || !Float.isFinite(y)) continue;
            if (start) path.moveTo(x, y);
            else path.lineTo(x, y);
            start = false;
        }
    }

    private static float along(JSONArray path,float x,float y) {
        if (path==null || path.length()<2) return 0;
        double best=Double.POSITIVE_INFINITY,dist=0,at=0;
        for(int i=1;i<path.length();i++) {
            JSONArray a=path.optJSONArray(i-1), b=path.optJSONArray(i);
            if(a==null||b==null)continue;
            double u=a.optDouble(0),v=a.optDouble(1),dx=b.optDouble(0)-u,dy=b.optDouble(1)-v;
            double len=Math.hypot(dx,dy);
            if(!(len>0))continue;
            double t=Math.max(0,Math.min(1,((x-u)*dx+(y-v)*dy)/(len*len)));
            double d=Math.hypot(x-u-dx*t,y-v-dy*t);
            if(d<best){best=d;at=dist+len*t;}
            dist+=len;
        }
        return dist>0?(float)(at/dist):0;
    }

    private int previewIndex=-1;
    void previewMirror(String id){
        previewIndex=Station.parse(id);
        setContentDescription(id+" 在全站的位置");
        setClickable(false);
    }

    void focus(String mirrorId) {
        int i = Station.parse(mirrorId);
        if (i < 0) return;
        selection.mirror = i;
        tracked = -1;
        viewMode = 3;
        selection.text = Station.label(i);
        centerX = Station.points[2 * i];
        centerY = Station.points[2 * i + 1];
        scale = Math.max(scale, 3.6f * dp);
        invalidate();
        if (listener != null && !notifying) {
            notifying = true;
            try { listener.onSelect(selection.text); }
            finally { notifying = false; }
        }
    }

    void resetView() {
        tracked = -1;
        viewMode = 0;
        scale = fit;
        selection.mirror = -1;
        if (fit > 0) constrain();
    }

    void focusSector() { fitArea(2); }
    void focusTask() { fitArea(1); }
    private void fitArea(int mode) {
        viewMode = mode;
        tracked = -1;
        selection.mirror = -1;
        if (getWidth() == 0 || getHeight() == 0) return;
        // 任务视角同时容纳 R01 南侧基地和 S01–S02 片区。
        float width = mode == 2 ? 405 : 590, height = mode == 2 ? 310 : 740;
        scale = Math.max(fit, Math.min((getWidth()-86*dp)/width,(getHeight()-106*dp)/height));
        centerX = mode == 2 ? 188 : 97;
        centerY = (mode == 2 ? 386 : 172) + 16*dp/scale;
        constrain();
    }

    @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        super.onSizeChanged(w, h, oldW, oldH);
        boolean overview = scale <= fit;
        // 总览与路线编辑页右上方均有浮动工具栏。全站视角下留出工具栏高度。
        toolbar.set(w - 182 * dp, 0, w, 58 * dp);
        fit = Math.max(1f, Math.min(w, h - 50 * dp) - 16 * dp) / (2 * FIELD_RADIUS);
        scale = overview ? fit : Math.max(fit, scale);
        if (viewMode == 1 || viewMode == 2) fitArea(viewMode);
        else constrain();
    }

    private static float clamp(float v, float low, float high) {
        return Math.max(low, Math.min(high, v));
    }

    private float screenX(float x) { return getWidth() / 2f + (x - centerX) * scale; }
    private float screenY(float y) { return getHeight() / 2f - (y - centerY) * scale; }
    private float worldX(float x) { return centerX + (x - getWidth() / 2f) / scale; }
    private float worldY(float y) { return centerY - (y - getHeight() / 2f) / scale; }

    private void constrain() {
        float progress = clamp(scale / fit - 1, 0, 1);
        float limit = FIELD_RADIUS * progress;
        float homeY = (1 - progress) * 25 * dp / scale;
        centerX = clamp(centerX, -limit, limit);
        centerY = clamp(centerY, homeY - limit, homeY + limit);
        invalidate();
    }

    private Paint fill(int color) {
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(color);
        return pen;
    }

    private Paint line(int color, float width) {
        pen.setStyle(Paint.Style.STROKE);
        pen.setStrokeWidth(width);
        pen.setColor(color);
        return pen;
    }

    @Override protected void onDraw(Canvas c) {
        super.onDraw(c);
        if (scale <= 0) return;
        if(previewIndex>=0){
            float radius=Math.min(getWidth(),getHeight())*.46f;
            c.save();
            c.translate(getWidth()/2f,getHeight()/2f);
            float ratio=radius/FIELD_RADIUS;
            c.scale(ratio,-ratio);
            scale=ratio;
            c.drawCircle(0,0,996,fill(FIELD));
            drawRoads(c,true);drawRoads(c,false);
            float x=Station.points[previewIndex*2],y=Station.points[previewIndex*2+1];
            c.drawLine(0,0,x,y,line(BLUE,1.5f*dp/ratio));
            c.drawCircle(0,0,3*dp/ratio,fill(DARK));
            c.drawCircle(x,y,9*dp/ratio,fill(WHITE));
            c.drawCircle(x,y,6*dp/ratio,fill(BLUE));
            c.restore();
            return;
        }
        long now = android.os.SystemClock.uptimeMillis();
        smoothing = false;
        for (Car car : cars) {
            if (!car.present) continue;
            car.drawX = car.east;
            car.drawY = car.north;
            if(car.published&&car.blend>0){
                float u=clamp((float)(now-car.received)/car.blend,0,1);
                car.drawX=car.priorX+(car.east-car.priorX)*u;
                car.drawY=car.priorY+(car.north-car.priorY)*u;
                if(u<1)smoothing=true;
            }
            float t = car.frame == 0 ? 1 : clamp((float)(now - car.changed) / car.frame, 0, 1);
            car.display = car.before + (car.progress - car.before) * t;
            if (t < 1) {
                if (car.moving && car.duration > 0 && !car.route.isEmpty()
                        && car.measure.getPosTan(car.measure.getLength() * car.display, interpolated, null)) {
                    car.drawX = interpolated[0];
                    car.drawY = interpolated[1];
                }
                smoothing = true;
            }
        }
        if (tracked >= 0 && cars[tracked].present) {
            centerX = cars[tracked].drawX;
            centerY = cars[tracked].drawY;
        }
        c.drawColor(Views.PEARL);
        c.save();
        c.translate(screenX(0), screenY(0));
        c.scale(scale, -scale);
        c.drawCircle(0, 0, 996, fill(FIELD));
        drawRoads(c, true);
        drawRoads(c, false);
        drawMirrors(c);
        if (work!=null) {
            c.drawPath(workLine,line(WHITE,5*dp/scale));
            c.drawPath(workLine,line(BLUE,2.8f*dp/scale));
        } else if (sector && pointPicker==null) {
            c.drawPath(patrolLine, line(0x753173b4, Math.min(1.45f*dp/scale, 2.3f)));
            c.drawCircle(0,357.11765f,5*dp/scale,fill(WHITE));
            c.drawCircle(0,357.11765f,3*dp/scale,fill(BLUE));
        }
        c.restore();

        // 虚线表示巡检点的固定循环顺序，实线来自各车当前路段的 route。
        preview.rewind();
        for (int i = 0; i < count; i++) {
            Badge b = stops.get(i);
            project(b);
            if (sector||pointPicker!=null||work!=null) continue;
            if (i == 0) preview.moveTo(b.x, b.y);
            else preview.lineTo(b.x, b.y);
        }
        if (!sector && count > 2) preview.close();
        line(BLUE, 1.5f * dp).setPathEffect(dashed);
        c.drawPath(preview, pen);
        pen.setPathEffect(null);
        c.save();
        c.translate(screenX(0), screenY(0));
        c.scale(scale, -scale);
        for (Car car : cars) {
            if (!car.present || car.route.isEmpty()) continue;
            c.drawPath(car.route, line(0xe6ffffff, 4 * dp / scale));
            c.drawPath(car.route, line(car.color, 2.3f * dp / scale));
        }
        c.restore();
        drawTower(c);
        drawScale(c);
        drawBadges(c);
        if(work!=null){
            type.setTextAlign(Paint.Align.CENTER);type.setTextSize(13*dp);type.setColor(WHITE);
            for(int i=0;i<work.pins.size();i++){
                double[] p=work.pins.get(i);
                float x=screenX((float)p[0]),y=screenY((float)p[1]);
                c.drawCircle(x,y,14*dp,fill(WHITE));c.drawCircle(x,y,12*dp,fill(BLUE));
                c.drawText(Integer.toString(i+1),x,y-(type.ascent()+type.descent())/2,type);
            }
            type.setTextSize(11*dp);
        }
        if (smoothing) postInvalidateOnAnimation();
    }

    private void drawRoads(Canvas c, boolean outline) {
        for (Road road : roads) {
            float width = Math.max(road.width, dp / scale);
            line(outline ? ROAD_EDGE : WHITE, outline ? width + 1.2f * dp / scale : width);
            if (road.radius > 0) c.drawCircle(road.x, road.y, road.radius, pen);
            else c.drawPath(road.path, pen);
        }
    }

    private void drawMirrors(Canvas c) {
        float[] pts = Station.points;
        int n = pts.length;
        // 全站只提交一次点批次，放大后只把视口内的点送往 Canvas。
        if (scale > fit) {
            float left = worldX(0) - 5, right = worldX(getWidth()) + 5;
            float top = worldY(0) + 5, bottom = worldY(getHeight()) - 5;
            n = 0;
            for (int i = 0; i < pts.length; i += 2) {
                float x = pts[i], y = pts[i + 1];
                if (x < left || x > right || y < bottom || y > top) continue;
                visible[n++] = x;
                visible[n++] = y;
            }
            pts = visible;
        }
        if (scale < 2 * dp) {
            float diameter = Math.max(1f / scale, Math.min(5.2f, 5 * dp / scale));
            c.drawPoints(pts, 0, n, line(MIRROR, diameter));
            return;
        }
        float u = Math.min(1.15f, 5 * dp / scale);
        for (int i = 0; i < n; i += 2) {
            float x = pts[i], y = pts[i + 1];
            c.drawRoundRect(x - 2*u, y - 1.4f*u, x + 2*u, y + 1.4f*u, .55f*u, .55f*u, fill(PANEL));
            c.drawLine(x, y - 1.4f*u, x, y + 1.4f*u, line(SEAM, .32f*u));
            c.drawLine(x - 1.8f*u, y, x + 1.8f*u, y, pen);
        }
    }

    private void drawTower(Canvas c) {
        float x = screenX(towerX), y = screenY(towerY), r = 10 * dp;
        tower.set(x - r, y - r, x + r, y + r);
        c.drawCircle(x, y, r, fill(WHITE));
        c.drawCircle(x, y, r - 1.5f * dp, fill(DARK));
        symbol.rewind();
        symbol.moveTo(x - dp, y - 2 * dp);
        symbol.lineTo(x + dp, y - 2 * dp);
        symbol.lineTo(x + 3.5f * dp, y + 5 * dp);
        symbol.lineTo(x - 3.5f * dp, y + 5 * dp);
        symbol.close();
        c.drawPath(symbol, fill(WHITE));
        c.drawRoundRect(x - 3 * dp, y - 5 * dp, x + 3 * dp, y - dp, dp, dp, fill(0xffffc86b));
    }

    private void drawScale(Canvas c) {
        float x = 20 * dp;
        c.drawCircle(x, 18 * dp, 12 * dp, fill(0xf7ffffff));
        symbol.rewind();
        symbol.moveTo(x, 10 * dp);
        symbol.lineTo(x + 5 * dp, 24 * dp);
        symbol.lineTo(x, 21 * dp);
        symbol.lineTo(x - 5 * dp, 24 * dp);
        symbol.close();
        c.drawPath(symbol, fill(DARK));

        float y = getHeight() - 9 * dp;
        int i = 0;
        while (i < METERS.length - 1 && METERS[i] * scale > 64 * dp) i++;
        int meters = METERS[i];
        if (lastMeters != meters) {
            lastMeters = meters;
            scaleLabel = meters + " m";
        }
        float width = meters * scale;
        float box = Math.max(52 * dp, width + 16 * dp);
        c.drawRoundRect(5 * dp, y - 19 * dp, 5 * dp + box, y + 5 * dp, 5 * dp, 5 * dp, fill(0xf7ffffff));
        float mid = 5 * dp + box / 2;
        type.setColor(SLATE);
        c.drawText(scaleLabel, mid, y - 4 * dp, type);
        c.drawLine(mid - width / 2, y, mid + width / 2, y, line(DARK, 1.5f * dp));
    }

    private void project(Badge b) {
        b.x = screenX(Station.points[2 * b.mirror]);
        b.y = screenY(Station.points[2 * b.mirror + 1]);
    }

    private boolean inside(Badge b) {
        return b.x >= 0 && b.x <= getWidth() && b.y >= 0 && b.y <= getHeight();
    }

    private void drawBadges(Canvas c) {
        placed.clear();
        target.setEmpty();
        for (Car car : cars) {
            if (!car.present) continue;
            car.x = screenX(car.drawX);
            car.y = screenY(car.drawY);
            car.offscreen = !inside(car);
            if (car.offscreen) {
                float hw = getWidth() / 2f, hh = getHeight() / 2f;
                float ratio = Math.max(Math.abs(car.x - hw) / hw, Math.abs(car.y - hh) / hh);
                car.x = hw + (car.x - hw) / ratio;
                car.y = hh + (car.y - hh) / ratio;
            }
        }
        if (selection.mirror >= 0) {
            project(selection);
            if (inside(selection)) {
                float x = selection.x, y = selection.y, r = 14 * dp;
                target.set(x - r, y - r, x + r, y + r);
                c.drawCircle(x, y, r, line(WHITE, 5 * dp));
                c.drawCircle(x, y, r, line(BLUE, 2.5f * dp));
                place(selection, 0, -32);
            }
        }

        // 三辆车共用起点时固定左右顺序。离开视口后引线指向边界，不伪造停车点。
        for (int i = 0; i < cars.length; i++) {
            Car car = cars[i];
            if (!car.present) continue;
            if(i>=3&&car.offscreen)continue;
            if(i<3||tracked==i){
                place(car,i<3?(i-1)*34:0,car.y>getHeight()-45*dp?-28:28);
            }
        }
        for (int i = 0; pointPicker==null && work==null && i < count; i++) {
            Badge b = stops.get(i);
            if (!inside(b)) continue;
            c.drawCircle(b.x, b.y, 3.5f * dp, fill(WHITE));
            c.drawCircle(b.x, b.y, 2.5f * dp, fill(b.color));
            if (sector) place(b, 0, -28);
            else place(b, 0, 0);
        }
        // Keep the original callouts for physical vehicles. Compact labels for the rest.
        type.setTextSize(10*dp);
        for(int i=3;i<cars.length;i++){
            Car car=cars[i];
            if(!car.present||car.offscreen||i==tracked)continue;
            if(!tryPlace(car,car.x,car.y,9*dp)){
                boolean placedLabel=false;
                for(int r=1;r<=2&&!placedLabel;r++)for(int k=0;k<8&&!placedLabel;k++){
                    double angle=k*Math.PI/4;
                    placedLabel=tryPlace(car,car.x+(float)Math.cos(angle)*22*r*dp,
                            car.y+(float)Math.sin(angle)*20*r*dp,9*dp);
                }
                if(!placedLabel){
                    c.drawCircle(car.x,car.y,4*dp,fill(WHITE));
                    c.drawCircle(car.x,car.y,3*dp,fill(car.color));
                }
            }
        }
        type.setTextSize(11*dp);
        for (Badge b : placed) {
            float x = b.box.centerX(), y = b.box.centerY();
            if (x == b.x && y == b.y) continue;
            c.drawLine(x, y, b.x, b.y, line(WHITE, 2.8f * dp));
            c.drawLine(x, y, b.x, b.y, line(b.color, 1.4f * dp));
            if (b.offscreen) {
                // 视口外的车仅画指向箭头。
                float angle = (float) Math.atan2(b.y - y, b.x - x);
                float u = dp * (float) Math.cos(angle), v = dp * (float) Math.sin(angle);
                symbol.rewind();
                symbol.moveTo(b.x, b.y);
                symbol.lineTo(b.x - 8*u - 4*v, b.y - 8*v + 4*u);
                symbol.lineTo(b.x - 8*u + 4*v, b.y - 8*v - 4*u);
                symbol.close();
                c.drawPath(symbol, fill(b.color));
            } else if (b instanceof Car) {
                c.drawCircle(b.x, b.y, 4 * dp, fill(WHITE));
                c.drawCircle(b.x, b.y, 2.8f * dp, fill(b.color));
            }
        }
        for (Car car : cars) {
            if (car.present && car.work && !car.offscreen) drawOperation(c,car);
        }
        type.setColor(WHITE);
        float baseline = -(type.ascent() + type.descent()) / 2;
        for (Badge b : placed) {
            boolean car = b instanceof Car;
            if(car&&b.box.width()<22*dp){
                RectF rect=b.box;
                float cx=rect.centerX(),cy=rect.centerY();
                c.drawRoundRect(rect,5*dp,5*dp,line(WHITE,2*dp));
                c.drawRoundRect(rect,5*dp,5*dp,fill(b.color));
                type.setTextSize(10*dp);
                c.drawText(b.text,cx,cy-(type.ascent()+type.descent())/2,type);
                type.setTextSize(11*dp);
                c.save();c.translate(cx,cy);c.rotate(((Car)b).heading);
                symbol.rewind();symbol.moveTo(-3*dp,-8*dp);symbol.lineTo(0,-12*dp);symbol.lineTo(3*dp,-8*dp);symbol.close();
                c.drawPath(symbol,line(WHITE,1.4f*dp));c.drawPath(symbol,fill(b.color));c.restore();
                continue;
            }
            float r = (car || b == selection ? 6 : 11) * dp;
            RectF box = b.box;
            c.drawRoundRect(box, r, r, line(WHITE, 3 * dp));
            c.drawRoundRect(box, r, r, fill(b.color));
            float x = box.centerX(), y = box.centerY();
            if (car) {
                float left = box.left + 5 * dp;
                c.drawRoundRect(left, y - 3*dp, left + 10*dp, y + 3*dp, dp, dp, fill(WHITE));
                c.drawRoundRect(left + dp, y - 5*dp, left + 9*dp, y, 2*dp, 2*dp, pen);
                c.drawRect(left + 2*dp, y - 4*dp, left + 8*dp, y - dp, fill(b.color));
                c.drawCircle(left + 2*dp, y + 3*dp, 1.5f*dp, fill(WHITE));
                c.drawCircle(left + 8*dp, y + 3*dp, 1.5f*dp, pen);
                x += 6.5f * dp;
            }
            c.drawText(b.text, x, y + baseline, type);
        }
    }

    // 工具动画仅绘于作业阶段，车身始终位于道路停车点。远端镜位只突出目标，避免虚构长距离车道。
    private void drawOperation(Canvas c, Car car) {
        float x=car.x,y=car.y,mx=screenX(Station.points[2*car.target]),my=screenY(Station.points[2*car.target+1]);
        float dist=(float)Math.hypot(mx-x,my-y),p=clamp(car.display,0,1);
        float radius=clamp(3*scale,7*dp,15*dp);
        c.drawCircle(mx,my,radius+3*dp,fill(0xafffffff));
        c.drawCircle(mx,my,radius,fill((car.color & 0xffffff) | 0x33000000));
        c.drawArc(mx-radius,my-radius,mx+radius,my+radius,-90,360*p,false,line(car.color,2*dp));
        c.save();
        c.translate(mx,my);
        c.rotate((float)Math.toDegrees(Math.atan2(my-y,mx-x)));
        float sweep=(float)Math.sin(p*8*Math.PI);
        float u=radius*.7f;
        if (dist>radius*1.6f && dist<23*scale) {
            float elbow=-Math.min(1.5f*u,dist*.32f)*(1+.24f*sweep);
            symbol.rewind();symbol.moveTo(-dist,0);symbol.lineTo(-dist*.52f,elbow);
            symbol.lineTo(-u*.3f,sweep*u*.5f);
            c.drawPath(symbol,line(WHITE,4.5f*dp));c.drawPath(symbol,line(car.color,2.3f*dp));
            c.drawCircle(-dist*.52f,elbow,2.5f*dp,fill(car.color));
        }
        if (car == cars[1]) {
            c.rotate(720*p);
            for (int i=0;i<6;i++) {
                c.drawLine(.32f*u,0,u,0,line(ORANGE,2*dp));c.rotate(60);
            }
            c.drawCircle(0,0,.54f*u,fill(ORANGE));
            c.drawCircle(0,0,.2f*u,fill(WHITE));
        } else {
            c.drawRect(-u,-u,u,sweep*u,fill(0x9a40c7be));
            c.drawLine(-u,sweep*u,u,sweep*u,line(GREEN,3*dp));
            for(int i=0;i<3;i++) c.drawCircle((i-1)*.78f*u,.68f*u*sweep-3*dp,1.4f*dp,fill(BLUE));
        }
        c.restore();
        c.drawCircle(x,y,4*dp,fill(WHITE));c.drawCircle(x,y,3*dp,fill(car.color));
    }

    // 车辆、选中镜号优先。密集路线向周围寻找空位，空间用尽仍保留真实点位。
    private void place(Badge b, float offsetX, float offsetY) {
        float half = b instanceof Car ? Math.max(19 * dp, type.measureText(b.text) / 2 + 13 * dp)
                : Math.max(10 * dp, type.measureText(b.text) / 2 + 6 * dp);
        if (tryPlace(b, b.x + offsetX * dp, b.y + offsetY * dp, half)) return;
        if (b.mirror >= 0 && b != selection) {
            float outward = (b.x < tower.centerX() ? -1 : 1) * (half + 20 * dp);
            if (tryPlace(b, b.x + outward, b.y - (b.color == SLATE ? 0 : 18 * dp), half)) return;
        }
        for (int step = 1; step <= 3; step++) {
            for (int k = 0; k < 8; k++) {
                double angle = k * Math.PI / 4;
                float dx = (float) Math.cos(angle) * (half + 14 * dp) * step;
                float dy = (float) Math.sin(angle) * 26 * dp * step;
                if (tryPlace(b, b.x + dx, b.y + dy, half)) return;
            }
        }
        if (b instanceof Car || b == selection) {
            for (float y = 16 * dp; y < getHeight(); y += 26 * dp) {
                for (float x = half + 5 * dp; x < getWidth(); x += half * 2 + 5 * dp) {
                    if (tryPlace(b, x, y, half)) return;
                }
            }
        }
    }

    private boolean tryPlace(Badge b, float x, float y, float half) {
        x = clamp(x, half + 4 * dp, getWidth() - half - 4 * dp);
        y = clamp(y, 15 * dp, getHeight() - 15 * dp);
        RectF box = b.box;
        boolean compact=b instanceof Car&&half<11*dp;
        float hh=(compact?7.5f:10)*dp,pad=(compact?1.5f:4)*dp;
        box.set(x-half,y-hh,x+half,y+hh);
        box.inset(-pad,-pad);
        if (RectF.intersects(box, tower) || (!target.isEmpty() && RectF.intersects(box, target))
                || RectF.intersects(box, toolbar) || (box.top < 32 * dp && box.left < 34 * dp)
                || (box.bottom > getHeight() - 30 * dp && box.left < 86 * dp)) return false;
        for (Car car : cars) {
            if (car!=b && car.present && !car.offscreen && box.contains(car.x, car.y)) return false;
        }
        for (int i = 0; i < placed.size(); i++) {
            if (RectF.intersects(box, placed.get(i).box)) return false;
        }
        box.inset(pad,pad);
        placed.add(b);
        return true;
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        if (previewIndex>=0 || !isEnabled() || scale <= 0) return false;
        int action = e.getActionMasked();
        float x = e.getX(), y = e.getY();
        pinch.onTouchEvent(e);
        switch (action) {
            case MotionEvent.ACTION_DOWN:
                lastX = x;
                lastY = y;
                dragging = multi = false;
                // 总览保留外层页面的单指上下滚动。
                if (scale > fit) getParent().requestDisallowInterceptTouchEvent(true);
                break;
            case MotionEvent.ACTION_POINTER_DOWN:
                multi = true;
                getParent().requestDisallowInterceptTouchEvent(true);
                break;
            case MotionEvent.ACTION_POINTER_UP:
                int remaining = e.getActionIndex() == 0 ? 1 : 0;
                lastX = e.getX(remaining);
                lastY = e.getY(remaining);
                break;
            case MotionEvent.ACTION_MOVE:
                if (e.getPointerCount() != 1) break;
                float dx = x - lastX, dy = y - lastY;
                if (dx * dx + dy * dy > slop * slop) dragging = true;
                if (dragging) {
                    tracked = -1;
                    viewMode = 3;
                    centerX -= dx / scale;
                    centerY += dy / scale;
                    lastX = x;
                    lastY = y;
                    constrain();
                }
                break;
            case MotionEvent.ACTION_CANCEL:
            case MotionEvent.ACTION_UP:
                getParent().requestDisallowInterceptTouchEvent(false);
                if (action == MotionEvent.ACTION_UP && !multi && !dragging
                        && Math.hypot(x - lastX, y - lastY) <= slop
                        && e.getEventTime() - e.getDownTime() < ViewConfiguration.getLongPressTimeout()) {
                    performClick();
                    pick(x, y);
                }
                break;
        }
        return true;
    }

    @Override public boolean performClick() {
        super.performClick();
        return true;
    }

    private void pick(float x, float y) {
        if(pointPicker==null)for (Badge b : placed) {
            if (!b.box.contains(x, y)) continue;
            if (b instanceof Car) {
                for(int i=0;i<cars.length;i++) if (cars[i]==b) {
                    if (tracked==i) { if (sector) focusTask(); else resetView(); }
                    else { tracked=i;viewMode=3;scale=Math.max(4.5f*dp,scale);invalidate(); }
                }
                return;
            }
            if (b.mirror >= 0) focus(Station.label(b.mirror));
            return;
        }
        if ((x < 34 * dp && y < 32 * dp) || toolbar.contains(x, y)
                || (x < 86 * dp && y > getHeight() - 30 * dp) || tower.contains(x, y)) return;
        float east = worldX(x), north = worldY(y);
        float best = Float.MAX_VALUE, second = Float.MAX_VALUE;
        int index = -1;
        for (int i = 0; i < Station.COUNT; i++) {
            float dx = Station.points[i * 2] - east, dy = Station.points[i * 2 + 1] - north;
            float d2 = dx * dx + dy * dy;
            if (d2 < best) {
                second = best;
                best = d2;
                index = i;
            } else if (d2 < second) {
                second = d2;
            }
        }
        float distance = (float) Math.sqrt(best) * scale / dp;
        if(pointPicker!=null){
            if(index>=0&&Math.sqrt(best)<90)pointPicker.onSelect(Station.label(index));
            return;
        }
        if (index < 0 || distance > 16) return;
        // 约 10 米一个镜位。先放大密集区，近景两点难以区分时也不猜测镜号。
        if (scale < 2 * dp || Math.sqrt(second) * scale / dp - distance < 5) {
            tracked = -1;
            viewMode = 3;
            centerX = east;
            centerY = north;
            scale = Math.min(7 * dp, Math.max(1.1f * dp, scale * 4));
            constrain();
            return;
        }
        focus(Station.label(index));
    }
}
