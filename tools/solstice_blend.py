"""Blender 4.3 batch: build a relocatable library with 24 external masters."""
from pathlib import Path
import sys
import bpy
root=Path(__file__).resolve().parents[1]/'modeling/SolarTower/Solstice/Finish'
sys.path.insert(0,str(root))
import finish_library
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
dest=root/'Solstice.blend'
assets=finish_library.create()
assert len(assets)==8 and assets==finish_library.create()
for im in bpy.data.images:
    path=Path(im.filepath)
    assert path.is_file() and path.is_relative_to(root)
    im.filepath='//'+path.relative_to(root).as_posix()
bpy.ops.wm.save_as_mainfile(filepath=str(dest),relative_remap=False,compress=True)
bpy.ops.wm.open_mainfile(filepath=str(dest),load_ui=False)
assert len(bpy.data.images)==24 and len(bpy.data.materials)==8
for mat in bpy.data.materials:
    assert mat.asset_data and mat.node_tree
    tex=[n.image for n in mat.node_tree.nodes if n.type=='TEX_IMAGE']
    print(mat.name,[im.filepath for im in tex],flush=True)
    assert len(tex)==3 and all(im and im.filepath.replace(chr(92),'/').startswith('//Textures/') and Path(bpy.path.abspath(im.filepath)).is_file() for im in tex)
    assert len([i for i in tex if i.colorspace_settings.name=='sRGB'])==1
print('PASS',dest,len(bpy.data.images),len(bpy.data.materials))
