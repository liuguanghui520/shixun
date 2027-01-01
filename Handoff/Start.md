# Flow F 启动与排错

本包自带 WebGPU 成品，交付时选中 `7b8c009b30eb2be8`。试驾只需 Windows、支持 WebGPU 的 Microsoft Edge 和 64 位 Python 3.11 或更高版本。已装 Python 和 Edge 可以直接使用。首次安装 Flask 及依赖需要可用的包源。试驾无需团结编辑器或 Node.js。

## 首次准备

1. 将本分支克隆到可写的 D 盘物理子目录，例如 `D:\CSP-FlowF`。使用较短的目录，保留所有目录层级。请绕开网盘映射、符号链接和目录联接。
2. 在含 `Start-FlowF-RTX.cmd` 的目录打开 PowerShell，逐行执行以下命令。若当前系统的 `python` 命令指向旧版本，先换成正确的 Python 路径。每条命令成功再继续。

```powershell
. .\tools\Use-CarPaths.ps1
git lfs pull
python -I -B -X utf8 .\Handoff\verify_files.py
python -I -B -X utf8 -c "import sys; print(sys.version); sys.exit(sys.version_info < (3, 11))"
python -I -B -X utf8 -m venv .venv
.\.venv\Scripts\python.exe -I -B -X utf8 -m pip --isolated --cache-dir "$env:PIP_CACHE_DIR" install -r .\server\requirements.txt
```

脚本只调整当前 PowerShell 及子进程的路径。交接版已取消进程内的 `PIP_TARGET`，依赖装入本项目的 `.venv`。如果移动了项目目录，请在新位置重新创建虚拟环境。若系统禁止运行 PowerShell 脚本，按团队的脚本执行策略处理。

## 每次启动

默认使用 [Start-FlowF-RTX.cmd](../Start-FlowF-RTX.cmd)。它固定校验并启动 [F 版快照](../build/wash-c/7b8c009b30eb2be8/manifest.json)，在内存生成带有预热逻辑的入口。独立 Edge 先以皮卡准备六轴镜头，随后自动切换至无人车，收到驾驶回执再开始。电影档自动倍率，优先请求高性能适配器。浏览器策略和驱动可能影响选卡。若准备阶段失焦、超时或被取消，可在随车或驾驶界面点击“全流程展示”。

手动驾驶和调试构建使用 [Start-DriveE-RTX.cmd](../Start-DriveE-RTX.cmd)。它按 [active.txt](../build/wash-c/active.txt) 加载整套引擎和网页，默认也是 F 版。修改并选中新的快照后，只有此入口跟随选版。F 预热入口保留原验收快照以供对照。

在顶栏选车，W 前进，S 制动后倒车，A/D 转向，空格制动。到南侧第二环双镜路口，减速至 5 km/h 以内，按页面提示用 F 进入清洗或检修。巡检车可在路口扫描生成模拟工单。

关掉本次独立窗口即可，Edge 进程退出后临时服务会结束。两种入口共用一把窗口锁，切换前先关闭上一个独立窗口。模拟器仅使用 127.0.0.1 的临时端口，浏览器退出后随之关闭。禁止直接双击网页文件。

## 排错

- 提示文件缺失或 SHA-256 不匹配时，先检查 Git LFS 的下载结果和换行符设置。可在全新工作目录中取回完整分支，首次修改和选版之前再运行文件校验。
- 提示 Python 模块缺失时，检查本目录下的 `.venv` 并按上面的命令安装项目依赖。PowerShell 的当前目录需包含本项目的 README。
- 全流程和手动驾驶的私有浏览器配置分别位于 `.cache\flowF\manual` 与 `.cache\driveE\manual`。默认下载目录为 `output\FlowF\Downloads` 与 `output\DriveE\Downloads`。系统分页与浏览器管理策略由 Windows 控制。
- 锁定入口及发布资源可通过 [静态核对脚本](../modeling/SolarTower/FlowF/Acceptance/Manual/check.py) 复核。需完成上述安装并安装 Edge，命令不打开窗口、不监听端口。

```powershell
. .\tools\Use-CarPaths.ps1
.\.venv\Scripts\python.exe -I -B -X utf8 .\modeling\SolarTower\FlowF\Acceptance\Manual\check.py
```
