# 运维建筑外观 · Station03

本项目为电站数字孪生的外观资产。建筑规模、门洞、设备、管线走向和标识留位均为本项目的视觉设计值，不作工程施工或车辆通行依据。

## 形态与构造依据

|原始资料|取舍与差异|
|---|---|
|[RES，Leaford Solar，图 13，05004-RES-SUB-DR-PT-001，第 1–2 页](https://www.leaford-solarfarm.co.uk/media/acmjlpip/fig-13.pdf#page=1)|参考控制建筑、备件储存和车辆接近面分置的布局。项目拆分为独立运维中心、车辆基地和设备库，平面服从场景给定尺寸。|
|[Terra Solar，Ballysallagh，BYSGH-DR-039，第 1 页，平立剖图](https://planningapplicationie.s3.eu-west-1.amazonaws.com/projects/1129/documents/BYSGH-DR-039_IPP%20Control%20Building.pdf#page=1)|参考山墙、通风百叶、钢门、屋面排风和勒脚的比例。图中西立面宽 10 m、高 6.25 m。本项目设备库宽 13 m，降低屋脊；另外两栋采用平屋顶轮廓。|
|[Ruukki，Stockmann 物流中心实景，第 1 页](https://www.ruukki.com/docs/default-source/system-references-pdfs/global-ruukki/stockmann-logistics-center-in-tuusula-en.pdf#page=1)|借鉴浅色金属墙体、长水平分格和车位入口节奏。缩为三跨，并在一端设置独立值班入口。|
|[Ruukki，SPA 外墙横装节点，第 54 页](https://www.ruukki.com/docs/default-source/b2b-documents/sandwich-panels/spa-external-wall-details_27092023fe84376e5995426fa755508cec8dc75d.pdf#page=54)|参考板缝、檐口盖板、槽口与包角的层叠关系。将保温层、内衬和不可见固定件合并，外侧收口与立缝保留独立轮廓。|
|[Hörmann，Rolling shutters and rolling grilles，第 37 页](https://www.hormann.co.uk/media-centre/preview/279284en/84555_RLT_100924_into_en_GB.pdf?20250429172529=#page=37)|参考 SB 两侧导轨与上方卷收结构，手册列侧向空间 165 mm。模型为自定尺度的工业卷帘，不复刻该产品。|
|[ASSA ABLOY，OH1042P，第 6 页，第 1.2 节](https://www.assaabloyentrance.com/master-blueprint/en/product-assets/commercial-industrial-doors/oh1042p/downloads/product-datasheet/product_datasheet_assa_abloy_oh1042p_en.pdf#page=6)|资料提供净开口宽高定义及标准规格范围。该产品是分节提升门，仅交叉核对开口和板块量级，未把其天轨与卷轴混用。|
|[Greenheck，G-095 产品实物与尺寸表](https://www.greenheck.com/shop/browse-by-product-model/centrifugal-exhaust-fans/g/g-095)|参考屋顶方形基座、铝质旋压风帽与下排风口。原型基座 17 in 见方，本项目独立调整基座高度、罩体直径和检修边。|
|[Daikin，室外机尺寸图 3D119881A，第 1 页](https://my.daikin.eu/content/dam/MDM/TechnicalDrawings/Split/ARXM-R9/%28A%29RXM20-35R9_RXA20-35A9_RXJ20-35M9_dim_3D119881A_EN.pdf#page=1)|参考单风机护圈、侧检修板、连接管与安装脚的相对布置。原图宽 840 mm，本项目按较大的外挂机体设计，机箱宽 1,241 mm，另配外挑支架和防雨盖。|
|项目三车尺寸与姿态（历史资料）|清洗车收拢包络约长 7.062 m、宽 2.692 m、高 3.943 m，作为中央开口的静态对照。运动装置完全展开时不在校验范围内。|

## 调用及定位

在 Blender 4.3.2 中，将本目录同级的 `Source` 加入模块搜索路径后，调用 `service03.build(root, mat, kind, lod=0)`。给定父物体和取材函数，返回按材质分批的网格对象列表。调用方负责切换档位，不在同一位置同时显示多个档位。网格直接挂到给定根下，原点为主体平面中心的地坪，单位米，X 东、Y 北、Z 上。局部坐标中，南立面朝 −Y。UVMap 按米展开，供外部材质平铺。

|kind|主体宽 × 深 (m)|高精版含附属的 X 区间 (m)|Y 区间 (m)|最高点 (m)|
|---|---:|---:|---:|---:|
|office 运维中心|19 × 12|−9.987 至 9.987|−8.272 至 6.969|6.151|
|garage 车辆基地|24 × 10|−12.272 至 12.272|−6.222 至 5.692|5.381|
|store 设备库|13 × 14|−7.335 至 7.335|−7.772 至 7.692|4.896|

各档均以地面 Z = 0 为下界。附属构件最大外扩为运维中心南侧台阶的 2.272 m。高度计入风帽、屋脊的紧固件。设备库檐口附近约 3.99 m，双坡屋面使顶点比约定的 4.5 m 高约 0.40 m。运维中心与车辆基地采用低女儿墙和屋顶机组，顶点各比名义高度高约 0.15 m 和 0.38 m。

### 南立面字牌

由总装生成文字。本模块仅提供实体底板与 `LETTERS[kind]` 的中心、净宽和净高，三档相同。文字从下表安装面向南凸出。每档每块净区以 13 × 7 条南向北射线复核，首个击中点均在指定平面。

|kind|中心 XYZ (m)|净区宽 × 高 (m)|
|---|---|---:|
|office|(−2.10, −6.22, 4.58)|4.94 × 0.72|
|garage|(−9.00, −5.22, 3.85)|4.64 × 0.68|
|store|(−3.45, −7.22, 3.17)|3.80 × 0.58|

### 中间车位

车库三跨中心 X 依次为 −3.20、2.65、8.50 m。左右卷帘落下，中跨保持打开，门状态为静态。中央通行盒取 X = 0.32 至 4.98、Y = −7 至 4.43、Z = 0.025 至 4.399 m。检测三档中每个三角面的轴对齐包围盒，均未伸入该盒。自南墙 Y = −5 向内保留 9.43 m，可用宽 4.66 m、高 4.374 m。收拢清洗车在中线正放时，每侧约余 0.984 m，上方约余 0.431 m。车库内地坪顶标高 0.024 m，放置车辆时应计入此高差。未模拟转弯、悬架、开关门、刷臂运动和实际通行。

## 模型检查

Blender 4.3.2 后台双线程生成九套独立场景，统计只含本模块返回的对象。每格为三角面数 / 网格数。

|kind|0 近景母版|1 中景|2 远景|
|---|---:|---:|---:|
|office|124,152 / 16|10,452 / 15|1,488 / 9|
|garage|137,756 / 17|12,196 / 17|1,716 / 11|
|store|104,636 / 16|8,528 / 16|1,132 / 9|

- 九套均通过 Mesh.validate、闭壳边、绕向、有向体积、重复三角、三角面积、活动 UV 面积、切线和角点法线检查。按独立零件检查表面相交与落地连接，独立防撞柱由底座接地，未发现悬浮零件。相邻构件保留装配咬合。
- 近景版有分片卷帘、折边滑门及锁杆、压顶、檐沟挂件、设备护网与外露机管。中景简化圆角、紧固件和风机护网，远景主要保留体块、洞口、雨篷、屋脊、标识底板。玻璃为深色不透材质，未制作室内家具和机电功能。
- 本模块不创建场景相机、灯光和独立材质，不写出正式模型包。外观试装使用同目录总装模块的材质和字牌。
