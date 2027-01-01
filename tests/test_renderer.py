from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

import start_gpu
from tuanjie.prepare_flow_f import bind_facility_ids


class FlowFacilityLayoutTest(unittest.TestCase):
    def test_facility_ids_match_the_model_anchor_coordinates(self):
        points = [{'x': 94.5, 'z': -29}, {'x': 77.5, 'z': -29}]
        layout = {'pieces': [{'name': 'main', 'points': points}]}
        items = [{'kind': 'facility', 'asset': 'main', 'id': 'M01', 'x': 77.5, 'y': -29},
                 {'kind': 'facility', 'asset': 'main', 'id': 'M02', 'x': 94.5, 'y': -29}]
        bind_facility_ids(layout, items)
        bind_facility_ids(layout, items)
        self.assertEqual([p['dashboardId'] for p in points], ['M02', 'M01'])
        with self.assertRaisesRegex(ValueError, 'M01'):
            bind_facility_ids(layout, [dict(items[0], x=78)])


class RendererTest(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "dashboard"
        (self.root / "tuanjie").mkdir(parents=True)
        (self.root / "index.html").write_bytes(b"dashboard")
        root = patch.object(start_gpu, "ROOT", self.root)
        root.start()
        self.addCleanup(root.stop)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), start_gpu.Dashboard)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        Thread(target=self.server.serve_forever, args=(0.05,), daemon=True).start()

    def get(self, path, expected=200):
        client = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        self.addCleanup(client.close)
        client.request("GET", path)
        response = client.getresponse()
        self.assertEqual(response.status, expected)
        if path.endswith(".wasm"):
            self.assertEqual(response.getheader("Content-Type"), "application/wasm")
        return response.read()

    def test_auto_detect_requires_complete_nonempty_export(self):
        folder = self.root / start_gpu.PLAYER
        folder.mkdir()
        for filename in start_gpu.PLAYER_FILES:
            self.assertEqual(self.get("/tuanjie/available"), b"false")
            (folder / filename).write_bytes(b"export")
        self.assertEqual(self.get("/tuanjie/available"), b"true")
        (folder / "webgpu.data").write_bytes(b"")
        self.assertEqual(self.get("/tuanjie/available"), b"false")

    def test_same_port_serves_only_export_files_from_configured_directory(self):
        folder = self.root.parent / "Team Build"
        folder.mkdir()
        for name in (*start_gpu.PLAYER_FILES, "other.js"):
            (folder / name).write_bytes(name.encode())
        config = self.root / "tuanjie/build.path"
        for directory in ("../Team Build", str(folder)):
            config.write_text(directory + "\n", encoding="utf-8-sig")
            self.assertEqual(self.get("/?live=1"), b"dashboard")
            self.assertEqual(self.get("/tuanjie/available"), b"true")
            prefix = "/" + start_gpu.PLAYER.as_posix() + "/"
            for name in start_gpu.PLAYER_FILES:
                self.assertEqual(self.get(prefix + name), name.encode())
            self.get(prefix + "other.js", 404)
            self.get("/tuanjie/build.path", 404)
