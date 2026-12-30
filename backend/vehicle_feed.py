"""Two IoTDA shadow GETs. No device logins, command topics, or work-order mutations."""
import json
import os
import re
import threading
import iam
import telemetry as tel

HOST = "6ca531573a.st1.iotda-app.cn-north-4.myhuaweicloud.com"
SERVICES = {"V02":"RepairCar", "V10":"CleanVehicle"}
TTL = 6000
LABELS = {
    "V02":("车辆已启用","急停标志","运动标志","任务标志","工单号","CAN 在线","设备温度 ℃","风扇输出","温度来源码","温度有效标志","环境有效标志"),
    "V10":("作业模式","水泵","滚刷","臂态","滚刷 rpm","水位 %","水压 MPa","清洁剂 %"),
}
FLAGS = {"车辆已启用","急停标志","运动标志","任务标志","CAN 在线"}


def subject_token(value):
    value = value.strip()
    if value.startswith("{"):
        try:
            headers = json.loads(value)
        except ValueError:
            raise ValueError("响应头 JSON 不完整，请复制 X-Subject-Token 的值") from None
        value = next((v for k, v in headers.items() if k.lower() == "x-subject-token"), "")
        if not isinstance(value, str) or not value.strip():
            raise ValueError("响应头缺少 X-Subject-Token")
        value = value.strip()
    if value.lower().startswith(("token_cn-", "x-iam-trace-id:")):
        raise ValueError("这是 IAM 追踪 ID，请改用 X-Subject-Token 的完整值")
    if not re.fullmatch(r"[!-~]{1,32768}", value):
        raise ValueError("请只粘贴 X-Subject-Token 的值或完整的响应头 JSON")
    return value


def settings(project, instance, v02, v10, token):
    if isinstance(token, iam.Session):
        if token.account.project != project:
            raise ValueError("自动登录的项目 ID 必须与配置文件一致")
    else:
        token = subject_token(token)
    if (not re.fullmatch("[a-fA-F0-9]{32}", project)
            or not re.fullmatch(r"[a-zA-Z0-9_-]{0,128}", instance)):
        raise ValueError("请核对北京四项目 ID、实例 ID 和临时令牌")
    ids = {"V02":v02, "V10":v10}
    for key, value in ids.items():
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}_CSP"+key[1:]+"Bridge01",value):
            raise ValueError(key[1:]+" 需要该车的完整设备 ID，不能只填名称或设备标识码")
    return project, instance, ids, token


def project_fields(car, device, payload, now):
    at, props = tel.report(device, SERVICES[car], payload)
    if at <= 0 or at > now + TTL:
        raise ValueError("上报时间异常")
    source = tel.fields(car, props)
    fields = {}
    for k in LABELS[car]:
        value = source.get(k)
        if value is None:
            continue
        if k in FLAGS:
            if value not in (0,1):
                continue
            value = ("否","是")[int(value)]
        fields[k] = value
    if not fields:
        raise ValueError("无有效属性")
    return at, fields


def invalid_token(code, detail):
    payload = detail.get("body") if isinstance(detail, dict) else None
    return code == 401 or (code == 403 and isinstance(payload, dict)
                           and payload.get("error_code") == "IOTDA.000004")


class Feed:
    def __init__(self, fetch=tel.fetch):
        self.fetch = fetch
        self.lock = threading.Lock()
        self.cancel = threading.Event()
        self.rows = {}
        self.latest = {}
        self.errors = {}

    def stop(self):
        with self.lock:
            self.cancel.set()
            self.rows.clear()
            self.latest.clear()
            self.errors.clear()

    def connect(self, config):
        self.stop()
        self.cancel = threading.Event()
        for car in SERVICES:
            threading.Thread(target=self.poll, args=(self.cancel, car, config), daemon=True).start()

    def poll(self, stop, car, config):
        project, instance, ids, auth = config
        auto = isinstance(auth, iam.Session)
        while not stop.is_set():
            delay, at, fields, problem = 3, 0, {}, ""
            detail = None
            try:
                token = auth.current() if auto else auth
                if stop.is_set():
                    return
                code, body = self.fetch(HOST, project, ids[car], instance, token)
                if auto and invalid_token(code, body) and not stop.is_set():
                    token = auth.current(rejected=token)
                    if stop.is_set():
                        return
                    code, body = self.fetch(HOST, project, ids[car], instance, token)
                if code == 200:
                    at, fields = project_fields(car, ids[car], body, tel.now_ms())
                else:
                    detail = body
                    problem = {400:"请求参数错误",401:"令牌失效",403:"云端拒绝访问 (403)",404:"设备或项目未找到",429:"云端限流"}.get(code,"云端读取失败")
                    payload = detail.get("body") if detail else None
                    if isinstance(payload, dict) and payload.get("error_code") == "IOTDA.000004":
                        problem = "访问令牌无效"
                    delay = 0 if code in (400,401,403,404) else 30
            except iam.AuthError as exc:
                problem, delay = str(exc), 0
            except ValueError:
                problem, delay = "影子无有效上报", 10
            except Exception:
                problem, delay = "云端连接异常", 12
            with self.lock:
                if stop.is_set():
                    return
                if at and at < self.latest.get(car,0):
                    fields, problem = {}, "旧上报已丢弃"
                if at and not problem:
                    self.latest[car] = at
                if detail:
                    self.errors[car] = detail
                else:
                    self.errors.pop(car, None)
                self.rows[car] = (self.latest.get(car,0), fields, problem)
            if not delay or stop.wait(delay):
                return

    def snapshot(self, now=None):
        with self.lock:
            now = tel.now_ms() if now is None else now
            rows = []
            for car,service in SERVICES.items():
                at, fields, issue = self.rows.get(car,(0,{},"等待云端授权" if not self.rows else "等待读取"))
                fresh = not issue and bool(fields) and 0 <= now-at <= TTL
                rows.append(dict(id=car,service=service,at=at,fresh=fresh,
                                 message=issue or ("上报有效" if fresh else "上报过期"),
                                 fields=fields.copy() if fresh else {}))
                if car in self.errors:
                    rows[-1]["cloudError"] = self.errors[car]
            return dict(source="IoTDA",readOnly=True,now=now,rows=rows)


