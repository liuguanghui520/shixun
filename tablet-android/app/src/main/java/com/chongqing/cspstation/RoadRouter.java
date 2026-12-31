package com.chongqing.cspstation;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;

/** 02、10 虚拟作业车。坐标为东、北向米，角度从北顺时针量起。 */
final class RoadRouter {
    private static final int RINGS = 5, SPOKES = 8;
    private static final double TAU = 2 * Math.PI, EPS = 1e-7, SAMPLE = 3.8;

    static Path toMirror(double x, double y, String mirror) {
        int i = Station.parse(mirror);
        if (i < 0) throw new IllegalArgumentException("未知作业镜号");
        return new RoadRouter().plan(x, y, Station.points[2 * i], Station.points[2 * i + 1], false);
    }

    static Path toHome(double x, double y, double homeX, double homeY) {
        return new RoadRouter().plan(x, y, homeX, homeY, true);
    }

    /** 按实际折线累计长度采样。快照恢复时直接复用原折线，避免重新选路。 */
    static final class Path {
        final double length, gap;
        final String road;
        private final double[][] points;
        private final double[] distances;

        Path(JSONArray path, String road, double gap) {
            this(unpack(path), road, gap);
        }

        private static double[][] unpack(JSONArray path) {
            if (path == null || path.length() < 2) throw new IllegalArgumentException("缺少道路轨迹");
            double[][] result = new double[path.length()][2];
            for (int i = 0; i < result.length; i++) {
                JSONArray p = path.optJSONArray(i);
                if (p == null || !Double.isFinite(p.optDouble(0)) || !Double.isFinite(p.optDouble(1)))
                    throw new IllegalArgumentException("道路轨迹点异常");
                result[i][0] = p.optDouble(0);
                result[i][1] = p.optDouble(1);
            }
            return result;
        }

        private Path(double[][] points, String road, double gap) {
            this.points = points;
            this.road = road;
            this.gap = gap;
            distances = new double[points.length];
            for (int i = 1; i < points.length; i++)
                distances[i] = distances[i - 1] + distance(points[i - 1], points[i]);
            length = distances[points.length - 1];
        }

        double[] at(double fraction) {
            int left = 0, right = points.length - 1;
            if (fraction <= 0) return points[0].clone();
            if (fraction >= 1 || length < EPS) return points[right].clone();
            double d = fraction * length;
            while (left + 1 < right) {
                int middle = (left + right) >>> 1;
                if (distances[middle] <= d) left = middle;
                else right = middle;
            }
            double span = distances[right] - distances[left];
            if (span <= EPS) return points[right].clone();
            return mix(points[left], points[right], (d - distances[left]) / span);
        }

        JSONArray json() {
            JSONArray result = new JSONArray();
            for (double[] p : points) result.put(new JSONArray().put((Object) p[0]).put((Object) p[1]));
            return result;
        }
    }

    private final double[] radii = new double[RINGS], bearings = new double[SPOKES];
    private final double[] inner = new double[SPOKES], outer = new double[SPOKES];

    private RoadRouter() {
        // 仅使用全站连通的五环、八条放射路。厂内道路不连通镜场环路。
        for (int i = 0; i < Station.roads.length(); i++) {
            JSONObject r = Station.roads.optJSONObject(i);
            String id = r.optString("id");
            if (id.matches("R0[1-5]")) {
                radii[id.charAt(2) - '1'] = r.optDouble("r");
            } else if (id.matches("S0[1-8]")) {
                int s = id.charAt(2) - '1';
                JSONArray a = r.optJSONArray("pts").optJSONArray(0);
                JSONArray b = r.optJSONArray("pts").optJSONArray(1);
                inner[s] = Math.hypot(a.optDouble(0), a.optDouble(1));
                outer[s] = Math.hypot(b.optDouble(0), b.optDouble(1));
                bearings[s] = Math.atan2(b.optDouble(0), b.optDouble(1));
            }
        }
        for (int r = 0; r < RINGS; r++)
            if (!(radii[r] > (r == 0 ? 0 : radii[r - 1]))) throw new IllegalStateException("环路数据不完整");
        for (int s = 0; s < SPOKES; s++)
            if (!(inner[s] > 0 && inner[s] <= radii[0] && outer[s] >= radii[RINGS - 1]))
                throw new IllegalStateException("放射路未贯通");
    }

    private static final class Node {
        final int ring, spoke;
        final double radius, angle;
        final double[] point;

        Node(int ring, int spoke, double radius, double angle) {
            this.ring = ring;
            this.spoke = spoke;
            this.radius = radius;
            this.angle = angle;
            point = polar(radius, angle);
        }

