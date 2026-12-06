"""Build and export the editable, photo-registered snakehead in Blender."""

import math
import sys
from bisect import bisect_right
from pathlib import Path

import bpy
import numpy as np
from mathutils import Quaternion, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from anatomy import (
    EYE,
    LENGTH,
    MOUTH,
    SECTIONS,
    atlas_uv,
    fin_rays,
    half_width,
    jaw_station,
    membrane,
    ordinate,
    path_sample,
    profile,
    smoothstep,
    xyz,
)

SPINE = [  # Bone, pivot in the photo, center of influence, stroke in degrees.
    ("Cranium", 32, 404, 0),
    ("Shoulder", 470, 566, 0.7),
    ("Spine.01", 652, 714, 1.6),
    ("Spine.02", 813, 883, 2.7),
    ("Spine.03", 980, 1051, 3.7),
    ("Peduncle", 1145, 1220, 5.1),
    ("Caudal", 1296, 1380, 6.0),
    ("Caudal.tip", 1480, 1570, 5.8),
]


def make_material(name, color, roughness, metal=0, coat=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*color, 1)
    mat.use_nodes = True
    p = mat.node_tree.nodes.get("Principled BSDF")
    for key, value in [
        ("Base Color", (*color, 1)),
        ("Roughness", roughness),
        ("Metallic", metal),
        ("IOR", 1.43),
        ("Coat Weight", coat),
        ("Coat Roughness", 0.22),
        ("Specular IOR Level", 0.34),
    ]:
        p.inputs[key].default_value = value
    return mat, p


def texture(mat, name, data=False):
    image = bpy.data.images.load(str(HERE / "textures" / name), check_existing=True)
    image.colorspace_settings.name = "Non-Color" if data else "sRGB"
    if not image.packed_file:
        image.pack()
    image.filepath = "//textures/" + name
    node = mat.node_tree.nodes.new("ShaderNodeTexImage")
    node.image = image
    node.extension = "EXTEND"
    return node


def materials():
    def painted(name, file, rough, metal, coat, nmap=None, strength=0.5):
        mat, p = make_material(name, (0.29, 0.31, 0.28), rough, metal, coat)
        link = mat.node_tree.links.new
        base = texture(mat, file)
        link(base.outputs["Color"], p.inputs["Base Color"])
        if nmap:
            n = mat.node_tree.nodes.new("ShaderNodeNormalMap")
            n.inputs["Strength"].default_value = strength
            link(texture(mat, nmap, True).outputs["Color"], n.inputs["Color"])
            link(n.outputs["Normal"], p.inputs["Normal"])
        return mat, p, base

    skin, p, _ = painted(
        "Skin | pearled scales", "scales.jpg", 0.54, 0.035, 0.075, "scales-normal.png", 0.60
    )
    skin.node_tree.links.new(
        texture(skin, "scales-roughness.png", True).outputs["Color"], p.inputs["Roughness"]
    )
    fins, p, rgba = painted(
        "Fins | pigment and translucent web", "fins.png", 0.49, 0.04, 0.065, "fins-normal.png", 0.58
    )
    fins.node_tree.links.new(rgba.outputs["Alpha"], p.inputs["Alpha"])
    fins.surface_render_method = "BLENDED"
    fins.use_backface_culling = True
    eye, _, _ = painted("Eyes | garnet iris and corneal reflection", "iris.png", 0.24, 0.0, 0.23)
    nostril, _ = make_material("Nares | rose umber", (0.20, 0.124, 0.112), 0.53)
    dark, _ = make_material("Mouth crease and nasal lumen", (0.025, 0.015, 0.019), 0.62)
    return skin, fins, eye, nostril, dark


def mesh(name, coords, faces, material, uv=None, wrap=False):
    data = bpy.data.meshes.new(name)
    data.from_pydata(np.asarray(coords).reshape(-1, 3).tolist(), [], faces)
    data.update()
    obj = bpy.data.objects.new(name, data)
    bpy.context.collection.objects.link(obj)
    data.materials.append(material)
    for poly in data.polygons:
        poly.use_smooth = True
    if uv is not None:
        values = np.asarray(uv).reshape(-1, 2)
        combined = np.empty(len(data.loops), dtype=np.int32)
        data.loops.foreach_get("vertex_index", combined)
        corner_uv = values[combined].copy()
        if wrap:
            for p in data.polygons:
                v = corner_uv[p.loop_start : p.loop_start + p.loop_total, 1]
                if np.ptp(v) > 0.8:
                    v[v > 0.99] = 0
        layer = data.uv_layers.new(name="Photographic UV")
        layer.uv.foreach_set("vector", np.ascontiguousarray(corner_uv, dtype="f").ravel())
    return obj


