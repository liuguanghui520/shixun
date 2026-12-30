"""Start the local IoTDA reader and dashboard with automatic IAM login."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from threading import Thread
from urllib.parse import urlsplit

import vehicle_feed as vehicles

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from start_gpu import Dashboard, gateway_origin, launch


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
        else:
            status = "error"
        fields = row["fields"].copy()
        for flag in vehicles.FLAGS.intersection(fields):
            fields[flag] = int(fields[flag] == "是")
        services = [dict(id=row["service"], at=row["at"], stale=not row["fresh"],
                         fields=fields)] if row["at"] else []
        cars.append(dict(id=row["id"], status=status, message=message, services=services))
        if "cloudError" in row:
            cars[-1]["cloudError"] = row["cloudError"]
    cars.append(dict(id="V07", status="unconfigured", message="双车配置仅包含 V02 和 V10", services=[]))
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
    pass


def main():
    parser = argparse.ArgumentParser(description="本机双车只读监测")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    feed = vehicles.Feed()
    with ThreadingHTTPServer(("127.0.0.1", 5286), Api) as api, \
            ThreadingHTTPServer(("127.0.0.1", 8081), Screen) as screen:
        api.feed = feed
        screen.gateway = gateway_origin("http://127.0.0.1:5286")
        Thread(target=api.serve_forever, daemon=True).start()
        url = "http://127.0.0.1:8081/?live=1"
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
            api.shutdown()


if __name__ == "__main__":
    main()