        String id() {
            return ring >= 0 ? "R0" + (ring + 1) : "S0" + (spoke + 1);
        }

        boolean sameRing(Node other) { return ring >= 0 && ring == other.ring; }

        double arcTo(Node other) {
            return ((other.angle - angle + TAU * 1.5) % TAU) - Math.PI;
        }

        double cost(Node other) {
            if (sameRing(other)) return radius * Math.abs(arcTo(other));
            if (spoke >= 0 && spoke == other.spoke) return Math.abs(radius - other.radius);
            return Double.POSITIVE_INFINITY;
        }
    }

    private static double[] polar(double radius, double angle) {
        return new double[]{radius * Math.sin(angle), radius * Math.cos(angle)};
    }

    private static double distance(double[] a, double[] b) {
        return Math.hypot(a[0] - b[0], a[1] - b[1]);
    }

    private static double[] mix(double[] a, double[] b, double t) {
        return new double[]{a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t};
    }

    private Node nearest(double[] point) {
        double x = point[0], y = point[1], r = Math.hypot(x, y), angle = Math.atan2(x, y);
        double best = Double.POSITIVE_INFINITY;
        Node nearest = null;
        for (int i = 0; i < RINGS; i++) {
            double gap = Math.abs(radii[i] - r);
            if (gap < best) {
                best = gap;
                nearest = new Node(i, -1, radii[i], angle);
            }
        }
        for (int i = 0; i < SPOKES; i++) {
            double projection = x * Math.sin(bearings[i]) + y * Math.cos(bearings[i]);
            Node candidate = new Node(-1, i, Math.max(inner[i], Math.min(outer[i], projection)), bearings[i]);
            double gap = distance(candidate.point, point);
            if (gap < best) {
                best = gap;
                nearest = candidate;
            }
        }
        if (nearest == null) throw new IllegalArgumentException("无法定位道路");
        return nearest;
    }

    private Path plan(double x, double y, double tx, double ty, boolean home) {
        double[] start = {x, y}, target = {tx, ty};
        int last = RINGS * SPOKES + 1;
        Node[] nodes = new Node[last + 1];
        nodes[0] = nearest(start);
        nodes[last] = nearest(target);
        for (int r = 0; r < RINGS; r++)
            for (int s = 0; s < SPOKES; s++)
                nodes[1 + r * SPOKES + s] = new Node(r, s, radii[r], bearings[s]);

        // 在 40 个路口和起止投影间跑 Dijkstra。同环走短圆弧，同放射路走径向线段。
        double[] cost = new double[nodes.length];
        boolean[] done = new boolean[nodes.length];
        int[] prev = new int[nodes.length];
        Arrays.fill(cost, Double.POSITIVE_INFINITY);
        cost[0] = 0;
        while (!done[last]) {
            int u = -1;
            for (int i = 0; i < nodes.length; i++)
                if (!done[i] && (u < 0 || cost[i] < cost[u])) u = i;
            if (u < 0 || !Double.isFinite(cost[u])) throw new IllegalStateException("镜场道路不连通");
            done[u] = true;
            for (int v = 1; v < nodes.length; v++) {
                if (done[v]) continue;
                double candidate = cost[u] + nodes[u].cost(nodes[v]);
                if (candidate < cost[v] - EPS) {
                    cost[v] = candidate;
                    prev[v] = u;
                }
            }
        }
        List<Node> route = new ArrayList<>();
        for (int i = last; i > 0; i = prev[i]) route.add(nodes[i]);
        List<double[]> points = new ArrayList<>();
        points.add(start);
        Node from = nodes[0];
        line(points, from.point);
        for (int i = route.size() - 1; i >= 0; i--) {
            Node to = route.get(i);
            if (from.sameRing(to)) {
                double angle = from.arcTo(to);
                int n = (int) Math.ceil(from.cost(to) / SAMPLE);
                for (int j = 1; j < n; j++) points.add(polar(from.radius, from.angle + angle * j / n));
            }
            line(points, to.point);
            from = to;
        }
        // 仅返程时从道路中心线接回车辆精确初始坐标。出车止于投影，不穿过镜场。
        if (home) line(points, target);
        double[] endpoint = home ? target : from.point;
        if (points.size() == 1) points.add(endpoint);
        else points.set(points.size() - 1, endpoint);
        return new Path(points.toArray(new double[points.size()][]), from.id(), distance(from.point, target));
    }

    private static void line(List<double[]> out, double[] end) {
        double[] start = out.get(out.size() - 1);
        double length = distance(start, end);
        if (length < EPS) return;
        int n = (int) Math.ceil(length / SAMPLE);
        for (int j = 1; j < n; j++) out.add(mix(start, end, (double) j / n));
        out.add(end);
    }
}
