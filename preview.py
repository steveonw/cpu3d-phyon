"""Reusable, CPU-only fast preview for a static subset of the cpu3d scene format."""
import ctypes as ct
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import argparse

import numpy as np
from PIL import Image

from cpu3d import prepare, rotation, rgb, unit, dot, camera_view, fog_params, sky_rows
from scene_records import TWO_SIDED, Visibility
from clipping import PreviewBuffer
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


def _normals(v, faces):
    """Match the reference's order of float32 normal accumulation."""
    a, b, c = v[faces].transpose(1, 0, 2)
    normal = np.zeros_like(v, dtype="f4")
    np.add.at(normal, faces.ravel(), np.repeat(np.cross(b-a, c-a), 3, axis=0))
    normal = unit(normal.astype(float)).astype("f4").astype(float)
    return normal


def _prepare(records, direction, energy, fog_on):
    positions, triangles, attrs, cache = [], [], [], {}
    # Fog adds a flat-face marker for the reference color precision rule.
    modes = records.face_modes()
    two = np.any(modes & TWO_SIDED)
    stride = (16 if two else 11) + int(fog_on)
    offset = 0
    ranges = []
    sky, ground = np.array([.30, .33, .40]), np.array([.12, .10, .09])
    materials = records.materials
    for obj in records.instances:
        if not obj.visible:
            continue
        local, faces = records.geometries[obj.geometry_id]
        mat = materials[obj.material_id]
        scale = np.asarray(obj.scale)
        if np.any(scale <= 0):
            raise ValueError(f"{obj.object_id}.scale: preview requires positive scale")
        v = records.vertices[slice(*obj.vertex_range)]
        if mat.get("flat", False):
            # Use the face centroid for lighting, with three distinct positions.
            a, b, c = v[faces].astype("f4").astype(float).transpose(1, 0, 2)
            normal = np.repeat(unit(np.cross(b-a, c-a)), 3, axis=0)
            point = np.repeat((a+b+c)/3, 3, axis=0)
            v = v[faces.ravel()]
            faces = np.arange(len(v)).reshape(-1, 3)
        else:
            if obj.geometry_id not in cache:
                cache[obj.geometry_id] = _normals(local, faces)
            local_normal = cache[obj.geometry_id]
            if obj.local_turn is not None:
                local_normal = local_normal @ np.asarray(obj.local_turn).T
            normal = unit((local_normal / scale) @ rotation(obj.rotation).T)
            point = v
        albedo = rgb(mat.get("color", "#cccccc"))
        emit = float(mat.get("emissive", 0))

        def lighting(n):
            hemi = n[:, 1:2]*.5+.5
            diffuse = np.maximum(0, dot(n, direction))[:, None]
            light = ground + (sky-ground)*hemi + energy*diffuse
            base = linear(albedo)*max(0, 1-emit)*light
            if emit:
                base += tone_tables()[1][np.rint(albedo*255).astype(int)]*emit
            return base, (diffuse > 0)*mat.get("specular", .25)

        shin = np.full((len(v), 1), mat.get("shininess", 24))
        row = [point, normal, *lighting(normal), shin]
        if two:
            # Columns 11..15 hold the switch, reverse base and reverse specular.
            if mat.get("doubleSided"):
                row.extend([np.ones_like(shin), *lighting(-normal)])
            else:
                row.append(np.zeros((len(v), 5)))
        if fog_on:
            row.append(np.full_like(shin, mat.get("flat", False)))
        ranges.append((offset, *obj.face_range))
        positions.append(v)
        attrs.append(np.hstack(row))
        triangles.append(faces+offset)
        offset += len(v)
    if not positions:
        return records.vertices, records.faces, np.empty((0, stride)), ranges, modes
    return np.vstack(positions), np.vstack(triangles), np.vstack(attrs), ranges, modes


