"""Landmarks in the 1700 × 600 registered side view. +X is towards the snout."""

import json
from functools import lru_cache
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
LENGTH = 1637.0
IMAGE_CENTER = (850.0, 300.0)
SIDE_CROP = (370, 200, 2070, 800)
# Station, dorsal line, ventral line, inferred half breadth. The final rings
# are inside the spreading caudal rays. The short projecting nares are separate.
SECTIONS = np.array(
    [
        (32, 264, 266, 2),
        (34, 256, 274, 14),
        (38, 251, 283, 28),
        (45, 247, 291, 39),
        (55, 241, 304, 47),
        (68, 228, 322, 54),
        (82, 220, 339, 61),
        (100, 209, 352, 69),
        (120, 200, 361, 77),
        (145, 192, 369, 84),
        (175, 183, 376, 93),
        (205, 174, 378, 100),
        (245, 165, 375, 104),
        (280, 159, 377, 108),
        (319, 160, 375, 109),
        (355, 164, 377, 108),
        (392, 164, 383, 107),
        (425, 162, 390, 105),
        (450, 163, 395, 103),
        (482, 167, 401, 101),
        (520, 172, 406, 98),
        (570, 180, 411, 95),
        (625, 190, 418, 90),
        (664, 197, 420, 87),
        (692, 203, 415, 85),
        (745, 210, 415, 81),
        (802, 221, 414, 76),
        (860, 227, 414, 71),
        (918, 233, 414, 66),
        (977, 240, 413, 61),
        (1040, 247, 411, 54),
        (1098, 253, 409, 48),
        (1152, 259, 405, 41),
        (1199, 265, 400, 35),
        (1214, 264, 399, 32),
        (1240, 254, 402, 29),
        (1260, 251, 407, 25),
        (1280, 255, 409, 22),
        (1295, 265, 405, 18),
        (1306, 278, 395, 15),
        (1317, 294, 378, 11),
        (1328, 310, 360, 7),
        (1336, 328, 346, 3),
        (1339, 336, 339, 1),
    ],
    dtype=float,
)
EYE = (147.0, 229.0, 34.0, 33.0)
MOUTH = [
    (33, 261),
    (38, 254),
    (47, 248),
    (58, 249),
    (75, 256),
    (99, 267),
    (124, 280),
    (153, 292),
    (178, 300),
    (198, 304),
    (212, 306),
]
# Posterior opercular flap curls forwards underneath the jaw.
GILL = [
    (118, 325),
    (160, 337),
    (208, 348),
    (266, 356),
    (303, 358),
    (342, 351),
    (377, 341),
    (397, 329),
    (413, 307),
    (428, 282),
    (441, 254),
    (452, 240),
]
# Both pectorals follow the complete fan visible on the photographed flank.
PECTORAL_EDGE = [
    (752, 209),
    (750, 214),
    (756, 220),
    (750, 224),
    (758, 228),
    (762, 234),
    (750, 241),
    (763, 242),
    (766, 248),
    (749, 252),
    (755, 256),
    (754, 262),
    (738, 265),
    (752, 270),
    (753, 278),
    (735, 280),
    (746, 285),
    (737, 291),
    (718, 290),
    (731, 297),
    (722, 302),
    (704, 302),
    (712, 308),
    (700, 314),
    (679, 313),
    (687, 320),
    (676, 326),
    (657, 325),
    (666, 333),
    (654, 339),
    (633, 339),
    (641, 345),
    (634, 350),
    (604, 350),
    (611, 357),
    (591, 360),
    (567, 357),
    (584, 366),
    (576, 370),
    (551, 367),
    (539, 365),
]
TILES = {  # texel centers, (left, top, width, height), S runs root → rim
    "dorsal": (8, 8, 1160, 224),
    "anal": (8, 251, 970, 210),
    "caudal": (8, 482, 1060, 532),
    "pectoral": (1085, 487, 441, 475),
}
ATLAS = (1536, 1024)


def smoothstep(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0, 1)
    return t * t * (3 - 2 * t)


def curve(x, values, at):
    """Shape-preserving cubic interpolation, including unevenly spaced sections."""
    x, values = np.asarray(x), np.asarray(values)
    dx = np.diff(x)
    slopes = np.diff(values, axis=0) / dx[:, None]
    inner = np.zeros_like(slopes[:-1])
    nz = slopes[:-1] * slopes[1:] > 0
    a, b = 2 * dx[1:, None] + dx[:-1, None], dx[1:, None] + 2 * dx[:-1, None]
    with np.errstate(divide="ignore", invalid="ignore"):
        np.divide(a + b, a / slopes[:-1] + b / slopes[1:], out=inner, where=nz)
    tangent = np.vstack([slopes[0], inner, slopes[-1]])
    i = np.clip(np.searchsorted(x, at, side="right") - 1, 0, len(x) - 2)
    u = np.clip((at - x[i]) / dx[i], 0, 1)[..., None]
    h = np.asarray(dx[i])[..., None]
    return (1 - u) ** 2 * ((1 + 2 * u) * values[i] + u * h * tangent[i]) + u * u * (
        (3 - 2 * u) * values[i + 1] + (u - 1) * h * tangent[i + 1]
    )


def profile(x):
    return curve(SECTIONS[:, 0], SECTIONS[:, 1:], np.asarray(x, dtype=float))


