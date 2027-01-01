# 获取光热塔 Flow F 完整工程

目标分支为 `solar-tower-flow-f-20261230`，WebGPU 快照为 [7b8c009b30eb2be8](build/wash-c/7b8c009b30eb2be8/manifest.json)。本分支有 6 个 Git LFS 文件，另有两个大文件需从随附分卷手动还原。先完成下列步骤，再按[主说明](README.md)准备启动环境。

## 克隆本分支

使用 Windows、Git、Git LFS 与 64 位 Python 3.11 或更高版本。先安装并启用 Git LFS。选择可写的 D 盘物理目录，预留至少 7 GB；要重新构建还需额外空间。确认 `D:\CSP-FlowF` 尚未使用，打开 Git Bash，完整执行以下命令。

```sh
cd /d
git lfs version
git clone --single-branch --branch solar-tower-flow-f-20261230 --no-checkout https://github.com/liuguanghui520/shixun.git CSP-FlowF
cd CSP-FlowF
git lfs install --local
git checkout solar-tower-flow-f-20261230
```

## 还原并校验

在 `D:\CSP-FlowF` 打开 PowerShell。请先下载 LFS 内容，再运行只依赖 Python 标准库的[还原工具](Handoff/restore.py)。工具按[分卷索引](Handoff/Parts/index.json)核对每个分卷和完整文件的大小及 SHA-256，在原有目录内生成两件原件，总计约 448 MB。

```powershell
. .\tools\Use-CarPaths.ps1
git lfs pull
if ($LASTEXITCODE) { throw 'Git LFS pull failed' }
git lfs fsck
if ($LASTEXITCODE) { throw 'Git LFS verification failed' }
python -I -B -X utf8 .\Handoff\restore.py
if ($LASTEXITCODE) { throw 'Restore failed' }
python -I -B -X utf8 .\Handoff\verify_files.py
if ($LASTEXITCODE) { throw 'Verification failed' }
```

| 还原路径 | 分卷数 | 原件大小 |
| --- | ---: | ---: |
| `build/wash-c/7b8c009b30eb2be8/Build/webgpu.data` | 18 | 286,092,763 B |
| `modeling/SolarTower/Models/Site.blend` | 10 | 161,653,470 B |

相同文件会跳过，目标内容不同会停止并保留现有文件。请保留全部分卷。缺少任何分卷、发现指针文件或摘要不匹配时，先确认 LFS 和分支内容完整。建议在新目录取得一份干净副本再比较，避免覆盖已有修改。

[原始交付清单](SHA256SUMS.txt)的 SHA-256 为 `beea7fc1c7f5698d380a38602c5b23f379f4bb88c00dca47676d0fd75114266e`。脚本报告 4,133 项匹配后，按[启动说明](Handoff/Start.md)安装项目依赖，双击 [Start-FlowF-RTX.cmd](Start-FlowF-RTX.cmd)。原清单保留交接时字节，覆盖还原后的两件原件。清单自身、Git 获取说明、属性、还原工具和分卷另计。

## 后续提交

[原 .gitignore](.gitignore) 保持交接时的内容。还原后看到上述两个文件显示为未跟踪属正常情况。**不要对它们执行 `git add`，也不要使用 `git add -A` 或 `git add .`。** 仅暂存明确修改的源文件，提交前用 `git diff --cached --stat` 检查。直接提交还原后的原件可能使后续推送失败。若需更新两件原件，应同步重新制作分卷、索引、还原工具和校验清单。

