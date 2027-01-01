# 全流程展示 · 网页

沿用 [E 版回归适配器](../../DriveE/Acceptance/Tests/merge.mjs)，以下为源码阶段记录。后续统一构建后已进行[独显验收](../Acceptance/README.md)。

## 入口与操作

普通电站及驾驶工具栏的「全流程展示」位于「电影摄影」旁，窄屏移至第二行。标题说明重置本地三车和两项工单，从基地出发。仅限在线模拟、同源严格适配器、动力开启、车门关闭和设备收妥。正在执行其他工位任务等情况下按钮不可用。驾驶收到旧格式直接隐藏，普通站点在首次进入驾驶后检测出旧格式则提示、发 off 并隐藏。

按下后先遮盖现场，在同一块画布上全屏展示。巡检车先到东镜标故障，再到西镜标脏污。维修车和清洗车依次从基地接替。东镜和西镜的悬标跟随引擎投影，未标记、不可见、投影无效、刀头及刷洗近景时隐藏。右上保留工单，底部为当前步骤和进度。暂停、继续、退出（Esc）、重播或错误重试均由引擎回执确认。退出后保留原有驾驶或退至电站普通随车视图，保持最后接管的车辆。

## 同步规则

- [App.vue](../../../../web/wash-c/src/App.vue) 的 `#station-flow` 启动，`#flow-show` 对应全屏界面。展示期间禁止切车、手动键盘与触控、配置变更和车辆写入。仅原有 `driveKeys` 监听失焦，清键后申请暂停，交车期间延后至收到新车回执。重新聚焦后需手动继续。
- [flowF.js](../../../../web/wash-c/src/flowF.js) 从 [driveD.js](../../../../web/wash-c/src/driveD.js) 已核身且帧号合格的事件取值。三个操作为 `flow`、`flow_pause`、`flow_exit`，暂停另带 `active` 布尔值。切车根据 `flowNext` 经过原 `selected`、GET/SSE、`ApplyState`、严格模拟确认、`select`，未确认目标车或目标仍在等待时一直遮盖。淡入和淡出只影响画面，步骤、工单与结论没有网页计时替代。
- 首次开始、重播和切车都须收到目标车 `flowNext` 为空的首份有效回执，再收到同一车辆帧号严格递增的回执，才允许在 140 毫秒画面合成缓冲后淡出遮罩。旧帧、同帧重复、其他车辆的事件或单独等待均不能放行。错误界面和安全退出无需等待镜头。失焦时记住暂停意图，揭幕后申请暂停。
- 交车前取消由旧车退出。已发起新车 GET 后取消等新车身份确认再发给新车。交接超过 16.5 秒时向实际应用的车辆发 off，沿用 E 版待确认退出。此保护只针对切换，应答正常的演示和暂停没有网页倒计时。设备退回中不允许重新派车，待 `flow=false` 或驱动关闭回执后解除。断流或外源触发原驾驶保护。
- [FlowFOverlay.vue](../../../../web/wash-c/src/FlowFOverlay.vue) 读取左上原点的 `flowEast`、`flowWest`，z 为 1 且 x、y 在 0 至 1 之间才绘制。未确认的工单不会显示为成功。[useScene.js](../../../../web/wash-c/src/useScene.js) 和 [quality.js](../../../../web/wash-c/src/quality.js) 在自动倍率下自首屏沿用驾驶预算，手动倍率和纯净展示保留原策略。

## 离线复核

现有 Node 24.21.0、Vue 内存宿主及合成引擎事件。六个旧独立文件共 47/47。旧场景按 E 版 `merge.mjs` 和 `Merge.csv` 适配后与新增 [12 项](../../../../web/wash-c/tests/flowF.fixture.js) 分五组共 321/321。跨两次修订合计 368 个不同名称，见 [Results.txt](Results.txt)。只修改 [scene.test.js](../../../../web/wash-c/tests/scene.test.js) 末尾注册，不改原断言。旧 D 夹具不适用 E 的异步退出语义，未使用 E 适配器时三个旧驾驶预期仍失败。使用 E 适配器时改的是测试夹具，生产代码原样加载。

首次尝试将多文件合进一个进程及过大的单组触及 Node 自设堆上限，已缩小分组并串行执行。初测曾发现新失焦监听与驾驶心跳冲突，已改为单一失焦入口。画布抓取旧夹具只允许查询 `.stage`，最终由真实展示与开场状态显式传入固定倍率策略。早期遗漏轨迹环境变量的命令未启动测试，补齐后复测。临时日志在项目 `.cache/flowF/web`，正式记录取 1–5、9、16–19、21。六份独立用例在失焦修订前运行，涉及失焦的 Vue 场景均在修订后重跑。

15:02 补强切车后的帧号确认，仅改动 `flowF.js` 和 `flowF.fixture.js`。重新执行 E、F 首字母组 64/64（日志 21）和合并回归 77/77（日志 22，包含同一组 12 项 F）。复现后者可将下方五组的名称筛选改为 `^(?:Drive [DE] |Merged preview |Wide prep pure mode|Bed prep in pure mode|Flow F )`。重复结果不累加。实测覆盖首次与重试、延迟 210 毫秒、失焦、过期帧、同帧重复、异车事件、确认前退出以及没有新帧时的超时保护。

从项目根执行下列命令，确保同一时间只运行一个进程。先按[开发说明](../../../../Handoff/Development.md)准备网页依赖。

```powershell
. .\tools\Use-CarPaths.ps1
$env:NODE_DISABLE_COMPILE_CACHE = '1'
$env:UV_THREADPOOL_SIZE = '1'
$env:CAR_MERGE_TRAJECTORY = Join-Path $env:CAR_PROJECT_ROOT 'modeling\SolarTower\DriveE\Acceptance\Tests\Merge.csv'
$adapter = ([uri](Resolve-Path .\modeling\SolarTower\DriveE\Acceptance\Tests\merge.mjs).Path).AbsoluteUri
Set-Location -LiteralPath web\wash-c
foreach ($file in Get-ChildItem tests -Filter '*.test.js' | Where-Object Name -ne 'scene.test.js') {
  node --max-old-space-size=206 --v8-pool-size=1 --test --test-isolation=none --test-concurrency=1 $file.FullName
  if ($LASTEXITCODE) { throw $file.Name }
}
foreach ($pattern in '^[A-Ca-c]','^[Dd]','^[EFef]','^[G-Qg-q]','^[R-Zr-z]') {
  node --max-old-space-size=162 --v8-pool-size=1 --max-semi-space-size=2 --optimize-for-size --lite-mode --test --test-isolation=none --test-concurrency=1 --test-name-pattern=$pattern --import $adapter tests/scene.test.js
  if ($LASTEXITCODE) { throw $pattern }
}
```

未启动浏览器、引擎或服务，实际 WebGPU 三车交接、标记位置、窄屏触控、帧率和视觉流畅度仍需联测。页面标记来自仿真指定工单，没有接入故障识别。
