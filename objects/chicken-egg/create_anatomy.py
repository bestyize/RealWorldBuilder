"""Make five independently movable parts from the published chicken egg."""

import math
import random
import struct
import sys
import tempfile
import zlib
from bisect import bisect_right
from pathlib import Path

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from create_model import LENGTH, PROFILE
from shell_material import srgb_to_linear


TAU = math.tau
SHELL_WALL = 0.00033
YOLK_CENTER = Vector((-.0014, .00035, .00055))
YOLK_RADII = Vector((.0163, .0158, .0148))


def pbr(name, srgb, roughness, *, alpha=1, coat=0, coat_rough=.19):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.use_backface_culling = True
    color = tuple(srgb_to_linear(v) for v in srgb)
    mat.diffuse_color = (*color, alpha)
    shader = mat.node_tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Alpha"].default_value = alpha
    shader.inputs["Metallic"].default_value = 0
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Coat Weight"].default_value = coat
    if coat:
        shader.inputs["Coat Roughness"].default_value = coat_rough
    if alpha < 1:
        mat.surface_render_method = 'BLENDED'
    return mat


def make_crack():
    # Angular spacing and tooth heights are irregular, but both halves evaluate
    # exactly the same closed fracture curve in the original local coordinates.
    rng = random.Random(57)
    steps = [rng.uniform(.58, 1.48) for _ in range(37)]
    total = sum(steps)
    knots = [0.]
    heights = []
    for step in steps:
        angle = knots[-1]
        heights.append(.00095 * math.sin(2 * angle + .37)
                       + .00056 * math.sin(5 * angle - 1.1)
                       + rng.uniform(-.00165, .00165))
        knots.append(knots[-1] + TAU * step / total)
    knots[-1] = TAU
    heights.append(heights[0])

    def fracture(angle):
        angle %= TAU
        index = bisect_right(knots, angle) - 1
        mix = (angle - knots[index]) / (knots[index + 1] - knots[index])
        return -.00040 + (1 - mix) * heights[index] + mix * heights[index + 1]

    return fracture


def center_part(obj, source_matrix):
    corners = [v.co for v in obj.data.vertices]
    center = Vector([.5 * (min(p[k] for p in corners) + max(p[k] for p in corners))
                     for k in range(3)])
    obj.data.transform(Matrix.Translation(-center))
    obj.matrix_world = source_matrix @ Matrix.Translation(center)


def shell_half(name, original, materials, fracture, *, blunt):
    bm = bmesh.new()
    bm.from_mesh(original)
    for vertex in bm.verts:
        vertex.co.x -= fracture(math.atan2(vertex.co.y, -vertex.co.z))
    bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces),
                           dist=1e-9, plane_co=(0., 0., 0.), plane_no=(1., 0., 0.),
                           clear_inner=not blunt, clear_outer=blunt)
    for vertex in bm.verts:
        vertex.co.x += fracture(math.atan2(vertex.co.y, -vertex.co.z))
    for edge in bm.edges:
        if edge.is_boundary:
            edge.smooth = False
    bm.normal_update()
    mesh = bpy.data.meshes.new(name + " • fractured surface")
    bm.to_mesh(mesh)
    bm.free()
    for material in materials:
        mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    wall = obj.modifiers.new("Calcified wall · 0.33 mm", 'SOLIDIFY')
    wall.thickness = SHELL_WALL
    wall.offset = -1
    wall.use_even_offset = True
    wall.use_quality_normals = True
    wall.material_offset = 1
    wall.material_offset_rim = 2
    # A bisected quad can have five sides. Triangulate only those faces so
    # glTF can carry the original shell's tangent-space pores across the cut.
    cut_faces = obj.modifiers.new("Triangulate fracture polygons", 'TRIANGULATE')
    cut_faces.min_vertices = 5
    return obj


class Skin:
    """Build closed, outward-wound organic surfaces with shared vertices at the poles."""

    def __init__(self):
        self.points = []
        self.faces = []
        self.materials = []

    def surface(self, fn, steps, sectors, material=0, *, closed_tip=True, reverse=False):
        rows = []
        for i in range(steps + 1):
            is_pole = i == 0 or (closed_tip and i == steps)
            count = 1 if is_pole else sectors
            ring = []
            for j in range(count):
                ring.append(len(self.points))
                self.points.append(tuple(fn(i / steps, TAU * j / sectors)))
            rows.append(ring)

        for first, second in zip(rows, rows[1:]):
            for j in range(sectors):
                k = (j + 1) % sectors
                if len(first) == 1:
                    indices = (first[0], second[k], second[j])
                elif len(second) == 1:
                    indices = (first[j], first[k], second[0])
                else:
                    indices = (first[j], first[k], second[k], second[j])
                self.faces.append(indices[::-1] if reverse else indices)
                self.materials.append(material)

    def object(self, name, mats):
        mesh = bpy.data.meshes.new(name + " • editable surface")
        mesh.from_pydata(self.points, [], self.faces)
        for mat in mats:
            mesh.materials.append(mat)
        for face, index in zip(mesh.polygons, self.materials):
            face.material_index = index
            face.use_smooth = True
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj


