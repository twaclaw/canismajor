# /// script
# requires-python = ">=3.11"
# dependencies = ["numpy", "pillow"]
# ///
"""
Converts NASA's textured ISS model (glTF) to the format Stellarium needs: a single
object with a single texture, in kilometers. The result is stored in models/iss.

The original model (45 MB, free to use, credit: NASA) can be downloaded from
https://assets.science.nasa.gov/content/dam/science/psd/solar/2023/09/i/ISS_stationary.glb

Usage: uv run scripts/build_iss_model.py ISS_stationary.glb
"""

import argparse
import gzip
import io
import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

CELL = 1024  # pixels, size of every texture in the atlas
GRID = 4  # the atlas has GRID x GRID cells
MARGIN = 2 / CELL  # keeps the texture filter from reading the neighbor cell
BRIGHTNESS = 0.6  # Stellarium shows bright textures overexposed
SWATCH = 32  # pixels, for the materials with a plain color

DTYPES = {5121: np.uint8, 5123: np.uint16, 5125: np.uint32, 5126: np.float32}
COMPONENTS = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


class Gltf:
    def __init__(self, path: Path):
        data = path.read_bytes()
        size = struct.unpack("<I", data[12:16])[0]
        self.doc = json.loads(data[20 : 20 + size])
        self.bin = data[28 + size :]

    def view(self, index: int) -> bytes:
        v = self.doc["bufferViews"][index]
        start = v.get("byteOffset", 0)
        return self.bin[start : start + v["byteLength"]]

    def accessor(self, index: int) -> np.ndarray:
        a = self.doc["accessors"][index]
        n = COMPONENTS[a["type"]]
        values = np.frombuffer(
            self.view(a["bufferView"]),
            DTYPES[a["componentType"]],
            a["count"] * n,
            a.get("byteOffset", 0),
        )
        return values.reshape(-1, n)

    @staticmethod
    def matrix(node: dict) -> np.ndarray:
        if "matrix" in node:
            return np.array(node["matrix"], float).reshape(4, 4).T
        x, y, z, w = node.get("rotation", [0, 0, 0, 1])
        rot = np.array(
            [
                [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
            ]
        )
        m = np.eye(4)
        m[:3, :3] = rot * np.array(node.get("scale", [1, 1, 1]))
        m[:3, 3] = node.get("translation", [0, 0, 0])
        return m

    def primitives(self):
        """Yields (material, positions, normals, uv, faces) in scene coordinates"""
        stack = [(n, np.eye(4)) for n in self.doc["scenes"][0]["nodes"]]
        while stack:
            index, parent = stack.pop()
            node = self.doc["nodes"][index]
            m = parent @ self.matrix(node)
            stack += [(c, m) for c in node.get("children", [])]
            if "mesh" not in node:
                continue
            for p in self.doc["meshes"][node["mesh"]]["primitives"]:
                attrs = p["attributes"]
                pos = self.accessor(attrs["POSITION"]) @ m[:3, :3].T + m[:3, 3]
                nor = self.accessor(attrs["NORMAL"]) @ np.linalg.inv(m[:3, :3])
                nor /= np.maximum(np.linalg.norm(nor, axis=1, keepdims=True), 1e-9)
                if "TEXCOORD_0" in attrs:
                    uv = self.accessor(attrs["TEXCOORD_0"]).astype(float)
                else:
                    uv = np.zeros((len(pos), 2))
                faces = self.accessor(p["indices"]).reshape(-1, 3).astype(int)
                if np.linalg.det(m[:3, :3]) < 0:
                    faces = faces[:, ::-1]
                yield p.get("material"), pos, nor, uv, faces


def build_atlas(gltf: Gltf):
    """
    Puts all the textures in one image. Returns the image and, for every material,
    its place in it: (u0, v0, size, is_plain_color)
    """
    atlas = Image.new("RGB", (GRID * CELL, GRID * CELL), (128, 128, 128))
    images: dict[bytes, int] = {}
    places = {}
    plain = []
    doc = gltf.doc
    for i, material in enumerate(doc["materials"]):
        pbr = material["pbrMetallicRoughness"]
        if "baseColorTexture" not in pbr:
            plain.append((i, pbr.get("baseColorFactor", [1, 1, 1, 1])))
            continue
        source = doc["textures"][pbr["baseColorTexture"]["index"]]["source"]
        data = gltf.view(doc["images"][source]["bufferView"])
        if data not in images:
            cell = images[data] = len(images)
            picture = Image.open(io.BytesIO(data)).convert("RGB")
            picture = picture.resize((CELL, CELL), Image.Resampling.LANCZOS)
            atlas.paste(picture, (cell % GRID * CELL, cell // GRID * CELL))
        cell = images[data]
        places[i] = (cell % GRID / GRID, cell // GRID / GRID, 1 / GRID, False)

    # The last cell has the plain colors (glTF stores them in linear space)
    assert len(images) < GRID * GRID
    corner = (GRID - 1) * CELL
    plain.append((None, [0.5, 0.5, 0.5, 1]))
    for k, (i, color) in enumerate(plain):
        rgb = tuple(round(255 * min(c, 1) ** (1 / 2.2)) for c in color[:3])
        x = corner + k * SWATCH
        atlas.paste(rgb, (x, corner, x + SWATCH, corner + SWATCH))
        side = GRID * CELL
        places[i] = ((x + SWATCH / 2) / side, (corner + SWATCH / 2) / side, 0, True)
    return atlas, places


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("glb", type=Path)
    parser.add_argument(
        "--out", type=Path, default=Path(__file__).parent.parent / "models" / "iss"
    )
    args = parser.parse_args()

    gltf = Gltf(args.glb)
    atlas, places = build_atlas(gltf)

    lines = ["# International Space Station. Credit: NASA", "mtllib iss.mtl", "o iss"]
    positions, normals, uvs, faces = [], [], [], []
    offset = 0
    for material, pos, nor, uv, fac in gltf.primitives():
        u0, v0, size, _ = places[material]
        uv = np.clip(uv, MARGIN, 1 - MARGIN) * size + [u0, v0]
        positions.append(pos)
        normals.append(nor)
        uvs.append(np.column_stack([uv[:, 0], 1 - uv[:, 1]]))
        faces.append(fac + offset)
        offset += len(pos)

    # In the source x points to port, y to the zenith and z forward. In Stellarium x is
    # the prime meridian (here: zenith), y the direction of flight and z the pole (port).
    order = [1, 2, 0]
    pos = np.vstack(positions)[:, order]
    pos = (pos - (pos.min(0) + pos.max(0)) / 2) / 1000
    nor = np.vstack(normals)[:, order]
    lines += [f"v {x:.6f} {y:.6f} {z:.6f}" for x, y, z in pos]
    lines += [f"vt {u:.5f} {v:.5f}" for u, v in np.vstack(uvs)]
    lines += [f"vn {x:.3f} {y:.3f} {z:.3f}" for x, y, z in nor]
    lines += ["usemtl iss"]
    lines += [
        f"f {a}/{a}/{a} {b}/{b}/{b} {c}/{c}/{c}" for a, b, c in np.vstack(faces) + 1
    ]

    args.out.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(args.out / "iss.obj.gz", "wb", mtime=0) as f:
        f.write("\n".join(lines).encode() + b"\n")
    (args.out / "iss.mtl").write_text("newmtl iss\nKd 1 1 1\nmap_Kd iss.jpg\n")
    atlas = atlas.point(lambda c: c * BRIGHTNESS)
    atlas.save(args.out / "iss.jpg", quality=85)
    print(f"{len(pos)} vertices, {sum(map(len, faces))} triangles -> {args.out}")


if __name__ == "__main__":
    main()