def ordinate(x, angle):
    top, bottom, _ = np.moveaxis(profile(x), -1, 0)
    c = np.cos(angle)
    # Broad, flattened head roof; round trunk becoming compressed at the peduncle.
    power = 0.82 + 0.18 * smoothstep(265, 920, x)
    return (top + bottom) / 2 - (bottom - top) / 2 * np.sign(c) * np.abs(c) ** power


def half_width(x, y):
    x, y = np.broadcast_arrays(x, y)
    top, bottom, width = np.moveaxis(profile(x), -1, 0)
    z = np.clip((2 * y - top - bottom) / (bottom - top), -1, 1)
    power = 2.54 - 0.54 * smoothstep(330, 1120, x)
    radius = np.maximum(0, 1 - abs(z) ** power) ** (1 / power)
    width = width * (1 - 0.045 * z)
    # Turn the traced mouth and lower gill margin into physical changes of plane.
    for trace, ridge, tail in ((MOUTH, 4.8, 9), (GILL, 7.5, 18)):
        k = np.array(trace)
        d = y - np.interp(x, k[:, 0], k[:, 1])
        fade = smoothstep(k[0, 0] - 3, k[0, 0] + 8, x) * (
            1 - smoothstep(k[-1, 0] - 8, k[-1, 0] + tail, x)
        )
        width = width + fade * (
            ridge * np.exp(-(((d + 7) / 9) ** 2)) - (ridge * 0.88) * np.exp(-((d / 3.2) ** 2))
        )
    cx, cy, rx, ry = EYE
    r = np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
    width = width + 5.7 * np.exp(-(((r - 1.06) / 0.17) ** 2)) - 3 * np.exp(-((r / 0.86) ** 4))
    return radius * np.maximum(width, 1)


def jaw_station(x, y):
    """Recess the closed gape and round its lips where the jaw turns across the snout."""
    guide = np.asarray(MOUTH)
    d = y - np.interp(x, guide[:, 0], guide[:, 1])
    front = smoothstep(32, 43, x) * (1 - smoothstep(66, 185, x))
    crease = 6.4 * np.exp(-((d / 3.1) ** 2))
    lips = 3.5 * np.exp(-(((d - 6) / 5.9) ** 2)) + 1.7 * np.exp(-(((d + 4.5) / 4.8) ** 2))
    return x + front * (crease - lips)


def xyz(x, y, lateral=0):
    x, y, lateral = np.broadcast_arrays(x, y, lateral)
    return np.stack(
        [(IMAGE_CENTER[0] - x) / LENGTH, lateral / LENGTH, (IMAGE_CENTER[1] - y) / LENGTH], axis=-1
    )


def path_sample(points, t):
    points = np.asarray(points, dtype=float)
    dist = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    return np.stack([np.interp(t * dist[-1], dist, p) for p in points.T], axis=-1)


@lru_cache()
def contours():
    return json.loads((HERE / "references/fin-contours.json").read_text())


def fin_rays(name, t):
    t = np.asarray(t)
    if name == "pectoral":
        root = curve(
            np.array([0.0, 0.32, 0.68, 1.0]),
            np.array([(470, 263), (469, 281), (473, 308), (480, 336)]),
            t,
        )
        return root, path_sample(PECTORAL_EDGE, t)
    edge = path_sample(contours()[name], t)
    if name == "caudal":
        # A vertical, curved hinge behind the last rows of scales.
        root = curve(
            np.array([0.0, 0.24, 0.50, 0.76, 1.0]),
            np.array([(1182, 254), (1280, 272), (1307, 334), (1284, 392), (1177, 421)]),
            t,
        )
    else:
        # Pair free-edge stations with the insertions of the oblique soft rays.
        if name == "dorsal":
            fractions, stations = (
                [0, 0.08, 0.26, 0.50, 0.72, 0.90, 1],
                [451, 476, 601, 804, 983, 1128, 1210],
            )
        else:
            fractions, stations = (
                [0, 0.10, 0.31, 0.54, 0.76, 0.91, 1],
                [696, 702, 793, 937, 1052, 1138, 1194],
            )
        rx = curve(np.array(fractions), np.array(stations)[:, None], t)[..., 0]
        top, bottom, _ = np.moveaxis(profile(rx), -1, 0)
        ry = top + 5 if name == "dorsal" else bottom - 5
        root = np.stack([rx, ry], axis=-1)
    return root, edge


def membrane(name, t, s):
    """Photographic projection of a curved ray, identical in the UV bake and mesh."""
    root, edge = fin_rays(name, t)
    s = np.asarray(s)[..., None]
    bow = np.sin(np.pi * s)
    p = root * (1 - s) + edge * s
    if name == "pectoral":
        p = p + bow * np.stack([1.7 + 0 * t, 5 * np.cos(np.pi * t) - 1], axis=-1)
    elif name == "caudal":
        p = p + bow * np.stack([3 * np.sin(np.pi * t), 5 * np.sin(2 * np.pi * t)], axis=-1)
    else:
        p[..., 0] += (-4.5 if name == "dorsal" else -3.0) * bow[..., 0] * np.sin(np.pi * t)
    return p


def atlas_uv(name, t, s):
    left, top, width, height = TILES[name]
    return ((left + 0.5 + t * (width - 1)) / ATLAS[0], 1 - (top + 0.5 + s * (height - 1)) / ATLAS[1])
