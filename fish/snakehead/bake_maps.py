"""Register the user's photograph, trace the fin rims and bake portable UV maps.

Run with Python, NumPy, Pillow, SciPy and OpenCV, then run build_model.py in Blender.
"""

import json

import cv2
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter

from anatomy import (
    ATLAS,
    EYE,
    HERE,
    MOUTH,
    SECTIONS,
    SIDE_CROP,
    TILES,
    half_width,
    membrane,
    ordinate,
    profile,
    smoothstep,
)

TEX = HERE / "textures"
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def sample(image, x, y):
    x, y = np.broadcast_arrays(x, y)
    return cv2.remap(
        image,
        x.astype(np.float32),
        y.astype(np.float32),
        cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_REPLICATE,
    )


def pixels(values):
    return np.uint8(np.clip(values * 255 + 0.5, 0, 255))


def mix(a, b, t):
    return a + (b - a) * t[..., None]


def trace_outlines(rgb):
    # The screenshot has an unobstructed outline on a slowly varying background.
    top = np.median(rgb[:17], axis=0)
    bottom = np.median(rgb[-17:], axis=0)
    v = np.linspace(0, 1, rgb.shape[0])[:, None, None]
    dist = np.linalg.norm(rgb - ((1 - v) * top + v * bottom), axis=2)
    labels = np.where(
        dist < 11,
        cv2.GC_BGD,
        np.where(dist < 26, cv2.GC_PR_BGD, np.where(dist < 90, cv2.GC_PR_FGD, cv2.GC_FGD)),
    ).astype("uint8")
    cv2.setRNGSeed(7)
    cv2.grabCut(rgb, labels, None, np.zeros((1, 65)), np.zeros((1, 65)), 4, cv2.GC_INIT_WITH_MASK)
    contours, _ = cv2.findContours(
        np.uint8((labels % 2) * 255), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE
    )
    border = max(contours, key=cv2.contourArea)[:, 0, :]
    traces = {}
    for name, start, through, end in (
        ("dorsal", (452, 146), (700, 40), (1296, 179)),
        ("anal", (695, 430), (1000, 565), (1299, 476)),
        ("caudal", (1296, 179), (1667, 328), (1299, 476)),
    ):
        first, via, last = [np.argmin(((border - p) ** 2).sum(axis=1)) for p in (start, through, end)]
        n = len(border)
        step = 1 if (via - first) % n < (last - first) % n else -1
        ids = (first + step * np.arange(1 + ((last - first) * step) % n)) % n
        traces[name] = cv2.approxPolyDP(border[ids], 0.70, False)[:, 0, :].tolist()
    (HERE / "references/fin-contours.json").write_text(json.dumps(traces, separators=(",", ":")) + "\n")


def uncovered_skin(photo):
    h, w = photo.shape[:2]
    y, x = np.mgrid[:h, :w].astype(np.float32)
    t = np.linspace(0, 1, 200)
    poly = np.concatenate(
        [
            membrane("pectoral", 0 * t, t),
            membrane("pectoral", t, t * 0 + 1),
            membrane("pectoral", 1 + 0 * t, 1 - t),
            membrane("pectoral", 1 - t, t * 0),
        ]
    )
    mask = cv2.fillPoly(np.zeros((h, w), np.float32), [poly.round().astype(np.int32)], 1)
    mask = gaussian_filter(cv2.dilate(mask, np.ones((19, 19), "uint8")), 3)
    donor_x = 849 + (x - 596) * 0.89 + 3 * np.sin(y * 0.047)
    top, bot, _ = np.moveaxis(profile(x[:1]), -1, 0)
    dtop, dbot, _ = np.moveaxis(profile(donor_x), -1, 0)
    donor_y = dtop + (dbot - dtop) * np.clip((y - top) / (bot - top), 0, 1)
    donor = sample(photo, donor_x, donor_y)
    grey = (donor @ LUMA)[..., None] * np.array([0.91, 1.01, 1.025])
    donor = mix(donor, grey, 0.78 * (1 - smoothstep(570, 790, x)))
    clean = mix(photo, donor, mask)
    cx, cy, rx, ry = EYE
    radius = np.hypot((x - cx) / rx, (y - cy) / ry)
    return mix(clean, sample(clean, x + 82, y + 4), 1 - smoothstep(0.84, 1.02, radius)).astype(
        "float32"
    )


