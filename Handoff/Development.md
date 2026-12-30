# 接手开发与复建

以下命令在 Windows PowerShell 使用。每次从交接根目录开始，先按[启动说明](Start.md)准备 `.venv`。资源受限时只开一个编辑器或一个独立展示窗口。各命令分开执行，失败先读报错再继续。验收、更新和选版都不挂到日常启动入口。

## 改动定位

| 子系统 | 文件 |
| --- | --- |
| 选车、键盘、工单与安全汇入 | [driveD.js](../web/wash-c/src/driveD.js)、[DriveStrip.vue](../web/wash-c/src/DriveStrip.vue)、[DriveMap.vue](../web/wash-c/src/DriveMap.vue) |
| 渲染器、场景和画质 | [renderers.js](../web/wash-c/src/renderers.js)、[useScene.js](../web/wash-c/src/useScene.js)、[quality.js](../web/wash-c/src/quality.js) |
| 调度、路径、碰撞与工作位 | [DriveDFleet.cs](../engine/CarTwinWashC/Assets/CarRuntime/DriveDFleet.cs)、[DriveENavigation.cs](../engine/CarTwinWashC/Assets/CarRuntime/DriveENavigation.cs)、[DriveETasks.cs](../engine/CarTwinWashC/Assets/CarRuntime/DriveETasks.cs) |
| 清洗、六轴、车辆表现 | [WashCControl.cs](../engine/CarTwinWashC/Assets/CarRuntime/WashCControl.cs)、[DriveERetainer.cs](../engine/CarTwinWashC/Assets/CarRuntime/DriveERetainer.cs)、[DriveEVisual.cs](../engine/CarTwinWashC/Assets/CarRuntime/DriveEVisual.cs) |
| 导出及封装 | [CarBuild.cs](../engine/CarTwinWashC/Assets/Editor/CarBuild.cs)、[delivery.py](../tools/wash_c/delivery.py)、[release.py](../tools/wash_c/release.py) |

## 只改网页

使用 Node.js 24 和 npm。在 `web` 安装锁定依赖，`web/wash-c` 沿用上层的 node_modules。执行下面的网页构建工具可复用已选版本的 WebGPU 引擎。无需先装团结。脚本将 Vite 输出写入本项目的临时目录，校验后存入新的 `build/wash-c/<版本号>`，原版仍可回退。网页字节没变时可得到相同编号。

```powershell
. .\tools\Use-CarPaths.ps1
npm.cmd ci --prefix .\web --cache "$env:npm_config_cache" --no-audit --no-fund
.\.venv\Scripts\python.exe -I -B -X utf8 .\tools\wash_c\build_ui.py
```

记下输出的十六位版本号。按文末“检查与切换”选版。单独的 Vite 开发服务器没有整套 API 和引擎资源。网页请求与镜像资源路径保持同源。改了 C#、Shader、JSLib、场景或预制件请走完整构建。

## 修改引擎

使用 [ProjectVersion.txt](../engine/CarTwinWashC/ProjectSettings/ProjectVersion.txt) 指定的团结 2022.3.62t20、WebGL 支持模块及 URP 14.2.0-t1。准备本机许可。不要让其他 Unity 版本升级工程。启动场景为 [Start.unity](../engine/CarTwinWashC/Assets/Start.unity)。可执行文件路径由 `CAR_TUANJIE_EDITOR` 指定。下例按实际安装位置调整，首次打开前将包缓存定位到构建预检所需的目录。

```powershell
. .\tools\Use-CarPaths.ps1
$env:CAR_TUANJIE_EDITOR = 'D:\TuanJie\2022.3.62t20\Editor\Tuanjie.exe'
$env:UPM_CACHE_ROOT = "$env:CAR_PROJECT_ROOT\.cache\washC\delivery\upm"
$env:UPM_NPM_CACHE_PATH = "$env:UPM_CACHE_ROOT\npm"
$env:UPM_CACHE_PATH = "$env:UPM_CACHE_ROOT\packages"
& $env:CAR_TUANJIE_EDITOR -projectPath "$env:CAR_PROJECT_ROOT\engine\CarTwinWashC" -buildTarget WebGL -logFile "$env:CAR_LOG_DIR\editor.log"
```

等待包解析并检查场景。首次需要从配置的包源解析 Burst、Mathematics 和 Searcher，详见[锁文件](../engine/CarTwinWashC/Packages/packages-lock.json)。关闭编辑器后再构建。若预检提示缺少包缓存，先检查上面三个路径和编辑器日志。编译工具还需 WebGL 模块内 Emscripten 的 `sysroot_install.stamp`。开发机的缓存、许可、编译器与本机绝对路径快捷方式都没有打入交接包。

在同一 PowerShell 会话执行，确保之前已装网页依赖。若开新会话，请重新加载路径脚本和编辑器位置。

```powershell
.\tools\wash_c\Build-WashC.ps1 -Action Check
.\tools\wash_c\Build-WashC.ps1 -Action Build
.\tools\wash_c\Build-WashC.ps1 -Action Verify
.\tools\wash_c\Build-WashC.ps1 -Action Stage
```

`Check` 不会自动构建。`Build` 在后台顺序构建引擎和网页，完整日志位于 `.cache\washC\delivery\logs`。`Verify` 核暂存产物，`Stage` 生成带编号的不可变快照。不要手动混拷不同版本的 JS、data 和 wasm。生产工具保留了 Wash C 的界面、材质与接口检查，若后续重命名相关入口，需一起更新对应规则。

## 检查与切换

```powershell
. .\tools\Use-CarPaths.ps1
$id = Read-Host '输入 Stage 或 build_ui 输出的 16 位版本号'
.\tools\wash_c\Build-WashC.ps1 -Action Inspect -Version $id
.\tools\wash_c\Build-WashC.ps1 -Action Select -Version $id
```

选择动作只改当前副本的 `build/wash-c/active.txt`。手动关闭旧展示窗口，再双击 [手动驾驶入口](../Start-DriveE-RTX.cmd)。[全流程预热入口](../Start-FlowF-RTX.cmd)始终指向已验收 F 快照。回退时用 `7b8c009b30eb2be8` 重复 Inspect、Select。手动入口同样可在页面内选择“全流程展示”。

## 可选回归

以下命令不随启动器执行。F 版前端保留 D 版的历史测试，需配套加载 E 驾驶回执和车队轨迹夹具。此处使用 Node.js 24。Python 离线夹具只使用模拟输入。

```powershell
. .\tools\Use-CarPaths.ps1
.\.venv\Scripts\python.exe -I -B -X utf8 .\tools\wash_c\test_offline.py
$env:CAR_MERGE_TRAJECTORY = (Resolve-Path .\Handoff\QA\Merge.csv).Path
$hook = ([uri](Resolve-Path .\Handoff\QA\merge.mjs).Path).AbsoluteUri
Push-Location .\web\wash-c
try {
    node --test --test-isolation=none --test-concurrency=1 --test-reporter=tap '--test-name-pattern=^(?:Drive [DE] |Merged preview |Wide prep pure mode|Bed prep in pure mode|Flow F )' --import $hook tests/scene.test.js
} finally { Pop-Location }
```

完整网页回归分组命令见 [F 网页验收](../modeling/SolarTower/FlowF/Web/README.md)。改动后建议在独显窗口按[操作路线](../README.md)走完三车接力、作业中止、切车、路肩汇入、巡线和退出。检查断流、失焦、不同 DPI、首次切镜和内存峰值。
