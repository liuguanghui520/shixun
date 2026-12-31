"""Start the local IoTDA reader and dashboard with automatic IAM login."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread
from contextlib import ExitStack
from urllib.parse import urlsplit
from http.client import HTTPSConnection
from urllib.parse import parse_qs, urlencode

import vehicle_feed as vehicles

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from start_gpu import Dashboard, launch
from backend import lan


def dashboard_state(snapshot):
    cars = []
    for row in snapshot["rows"]:
        message = row["message"]
        if row["fresh"]:
            status = "fresh"
        elif message == "上报过期":
            status = "stale"
        elif message == "等待读取":
            status = "waiting"
        elif message == "未绑定":
            status = "unconfigured"
        else:
            status = "error"
        fields = row["fields"].copy()
        for flag in vehicles.FLAGS.intersection(fields):
            fields[flag] = int(fields[flag] == "是")
        services = [dict(id=row["service"], at=row["at"], stale=not row["fresh"],
                         fields=fields)] if row["at"] else []
        if "cockpit" in row:
            services.append(row["cockpit"])
        cars.append(dict(id=row["id"], status=status, message=message, services=services))
        if "deviceStatus" in row:
            cars[-1]["deviceStatus"] = row["deviceStatus"]
        if "cloudError" in row:
            cars[-1]["cloudError"] = row["cloudError"]
    return dict(source="cloud", testDevice=False, now=snapshot["now"], cars=cars, readOnly=True)


class LocalOnly:
    def parse_request(self):
        if not super().parse_request():
            return False
        host = f"127.0.0.1:{self.server.server_port}"
        if (self.headers.get_all("Host") != [host]
                or self.headers.get("Origin", "http://" + host) != "http://" + host
                or self.headers.get("Sec-Fetch-Site") == "cross-site"
                and self.headers.get("Sec-Fetch-Mode") != "navigate"):
            self.send_error(403)
            return False
        return True

    def log_message(self, *args):
        pass


class Api(LocalOnly, BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        snapshot = self.server.feed.snapshot()
        if path == "/api/state":
            snapshot = dashboard_state(snapshot)
        elif path != "/station/vehicles":
            self.send_error(404)
            return
        body = json.dumps(snapshot, ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Screen(LocalOnly, Dashboard):
    def weather(self, query):
        # Fixed upstream, units and fields. The browser still validates sample time and range.
        upstream = HTTPSConnection("api.open-meteo.com", timeout=7)
        try:
            q = parse_qs(query)
            lat, lon = float(q["latitude"][0]), float(q["longitude"][0])
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                raise ValueError()
            params = urlencode(dict(latitude=lat, longitude=lon, timeformat="unixtime",
                                    current="temperature_2m,relative_humidity_2m,direct_normal_irradiance",
                                    forecast_days=1))
            upstream.request("GET", "/v1/forecast?" + params)
            response = upstream.getresponse()
            if response.status != 200:
                return self.send_error(502)
            data = json.loads(response.read(16384))
            body = json.dumps({k: data[k] for k in ("current", "current_units")}).encode()
        except (KeyError, ValueError, OSError, TypeError):
            return self.send_error(502)
        finally:
            upstream.close()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/api/weather":
            return self.weather(url.query)
        if getattr(self.server, "cloud_only", False) and url.path in ("/", "/index.html"):
            if parse_qs(url.query).get("live") != ["1"]:
                self.send_response(302)
                self.send_header("Location", "/?live=1")
                self.end_headers()
                return
        if url.path == "/station/fleet" and getattr(self.server, "station", None):
            body = json.dumps(self.server.station.read(url.path, {})).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        if url.path in ("/api/state", "/station/vehicles"):
            for car in vehicles.SERVICES:
                self.server.feed.follow(car)
            return Api.do_GET(self)
        super().do_GET()


def main():
    parser = argparse.ArgumentParser(description="华为云实车只读大屏")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=8080, help="本机大屏端口")
    parser.add_argument("--api-port", type=int, help="可选兼容旧版只读接口，默认不另开端口")
    lan.options(parser)
    args = parser.parse_args()
    feed = vehicles.Feed()
    with ExitStack() as stack:
        screen = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", args.port), Screen))
        screen.feed = feed
        screen.cloud_only = True
        if args.lan:
            args.api_port = args.api_port or 5286
            stack.enter_context(lan.attach(screen, args, feed, lambda: dashboard_state(feed.snapshot())))
        elif args.api_port:
            api = stack.enter_context(ThreadingHTTPServer(("127.0.0.1", args.api_port), Api))
            api.feed = feed
            Thread(target=api.serve_forever, daemon=True).start()
            stack.callback(api.shutdown)
        url = f"http://127.0.0.1:{screen.server_port}/?live=1"
        try:
            feed.start()
            print(f"{url}  [Ctrl+C to stop]", flush=True)
            if not args.no_browser:
                try:
                    launch(url)
                except OSError:
                    print("未能自动打开浏览器，请访问上方地址。", flush=True)
            screen.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            feed.stop()


if __name__ == "__main__":
    main()
