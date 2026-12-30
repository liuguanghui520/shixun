import http.client
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
import unittest

from start_gpu import Dashboard, gateway_origin


class Fixture(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.requests.append((self.path, self.headers.get("Authorization")))
        self.send_response(self.server.status)
        if self.server.status == 302:
            self.send_header("Location", "/other")
        self.end_headers()
        self.wfile.write(b'{"source":"can"}')


class GatewayTest(unittest.TestCase):
    def serve(self, handler):
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        Thread(target=server.serve_forever, args=(0.05,), daemon=True).start()
        return server

    def setUp(self):
        self.origin = self.serve(Fixture)
        self.origin.requests = []
        self.origin.status = 200
        self.screen = self.serve(Dashboard)
        self.screen.gateway = gateway_origin(f"http://127.0.0.1:{self.origin.server_port}")

    def request(self, method="GET", headers=None):
        client = http.client.HTTPConnection("127.0.0.1", self.screen.server_port, timeout=5)
        self.addCleanup(client.close)
        client.request(method, "/api/state", headers=headers or {})
        return client.getresponse()

    def test_pairing_and_state(self):
        for code in (401, 403):
            self.origin.status = code
            self.assertEqual(self.request().status, code)
        self.origin.status = 200
        response = self.request(headers={"Authorization": "Bearer fixture"})
        self.assertEqual(response.status, 200)
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        self.assertEqual(response.read(), b'{"source":"can"}')
        self.assertEqual(self.origin.requests[-1], ("/api/state", "Bearer fixture"))

    def test_no_writes_no_redirects(self):
        self.assertEqual(self.request("POST").status, 501)
        self.assertEqual(self.origin.requests, [])
        self.origin.status = 302
        self.assertEqual(self.request().status, 502)
        self.assertEqual(len(self.origin.requests), 1)

    def test_unconfigured(self):
        self.screen.gateway = None
        self.assertEqual(self.request().status, 503)

    def test_private_files_not_served(self):
        for path in ("/backend/vehicle-ids.json", "/%62ackend/vehicle-ids.json",
                     "/scene/../backend/vehicle-ids.json", "/refer.txt", "/.git/config"):
            for method in ("GET", "HEAD"):
                with closing(http.client.HTTPConnection("127.0.0.1", self.screen.server_port, timeout=3)) as client:
                    client.request(method, path)
                    self.assertEqual(client.getresponse().status, 404)
        self.assertEqual(self.origin.requests, [])
