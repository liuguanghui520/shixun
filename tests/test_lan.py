"""Isolated protocol tests. No network beyond loopback, no cloud or hardware."""
import http.client
import json
from types import SimpleNamespace
import unittest

from backend import lan
from backend.tablet import station as st


def frame():
    return dict(client="screen", mapVersion=st.MAP, cars=[
        dict(id=f"V{i:02d}", model={2: "V02", 10: "V10"}.get(i, "V07"),
             x=i, y=-180, deg=90, phase="idle", target="") for i in range(1, 65)])


class LanTest(unittest.TestCase):
    def setUp(self):
        self.store = lan.Station()
        self.frame = frame()

    def post(self, path, **data):
        version = self.store.s["version"]
        return self.store.write("POST", path, dict(version=version, requestId=str(version), **data))

    def test_read_only_publication_and_command_receipts(self):
        with self.assertRaises(st.RequestError):
            self.post("/patrol-runs")
        self.assertEqual(self.store.exchange(self.frame)["cars"], [])
        snap = self.store.read("/station/snapshot", {})
        self.assertEqual(snap["workflow"], "roads-v4")
        self.assertEqual(len(snap["fleet"]), 64)
        self.assertEqual([c["id"] for c in snap["cars"]], ["V07", "V02", "V10"])
        for c in snap["cars"]:
            self.assertEqual((c["x"], c["y"]), (int(c["id"][1:]), -180))
        path = "/zones/B/select"
        self.post(path)
        self.store.write("POST", path, dict(requestId="1", version=1))
        self.assertEqual(self.store.read("/requests/1", {})["version"], 2)
        with self.assertRaises(st.RequestError):
            self.store.write("POST", "/zones/A/select", dict(requestId="1", version=1))
        self.post("/patrol-runs")
        self.assertEqual(self.store.s["cars"][0]["route"][0], [7, -180])
        self.store.tick(st.now_ms())
        pose = self.store.exchange(self.frame)["cars"][0]
        self.assertEqual(pose["id"], "V07")
        self.frame["cars"][6].update(x=pose["x"], y=pose["y"])
        self.store.exchange(self.frame)
        paused = self.post("/patrol-runs/current/actions", action="PAUSE")
        self.assertEqual(paused["status"], "PAUSED")
        self.assertEqual(paused["cars"][0]["x"], paused["fleet"][6]["x"])

    def test_unavailable_and_stale_frames(self):
        self.frame["cars"][6]["manual"] = True
        self.store.exchange(self.frame)
        with self.assertRaises(st.RequestError):
            self.post("/patrol-runs")
        with self.assertRaises(st.RequestError):
            self.store.exchange(dict(self.frame, client="another"))
        with self.assertRaises(st.RequestError):
            self.store.exchange(dict(self.frame, cars=self.frame["cars"][:3]))
        self.frame["cars"][6]["manual"] = False
        self.store.exchange(self.frame)
        self.post("/patrol-runs")
        self.store.updated -= 4
        position = self.store.s["cars"][0]["x"]
        self.store.tick(st.now_ms())
        self.assertEqual(self.store.s["cars"][0]["x"], position)
        self.assertFalse(self.store.read("/station/fleet", {})["fresh"])
        self.assertEqual(self.store.snapshot()["cars"][0]["phase"], "待命")
        with self.assertRaises(st.RequestError):
            self.post("/vehicles/V02/mode", driveMode="WORK")

    def test_dispatch_round(self):
        self.store.exchange(self.frame)
        self.post("/zones/B/select")
        for car in ("V02", "V10"):
            self.post(f"/vehicles/{car}/mode", driveMode="WORK")
        self.post("/patrol-runs")
        for i in range(1600):
            if i % 20 == 0:
                self.store.exchange(self.frame)
            self.store.tick(st.now_ms())
            s = self.store.s
            if s["status"] == "ENDED" and all(o["state"] in ("已完成", "待人工确认") for o in s["orders"]):
                break
        self.assertEqual(s["status"], "ENDED")
        self.assertEqual(s["zoneDone"], s["zoneTotal"])
        self.assertEqual(self.store.read("/patrol-runs/current/visits", {})["total"], s["zoneTotal"])
        self.assertEqual({o["vehicle"] for o in s["orders"]}, {"V02", "V10"})
        for order in s["orders"]:
            if order["state"] == "待人工确认":
                self.post("/orders/" + order["orderId"] + "/actions", action="HUMAN_CONFIRM")
        self.assertTrue(all(o["state"] == "已完成" for o in self.store.s["orders"]))

    def test_loopback_cloud_and_protocol(self):
        self.store.exchange(self.frame)
        feed = SimpleNamespace(snapshot=lambda: dict(rows=[
            dict(id="V02", service="RepairCar", fresh=True, fields={"temp": 20}, cloudError="private")]))
        with lan.serving(self.store, port=0, feed=feed, cloud_state=lambda: {"source": "cloud"}) as api:
            def get(path, **headers):
                client = http.client.HTTPConnection("127.0.0.1", api.server_port, timeout=3)
                try:
                    client.request("GET", path, headers=headers)
                    response = client.getresponse()
                    return response.status, json.loads(response.read())
                finally:
                    client.close()
            self.assertEqual(get("/api/state"), (200, {"source": "cloud"}))
            self.assertEqual(len(get("/station/fleet")[1]["cars"]), 64)
            self.assertEqual(get("/station/link")[0], 404)
            self.assertEqual(get("/backend/vehicle-ids.json")[0], 404)
            self.assertEqual(get("/station/snapshot", Origin="http://other")[0], 403)
            self.assertNotIn("private", str(lan.vehicle_view(feed)))
            self.assertEqual([r["id"] for r in lan.vehicle_view(feed)["rows"]], ["V02", "V10"])

    def test_dashboard_order_revision_and_ownership(self):
        self.store.positions_only = True
        read = lambda **q: self.store.read("/station/orders", q)
        self.store.exchange(self.frame)
        self.assertFalse(read()["fresh"])
        revision = "a" * 36
        item = dict(id=1, device="H25593", status="active", vehicle="V64", priority=4,
                    type="part", part=2, pin=False, created=100, updated=150, note="private")
        data = dict(client="screen", revision=revision, mapVersion=st.MAP, orders=[item])
        self.store.publish_orders(data)
        self.assertNotIn("note", read()["orders"][0])
        self.assertNotIn("orders", read(revision=revision))
        self.assertEqual(self.store.exchange(dict(self.frame, orderRevision=revision))["orderRevision"], revision)
        for bad in (dict(client="other"), dict(orders=[item, item]),
                    dict(orders=[dict(item, device="H25594")]), dict(orders=[dict(item, vehicle="V65")])):
            with self.assertRaises(st.RequestError):
                self.store.publish_orders(dict(data, **bad))
        self.assertEqual(read()["orders"][0]["id"], 1)
        self.store.order_at -= 4000
        self.assertFalse(read()["fresh"])
        self.assertTrue(self.store.read("/station/fleet", {})["fresh"])
        self.store.exchange(dict(self.frame, client="next", visible=True))
        self.assertFalse(read()["fresh"])
        self.store.publish_orders(dict(data, client="next", revision="b"*36, orders=[]))
        self.assertEqual(read()["orders"], [])
        self.store.updated -= 4
        self.assertFalse(read()["fresh"])

    def test_environment_follows_fleet_with_independent_sample_time(self):
        self.store.positions_only = True
        now = st.now_ms()
        devices = [dict(id=car, status="fresh", at=now, values=[None]*3) for car in ("V02","V07","V10")]
        readings = [dict(source="weather", at=now-900000, value=v) for v in (-6.7,58,0)]
        monitor = dict(devices=devices, environment=readings, point="敦煌")
        self.store.exchange(dict(self.frame, monitor=monitor))
        read = lambda: self.store.read("/station/fleet", {"monitor":"1"})
        self.assertEqual(read()["monitor"]["environment"], readings)
        readings[0].update(source="V02", at=now-6100)
        readings[1].update(at=now-1800001)
        self.store.exchange(dict(self.frame, monitor=monitor))
        self.assertEqual(read()["monitor"]["environment"], [None, None, readings[2]])
        self.store.updated -= 4
        self.assertNotIn("monitor", read())

    def test_live_fleet_is_read_only_and_fresh(self):
        self.store.positions_only=True
        self.store.exchange(self.frame)
        with lan.serving(self.store,port=0) as api:
            def request(method,path):
                client=http.client.HTTPConnection("127.0.0.1",api.server_port,timeout=3)
                try:
                    client.request(method,path)
                    r=client.getresponse()
                    return r.status,json.loads(r.read())
                finally:
                    client.close()
            code,snapshot=request("GET","/station/fleet")
            self.assertEqual(code,200)
            self.assertTrue(snapshot["fresh"])
            self.assertEqual(snapshot["source"],"DASHBOARD")
            self.assertEqual(len(snapshot["cars"]),64)
            for c in snapshot["cars"]:
                self.assertEqual(set(c),{"id","model","x","y","deg"})
            self.assertEqual(request("GET","/station/snapshot")[0],404)
            self.assertEqual(request("POST","/station/fleet")[0],405)
            self.assertEqual(request("POST","/station/orders")[0],405)
            self.assertEqual(request("GET","/station/orders")[0],200)
            self.assertEqual(request("POST","/station/link/orders")[0],404)
            self.store.updated-=4
            self.assertFalse(request("GET","/station/fleet")[1]["fresh"])