def bake_skin(photo, top_plate):
    w, h = 2048, 1024
    x = np.linspace(SECTIONS[0, 0], SECTIONS[-1, 0], w)[None, :]
    angle = (np.arange(h)[:, None] + 0.5) / h * (2 * np.pi)
    surface_y = ordinate(x, angle)
    top, bot, _ = np.moveaxis(profile(x), -1, 0)
    inset = np.minimum(2.7, (bot - top) * 0.08)
    py = np.minimum(np.maximum(surface_y, top + inset), bot - inset)
    yn = (py - top) / (bot - top)
    back = (1 - smoothstep(0, 0.63, np.sin(angle).clip(0, 1))) * (np.sin(angle) < 0)
    flank = smoothstep(422, 595, x) * (1 - smoothstep(1225, 1338, x))
    # Small irregular differences on the inferred flank; paired organs stay registered.
    sx = x + 3.5 * back * flank * np.sin(x * 0.019 + 2 * angle)
    sy = py + 1.65 * back * flank * np.sin(x * 0.031 + angle)
    rgb = sample(uncovered_skin(photo), sx, sy)
    # Preserve dark pigment, while recovering the broad shadow beneath the operculum.
    gain = 1 + 0.23 * smoothstep(0.56, 0.96, yn) * (1 - smoothstep(0.06, 0.46, rgb @ LUMA))
    rgb *= gain[..., None]
    rgb += (0.025 * smoothstep(0.63, 0.97, yn))[..., None]

    # The overhead study contributes only to the narrow, unobserved crown.
    tx = np.interp(x, [32, 147, 280, 467, 800, 1180, 1339], [103, 251, 411, 566, 1020, 1524, 1722])
    centerline = np.interp(tx, [103, 300, 600, 1030, 1500, 1730], [364, 362, 359, 362, 362, 360])
    spread = np.interp(
        tx, [103, 150, 250, 400, 600, 1030, 1500, 1730], [3, 47, 87, 103, 98, 89, 61, 16]
    )
    breadth = half_width(x, surface_y) / np.maximum(profile(x)[..., 2], 1)
    signed = breadth * np.sign(np.sin(angle))
    ty = centerline + spread * signed * 0.95
    crown = sample(top_plate, tx, ty)
    # Reconstruct the narrow strip hidden below the dorsal sail in the top study.
    # Translate a neighboring patch without collapsing any transverse UV interval.
    donor = sample(top_plate, tx - 13, ty + 0.52 * spread)
    hidden = smoothstep(606, 685, tx) * (1 - smoothstep(0.14, 0.26, abs(signed)))
    crown = mix(crown, donor, hidden)
    rgb = mix(rgb, crown, smoothstep(0.72, 0.976, np.cos(angle)) * smoothstep(39, 73, x))
    # The ventral cap has a soft gray ground with fine individual scaled flecks.
    # The ventral margin meets a fin in the side view, so take the ground inboard.
    ground = gaussian_filter(sample(photo, x, top + (bot - top) * 0.82), (0, 24, 0))
    ground = np.clip(0.57 * ground + [0.145, 0.149, 0.145], 0, 1)
    donor_x = 861 + 0.29 * (x - 640)
    dt, db, _ = np.moveaxis(profile(donor_x), -1, 0)
    micro = sample(photo, donor_x, dt + (db - dt) * (0.84 + 0.085 * signed))
    micro -= gaussian_filter(micro, (3, 9, 0))
    belly = ground + 0.27 * micro
    rgb = mix(rgb, belly, 0.98 * smoothstep(0.73, 0.968, -np.cos(angle)))
    # Across the front of the closed lower lip, join both cheeks with a continuous
    # pink-gray chin. Its frontal color grades with height rather than left/right UV.
    mouth = np.asarray(MOUTH)
    below_lip = surface_y - np.interp(x, mouth[:, 0], mouth[:, 1])
    chin = mix(
        np.array([0.64, 0.54, 0.56]), np.array([0.30, 0.25, 0.25]), smoothstep(264, 314, surface_y)
    )
    chin = mix(chin, np.array([0.10, 0.12, 0.14]), smoothstep(295, 355, surface_y))
    facing = (1 - smoothstep(49, 151, x)) * (1 - 0.48 * abs(signed) ** 2)
    rgb = mix(rgb, chin, 0.92 * facing * smoothstep(-0.5, 7, below_lip))
    rgb = np.clip(rgb, 0, 1).astype("float32")

    Image.fromarray(pixels(rgb)).save(TEX / "scales.jpg", quality=96, subsampling=0)
    luminance = rgb @ LUMA
    relief = gaussian_filter(luminance, 0.9, mode=("wrap", "nearest")) - gaussian_filter(
        luminance, 4.0, mode=("wrap", "nearest")
    )
    dy, dx = np.gradient(relief)
    normal = unit_normal(-dx * 1.60, dy * 1.32)
    Image.fromarray(pixels(normal)).save(TEX / "scales-normal.png", optimize=True)
    rough = np.clip(0.62 - 0.20 * gaussian_filter(luminance, 1.6) + 0.11 * relief, 0.32, 0.70)
    Image.fromarray(pixels(rough)).resize((1024, 512), Image.Resampling.LANCZOS).save(
        TEX / "scales-roughness.png"
    )


