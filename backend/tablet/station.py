"""HELIOS 三车联调状态机。与平板共享 roads-v4 语义，独立于实车控制。"""
from __future__ import annotations

from bisect import bisect_right
import copy
import json
import math
from pathlib import Path
import random
import re
import threading
import time
from . import dispatch_scenario as dispatch
from .road_network import RoadNetwork

HERE = Path(__file__).resolve().parent
SITE_FILE = HERE.parents[1] / "scene/site-data.js"
MAP = "CSP01-5210d3075d"
WORKFLOW_DISPATCH = "roads-v4"
DISPATCH_PROFILE = "zone-dispatch-v1"
SECTOR_FILE = HERE / "sector.json"
SECTOR = json.loads(SECTOR_FILE.read_text(encoding="utf-8-sig"))
SECTOR_IDS = [v["mirrorId"] for v in SECTOR["visits"]]
SAMPLES = SECTOR["samples"]
PATH_XY = [[x, y] for _, x, y in SAMPLES]
DISTANCES = [s for s, _, _ in SAMPLES]
LAP_M = SECTOR["lapLengthM"]
SEGMENTS = SECTOR["segments"]
SEGMENT_STARTS = [p["startM"] for p in SEGMENTS]
ROW_OF = {v["mirrorId"]: v["row"] for v in SECTOR["visits"]}
ZONE_BY_ID = {z["id"]: z for z in dispatch.ZONES}
ZONE_INDICES = {z["id"]: [i for i, row in enumerate(SECTOR["visits"])
                            if z["firstRow"] <= row["row"] <= z["lastRow"]] for z in dispatch.ZONES}
SPEED_07, SPEED_WORKERS = 45, 75  # 压缩演示时间，单位为虚拟米/秒
DEFECT = {"BROKEN": ("破损", "V02"), "DIRTY": ("污渍", "V10")}
IDENT = r"[A-Za-z0-9._:-]{1,128}"
TICK_MS = 200
_RNG = random.Random(random.SystemRandom().randrange(1 << 63))


def encode(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def now_ms():
    return time.time_ns() // 1_000_000


class RequestError(Exception):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)


def require(ok, message, status=400):
    if not ok:
        raise RequestError(message, status)


class Routes:
    """与大屏共用东、北米制坐标和道路数据。"""
    def __init__(self):
        source = SITE_FILE.read_text(encoding="utf-8-sig")
        site = json.JSONDecoder().raw_decode(source.split("=", 1)[1])[0]
        if site["version"] != MAP or len(site["mirrors"]) != 25594:
            raise ValueError("全站数据不匹配")
        self.roads = RoadNetwork(site)
        # 按弧段校验所有打卡事件，后续只跨过已验证的里程阈值才记账。
        if (SECTOR["mapVersion"] != MAP or len(set(SECTOR_IDS)) != len(SECTOR_IDS)
                or len(SECTOR_IDS) != 559 or PATH_XY[0] != PATH_XY[-1] or DISTANCES[-1] != LAP_M):
            raise ValueError("扇区轨迹版本、镜位或起终点不匹配")
        previous = 0
        for v in SECTOR["visits"]:
            segment = SEGMENTS[bisect_right(SEGMENT_STARTS, v["sM"]) - 1]
            if (segment["kind"] != "ROW" or segment["row"] != v["row"]
                    or not previous < v["sM"] <= segment["endM"]):
                raise ValueError("扇区逐排打卡事件无效")
            previous = v["sM"]
        self.starts = {o["id"]: (o["x"], o["y"]) for o in site["items"] if o["kind"] == "car"}


def car(car_id, starts):
    x, y = starts[car_id]
    return dict(id=car_id, x=x, y=y, phase="待命", target="", orderId="",
                progress=0, control="AUTO", feedback="DEMO", reportedAt=0, route=[], mode="STANDBY",
                stopRoad="", stopGapM=0, patrolLabel="")


def dispatch_plan():
    """Route only. Each mission generates fresh hidden findings when it starts."""
    result = []
    for mid in SECTOR_IDS:
        zone = dispatch.zone_for_row(ROW_OF[mid])
        result.append(dict(mirrorId=mid, preset="NORMAL", current="NORMAL",
                           zoneId=zone["id"] if zone else "",
                           zoneName=zone["name"] + " · " + zone["rows"] if zone else ""))
    return result


