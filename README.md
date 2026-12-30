# 塔式熔盐光热电站 · Flow F 全流程展示

**2026-12-30 · Windows · WebGPU · `7b8c009b30eb2be8`**

这份项目同时提供运行成品和可编辑工程。先用预编译版在本机体验，再按任务选择开发入口。无需安装旧版电站，也无需连接云端或真实车辆。`WashC`、`DriveD` 等是沿用的工程目录、类名和接口名，版本以 [发布清单](build/wash-c/7b8c009b30eb2be8/manifest.json) 为准。

## 首次启动

本分支附带预编译 WebGPU 版本、交互工程和可编辑模型。**先安装并启用 Git LFS**，再将本分支克隆到 D 盘较短的物理路径，例如 `D:\CSP-FlowF`。在包含本 README 的根目录打开 PowerShell。运行 `git lfs pull` 取回大文件后再校验或启动。仅下载源代码 ZIP 可能得到指针文件。需 64 位 Python 3.11+、WebGPU 可用的 Edge 和可用的 Python 包源。以下命令只做本项目的首次准备。

```powershell
. .\tools\Use-CarPaths.ps1
git lfs pull
python -I -B -X utf8 .\Handoff\verify_files.py
python -I -B -X utf8 -m venv .venv
.\.venv\Scripts\python.exe -I -B -X utf8 -m pip --isolated --cache-dir "$env:PIP_CACHE_DIR" install -r .\server\requirements.txt
```

双击 [Start-FlowF-RTX.cmd](Start-FlowF-RTX.cmd)。独立 Edge 会先预热检修镜头，再让无人巡检车驶向第二环，先查东镜故障，再查西镜脏污。皮卡完成六轴检修后，清洗车执行双道清洗。两项工单均完成后，画面停在双镜全景。准备时可选“转为手动操作”，失焦后可点“继续”，Esc 请求退出。演示开始和重播都会重置本次模拟的车位、里程、工单和清洁记录。

[上次独显实测](modeling/SolarTower/FlowF/Acceptance/)从导航到完成约 5 分 54 秒，检修进场有一次约 2 秒的主画布停顿。实际等待和流畅度取决于设备。更多操作见[流程说明](modeling/SolarTower/FlowF/README.md)和[启动排错](Handoff/Start.md)。

## 手动试驾

关掉演示窗口后，双击 [Start-DriveE-RTX.cmd](Start-DriveE-RTX.cmd) 可直接试驾。沿用旧入口名，交接目录默认启动同一 F 版。只带 F 版的引擎和网页。

三车停在 CSP 01 南门。顶栏切换车辆，按 W 出发，沿南向主路过第一环，到第二环双镜路口。A/D 转向，S 先制动再倒车，空格刹车。减速到 5 km/h 以内并按提示对位。

| 车辆 | 到达双镜路口后 |
| --- | --- |
| 07 无人巡检车 · CAR_003 | 点“仿真扫描”，静止 3 秒生成本地工单。可跳过扫描 |
| 10 清洗车 · CAR_001 | 按 F 自动对位西镜，观察左列上洗、换位、右列下洗和收臂 |
| 02 双排皮卡 · CAR_002 | 按 F 启动东镜六轴检修。锁芯绿灯亮后继续等套筒回紧和收臂 |

作业可暂停。X 请求退出，收妥后交还驾驶。依次用“安全离位”和“返回巡线”让车离场，出现让行提示时等来车通过再点。驾驶时可切换九个机位。停车并退出驾驶可回到审模和场站浏览。

## 选择开发路径

| 目标 | 从这里开始 |
| --- | --- |
| 修改演示流程 | [动作调度](engine/CarTwinWashC/Assets/CarRuntime/FlowFSequence.cs) · [路线](engine/CarTwinWashC/Assets/CarRuntime/FlowFRoute.cs) · [相机](engine/CarTwinWashC/Assets/CarRuntime/FlowFCamera.cs) · [网页状态](web/wash-c/src/flowF.js) |
| 改 Vue、地图、控件，复用现成引擎 | [开发与构建](Handoff/Development.md) · [App.vue](web/wash-c/src/App.vue) |
| 修改动作、机位、模拟与材质 | [团结工程](engine/CarTwinWashC/) · [驾驶桥接](engine/CarTwinWashC/Assets/CarRuntime/DriveDBridge.cs) |
| 编辑车辆、塔体、场站、PBR | [资产目录与来源](Handoff/Models.md) |
| 接华为云、其他 IoT 平台或设备网关 | [数据、模拟和接入边界](Handoff/Integration.md) · [遥测适配器](server/telemetry_adapter.py) |
| 查交接前验证覆盖和遗留风险 | [版本与验收范围](Handoff/Status.md) · [文件校验表](SHA256SUMS.txt) |

项目默认严格本机仿真，**没有接入实际云平台或设备**。包内未提供账号、密钥和生产端点。无需把浏览器端操作直接转发给真车。

预编译资源位于 [build/wash-c/7b8c009b30eb2be8](build/wash-c/7b8c009b30eb2be8/)。[第三方许可和素材说明](Handoff/Models.md#许可与来源)随工程提供。
