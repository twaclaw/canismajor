# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow", "h5py", "scipy"]
# ///
"""
Builds the files for the script of the asteroid that killed the dinosaurs: the orbits, the
maps of the Earth 66 million years ago, the 3D model of the asteroid and the images.
The result is stored in models/dinosaurs and img/dinosaurs.

Sources:
- elevation: Map16_PALEOMAP_6min_KT_Boundary_65Ma.nc, Scotese and Wright (2018), CC BY 4.0,
  https://zenodo.org/records/5460860
- clouds: 8k_earth_clouds.jpg, Solar System Scope, CC BY 4.0,
  https://www.solarsystemscope.com/textures/
- asteroid: model of Bennu (glb), NASA's Scientific Visualization Studio,
  https://svs.gsfc.nasa.gov/5069
- crater: PIA03379 (NASA/JPL) and the gravity map (NASA, V. L. Sharpton)

Usage: uv run scripts/build_dinosaurs_model.py orbits
       uv run scripts/build_dinosaurs_model.py earth ELEVATION.nc CLOUDS.jpg
       uv run scripts/build_dinosaurs_model.py asteroid BENNU.glb
       uv run scripts/build_dinosaurs_model.py images PIA03379.jpg GRAVITY.jpg
"""

import argparse
import gzip
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
ROOT = Path(__file__).parent.parent
MODELS = ROOT / "models" / "dinosaurs"
IMAGES = ROOT / "img" / "dinosaurs"

# Chicxulub 65 million years ago, according to the same model as the elevation map
SITE_LAT, SITE_LON = 25.12, -71.55
FRAMES = 8  # maps of the Earth after the impact

# ── Orbits ──────────────────────────────────────────────────────────────

AU = 149597870.7  # km
K = 0.01720209895  # Gaussian constant, AU^1.5 / day
OBLIQUITY = np.radians(23.4392911)
KM_S = 86400 / AU  # to AU / day
JD_IMPACT = 2461536.0  # 2027-05-10T12:00 UTC, northern spring. The year means nothing
DELTA_T = 69 / 86400
EARTH_RADIUS = 6378.1366
ASTEROID_RADIUS = 250  # km. The real one was about 5 km: it would not be seen
SPEED = 20.0  # km/s, relative to the Earth
# Of the copies of the Earth: very faint from other places. It does not change their maps
ALBEDO = 0.0001
ELEVATION = 60  # degrees over the horizon, coming from the northeast (Collins et al. 2020)
AZIMUTH = 45


