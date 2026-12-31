"""Read IoTDA shadows without device logins, commands, or work-order mutations."""
import json
import os
import re
import threading
import time
import iam
import telemetry as tel

HOST = "6ca531573a.st1.iotda-app.cn-north-4.myhuaweicloud.com"
SERVICES = {"V02":"RepairCar", "V10":"CleanVehicle", "V07":"PatrolVehicle"}
TTL = 6000
FLAGS = {"车辆已启用","急停标志","运动标志","任务标志","CAN 在线"}


def load_settings():
    try:
        data = json.loads(iam.CONFIG.read_text("utf-8-sig"))
        if not isinstance(data, dict) or data.get("host") != HOST:
            raise ValueError
        account = iam.Account.from_config(data)
        values = [os.getenv("CSP_IOT_" + key) or data[key]
                  for key in ("PROJECT", "INSTANCE", "V02", "V10")]
        v07 = os.getenv("CSP_IOT_V07") or data.get("V07", "")
        return settings(*values, iam.Session(account), v07=v07)
    except (OSError, KeyError, TypeError, ValueError):
        raise iam.AuthError("请核对 vehicle-ids.json 的域名、项目、实例和设备 ID") from None


def settings(project, instance, v02, v10, session, *, v07=""):
    if session.account.project != project:
        raise ValueError("自动登录的项目 ID 必须与配置文件一致")
    if (not re.fullmatch("[a-fA-F0-9]{32}", project)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{0,128}", instance)):
        raise ValueError("请核对北京四项目 ID 和实例 ID")
    ids = {"V02":v02, "V10":v10}
    if v07:
        ids["V07"] = v07
    for key, value in ids.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}_CSP"+key[1:]+"Bridge01",value):
            raise ValueError(key[1:]+" 需要该车的完整设备 ID，不能只填名称或设备标识码")
    return project, instance, ids, session


def project_fields(car, device, payload, now):
    at, props = tel.report(device, SERVICES[car], payload)
    if at <= 0 or at > now + TTL:
        raise ValueError("上报时间异常")
    fields = tel.fields(SERVICES[car], props)
    for flag in FLAGS.intersection(fields):
        fields[flag] = ("否","是")[fields[flag]]
    if not fields:
        raise ValueError("无有效属性")
    return at, fields


def cockpit_report(device, payload, now):
    # Optional service in the same V10 shadow, with its own event time.
    try:
        at, props = tel.report(device, "SmartCockpit", payload)
    except ValueError:
        return None
    fields = tel.fields("SmartCockpit", props)
    if fields and 0 <= now - at <= TTL:
        return dict(id="SmartCockpit", at=at, stale=False, fields=fields)


def invalid_token(code, detail):
    payload = detail.get("body") if isinstance(detail, dict) else None
    return code == 401 or (code == 403 and isinstance(payload, dict)
                           and payload.get("error_code") == "IOTDA.000004")