def new_mission_faults(zone_id):
    """Fresh hidden findings for every patrol launch. More cleaning than repair."""
    indices = sorted(ZONE_INDICES[zone_id])
    repairs = 2 if _RNG.random() < 0.55 else 1
    total = _RNG.randint(5 if repairs == 2 else 4, min(6, len(indices)))
    chosen = sorted(_RNG.sample(indices, total))
    broken = set(_RNG.sample(range(total), repairs))
    faults = {}
    dirty_slots = []
    for slot, index in enumerate(chosen):
        mid = SECTOR["visits"][index]["mirrorId"]
        if slot in broken:
            manual = repairs == 2 and slot == min(broken)
            faults[mid] = dict(type="BROKEN", priority="紧急" if manual else _RNG.choice(["普通", "普通", "紧急"]),
                               detail=(_RNG.choice(["支架与镜面复合损坏，现场无法修复", "驱动机构卡死，超出随车维修能力"])
                                       if manual else _RNG.choice(["镜面局部破裂", "镜面裂纹，可现场修复", "镜面边缘破损"])),
                               outcome="MANUAL" if manual else "DONE")
        else:
            dirty_slots.append(mid)
            faults[mid] = dict(type="DIRTY", priority=_RNG.choices(["紧急", "普通", "低"], [3, 5, 3])[0],
                               detail=_RNG.choice(["重度污渍，遮挡反射面", "浮尘覆盖镜面", "灰尘带覆盖镜面", "局部浮灰"]),
                               outcome="DONE")
    if dirty_slots and not any(f["priority"] == "紧急" for f in faults.values()):
        faults[dirty_slots[0]]["priority"] = "紧急"
    return faults


def fresh(routes):
    s = dict(mapVersion=MAP, workflow=WORKFLOW_DISPATCH,
                version=1, snapshotSeq=1, round=1, lap=1, runId="",
                status="READY", index=0, source="DEMO",
                cars=[car(v, routes.starts) for v in ("V07", "V02", "V10")],
                orders=[], visits=[], visitCount=0, runCount=0, message="")
    s.update(plan=dispatch_plan(), dispatchProfile=DISPATCH_PROFILE, selectedZone="A")
    prepare_patrol(s, routes)
    return s


def prepare_patrol(s, routes):
    c = car("V07", routes.starts)
    s["cars"][0] = c
    s["sectorId"] = "S01-S02"
    zone_id = s.get("selectedZone", "A")
    indices = ZONE_INDICES[zone_id]
    s.update(index=indices[0], zoneDone=0, zoneTotal=len(indices), lap=1)
    c.update(sM=0, patrolLabel="已选 " + ZONE_BY_ID[zone_id]["name"] + " · 等待出发")


def sector_position(s, distance):
    c = s["cars"][0]
    k = bisect_right(SEGMENT_STARTS, distance) - 1
    seg = SEGMENTS[k]
    first, last = seg["firstIndex"], seg["lastIndex"]
    idx = min(last - 1, bisect_right(DISTANCES, distance, first, last + 1) - 1)
    f = (distance - DISTANCES[idx]) / (DISTANCES[idx + 1] - DISTANCES[idx])
    c["x"], c["y"] = (a + (b - a) * f for a, b in zip(PATH_XY[idx], PATH_XY[idx + 1]))
    c["sM"] = distance
    span = seg["endM"] - seg["startM"]
    within = distance - seg["startM"]
    c.update(route=PATH_XY[first:last + 1], duration=round(1000 * span / SPEED_07),
             elapsed=round(1000 * within / SPEED_07), progress=int(100 * within / span))
    if seg["kind"] == "ROW":
        row = seg["row"]
        direction = "北向东北" if row % 2 == 0 else "东北向北"
        target = s["plan"][s["index"]]["mirrorId"] if s["index"] < len(s["plan"]) else ""
        c.update(phase="巡检中", target=target, patrolLabel=f"第 {row} 排 · {direction}")
    elif seg["kind"] == "TURN":
        c.update(phase="换排", target="", patrolLabel=f"换排 · 转入第 {SEGMENTS[k+1]['row']} 排")
    else:
        c.update(phase="返回起点", target="", patrolLabel="沿 S01 回程")


