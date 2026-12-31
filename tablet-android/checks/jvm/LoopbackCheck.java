package com.chongqing.cspstation;

import android.content.SharedPreferences;
import android.os.Looper;
import org.json.JSONArray;
import org.json.JSONObject;

/** Runs only against the private SQLite service started by loopback_check.py. */
public final class LoopbackCheck implements Loopback.Listener {
    private final SharedPreferences prefs = new SharedPreferences();
    private Loopback client = new Loopback(this, prefs);
    private JSONObject response;
    private String message;
    private boolean rejected;
    private int replies;

    @Override public void result(JSONObject value, String note, boolean bad) {
        response = value;
        message = note;
        rejected = bad;
        ++replies;
    }
    private JSONObject await(boolean expectRejected) throws Exception {
        int previous = replies;
        assert client.busy() : "Expected pending HTTP request";
        Looper.getMainLooper().pump();
        assert !client.busy() && replies == previous + 1 : "Expected exactly one response";
        assert rejected == expectRejected : "Unexpected result " + message;
        return response;
    }
    private boolean hasPending() { return !prefs.getString("pending", "").isEmpty(); }
    private JSONObject cmd(String action, JSONObject prior, String status) throws Exception {
        client.send(action, null, prior);
        JSONObject next = await(false);
        assert next != null && next.getString("status").equals(status) : action;
        assert next.getLong("version") == prior.getLong("version") + 1 : "version " + action;
        assert !hasPending();
        return next;
    }

    private void verify() throws Exception {
        client.poll();
        client.poll(); // must not start a second request while busy
        JSONObject initial = await(false);
        assert initial.getString("status").equals("READY") && initial.getString("source").equals("DEMO");
        assert Station.VERSION.equals(initial.getString("mapVersion"));
        assert Loopback.fixedRoute(initial) && "roads-v3".equals(initial.getString("workflow"));
        assert initial.getJSONArray("plan").length() == 559;
        assert initial.getJSONArray("sectorPath").length() == 3207;
        JSONObject legacy = new JSONObject(initial.toString());
        legacy.remove("workflow");
        assert !Loopback.fixedRoute(legacy) && !Loopback.fixedRoute(null);
        assert !Loopback.fixedRoute(legacy.put("workflow", "v1"));
        assert initial.getJSONArray("cars").length() == 3 && initial.getJSONArray("orders").length() == 0;
        for (int i = 0; i < 3; i++)
            assert initial.getJSONArray("cars").getJSONObject(i).getString("feedback").equals("DEMO");
        client.poll();
        assert await(false).getLong("version") == initial.getLong("version");
        System.out.println("PASS read-only poll, busy suppression and 3 demo cars");

        // No defects here. A deliberately delayed start can run without creating orders.
        JSONArray plan = new JSONArray();
        for (String id : new String[]{"H01234", "H00125"})
            plan.put(new JSONObject().put("mirrorId", id).put("preset", "NORMAL"));
        client.send("SAVE", plan, initial);
        JSONObject saved = await(false);
        assert saved.getJSONArray("plan").length() == 2 && saved.getJSONArray("orders").length() == 0;
        assert "H01234".equals(saved.getJSONArray("plan").getJSONObject(0).getString("mirrorId"));
        assert saved.getLong("version") == initial.getLong("version") + 1 && !hasPending();
        client.send("SAVE", plan, initial); // stale version must be rejected, not retained for replay
        assert await(true) == null && !hasPending();
        JSONObject started = cmd("START", saved, "RUNNING");
        JSONObject paused = cmd("PAUSE", started, "PAUSED");
        client.poll();
        JSONObject observed = await(false);
        assert observed.getString("status").equals("PAUSED");
        assert observed.getLong("version") == paused.getLong("version");
        JSONObject resumed = cmd("RESUME", observed, "RUNNING");
        JSONObject ended = cmd("END", resumed, "ENDED");
        JSONObject reset = cmd("RESET", ended, "READY");
        assert reset.getInt("round") == initial.getInt("round") + 1;
        System.out.println("PASS save, stale 409, start, pause, poll, resume, end, reset");

        // The server saves this START and delays only the response past the real socket timeout.
        long before = System.nanoTime();
        client.send("START", null, reset);
        assert await(true) == null && hasPending() : "Lost the pending request ID";
        long elapsed = (System.nanoTime() - before) / 1000000L;
        assert elapsed >= 5600 : "Expected the real 6 s read timeout";
        client.stop();
        client = new Loopback(this, prefs);
        client.poll();
        JSONObject recovered = await(false);
        assert recovered.getString("status").equals("RUNNING");
        assert recovered.getLong("version") == reset.getLong("version") + 1 && !hasPending();
        assert !recovered.getString("runId").equals(started.getString("runId"));
        System.out.println("PASS delayed START receipt recovered after " + elapsed + " ms, no duplicate start");

        // Unknown pending request: query only, never apply a new operator command on this call.
        prefs.edit().putString("pending", "missing-test-receipt").commit();
        client.send("END", null, recovered);
        JSONObject unchanged = await(true);
        assert "RUNNING".equals(unchanged.getString("status")) && !hasPending();
        assert unchanged.getLong("version") == recovered.getLong("version");
        cmd("END", unchanged, "ENDED");
        System.out.println("PASS unknown receipt blocks write until operator explicitly submits again");
    }

    public static void main(String[] args) throws Exception {
        if (!LoopbackCheck.class.desiredAssertionStatus()) throw new AssertionError("Enable -ea");
        assert "http://192.168.1.20:5286".equals(Loopback.normalizeBase(" 192.168.1.20:5286 "));
        assert "http://10.2.3.4:6000".equals(Loopback.normalizeBase("http://10.2.3.4:6000/"));
        assert "http://172.16.8.9:5286".equals(Loopback.normalizeBase("172.16.8.9:5286"));
        assert "http://127.0.0.1:5286".equals(Loopback.normalizeBase("127.0.0.1:5286"));
        for (String bad : new String[]{null, "", "https://192.168.1.20:5286", "8.8.8.8:5286",
                "192.168.1.20", "192.168.1.20:5286/path", "user@192.168.1.20:5286", "192.168.1.999:5286"}) {
            boolean refused = false;
            try { Loopback.normalizeBase(bad); } catch (IllegalArgumentException expected) { refused = true; }
            assert refused : "Accepted unsafe or incomplete address: " + bad;
        }
        System.out.println("PASS private LAN endpoint normalization and rejection of non-private targets");
        LoopbackCheck check = new LoopbackCheck();
        try { check.verify(); } finally { check.client.stop(); }
    }
}
