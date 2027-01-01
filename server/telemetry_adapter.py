"""Pluggable telemetry ingestion and deterministic timeline replay adapters for Car RS."""
import json
import math
from pathlib import Path
import threading
import time

from werkzeug.exceptions import BadRequest

if __package__:
    from .app import BOOL_FIELDS, VIEWS
else:
    from app import BOOL_FIELDS, VIEWS

META_KEYS = frozenset({"vehicleId", "timestamp", "ts", "seq", "source", "deviceId"})
SPEED_ALIASES = frozenset({"speed", "carSpd", "CarSpeed"})
DOOR_INT_MAP = {
    0: (False, False),
    1: (True, False),
    2: (False, True),
    3: (True, True),
}
DOOR_STR_MAP = {
    "0": (False, False),
    "closed": (False, False),
    "off": (False, False),
    "none": (False, False),
    "1": (True, False),
    "left": (True, False),
    "2": (False, True),
    "right": (False, True),
    "3": (True, True),
    "both": (True, True),
    "open": (True, True),
    "on": (True, True),
}


def _is_real_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _parse_speed(value):
    if not _is_real_number(value) or not (0 <= value <= 120):
        raise BadRequest("无效车速取值，需在 0..120 范围内")
    return int(round(value))


def _parse_bool(value, field_name):
    if type(value) is bool:
        return value
    if type(value) is int and value in (0, 1):
        return bool(value)
    raise BadRequest(f"无效布尔字段取值: {field_name}")


def _parse_door_state(value):
    if type(value) is bool:
        return value, value
    if type(value) is int and value in DOOR_INT_MAP:
        return DOOR_INT_MAP[value]
    if isinstance(value, str):
        key = value.strip().lower()
        if key in DOOR_STR_MAP:
            return DOOR_STR_MAP[key]
    raise BadRequest("无效车门状态取值: doorSt")


def _parse_battery(value):
    if not _is_real_number(value) or not (0 <= value <= 100):
        raise BadRequest("无效电量取值，需在 0..100 范围内")
    return int(value) if float(value).is_integer() else round(float(value), 1)


def _parse_temperature(value):
    if not _is_real_number(value) or not (-40 <= value <= 120):
        raise BadRequest("无效温度取值，需在 -40..120 范围内")
    return int(value) if float(value).is_integer() else round(float(value), 1)


def normalize_telemetry(fleet, payload):
    """Validate and map an external telemetry packet without mutating fleet state."""
    if not isinstance(payload, dict):
        raise BadRequest("请提交 JSON 遥测对象")
    vehicle = payload.get("vehicleId")
    if not isinstance(vehicle, str) or vehicle not in fleet.cars:
        raise BadRequest("未知模拟车辆")

    updates = {}

    def assign(field, value):
        if field in updates and updates[field] != value:
            raise BadRequest(f"冲突字段取值: {field}")
        updates[field] = value

    for key, raw in payload.items():
        if key in META_KEYS:
            continue
        if key in SPEED_ALIASES:
            assign("speed", _parse_speed(raw))
        elif key == "doorSt":
            left, right = _parse_door_state(raw)
            assign("leftDoor", left)
            assign("rightDoor", right)
        elif key in BOOL_FIELDS:
            assign(key, _parse_bool(raw, key))
        elif key == "view":
            if not isinstance(raw, str) or raw not in VIEWS:
                raise BadRequest("无效视角取值: view")
            assign("view", raw)
        elif key == "battery":
            assign("battery", _parse_battery(raw))
        elif key == "temperature":
            assign("temperature", _parse_temperature(raw))
        else:
            raise BadRequest(f"不支持的遥测字段: {key}")

    if not updates:
        raise BadRequest("未提供有效的遥测字段")
    return vehicle, updates


def ingest_telemetry(fleet, payload):
    """Atomically validate, map, apply and broadcast one external telemetry packet."""
    vehicle, updates = normalize_telemetry(fleet, payload)
    with fleet.changed:
        car = fleet.cars[vehicle]
        next_engine = updates.get("engine", car["engine"])
        if "speed" in updates and updates["speed"] > 0 and not next_engine:
            raise BadRequest("请先启动模拟车辆")
        if updates.get("engine") is False and "speed" not in updates:
            updates["speed"] = 0
        fleet.seq += 1
        car.update(updates)
        car["seq"] = fleet.seq
        result = car.copy()
        fleet.changed.notify_all()
        return result