def advance_zone(s, routes, at):
    """Patrol the one locked zone; after its last mirror, return to the fixed start."""
    indices = ZONE_INDICES[s["selectedZone"]]
    c = s["cars"][0]
    distance = c["sM"] + SPEED_07 * TICK_MS / 1000
    events = []
    while s["zoneDone"] < len(indices):
        index = indices[s["zoneDone"]]
        if SECTOR["visits"][index]["sM"] > distance:
            break
        s["index"] = index
        events.append(arrive(s, at))
        s["zoneDone"] += 1
    if s["zoneDone"] >= len(indices):
        s["zoneDone"] = len(indices)
        sector_position(s, distance)
        start_zone_return(s, routes, "片区检查完成 · 沿道路返回固定起点")
    else:
        sector_position(s, distance)
    return events


def depart_for_zone(s, routes):
    """Drive from the fixed patrol point to the chosen zone on the road network."""
    zone_id = s["selectedZone"]
    indices = ZONE_INDICES[zone_id]
    first = indices[0]
    start_m = SECTOR["visits"][first]["sM"]
    k = min(len(DISTANCES) - 2, max(0, bisect_right(DISTANCES, start_m) - 1))
    span = DISTANCES[k + 1] - DISTANCES[k]
    f = 0.0 if not span else (start_m - DISTANCES[k]) / span
    entry = [PATH_XY[k][0] + (PATH_XY[k + 1][0] - PATH_XY[k][0]) * f,
             PATH_XY[k][1] + (PATH_XY[k + 1][1] - PATH_XY[k][1]) * f]
    c = s["cars"][0]
    first_mid = SECTOR["visits"][first]["mirrorId"]
    route = routes.roads.plan(c["x"], c["y"], routes.roads.stop(first_mid), entry)
    distance = sum(map(math.dist, route, route[1:]))
    c.update(route=route, target=first_mid, returnMode="route", sM=0,
             patrolLabel="前往 " + ZONE_BY_ID[zone_id]["name"] + " · " + ZONE_BY_ID[zone_id]["rows"])
    phase(c, "前往片区", max(2500, math.ceil(1000 * distance / SPEED_07)))


def start_zone_return(s, routes, label):
    """Return to the fixed patrol point only along the station road network."""
    c = s["cars"][0]
    home = routes.starts["V07"]
    route = routes.roads.plan(c["x"], c["y"], routes.roads.project(*home), home)
    distance = sum(map(math.dist, route, route[1:]))
    c.update(route=route, target="", returnMode="route", patrolLabel=label)
    phase(c, "返回起点", max(2500, math.ceil(1000 * distance / SPEED_07)))


def phase(c, name, duration):
    c.update(phase=name, progress=0, elapsed=0, duration=duration)


def travel(routes, c, target):
    home = routes.starts[c["id"]] if target == c["id"] else None
    goal = routes.roads.project(*home) if home else routes.roads.stop(target)
    c["route"] = routes.roads.plan(c["x"], c["y"], goal, home)
    c["target"] = target if target.startswith("H") else ""
    distance = sum(map(math.dist, c["route"], c["route"][1:]))
    # 演示压缩时间。到达由车模沿折线抵达终点触发，非硬件位置信号。
    duration = max(TICK_MS, math.ceil(1000 * distance / SPEED_WORKERS))
    phase(c, "返回起点" if not c["target"] else "前往目标", duration)


def advance(c):
    c["elapsed"] = min(c["duration"], c["elapsed"] + TICK_MS)
    fraction = c["elapsed"] / c["duration"]
    c["progress"] = int(fraction * 100)
    path = c["route"]
    if path:
        remaining = fraction * sum(map(math.dist, path, path[1:]))
        for a, b in zip(path, path[1:]):
            length = math.dist(a, b)
            if length and remaining <= length:
                t = remaining / length
                c["x"], c["y"] = (a[k] + (b[k] - a[k]) * t for k in (0, 1))
                break
            remaining -= length
        if fraction == 1:
            c["x"], c["y"] = path[-1]
            c["route"] = []
    return fraction == 1


def transition(order, state, detail, at):
    order.update(state=state, updatedAt=at)
    order["history"].append(dict(at=at, state=state, detail=detail))


def complete(s, order, detail, at):
    """按作业车的完工时间关单。"""
    transition(order, "已完成", detail, at)


