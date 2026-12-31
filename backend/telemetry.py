"""Read IoTDA reported properties over verified HTTPS. Never follow redirects."""
from datetime import datetime, timezone
from http.client import HTTPSConnection
import json
import math
import re
import time


def now_ms():
    return time.time_ns() // 1_000_000


def error_detail(response, project, device, instance, token):
    """Keep only the response for diagnosis. Never retain request headers."""
    limit = 65536
    raw = response.read(limit + 1)
    secrets = (token, device, project, instance)

    def scrub(value):
        if isinstance(value, dict):
            return {scrub(k): "[已隐藏]" if re.search(
                r"(?i)token|password|secret|authorization|cookie|access[_-]?key|signature", k
            ) else scrub(v) for k, v in value.items()}
        if isinstance(value, list):
            return [scrub(v) for v in value]
        if not isinstance(value, str):
            return value
        for secret in secrets:
            if secret:
                value = value.replace(secret, "[已隐藏]")
        return re.sub(
            r"(?i)\b(authorization|x-(?:auth|subject)-token|password|secret|cookie)"
            r"['\x22]?\s*[:=]\s*[^\r\n,}]+", r"\1=[已隐藏]", value)

    text = raw[:limit].decode("utf-8-sig", errors="replace")
    try:
        body = scrub(json.loads(text))
    except (ValueError, RecursionError):
        body = scrub(text)
    headers = {name: scrub(response.getheader(name)) for name in (
        "X-Request-Id", "X-Openstack-Request-Id", "X-Trace-Id", "X-Auth-Error-Code",
        "X-Auth-Error-Message", "Date", "Retry-After") if response.getheader(name)}
    data = body if isinstance(body, dict) else {}
    error = data.get("error") if isinstance(data.get("error"), dict) else data
    return dict(httpStatus=response.status, at=now_ms(), headers=headers,
                requestId=headers.get("X-Request-Id") or headers.get("X-Openstack-Request-Id")
                or data.get("request_id") or error.get("request_id") or "",
                body=body, truncated=len(raw) > limit)


def fetch(host, project, device, instance, token, *, shadow=True):
    headers = {"X-Auth-Token": token, "Accept": "application/json"}
    if instance:
        headers["Instance-Id"] = instance
    conn = HTTPSConnection(host, timeout=7 if shadow else 3)
    try:
        path = f"/v5/iot/{project}/devices/{device}"
        conn.request("GET", path + ("/shadow" if shadow else ""), headers=headers)
        response = conn.getresponse()
        if response.status != 200:
            return response.status, error_detail(response, project, device, instance, token)
        return 200, json.loads(response.read(1024 * 1024))
    finally:
        conn.close()


def device_status(host, project, device, instance, token):
    code, body = fetch(host, project, device, instance, token, shadow=False)
    if code == 200 and isinstance(body, dict) and body.get("device_id") == device:
        if body.get("status") in ("ONLINE", "OFFLINE"):
            return body["status"]
    return None


def report(device, service, body):
    if not isinstance(body, dict) or body.get("device_id") != device:
        raise ValueError("设备不匹配")
    for item in body.get("shadow") or []:
        if not isinstance(item, dict) or item.get("service_id") != service:
            continue
        data = item.get("reported")
        if not isinstance(data, dict) or not isinstance(data.get("properties"), dict):
            break
        stamp = str(data.get("event_time", ""))
        for fmt in ("%Y%m%dT%H%M%SZ", "%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ"):
            try:
                moment = datetime.strptime(stamp, fmt).replace(tzinfo=timezone.utc)
            except ValueError:
                continue
            return int(moment.timestamp() * 1000), data["properties"]
    raise ValueError("无有效上报")


