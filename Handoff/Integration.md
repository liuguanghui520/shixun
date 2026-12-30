# Flow F · 网页、车辆与遥测接入

交接基线为 `7b8c009b30eb2be8`。包内可直接体验本机模拟，三辆车、任务和控制状态只保存在本次会话中。华为云、MQTT、实车遥测和远程控制均未接通。建议先做只读遥测，保留独立的本机演示入口作为回归基线。

## 从哪里改

| 任务 | 包内源码与边界 |
| --- | --- |
| 启动与资源 | [全流程入口](../tools/wash_c/flow_f_manual.py)和[手动入口](../tools/wash_c/drive_e_manual.py)经 [run.py](../tools/wash_c/run.py) 和 [release.py](../tools/wash_c/release.py) 加载 WebGPU 版本。浏览器从同一临时回环地址读取 `/pv/index.html`、`/pv/manifest.json` 和 `/unity-webgpu/<buildId>/Build/` 下的文件。不要硬编码端口。 |
| 车辆状态 | [vehicle.js](../web/wash-c/src/vehicle.js) 处理选车、完整快照、SSE、轮询和模拟命令。[useScene.js](../web/wash-c/src/useScene.js) 把选中车辆的状态送至 [CarBridge.ApplyState](../engine/CarTwinWashC/Assets/CarRuntime/CarBridge.cs)。 |
| 手驾与工单 | [driveD.js](../web/wash-c/src/driveD.js) 经 `SetDriveD` 给 [DriveDBridge.cs](../engine/CarTwinWashC/Assets/CarRuntime/DriveDBridge.cs) 发本地操作。引擎以 `car-drive-d` 回传车队位置、车速、机位和工单。界面按画布、车型和时序匹配回执。 |
| 服务 | [cinema_drive.py](../tools/cinema_drive.py) 和 [cinema_preview.py](../tools/cinema_preview.py) 提供本机 HTTP 处理器，使用 [app.py](../server/app.py) 内的 `Fleet`。单独运行 app.py 会启动另一套旧版网页路由。 |

车辆编号为 `CAR_001`（10 清洗车，西镜）、`CAR_002`（02 双排皮卡，东镜六轴检修）、`CAR_003`（07 无人巡检车，双镜仿真扫描）。全流程入口以皮卡预热，随后切换到巡检车，手动入口默认选中皮卡，接口调用应显式传车辆 ID。

## 当前协议

| 同源请求 | 约定 |
| --- | --- |
| `GET /api/adapter` | 演示服务返回 `{"mode":"sim","replay":null,"ingestAuth":"disabled"}`。[adapter.js](../web/wash-c/src/adapter.js) 和驾驶页核验这三个值、车辆在线及来源。 |
| `GET /api/state?vehicleId=CAR_002` | 当前车完整 JSON。 |
| `GET /api/events?vehicleId=CAR_002` | SSE 首包及后续变化均发完整状态。事件 `id` 为序号，`data` 为单行 JSON。无变化时约 10 秒发心跳。浏览器断流后切换轮询，重连时仍需返回最新全量状态。 |
| `POST /api/command` | 同源本机模拟指令，JSON 正文最多 512 字节，必须恰有 `vehicleId`、`field`、`value`。例如 `{"vehicleId":"CAR_002","field":"headlight","value":true}`。成功返回更新后的完整状态。 |

全流程控制器 [flowF.js](../web/wash-c/src/flowF.js) 通过 `flow`、`flow_pause`、`flow_exit` 在同一驾驶桥接里调度演示。换车等待新车的状态和引擎帧号递增。WASD、F、作业进度和离位均走引擎本地通道。驾驶时车速看 `car-drive-d`，倒车可为负。HTTP 的 `speed` 是非负状态值，不能代表手驾轨迹。仿真工单完成也不能当成设备执行成功。

## 接华为云或其他数据源

1. **在服务端映射设备。** 可新增独立接收进程或在受控后端消费订阅消息。按已登记的设备标识映射三辆车，先校验来源、去重、过滤乱序和过期数据，再提取一层属性。真实连接凭证只在部署侧配置，前端和交接包不保存凭证。
2. **复用字段校验。** [telemetry_adapter.py](../server/telemetry_adapter.py) 的 `normalize_telemetry(fleet, payload)` 可校验扁平属性并返回车辆 ID 和增量。车速可用 `speed`、`CarSpeed` 或 `carSpd`，范围 0–120 km/h，取整。电量 0–100%，温度 −40 至 120 ℃。`doorSt` 的 0、1、2、3 对应全关、左开、右开、两侧开。未知属性或别名冲突会被拒绝。示例增量为 `{"vehicleId":"CAR_002","CarSpeed":18,"doorSt":0,"battery":72}`。
3. **在发布前设置真实来源。** 适配器把 `source`、`deviceId`、`seq`、`ts` 和 `timestamp` 视为元数据，不负责身份判断或排序。直接调用旧 `ingest_telemetry` 会沿用原车的来源并立即广播。应将增量与已有状态合并，在同一临界区设置 `source`（例如 `telemetry`）、`online` 和严格递增的安全整数 `seq`，再推送。离线状态也要更新序号。引擎拒收同车同源的相同或更小序号。
4. **保持外部来源只读。** 给独立的遥测入口提供与静态文件同源的状态和事件路由。适配器应报告实际模式，断线保持外部来源并设 `online=false`，服务端也应禁止写车。保留原驾驶互锁。外部数据没有对应的可写演示权限。现有 `Fleet` 和 `ApplyState` 没有接入 GPS 位姿，地理坐标、朝向和作业反馈需要另定协议及坐标变换。

下面是给网页的完整只读快照示例，所有数字为虚构测试值。

```json
{
  "vehicleId": "CAR_002", "speed": 18, "battery": 72, "temperature": 25,
  "headlight": true, "leftDoor": false, "rightDoor": false, "engine": true,
  "view": "orbit", "night": false, "online": true, "source": "telemetry", "seq": 101
}
```

**联调判据**　用同一车按顺序发送完整快照、旧序号、离线标记、恢复后的新快照。确认仪表不回退、断流后不可写、外部来源不能启用模拟驾驶、切到另一车后旧车消息不串入。原手动入口不提供 `/api/ingest`。若查阅旧 RS 服务的同名接口，只取其协议示例。它的静态资源路由、回环例外和来源标记都不适合作为本版的公网接入服务。