def arrive(s, at):
    """唯一巡检到点入口。状态机内部生成 visitId，不接受来自客户端的伪到点。"""
    point = s["plan"][s["index"]]
    mirror = point["mirrorId"]
    fault = s.get("missionFaults", {}).get(mirror)
    kind = fault["type"] if fault else "NORMAL"
    s["visitCount"] += 1
    visit = dict(visitId=f"V-{s['visitCount']}", runId=s["runId"], lap=s["lap"], round=s["round"],
                 mirrorId=mirror, at=at, result="正常", orderId="")
    if kind in DEFECT:
        label, vehicle = DEFECT[kind]
        order = dict(orderId=f"WO-{len(s['orders']) + 1:04d}", round=s["round"],
                     mirrorId=mirror, type=kind, vehicle=vehicle, createdAt=at,
                     discoveryVisitId=visit["visitId"], history=[])
        order.update(zoneId=point.get("zoneId", ""), zoneName=point.get("zoneName", ""),
                     priority=fault["priority"], outcome=fault["outcome"],
                     faultDetail=fault["detail"], missionRunId=s["runId"])
        visit["result"] = "发现" + label
        note = "07 " + visit["result"]
        if order.get("zoneName"):
            note = order["zoneName"] + " · " + note + " · " + order.get("faultDetail", "") + " · " + order.get("priority", "普通")
        transition(order, "已建单", note, at)
        s["orders"].append(order)
        visit["orderId"] = order["orderId"]
    s["visits"].append(visit)
    s["visits"] = s["visits"][-120:]  # 快照只带近期记录，全量按本次运行编号索引。
    s["index"] += 1
    return visit


def assign_next(s, routes, c, at):
    candidates = [o for o in s["orders"] if o["vehicle"] == c["id"] and o["state"] == "已建单"
                  and o["round"] == s["round"]]
    if not candidates:
        return False
    ranked = []
    for item in candidates:
        road, t, gap = routes.roads.stop(item["mirrorId"])
        path = routes.roads.plan(c["x"], c["y"], (road, t, gap))
        distance = sum(map(math.dist, path, path[1:]))
        ranked.append((dispatch.PRIORITY_RANK.get(item.get("priority", "普通"), 1),
                       round(distance, 1), item["createdAt"], item["orderId"], item, distance))
    _, _, _, _, order, distance = min(ranked, key=lambda row: row[:4])
    road, _, gap = routes.roads.stop(order["mirrorId"])
    reason = (f"调度：{order.get('priority', '普通')}优先；"
              f"当前虚拟位置距作业点约 {distance:.0f} 米；{c['id'][1:]} 接收演示任务")
    order.update(dispatchDistanceM=round(distance, 1), dispatchReason=reason, assignedAt=at)
    c.update(orderId=order["orderId"], target=order["mirrorId"], route=[], stopRoad=road, stopGapM=gap)
    phase(c, "已派单", 1000)
    transition(order, "已派单", reason, at)
    return True


def return_home(routes, c):
    c.update(orderId="", target="", stopRoad="", stopGapM=0)
    travel(routes, c, c["id"])


def set_vehicle_mode(s, routes, c, mode, at):
    """STANDBY returns to/holds the fixed point; WORK stays put until a job appears."""
    require(mode in ("STANDBY", "WORK"), "车辆模式只能是待命或工作")
    c["mode"] = mode
    if mode == "STANDBY":
        if c["orderId"]:
            order = next((o for o in s["orders"] if o["orderId"] == c["orderId"]
                          and o["vehicle"] == c["id"] and o["round"] == s["round"]), None)
            if order is not None and order["state"] in ("已派单", "前往目标", "作业中"):
                transition(order, "已建单", c["id"][1:] + " 切换为待命，原任务释放并重新排队", at)
            c.update(orderId="", target="", stopRoad="", stopGapM=0, route=[])
        if math.dist((c["x"], c["y"]), routes.starts[c["id"]]) <= 0.01:
            c["x"], c["y"] = routes.starts[c["id"]]
            phase(c, "待命", 0)
        else:
            return_home(routes, c)
    elif c["phase"] in ("待命", "等单中", "返回起点"):
        c.update(orderId="", target="", stopRoad="", stopGapM=0, route=[])
        phase(c, "等单中", 0)


