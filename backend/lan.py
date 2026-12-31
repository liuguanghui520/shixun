"""HELIOS tablet service. The LAN listener serves only the station protocol."""
import math
import re
import time
from contextlib import ExitStack, contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from ipaddress import IPv4Address, IPv4Network
import json
import socket
from threading import Event, Thread
from urllib.parse import parse_qs, urlsplit

from .tablet import station as st

NETWORKS = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))


def private(ip):
    return any(IPv4Address(ip) in network for network in NETWORKS)


def lan_address():
    candidates = []
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))  # route lookup, no packet sent
            candidates.append(probe.getsockname()[0])
    except OSError:
        pass
    candidates.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    for address in candidates:
        if private(address):
            return address
    raise ValueError("未检测到局域网 IPv4，请连接 Wi-Fi 或指定 --lan-host")


def vehicle_view(feed):
    # Only the two bindings accepted by VehicleActivity. Never expose cloud diagnostics.
    data = feed.snapshot() if feed else {}
    by_id = {row["id"]: row for row in data.get("rows", [])}
    rows = []
    for car, service in (("V02", "RepairCar"), ("V10", "CleanVehicle")):
        row = by_id.get(car, {})
        fresh = row.get("fresh") is True and row.get("service") == service
        rows.append(dict(id=car, service=service, fresh=fresh, at=row.get("at", 0),
                         message="上报有效" if fresh else "暂无有效实车上报" if feed else "未启用云端读取",
                         fields=row["fields"] if fresh else {}))
    return dict(source="IoTDA", readOnly=True, now=data.get("now", st.now_ms()), rows=rows)


def monitor_view(data, now):
    """Only typed display values, never raw IoT reports or diagnostic text."""
    def number(v, low, high):
        return type(v) in (float, int) and low <= v <= high

    devices = []
    limits = {"V02": [(-40, 150), (0, 100), (0, 65535)],
              "V07": [(0, 65535), (0, 100), (0, 150)],
              "V10": [(0, 100), (0, 1000), (0, 100)]}
    if not isinstance(data, dict) or not isinstance(data.get("devices"), list):
        return None
    for row in data["devices"]:
        if not isinstance(row, dict) or not isinstance(row.get("id"), str) or row["id"] not in limits:
            return None
        car, status, at = row["id"], row.get("status"), row.get("at")
        if status not in ("fresh", "offline", "stale", "waiting", "error", "unconfigured"):
            return None
        if type(at) is not int or not 0 <= at <= now:
            at = 0
        if status == "fresh" and (not at or now-at > 6000):
            status = "stale"
        values = row.get("values")
        if not isinstance(values, list) or len(values) != 3:
            return None
        devices.append(dict(id=car, status=status, at=at, values=[
            v if status == "fresh" and number(v, *bounds) else None
            for v, bounds in zip(values, limits[car])]))
    readings = data.get("environment")
    if ([d["id"] for d in devices] != list(limits) or not isinstance(readings, list) or len(readings) != 3):
        return None
    valid = {d["id"] for d in devices if d["status"] == "fresh"}
    environment = []
    for row, bounds in zip(readings, [(-100, 70), (0, 100), (0, 1500)]):
        item = None
        if isinstance(row, dict):
            source, at, value = row.get("source"), row.get("at"), row.get("value")
            if (type(at) is int and at > 0 and number(value, *bounds) and isinstance(source, str)
                    and (source == "weather" and -60000 <= now-at <= 1800000
                         or source in valid and 0 <= now-at <= 6000)):
                item = dict(source=source, at=at, value=value)
        environment.append(item)
    point = data.get("point")
    if point not in ("敦煌", "德令哈", "哈密", "格尔木", "迪拜", "塞维利亚", "瓦尔扎扎特"):
        point = "自定义气象点"
    result = dict(devices=devices, environment=environment, point=point)
    for key, car in (("fault", "V02"), ("inspection", "V07")):
        mirror = data.get(key)
        if car in valid and isinstance(mirror, str) and re.fullmatch(r"H[0-9]{5}", mirror) and int(mirror[1:]) < 25594:
            result[key] = mirror
    return result


