"""SolarTower surface library. Only create() requires Blender 4.3.

All textures repeat once per metre. Colour, metal and roughness entries are
glTF factors, applied exactly once to the linear texture samples. White is
the identity sample for an untextured material.
"""
from pathlib import Path


TEXTURES = Path(__file__).resolve().parents[1] / "Materials" / "Textures"
EMISSION = {"light": 1.65, "screen": .78}


def specs():
    """Return sRGB tint, metallic, roughness, texture stem and tangent scale."""
    return {
        "mirror":    (0xE0F3FF, .975, .046, None, .00),
        "receiver":  (0x343338, .27, .54, None, .00),
        "jacket":    (0xD9DEDD, .68, .38, "metal", .51),
        "enamel":     (0x7C9C9C, .000, .364, "coat",     .63),
        "ivory":      (0xECEBE1, .000, .417, "coat",     .55),
        "slate":      (0x394C5B, .000, .456, "coat",     .64),
        "teal":       (0x1F797F, .000, .357, "coat",     .56),
        "zinc":       (0xB8BEC0, .880, .504, "zinc",     .84),
        "steel":      (0xC5C9CD, .980, .338, "metal",    .78),
        "aluminium":  (0xCFD4D7, .860, .385, "metal",    .68),
        "porcelain":  (0x714233, .000, .168, None,       .00),
        "insulator":  (0xBEC8C9, .000, .321, None,       .00),
        "copper":     (0xEE9F70, .993, .301, "metal",    .43),
        "rubber":     (0x20242A, .000, .675, "coat",     .87),
        "black":      (0x242B30, .000, .443, "coat",     .46),
        "concrete":   (0xBDBAB2, .000, .885, "concrete", .90),
        "glass":      (0x1A354E, .310, .128, None,       .00),
        "yellow":     (0xF1AE34, .000, .385, "coat",     .43),
        "red":        (0xCD473B, .000, .367, "coat",     .43),
        "green":      (0x379D72, .000, .367, "coat",     .43),
        "light":      (0xFFF6E5, .000, .326, None,       .00),
        "screen":     (0x4AC4D1, .000, .185, None,       .00),
        "grille":     (0x465562, .390, .580, "grille",   .96),
        "wood":       (0xC69D7D, .000, .541, "wood",     .76),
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
    name = "CSP_" + key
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
    """Create or reuse CSP materials in the current file, without any objects."""
    import bpy

    return {key: _material(bpy, key, spec) for key, spec in specs().items()}