def worker(s, routes, c, at):
    if c["phase"] == "返回起点":
        if advance(c):
            phase(c, "待命", 0)
        return
    if c.get("mode", "STANDBY") != "WORK":
        return
    if c["phase"] in ("待命", "等单中"):
        # Repair and cleaning are independent of whether 07 is running or paused.
        if assign_next(s, routes, c, at):
            return
        phase(c, "等单中", 0)
        return
    if not advance(c):
        return
    order = next((o for o in s["orders"] if o["orderId"] == c["orderId"]
                  and o["vehicle"] == c["id"] and o["mirrorId"] == c["target"]
                  and o["state"] == c["phase"] and o["round"] == s["round"]), None)
    if order is None:
        raise RuntimeError("作业回报不匹配")
    task = "维修" if c["id"] == "V02" else "清洗"
    if c["phase"] == "已派单":
        travel(routes, c, order["mirrorId"])
        transition(order, "前往目标", "沿道路前往 " + c["stopRoad"] + " 停车点", at)
    elif c["phase"] == "前往目标":
        phase(c, "作业中", 10000 if c["id"] == "V02" else 4000)
        transition(order, "作业中", "到达 " + c["stopRoad"] + " 道路停车点，开始" + task, at)
    elif c["phase"] == "作业中":
        if (c["id"] == "V02"
                and order.get("outcome") == "MANUAL"):
            # The repair vehicle reports that this fault is beyond its capability,
            # releases itself immediately, then takes the next queued job (if any).
            order.update(escalatedAt=at, repairResult="FAILED")
            transition(order, "待人工确认", "02 现场维修失败：" + order.get("faultDetail", "超出随车维修能力")
                       + "；已申报人工，02 已释放并继续接单", at)
            c.update(orderId="", target="", route=[], stopRoad="", stopGapM=0)
            phase(c, "待命", 0)
            if not assign_next(s, routes, c, at):
                if c.get("mode") == "WORK":
                    phase(c, "等单中", 0)
                else:
                    return_home(routes, c)
            return
        complete(s, order, c["id"][1:] + " " + task + "完成，工单已关闭", at)
        if not assign_next(s, routes, c, at):
            c.update(orderId="", target="", route=[], stopRoad="", stopGapM=0)
            phase(c, "等单中", 0)


def simulate(s, routes, at):
    patrol = s["cars"][0]
    events = []
    if s["status"] == "RUNNING":
        if patrol["phase"] == "前往片区":
            if advance(patrol):
                patrol.pop("returnMode", None)
                zone_id = s["selectedZone"]
                s["index"] = ZONE_INDICES[zone_id][0]
                s["zoneDone"] = 0
                sector_position(s, SECTOR["visits"][s["index"]]["sM"])
        elif patrol["phase"] == "返回起点" and patrol.get("returnMode") == "route":
            if advance(patrol):
                patrol.update(phase="待命", progress=0, elapsed=0, duration=0, route=[], target="",
                              patrolLabel="已返回固定起点")
                s["status"] = "ENDED"
                s["message"] = ("当前巡检已取消，07 已沿道路返回固定起点" if s.pop("missionCancelled", False)
                                else s["selectedZone"] + "区巡检完成并已返回起点，可下达新的片区巡检指令")
        else:
            events = advance_zone(s, routes, at)
    for c in s["cars"][1:]:
        worker(s, routes, c, at)
    return events


def zone_summary(s):
    """Per-zone counts for the current demonstration round."""
    current = [o for o in s["orders"] if o["round"] == s["round"]]
    result = []
    for zone in dispatch.ZONES:
        planned = [p for p in s["plan"] if p.get("zoneId") == zone["id"] and p["preset"] != "NORMAL"]
        orders = [o for o in current if o.get("zoneId") == zone["id"]]
        result.append(dict(id=zone["id"], name=zone["name"], rows=zone["rows"],
                           selected=zone["id"] == s.get("selectedZone"),
                           planned=len(planned),
                           repairPlanned=sum(p["preset"] == "BROKEN" for p in planned),
                           cleanPlanned=sum(p["preset"] == "DIRTY" for p in planned),
                           discovered=len(orders), repair=sum(o["type"] == "BROKEN" for o in orders),
                           clean=sum(o["type"] == "DIRTY" for o in orders),
                           completed=sum(o["state"] == "已完成" for o in orders),
                           humanPending=sum(o["state"] == "待人工确认" for o in orders)))
    return result


