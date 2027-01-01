# Station03 户外开关间隔

单间隔美术资产，单位米，局部 X 朝东、Y 朝北、Z 朝上，正面朝南。以同一地面原点并排实例化，管母封帽和北端悬垂串留在本单元内。外部接线、围栏、主变和场坪由场景单独安排。

在 Blender 4.3.2 中调用 `bay03.build(root, mat, lod=0)`，其中 `mat` 是共享材质查询函数，例如 `pbr03.create().__getitem__`。返回的对象按材质分批，均为直接挂在 root 下的 Mesh。圆柱和线缆按周长与路径展开 UV，板件按周长与断面展开，端面分岛。同类件重复平铺纹理，UVMap 不适合直接用作唯一光照图集。

## 核对的资料与取舍

页数按 PDF 阅读器自 1 起计。资料仅供核对比例、部件轮廓与相互关系。模型中的几何、构图和细节均为项目重新绘制。

| 资料 | 取舍及尺寸差异 |
| --- | --- |
| [WAPCOS 与 CEA，Kataiya 间隔扩建平面和 A–A 剖面，PDF 第 485 页，WAP/E&M/NEP/02](https://www.mea.gov.in/Portal/Tender/1568_1/2_Tender_Document_Substation.pdf#page=485) | 按剖面的主母线侧至出线侧次序，保留支柱、隔离、互感器、断路器、隔离和门架。舍去旁路母线、阻波器与外线，避雷器改在架前。将长场地压缩为约 21 m 的视觉单元，未按图等比布站。 |
| [Steel Exchange India，132 kV 站区俯拍，PDF 第 16 页](https://nsearchives.nseindia.com/corporate/STEELXIND_10022021191931_SEILInvestorPresentation10022021.pdf#page=16) | 比较钢架、设备列、基础和站坪的层次。采用独立条基，保留架间透空。地面材质不烘入本资产。 |
| [Transgrid 钢构整修资料，PDF 第 15–16 页，图 2-3、2-4](https://www.transgrid.com.au/media/eszpjlqa/transgrid-pscr_steelworks-remediation-program.pdf#page=15) | 参考不同角度的格构斜撑、节点连接片、立柱脚及紧固件照片。选用新镀锌钢表面，省略病害锈蚀。门架宽度由单元限界决定，柱中心距 7.12 m，弦杆锥度、节数、脚钉和接闪尖端按画面调整。 |
| [KONČAR，Central break disconnectors，PDF 第 3 页，第 3 节](https://koncar.hr/sites/default/files/dokumenti/2025-05/CB%2BCBe%2BPD_HE-220310_flyer%20ENG.pdf#page=3) | 取 CB-N2 145-I 的 1700 mm 柱距。样本 H 为 1940 mm，模型从支架顶面到接触轴为 1960 mm，高 20 mm。上部螺帽和软接头额外凸起，触指数量、铜片与相间连杆为视觉简化。 |
| [Transpower 收录的高压设备图册，PDF 第 14 页，中心断口主导电回路侧视及俯视图](https://static.transpower.co.nz/public/plain-page/attachments/E_B1_0116_0136_0165_XDC_A.pdf?VersionId=Sn9_3f65tWMKwB.igKaIxVmBijetS6BC#page=14) | 参考端子、双臂与中间夹接关系。只表现闭合静态，未建立分闸传动、接地刀运动或触点内部机构。 |
| [Pars Switch，LTB D1/B 图册，PDF 第 2、9 页，三柱和单柱尺寸图](https://mabsanpower.com/wp-content/uploads/2022/10/LTB-145-MabsanPower.pdf#page=9) | 采用三柱共操动外观，柱距 1750 mm。图册 145 型下端和总高尺寸 C/D 为 3833/5197 mm。模型从条基顶至下接点和顶部为 3790/5210 mm，分别相差 −43/+13 mm。箱体、表盘和联杆罩为自绘布置。 |
| [Arteche，互感器 CA 系列，PDF 第 9 页](https://www.arteche.com/en/cmis/document/default/e6cb9061-b0cd-4b7d-97db-7d65ea915500?uuid=#page=9) | 采用倒置头部轮廓，CA-145 包络高 H 为 2230 mm，模型基座顶至防雨帽同高。端子轴高 1835 mm，对表中 T 1785 mm 加 50 mm，以配合相邻引线。 |

## 布置与校验

南至北设备中心 Y 依次为 −9.920、−6.510、−2.690、+0.930、+4.570、+7.470、+9.820 m。三相常规横坐标为 −2.14、0、+2.14 m，断路器处收至 ±1.75 m。母版外包 X ±4.180 m，Y −10.427 至 +10.505 m，Z 0 至 12.905 m。中远档南端封帽简化，最小 Y 为 −10.406 m。断路器操动箱门面中心约 (−2.160, 0.241, 1.690)，南北隔离箱门面中心约 (−2.140, −7.331, 1.475) 和 (−2.140, 3.749, 1.475)。

| 档位 | 网格对象 | 三角面 | 闭壳 | 结构 |
| --- | ---: | ---: | ---: | --- |
| 0 | 17 | 274860 | 3108 | 截面角钢、节点螺栓、双分线与夹具、深棕釉瓷伞裙、铜触指、表计及馈线 |
| 1 | 15 | 30860 | 777 | 保留双斜撑、伞裙起伏、均压环和操动箱，合并线束 |
| 2 | 8 | 3478 | 219 | 稀疏格构、简化瓷柱及悬串，保留三相引线的弧垂与设备高差 |

使用 Blender 4.3.2 双线程后台检查三档。网格校验无需修复，逐边流形和绕向、各壳有向体积、单壳自交、重复三角、三角及 UV 面积、切线长度均通过。对各闭壳以三角形 BVH 检查接合并追踪至接地壳体。分件采用嵌接，未布尔并体。预览使用共享 PBR 和 CPU 小图，最终实包与整站观感另验。

所有引线按画面作带侧偏的抛物线，门架悬串方向、分线数、伞裙数及设备间距仅供识别。没有进行电气绝缘、受力、基础、风荷载或检修空间计算，不可据此施工或操作。
