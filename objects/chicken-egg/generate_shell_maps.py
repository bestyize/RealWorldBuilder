"""Rebuild the eggshell PNGs with Blender in background mode."""

from pathlib import Path

import bpy
import numpy as np


OUTPUT = Path(__file__).resolve().parent / "textures"


def sample_shell(width, height):
    """Sample a 58 mm egg in surface coordinates. Blender image rows start at v=0."""
    latitude = np.pi * (np.arange(height, dtype=np.float32) + 0.5)[:, None] / height
    longitude = 2 * np.pi * (np.arange(width, dtype=np.float32) + 0.5) / width
    sine, cosine = np.sin(latitude), np.cos(latitude)
    radius = 22 * sine * (1 + 0.14 * cosine)
    points = np.empty((height, width, 3), dtype=np.float32)
    points[:, :, 0] = -29 * cosine
    points[:, :, 1] = radius * np.cos(longitude)
    points[:, :, 2] = radius * np.sin(longitude)
    radius_derivative = 22 * (cosine + 0.14 * np.cos(2 * latitude))
    step_u = 2 * np.pi * radius / width
    step_v = np.pi * np.hypot(29 * sine, radius_derivative) / height
    return points, step_u, step_v, sine


def noise_3d(points, cell_mm, seed):
    """A smooth random field in millimetres, continuous across the UV seam."""
    rng = np.random.default_rng(seed)
    rotation, _ = np.linalg.qr(rng.normal(size=(3, 3)))
    sample = (points @ rotation.astype(np.float32)) / cell_mm
    origin = np.floor(sample).astype(np.int32)
    fraction = sample - origin.astype(np.float32)
    fade = fraction * fraction * (3 - 2 * fraction)
    lattice = rng.standard_normal((64, 64, 64), dtype=np.float32)
    result = np.zeros(points.shape[:2], dtype=np.float32)
    for i, j, k in np.ndindex(2, 2, 2):
        x = (origin[:, :, 0] + i) % 64
        y = (origin[:, :, 1] + j) % 64
        z = (origin[:, :, 2] + k) % 64
        wx = fade[:, :, 0] if i else 1 - fade[:, :, 0]
        wy = fade[:, :, 1] if j else 1 - fade[:, :, 1]
        wz = fade[:, :, 2] if k else 1 - fade[:, :, 2]
        result += wx * wy * wz * lattice[x, y, z]
    return result


def write_rgb(name, rgb):
    height, width = rgb.shape[:2]
    pixels = np.ones((height, width, 4), dtype=np.float32)
    pixels[:, :, :3] = np.clip(rgb, 0, 1)
    image = bpy.data.images.new(name, width, height, alpha=False, is_data=True)
    image.pixels.foreach_set(pixels.ravel())
    image.filepath_raw = str(OUTPUT / name)
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)


def make_maps():
    OUTPUT.mkdir(exist_ok=True)
    surface, step_u, step_v, sine = sample_shell(1536, 768)
    height_mm = 0.0043 * noise_3d(surface, 0.26, 714)
    height_mm += 0.0024 * noise_3d(surface, 0.15, 154)
    pores = np.clip((noise_3d(surface, 0.40, 711) - 0.78) / 0.65, 0, 1)
    height_mm -= 0.011 * pores * pores * (3 - 2 * pores)

    # Slopes are taken in real surface distance. This keeps the grain round near
    # the ends instead of squeezing a 2D texture around each tip.
    du = (np.roll(height_mm, -1, axis=1) - np.roll(height_mm, 1, axis=1)) / (2 * step_u)
    dv = np.gradient(height_mm, axis=0) / step_v
    polar_fade = np.clip(sine / 0.035, 0, 1)
    normals = np.stack((-du * polar_fade, -dv * polar_fade, np.ones_like(du)), axis=-1)
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    write_rgb("shell-normal.png", normals * 0.5 + 0.5)

    surface, *_ = sample_shell(512, 256)
    roughness = 0.47 + 0.012 * noise_3d(surface, 1.8, 83) + 0.006 * noise_3d(surface, 0.6, 113)
    orm = np.stack((np.ones_like(roughness), roughness, np.zeros_like(roughness)), axis=-1)
    write_rgb("shell-orm.png", orm)


if __name__ == "__main__":
    make_maps()