def local_defaults():
    try:
        data = json.loads(iam.CONFIG.read_text("utf-8-sig"))
        if not isinstance(data, dict) or data.get("host") != HOST:
            return {}
        keys = ("PROJECT", "INSTANCE", "V02", "V10")
        values = {key: data[key] for key in keys}
        settings(*(values[k] for k in keys), "local-validation")
        return values
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def window(feed):
    import tkinter as tk
    from tkinter import ttk
    root = tk.Tk()
    root.title("光热协同  |  华为云双车只读接入")
    box = ttk.Frame(root,padding=20)
    box.pack(fill="both",expand=True)
    ttk.Label(box,text="CSPStation    /    实车状态",font=("Microsoft YaHei",15,"bold")).grid(row=0,columnspan=2,sticky="w")
    ttk.Label(box,text="北京四 · 只查询两车影子。令牌仅存本机内存，请勿发送到聊天。").grid(row=1,columnspan=2,pady=10,sticky="w")
    entries = []
    defaults = local_defaults()
    for i,(caption,key) in enumerate([("项目 ID","PROJECT"),("实例 ID（选填）","INSTANCE"),
                                      ("02 完整设备 ID","V02"),("10 完整设备 ID","V10"),("手动 Token（选填）","TOKEN")],2):
        ttk.Label(box,text=caption).grid(row=i,column=0,sticky="w",pady=5)
        ent = ttk.Entry(box,width=52,show="*" if key=="TOKEN" else "")
        ent.grid(row=i,column=1,padx=8)
        if key!="TOKEN":
            ent.insert(0,os.getenv("CSP_IOT_"+key) or defaults.get(key,""))
        entries.append(ent)
    hint=ttk.Label(box,text="自动登录读取 vehicle-ids.json 中的 iam.password，可选手动 Token。")
    hint.grid(row=7,columnspan=2,sticky="w",pady=8)
    def go(session=None):
        try:
            auth = session or entries[-1].get().strip() or iam.Session(iam.Account.load())
            cfg=settings(*(x.get().strip() for x in entries[:-1]), auth)
        except (ValueError, iam.AuthError) as e:
            hint.config(text=str(e))
            return
        entries[-1].delete(0,"end")
        feed.connect(cfg)
        mode = "自动登录与续期" if isinstance(auth, iam.Session) else "手动令牌"
        hint.config(text=f"{mode} · 每车约 3 秒读取一次")
    actions = ttk.Frame(box)
    actions.grid(row=8,columnspan=2,sticky="w")
    ttk.Button(actions,text="连接并读取",command=go).pack(side="left",padx=10)
    ttk.Button(actions,text="停止读取",command=feed.stop).pack(side="left")
    state=ttk.Label(box,text="")
    state.grid(row=9,columnspan=2,pady=12,sticky="w")
    def update():
        rows = feed.snapshot()["rows"]
        state.config(text="    ".join(r["id"][1:]+"  "+r["message"] for r in rows))
        if any(r.get("cloudError", {}).get("httpStatus") in (400,401,403,404) for r in rows):
            hint.config(text="本次失败的车辆已暂停轮询。请查看大屏「通信诊断」，调整后重新连接。")
        root.after(1000,update)
    ttk.Label(box,text="关闭本窗口将停止大屏和双车服务。保留窗口可随时重新授权。").grid(row=10,columnspan=2,sticky="w")
    try:
        account = iam.Account.load()
        if account.password:
            go(iam.Session(account))
    except iam.AuthError as exc:
        hint.config(text=str(exc) + "，仍可使用手动 Token。")
    update()
    root.mainloop()