def load_timeline(path, fleet):
    """Read and validate a deterministic replay timeline JSON file."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list) or not raw:
        raise ValueError("回放时间轴必须为非空 JSON 数组")
    events = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"回放事件 #{index} 必须为对象")
        at = item.get("at")
        if not _is_real_number(at) or at < 0:
            raise ValueError(f"回放事件 #{index} 的 at 必须为非负有限数值")
        vehicle = item.get("vehicleId")
        field = item.get("field")
        if not isinstance(field, str) or not field:
            raise ValueError(f"回放事件 #{index} 缺少有效的 field")
        normalize_telemetry(fleet, {"vehicleId": vehicle, field: item.get("value")})
        events.append({
            "at": float(at),
            "vehicleId": vehicle,
            "field": field,
            "value": item.get("value"),
            "_index": index,
        })
    events.sort(key=lambda ev: (ev["at"], ev["_index"]))
    for ev in events:
        ev.pop("_index", None)
    return tuple(events)


class TimelineReplay:
    """Background daemon driver that replays JSON timeline events into a Fleet."""

    def __init__(self, fleet, path, loop=True, speed_factor=1.0, loop_gap=0.5):
        if not _is_real_number(speed_factor) or speed_factor <= 0:
            raise ValueError("speed_factor 必须为正数")
        if not _is_real_number(loop_gap) or loop_gap < 0:
            raise ValueError("loop_gap 不能为负数")
        self.fleet = fleet
        self.path = Path(path)
        self.loop = bool(loop)
        self.speed_factor = float(speed_factor)
        self.loop_gap = float(loop_gap)
        self.events = load_timeline(self.path, fleet)
        self._period = self.events[-1]["at"] + self.loop_gap
        self._cursor = 0
        self._cycle_offset = 0.0
        self._applied = 0
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread = None

    def step_until(self, elapsed_sec):
        """Deterministically apply all events scheduled at or before elapsed_sec."""
        if not _is_real_number(elapsed_sec) or elapsed_sec < 0:
            raise ValueError("elapsed_sec 必须为非负有限数值")
        applied_now = []
        with self._lock:
            while self._cursor < len(self.events):
                ev = self.events[self._cursor]
                due = self._cycle_offset + ev["at"]
                if due > elapsed_sec:
                    break
                snapshot = ingest_telemetry(
                    self.fleet,
                    {"vehicleId": ev["vehicleId"], ev["field"]: ev["value"]},
                )
                applied_now.append(snapshot)
                self._cursor += 1
                self._applied += 1
                if self._cursor >= len(self.events) and self.loop and self._period > 0:
                    self._cycle_offset += self._period
                    self._cursor = 0
        return applied_now

    def _next_due(self):
        with self._lock:
            if self._cursor >= len(self.events):
                return None
            return self._cycle_offset + self.events[self._cursor]["at"]

    def _run(self):
        origin = time.monotonic()
        while not self._stop.is_set():
            due = self._next_due()
            if due is None:
                break
            elapsed = (time.monotonic() - origin) * self.speed_factor
            wait_sec = (due - elapsed) / self.speed_factor
            if wait_sec > 0:
                if self._stop.wait(wait_sec):
                    break
            if self._stop.is_set():
                break
            elapsed_now = (time.monotonic() - origin) * self.speed_factor
            self.step_until(elapsed_now)

    def start(self):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return self
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="car-timeline-replay", daemon=True)
            self._thread.start()
        return self

    def stop(self, timeout=2.0):
        self._stop.set()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=timeout)

    def status(self):
        with self._lock:
            running = self._thread is not None and self._thread.is_alive()
            return {
                "mode": "replay",
                "running": running,
                "loop": self.loop,
                "speedFactor": self.speed_factor,
                "loopGap": self.loop_gap,
                "eventCount": len(self.events),
                "appliedCount": self._applied,
                "cursor": self._cursor,
                "file": str(self.path),
            }
