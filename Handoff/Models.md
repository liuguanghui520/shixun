# 电站和三车模型交接

**Flow F · 7b8c009b30eb2be8**　以 [CarTwinWashC 工程](../engine/CarTwinWashC/Assets/)里的资源、材质和运行脚本为交互版本依据。直接开发网页、车辆协议和相机，或使用随包的 WebGPU 版本，无需运行 Blender 和烘焙脚本。

## 从哪里改

| 目标 | 可编辑源件 | 上车或入场时的关键文件 |
| --- | --- | --- |
| 001 镜面清洗车 | [整车](../modeling/PVInspection/Cleaner10/model/Cleaner10.blend)、[导轨及刷头装配](../modeling/SolarTower/WashC/Mechanism/Models/Inspection.blend)、[导轨生成器](../modeling/SolarTower/WashC/Mechanism/Source/build.py) | [原车动作和刷臂输入](../engine/CarTwinWashC/Assets/Resources/PV/)、[导轨](../engine/CarTwinWashC/Assets/CarRuntime/WashCMechanism.cs)、[作业时序](../engine/CarTwinWashC/Assets/CarRuntime/WashCControl.cs)、[水雾和湿痕](../engine/CarTwinWashC/Assets/CarRuntime/WashCEffects.cs) |
| 002 双排皮卡 | [原车](../modeling/PVInspection/Pickup02/model/Pickup02.blend)、[检修总装](../modeling/SolarTower/Repair01/Models/PickupRepair.blend)、[24 秒基础动画](../modeling/SolarTower/Repair01/Export/PickupRepair.glb) | [机械臂](../engine/CarTwinWashC/Assets/CarRuntime/ServiceRig.cs)、[E 版同轴套筒与防脱螺栓](../engine/CarTwinWashC/Assets/CarRuntime/DriveERetainer.cs)、[检修时钟](../engine/CarTwinWashC/Assets/CarRuntime/RepairDirector.cs) |
| 003 无人巡检车 | [整车](../modeling/PVInspection/Observer07/model/Observer07.blend)、[云台和车身源](../modeling/PVInspection/Observer07/src/observer.py) | [云台与灯光表现](../engine/CarTwinWashC/Assets/CarRuntime/DriveEVisual.cs)、[工单](../engine/CarTwinWashC/Assets/CarRuntime/DriveETasks.cs) |
| 塔、镜、热岛、运维和升压站 | [总体布局](../modeling/SolarTower/Models/Site.blend)、[三个母版](../modeling/SolarTower/Models/)、[主变、间隔、办公楼、车库、仓库与 yard](../modeling/PVInspection/Station03/Models/) | [设备和地形数据](../engine/CarTwinWashC/Assets/Resources/Works/)、[场站装配](../engine/CarTwinWashC/Assets/CarRuntime/SolarPark.cs)、[双镜位置](../engine/CarTwinWashC/Assets/CarRuntime/DriveDSite.cs) |
| 地形、散布和厂区补件 | [地表贴图](../modeling/SolarTower/Solstice/Land/)、[地物材质](../modeling/SolarTower/Solstice/Scatter/)、[地貌母图](../modeling/SolarTower/Cinema/Landscape/)、[厂区数据](../modeling/SolarTower/Cinema/Plant/) | Land34Height、Scatter34、Fixture34 等二进制与 [地形脚本](../engine/CarTwinWashC/Assets/CarRuntime/SolsticeTerrain.cs)、[散布脚本](../engine/CarTwinWashC/Assets/CarRuntime/SolsticeScatter.cs) 共同生效 |

### 三处容易混淆的差异

1. 场站母版保留布局时的基础镜位。最新版本在加载镜表后用 DriveDSite.Position 改三条记录。团结坐标按东、上、北，以米计。索引 0 在 (16, 0, −340.65) 做西镜清洗，2266 在 (28, 0, −340.65) 做东镜检修，2265 在 (61, 0, −155.6) 作普通镜。更改位置时同步复核驾驶路界、对位、工单触发、遮挡和镜面联锁。
2. 清洗车基础 GLB 只带原装装备。自动升降、转位、随动拖链、换列和喷淋由运行脚本驱动。Inspection.blend 是局部静态装配，不能用它覆盖整车。检修总装记录基础动作，E 版新增的同轴套筒和防脱件在运行时构造。巡检扫描使用本机仿真状态。
3. [三车建模目录](../modeling/PVInspection/)各有 model、src、materials 和 review。无后缀车型名 GLB 是输入，另有三档 LOD、FBX 和可选 Arachne 涂装包。导入请保留节点命名、父子关系、材质槽、轮心及尺度。Blender 车辆局部轴为右、前、上，GLB 中 Y 向上、−Z 向前。勿在引擎中重复翻轴。

## 材质和复核

