"""Unit tests for RS telemetry adapter, replay driver and server routes."""
import json
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

SERVER_DIR = Path(__file__).resolve().parent
TMP_ROOT = SERVER_DIR.parent / ".cache/tmp"
TMP_ROOT.mkdir(parents=True, exist_ok=True)
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

import rs as rs_server
from app import Fleet
from telemetry_adapter import TimelineReplay, ingest_telemetry, load_timeline


class TestRSAdapter(unittest.TestCase):
    def test_manifest_route_returns_no_store_json(self):
        with tempfile.TemporaryDirectory(dir=TMP_ROOT) as tmp:
            gpu_dir = Path(tmp)
            expected = {
                "buildId": "0123456789abcdef",
                "api": "WebGPU",
                "loaderUrl": "/unity-webgpu/0123456789abcdef/rs.loader.js",
                "dataUrl": "/unity-webgpu/0123456789abcdef/rs.data",
                "frameworkUrl": "/unity-webgpu/0123456789abcdef/rs.framework.js",
                "codeUrl": "/unity-webgpu/0123456789abcdef/rs.wasm",
                "streamingAssetsUrl": "/unity-webgpu/0123456789abcdef/StreamingAssets",
            }
            (gpu_dir / "manifest.json").write_text(json.dumps(expected), encoding="utf-8")
            with patch.object(rs_server, "GPU", gpu_dir):
                client = rs_server.create_app().test_client()
                with client.get("/unity-webgpu/manifest.json") as resp:
                    self.assertEqual(resp.status_code, 200)
                    self.assertEqual(resp.headers.get("Cache-Control"), "no-store")
                    self.assertEqual(resp.get_json(), expected)

    def test_adapter_endpoint_default_sim_mode(self):
        client = rs_server.create_app().test_client()
        resp = client.get("/api/adapter")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("Cache-Control"), "no-store")
        self.assertEqual(resp.get_json(), {
            "mode": "sim",
            "replay": None,
            "ingestAuth": "loopback-only",
        })

    def test_ingest_maps_aliases_and_updates_state_and_sse(self):
        app = rs_server.create_app()
        client = app.test_client()
        fleet = app.extensions["car_fleet"]

        stream = fleet.events("CAR_002")
        initial_chunk = next(stream)
        initial_seq = json.loads(initial_chunk.split("data: ", 1)[1])["seq"]

        resp = client.post("/api/ingest", json={
            "vehicleId": "CAR_002",
            "CarSpeed": 42.4,
            "doorSt": 1,
            "headlight": 0,
            "night": True,
            "view": "front",
            "battery": 65.5,
            "temperature": 31,
            "timestamp": 123456,
        })
        self.assertEqual(resp.status_code, 200)
        snap = resp.get_json()
        self.assertEqual(snap["speed"], 42)
        self.assertTrue(snap["leftDoor"])
        self.assertFalse(snap["rightDoor"])
        self.assertFalse(snap["headlight"])
        self.assertTrue(snap["night"])
        self.assertEqual(snap["view"], "front")
        self.assertEqual(snap["battery"], 65.5)
        self.assertEqual(snap["temperature"], 31)
        self.assertGreater(snap["seq"], initial_seq)

        state = client.get("/api/state?vehicleId=CAR_002").get_json()
        self.assertEqual(state["seq"], snap["seq"])
        self.assertEqual(state["speed"], 42)

        sse_chunk = next(stream)
        self.assertIn(f"id: {snap['seq']}", sse_chunk)
        sse_data = json.loads(sse_chunk.split("data: ", 1)[1])
        self.assertEqual(sse_data["speed"], 42)
        self.assertTrue(sse_data["leftDoor"])

        resp2 = client.post("/api/ingest", json={"vehicleId": "CAR_002", "carSpd": 18, "doorSt": "both"})
        self.assertEqual(resp2.status_code, 200)
        snap2 = resp2.get_json()
        self.assertEqual(snap2["speed"], 18)
        self.assertTrue(snap2["leftDoor"] and snap2["rightDoor"])

        resp3 = client.post("/api/ingest", json={"vehicleId": "CAR_002", "doorSt": False})
        self.assertEqual(resp3.status_code, 200)
        snap3 = resp3.get_json()
        self.assertFalse(snap3["leftDoor"] or snap3["rightDoor"])

    def test_ingest_rejects_invalid_values_atomically_and_enforces_engine_rule(self):
        app = rs_server.create_app()
        client = app.test_client()
        before = client.get("/api/state?vehicleId=CAR_002").get_json()

        bad_payloads = [
            None,
            {},
            {"vehicleId": "CAR_999", "speed": 10},
            {"vehicleId": "CAR_002"},
            {"vehicleId": "CAR_002", "speed": 121},
            {"vehicleId": "CAR_002", "carSpd": -1},
            {"vehicleId": "CAR_002", "CarSpeed": True},
            {"vehicleId": "CAR_002", "speed": "fast"},
            {"vehicleId": "CAR_002", "carSpd": 20, "CarSpeed": 30},
            {"vehicleId": "CAR_002", "doorSt": 9},
            {"vehicleId": "CAR_002", "headlight": "yes"},
            {"vehicleId": "CAR_002", "view": "top"},
            {"vehicleId": "CAR_002", "unknownField": 1},
            {"vehicleId": "CAR_002", "night": True, "speed": 999},
        ]
        for body in bad_payloads:
            resp = client.post("/api/ingest", json=body)
            self.assertEqual(resp.status_code, 400, msg=f"expected 400 for {body!r}")

        after = client.get("/api/state?vehicleId=CAR_002").get_json()
        self.assertEqual(after, before)

        off = client.post("/api/ingest", json={"vehicleId": "CAR_002", "engine": False})
        self.assertEqual(off.status_code, 200)
        self.assertEqual(off.get_json()["speed"], 0)
        refused = client.post("/api/ingest", json={"vehicleId": "CAR_002", "speed": 30})
        self.assertEqual(refused.status_code, 400)
        combo = client.post("/api/ingest", json={"vehicleId": "CAR_002", "engine": True, "speed": 35})
        self.assertEqual(combo.status_code, 200)
        self.assertEqual(combo.get_json()["speed"], 35)

    def test_ingest_auth_blocks_non_loopback_without_token(self):
        app = rs_server.create_app(ingest_token="secret-token")
        client = app.test_client()
        denied = client.post(
            "/api/ingest",
            json={"vehicleId": "CAR_002", "speed": 25},
            environ_base={"REMOTE_ADDR": "192.168.1.55"},
        )
        self.assertEqual(denied.status_code, 403)
        allowed = client.post(
            "/api/ingest",
            json={"vehicleId": "CAR_002", "speed": 25},
            headers={"X-Telemetry-Token": "secret-token"},
            environ_base={"REMOTE_ADDR": "192.168.1.55"},
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.get_json()["speed"], 25)
        allowed_bearer = client.post(
            "/api/ingest",
            json={"vehicleId": "CAR_002", "speed": 30},
            headers={"Authorization": "Bearer secret-token"},
            environ_base={"REMOTE_ADDR": "192.168.1.55"},
        )
        self.assertEqual(allowed_bearer.status_code, 200)
        self.assertEqual(allowed_bearer.get_json()["speed"], 30)

    def test_timeline_replay_deterministic_and_background_thread(self):
        events = [
            {"at": 0.5, "vehicleId": "CAR_002", "field": "speed", "value": 42},
            {"at": 0.0, "vehicleId": "CAR_002", "field": "night", "value": True},
        ]
        with tempfile.TemporaryDirectory(dir=TMP_ROOT) as tmp:
            timeline_path = Path(tmp) / "timeline.json"
            timeline_path.write_text(json.dumps(events), encoding="utf-8")

            fleet = Fleet()
            loaded = load_timeline(timeline_path, fleet)
            self.assertEqual([ev["at"] for ev in loaded], [0.0, 0.5])

            replay = TimelineReplay(fleet, timeline_path, loop=True, loop_gap=0.5)
            first = replay.step_until(0.1)
            self.assertEqual(len(first), 1)
            self.assertTrue(fleet.cars["CAR_002"]["night"])
            self.assertEqual(fleet.cars["CAR_002"]["speed"], 0)

            second = replay.step_until(0.5)
            self.assertEqual(len(second), 1)
            self.assertEqual(fleet.cars["CAR_002"]["speed"], 42)

            # Still in loop gap before cycle 2 starts at 1.0s
            self.assertEqual(replay.step_until(0.9), [])
            third = replay.step_until(1.0)
            self.assertEqual(len(third), 1)
            self.assertEqual(replay.status()["appliedCount"], 3)

            # Background thread smoke test with rs.create_app(replay_path=...)
            fast_events = [
                {"at": 0.0, "vehicleId": "CAR_002", "field": "CarSpeed", "value": 55},
                {"at": 0.05, "vehicleId": "CAR_002", "field": "headlight", "value": False},
            ]
            fast_path = Path(tmp) / "fast.json"
            fast_path.write_text(json.dumps(fast_events), encoding="utf-8")
            app = rs_server.create_app(replay_path=fast_path, loop_replay=False)
            bg = app.extensions["car_replay"]
            bg.start()
            try:
                deadline = time.monotonic() + 2.0
                while time.monotonic() < deadline and bg.status()["appliedCount"] < 2:
                    time.sleep(0.02)
            finally:
                bg.stop()
            client = app.test_client()
            adapter = client.get("/api/adapter").get_json()
            self.assertEqual(adapter["mode"], "replay")
            self.assertEqual(adapter["replay"]["appliedCount"], 2)
            self.assertFalse(adapter["replay"]["running"])
            snap = client.get("/api/state?vehicleId=CAR_002").get_json()
            self.assertEqual(snap["speed"], 55)
            self.assertFalse(snap["headlight"])

    def test_timeline_validation_rejects_bad_events(self):
        fleet = Fleet()
        with tempfile.TemporaryDirectory(dir=TMP_ROOT) as tmp:
            bad = Path(tmp) / "bad.json"
            bad.write_text(json.dumps([{"at": -1, "vehicleId": "CAR_002", "field": "speed", "value": 10}]), encoding="utf-8")
            with self.assertRaises(ValueError):
                load_timeline(bad, fleet)

    def test_direct_ingest_helper(self):
        fleet = Fleet()
        res = ingest_telemetry(fleet, {"vehicleId": "CAR_001", "carSpd": 66, "doorSt": "right"})
        self.assertEqual(res["speed"], 66)
        self.assertFalse(res["leftDoor"])
        self.assertTrue(res["rightDoor"])


if __name__ == "__main__":
    unittest.main()
