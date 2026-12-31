"""Run production Loopback over real HTTP with private loopback, JVM assets and temporary SQLite."""
from __future__ import annotations

import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time

JVM = Path(__file__).resolve().parent
CHECKS = JVM.parent
MAIN = CHECKS.parent / "app/src/main"
SRC = MAIN / "java/com/chongqing/cspstation"
sys.dont_write_bytecode = True
sys.path.insert(0, str(CHECKS.parents[1] / "联调服务"))
import service

JSON_HASH = "518080049ba83181914419d11a25d9bc9833a2d729b6a6e7469fa52851356da8"


def tools():
    args = argparse.ArgumentParser()
    args.add_argument("--jdk", type=Path)
    args.add_argument("--jar", type=Path)
    opts = args.parse_args()
    homes = [opts.jdk] if opts.jdk else [
        os.getenv("JDK8"), r"C:\Program Files\Java\jdk1.8.0_251", os.getenv("JAVA_HOME")]
    jdk = next((Path(d) / "bin" for d in homes if d and (Path(d) / "bin/javac.exe").is_file()), None)
    if not jdk:
        raise FileNotFoundError("Specify a JDK 8 directory using -JdkHome")
    caches = [os.getenv("GRADLE_USER_HOME"), r"D:\GPT\CSPDev\cache\gradle", Path.home() / ".gradle"]
    jar = opts.jar or next((f for c in caches if c for f in Path(c).glob(
        "caches/modules-2/files-2.1/org.json/json/20180813/*/json-20180813.jar")), None)
    if not jar or hashlib.sha256(jar.read_bytes()).hexdigest() != JSON_HASH:
        raise ValueError("Specify the binary org.json:json:20180813 jar using -JsonJar")
    return jdk.resolve(), jar.resolve()


class DelayedReply(service.Handler):
    """No request or business logic changes. Delay the second START reply after the SQLite commit."""
    def send_data(self, body, mime="application/json; charset=utf-8", status=200):
        with self.server.records_lock:
            record = (self.command, self.path, status)
            self.server.records.append(record)
            delay = record == ("POST", "/patrol-runs", 200) and self.server.records.count(record) == 2
        if delay:
            time.sleep(7.5)
        return super().send_data(body, mime, status)


def verify_records(server):
    """Count writes on the wire, including rejected ones. A duplicate with the same ID must fail too."""
    records = server.records
    writes = [entry for entry in records if entry[0] != "GET"]
    first = ("POST", "/patrol-runs/R-1/actions", 200)
    expected = [
        ("PUT", "/plans/default", 200), ("PUT", "/plans/default", 409),
        ("POST", "/patrol-runs", 200), first, first, first, first,
        ("POST", "/patrol-runs", 200), ("POST", "/patrol-runs/R-2/actions", 200)]
    if writes != expected:
        raise AssertionError(f"Unexpected write sequence: {writes}")
    with server.store.lock:
        db = server.store.db
        total = db.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
        rid = db.execute("SELECT id FROM requests WHERE run='R-2' ORDER BY version LIMIT 1").fetchone()[0]
    if total != 8:
        raise AssertionError("Unexpected number of committed writes")
    receipt = ("GET", f"/requests/{rid}", 200)
    poll = ("GET", "/station/snapshot", 200)
    if records[-5:-1] != [receipt, poll, ("GET", "/requests/missing-test-receipt", 404), poll]:
        raise AssertionError("Recovery did not reconcile each receipt with a read-only snapshot")
    if records.count(poll) != 5:
        raise AssertionError("Expected exactly five read-only snapshots")
    print("PASS 5 snapshots, 2 receipt lookups, 8 committed writes, 1 rejected stale write, 0 retries")


def run():
    jdk, jar = tools()
    with tempfile.TemporaryDirectory(dir=CHECKS, prefix=".http-") as tmp:
        work = Path(tmp)
        with service.Server(work / "test.sqlite", port=0) as server:
            host, port = server.server_address
            if host != "127.0.0.1" or not port:
                raise RuntimeError("Private loopback required")
            original = (SRC / "Loopback.java").read_text("utf-8-sig")
            endpoint = "http://127.0.0.1:5286"
            if original.count(endpoint) != 1:
                raise ValueError("Production endpoint changed. Review temporary port override.")
            test_src = work / "Loopback.java"
            test_src.write_text(original.replace(endpoint, f"http://{host}:{port}"), "utf-8")
            sources = [test_src, SRC / "Station.java", SRC / "SectorRoute.java", *sorted(JVM.rglob("*.java"))]
            subprocess.run([jdk / "javac.exe", "-encoding", "UTF-8", "-source", "8", "-target", "8",
                            "-proc:none", "-classpath", jar, "-d", work, *sources], check=True, timeout=90)
            server.records = []
            server.records_lock = threading.Lock()
            server.RequestHandlerClass = DelayedReply
            server.worker.start()
            thread = threading.Thread(target=server.serve_forever, name="loopback-test")
            thread.start()
            try:
                subprocess.run([jdk / "java.exe", "-Dfile.encoding=UTF-8", "-ea", "-classpath",
                                os.pathsep.join((str(work), str(jar))), "com.chongqing.cspstation.RunCheck",
                                MAIN / "assets", "LoopbackCheck"], check=True, timeout=80)
            finally:
                server.shutdown()
                thread.join()
            verify_records(server)
    print("PASS server stopped, temporary classes and isolated SQLite removed")


if __name__ == "__main__":
    run()
