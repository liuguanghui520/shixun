"""Repair01. Blender 4.3 PBR library. UV period 250 mm.
The glTF-compatible node layout is adapted from SolarTower/Source/surfaces.py.
Call create() from an assembly script. Run as a script only to publish the library.
"""
from pathlib import Path

ASSETS = Path(__file__).resolve().parents[1] / 'Materials'
TEXTURES = ASSETS / 'Textures'
EMISSION = {'screen': .55, 'light': 2.3, 'green': 1.6}


def specs():
    """sRGB hex tint, metallic, perceptual roughness, map stem, normal scale."""
    return {
        'ivory':    (0xF1F1EA, 0.,   .343, 'pearl',    .47),
        'graphite': (0x384552, .62,  .473, 'anodized', .62),
        'rubber':   (0x23292F, 0.,   .798, 'nitrile',  .71),
        'black':    (0x171F27, .08,  .410, 'anodized', .42),
        'steel':    (0xC6CDD2, .995, .320, 'brush',    .62),
        'alloy':    (0xDBE0E2, .968, .404, 'satin',    .54),
        'amber':    (0xFF981B, 0.,   .324, 'pearl',    .39),
        'teal':     (0x108793, 0.,   .382, 'pearl',    .36),
        'lens':     (0x0C3447, .24,  .098, None,       .00),
        'screen':   (0x43D2DC, 0.,   .196, None,       .00),
        'light':    (0x9DEEFF, 0.,   .150, None,       .00),
        'red':      (0xD53424, 0.,   .342, 'pearl',    .40),
        'green':    (0x56F894, 0.,   .185, None,       .00),
        'copper':   (0xEFA475, .987, .326, 'brush',    .55),
    }


def _rgba(swatch):
    def linear(x):
        v = x / 255.
        return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4

    return tuple(linear(c) for c in swatch.to_bytes(3, "big")) + (1.,)


def _occlusion_group(bpy):
    name = "glTF Material Output"
    group = bpy.data.node_groups.get(name)
    if group is None:
        group = bpy.data.node_groups.new(name, "ShaderNodeTree")
        group.nodes.new("NodeGroupInput").location = (-200, 0)
        group.nodes.new("NodeGroupOutput").location = (80, 0)
    if not any(x.name == "Occlusion" and getattr(x, "in_out", "") == "INPUT"
               for x in group.interface.items_tree):
        ao = group.interface.new_socket(name="Occlusion", in_out="INPUT",
                                        socket_type="NodeSocketFloat")
        ao.default_value = 1.
    return group


def _material(bpy, key, spec):
    name = "R01_" + key
    previous = bpy.data.materials.get(name)
    if previous is not None:
        return previous

    tint, metallic, roughness, stem, scale = spec
    base = _rgba(tint)
    mat = bpy.data.materials.new(name)
    mat.diffuse_color, mat.metallic, mat.roughness = base, metallic, roughness
    mat.use_nodes = True
    tree = mat.node_tree
    tree.nodes.clear()
    link = tree.links.new

    def node(kind, caption, x, y, width=185):
        n = tree.nodes.new("ShaderNode" + kind)
        n.location = x, y
        n.label, n.width = caption, width
        return n

    shader = node("BsdfPrincipled", name, -10, 340, 265)
    out = node("OutputMaterial", "Surface", 320, 340)
    link(shader.outputs["BSDF"], out.inputs["Surface"])
    p = shader.inputs
    p["Base Color"].default_value = base
    p["Metallic"].default_value = metallic
    p["Roughness"].default_value = roughness
    if key in EMISSION:
        p["Emission Color"].default_value = base
        p["Emission Strength"].default_value = EMISSION[key]

    if stem:
        def texture(role, y):
            file = TEXTURES / f"{stem}_{role}.png"
            t = node("TexImage", file.stem, -930, y, 255)
            t.image = bpy.data.images.load(str(file), check_existing=True)
            t.image.colorspace_settings.name = "sRGB" if role == "BaseColor" else "Non-Color"
            t.extension = "REPEAT"
            t.interpolation = "Linear"
            return t.outputs["Color"]

        # These Mix Color / Math patterns emit shared images and material
        # factors in Blender's glTF exporter, without baking a copy per tint.
        mix = node("Mix", f"Tint · #{tint:06X}", -295, 680)
        mix.data_type, mix.blend_type = "RGBA", "MULTIPLY"
        mix.inputs[0].default_value = 1.
        mix.inputs[7].default_value = base
        link(texture("BaseColor", 690), mix.inputs[6])
        link(mix.outputs[2], p["Base Color"])

        orm = node("SeparateColor", "Linear ORM", -595, 290)
        orm.mode = "RGB"
        link(texture("ORM", 290), orm.inputs["Color"])
        ao = node("Group", "glTF occlusion", -595, 467)
        ao.node_tree = _occlusion_group(bpy)
        link(orm.outputs["Red"], ao.inputs["Occlusion"])
        for channel, role, factor, y in (("Blue", "Metallic", metallic, 295),
                                         ("Green", "Roughness", roughness, 72)):
            mul = node("Math", role + " factor", -295, y)
            mul.operation = "MULTIPLY"
            mul.inputs[1].default_value = factor
            link(orm.outputs[channel], mul.inputs[0])
            link(mul.outputs[0], p[role])
        normal = node("NormalMap", "Tangent +Y", -295, -180)
        normal.space = "TANGENT"
        normal.inputs["Strength"].default_value = scale
        link(texture("Normal", -110), normal.inputs["Color"])
        link(normal.outputs["Normal"], p["Normal"])
    tree.nodes.active = shader
    return mat


def create():
    """Add no geometry. Reuse the library in the active Blender scene."""
    import bpy
    return {key: _material(bpy, key, spec) for key, spec in specs().items()}


def publish():
    import bpy
    import json
    import hashlib
    if bpy.context.blend_data.filepath:
        raise RuntimeError('Use Blender --factory-startup in batch mode to publish the standalone library.')
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    palette = create()
    assert palette == create()
    assert len(palette) == len(bpy.data.materials) == 14
    assert not bpy.data.objects and len(bpy.data.images) == 15
    for key, mat in palette.items():
        mat.asset_mark()
        mat.asset_data.description = 'Repair01 · ' + key + ' · OpenGL tangent · 0.25 m UV'
        mat.use_fake_user = True
        mat['repair_role'] = key
        mat['repair_uv_period_m'] = .25
    for tex in bpy.data.images:
        assert tuple(tex.size) == (1024, 1024)
        assert tex.colorspace_settings.name == ('sRGB' if 'BaseColor' in tex.name else 'Non-Color')
        tex.pack()
        assert tex.packed_file
        tex.filepath_raw = '//Textures/' + tex.name
    output = ASSETS / 'Repair_PBR.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(output), compress=True, check_existing=False)
    manifest = dict(periodMetres=.25, channels=['tintSRGB', 'metallic', 'roughness',
                    'texture', 'normalScale'], emission=EMISSION,
                    materials={k: ['#%06X' % v[0], *v[1:]] for k, v in specs().items()},
                    sha256={tex.name: hashlib.sha256(tex.read_bytes()).hexdigest()
                            for tex in sorted(TEXTURES.glob('*.png'))})
    (ASSETS / 'palette.json').write_text(json.dumps(manifest, indent=2), encoding='utf8')
    print('Published', output, len(palette), 'materials')


if __name__ == '__main__':
    publish()
