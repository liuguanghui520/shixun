"""Regenerate the CarChinese font used by the local WebGL display."""
from pathlib import Path
from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

root = Path(__file__).resolve().parents[1]
assets = root / "engine/CarTwinWashC/Assets"
dest = assets / "Resources/CarChinese.ttf"
source = Path("C:/Windows/Fonts/NotoSansSC-VF.ttf")
text = ''.join(chr(n) for n in range(32, 127))
text += '℃°·→←●—数字孪生模拟车辆试验场运行状况车门速度公里小时当前在线离线设备告警状态远程控制中控信息大屏实时数据中心灯光车速动力电池温度左门右门已开关启动停止机巡航日夜间正常正常联动监测无异常待命准备内部预览车库展厅'
for path in (assets / "CarRuntime").rglob("*.cs"):
    text += path.read_text(encoding="utf-8")
font = TTFont(source)
sub = subset.Subsetter()
sub.populate(text=text)
sub.subset(font)
fixed = instantiateVariableFont(font, {'wght': 600}, inplace=True)
dest.parent.mkdir(exist_ok=True)
fixed.save(dest)
print(dest, dest.stat().st_size)