- [塔与镜场](../modeling/SolarTower/Materials/)、[检修装置](../modeling/SolarTower/Repair01/Materials/)、[附属设施](../modeling/PVInspection/Station03/Materials/)各有独立 Blender 材质库和纹理。[八套工业表面](../modeling/SolarTower/Solstice/Finish/)含 Blender 与 MaterialX 文件，需连同 Textures 原目录使用。基色按 sRGB，切线法线和 ORM 用线性，常规 ORM 的 RGB 依次为遮蔽、粗糙度和金属度。
- [导轨图集](../modeling/SolarTower/WashC/Mechanism/PBR/)另有 Surface 运行贴图，依次为金属度、遮蔽、粗糙度、光滑度。三个输入 PNG 与工程 GuideColor、GuideNormal、GuideSurface 的 bytes 逐件 SHA-256 一致。[七份 E 材质源码](../modeling/SolarTower/DriveE/Visual/PBR/)也已与工程 [Shaders](../engine/CarTwinWashC/Assets/Shaders/) 逐件核对，修改时以工程为准。
- 三车源 GLB 的 SHA-256 已分别对照 [PVInput](../engine/CarTwinWashC/Assets/PVInput/) 下对应的 geometry.json。每辆车的 model 目录及车型名 GLB 应与 [PVMaterials.cs](../engine/CarTwinWashC/Assets/Editor/PVMaterials.cs) 保持原相对位置。编辑网格还要更新 Vehicle.bytes、geometry.json 和相应的运行资源。

## 重新生成时的路径

母版来自 Blender 4.3.2。先复制到独立 D 盘工作目录。原 Blender、FBX 可能记录制作机的工程路径，缺图时请从随包的模型同级材料目录或 Textures 重新定位，再存为相对路径。[三车生成入口](../modeling/PVInspection/production/build.py) 由 Blender 后台运行，双连字符后传车型目录名。生产脚本会覆盖同名交付物，修改现有母版前务必先另存。部分离线工具还使用 NumPy、SciPy、Pillow、OpenCV 或 Visual Studio C++ 编译工具和 [AO 源文件](../modeling/PVInspection/Station03/Source/ambient03.cpp)。

本包只带当前运行工程。模型生成脚本保留原始制作路径，作为再编辑依据。下列脚本需要在副本中先调整输入和输出。不要直接全局替换路径、批量重烘并覆盖现有资源。

| 源码 | 续接方法 |
| --- | --- |
| [pv_geometry.py](../tools/pv_geometry.py) | 顶层及 convert 函数内均指向 CarTwinPV。输出至隔离目录，检查三车几何清单和清洗动作，再替换 CarTwinWashC 的对应资源。 |
| [场站源](../modeling/SolarTower/Source/)、[附属设施源](../modeling/PVInspection/Station03/Source/)、[检修源](../modeling/SolarTower/Repair01/Source/) | 分别保留 CarTwinSalt、CarTwinWorks 和 CarTwinRepair 时代的生产路径。按部件导出，特别注意接触位置的坐标变换。 |
| [清洗机构源](../modeling/SolarTower/WashC/Mechanism/Source/) | build.py 默认直接写入 CarTwinWashC，取材模板仍指向 CarTwinCinema。先确认材料名及 GUID。生成候选网格可使用 --candidate。prepare_view 和 [几何读取](../modeling/SolarTower/Cinema/Wash/Check/geo.py) 也引用原工程，且依赖原镜位，不能拿来直接证明新工位净空。 |
| tools 下的 solstice、helios、cinema 资产工具 | 涉及分代的地表、厂区、光照和贴图输入。部分脚本依赖前代 CarTwinSolstice、CarTwinHelios 或 CarTwinCinema 特有的中间结果，未随包提供历史工程，需按目标数据格式和基准资源逐项迁移。这些不属于日常编译步骤。 |

[车辆尺寸](../modeling/PVInspection/references/dimensions.csv)和[原始参考来源](../modeling/PVInspection/references/sources.csv)用于查证比例。资料中的厂商图片、外部 PDF 以及旧审片、缓存、部分草稿链接未随包分发。模型属于演示资产，不应用作实物安装或运动安全依据。


## 许可与来源

- [CarChinese.ttf](../engine/CarTwinWashC/Assets/Resources/CarChinese.ttf) 为 Noto Sans SC 的中文显示子集。Copyright 2014–2021 Adobe，Reserved Font Name “Source”。附 [SIL Open Font License 1.1 全文](../engine/CarTwinWashC/Assets/Resources/Noto-OFL.txt)。[子集工具](../tools/subset_led.py) 需 fontTools 和本地 NotoSansSC-VF.ttf，输入字符表随工程版本变化，日常开发无需重做。
- [网页依赖许可](Licenses/npm/)与 [npm 锁定文件](../web/package-lock.json)一并保留。团结编辑器、工具链和第三方依赖按各自条款使用。本项目未将厂商参考图和外部 PDF 打包。
- 光影旧工具 [helios_shadow.py](../tools/helios_shadow.py) 和同名 [C++ 栅格化实现](../tools/helios_shadow.cpp) 需要放在同一目录。它们沿用旧中间目录 CarTwinHelios，需按上表在独立副本中迁移。
