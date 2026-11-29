"""Build the editable egg and export only its shell as a meter-based GLB."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from shell_material import create_shell_material


# Dimensions in metres. The profile is expressed relative to the half length.
LENGTH = 0.058
PROFILE = (0.780278, -0.112856, -0.000856, 0.064070)
IMAGE_AXIS_ANGLE = 11.83
IMAGE_AXIS_LENGTH = 830.764
IMAGE_MIDPOINT = (715.67, 490.83)
CAMERA_ELEVATION = 13.0


def egg_mesh():
    sectors, intervals = 64, 48
    half = LENGTH / 2
    vertices = [(-half, 0, 0)]
    faces, face_uvs = [], []
    for i in range(1, intervals):
        t = math.pi * i / intervals
        s = -math.cos(t)
        c0, c1, c2, c3 = PROFILE
        radius = half * math.sin(t) * (c0 + s * (c1 + s * (c2 + s * c3)))
        for j in range(sectors):
            angle = math.tau * j / sectors
            vertices.append((half * s, radius * math.sin(angle), -radius * math.cos(angle)))
    vertices.append((half, 0, 0))

    def ring(i, j):
        return 1 + (i - 1) * sectors + j % sectors

    # Share vertices at the meridian and the poles. Split only the per-corner UVs.
    for j in range(sectors):
        u, u_next = j / sectors, (j + 1) / sectors
        u_mid = (j + .5) / sectors
        faces.append((0, ring(1, j + 1), ring(1, j)))
        face_uvs.append(((u_mid, 0), (u_next, 1 / intervals), (u, 1 / intervals)))
        for i in range(1, intervals - 1):
            v, v_next = i / intervals, (i + 1) / intervals
            faces.append((ring(i, j), ring(i, j + 1), ring(i + 1, j + 1), ring(i + 1, j)))
            face_uvs.append(((u, v), (u_next, v), (u_next, v_next), (u, v_next)))
        faces.append((ring(intervals - 1, j), ring(intervals - 1, j + 1), len(vertices) - 1))
        v = (intervals - 1) / intervals
        face_uvs.append(((u, v), (u_next, v), (u_mid, 1)))

    mesh = bpy.data.meshes.new("Egg • meridian rings")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="UVMap")
    for face, coords in zip(mesh.polygons, face_uvs):
        face.use_smooth = True
        for index, point in zip(face.loop_indices, coords):
            uv.uv[index].vector = point
    return mesh


def add_egg(scene, tilt):
    asset = bpy.data.collections.new("Chicken egg")
    scene.collection.children.link(asset)
    egg = bpy.data.objects.new("Chicken egg • clean tan shell", egg_mesh())
    asset.objects.link(egg)
    egg.data.materials.append(create_shell_material())
    smoothing = egg.modifiers.new("Smooth meridians", 'SUBSURF')
    smoothing.levels = smoothing.render_levels = 1
    smoothing.uv_smooth = 'PRESERVE_BOUNDARIES'
    egg.rotation_euler[1] = tilt
    bpy.context.view_layer.update()
    evaluated = egg.evaluated_get(bpy.context.evaluated_depsgraph_get())
    min_z = min((evaluated.matrix_world @ vert.co).z for vert in evaluated.data.vertices)
    egg.location.z = -min_z
    return egg


def add_ground(studio):
    # Vertex colors describe the unoccluded window falloff in linear light.
    # UVs are in world metres and use the same 29 cm square as the offline viewer.
    extent = [-2.0] + [i * .01 for i in range(-17, 18)] + [2.0]
    side = len(extent)
    points = [(x, y, 0) for y in extent for x in extent]
    faces = [(i, i + 1, i + side + 1, i + side)
             for row in range(side - 1)
             for i in range(row * side, row * side + side - 1)]
    mesh = bpy.data.meshes.new("Horizontal tabletop")
    mesh.from_pydata(points, [], faces)
    mesh.update()
    uv = mesh.uv_layers.new(name="Window transmission")
    for loop in mesh.loops:
        x, y, _ = points[loop.vertex_index]
        uv.uv[loop.index].vector = (.5 + x / .290, .5 + y / .290)
    daylight = mesh.color_attributes.new("Unoccluded daylight", 'FLOAT_COLOR', 'POINT')
    center = (.362, .320, .276)
    right = (.025, .024, .022)
    toward = (.018, .021, .027)
    edge = (.001, .003, .005)
    for i, (x, y, _) in enumerate(points):
        across = math.tanh(x / LENGTH * .84)
        along = math.tanh(-y / LENGTH * .76)
        distance = math.tanh(-y / LENGTH * .55)
        daylight.data[i].color = tuple(center[k] - right[k] * across + toward[k] * along
                                       + edge[k] * distance ** 2 for k in range(3)) + (1,)
    floor = bpy.data.objects.new("Matte tabletop", mesh)
    studio.objects.link(floor)
    material = bpy.data.materials.new("Tabletop • measured daylight")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    nodes.clear()

    def node(node_type, label, x, y):
        item = nodes.new(node_type)
        item.label = label
        item.location = (x, y)
        return item

    # The calibrated plate is confined to primary rays. The shell still sees the
    # physical rough tabletop for all interreflection and ambient occlusion.
    position = node("ShaderNodeNewGeometry", "Table coordinates", -1280, -260)
    fine = node("ShaderNodeTexNoise", "Fine mineral grain", -1050, -220)
    fine.inputs["Scale"].default_value = 2250
    fine.inputs["Detail"].default_value = 2
    broad = node("ShaderNodeTexNoise", "Stone grain", -1050, -420)
    broad.inputs["Scale"].default_value = 210
    broad.inputs["Detail"].default_value = 3.5
    links.new(position.outputs["Position"], fine.inputs["Vector"])
    links.new(position.outputs["Position"], broad.inputs["Vector"])
    grain = node("ShaderNodeMixRGB", "Mixed grain sizes", -820, -220)
    grain.inputs[0].default_value = .62
    links.new(broad.outputs["Fac"], grain.inputs[1])
    links.new(fine.outputs["Fac"], grain.inputs[2])
    modulation = node("ShaderNodeMapRange", "Subtle tabletop variation", -600, -200)
    modulation.inputs["To Min"].default_value = .74
    modulation.inputs["To Max"].default_value = 1.26
    links.new(grain.outputs[0], modulation.inputs["Value"])

    physical = node("ShaderNodeBsdfPrincipled", "Diffuse bounce from the tabletop", 530, -360)
    physical.inputs["Base Color"].default_value = (.270, .243, .235, 1)
    physical.inputs["Roughness"].default_value = .83
    physical.inputs["Specular IOR Level"].default_value = .23
    occlusion = node("ShaderNodeAmbientOcclusion", "Proximity to the shell", 20, -440)
    occlusion.inputs["Distance"].default_value = .060
    occlusion.samples = 8
    bounce = node("ShaderNodeMixRGB", "Contact reduces the returning light", 280, -460)
    bounce.blend_type = 'MULTIPLY'
    bounce.inputs[0].default_value = .48
    bounce.inputs[1].default_value = (.270, .243, .235, 1)
    links.new(occlusion.outputs["AO"], bounce.inputs[2])
    links.new(bounce.outputs[0], physical.inputs["Base Color"])

    lightmap = node("ShaderNodeTexImage", "Measured window transmission", -1280, 420)
    filename = "tabletop-light.jpg"
    image = bpy.data.images.load(str(HERE / "textures" / filename))
    image.colorspace_settings.name = "Non-Color"
    image.pack()
    image.filepath = f"//textures/{filename}"
    lightmap.image = image
    lightmap.extension = 'EXTEND'
    field = node("ShaderNodeVertexColor", "Unoccluded daylight", -1050, 600)
    field.layer_name = daylight.name
    transmission = node("ShaderNodeVectorMath", "Decode square-root transmission", -1030, 350)
    transmission.operation = 'MULTIPLY'
    links.new(lightmap.outputs["Color"], transmission.inputs[0])
    links.new(lightmap.outputs["Color"], transmission.inputs[1])
    lit = node("ShaderNodeVectorMath", "Illuminated tabletop", -805, 410)
    lit.operation = 'MULTIPLY'
    links.new(field.outputs["Color"], lit.inputs[0])
    links.new(transmission.outputs[0], lit.inputs[1])
    textured = node("ShaderNodeVectorMath", "Surface grain", -400, 370)
    textured.operation = 'SCALE'
    links.new(lit.outputs[0], textured.inputs[0])
    links.new(modulation.outputs["Result"], textured.inputs["Scale"])

    # The PBR Neutral view subtracts a shadow-dependent black offset. Invert
    # that toe for the measured display-linear plate before it enters Cycles.
    blue = node("ShaderNodeSeparateXYZ", "Darkest tabletop channel", -200, 130)
    links.new(textured.outputs[0], blue.inputs[0])
    low = node("ShaderNodeMath", "Toe threshold", -20, 130)
    low.operation = 'MINIMUM'
    low.inputs[1].default_value = .04
    links.new(blue.outputs["Z"], low.inputs[0])
    root = node("ShaderNodeMath", "Inverse toe", 150, 130)
    root.operation = 'SQRT'
    links.new(low.outputs[0], root.inputs[0])
    scaled = node("ShaderNodeMath", "Scale", 310, 150)
    scaled.operation = 'MULTIPLY'
    scaled.inputs[1].default_value = .4
    links.new(root.outputs[0], scaled.inputs[0])
    offset = node("ShaderNodeMath", "Black offset", 470, 160)
    offset.operation = 'SUBTRACT'
    links.new(scaled.outputs[0], offset.inputs[0])
    links.new(low.outputs[0], offset.inputs[1])
    radiance = node("ShaderNodeVectorMath", "Calibrated radiance", 650, 380)
    radiance.operation = 'ADD'
    links.new(textured.outputs[0], radiance.inputs[0])
    links.new(offset.outputs[0], radiance.inputs[1])
    plate = node("ShaderNodeEmission", "Reference-pose plate", 850, 350)
    links.new(radiance.outputs[0], plate.inputs["Color"])
    rays = node("ShaderNodeLightPath", "Ray visibility", 650, -50)
    mix = node("ShaderNodeMixShader", "Camera plate / physical bounce", 1070, 100)
    links.new(rays.outputs["Is Camera Ray"], mix.inputs[0])
    links.new(physical.outputs[0], mix.inputs[1])
    links.new(plate.outputs[0], mix.inputs[2])
    output = node("ShaderNodeOutputMaterial", "Tabletop", 1280, 100)
    links.new(mix.outputs[0], output.inputs["Surface"])
    mesh.materials.append(material)

def add_camera(studio, scene, egg, elevation, azimuth):
    right = Vector((math.cos(azimuth), math.sin(azimuth), 0))
    normal = Vector((math.sin(azimuth) * math.cos(elevation),
                     -math.cos(azimuth) * math.cos(elevation), math.sin(elevation)))
    up = normal.cross(right)
    metres_per_pixel = LENGTH / IMAGE_AXIS_LENGTH
    mx, my = IMAGE_MIDPOINT
    target = egg.location + metres_per_pixel * ((768 - mx) * right + (my - 512) * up)
    data = bpy.data.cameras.new("Reference • orthographic")
    data.type = 'ORTHO'
    data.ortho_scale = 1536 * metres_per_pixel
    data.clip_start = .001
    data.clip_end = 12
    camera = bpy.data.objects.new("Reference camera", data)
    studio.objects.link(camera)
    camera.location = target + normal * .31
    camera.rotation_euler = (-normal).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = camera

    reference = bpy.data.images.load(str(HERE / "references" / "clean-egg.png"))
    reference.name = "Reference • clean tan egg"
    reference.pack()
    reference.filepath = "//references/clean-egg.png"
    overlay = data.background_images.new()
    overlay.image = reference
    overlay.display_depth = 'FRONT'
    overlay.alpha = .35
    data.show_background_images = False
    return camera


def add_softbox(studio, target, name, direction, width, height, power, color,
                *, distance=1.1, reflection=False):
    data = bpy.data.lights.new(name, 'AREA')
    data.shape = 'RECTANGLE'
    data.size, data.size_y = width, height
    data.energy = power
    data.color = color
    light = bpy.data.objects.new(name, data)
    studio.objects.link(light)
    light.location = target + Vector(direction).normalized() * distance
    if reflection:
        # Window panes reflected by the shell independently of the diffused room light.
        data.diffuse_factor = 0
        light.visible_diffuse = False
    light.rotation_euler = (target - light.location).to_track_quat('-Z', 'Y').to_euler()


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'MILLIMETERS'
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 168
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 6
    scene.render.resolution_x, scene.render.resolution_y = 1536, 1024
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'Khronos PBR Neutral'
    world = bpy.data.worlds.new("Soft daylight fill")
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (.659, .948, 1, 1)
    background.inputs["Strength"].default_value = .267
    scene.world = world

    # Keep the long axis in the image plane when viewing a side-resting egg
    # from a little above the tabletop.
    elevation = math.radians(CAMERA_ELEVATION)
    tilt = math.asin(math.sin(math.radians(IMAGE_AXIS_ANGLE)) * math.cos(elevation))
    azimuth = math.asin(math.tan(tilt) * math.tan(elevation))
    egg = add_egg(scene, tilt)
    studio = bpy.data.collections.new("Studio • Blender only")
    scene.collection.children.link(studio)
    add_ground(studio)
    camera = add_camera(studio, scene, egg, elevation, azimuth)
    # The wall and ceiling return broad light. The two window panes resolve the
    # small near-white sheen without bleaching the rest of the brown cuticle.
    add_softbox(studio, egg.location, "Daylight • broad side window", (-.85, -.44, .41),
                1.05, 1.50, 16.23, (.333, .636, 1))
    add_softbox(studio, egg.location, "Bounce • warm far wall", (-.82, -.48, .31),
                10.8, 5.4, 466.6, (1, .711, .502), distance=6.6)
    add_softbox(studio, egg.location, "Bounce • ceiling", (-.35, .05, .95),
                1.13, 1.60, 7.26, (1, .620, .488))
    add_softbox(studio, egg.location, "Bounce • far reveal", (-.75, .43, .50),
                .53, .76, 2.7, (1, .978, .533))
    add_softbox(studio, egg.location, "Bounce • low return card", (.40, -.90, .145),
                1.20, .285, 2.34, (1, .64, .72))
    add_softbox(studio, egg.location, "Reflection • near windowpane", (-.79, .24, .56),
                .25, .35, 41.64, (.996, 1, .993), reflection=True)
    add_softbox(studio, egg.location, "Reflection • far windowpane", (-.75, .43, .50),
                .20, .28, 31.14, (1, .967, .931), reflection=True)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type != 'VIEW_3D':
                continue
            space = area.spaces.active
            space.clip_start = .00015
            space.clip_end = 15
            space.overlay.show_overlays = False
            space.shading.color_type = 'MATERIAL'
            space.region_3d.view_perspective = 'ORTHO'
            space.region_3d.view_distance = .093
            space.region_3d.view_location = egg.location
            space.region_3d.view_rotation = camera.rotation_euler.to_quaternion()

    egg.select_set(True)
    bpy.context.view_layer.objects.active = egg
    bpy.context.preferences.filepaths.save_version = 0
    scene.render.filepath = "//render.png"
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "chicken-egg.blend"), compress=True)
    bpy.ops.export_scene.gltf(filepath=str(HERE / "chicken-egg.glb"), export_format='GLB',
                             use_selection=True, export_apply=True, export_yup=True,
                             export_tangents=True, export_cameras=False, export_lights=False)


if __name__ == "__main__":
    build()
