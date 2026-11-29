"""Bake world-space tabletop illumination from the GLB and its reference photograph.

The visible table constrains irradiance. Areas concealed by the egg retain a
soft shadow projected by the mesh. The output stores sqrt(linear transmission).
"""

import json
import struct
from pathlib import Path

import cv2
import numpy as np


HERE = Path(__file__).resolve().parent
LENGTH, SPAN, SIZE = .058, .290, 1024
PIXEL_SIZE = LENGTH / 830.764


def read_egg():
    data = (HERE / "chicken-egg.glb").read_bytes()
    chunk_size = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20:20 + chunk_size])
    node = gltf["nodes"][0]
    primitive = gltf["meshes"][node["mesh"]]["primitives"][0]
    accessor = gltf["accessors"][primitive["attributes"]["POSITION"]]
    view = gltf["bufferViews"][accessor["bufferView"]]
    offset = 28 + chunk_size + view.get("byteOffset", 0) + accessor.get("byteOffset", 0)
    vertices = np.ndarray((accessor["count"], 3), dtype="<f4", buffer=data, offset=offset,
                          strides=(view.get("byteStride", 12), 4))
    axis, w = np.asarray(node["rotation"][:3]), node["rotation"][3]
    center = np.asarray(node["translation"])
    rotated = vertices + 2 * np.cross(axis, np.cross(axis, vertices) + w * vertices)
    return (rotated + center).astype("float32"), center


def mesh_shadow(vertices):
    # Window, broad wall return and cosine-weighted illumination from the room.
    count = 384
    radius = np.sqrt((np.arange(count) + .5) / count)
    angle = np.arange(count) * (np.pi * (3 - np.sqrt(5)))
    disk = np.column_stack((np.cos(angle), np.sin(angle)))
    gaussian = disk * np.sqrt(-2 * np.log1p(-radius**2))[:, None]
    sky = disk * (radius / np.sqrt(1 - radius**2))[:, None]
    sources = [
        ([-1.60, -.77] + gaussian * [.72, .64], .39),
        ([-1.50, 1.30] + gaussian * [1.01, .80], .46),
        (sky, .15),
    ]
    occupied = np.zeros((SIZE, SIZE), np.float32)
    mask = np.zeros((SIZE, SIZE), np.uint8)
    sample = vertices[::7]
    for slopes, weight in sources:
        for direction in slopes:
            projected = sample[:, [0, 2]] - sample[:, 1:2] * direction
            outline = cv2.convexHull(np.float32((.5 + projected / SPAN) * SIZE - .5))
            mask.fill(0)
            cv2.fillConvexPoly(mask, np.int32(np.rint(8 * outline)), 255, cv2.LINE_AA, shift=3)
            occupied += mask * (weight / (count * 255))
    opening = np.maximum(.004, 1 - occupied)
    return opening[..., None] ** np.array([1.54, 1.67, 1.77], dtype=np.float32)


def unobstructed(x, z):
    # Linear-light color of the unshadowed grey tabletop, fitted outside the penumbra.
    return (np.array([.362, .320, .276])
            - np.tanh(x[..., None] * .84) * [.025, .024, .022]
            + np.tanh(z[..., None] * .76) * [.018, .021, .027]
            + np.tanh(z[..., None] * .55) ** 2 * [.001, .003, .005])


def project_to_reference(xyz, center):
    elevation, azimuth = np.radians([13, 2.7])
    right = np.array([np.cos(azimuth), 0, -np.sin(azimuth)])
    up = np.array([-np.sin(azimuth) * np.sin(elevation), np.cos(elevation),
                   -np.cos(azimuth) * np.sin(elevation)])
    return np.float32(np.stack((715.67 + (xyz - center) @ right / PIXEL_SIZE,
                                490.83 - (xyz - center) @ up / PIXEL_SIZE), axis=-1))


def bake():
    vertices, center = read_egg()
    prior = mesh_shadow(vertices)
    image = cv2.cvtColor(cv2.imread(str(HERE / "references/clean-egg.png")), cv2.COLOR_BGR2RGB)
    srgb = image.astype(np.float32) / 255
    linear = np.where(srgb < .04045, srgb / 12.92, ((srgb + .055) / 1.055) ** 2.4)

    # A safety margin around the mesh silhouette excludes shell pixels and antialiasing.
    visible = np.ones(image.shape[:2], np.float32)
    outline = cv2.convexHull(project_to_reference(vertices, center))
    cv2.fillConvexPoly(visible, np.int32(np.rint(outline)), 0)
    visible = cv2.erode(visible, np.ones((9, 9), np.uint8))
    positions = ((np.arange(SIZE) + .5) / SIZE - .5) * SPAN
    x, z = np.meshgrid(positions, positions)
    coord = project_to_reference(np.stack((x, np.zeros_like(x), z), axis=-1), center)
    observed = cv2.remap(linear, coord, None, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    confidence = cv2.remap(visible, coord, None, cv2.INTER_LINEAR)
    relative = observed / unobstructed(x / LENGTH, z / LENGTH)
    delta = np.log(np.clip(relative, .004, 1.12)) - np.log(prior)

    # Correct only low-frequency illumination. Extend the correction smoothly under
    # the silhouette, where the independent visibility estimate still sets the contact.
    correction = np.zeros_like(prior)
    for radius_mm in (9, 3, .70):
        sigma = radius_mm * .001 * SIZE / SPAN
        numerator = cv2.GaussianBlur((delta - correction) * confidence[..., None], (0, 0), sigma)
        support = cv2.GaussianBlur(confidence, (0, 0), sigma)
        correction += numerator / (.12 + support[..., None])
    # Even a perfectly exposed source has finite framing. Ease its contribution
    # over physical tabletop distance so its rectangular footprint cannot survive
    # when the table is viewed from another side. Fully lit areas use the bare table.
    inside = ((coord[..., 0] >= 0) & (coord[..., 0] < image.shape[1] - 1)
              & (coord[..., 1] >= 0) & (coord[..., 1] < image.shape[0] - 1)).astype(np.uint8)
    edge_mm = cv2.distanceTransform(inside, cv2.DIST_L2, 5) * (1000 * SPAN / SIZE)
    frame_weight = np.clip(edge_mm / 17, 0, 1)
    shadow_weight = np.clip((1 - prior.mean(axis=2) - .025) / .18, 0, 1)
    for weight in (frame_weight, shadow_weight):
        correction *= (weight * weight * (3 - 2 * weight))[..., None]
    distance = np.hypot(x, z) / LENGTH
    fade = np.clip((2.45 - distance) / .60, 0, 1)
    fade = fade * fade * (3 - 2 * fade)
    transmission = prior * np.exp(np.clip(correction, -1.7, 1.7) * fade[..., None])
    transmission = 1 - (1 - np.clip(transmission, 0, 1)) * fade[..., None]
    encoded = np.uint8(np.rint(255 * np.sqrt(transmission)))
    path = HERE / "textures/tabletop-light.jpg"
    if not cv2.imwrite(str(path), cv2.cvtColor(encoded, cv2.COLOR_RGB2BGR),
                       [cv2.IMWRITE_JPEG_QUALITY, 97]):
        raise OSError(f"Could not save {path}")


if __name__ == "__main__":
    bake()