class Feed:
    def __init__(self, fetch=tel.fetch, lookup=tel.device_status):
        self.fetch = fetch
        self.lookup = lookup
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.rows = {}
        self.cockpit = None
        self.latest = {}
        self.errors = {}
        self.connections = {}
        self.follow_until = {}

    def follow(self, car):
        # Multiple dashboard tabs share the same reader, including during takeover.
        if car in SERVICES:
            with self.lock:
                self.follow_until[car] = time.monotonic() + 3

    def stop(self):
        with self.lock:
            self.cancel.set()
            self.rows.clear()
            self.cockpit = None
            self.latest.clear()
            self.errors.clear()
            self.connections.clear()

    def start(self):
        try:
            config = load_settings()
        except iam.AuthError as exc:
            with self.lock:
                self.rows = {car: (0, {}, str(exc)) for car in SERVICES}
            return
        ids = config[2]
        with self.lock:
            for car in SERVICES.keys() - ids.keys():
                self.rows[car] = (0, {}, "未绑定")
        for car in ids:
            threading.Thread(target=self.poll, args=(car, config), daemon=True).start()

    def poll(self, car, config):
        project, instance, ids, auth = config
        stop = self.cancel
        next_lookup = 0
        backoff = 1
        while not stop.is_set():
            delay, at, fields, problem = 3, 0, {}, ""
            detail = None
            cockpit = None
            try:
                token = auth.current()
                if stop.is_set():
                    return
                code, body = self.fetch(HOST, project, ids[car], instance, token)
                if invalid_token(code, body) and not stop.is_set():
                    token = auth.current(rejected=token)
                    if stop.is_set():
                        return
                    code, body = self.fetch(HOST, project, ids[car], instance, token)
                if code == 200:
                    now = tel.now_ms()
                    at, fields = project_fields(car, ids[car], body, now)
                    if car == "V10":
                        cockpit = cockpit_report(ids[car], body, now)
                else:
                    detail = body
                    problem = {400:"请求参数错误",401:"令牌失效",403:"云端拒绝访问 (403)",404:"设备或项目未找到",429:"云端限流"}.get(code,"云端读取失败")
                    payload = detail.get("body") if detail else None
                    if isinstance(payload, dict) and payload.get("error_code") == "IOTDA.000004":
                        problem = "访问令牌无效"
                    delay = 0 if code in (400,401,403,404) else 30 if code == 429 else backoff
            except iam.AuthError as exc:
                problem, delay = str(exc), 0
            except ValueError:
                problem, delay = "影子无有效上报", backoff
            except Exception:
                problem, delay = "云端连接异常", backoff
            with self.lock:
                if stop.is_set():
                    return
                if at and at < self.latest.get(car,0):
                    fields, problem = {}, "旧上报已丢弃"
                if at and not problem:
                    self.latest[car] = at
                if car == "V10":
                    if cockpit and cockpit["at"] < self.latest.get("SmartCockpit", 0):
                        cockpit = None
                    if cockpit and not problem:
                        self.latest["SmartCockpit"] = cockpit["at"]
                    self.cockpit = cockpit if not problem else None
                backoff = min(15, backoff * 2) if problem else 1
                if detail:
                    self.errors[car] = detail
                else:
                    self.errors.pop(car, None)
                self.rows[car] = (self.latest.get(car,0), fields, problem)
                expired = not problem and tel.now_ms() - at > TTL
                if not expired:
                    self.connections.pop(car, None)
                    next_lookup = 0
            if not delay:
                return
            # Only diagnose expired reports. A device lookup must never validate old readings.
            if expired and time.monotonic() >= next_lookup:
                start = time.monotonic()
                next_lookup = start + 30
                try:
                    status = self.lookup(HOST, project, ids[car], instance, token)
                except Exception:
                    status = None
                with self.lock:
                    if stop.is_set():
                        return
                    self.connections[car] = status
                delay = max(0, delay - (time.monotonic() - start))
            if not problem and not expired:
                for _ in range(delay):
                    if stop.wait(1):
                        return
                    with self.lock:
                        if time.monotonic() < self.follow_until.get(car, 0):
                            break
            elif stop.wait(delay):
                return

    def snapshot(self, now=None):
        with self.lock:
            now = tel.now_ms() if now is None else now
            rows = []
            for car,service in SERVICES.items():
                at, fields, issue = self.rows.get(car,(0,{},"等待读取"))
                fresh = not issue and bool(fields) and 0 <= now-at <= TTL
                rows.append(dict(id=car,service=service,at=at,fresh=fresh,
                                 message=issue or ("上报有效" if fresh else "上报过期"),
                                 fields=fields.copy() if fresh else {}))
                if car == "V10" and fresh and self.cockpit and 0 <= now-self.cockpit["at"] <= TTL:
                    rows[-1]["cockpit"] = self.cockpit
                if not issue and not fresh and self.connections.get(car):
                    rows[-1]["deviceStatus"] = self.connections[car]
                if car in self.errors:
                    rows[-1]["cloudError"] = self.errors[car]
            return dict(source="IoTDA",readOnly=True,now=now,rows=rows)