def change(s, routes, method, path, data):
    status = s["status"]
    editable = status in ("READY", "ENDED")
    unfinished = any(o["state"] != "已完成" for o in s["orders"])
    if method == "PUT" and re.fullmatch("/plans/" + IDENT, path):
        raise RequestError("分区巡检由车辆发现异常，不支持手动修改预设", 409)
    zone_action = re.fullmatch(r"/zones/([A-E])/select", path)
    if method == "POST" and zone_action:
        require(editable, "巡检进行中，片区已上锁；完成返航后才能选择下一片区", 409)
        zone_id = zone_action[1]
        zone = ZONE_BY_ID[zone_id]
        s["selectedZone"] = zone_id
        s["message"] = "已选择 " + zone["name"] + " · " + zone["rows"] + "，启动后只巡检该片区"
        prepare_patrol(s, routes)
        return
    vehicle_mode = re.fullmatch(r"/vehicles/(V02|V10)/mode", path)
    if method == "POST" and vehicle_mode:
        c = next(c for c in s["cars"] if c["id"] == vehicle_mode[1])
        mode = data.get("driveMode")
        set_vehicle_mode(s, routes, c, mode, now_ms())
        s["message"] = c["id"][1:] + (" 已切换为工作，等待或立即执行工单" if mode == "WORK"
                                      else " 已切换为待命，留在或返回固定点")
        return
    if method == "POST" and path == "/patrol-runs":
        require(editable, "当前巡检已启动", 409)
        s["runCount"] += 1
        start = s["cars"][0]
        prepare_patrol(s, routes)
        s["cars"][0].update(x=start["x"], y=start["y"])
        s.pop("missionCancelled", None)
        s.update(runId=f"R-{s['runCount']}", status="RUNNING", message="")
        s["missionFaults"] = new_mission_faults(s["selectedZone"])
        depart_for_zone(s, routes)
        return
    order_action = re.fullmatch(r"/orders/(" + IDENT + r")/actions", path)
    if method == "POST" and order_action:
        order = next((o for o in s["orders"] if o["orderId"] == order_action[1]), None)
        require(order is not None, "未查到此工单", 404)
        require(data.get("action") == "HUMAN_CONFIRM", "未知人工操作")
        require(order["state"] == "待人工确认", "当前工单无需人工确认", 409)
        at = now_ms()
        order.update(completionKind="人工处置", humanConfirmedAt=at, repairResult="MANUAL_CONFIRMED")
        complete(s, order, "人工已查看并确认：现场无法修复，按人工处置结单；02 不受阻继续执行其他工单", at)
        return
    match = re.fullmatch(r"/patrol-runs/(" + IDENT + ")/actions", path)
    require(method == "POST" and match, "无此操作", 404)
    require(match[1] in ("current", s["runId"]), "巡检编号已变化，请刷新", 409)
    action = data.get("action")
    if action == "PAUSE":
        require(status == "RUNNING", "当前未运行", 409)
        s["status"] = "PAUSED"
    elif action == "RESUME":
        require(status == "PAUSED", "当前未暂停", 409)
        s.update(status="RUNNING", message="")
    elif action == "END":
        require(status in ("PAUSED", "RUNNING"), "当前没有巡检任务", 409)
        s.update(status="RUNNING", message="当前巡检已取消，07 正沿道路返回固定起点")
        s.pop("missionFaults", None)
        s["missionCancelled"] = True
        c = s["cars"][0]
        home = routes.starts["V07"]
        if math.dist((c["x"], c["y"]), home) <= 0.01:
            s["status"] = "ENDED"
            s.pop("missionCancelled", None)
            s["message"] = "当前巡检已取消，07 位于固定起点"
            c.update(phase="待命", progress=0, target="", route=[], patrolLabel="已返回固定起点")
        else:
            start_zone_return(s, routes, "已取消巡检 · 沿道路返回固定起点")
    elif action == "RESET":
        require(editable and not unfinished, "请先结束巡检并完成所有工单", 409)
        s.update(status="READY", runId="", index=0, lap=1, message="")
        s["round"] += 1
        prepare_patrol(s, routes)
        for p in s["plan"]:
            p["current"] = p["preset"]
    else:
        raise RequestError("未知巡检操作")