def radial_profile(angle):
    s = -math.cos(angle)
    a, b, c, d = PROFILE
    return LENGTH / 2 * math.sin(angle) * (a + s * (b + s * (c + s * d)))


def at_radius(x, radius, longitude):
    return Vector((x, radius * math.sin(longitude), -radius * math.cos(longitude)))


def membrane_point(u, phi):
    # A section of the inner membrane over the air cell. One side curls away
    # from the rigid shell; fine radial wrinkles gather toward the peeled lip.
    extent = (.90 + .13 * math.cos(phi - .38) + .095 * math.sin(3 * phi + 1.4)
              + .047 * math.sin(6 * phi - .68) + .025 * math.sin(11 * phi + .19))
    t = u * extent
    radius = radial_profile(t)
    x = -LENGTH / 2 * math.cos(t)
    dr = (radial_profile(t + .0001) - radial_profile(t - .0001)) / .0002
    outward = at_radius(-dr, LENGTH / 2 * math.sin(t), phi).normalized()
    edge = max(0., (u - .55) / .45)
    flap = math.exp(2.4 * (math.cos(phi + .57) - 1))
    wrinkle = math.sin(12 * phi + 6 * u) + .48 * math.sin(19 * phi - 4 * u)
    inset = .00074 + .00205 * edge**2 * flap + .00015 * u**2.3 * wrinkle
    return at_radius(x, radius, phi) - outward * inset


def packed_png(name, pixels, color_space):
    """Keep the procedural film swatches fully embedded in both deliverables."""
    height, width, channels = pixels.shape
    filtered = pixels.copy()
    filtered[:, 1:] -= pixels[:, :-1]
    rows = b"".join(b"\x01" + row.tobytes() for row in filtered)

    def chunk(key, blob):
        return struct.pack(">I", len(blob)) + key + blob + struct.pack(">I", zlib.crc32(key + blob))

    header = struct.pack(">IIBBBBB", width, height, 8, 6 if channels == 4 else 2, 0, 0, 0)
    data = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(rows, 8))
            + chunk(b"IEND", b""))
    with tempfile.TemporaryDirectory() as scratch:
        path = Path(scratch) / name
        path.write_bytes(data)
        image = bpy.data.images.load(str(path))
        image.colorspace_settings.name = color_space
        image.pack()
        image.filepath = "//" + name
    return image