def fields(service, props):
    out = {}

    def number(key, label, low, high, integer=False):
        if isinstance(props.get(key), bool):
            return
        try:
            n = float(props.get(key))
        except (ValueError, TypeError, OverflowError):
            return
        if math.isfinite(n) and low <= n <= high and (not integer or n.is_integer()):
            out[label] = int(n) if n.is_integer() else n

    if service == "SmartCockpit":
        number("Temp", "座舱温度 ℃", 0, 100)
        number("Humi", "座舱湿度 %", 0, 100)
        number("Lumi", "座舱亮度 nit", 0, 5000)
        number("btrNum", "电量 %", 0, 100)
        number("carSpd", "车速 km/h", 0, 300)
    elif service == "RepairCar":
        for key, label in (("enabled", "车辆已启用"), ("emergency", "急停标志"),
                           ("moving", "运动标志"), ("driveEnabled", "行驶授权状态"),
                           ("hasTask", "任务标志"),
                           ("canInitialized", "CAN 已初始化"), ("canOnline", "CAN 在线"),
                           ("canTempValid", "CAN温度有效"), ("simValid", "模拟温度有效"),
                           ("tempValid", "温度有效标志"),
                           ("ambientValid", "环境有效标志")):
            number(key, label, 0, 1, True)
        number("taskId", "工单号", 0, 2**32-1, True)
        number("remainingTasks", "剩余任务", 0, 65535, True)
        number("leftPwm", "左轮PWM", -100, 100)
        number("rightPwm", "右轮PWM", -100, 100)
        number("canRxCount", "CAN 有效接收", 0, 2**32-1, True)
        number("canTxCount", "CAN 发送计数", 0, 2**32-1, True)
        number("canErrorCount", "CAN 错误计数", 0, 2**32-1, True)
        number("canDroppedCount", "CAN 丢帧计数", 0, 2**32-1, True)
        number("tempSource", "温度来源码", 0, 2, True)
        if out.get("CAN温度有效") == 1:
            number("canTemperature", "CAN 输入温度 ℃", -40, 150)
            number("canTempDeviceId", "CAN温度设备编号", 1, 2**32-1, True)
        if out.get("模拟温度有效") == 1:
            number("simTemp", "模拟输入温度 ℃", -40, 150)
        if out.get("环境有效标志") == 1:
            number("ambientTemp", "环境温度 ℃", 0, 50)
            number("ambientHumi", "环境湿度", 0, 100)
        if (out.get("温度来源码") == 0 and out.get("温度有效标志") == 1
                and out.get("环境有效标志") == 1):
            number("deviceTemp", "设备温度 ℃", -40, 150)
            number("fanSpeed" if "fanSpeed" in props else "fanOutput", "风扇输出", 0, 100)
    elif service == "PatrolVehicle":
        for key, label in (("moving", "运动标志"), ("emergency", "急停标志"),
                           ("patrolActive", "巡检进行中"), ("lampOn", "巡检灯"),
                           ("alarmOn", "告警提示")):
            number(key, label, 0, 1, True)
        number("pwmPct", "驱动占空比 %", 0, 100, True)
        number("lap", "巡检圈次", 0, 65535, True)
        number("row", "巡检排号", 0, 65535, True)
        for key, label, names in (
            ("patrolState", "巡检状态", {"IDLE": "空闲"}),
            ("controlMode", "控制模式", {"MANUAL": "手动", "AUTO": "自动"}),
            ("spot", "巡检镜位", {}),
            ("lastResult", "最近巡检结果", {"OK": "成功"}),
        ):
            value = props.get(key)
            if isinstance(value, str) and re.fullmatch(r"[\w.:-]{1,64}", value):
                out[label] = names.get(value, value)
        source = props.get("windSource")
        if source in ("real", "sim"):
            number("windSpeed", "风速 m/s" if source == "real" else "模拟风速 m/s", 0, 150)
    elif service == "CleanVehicle":
        switch = {"ON": "开", "OFF": "关"}
        for key, label, choices in (
            ("pumpSt", "水泵", switch), ("brushSt", "滚刷", switch),
            ("workMode", "作业模式", {"IDLE": "空闲", "AUTO": "自动", "MANUAL": "手动", "CLEANING": "清洗中"}),
            ("armState", "臂态", {"STOWED": "收拢", "EXTENDED": "展开", "MOVING": "运动中"}),
        ):
            value = props.get(key)
            if isinstance(value, str) and value in choices:
                out[label] = choices[value]
        number("brushRpm", "滚刷 rpm", 0, 100000)
        number("waterLevel", "水位 %", 0, 100)
        number("waterPressure", "水压 MPa", 0, 1000)
        number("detergentLevel", "清洁剂 %", 0, 100)
        number("armAngle", "机械臂仰角 °", 0, 90)
        number("cleanliness", "洁净度 %", 0, 100)
        number("cleanedMirrors", "今日清洗 面", 0, 99999, True)
        number("waterConsumed", "今日耗水 L", 0, 99999)
    return out