class Store:
    """Session-scoped protocol state. Restarting the server cannot replay old commands."""
    def __init__(self, routes):
        self.routes = routes
        self.lock = threading.RLock()
        self.s = fresh(routes)
        self.requests = {}
        self.visits = {}

    def snapshot(self):
        public = copy.deepcopy(self.s)
        public.pop("missionFaults", None)
        result = dict(public, serverTime=now_ms(), sectorPath=PATH_XY if public["sectorId"] else [])
        result["zones"] = [{k: z[k] for k in ("id", "name", "rows", "selected", "discovered", "repair", "clean",
                                              "completed", "humanPending")} for z in zone_summary(self.s)]
        result["humanPending"] = sum(o["state"] == "待人工确认" for o in self.s["orders"]
                                     if o["round"] == self.s["round"])
        return result

    def tick(self, at):
        with self.lock:
            status = self.s["status"]
            if status != "RUNNING":
                workers = self.s["cars"][1:]
                # 作业车有独立运行权：巡检暂停或结束后仍继续执行已有和排队工单。
                follow_up = any(
                    c["phase"] == "返回起点" or
                    (c.get("mode") == "WORK" and (
                        c["phase"] not in ("待命", "等单中", "返回起点") or
                        any(o["vehicle"] == c["id"] and o["state"] == "已建单"
                            and o["round"] == self.s["round"] for o in self.s["orders"])))
                    for c in workers)
                if not follow_up:
                    return
            # 只复制本帧可变对象。点坐标、旧事件和历史明细均只读，快照沿用原值。
            s = dict(self.s, cars=[c.copy() for c in self.s["cars"]],
                     plan=[p.copy() for p in self.s["plan"]], visits=self.s["visits"].copy(),
                     orders=[dict(o, history=o["history"].copy()) for o in self.s["orders"]])
            try:
                events = simulate(s, self.routes, at)
            except RuntimeError:
                s = copy.deepcopy(self.s)
                s.update(status="PAUSED", message="虚拟路线计算失败，请结束后核对任务")
                s["version"] += 1
                events = []
            s["snapshotSeq"] += 1
            if events:
                self.visits.setdefault(s["runId"], []).extend(events)
            self.s = s

    def prepare_write(self, state, method, path):
        pass

    def write(self, method, path, data):
        require(isinstance(data, dict), "请求必须是 JSON 对象")
        rid = data.get("requestId")
        require(isinstance(rid, str) and re.fullmatch(IDENT, rid), "请求编号无效")
        key = json.dumps([method, path, data], sort_keys=True, separators=(",", ":"))
        with self.lock:
            require(data.get("mode", "DEMO") == "DEMO", "联调服务仅支持演示", 409)
            row = self.requests.get(rid)
            if row:
                require(key == row[0], "请求编号已用于其他操作", 409)
                return self.snapshot()
            version = data.get("version")
            require(type(version) is int and version == self.s["version"], "版本已变化，请刷新后再操作", 409)
            s = copy.deepcopy(self.s)
            try:
                self.prepare_write(s, method, path)
                change(s, self.routes, method, path, data)
            except RuntimeError:
                raise RequestError("无法规划虚拟路线，请检查镜位", 409)
            s["version"] += 1
            s["snapshotSeq"] += 1
            self.requests[rid] = (key, s["version"], s["runId"])
            self.s = s
            return self.snapshot()

    def read(self, path, query):
        with self.lock:
            if path == "/station/snapshot":
                return self.snapshot()
            req = re.fullmatch(r"/requests/(" + IDENT + ")", path)
            if req:
                row = self.requests.get(req[1])
                require(row, "未查到该请求，执行未确认", 404)
                return dict(requestId=req[1], status="APPLIED", version=row[1], runId=row[2], snapshot=self.snapshot())
            order = re.fullmatch(r"/orders/(" + IDENT + ")", path)
            if order:
                result = next((o for o in self.s["orders"] if o["orderId"] == order[1]), None)
                require(result, "未查到此工单", 404)
                return result
            try:
                limit, offset = int(query.get("limit", 100)), int(query.get("offset", 0))
            except ValueError:
                raise RequestError("分页参数无效")
            require(1 <= limit <= 500 and 0 <= offset < 2**31, "分页参数超出范围")
            if path == "/orders":
                items = [o for o in self.s["orders"] if all(o[k] == query[k]
                         for k in ("vehicle", "state", "type") if k in query)]
                return dict(orders=items[offset:offset + limit], total=len(items))
            visits = re.fullmatch(r"/patrol-runs/(" + IDENT + ")/visits", path)
            if visits:
                run = self.s["runId"] if visits[1] == "current" else visits[1]
                items = self.visits.get(run, [])
                return dict(visits=items[offset:offset + limit], total=len(items))
            raise RequestError("无此查询", 404)


def reject_constant(_):
    raise ValueError("non-finite")
