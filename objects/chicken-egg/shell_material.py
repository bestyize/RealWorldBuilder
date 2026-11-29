"""The editable eggshell PBR material. All maps also embed in the GLB."""

from pathlib import Path

import bpy


TEXTURES = Path(__file__).resolve().parent / "textures"
SHELL_SRGB = (223 / 255, 173 / 255, 124 / 255)


def srgb_to_linear(channel):
    return channel / 12.92 if channel <= 0.04045 else ((channel + 0.055) / 1.055) ** 2.4


def create_shell_material(base_srgb=SHELL_SRGB):
    material = bpy.data.materials.new("Eggshell · light brown cuticle")
    material.use_nodes = True
    material.use_backface_culling = True
    linear_color = tuple(srgb_to_linear(channel) for channel in base_srgb) + (1.0,)
    material.diffuse_color = linear_color
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = linear_color
    shader.inputs["IOR"].default_value = 1.5
    shader.inputs["Roughness"].default_value = 0.47
    shader.inputs["Metallic"].default_value = 0.0

    def data_texture(filename, label, location):
        image = bpy.data.images.load(str(TEXTURES / filename), check_existing=True)
        image.colorspace_settings.name = "Non-Color"
        image.pack()
        image.filepath = f"//textures/{filename}"
        node = nodes.new("ShaderNodeTexImage")
        node.image = image
        node.label = label
        node.location = location
        return node

    relief = data_texture("shell-normal.png", "Cuticle and shallow pores", (-650, -160))
    normal = nodes.new("ShaderNodeNormalMap")
    normal.label = "Microscopic relief"
    normal.space = "TANGENT"
    normal.location = (-300, -150)
    links.new(relief.outputs["Color"], normal.inputs["Color"])
    links.new(normal.outputs["Normal"], shader.inputs["Normal"])

    finish = data_texture("shell-orm.png", "Shell finish · packed ORM", (-650, 200))
    channels = nodes.new("ShaderNodeSeparateColor")
    channels.location = (-300, 200)
    links.new(finish.outputs["Color"], channels.inputs["Color"])
    links.new(channels.outputs["Green"], shader.inputs["Roughness"])
    links.new(channels.outputs["Blue"], shader.inputs["Metallic"])
    return material
