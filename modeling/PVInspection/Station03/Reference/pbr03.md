# Station03 工业材质

[材质定义](../Source/pbr03.py) · [程序纹理](../Source/maps03.py) · [18 张原图](../Materials/Textures/)

这批材质以灰绿蓝设备漆、暖白外板和深蓝灰框架为主。孔雀青用于识别带，黄、红、绿留给小面积标记。近看能从高光区辨认涂层细纹、金属加工方向和晶花。色板、光泽和微表面尺度均为场景美术设定，未使用实物反射率测量数据。

## 取用

Blender 4.3 内调用 `palette = pbr03.create()`，向建模函数传入 `palette.__getitem__`。字典键名对应材质 `S03_键名`，例如 `palette["enamel"]` 返回 `S03_enamel`。在同一文件中重复调用时会复用已有材质并保留其手工编辑。更新贴图后请在新场景中重新装配或重载图片。

|底图前缀|材质键|表面特征与方向|
|---|---|---|
|coat|enamel、ivory、slate、teal、rubber、black、yellow、red、green|灰绿蓝、暖白、深蓝灰、孔雀青和三种标记色共用微橘皮。橡胶与黑色壳体借用其细颗粒，分别调粗糙度和起伏。|
|zinc|zinc|不规则晶核生成带分枝的锌花，亮晶面与灰哑区同时改变粗糙度和金属度。|
|metal|steel、aluminium、copper|钢、铝、铜分别着色。长拉丝及短磨痕均沿 U，建议沿制件长轴展开。|
|concrete|concrete|浅灰预制件，浆体、细骨料、浅流痕和带细边的气孔。|
|grille|grille|深色背衬冲孔板，每米 64 列、74 行，隔行错半格。以法线、遮蔽和暗色表现约 8.8 mm 孔口，整面不透明，近侧视没有透视孔。|
|wood|wood|浅暖木纹沿 U 延伸，疏密变化的年轮、导管和局部木节共用变形场。|
|无|porcelain、insulator、glass、light、screen|棕釉、浅灰绝缘外壳、深蓝反光玻璃、乳白灯和青色显示屏。玻璃不透视，灯与屏有自发光。|

## GLB 和实时渲染

标准 Python 可直接导入 `pbr03.specs()`，无需安装 Blender。每项返回 `(hex, metallic, roughness, stem, normalStrength)`。十六进制色值以 sRGB 编码存储。所有贴图均为 1024 × 1024 RGB PNG，使用活动渲染 UV，U 和 V 每增加 1 对应 1 米。建议 Repeat、三线性 mip 和四倍各向异性过滤。

|纹理|读取与组合|
|---|---|
|`*_BaseColor.png`|开启 sRGB。色板与纹理各解码一次，在线性空间相乘。底图为近白的调制图，格栅另有暗孔底。|
|`*_ORM.png`|关闭 sRGB。R 为局部环境遮蔽，仅影响间接光。G 乘粗糙度因子，B 乘金属度因子。因子已包含在 GLB 内，直接使用标准 glTF PBR 加载器时无需额外设色或乘参。|
|`*_Normal.png`|关闭 sRGB，保留 RGB，OpenGL 切线空间 +Y。解码至 −1…+1 后，XY 乘法线强度，再归一化。使用普通纹理导入时关闭法线重编码。|

当 `stem` 为 `None`，直接使用色板和参数，贴图遮蔽取 1，保留网格法线。Blender 和 GLB 采用 `pbr03.EMISSION` 中的固定强度，`light` 与 `screen` 分别以本色线性 RGB 乘 1.65 和 0.78 自发光。GLB 的灯使用 `KHR_materials_emissive_strength` 表达超过 1 的辐亮度。实时展站可按昼夜单独调整灯、屏和玻璃内侧亮度，远景淡出微表面。

Blender 导出勾选 UV、法线、切线，图像格式选 AUTO。多个 ORM 通道读取同一图时，导出器会提示沿用第一个采样器。下述试片已核实所有通道的贴图与平铺设置一致。

## 复建与检查

在 Car 根目录用装有 NumPy、SciPy、Pillow 的 Python 运行。以下示例仅在缓存中复建，省略 `--out` 将重写材质目录的同名文件。命令末尾可追加一个或多个底图前缀以单独生成。

~~~powershell
& D:/MiniConda/envs/cv_hw1/python.exe -B modeling/PVInspection/Station03/Source/maps03.py --out .cache/station03/pbr/repeat
~~~

- 18 张 PNG 共 19,411,577 字节。本机固定种子复建时，每张文件都与原图逐字节一致。法线解码后的长度最大偏差小于 0.0065。
- 五套非规则纹理分别检查横纵边界。跨边像素差均值相对于内部相邻像素差均值为 0.70–1.06。格栅以同相位比较，横移 16 像素或纵移 512 像素并横移 8 像素，边界与内部差异比为 0.97–1.06。线性孔口蒙版覆盖 28.72%，圆孔理论面积占 28.61%。
- Blender 4.3.2 后台 CPU 双线程空场连续创建两次，均复用 21 个材质与 18 张图。对 21 个弧形试片导出临时 GLB，逐项反读底色因子、金属度、粗糙度、法线强度、遮蔽、发光、切线和 UV0。18 张原始 PNG 各嵌入一次，内容一致。
- 侧光试片用于核对材质响应。场景曝光、设备 UV 方向与实际 WebGPU 实例化效果由整站验收覆盖。
