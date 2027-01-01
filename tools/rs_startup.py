"""Start or reuse the matching loopback server for the Car RTX launchers."""
from http.client import HTTPConnection, HTTPException
import json
from pathlib import Path
import subprocess
import sys
import time


ROOT = Path(__file__).resolve().parents[1]


def ready(port, path, build_id):
    # Windows may report a timeout before it reports WSAECONNREFUSED.
    # A read timeout after connecting is different: the port is occupied.
    http = HTTPConnection("127.0.0.1", port, timeout=0.5)
    try:
        try:
            http.connect()
        except (ConnectionRefusedError, TimeoutError):
            return False
        http.sock.settimeout(4)
        http.request("GET", path)
        with http.getresponse() as response:
            if response.status != 200:
                raise SystemExit(f"Port {port} returned HTTP {response.status} for {path}.")
            online = json.loads(response.read(65536))
    except (OSError, HTTPException, ValueError) as exc:
        raise SystemExit(f"Cannot verify the service on 127.0.0.1:{port}: {exc}") from exc
    finally:
        http.close()
    if not isinstance(online, dict) or online.get("api") != "WebGPU" or online.get("buildId") != build_id:
        raise SystemExit(f"Port {port} does not serve the expected WebGPU build {build_id}.")
    return True


def ensure_server(port, path, manifest):
    build_id = json.loads((ROOT / manifest).read_text(encoding="utf-8"))["buildId"]
    if ready(port, path, build_id):
        return
    print(f"Starting Car on 127.0.0.1:{port} ...", flush=True)
    log = ROOT / "logs" / f"rs-launch-{port}.log"
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("ab") as output:
        server = subprocess.Popen(
            [sys.executable, "-B", "-u", "server/rs.py", "--port", str(port)],
            cwd=ROOT, creationflags=subprocess.CREATE_NO_WINDOW,
            stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.STDOUT)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        time.sleep(0.25)
        # If two launchers race, either may have started the matching service.
        if ready(port, path, build_id):
            return
        if server.poll() is not None:
            raise SystemExit(f"Car server on port {port} exited. See {log}")
    raise SystemExit(f"Car server on port {port} did not become ready. See {log}")