class Preview:
    """Prepare once per scene. Only the camera changes between calls."""

    def __init__(self, scene, width=768, height=512):
        native.resolve("native")
        w, h = int(width), int(height)
        if not (0 < w <= 8192 and 0 < h <= 8192):
            raise ValueError("Preview dimensions must be in 1..8192")
        self.records = prepare(scene)
        scene = self.records.document
        env = scene.get("environment", {})
        key = env.get("light", {})
        direction = unit(np.asarray(key.get("direction", [.5, .85, .45]), float))
        energy = linear(rgb(key.get("color", "#ffffff"))) * 1.4 * key.get("intensity", 1)
        light = native._array(np.r_[direction, energy], (6,))
        fog = fog_params(env)
        fog_on = fog[0] >= 0
        vertices, faces, attrs, ranges, modes = _prepare(self.records, direction, energy, fog_on)
        n, nf = len(vertices), len(faces)
        if max(n, nf) >= 2**28:
            raise ValueError("Scene exceeds preview index capacity")
        vertices = native._array(vertices, (n, 3))
        stride = (16 if np.any(modes & TWO_SIDED) else 11) + int(fog_on)
        attrs = native._array(attrs, (n, stride))
        self._modes = native._array(modes, (nf,), "u1")
        faces = native._indices(faces, (nf, 3), n)
        if not all(np.isfinite(a).all() for a in (vertices, attrs, light)):
            raise ValueError("Nonfinite scene data")
        sky = sky_rows(env, h)
        self._camera = deepcopy(scene["camera"])
        self._view = np.empty(15)
        self._vertices, self._faces, self._sky = vertices, faces, sky
        self._buffer = PreviewBuffer(n, nf, ranges)
        self.depth = np.empty((h, w), "f4")
        self._pixels = np.empty((h, w, 3), "u1")
        self._args = (w, h, n, nf, stride, faces, self._modes, vertices, attrs, self._view,
                      light, tone_tables()[0], fog, sky)
        self._draw = native._LIB.preview_v6
        i64, f64, f32, u8 = [native.pointer(d) for d in ("i8", "f8", "f4", "u1")]
        self._draw.argtypes = ([ct.c_int]*5 + [i64, u8, f64, f64, f64, f64, f64, f64, u8,
                                               i64, f64, f64, u8, f32, u8, ct.POINTER(ct.c_int32)])
        self._draw.restype = ct.c_int
        self._projected = native._LIB.preview_projected_v5
        self._projected.argtypes = ([ct.c_int]*3 + [i64, i64, u8, i64, f64, f64, u8, f32, u8,
                                                   ct.POINTER(ct.c_int32)])
        self._projected.restype = None

    def frame(self, camera=None):
        """Return a borrowed RGB array. Copy it before rendering again to retain it."""
        return self._frame(camera, None)

    def frame_with_ids(self, camera=None):
        """Return borrowed RGB and an owned same-pass face map."""
        faces = np.empty(self.depth.shape, dtype=np.int32)
        pixels = self._frame(camera, faces.ctypes.data_as(ct.POINTER(ct.c_int32)))
        return pixels, Visibility(self.records, faces)

    def _frame(self, camera, winner):
        cam = self._camera if camera is None else camera
        h, w = self.depth.shape
        self._view[:] = camera_view(cam, h)
        buf = self._buffer
        status = self._draw(*self._args, buf.grid, buf.inv, buf.colors, buf.codes,
                            self.depth, self._pixels, winner)
        if status & 2:
            raise ValueError("Nonfinite camera coordinates")
        if status:
            faces, sources = buf.clip(self._vertices, self._faces, self._view, w, h)
            self._projected(w, h, len(faces), faces, sources, self._modes, buf.grid, buf.inv,
                            buf.colors, self._sky, self.depth, self._pixels, winner)
        return self._pixels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path, nargs="?", default=Path(__file__).with_name("chess.json"))
    parser.add_argument("--width", type=int, default=768)
    parser.add_argument("--height", type=int, default=512)
    parser.add_argument("--yaw", type=float)
    parser.add_argument("--no-fog", action="store_true", help="Disable scene fog for this render")
    parser.add_argument("-o", "--output", type=Path, default=Path("preview.png"))
    args = parser.parse_args()
    doc = json.loads(args.scene.read_text(encoding="utf-8"))
    if args.no_fog:
        doc.get("environment", {}).pop("fog", None)
    if args.yaw is not None:
        doc["camera"]["yaw"] = args.yaw
    try:
        renderer = Preview(doc, args.width, args.height)
        Image.fromarray(renderer.frame()).save(args.output)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.output}")