def body(material):
    xs = np.unique(
        np.r_[
            np.linspace(32, 475, 125),
            np.linspace(475, 1199, 94),
            np.linspace(1199, 1339, 32),
            SECTIONS[:, 0],
        ]
    )
    count = 84
    angle = np.arange(count)[None, :] * math.tau / count
    x = xs[:, None]
    y = ordinate(x, angle)
    width = half_width(x, y) * np.sign(np.sin(angle))
    width[:, [0, count // 2]] = 0
    coords = xyz(jaw_station(x, y), y, width).reshape(-1, 3).tolist()
    u = (x - xs[0]) / (xs[-1] - xs[0])
    uv = np.stack(np.broadcast_arrays(u, 1 - angle / math.tau), axis=-1).reshape(-1, 2).tolist()
    faces = []
    for i in range(len(xs) - 1):
        for j in range(count):
            a = i * count + j
            b = i * count + (j + 1) % count
            faces.append((a, b, b + count, a + count))
    for i in (0, len(xs) - 1):
        top, bot, _ = profile(xs[i])
        center = len(coords)
        coords.append(xyz(xs[i], (top + bot) / 2).tolist())
        uv.append([float(u[i, 0]), 0.5])
        for j in range(count):
            a = i * count + j
            b = i * count + (j + 1) % count
            faces.append((center, b, a) if i == 0 else (center, a, b))
    return mesh("Trunk | head, opercula and caudal peduncle", coords, faces, material, uv, True)


def fin(name, material, side=0):
    nt, ns, rays = {
        "dorsal": (290, 14, 40),
        "anal": (230, 14, 32),
        "caudal": (246, 20, 13),
        "pectoral": (135, 17, 15),
    }[name]
    t, s = np.meshgrid(np.linspace(0, 1, nt), np.linspace(0, 1, ns), indexing="ij")
    p = membrane(name, t, s)
    root, _ = fin_rays(name, t)
    rx, ry = root[..., 0], root[..., 1]
    px, py = p[..., 0], p[..., 1]
    ripple = np.cos(math.tau * (rays * t + 0.09 * np.sin(2 * math.pi * t) + 0.13 * (1 - s)))
    ridge = (0.5 + 0.5 * ripple) ** 3
    if name == "pectoral":
        base = half_width(rx, ry) - 2.8
        spread = 78 + 32 * np.sin(math.pi * t) ** 0.8
        center = side * (
            base
            + spread * s
            + 20 * np.sin(math.pi * s) * np.sin(math.pi * (0.12 + 0.74 * t))
            + s * (4.3 * ripple + 12 * (t - 0.5))
        )
        thickness = 2.9 * (1 - s) + 0.31 + (1.6 - 0.66 * s) * ridge
    else:
        if name == "caudal":
            center = -2 + 7.6 * s * np.sin(math.tau * t - 0.5) + 5.2 * np.sin(math.pi * s)
            thickness = 4.6 * (1 - s) + 0.65 + 2.2 * ridge
        else:
            center = 1.7 + 3.4 * s * np.sin(2.1 * math.pi * t) + 4.6 * np.sin(math.pi * s)
            thickness = 3.8 * (1 - s) + 0.45 + 1.5 * ridge
        center += (2.9 if name == "caudal" else 2.15) * ripple * s**0.82
    near = xyz(px, py, center + thickness).reshape(-1, 3)
    far = xyz(px, py, center - thickness).reshape(-1, 3)
    n = len(near)
    front = [
        (i * ns + j, (i + 1) * ns + j, (i + 1) * ns + j + 1, i * ns + j + 1)
        for i in range(nt - 1)
        for j in range(ns - 1)
    ]
    a, b, _, d = front[len(front) // 2]
    if np.cross(near[b] - near[a], near[d] - near[a])[1] < 0:
        front = [q[::-1] for q in front]
    faces = front + [tuple(v + n for v in reversed(q)) for q in front]
    # A tapered, closed edge catches highlights, including when viewed from above.
    boundary = {}
    for q in front:
        for a, b in zip(q, q[1:] + q[:1]):
            key = (min(a, b), max(a, b))
            if key in boundary:
                del boundary[key]
            else:
                boundary[key] = (a, b)
    faces.extend((b, a, a + n, b + n) for a, b in boundary.values())
    uv = np.stack(atlas_uv(name, t, s), axis=-1).reshape(-1, 2)
    label = name.title() + (".L" if side == 1 else ".R" if side == -1 else "")
    obj = mesh(label, np.vstack([near, far]), faces, material, np.vstack([uv, uv]))
    joint = None
    if side:
        root_mid = xyz(rx[:, 0], ry[:, 0], center[:, 0]).mean(axis=0)
        fin_mid = xyz(px[:, -1], py[:, -1], center[:, -1]).mean(axis=0)
        joint = ("Pectoral.L" if side > 0 else "Pectoral.R", root_mid, fin_mid)
    # Median rays inherit a little of their insertion's motion towards their tips.
    stations = rx + (px - rx) * (0.74 if name in ("dorsal", "anal") else 1.0)
    return obj, np.tile(stations.ravel(), 2), joint, np.tile(s.ravel(), 2)


def eye(side, material):
    cx, cy, rx, ry = EYE
    rings, sectors = 16, 72
    a = np.arange(sectors)[None, :] * math.tau / sectors
    r = np.linspace(1 / rings, 1, rings)[:, None]
    x = cx + rx * r * np.cos(a)
    y = cy + ry * r * np.sin(a)
    # The optical dome follows the surface where its perimeter meets the eyelid.
    # Flatten the central curvature of the underlying head before lifting the cornea.
    width = half_width(x, y)
    depth = width + 14.5 * (1 - r * r) + 0.45
    v = xyz(x, y, side * depth).reshape(-1, 3).tolist()
    center = len(v)
    v.append(xyz(cx, cy, side * (half_width(cx, cy) + 14.95)))
    uv = np.stack([0.5 + (x - cx) / (2 * rx), 0.5 - (y - cy) / (2 * ry)], axis=-1).reshape(
        -1, 2
    ).tolist() + [(0.5, 0.5)]
    faces = [(center, j, (j + 1) % sectors) for j in range(sectors)]
    for i in range(rings - 1):
        for j in range(sectors):
            k = (j + 1) % sectors
            faces.append(
                (i * sectors + j, (i + 1) * sectors + j, (i + 1) * sectors + k, i * sectors + k)
            )
    # In photo coordinates, increasing angle is clockwise from the viewing side.
    if side > 0:
        faces = [f[::-1] for f in faces]
    return mesh("Eye " + ("L" if side > 0 else "R"), v, faces, material, uv)


def naris(side, outer, lumen):
    points = [
        (67, 243, half_width(67, 243) - 3),
        (57, 242, 32),
        (48, 240, 31),
        (40, 235, 30.5),
        (36, 233, 31.5),
    ]
    line = path_sample(points, np.linspace(0, 1, 14))
    line[:, 2] *= side
    centers = xyz(line[:, 0], line[:, 1], line[:, 2])
    sectors = 16
    tangent = np.gradient(centers, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    coords = []

    def ring(p, axis, r):
        u = np.cross(axis, [0, 0, 1])
        u /= np.linalg.norm(u)
        v = np.cross(axis, u)
        for a in np.arange(sectors) * math.tau / sectors:
            coords.append(p + (r / LENGTH) * (u * np.cos(a) + v * np.sin(a)))

    for i, c in enumerate(centers):
        ring(c, tangent[i], 4.6 - 2.25 * i / (len(centers) - 1))
    ring(centers[-1] + tangent[-1] * 0.00010, tangent[-1], 1.55)
    ring(centers[-1] - tangent[-1] * 0.00180, tangent[-1], 1.0)
    faces = []
    for i in range(len(centers) + 1):
        for j in range(sectors):
            k = (j + 1) % sectors
            faces.append(
                (i * sectors + j, i * sectors + k, (i + 1) * sectors + k, (i + 1) * sectors + j)
            )
    faces.append(tuple(range(len(coords) - sectors, len(coords))))
    obj = mesh("Tubular naris " + ("L" if side > 0 else "R"), coords, faces, outer)
    obj.data.materials.append(lumen)
    for p in list(obj.data.polygons)[len(centers) * sectors :]:
        p.material_index = 1
    return obj


def gape(side, material):
    t = np.linspace(0, 1, 82)
    line = path_sample([(39, 250), *MOUTH[3:]], t)
    x = line[:, 0, None]
    spread = 0.30 + 1.14 * np.sin(math.pi * t) ** 0.5
    y = line[:, 1, None] + spread[:, None] * np.array([-1.0, 0.0, 1.0])
    depth = half_width(x, y) + np.array([-0.75, 0.55, -0.75])
    vertices = xyz(jaw_station(x, y), y, side * depth)
    faces = [
        (3 * i + j, 3 * i + j + 1, 3 * i + j + 4, 3 * i + j + 3)
        for i in range(len(t) - 1)
        for j in range(2)
    ]
    return mesh("Lip commissure " + ("L" if side > 0 else "R"), vertices, faces, material)


def spine_point(x):
    top, bot, _ = profile(x)
    return xyz(x, (top + bot) * 0.5)


def armature(joints):
    data = bpy.data.armatures.new("Snakehead skeleton")
    rig = bpy.data.objects.new("Snakehead", data)
    bpy.context.collection.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    rig.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    parent = None
    for i, (name, px, _, _) in enumerate(SPINE):
        bone = data.edit_bones.new(name)
        bone.head = spine_point(px)
        bone.tail = spine_point(SPINE[i + 1][1] if i + 1 < len(SPINE) else 1669)
        if parent:
            bone.parent = parent
            bone.use_connect = True
        parent = bone
    for name, root, tip in joints:
        bone = data.edit_bones.new(name)
        bone.head, bone.tail = root, tip
        # Mirrored local axes also keep the interpolation between stroke keys symmetric.
        bone.align_roll(Vector((0, 0, 1)))
        bone.parent = data.edit_bones["Cranium"]
    bpy.ops.object.mode_set(mode="OBJECT")
    rig.data.display_type = "STICK"
    rig["scale_basis"] = "Snout to tail = 1 relative unit. Single side photograph."
    return rig


def bind(obj, rig, station=None, joint=None, span=None):
    obj.parent = rig
    m = obj.modifiers.new("Swim deformation", "ARMATURE")
    m.object = rig
    if station is None:
        group = obj.vertex_groups.new(name="Cranium")
        group.add(list(range(len(obj.data.vertices))), 1, "REPLACE")
        return
    anchors = [s[2] for s in SPINE]
    groups = [obj.vertex_groups.new(name=s[0]) for s in SPINE]
    if joint:
        fin_group = obj.vertex_groups.new(name=joint[0])
        fin_weight = smoothstep(0, 0.49, span)
    for i, x in enumerate(station):
        right = bisect_right(anchors, x)
        remaining = 1 - float(fin_weight[i]) if joint else 1
        if remaining > 0:
            if right == 0 or right == len(anchors):
                groups[0 if right == 0 else -1].add([i], remaining, "REPLACE")
            else:
                w = (x - anchors[right - 1]) / (anchors[right] - anchors[right - 1])
                w = w * w * (3 - 2 * w)
                groups[right - 1].add([i], (1 - w) * remaining, "REPLACE")
                groups[right].add([i], w * remaining, "REPLACE")
        if joint and fin_weight[i] > 0:
            fin_group.add([i], float(fin_weight[i]), "REPLACE")


def animate(rig):
    scene = bpy.context.scene
    scene.frame_start, scene.frame_end = 1, 73
    scene.render.fps = 24
    inv = {b.name: b.bone.matrix_local.to_quaternion().inverted() for b in rig.pose.bones}
    up = Vector((0, 0, 1))
    forward = Vector((1, 0, 0))

    def key_pose(frame, spine_angles, sweep, lift):
        for (name, _, _, _), yaw in zip(SPINE[1:], spine_angles):
            b = rig.pose.bones[name]
            b.rotation_quaternion = Quaternion(inv[name] @ up, yaw)
            b.keyframe_insert("rotation_quaternion", frame=frame, group=name)
        for side, name in ((1, "Pectoral.L"), (-1, "Pectoral.R")):
            b = rig.pose.bones[name]
            b.rotation_quaternion = Quaternion(inv[name] @ up, side * sweep) @ Quaternion(
                inv[name] @ forward, side * lift
            )
            b.keyframe_insert("rotation_quaternion", frame=frame, group=name)

    for frame in range(1, 74, 2):
        phase = 0 if frame in (1, 73) else math.tau * (frame - 1) / 72
        shift = math.sin(phase) ** 2
        angles = [math.radians(degrees) * math.sin(phase - 0.15 * i * shift)
                  for i, (_, _, _, degrees) in enumerate(SPINE[1:], 1)]
        key_pose(frame, angles, 0.092 * math.sin(phase + 0.29 * shift),
                 0.11 * math.sin(phase - 0.48 * shift))

    animation = rig.animation_data
    gentle = animation.action
    gentle.name = "Snakehead | Gentle swim"
    gentle.use_cyclic = True
    gentle_slot = animation.action_slot
    animation.action = None

    for frame in range(1, 98, 2):
        cycle = math.tau * ((frame - 1) % 96) / 96
        effort = float(smoothstep(0.035, 0.72, (1 - math.cos(cycle)) / 2))
        beat = 3 * cycle - 0.46 * math.sin(cycle)
        # Target the tangent of each body section. The joint stores the turn
        # relative to its parent, so the tail lags the shoulder without winding up.
        angles = []
        previous = 0
        for i in range(1, len(SPINE)):
            along = i / (len(SPINE) - 1)
            yaw = math.radians(34) * along ** 1.5 * effort * math.sin(beat - 3.7 * along)
            angles.append(yaw - previous)
            previous = yaw
        sweep = (0.13 - 0.06 * effort) * math.sin(2 * cycle)
        lift = 0.055 * math.sin(2 * cycle - 0.30 * math.sin(cycle))
        key_pose(frame, angles, sweep, lift)

    cruise = animation.action
    cruise.name = "Snakehead | Slow cruise"
    cruise.use_cyclic = True
    track = animation.nla_tracks.new()
    track.name = cruise.name
    strip = track.strips.new(cruise.name, 1, cruise)
    strip.action_slot = animation.action_slot
    track.mute = True
    animation.action = gentle
    animation.action_slot = gentle_slot
    scene.frame_set(1)


def studio():
    scene = bpy.context.scene
    stage = bpy.data.collections.new("Studio | photo-matched orthographic camera")
    scene.collection.children.link(stage)
    cam = bpy.data.cameras.new("Registered side")
    cam.type = "ORTHO"
    cam.ortho_scale = 1700 / LENGTH
    obj = bpy.data.objects.new(cam.name, cam)
    stage.objects.link(obj)
    obj.location = (0, 1.45, 0)
    obj.rotation_euler = Vector((0, -1, 0)).to_track_quat("-Z", "Y").to_euler()
    scene.camera = obj
    ref = bpy.data.images.load(str(HERE / "references/side.jpg"))
    ref.pack()
    ref.filepath = "//references/side.jpg"
    plate = cam.background_images.new()
    plate.image = ref
    plate.alpha = 0.35
    plate.display_depth = "FRONT"
    cam.show_background_images = False
    world = bpy.data.worlds.new("Soft gray daylight")
    scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (0.43, 0.54, 0.61, 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.66
    for name, location, energy, size, tint in (
        ("Softbox", (0.35, 0.92, 1.15), 24, 1.3, (1, 0.965, 0.94)),
        ("Silver fill", (-0.68, 1.20, 0.1), 12, 1.6, (0.89, 0.95, 1)),
        ("Dorsal rim", (-0.25, -0.75, 0.9), 21, 1.1, (0.84, 0.94, 1)),
    ):
        data = bpy.data.lights.new(name, "AREA")
        data.energy, data.size, data.color = energy, size, tint
        light = bpy.data.objects.new(name, data)
        stage.objects.link(light)
        light.location = location
        light.rotation_euler = (-Vector(location)).to_track_quat("-Z", "Y").to_euler()
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x, scene.render.resolution_y = 1700, 600
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.view_settings.exposure = 0.32
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == "VIEW_3D":
                space = area.spaces.active
                space.overlay.show_overlays = False
                space.shading.type = "MATERIAL"
                space.region_3d.view_perspective = "ORTHO"
                space.region_3d.view_distance = 1.22
                space.region_3d.view_rotation = obj.rotation_euler.to_quaternion()
                space.clip_start = 0.001


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    skin, finmat, eyemat, nosemat, dark = materials()
    trunk = body(skin)
    fins = [fin(n, finmat) for n in ("dorsal", "anal", "caudal")]
    fins.extend(fin("pectoral", finmat, s) for s in (1, -1))
    face = [
        item
        for side in (1, -1)
        for item in (eye(side, eyemat), naris(side, nosemat, dark), gape(side, dark))
    ]
    rig = armature([joint for _, _, joint, _ in fins if joint])
    bind(trunk, rig, [850 - v.co.x * LENGTH for v in trunk.data.vertices])
    for obj, station, joint, span in fins:
        bind(obj, rig, station, joint, span)
    for obj in face:
        bind(obj, rig)
    animate(rig)
    studio()
    bpy.ops.object.select_all(action="DESELECT")
    for obj in [rig, trunk, *[f[0] for f in fins], *face]:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.export_scene.gltf(
        filepath=str(HERE / "snakehead.glb"),
        export_format="GLB",
        use_selection=True,
        export_yup=True,
        export_tangents=True,
        export_animations=True,
        export_animation_mode="ACTIONS",
        export_frame_range=False,
        export_anim_slide_to_zero=True,
    )
    bpy.ops.object.select_all(action="DESELECT")
    bpy.context.view_layer.objects.active = trunk
    bpy.ops.wm.save_as_mainfile(
        filepath=str(HERE / "snakehead.blend"), compress=True, relative_remap=False
    )


if __name__ == "__main__":
    main()