def texture_membrane(obj, material):
    # Smoothly crossing fibres vary the transmission of this thin sheet.
    # Sample in the transverse plane so the network stays fine at the blunt pole.
    mesh = obj.data
    uv = mesh.uv_layers.new(name="Membrane fibres")
    for loop in mesh.loops:
        point = mesh.vertices[loop.vertex_index].co
        uv.uv[loop.index].vector = (.5 + point.y / .022, .5 + point.z / .022)
    size = 512
    fy = np.fft.fftfreq(size)[:, None] * size
    fx = np.fft.rfftfreq(size)[None, :] * size
    rng = np.random.default_rng(4729)
    fibres = np.zeros((size, size), dtype=np.float32)
    for angle, length, weight in ((.42, 3.3, .53), (-.70, 4.5, .39), (1.32, 6.8, .29)):
        along = fx * math.cos(angle) + fy * math.sin(angle)
        across = -fx * math.sin(angle) + fy * math.cos(angle)
        envelope = np.exp(-.5 * ((along / length)**2 + (across / 52)**2))
        random_spectrum = np.fft.rfft2(rng.normal(size=(size, size)))
        strand = np.fft.irfft2(random_spectrum * envelope, s=(size, size))
        strand = np.clip((strand / strand.std() - .31) / 1.40, 0, 1)
        fibres += weight * strand * strand
    # Flex the network as a sheet instead of leaving perfectly straight strands.
    y, x = np.mgrid[:size, :size]
    warp_x = 5.4 * np.sin(TAU * y / size + .6 * np.sin(2 * TAU * x / size))
    warp_y = 4.1 * np.sin(2 * TAU * x / size + .45 * np.cos(TAU * y / size))
    sx, sy = x + warp_x, y + warp_y
    ix, iy = np.floor(sx).astype(int), np.floor(sy).astype(int)
    tx, ty = sx - ix, sy - iy
    low = fibres[iy % size, ix % size] * (1 - tx) + fibres[iy % size, (ix + 1) % size] * tx
    high = fibres[(iy + 1) % size, ix % size] * (1 - tx) + fibres[(iy + 1) % size, (ix + 1) % size] * tx
    fibres = low * (1 - ty) + high * ty
    fibres = np.minimum(fibres, 1)
    rgba = np.empty((size, size, 4), dtype=np.uint8)
    for k, (base, change) in enumerate(((241, 13), (233, 19), (215, 29), (51, 151))):
        rgba[:, :, k] = np.rint(base + change * fibres)
    dx = np.roll(fibres, -1, axis=1) - np.roll(fibres, 1, axis=1)
    dy = np.roll(fibres, -1, axis=0) - np.roll(fibres, 1, axis=0)
    normal = np.stack((-.18 * dx, .18 * dy, np.ones_like(dx)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal = np.rint((normal * .5 + .5) * 255).astype(np.uint8)
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = nodes.get("Principled BSDF")
    tint = nodes.new("ShaderNodeTexImage")
    tint.image = packed_png("Membrane-fibres.png", rgba, "sRGB")
    tint.location = (-570, 220)
    links.new(tint.outputs["Color"], shader.inputs["Base Color"])
    links.new(tint.outputs["Alpha"], shader.inputs["Alpha"])
    relief = nodes.new("ShaderNodeTexImage")
    relief.image = packed_png("Membrane-relief.png", normal, "Non-Color")
    relief.location = (-570, -60)
    bump = nodes.new("ShaderNodeNormalMap")
    bump.location = (-275, -70)
    links.new(relief.outputs["Color"], bump.inputs["Color"])
    links.new(bump.outputs["Normal"], shader.inputs["Normal"])


def albumen_point(u, phi):
    t = math.pi * u
    s = math.sin(t)
    along = (1 - math.cos(t)) / 2
    # A small air pocket at the broad end, and the uneven outer white just
    # within the shell. The angular terms vanish smoothly at both ends.
    x = -LENGTH / 2 * math.cos(t) + .0045 * (1 - along)**5 - .0011 * along**6
    folds = (.025 * math.sin(3 * phi + 3.6 * t) + .017 * math.cos(5 * phi - 2.1 * t)
             + .011 * math.sin(8 * phi + 4.2 * t))
    radius = radial_profile(t) * (.916 + s * s * folds)
    # Soft folds in the viscous surface catch a moving strip of window light.
    fold = math.exp(22 * (math.cos(phi + .24 - .85 * t) - 1))
    radius -= .00054 * s * s * fold
    peeled_corner = math.exp(-((along - .253) / .115)**2 + 3.5 * (math.cos(phi + .45) - 1))
    radius -= .0021 * s * peeled_corner
    crease = math.exp(-((along - .193) / .072)**2 + 4 * (math.cos(phi + .98) - 1))
    radius -= .00053 * s * crease
    point = at_radius(x, radius, phi)
    point.y += .00051 * s * s * math.sin(2 * t)
    point.z -= .00048 * s * s * (.65 + .35 * math.cos(t))
    return point


def yolk_point(u, phi, clearance=0.):
    t = math.pi * u
    unit = at_radius(-math.cos(t), math.sin(t), phi)
    variation = 1 + math.sin(t)**2 * (.008 * math.sin(2 * phi + .6)
                                       + .004 * math.cos(3 * phi - 1.2 * t))
    return YOLK_CENTER + Vector([unit[k] * (YOLK_RADII[k] + clearance) * variation
                                 for k in range(3)])


def chalaza_point(u, phi, side, phase):
    # Tapered strands twist together near either pole of the yolk.
    length = .0059 if side == -1 else .0077
    start = YOLK_CENTER.x + side * (YOLK_RADII.x + .00019)
    envelope = math.sin(math.pi * u)
    turn = (.82 if side == -1 else 1.13) * TAU * u + phase
    center = Vector((start + side * length * u,
                     YOLK_CENTER.y + side * .00125 * u + .00031 * envelope * math.cos(turn),
                     YOLK_CENTER.z + .00125 * math.sin(math.pi * u - .08)
                     - side * .00064 * u + .00031 * envelope * math.sin(turn)))
    radius = (.00039 - .00022 * u) * envelope**.72
    return center + at_radius(0., radius, phi)


def add_yolk():
    mat = pbr("Yolk · golden vitelline surface", (.96, .665, .14), .29, coat=.26, coat_rough=.18)
    skin = Skin()
    skin.surface(yolk_point, 64, 104)
    obj = skin.object("Yolk", [mat])
    pigment = obj.data.color_attributes.new("Yolk pigment", 'FLOAT_COLOR', 'POINT')
    disc_axis = Vector((-.18, -.50, .847)).normalized()
    for index, vertex in enumerate(obj.data.vertices):
        direction = (vertex.co - YOLK_CENTER).normalized()
        disc = math.exp(-((1 - direction.dot(disc_axis)) / .0044)**2)
        swirl = .5 + .5 * math.sin(4 * direction.x + 5 * direction.y + 2 * direction.z)
        srgb = (.962 + .009 * swirl + .016 * disc,
                .652 + .020 * swirl + .158 * disc,
                .129 + .017 * swirl + .294 * disc)
        pigment.data[index].color = tuple(srgb_to_linear(channel) for channel in srgb) + (1,)
    color = mat.node_tree.nodes.new("ShaderNodeVertexColor")
    color.layer_name = pigment.name
    color.label = "Yolk pigment and germinal disc"
    color.location = (-270, 220)
    shader = mat.node_tree.nodes.get("Principled BSDF")
    mat.node_tree.links.new(color.outputs["Color"], shader.inputs["Base Color"])
    return obj


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.length_unit = 'MILLIMETERS'
    # Use the evaluated production mesh, UVs and packed material. This retains
    # the exact outline and rest pose of chicken-egg.glb across the two shells.
    with bpy.data.libraries.load(str(HERE / "chicken-egg.blend")) as (library, imported):
        imported.objects = [next(name for name in library.objects if name.startswith("Chicken egg •"))]
    source = imported.objects[0]
    scene.collection.objects.link(source)
    bpy.context.view_layer.update()
    source_matrix = source.matrix_world.copy()
    evaluated = source.evaluated_get(bpy.context.evaluated_depsgraph_get())
    outer_mesh = bpy.data.meshes.new_from_object(evaluated)
    fracture = make_crack()
    exterior = source.data.materials[0]
    lining = pbr("Shell · warm mineral interior", (.959, .877, .823), .63)
    edge = pbr("Shell · chalk fracture", (.971, .916, .843), .74)
    shell_mats = [exterior, lining, edge]
    parts = [shell_half("ShellBlunt", outer_mesh, shell_mats, fracture, blunt=True),
             shell_half("ShellTip", outer_mesh, shell_mats, fracture, blunt=False)]
    bpy.data.meshes.remove(outer_mesh)
    bpy.data.objects.remove(source, do_unlink=True)

    film = pbr("Membrane · pearly inner film", (.948, .918, .849), .42,
               alpha=.37, coat=.18, coat_rough=.24)
    membrane = Skin()
    membrane.surface(membrane_point, 32, 104, closed_tip=False)
    lining_obj = membrane.object("Membrane", [film])
    texture_membrane(lining_obj, film)
    thickness = lining_obj.modifiers.new("Membrane · 0.07 mm", 'SOLIDIFY')
    thickness.thickness = .000070
    thickness.offset = -1
    parts.append(lining_obj)

    white = pbr("Albumen · moist outer white", (.905, .919, .833), .097,
                alpha=.23, coat=.94, coat_rough=.065)
    wet_shader = white.node_tree.nodes.get("Principled BSDF")
    wet_shader.inputs["IOR"].default_value = 1.48
    cavity = pbr("Albumen · inner liquid interface", (.928, .923, .847), .31,
                 alpha=.019, coat=.035, coat_rough=.22)
    strands = pbr("Albumen · chalazae", (.950, .941, .866), .29, alpha=.46, coat=.17)
    liquid = Skin()
    liquid.surface(albumen_point, 56, 96)
    liquid.surface(lambda u, phi: yolk_point(u, phi, .00019), 36, 72, 1, reverse=True)
    for side in (-1, 1):
        for phase in (.35, math.pi + .35):
            liquid.surface(lambda u, p: chalaza_point(u, p, side, phase),
                           25, 9, 2, reverse=(side == -1))
    parts.append(liquid.object("Albumen", [white, cavity, strands]))
    parts.append(add_yolk())

    for obj in parts:
        center_part(obj, source_matrix)
        obj.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.context.view_layer.update()
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                space = area.spaces.active
                space.clip_start = .0001
                space.clip_end = 15
                space.shading.color_type = 'MATERIAL'
                space.region_3d.view_distance = .095
                space.region_3d.view_location = source_matrix.translation
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / "anatomy.blend"), compress=True)
    bpy.ops.export_scene.gltf(filepath=str(HERE / "anatomy.glb"), export_format='GLB',
                             use_selection=True, export_apply=True, export_yup=True,
                             export_tangents=True, export_cameras=False, export_lights=False)


if __name__ == "__main__":
    build()
