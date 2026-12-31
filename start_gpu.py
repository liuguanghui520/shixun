"""Serve the dashboard on loopback, optionally relaying its single read-only endpoint."""
import argparse
import http.client
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit


ROOT = Path(__file__).resolve().parent
PLAYER = Path("tuanjie/0a907e23a13d93d4")
PLAYER_FILES = ("webgpu.loader.js", "webgpu.framework.js", "webgpu.wasm", "webgpu.data")
GPU_FLAGS = ["--force_high_performance_gpu", "--force-high-performance-gpu",
             "--use-angle=d3d11", "--enable-gpu"]


def gateway_origin(value):
    url = urlsplit(value)
    if (url.scheme not in ("http", "https") or not url.hostname or url.username is not None
            or url.path not in ("", "/", "/api/state") or url.query or url.fragment or url.port == 0):
        raise argparse.ArgumentTypeError("Expected a gateway origin, e.g. http://127.0.0.1:9000")
    return url


def player_build():
    """An optional local path points at a trusted export, never a second server."""
    config = ROOT / "tuanjie/build.path"
    try:
        folder = ROOT / PLAYER
        if config.is_file():
            directory = config.read_text(encoding="utf-8-sig").strip()
            if not directory:
                return None
            folder = ROOT / directory
        if all((folder / name).is_file() and (folder / name).stat().st_size for name in PLAYER_FILES):
            return folder.resolve()
    except (OSError, ValueError):
        pass
    return None


class Dashboard(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".wasm": "application/wasm",
                      ".data": "application/octet-stream"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def list_directory(self, path):
        self.send_error(404)

    def translate_path(self, path):
        local = Path(super().translate_path(path))
        # Only the four known filenames may be mapped outside the dashboard.
        if local.parent == ROOT / PLAYER and local.name in PLAYER_FILES:
            folder = player_build()
            if folder:
                return str(folder / local.name)
        return str(local)

    def send_head(self):
        # Both the standalone and live dashboards must keep backend config private.
        path = Path(super().translate_path(self.path)).resolve()
        static_root = path.parent == ROOT and path.suffix.lower() in {".html", ".js", ".css"}
        asset = (path.is_relative_to(ROOT / "scene") or path.is_relative_to(ROOT / "tuanjie"))
        if not (path == ROOT or static_root or
                asset and path.suffix.lower() in {".html", ".js", ".css", ".txt", ".wasm", ".data"}):
            self.send_error(404)
            return None
        return super().send_head()

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/tuanjie/available":
            body = b"true" if player_build() else b"false"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if path != "/api/state":
            return super().do_GET()
        origin = self.server.gateway
        if not origin:
            self.send_error(503, "Start with --gateway to enable live mode")
            return
        connection = (http.client.HTTPSConnection if origin.scheme == "https"
                      else http.client.HTTPConnection)(origin.hostname, origin.port, timeout=3)
        headers = {"Accept": "application/json", "Cache-Control": "no-cache"}
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            headers["Authorization"] = auth
        try:
            connection.request("GET", "/api/state", headers=headers)
            response = connection.getresponse()
            status = response.status if response.status in (200, 401, 403) else 502
            data = response.read(4194305) if status == 200 else b"{}"
            if len(data) > 4194304:
                status, data = 502, b"{}"
        except (OSError, http.client.HTTPException):
            status, data = 502, b"{}"
        finally:
            connection.close()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def launch(url):
    roots = [Path(os.environ[key]) for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA")
             if key in os.environ]
    browsers = [base / exe for exe in ("Microsoft/Edge/Application/msedge.exe",
                                       "Google/Chrome/Application/chrome.exe") for base in roots]
    browser = next((p for p in browsers if p.is_file()), None) or shutil.which("msedge") or shutil.which("chrome")
    if not browser:
        print("Edge or Chrome not found. Open the URL above in a WebGL 2 browser.")
        return
    profile = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "HeliosTwin" / "GPU"
    subprocess.Popen([str(browser), f"--user-data-dir={profile}", "--no-first-run",
                      "--no-default-browser-check", *GPU_FLAGS, "--new-window", url])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gateway", type=gateway_origin, help="Existing HTTP(S) gateway origin")
    parser.add_argument("--port", type=int, help="Loopback port (default 8080 or an available port)")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    try:
        server = ThreadingHTTPServer(("127.0.0.1", 8080 if args.port is None else args.port), Dashboard)
    except OSError:
        if args.port is not None:
            raise
        server = ThreadingHTTPServer(("127.0.0.1", 0), Dashboard)
    with server:
        server.gateway = args.gateway
        url = f"http://127.0.0.1:{server.server_port}/" + ("?live=1" if args.gateway else "")
        print(f"HELIOS TWIN  {url}   [Ctrl+C to stop]", flush=True)
        if not args.no_browser:
            launch(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
