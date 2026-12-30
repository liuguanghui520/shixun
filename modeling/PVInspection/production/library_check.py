"""Check the standalone PBR libraries with no vehicle or source scene loaded."""
from pathlib import Path
import bpy,json
base=Path(__file__).resolve().parents[1]
for key in ['Pickup02','Cleaner10','Observer07']:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    asset=base/key
    lib=asset/'materials'/(key+'_PBR.blend')
    with bpy.data.libraries.load(str(lib),link=False) as (src,out):
        out.materials=src.materials
    expected=json.loads((asset/'review'/'nodes.json').read_text('utf8'))['materials']
    assert set(expected)=={m.name for m in out.materials},key
    assert all(m.use_nodes for m in out.materials)
    maps=[n.image for n in bpy.data.materials['Paint_PearlWhite'].node_tree.nodes if n.type=='TEX_IMAGE']
    assert len(maps)==2 and all(im.packed_file and im.size[0]==512 for im in maps)
    info=dict(library=lib.name,materials=expected,packed=[im.name for im in maps],appended_in_empty_scene=True)
    (asset/'review'/'materials.json').write_text(json.dumps(info,indent=2),encoding='utf8')
    print('APPEND PASS',key,len(expected),len(maps))

