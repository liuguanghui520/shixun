package com.chongqing.cspstation;

import java.io.File;
import java.lang.reflect.InvocationTargetException;
import java.lang.reflect.Method;
import org.json.JSONArray;
import org.json.JSONObject;

/** Start a fresh JVM per test so one run cannot leak mutable state into another. */
public final class RunCheck {
    public static void main(String[] args) throws Throwable {
        File assets = new File(args[0]);
        Station.load(new android.content.Context(assets));
        String name = args[1];
        if ("StationCheck".equals(name)) {
            smoke();
            return;
        }
        Class<?> test;
        try {
            test = Class.forName("com.chongqing.cspstation." + name);
        } catch (ClassNotFoundException missing) {
            test = Class.forName(name);
        }
        Method method = test.getDeclaredMethod("main", String[].class);
        method.setAccessible(true);
        try {
            method.invoke(null, (Object) new String[0]);
        } catch (InvocationTargetException failure) {
            throw failure.getCause();
        }
    }

    private static void smoke() throws Exception {
        if (!RunCheck.class.desiredAssertionStatus()) throw new AssertionError("Enable -ea");
        assert Station.COUNT == 25594 && Station.points.length == 51188;
        assert "CSP01-5210d3075d".equals(Station.VERSION);
        for (int i = 0; i < Station.COUNT; ++i) {
            assert Station.parse(Station.label(i)) == i : "mirror " + i;
            assert Float.isFinite(Station.points[2*i]) && Float.isFinite(Station.points[2*i+1]);
        }
        for (String id : new String[] {null, "", "H1", "H25594", "h00125", "H１２３４５", "R2-D-03"}) {
            assert Station.parse(id) == -1 : id;
        }
        // The binary latitude is positive south. The unified screens use positive north.
        sample("H00000", 9.6, -166.65);
        sample("H00125", -85.45239, -132.89804);
        sample("H00866", 233.15118, 110.47411);
        sample("H01234", -168.14712, -221.38326);
        sample("H25593", 977.85341, -16.93249);
        assert Station.roads.length() > 0;
        JSONObject doc = new JSONObject().put("points", new JSONArray().put("H00125"))
                .put("at", 1700000000000L).put("state", "已完成");
        JSONObject copy = new JSONObject(doc.toString());
        doc.getJSONArray("points").put("H00866");
        assert copy.getJSONArray("points").length() == 1;
        assert copy.getLong("at") == 1700000000000L && "已完成".equals(copy.getString("state"));
        System.out.println("Station loaded 25594 mirrors, 5 coordinate samples, "
                + Station.roads.length() + " map features. JSON round-trip OK.");
    }

    private static void sample(String id, double east, double north) {
        int p = 2 * Station.parse(id);
        assert Math.abs(Station.points[p] - east) < 0.0001 : id + " east";
        assert Math.abs(Station.points[p + 1] - north) < 0.0001 : id + " north";
    }
}
