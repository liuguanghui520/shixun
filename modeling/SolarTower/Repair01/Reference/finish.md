# 02 维修皮卡 · 六轴臂与工具材质

[独立材质库](../Materials/Repair_PBR.blend) 可在 Blender 4.3.2 中用“文件 → 追加 → Material”选取 R01_ 开头的材质。14 个材质均已标记为资产，全部贴图随库打包。修改原色时，用材质节点中的 Tint 色块。有发光功能的材质还需调整 Principled BSDF 的发光色和强度。

同光照试片（历史资料）

同样的四块矩形灯照明和 AgX 显示变换，使用 Cycles 在 CPU 上以 16 采样渲染。每块放置直径 90 mm 的球和倒角平板。上排从左到右为珍珠白、石墨、拉丝钢、琥珀、橡胶、缎面合金、铜。下排为近黑、红、蓝绿、镜头、显示面、状态灯和工作灯。用球面对比高光带宽度，在平板上看拉丝方向和颜色。

## 材质和尺度

以下参数根据皮卡与检修镜头的视觉需要设定，未对实物测色。铂白壳和琥珀环按有色涂层处理，金属度为 0。珠光效果由涂层内的细小反射差、稀疏亮斑和橘皮近似。裸钢和铜的拉丝朝向随 UV 旋转，利用法线和粗糙度生成方向性，未模拟完整的各向异性散射。镜头用深色低粗糙度表面表达光学镀膜，未做真实透射。灯面在试片中按常亮显示，工作状态由运行时控制。

| 材质键 | sRGB 色 | 金属因子 | 粗糙因子 | 图组 | 法线强度 | 平均粗糙度 |
|---|---|---:|---:|---|---:|---:|
| ivory | #F1F1EA | 0 | .343 | pearl | .47 | .276 |
| graphite | #384552 | .62 | .473 | anodized | .62 | .395 |
| rubber | #23292F | 0 | .798 | nitrile | .71 | .688 |
| black | #171F27 | .08 | .410 | anodized | .42 | .342 |
| steel | #C6CDD2 | .995 | .320 | brush | .62 | .253 |
| alloy | #DBE0E2 | .968 | .404 | satin | .54 | .334 |
| amber | #FF981B | 0 | .324 | pearl | .39 | .261 |
| teal | #108793 | 0 | .382 | pearl | .36 | .307 |
| lens | #0C3447 | .24 | .098 | — | 0 | .098 |
| screen | #43D2DC | 0 | .196 | — | 0 | .196 |
| light | #9DEEFF | 0 | .150 | — | 0 | .150 |
| red | #D53424 | 0 | .342 | pearl | .40 | .275 |
| green | #56F894 | 0 | .185 | — | 0 | .185 |
| copper | #EFA475 | .987 | .326 | brush | .55 | .258 |

[原始纹理](../Materials/Textures/) 共五组三通道图。每张 1024 × 1024，RGB8，UV 每 0.25 m 重复一次，约 0.244 mm/纹素。沿 U 展开钢件和铜件长边或轮周。贴图基于固定种子的周期晶格、定向磨削纹、软边划痕、微孔及高度差生成。转角、高度突变、压接和轮廓由几何建模承担。

- BaseColor 记录 sRGB 乘色图。先转线性，再乘一次已转线性的材质色。
- Normal 为线性切线法线，OpenGL +Y。glTF 读取单材质法线强度，应用于 XY 后归一化。直接用自定义着色器读 RGB 时，不再用 Unity 法线导入重排。
- ORM 按线性处理。R 为局部遮蔽，G 乘粗糙因子，B 恒为 1，乘金属因子。需要光滑度的材质槽取 1 减最终感知粗糙度。
- screen、light 和 green 的 Blender 发光强度分别为 0.55、2.30、1.60。灯光动画由引擎独立驱动。

## 生成与回归

[参数及逐图摘要](../Materials/palette.json) 对应 [材质脚本](../Source/finish.py) 的 specs()。节点导出结构沿用前代 SolarTower/Source/surfaces.py。组装时在 Blender 内调用 finish.create() 获得按短键索引的字典，重复调用复用现有材质，不生成物体。

从 Car 根目录运行下列命令。前两条生成纹理和独立库，后两条仅读取正式资源并在 .cache/repair01/pbr 校验。重新生成纹理请开启新 Blender 进程读取，避免同名图被旧缓存复用。

```powershell
$base = 'C:/Program Files/Blender Foundation/Blender 4.3'
$python = "$base/4.3/python/bin/python.exe"
$blender = "$base/blender.exe"
$dir = 'modeling/SolarTower/Repair01'
& $python -B "$dir/Source/finish_maps.py"
& $blender -b --factory-startup -t 2 --python-exit-code 9 -P "$dir/Source/finish.py"
& $python -B "$dir/Materials/Checks/tilecheck.py"
& $blender -b --factory-startup -t 2 --python-exit-code 9 -P "$dir/Materials/Checks/proof.py"
```

本机复验包括空文件单项追加改色、14 材质整组复用、15 张打包图逐字节比对和 28 件试片 GLB 导出。每张贴图只嵌入一次，共享一套采样设置。ORM 的 R 及 GB 共用图时导出器可能提示多节点，已反读图像内容、通道、色值及因子。15 张 PNG 重建字节一致，法线长度最大误差 0.00492。30 组横纵接缝差与图内相邻差的均值比为 0.944–1.267。上述试片不代表整车、灯光时间轴或 WebGPU 实机观感。
