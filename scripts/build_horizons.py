# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow"]
# ///
"""
Draws the real relief around the historical places from a digital elevation model, and
writes it as Stellarium landscapes in landscapes/. Trees and buildings are not included.

Elevations: Terrain Tiles on AWS (https://registry.opendata.aws/terrain-tiles/)

Usage: uv run scripts/build_horizons.py
"""

import io
import math
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import cache
from pathlib import Path

import numpy as np
from PIL import Image

OUTPUT = Path(__file__).parent.parent / "landscapes"
URL = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png"
EARTH_RADIUS = 6371000.0
REFRACTION = 0.13  # bends the light around the Earth
# zoom level, from, to (meters)
RINGS = [(12, 60, 15000), (10, 15000, 120000)]
WIDTH, HEIGHT = 8192, 2048  # texture, all around the horizon
TOP, BOTTOM = 15.0, -15.0  # degrees of altitude
HAZE = np.array([120.0, 135.0, 160.0])  # color of the distant mountains
HAZE_DISTANCE = 45000.0
ROTATION = -90  # Stellarium starts in the east

# id: name, latitude, longitude, height of the eyes over the ground, ground color (RGB)
PLACES = {
    "saint_remy": ("Saint-Paul-de-Mausole, Saint-Remy", 43.7767, 4.8342, 6, (62, 84, 48)),
    "jerusalem": ("Jerusalem, palace of Herod", 31.7762, 35.2280, 10, (128, 106, 74)),
    "bethlehem": ("Bethlehem", 31.7043, 35.2076, 3, (128, 106, 74)),
}

INI = """[landscape]
name = {name}
author = canismajor
description = Relief from a digital elevation model (Terrain Tiles on AWS)
type = spherical
maptex = relief.png
maptex_top = {top}
maptex_bottom = {bottom}
; the left border of the image is the north
angle_rotatez = {rotation}
bottom_cap_color = {cap}
minimal_brightness = 0.05
"""


@cache
def fetch(tile):
    z, x, y = tile
    with urllib.request.urlopen(URL.format(z=z, x=x, y=y), timeout=60) as r:
        rgb = np.asarray(Image.open(io.BytesIO(r.read())).convert("RGB"), dtype=float)
    return tile, rgb[..., 0] * 256 + rgb[..., 1] + rgb[..., 2] / 256 - 32768


def pixels(lat, lon, z):
    n = 256 * 2**z
    x = (lon + 180) / 360 * n
    y = (1 - np.arcsinh(np.tan(np.radians(lat))) / math.pi) / 2 * n
    return x, y


def elevations(lat, lon, z):
    """Bilinear interpolation of the elevation model"""
    x, y = pixels(np.asarray(lat, dtype=float), np.asarray(lon, dtype=float), z)
    x, y = x - 0.5, y - 0.5
    x0, y0 = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - x0, y - y0
    top = samples(x0, y0, z) * (1 - fx) + samples(x0 + 1, y0, z) * fx
    low = samples(x0, y0 + 1, z) * (1 - fx) + samples(x0 + 1, y0 + 1, z) * fx
    return top * (1 - fy) + low * fy


def samples(x, y, z):
    keys = np.stack([x // 256, y // 256], axis=-1).reshape(-1, 2)
    tiles = [(z, int(a), int(b)) for a, b in np.unique(keys, axis=0)]
    with ThreadPoolExecutor(12) as pool:
        data = dict(pool.map(fetch, tiles))
    result = np.empty(x.shape)
    for (_, a, b), tile in data.items():
        inside = (x // 256 == a) & (y // 256 == b)
        result[inside] = tile[y[inside] % 256, x[inside] % 256]
    return np.maximum(result, -430)  # the Dead Sea is the lowest place


def relief(lat, lon, eye, color):
    """Image of the terrain, with the north at the left border"""
    base = float(elevations([lat], [lon], 12)[0]) + eye
    azimuth = np.radians(np.arange(WIDTH) * 360 / WIDTH)
    p = math.radians(lat)
    altitudes, shades, distances = [], [], []
    for z, start, end in RINGS:
        size = 40075017 * math.cos(p) / (256 * 2**z)
        dist = np.arange(start, end, size)
        a, d = np.meshgrid(azimuth, dist / EARTH_RADIUS, indexing="ij")
        lat2 = np.arcsin(math.sin(p) * np.cos(d) + math.cos(p) * np.sin(d) * np.cos(a))
        lon2 = math.radians(lon) + np.arctan2(
            np.sin(a) * np.sin(d) * math.cos(p), np.cos(d) - math.sin(p) * np.sin(lat2)
        )
        h = elevations(np.degrees(lat2), np.degrees(lon2), z)
        drop = dist**2 * (1 - REFRACTION) / (2 * EARTH_RADIUS)
        altitudes.append(np.degrees(np.arctan2(h - base - drop, dist)))
        # slopes facing the observer are brighter
        shades.append(np.clip(0.85 + 0.8 * np.gradient(h, size, axis=1), 0.6, 1.3))
        distances.append(dist)
    altitude = np.concatenate(altitudes, axis=1)
    shade = np.concatenate(shades, axis=1)
    distance = np.concatenate(distances)

    # The first point, from near to far, at least as high as every pixel is the visible one
    highest = np.maximum.accumulate(altitude, axis=1)
    rows = TOP - (np.arange(HEIGHT) + 0.5) * (TOP - BOTTOM) / HEIGHT
    pixel = (TOP - BOTTOM) / HEIGHT
    image = np.zeros((HEIGHT, WIDTH, 4))
    ground = np.array(color, dtype=float)
    for x in range(WIDTH):
        k = np.minimum(np.searchsorted(highest[x], rows), distance.size - 1)
        haze = (1 - np.exp(-distance[k] / HAZE_DISTANCE))[:, None]
        image[:, x, :3] = ground * shade[x, k][:, None] * (1 - haze) + HAZE * haze
        # soft edge
        image[:, x, 3] = 255 * np.clip((highest[x, -1] - rows) / pixel + 0.5, 0, 1)
    return base, highest[:, -1], image.clip(0, 255).astype(np.uint8)


def main():
    for key, (name, lat, lon, eye, color) in PLACES.items():
        base, horizon, image = relief(lat, lon, eye, color)
        folder = OUTPUT / key
        folder.mkdir(parents=True, exist_ok=True)
        Image.fromarray(image, "RGBA").save(folder / "relief.png", optimize=True)
        cap = ",".join(f"{c / 255:.3f}" for c in image[-1, :, :3].mean(axis=0))
        (folder / "landscape.ini").write_text(
            INI.format(name=name, top=TOP, bottom=BOTTOM, rotation=ROTATION, cap=cap)
        )
        print(f"{key}: eyes at {base:.0f} m")
        for a in range(0, 360, 30):
            print(f"  azimuth {a:3d}: horizon at {horizon[a * WIDTH // 360]:5.2f} deg")


if __name__ == "__main__":
    main()