def unit_normal(x, y):
    v = np.stack([x, y, np.ones_like(x)], axis=-1)
    return 0.5 + 0.5 * v / np.linalg.norm(v, axis=-1, keepdims=True)


def bake_fins(photo):
    size = (ATLAS[1], ATLAS[0])
    color = np.zeros((*size, 4), np.uint8)
    normal = np.full((*size, 3), [128, 128, 255], np.uint8)
    for name, (left, top, w, h) in TILES.items():
        t = np.linspace(0, 1, w)[None, :]
        s = np.linspace(0, 1, h)[:, None]
        # The border follows the scallops. Sample just inside antialiased edge pixels.
        p = membrane(name, 0.0015 + 0.997 * t, 0.008 + s * (0.978 if name == "pectoral" else 0.983))
        rgb = sample(photo, p[..., 0], p[..., 1])
        lum = rgb @ LUMA
        # The thick black rays stay dense; the illuminated membrane transmits some background.
        alpha = 0.995 - (0.045 + 0.065 * s) * smoothstep(0.12, 0.67, lum)
        if name == "pectoral":
            alpha = 0.994 - 0.12 * s * s * smoothstep(0.16, 0.75, lum)
        rgb = np.clip(rgb * (1.045 - 0.085 * smoothstep(0.52, 0.98, lum))[..., None] + 0.007, 0, 1)
        rgba = pixels(np.dstack([rgb, alpha]))
        relief = gaussian_filter(lum, 0.9) - gaussian_filter(lum, 5.5)
        dy, dx = np.gradient(relief)
        nrm = pixels(unit_normal(-dx * 2.0, dy * 1.3))
        # Dilation in the UV gutter avoids fringe colors in the lower mip levels.
        for canvas, patch in ((color, rgba), (normal, nrm)):
            g = 6
            canvas[top - g : top + h + g, left - g : left + w + g] = np.pad(
                patch, ((g, g), (g, g), (0, 0)), mode="edge"
            )
    Image.fromarray(color).save(TEX / "fins.png", optimize=True)
    Image.fromarray(normal).save(TEX / "fins-normal.png", optimize=True)
    cx, cy, rx, ry = EYE
    u = np.linspace(-1, 1, 160)
    eye = sample(photo, cx + rx * u[None, :], cy + ry * u[:, None])
    Image.fromarray(pixels(eye)).save(TEX / "iris.png")


def main():
    TEX.mkdir(exist_ok=True)
    original = Image.open(HERE / "references/original.jpg").convert("RGB")
    plate = original.transpose(Image.Transpose.ROTATE_90).crop(SIDE_CROP)
    plate.save(HERE / "references/side.jpg", quality=96, subsampling=0)
    trace_outlines(np.asarray(plate))
    photo = np.asarray(plate, dtype=np.float32) / 255
    top_plate = (
        np.asarray(Image.open(HERE / "references/top-study.png").convert("RGB"), dtype=np.float32) / 255
    )
    bake_skin(photo, top_plate)
    bake_fins(photo)
    print("Baked registered skin, fin and eye maps.")


if __name__ == "__main__":
    main()