class Station(st.Store):
    """One published 64-car frame, plus the three channels the legacy APK understands."""
    def __init__(self):
        super().__init__(st.Routes())
        self.frame = {}
        self.published = 0
        self.publisher = None
        self.updated = 0
        self.visible = False
        self.orders = []
        self.order_revision = ""
        self.order_at = 0
        self.monitor = None
        self.overlay = None
        self.overlay_at = 0

    def display_route(self, data):
        """A short-lived drawing for the renderer only. Never enter the dispatcher or vehicle feed."""
        st.require(isinstance(data, dict) and data.get("mapVersion") == st.MAP, "地图版本错误")
        token = data.get("session")
        st.require(isinstance(token, str) and re.fullmatch(r"[a-f0-9-]{36}", token), "展示编号无效")
        with self.lock:
            st.require(getattr(self, "positions_only", False) and self.fresh(), "请打开联调大屏", 409)
            if self.overlay and time.monotonic()-self.overlay_at < 2:
                st.require(self.overlay["session"] == token, "已有路线在展示", 409)
            if data.get("clear") is True:
                self.overlay = None
                return True
            car, path, progress = data.get("car"), data.get("path"), data.get("progress")
            st.require(car in ("V02", "V07", "V10") and type(progress) in (int, float) and 0 <= progress <= 1
                       and isinstance(path, list) and 2 <= len(path) <= 2048 and
                       all(isinstance(p, list) and len(p) == 2 and
                           all(type(v) in (int, float) and -1050 <= v <= 1050 for v in p)
                           and math.hypot(*p) <= 1050 for p in path), "展示路线无效")
            self.overlay = dict(session=token, car=car, path=path, progress=progress, preview=data.get("preview") is True)
            self.overlay_at = time.monotonic()
            return True

    def publish_orders(self, data):
        st.require(isinstance(data, dict) and data.get("mapVersion") == st.MAP, "地图版本错误")
        revision, rows = data.get("revision"), data.get("orders")
        st.require(isinstance(revision, str) and re.fullmatch(r"[a-f0-9-]{36}", revision)
                   and isinstance(rows, list), "工单版本无效")
        orders = []
        last_id = 0
        for o in rows:
            st.require(isinstance(o, dict) and type(o.get("id")) is int and last_id < o["id"] <= 2147483647
                       and isinstance(o.get("device"), str) and re.fullmatch(r"H[0-9]{5}", o["device"])
                       and int(o["device"][1:]) < 25594
                       and o.get("type") in ("heat", "dust", "part", "angle", "other")
                       and (o.get("part") is None or type(o["part"]) is int and 1 <= o["part"] <= 3)
                       and type(o.get("priority")) is int and 1 <= o["priority"] <= 4
                       and o.get("status") in ("pending", "active", "help", "done", "skipped")
                       and (o.get("vehicle") is None or isinstance(o["vehicle"], str)
                            and re.fullmatch(r"V(?:0[1-9]|[1-5][0-9]|6[0-4])", o["vehicle"]))
                       and type(o.get("pin")) is bool
                       and all(type(o.get(k)) is int and 0 < o[k] < 10**14 for k in ("created", "updated")),
                       "工单格式无效")
            last_id = o["id"]
            orders.append({k: o.get(k) for k in ("id", "device", "type", "part", "priority", "status",
                                                   "vehicle", "pin", "created", "updated")})
        with self.lock:
            st.require(self.fresh() and self.publisher == data.get("client"), "大屏发布者已更换", 409)
            self.orders, self.order_revision, self.order_at = orders, revision, self.published
            return True

    def fresh(self):
        return bool(self.frame) and time.monotonic() - self.updated < 3

    def controlled(self, car):
        if car["id"] == "V07":
            return self.s["status"] in ("RUNNING", "PAUSED")
        return car["mode"] == "WORK" or car["phase"] not in ("待命", "等单中")

    def exchange(self, data):
        st.require(isinstance(data, dict) and data.get("mapVersion") == st.MAP, "地图版本错误")
        client = data.get("client")
        st.require(isinstance(client, str) and 0 < len(client) <= 64, "发布标识错误")
        rows = data.get("cars")
        st.require(isinstance(rows, list) and len(rows) == 64, "需要完整的 64 辆车")
        frame = {}
        for i, c in enumerate(rows, 1):
            st.require(isinstance(c, dict) and c.get("id") == f"V{i:02d}" and
                       c.get("model") in ("V02", "V07", "V10") and
                       all(type(c.get(k)) in (int, float) and math.isfinite(c[k]) and abs(c[k]) <= 2000
                           for k in ("x", "y", "deg")) and
                       all(isinstance(c.get(k), str) and len(c[k]) <= 80 for k in ("phase", "target")),
                       "车队帧无效")
            frame[c["id"]] = {k: c[k] for k in ("id", "model", "x", "y", "deg", "phase", "target")}
            for flag in ("manual", "unavailable"):
                frame[c["id"]][flag] = c.get(flag) is True
        with self.lock:
            visible = data.get("visible") is True
            st.require(not self.fresh() or self.publisher == client or visible and not self.visible,
                       "已有大屏发布车队", 409)
            if self.publisher and (self.publisher != client or not self.fresh()):
                self.release("大屏重新连接，请重新下发任务")
                self.orders, self.order_revision, self.order_at = [], "", 0
                self.overlay = None
            self.publisher, self.frame, self.visible = client, frame, visible
            for car in self.s["cars"]:
                if frame[car["id"]]["manual"]:
                    self.release("大屏已手动接管 " + car["id"], car["id"])
            self.updated, self.published = time.monotonic(), st.now_ms()
            self.monitor = monitor_view(data.get("monitor"), self.published)
            if self.order_revision and data.get("orderRevision") == self.order_revision:
                self.order_at = self.published
            result = dict(mapVersion=st.MAP, status=self.s["status"], snapshotSeq=self.s["snapshotSeq"],
                        orderRevision=self.order_revision,
                        cars=[c.copy() for c in self.s["cars"] if self.controlled(c)])
            if self.overlay and self.updated-self.overlay_at < 2:
                result["overlay"] = self.overlay
            return result

    def release(self, message, target=None):
        # Discard old motion on publisher changes or local takeover. Keep uncompleted jobs queued.
        changed = False
        for car in self.s["cars"]:
            if not self.controlled(car) or (target and car["id"] != target):
                continue
            changed = True
            if car["id"] == "V07":
                self.s["status"] = "ENDED"
                self.s.pop("missionFaults", None)
            else:
                st.set_vehicle_mode(self.s, self.routes, car, "STANDBY", st.now_ms())
            car.update(phase="待命", progress=0, target="", route=[], patrolLabel="")
        if changed:
            self.s["version"] += 1
            self.s["snapshotSeq"] += 1
            self.s["message"] = message

    def blocked(self, car):
        row = self.frame.get(car["id"])
        return not row or row["manual"] or row["unavailable"]

    def tick(self, at):
        with self.lock:
            if not self.fresh():
                self.release("大屏位置已过期，请重新下发任务")
                return
            if any(self.controlled(c) and self.blocked(c) for c in self.s["cars"]):
                return
            super().tick(at)

    def snapshot(self):
        st.require(self.frame, "请打开电脑大屏并保持车队同步", 503)
        result = super().snapshot()
        result["fleetAt"] = self.published
        result["fleetFresh"] = self.fresh()
        result["fleet"] = list(self.frame.values())
        result["cars"] = [c.copy() for c in result["cars"]]
        for car in result["cars"]:
            source = self.frame.get(car["id"])
            if source:
                car.update(x=source["x"], y=source["y"], deg=source["deg"], screenPhase=source["phase"])
                if self.blocked(car):
                    car.update(phase="待命", route=[], control="MANUAL" if source["manual"] else "AUTO")
        if not result["fleetFresh"] or any(self.controlled(c) and self.blocked(c) for c in self.s["cars"]):
            for car in result["cars"]:
                car.update(phase="待命", route=[])
            if result["status"] == "RUNNING":
                result["status"] = "PAUSED"
            result["message"] = ("大屏暂停、车辆故障或本机接管，联动已挂起" if result["fleetFresh"]
                                 else "大屏位置已过期，请恢复电脑上的大屏页面")
        return result

    def read(self, path, query):
        if path == "/station/orders":
            with self.lock:
                now = st.now_ms()
                result = dict(mapVersion=st.MAP, source="DASHBOARD", now=now, at=self.order_at,
                              fresh=self.fresh() and 0 <= now - self.order_at < 3000,
                              revision=self.order_revision)
                if result["fresh"] and query.get("revision") != self.order_revision:
                    result["orders"] = self.orders
                return result
        if path == "/station/fleet":
            with self.lock:
                if getattr(self, "positions_only", False):
                    result = dict(mapVersion=st.MAP, source="DASHBOARD", now=st.now_ms(), at=self.published,
                                fresh=self.fresh(), cars=[{k: c[k] for k in ("id","model","x","y","deg")}
                                for c in self.frame.values()])
                    if query.get("monitor") == "1" and result["fresh"] and self.monitor:
                        result["monitor"] = self.monitor
                    return result
                return dict(mapVersion=st.MAP, source="DEMO", now=st.now_ms(), at=self.published,
                            fresh=self.fresh(), cars=list(self.frame.values()))
        return super().read(path, query)

    def prepare_write(self, state, method, path):
        # Start at the visible position when the tablet takes over a vehicle.
        st.require(self.fresh(), "请打开电脑大屏并保持车队同步", 503)
        if method != "POST":
            return
        for car in state["cars"]:
            source = self.frame[car["id"]]
            if (path == "/patrol-runs" and car["id"] == "V07" or
                    path == "/vehicles/" + car["id"] + "/mode"):
                st.require(not self.blocked(car), "大屏已暂停、接管该车或车辆不可用", 409)
                if not self.controlled(car):
                    car.update(x=source["x"], y=source["y"])


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(5)

    def log_message(self, *args):
        pass

    def reply(self, payload, status=200):
        body = st.encode(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def handle_station(self):
        try:
            self.dispatch()
        except st.RequestError as exc:
            self.reply({"error": str(exc)}, exc.status)
        except (ValueError, RecursionError, OverflowError):
            self.reply({"error": "请求格式无效"}, 400)
        except (TimeoutError, ConnectionError):
            self.close_connection = True

    do_GET = do_POST = do_PUT = do_HEAD = handle_station

    def dispatch(self):
        ip, port = self.server.server_address
        local = ip == "127.0.0.1"
        url = urlsplit(self.path)
        host = f"{ip}:{port}"
        st.require(not url.scheme and not url.netloc and self.headers.get_all("Host") == [host], "地址无效", 403)
        st.require(local or private(self.client_address[0]), "仅允许私网平板", 403)
        st.require(self.headers.get_all("Origin", []) in ([], ["http://" + host])
                   and self.headers.get("Sec-Fetch-Site") not in {"cross-site", "same-site"}, "仅允许同源请求", 403)
        store = self.server.store
        display = getattr(store, "positions_only", False) and url.path == "/station/display-route"
        if display:
            st.require(self.command == "POST", "仅接受路线展示", 405)
        elif getattr(store, "positions_only", False):
            st.require(url.path in ("/station/fleet", "/station/orders"), "仅开放大屏数据", 404)
        if not display and (getattr(store, "positions_only", False) or url.path == "/station/orders"):
            st.require(self.command in ("GET", "HEAD"), "大屏接口只读", 405)
        if not local and url.path in ("/station/snapshot", "/station/fleet"):
            peer = self.client_address[0]
            if peer != getattr(self.server, "last_peer", None):
                self.server.last_peer = peer
                print(f"收到来自 {peer} 的平板快照请求", flush=True)
        if self.command in ("GET", "HEAD"):
            if local and url.path == "/api/state" and self.server.cloud_state:
                return self.reply(self.server.cloud_state())
            if url.path == "/station/vehicles":
                if local and self.server.feed:
                    return self.reply(self.server.feed.snapshot())
                return self.reply(vehicle_view(self.server.feed))
            return self.reply(store.read(url.path, {k: v[0] for k, v in parse_qs(url.query).items()}))
        st.require(self.headers.get_content_type() == "application/json", "仅接受 JSON", 415)
        st.require(not self.headers.get_all("Transfer-Encoding") and
                   len(self.headers.get_all("Content-Length", [])) == 1, "长度无效", 411)
        size = int(self.headers["Content-Length"])
        st.require(0 < size <= 65536, "请求过长", 413)
        raw = self.rfile.read(size)
        st.require(len(raw) == size, "请求不完整")
        doc = json.loads(raw.decode(), parse_constant=st.reject_constant)
        self.reply(store.display_route(doc) if display else store.write(self.command, url.path, doc))


class Server(ThreadingHTTPServer):
    allow_reuse_address = False
    request_queue_size = 64
    daemon_threads = False


@contextmanager
def serving(store, address=None, port=5286, feed=None, cloud_state=None):
    """Separate sockets prevent LAN requests from ever serving local files."""
    with ExitStack() as stack:
        servers = []
        for ip in (["127.0.0.1", address] if address else ["127.0.0.1"]):
            server = stack.enter_context(Server((ip, port), Handler))
            port = server.server_port
            server.store, server.feed = store, feed
            server.cloud_state = cloud_state
            servers.append(server)
        stop = Event()

        def clock():
            while not stop.wait(st.TICK_MS / 1000):
                store.tick(st.now_ms())

        if not getattr(store, "positions_only", False):
            worker = Thread(target=clock)
            worker.start()
            stack.callback(worker.join)
            stack.callback(stop.set)
        for server in servers:
            thread = Thread(target=server.serve_forever, args=(.1,))
            thread.start()
            stack.callback(thread.join)
            stack.callback(server.shutdown)
        yield servers[0]


def options(parser):
    parser.add_argument("--lan", action="store_true", help="同时开放可信局域网平板接口")
    parser.add_argument("--lan-host", help="指定本机私网 IPv4")
    parser.add_argument("--lan-port", type=int, help="平板端口，默认 5286")


@contextmanager
def attach(screen, args, feed=None, cloud_state=None):
    if not args.lan:
        yield
        return
    address = (args.lan_host or lan_address()) if args.lan else None
    if address and not private(address):
        raise ValueError("平板接口仅支持本机私网 IPv4")
    port = args.lan_port or getattr(args, "api_port", 5286)
    with ExitStack() as stack:
        station = Station()
        station.positions_only = feed is not None
        api = stack.enter_context(serving(station, address, port, feed, cloud_state))
        screen.station = station
        if station.positions_only:
            print(f"平板地址 {address}:{api.server_port} · 大屏同步与路线展示", flush=True)
            yield api
            return
        print(f"平板地址 {address or '127.0.0.1'}:{api.server_port} · {station.s['workflow']} · 演示接口无登录认证", flush=True)
        print("本程序不会启动实车控制。请检查是否另有 CAN 或云同步脚本正在读取 5286。", flush=True)
        yield api