def direction(lon, lat):
    lon, lat = np.radians(lon), np.radians(lat)
    return np.array([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


def to_ecliptic(v):
    c, s = np.cos(OBLIQUITY), np.sin(OBLIQUITY)
    return np.array([v[0], c * v[1] + s * v[2], -s * v[1] + c * v[2]])


def to_equatorial(v):
    c, s = np.cos(OBLIQUITY), np.sin(OBLIQUITY)
    return np.array([v[0], c * v[1] - s * v[2], s * v[1] + c * v[2]])


def ra_dec(v):
    v = v / np.linalg.norm(v)
    return np.degrees(np.arctan2(v[1], v[0])) % 360, np.degrees(np.arcsin(v[2]))


def elements(r, v):
    """Orbital elements around the Sun from the ecliptic position and velocity"""
    mu = K * K
    h = np.cross(r, v)
    rn = np.linalg.norm(r)
    a = 1 / (2 / rn - v @ v / mu)
    ev = np.cross(v, h) / mu - r / rn
    e = np.linalg.norm(ev)
    inc = np.arctan2(np.hypot(h[0], h[1]), h[2])
    node = np.arctan2(h[0], -h[1])
    x = np.array([np.cos(node), np.sin(node), 0])
    y = np.cross(h / np.linalg.norm(h), x)
    peri = np.arctan2(ev @ y, ev @ x)
    true = np.arctan2(r @ y, r @ x) - peri
    ecc = 2 * np.arctan2(np.sqrt(1 - e) * np.sin(true / 2), np.sqrt(1 + e) * np.cos(true / 2))
    mean = ecc - e * np.sin(ecc)
    return {
        "orbit_SemiMajorAxis": a,
        "orbit_Eccentricity": e,
        "orbit_Inclination": np.degrees(inc),
        "orbit_AscendingNode": np.degrees(node) % 360,
        "orbit_ArgOfPericenter": np.degrees(peri) % 360,
        "orbit_MeanAnomaly": np.degrees(mean) % 360,
        "orbit_MeanMotion": np.degrees(K / a**1.5),
        "orbit_Epoch": JD_IMPACT + DELTA_T,
    }


def section(key, values):
    lines = [f"[{key}]"]
    for k, v in values.items():
        lines.append(f"{k}={float(v):.15g}" if isinstance(v, (float, np.floating)) else f"{k}={v}")
    return "\n".join(lines) + "\n"


def height(index):
    """Of the copies of the Earth over the first one, in km. The camera that follows the
    asteroid is far away and would see them if they were closer to it"""
    return 900000 + 150000 * (index - 1) if index else 0


def build_orbits(_):
    # Longitude of the Earth seen from the Sun, enough for a place close to it
    n = JD_IMPACT - 2451545.0
    g = np.radians(357.528 + 0.9856003 * n)
    earth_lon = 280.460 + 0.9856474 * n + 1.915 * np.sin(g) + 0.020 * np.sin(2 * g) + 180

    def earth_state(index):
        # Close to the real Earth, but behind the cameras. The copies are above each other,
        # so that none is seen from the others
        lon = earth_lon - 3
        r = direction(lon, 0) + np.array([0, 0, height(index) / AU])
        return r, K * direction(lon + 90, 0)

    # The asteroid comes from the day side. Its right ascension is chosen for an orbit that
    # starts in the outer asteroid belt
    r0, v0 = earth_state(0)
    sun_ra, _ = ra_dec(to_equatorial(-r0))
    best = None
    for dra in np.arange(-70, 70, 0.5):
        for dec in np.arange(25, 65, 1.0):
            ast = direction(sun_ra + dra, dec)
            # The place of the impact, with the asteroid at the wanted altitude and azimuth
            sin_dec = np.sin(np.radians(SITE_LAT)) * np.sin(np.radians(ELEVATION)) + np.cos(
                np.radians(SITE_LAT)
            ) * np.cos(np.radians(ELEVATION)) * np.cos(np.radians(AZIMUTH))
            if abs(np.degrees(np.arcsin(sin_dec)) - dec) > 0.5:
                continue
            dec = np.degrees(np.arcsin(sin_dec))
            ast = direction(sun_ra + dra, dec)
            v = v0 - to_ecliptic(ast) * SPEED * KM_S
            a = elements(r0, v)["orbit_SemiMajorAxis"]
            if a > 0 and (best is None or abs(a - 2.9) < best[0]):
                best = (abs(a - 2.9), dra, dec, v, ast)
    _, dra, dec, v_ast, incoming = best
    hour = np.degrees(
        np.arcsin(np.sin(np.radians(AZIMUTH)) * np.cos(np.radians(ELEVATION)) / np.cos(np.radians(dec)))
    )
    site_ra = sun_ra + dra - hour
    site = direction(site_ra, SITE_LAT)

    impact = r0 + to_ecliptic(site) * EARTH_RADIUS / AU
    # Prime meridian so that the map has the crater in the right place. Stellarium puts the
    # left side of the map there, not its center
    w1 = 360.9856235
    w0 = (site_ra - SITE_LON + 90 - w1 * (JD_IMPACT + DELTA_T - 2451545.0)) % 360

    out = []
    hidden = {"type": "artificial", "hidden": "true", "halo": "false", "radius": 0.000001}
    still = {"rot_pole_ra": 0, "rot_pole_de": 90, "rot_pole_w0": 0, "rot_pole_w1": 0}

    asteroid = elements(impact, v_ast)
    out.append(
        section(
            "dino_asteroid",
            {
                "name": "Dinosaur Asteroid",
                "parent": "Sun",
                "type": "artificial",
                "halo": "false",
                "absolute_magnitude": 40,
                "albedo": 0.05,
                "color": "1., 0.95, 0.9",
                "radius": ASTEROID_RADIUS,
                "model": "dino_asteroid.obj.gz",
            }
            | asteroid
            | {"rot_pole_ra": 40, "rot_pole_de": 35, "rot_pole_w0": 0, "rot_pole_w1": 1500},
        )
    )
    # Behind the asteroid, a bit to the side
    inc = to_ecliptic(incoming)
    side = np.cross(inc, [0, 0, 1])
    side /= np.linalg.norm(side)
    up = np.cross(side, inc)
    chase = impact + (inc * 2300 + side * 750 + up * 420) / AU
    out.append(
        section(
            "dino_chase_camera",
            {"name": "Dino Chase Camera", "parent": "Sun"} | hidden | elements(chase, v_ast) | still,
        )
    )

    # Camera over the Earth: to the southwest of the crater
    view = direction(site_ra - 16, SITE_LAT - 27)
    distance = 27000
    # The copies of the Earth are around an invisible body, and not around the Sun, because
    # Stellarium would draw their orbits with the ones of the planets. Its pole is the one of
    # the ecliptic
    out.append(
        section(
            "dino_hub",
            {"name": "Dinosaur Hub", "parent": "Sun"}
            | hidden
            | elements(r0, v0)
            | still
            | {"rot_pole_ra": 270, "rot_pole_de": 90 - np.degrees(OBLIQUITY)},
        )
    )
    for i in range(FRAMES + 1):
        r, v = earth_state(i)
        out.append(
            section(
                f"dino_earth_{i}",
                {
                    # Blank names, different ones: the labels are not seen in other scripts
                    "name": "\u00a0" * (i + 1),
                    "parent": "Dinosaur Hub",
                    # The script of the space station enlarges all the small bodies, but not
                    # the planets
                    "type": "planet",
                    "halo": "false",
                    "absolute_magnitude": 40,
                    "albedo": ALBEDO,
                    "radius": EARTH_RADIUS,
                    "oblateness": 0.00335,
                    "tex_map": f"dino_earth_{i}.jpg",
                }
                # Still, over the hub
                | {
                    "orbit_SemiMajorAxis": max(1, height(i)),
                    "orbit_Eccentricity": 0,
                    "orbit_Inclination": 90,
                    "orbit_AscendingNode": 0,
                    "orbit_ArgOfPericenter": 90,
                    "orbit_MeanAnomaly": 0,
                    "orbit_MeanMotion": 0.000001,
                    "orbit_Epoch": JD_IMPACT + DELTA_T,
                }
                | {"rot_pole_ra": 0, "rot_pole_de": 90, "rot_pole_w0": float(w0), "rot_pole_w1": w1},
            )
        )
        out.append(
            section(
                f"dino_camera_{i}",
                {"name": f"Dino Camera {i}", "parent": "Sun"}
                | hidden
                | elements(r + to_ecliptic(view) * distance / AU, v)
                | still,
            )
        )
    MODELS.mkdir(parents=True, exist_ok=True)
    header = (MODELS / "ssystem.ini").read_text().split("[")[0] if (MODELS / "ssystem.ini").exists() else ""
    (MODELS / "ssystem.ini").write_text(header + "\n".join(out))

    look = site * EARTH_RADIUS - view * distance
    print("asteroid", asteroid)
    print("sun altitude at the crater", np.degrees(np.arcsin(site @ to_equatorial(-r0))))
    print("chase view (ra, dec)", ra_dec(-incoming))
    print("crater from the camera (ra, dec)", ra_dec(look))
    print("center of the Earth from the camera (ra, dec)", ra_dec(-view))


# ── Maps of the Earth ───────────────────────────────────────────────────


def noise(points, octaves, seed, persistence=0.55):
    """Fractal noise at points of the unit sphere, about -1 to 1"""
    from scipy.ndimage import map_coordinates

    rng = np.random.default_rng(seed)
    total = np.zeros(points.shape[1:], np.float32)
    norm = 0
    for o in range(octaves):
        cells = 32
        grid = rng.uniform(-1, 1, (cells,) * 3).astype(np.float32)
        total += persistence**o * map_coordinates(grid, points * 2.0 ** (o + 1) + 7.3 * o, order=1, mode="grid-wrap")
        norm += persistence**o
    return total / norm * 1.8


def smooth(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(x, stops):
    xs = [s[0] for s in stops]
    return np.stack([np.interp(x, xs, [s[1][c] for s in stops]) for c in range(3)], -1).astype(np.float32)


def sphere(width):
    height = width // 2
    lon = np.radians((np.arange(width) + 0.5) / width * 360 - 180)
    lat = np.radians(90 - (np.arange(height) + 0.5) / height * 180)
    lon, lat = np.meshgrid(lon.astype(np.float32), lat.astype(np.float32))
    return lon, lat, np.stack([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])


def save(rgb, path, quality=90):
    Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).save(path, quality=quality)
    print(path, path.stat().st_size // 1024, "kB")


def build_earth(args):
    import h5py
    from scipy.ndimage import map_coordinates

    width = 4096
    with h5py.File(args.elevation) as f:
        name = next(k for k in f if f[k].ndim == 2)
        z = f[name][()].astype(np.float32)
        lats = f[next(k for k in f if k.lower().startswith("lat"))][()]
    if lats[0] < lats[-1]:
        z = z[::-1]
    lon, lat, p = sphere(width)
    rows = (90 - np.degrees(lat)) / 180 * (z.shape[0] - 1)
    cols = (np.degrees(lon) + 180) / 360 * (z.shape[1] - 1)
    z = map_coordinates(z, [rows, cols], order=1, mode="nearest")
    detail = noise(p, 8, 1)
    height = z + 60 * detail

    ocean = ramp(
        height,
        [(-6000, (5, 18, 48)), (-3500, (8, 28, 66)), (-1000, (14, 48, 92)), (-150, (28, 88, 122)), (0, (62, 130, 146))],
    )
    # No ice at the poles: forests almost everywhere, drier around 25 degrees
    dry = np.exp(-(((np.abs(np.degrees(lat)) - 24) / 11) ** 2)) + 0.45 * noise(p, 5, 2)
    forest = np.array([44, 74, 34], np.float32)
    desert = np.array([150, 124, 80], np.float32)
    land = forest + (desert - forest) * smooth(dry, 0.35, 1.05)[..., None]
    cold = smooth(np.abs(np.degrees(lat)), 55, 80)[..., None]
    land = land * (1 - 0.6 * cold) + np.array([70, 74, 52]) * 0.6 * cold
    rocky = smooth(height, 900, 3000)[..., None]
    land = land * (1 - rocky) + np.array([112, 98, 82]) * rocky
    slope = np.gradient(height, axis=1) - np.gradient(height, axis=0)
    land *= np.clip(1 + slope / 700 + 0.16 * detail, 0.55, 1.5)[..., None]
    rgb = np.where((height > 0)[..., None], land, ocean)

    clouds = Image.open(args.clouds).convert("L").resize((width, width // 2), Image.LANCZOS)
    clouds = np.asarray(clouds, np.float32)[..., None] / 255
    # Fewer clouds over the crater, to see where it happens
    site = direction(SITE_LON, SITE_LAT).astype(np.float32)
    dist = np.degrees(np.arccos(np.clip(np.tensordot(site, p, 1), -1, 1)))
    clouds = clouds * (0.35 + 0.65 * smooth(dist, 8, 30))[..., None]
    # The map of the clouds has the ice of Antarctica
    clouds = clouds * (1 - 0.8 * smooth(-np.degrees(lat), 58, 72))[..., None]
    rgb = rgb * (1 - clouds) + 215 * clouds
    rgb = 255 * (np.clip(rgb, 0, 255) / 255) ** 0.75 * 1.08  # Stellarium shows it dark
    MODELS.mkdir(parents=True, exist_ok=True)
    save(rgb, MODELS / "dino_earth_0.jpg")

    # After the impact: a wave of hot dust that covers the whole planet
    small = 2048
    base = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((small, small // 2), Image.LANCZOS), np.float32)
    lon, lat, p = sphere(small)
    dist = np.degrees(np.arccos(np.clip(np.tensordot(site, p, 1), -1, 1)))
    rough, fine = noise(p, 7, 3), noise(p * 2, 7, 4)
    swirl = noise(p * np.array([1, 1, 2.6], np.float32)[:, None, None] + 0.25 * rough, 7, 5)
    reach = [7, 14, 24, 38, 58, 88, 130, 300]
    for i, radius in enumerate(reach, 1):
        age = (i - 1) / (len(reach) - 1)
        front = radius * (1 + 0.22 * rough)
        dust_alpha = 1 - smooth(dist, front * 0.8, front * 1.05)
        shade = 1 + 0.45 * swirl + 0.2 * fine
        dust = np.array([128, 104, 84], np.float32) * (1 - 0.45 * age) * shade[..., None]
        alpha = (dust_alpha * (0.93 + 0.04 * age))[..., None]
        out = base * (1 - alpha) + dust * alpha
        # Material falling back glows behind the front
        width_deg = 3 + radius * 0.16
        glow = np.exp(-(((dist - front * 0.88) / width_deg) ** 2)) * (1 - age) ** 1.2 * (0.75 + 0.5 * fine)
        out += glow[..., None] * np.array([255, 120, 30])
        core = np.exp(-((dist / (7.5 - 4 * age)) ** 2)) * max(0, 1 - 1.15 * age)
        out += core[..., None] * np.array([520, 390, 230])
        save(out, MODELS / f"dino_earth_{i}.jpg", 88)


# ── Asteroid ────────────────────────────────────────────────────────────


def glb_vertices(path):
    data = Path(path).read_bytes()
    size = struct.unpack("<I", data[12:16])[0]
    doc = json.loads(data[20 : 20 + size])
    start = 28 + size
    parts = []
    for mesh in doc["meshes"]:
        for prim in mesh["primitives"]:
            a = doc["accessors"][prim["attributes"]["POSITION"]]
            view = doc["bufferViews"][a["bufferView"]]
            offset = start + view.get("byteOffset", 0) + a.get("byteOffset", 0)
            stride = view.get("byteStride", 12) // 4
            raw = np.frombuffer(data, np.float32, a["count"] * stride - (stride - 3), offset)
            raw = np.append(raw, np.zeros(stride - 3, np.float32)).reshape(-1, stride)
            parts.append(raw[:, :3])
    return np.concatenate(parts)


def build_asteroid(args):
    """The shape as a grid of latitudes and longitudes, light and with simple texture coordinates"""
    from scipy.interpolate import griddata
    from scipy.ndimage import gaussian_filter

    v = glb_vertices(args.model).astype(np.float64)
    v -= (v.max(0) + v.min(0)) / 2
    # The rotation axis is the shortest one
    axis = int(np.argmin(np.ptp(v, axis=0)))
    v = np.roll(v, 2 - axis, axis=1)
    r = np.linalg.norm(v, axis=1)
    lon = np.degrees(np.arctan2(v[:, 1], v[:, 0]))
    lat = np.degrees(np.arcsin(v[:, 2] / r))
    cols, rows = 256, 128

    def grid_radius(cols, rows):
        ci = np.floor((lon + 180) / 360 * cols).astype(int) % cols
        ri = np.clip(np.floor((90 - lat) / 180 * rows).astype(int), 0, rows - 1)
        index = ri * cols + ci
        count = np.bincount(index, minlength=cols * rows)
        total = np.bincount(index, r, minlength=cols * rows)
        grid = np.where(count > 0, total / np.maximum(count, 1), np.nan).reshape(rows, cols)
        bad = np.isnan(grid)
        if bad.any():
            yy, xx = np.indices(grid.shape)
            grid[bad] = griddata((yy[~bad], xx[~bad]), grid[~bad], (yy[bad], xx[bad]), "nearest")
        return grid

    radius = grid_radius(cols, rows)
    scale = ASTEROID_RADIUS / radius.mean()
    print("vertices", len(v), "axes ratio", np.ptp(v, axis=0) / np.ptp(v, axis=0).max())

    # Vertices at the corners of the cells, and the two poles
    padded = np.concatenate([radius[:, -1:], radius], 1)
    corner = (padded[:-1, :-1] + padded[1:, :-1] + padded[:-1, 1:] + padded[1:, 1:]) / 4
    corner = np.concatenate([np.full((1, cols), radius[0].mean()), corner, np.full((1, cols), radius[-1].mean())])
    corner = np.concatenate([corner, corner[:, :1]], 1) * scale
    la = np.radians(90 - np.arange(rows + 1) / rows * 180)[:, None]
    lo = np.radians(np.arange(cols + 1) / cols * 360 - 180)[None, :]
    xyz = np.stack([corner * np.cos(la) * np.cos(lo), corner * np.cos(la) * np.sin(lo), corner * np.sin(la)], -1)
    dx = np.zeros_like(xyz)
    dx[:, 1:-1] = xyz[:, 2:] - xyz[:, :-2]
    dx[:, 0] = dx[:, -1] = xyz[:, 1] - xyz[:, -2]
    normal = np.cross(np.gradient(xyz, axis=0), dx)
    normal[0], normal[-1] = [0, 0, 1], [0, 0, -1]
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    normal *= np.sign((normal * xyz).sum(-1, keepdims=True))

    lines = ["mtllib dino_asteroid.mtl", "o asteroid", "usemtl asteroid"]
    for row in range(rows + 1):
        for col in range(cols + 1):
            lines.append("v {:.3f} {:.3f} {:.3f}".format(*xyz[row, col]))
            lines.append(f"vt {col / cols:.5f} {1 - row / rows:.5f}")
            lines.append("vn {:.4f} {:.4f} {:.4f}".format(*normal[row, col]))
    for row in range(rows):
        for col in range(cols):
            a = row * (cols + 1) + col + 1
            b, c, d = a + cols + 1, a + cols + 2, a + 1
            lines.append(f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}")
            lines.append(f"f {a}/{a}/{a} {c}/{c}/{c} {d}/{d}/{d}")
    MODELS.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(MODELS / "dino_asteroid.obj.gz", "wb", mtime=0) as f:
        f.write(("\n".join(lines) + "\n").encode())
    (MODELS / "dino_asteroid.mtl").write_text("newmtl asteroid\nKd 1 1 1\nmap_Kd dino_asteroid.jpg\n")

    # Dark texture: the relief that the grid is too coarse for, plus some grain
    fine = grid_radius(1024, 512)
    relief = fine - gaussian_filter(fine, 5, mode=("nearest", "wrap"))
    relief /= relief.std()
    relief = np.asarray(Image.fromarray(relief.astype(np.float32)).resize((2048, 1024), Image.BICUBIC))
    _, _, p = sphere(2048)
    grain = noise(p * 4, 8, 6, 0.75)
    gray = np.clip(88 * (1 + 0.16 * np.clip(relief, -2.5, 2.5) + 0.35 * grain), 15, 210)
    save(gray[..., None] * np.array([1.0, 0.95, 0.89]), MODELS / "dino_asteroid.jpg", 88)


# ── Images ──────────────────────────────────────────────────────────────


def build_images(args):
    IMAGES.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (4096, 2560), "white").save(IMAGES / "white.png", optimize=True)
    size = 1400
    y, x = np.indices((size, size), np.float32)
    d = np.hypot(x - size / 2 + 0.5, y - size / 2 + 0.5) / (size / 2)
    alpha = np.clip(np.exp(-((d / 0.11) ** 2)) * 1.6 + 0.55 * np.exp(-((d / 0.33) ** 2)), 0, 1) * (1 - smooth(d, 0.7, 1))
    warm = ramp(d, [(0, (255, 255, 250)), (0.14, (255, 244, 205)), (0.35, (255, 176, 84)), (1, (255, 90, 20))])
    Image.fromarray(np.dstack([warm, alpha * 255]).astype(np.uint8), "RGBA").save(IMAGES / "fireball.png", optimize=True)

    # Several sizes, Stellarium scales images without smoothing
    yucatan = Image.open(args.yucatan).convert("RGB")
    gravity = Image.open(args.gravity).convert("RGB")
    for height in (300, 400, 500, 600, 700, 800, 900, 1000):
        for name, image in (("yucatan", yucatan), ("gravity", gravity)):
            w = round(height * image.width / image.height)
            image.resize((w, height), Image.LANCZOS).save(IMAGES / f"{name}_{height}.jpg", quality=88)
    print(yucatan.width / yucatan.height, gravity.width / gravity.height)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("orbits").set_defaults(run=build_orbits)
    earth = sub.add_parser("earth")
    earth.add_argument("elevation")
    earth.add_argument("clouds")
    earth.set_defaults(run=build_earth)
    asteroid = sub.add_parser("asteroid")
    asteroid.add_argument("model")
    asteroid.set_defaults(run=build_asteroid)
    images = sub.add_parser("images")
    images.add_argument("yucatan")
    images.add_argument("gravity")
    images.set_defaults(run=build_images)
    args = parser.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
