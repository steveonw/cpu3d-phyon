"""Reusable, CPU-only fast preview for a static subset of the cpu3d scene format."""
import ctypes as ct
from copy import deepcopy
from functools import lru_cache
import json
import math
from pathlib import Path
import argparse

import numpy as np
from PIL import Image

from cpu3d import geometry, rotation, rgb, unit, dot
import native_backend as native


def linear(c):
    return np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4).astype("f4").astype(float)


@lru_cache(maxsize=1)
def tone_tables():
    """Match cpu3d's default ACES exposure and sRGB output table."""
    x = np.arange(65536) / (65535/16)
    t = np.clip(x * (2.51*x+.03) / (x * (2.43*x+.59)+.14), 0, 1)
    lut = (255*np.where(t <= .0031308, 12.92*t, 1.055*t**(1/2.4)-.055)).astype("f4")
    inverse = (np.searchsorted(lut, np.arange(256)) / (65535/16)).astype("f4")
    return lut.astype(float), inverse.astype(float)


def _local(shape):
    """Match the reference's order of float32 normal accumulation."""
    v, faces = geometry(shape)
    v = v.astype("f4").astype(float)
    a, b, c = v[faces].transpose(1, 0, 2)
    normal = np.zeros_like(v, dtype="f4")
    np.add.at(normal, faces.ravel(), np.repeat(np.cross(b-a, c-a), 3, axis=0))
    normal = unit(normal.astype(float)).astype("f4").astype(float)
    return v, faces, normal


def _prepare(scene, direction, energy):
    positions, triangles, attrs, cache = [], [], [], {}
    offset = 0
    sky, ground = np.array([.30, .33, .40]), np.array([.12, .10, .09])
    for obj in scene["objects"]:
        if not obj.get("visible", True):
            continue
        key = json.dumps(obj["shape"], sort_keys=True)
        if key not in cache:
            cache[key] = _local(obj["shape"])
        local, faces, normal = cache[key]
        mat = obj.get("material", {})
        rot = rotation(obj.get("rotation", [0, 0, 0]))
        scale = np.asarray(obj.get("scale", 1))
        if np.any(scale <= 0):
            raise ValueError("Preview requires positive scale")
        v = (local * scale) @ rot.T + obj.get("position", [0, 0, 0])
        if mat.get("flat", False):
            # Use the face centroid for lighting, with three distinct positions.
            a, b, c = v[faces].astype("f4").astype(float).transpose(1, 0, 2)
            normal = np.repeat(unit(np.cross(b-a, c-a)), 3, axis=0)
            point = np.repeat((a+b+c)/3, 3, axis=0)
            v = v[faces.ravel()]
            faces = np.arange(len(v)).reshape(-1, 3)
        else:
            normal = unit((normal / scale) @ rot.T)
            point = v
        albedo = rgb(mat.get("color", "#cccccc"))
        emit = float(mat.get("emissive", 0))
        hemi = normal[:, 1:2]*.5+.5
        diffuse = np.maximum(0, dot(normal, direction))[:, None]
        light = ground + (sky-ground)*hemi + energy*diffuse
        base = linear(albedo)*max(0, 1-emit)*light
        if emit:
            base += tone_tables()[1][np.rint(albedo*255).astype(int)]*emit
        spec = (diffuse > 0)*mat.get("specular", .25)
        shin = np.full((len(v), 1), mat.get("shininess", 24))
        positions.append(v)
        attrs.append(np.hstack((point, normal, base, spec, shin)))
        triangles.append(faces+offset)
        offset += len(v)
    if not positions:
        raise ValueError("Expected visible geometry")
    return np.vstack(positions), np.vstack(triangles), np.vstack(attrs)


class Preview:
    """Prepare once per scene. Only the camera changes between calls."""

    def __init__(self, scene, width=768, height=512):
        native.resolve("native")
        w, h = int(width), int(height)
        if not (0 < w <= 8192 and 0 < h <= 8192):
            raise ValueError("Preview dimensions must be in 1..8192")
        env = scene.get("environment", {})
        key = env.get("light", {})
        direction = unit(np.asarray(key.get("direction", [.5, .85, .45]), float))
        energy = linear(rgb(key.get("color", "#ffffff"))) * 1.4 * key.get("intensity", 1)
        light = native._array(np.r_[direction, energy], (6,))
        vertices, faces, attrs = _prepare(scene, direction, energy)
        n, nf = len(vertices), len(faces)
        if max(n, nf) >= 2**28:
            raise ValueError("Scene exceeds preview index capacity")
        vertices = native._array(vertices, (n, 3))
        attrs = native._array(attrs, (n, 11))
        faces = native._indices(faces, (nf, 3), n)
        if not all(np.isfinite(a).all() for a in (vertices, attrs, light)):
            raise ValueError("Nonfinite scene data")
        bg = env.get("background", {})
        top, bottom = rgb(bg.get("top", "#171a21")), rgb(bg.get("bottom", "#545a66"))
        t = np.arange(h)[:, None] / max(h-1, 1)
        sky = (255*(top+(bottom-top)*t)).astype("u1")
        self._camera = deepcopy(scene["camera"])
        self._view = np.zeros(14)
        self._view[12] = h*8/math.tan(math.radians(55/2))
        self.depth = np.empty((h, w), "f4")
        self._pixels = np.empty((h, w, 3), "u1")
        self._args = (w, h, n, nf, faces, vertices, attrs, self._view, light, tone_tables()[0],
                      sky, np.empty((n, 2), "i8"), np.empty(n), np.empty((n, 3), "f4"),
                      self.depth, self._pixels)
        self._draw = native._LIB.preview
        i64, f64, f32, u8 = [native.pointer(d) for d in ("i8", "f8", "f4", "u1")]
        self._draw.argtypes = [ct.c_int]*4 + [i64, f64, f64, f64, f64, f64, u8, i64, f64, f32, f32, u8]
        self._draw.restype = ct.c_int

    def frame(self, camera=None):
        """Return a borrowed RGB array. Copy it before rendering again to retain it."""
        cam = self._camera if camera is None else camera
        yaw, pitch = math.radians(cam["yaw"]), math.radians(cam["pitch"])
        sy, cy, sp, cp = math.sin(yaw), math.cos(yaw), math.sin(pitch), math.cos(pitch)
        x, y, z = cam["target"]
        d = float(cam["distance"])
        self._view[:12] = (x+d*cp*sy, y+d*sp, z+d*cp*cy,
                           cy, 0, -sy, -sp*sy, cp, -sp*cy, cp*sy, sp, cp*cy)
        self._view[13] = max(.01, d/500)
        if self._draw(*self._args):
            raise ValueError("Geometry crossed the near plane or projection limit. Move the camera back.")
        return self._pixels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path, nargs="?", default=Path(__file__).with_name("chess.json"))
    parser.add_argument("--width", type=int, default=768)
    parser.add_argument("--height", type=int, default=512)
    parser.add_argument("--yaw", type=float)
    parser.add_argument("-o", "--output", type=Path, default=Path("preview.png"))
    args = parser.parse_args()
    doc = json.loads(args.scene.read_text(encoding="utf-8"))
    if args.yaw is not None:
        doc["camera"]["yaw"] = args.yaw
    try:
        renderer = Preview(doc, args.width, args.height)
        Image.fromarray(renderer.frame()).save(args.output)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.output}")
