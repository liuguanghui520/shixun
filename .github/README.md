# 光热塔 Flow F · 全流程展示与开发工程

**首次使用先还原两个分卷文件。** 本分支 `solar-tower-flow-f-20261230` 提供 WebGPU 成品、团结引擎工程、Vue 前端、本地模拟服务、三车与电站模型、PBR 材质和验收记录。6 件大文件通过 Git LFS 获取，另有 2 件以 28 个分卷保存。请使用 Git 克隆分支，直接下载网页 ZIP 可能只拿到 LFS 指针。

在 Windows 准备 Git、Git LFS 和 64 位 Python 3.11 或更新版本。按[完整获取说明](../GIT-GET.md)克隆到可写的 D 盘物理目录，在项目根目录打开 PowerShell。

```powershell
. .\tools\Use-CarPaths.ps1
git lfs pull
if ($LASTEXITCODE) { throw 'Git LFS pull failed' }
python -I -B -X utf8 .\Handoff\restore.py
if ($LASTEXITCODE) { throw 'Restore failed' }
python -I -B -X utf8 .\Handoff\verify_files.py
if ($LASTEXITCODE) { throw 'Verification failed' }
```

[还原工具](../Handoff/restore.py)用标准库拼回场站母版 `Site.blend` 和预编译资源 `webgpu.data`。**4,133 项通过后**，按[主说明](../README.md)建立 Python 虚拟环境并安装依赖。请保留分卷，不要将这两个还原文件直接加入 Git。

## 体验与修改

| 目标 | 入口 |
| --- | --- |
| 自动展示 | [Start-FlowF-RTX.cmd](../Start-FlowF-RTX.cmd) 先准备六轴镜头，再依次演示无人巡检、皮卡检修、清洗车双道清洗。详见[流程与操作](../modeling/SolarTower/FlowF/README.md)。 |
| 手动试驾 | 关闭演示窗口，再双击 [Start-DriveE-RTX.cmd](../Start-DriveE-RTX.cmd)。保留旧文件名，默认同一 F 版。 |
| 开发 | [源码和构建流程](../Handoff/Development.md) · [模型及 PBR](../Handoff/Models.md) · [模拟接口](../Handoff/Integration.md) |
| 验收 | [独显实测和画面](../modeling/SolarTower/FlowF/Acceptance/README.md) · [启动排错](../Handoff/Start.md) |

快照 `7b8c009b30eb2be8` 的原机实测约 5 分 54 秒，检修进场时曾出现约 2 秒停顿。演示只使用本机模拟，开始和重播都会重置模拟车辆与工单。

