"""Reusable, CPU-only fast preview for a subset of the cpu3d scene format."""
import ctypes as ct
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path
import argparse

import numpy as np
from PIL import Image

if __package__:
    from .validation import orthographic
    from .textures import load_png
    from .cpu3d import (prepare, rotation, rgb, pattern_color, unit, dot, camera_view, fog_params, sky_rows,
                       ground_mesh, camera_at, camera_options, camera_override)
    from .scene_records import TWO_SIDED, Visibility
    from .clipping import PreviewBuffer
    from .procedural import normals as _normals
    from . import native_backend as native
    from .orbit_update import OrbitPlan, SmoothUpdate
else:
    from validation import orthographic
    from textures import load_png
    from cpu3d import (prepare, rotation, rgb, pattern_color, unit, dot, camera_view, fog_params, sky_rows,
                       ground_mesh, camera_at, camera_options, camera_override)
    from scene_records import TWO_SIDED, Visibility
    from clipping import PreviewBuffer
    from procedural import normals as _normals
    import native_backend as native
    from orbit_update import OrbitPlan, SmoothUpdate


def _png_average(root, src):
    """Match fast mode's average sRGB, including RGB from transparent pixels."""
    return load_png(root, src).mean(axis=(0, 1)) / 255


def _preview_materials(records, texture_root):
    """Resolve each visible texture once per player, leaving the authored materials intact."""
    materials = records.materials
    averages = {}
    for key in {o.material_id for o in records.instances if o.visible}:
        mat = materials[key]
        src = mat.get("texture")
        if src is not None and src != "":
            if not isinstance(src, str):
                raise ValueError("texture: expected a project-relative PNG path")
            if src not in averages:
                averages[src] = _png_average(Path(texture_root).resolve(), src)
            color = np.floor(rgb(mat["color"])*averages[src]*255 + .5).astype("u1")
            mat["color"] = "#" + color.tobytes().hex()
        if mat.get("pattern"):
            # The pattern overrides the tint, but the PNG must still be valid.
            mat["color"] = pattern_color(mat["pattern"])
    return materials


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


def _vertex_light(n, albedo, emit, specular, direction, energy, ambient=None):
    """View-independent part of the reference fast shade(). albedo is sRGB 0..1."""
    sky, ground = ambient if ambient is not None else (np.array([.30, .33, .40]), np.array([.12, .10, .09]))
    hemi = n[:, 1:2]*.5+.5
    diffuse = np.maximum(0, dot(n, direction))[:, None]
    light = ground + (sky-ground)*hemi + energy*diffuse
    base = linear(albedo)*max(0, 1-emit)*light
    if emit:
        base += tone_tables()[1][np.rint(albedo*255).astype(int)]*emit
    return base, (diffuse > 0)*specular


def _ground_block(direction, energy, fog_on, two):
    """Upstream's floor in preview layout: vertex colors, no specular, one-sided."""
    v, faces, colors = ground_mesh()
    normal = _normals(v, faces)
    # The reference looks up linear color from round(c * 255), as for hex colors.
    albedo = np.floor(colors*255 + .5) / 255
    base, spec = _vertex_light(normal, albedo, 0, 0, direction, energy)
    shin = np.full((len(v), 1), 24.)
    row = [v, normal, base, spec, shin]
    if two:
        row.append(np.zeros((len(v), 5)))
    if fog_on:
        row.append(np.zeros_like(shin))
    return v, faces, np.hstack(row)


def _block(records, obj, mat, cache, direction, energy, fog_on, two, colors=None, ambient=None):
    """Build one object in preview layout, including duplicated flat corners."""
    local, faces = records.geometries[obj.geometry_id]
    if colors is None:
        colors = records.vertex_colors.get(obj.geometry_id)
    scale = np.asarray(obj.scale, dtype=float)
    v = records.vertices[slice(*obj.vertex_range)]
    if mat.get("flat", False):
        # Use the face centroid for lighting, with three distinct positions.
        a, b, c = v[faces].astype("f4").astype(float).transpose(1, 0, 2)
        normal = np.repeat(unit(np.cross(b-a, c-a)), 3, axis=0)
        point = np.repeat((a+b+c)/3, 3, axis=0)
        if colors is not None:
            colors = np.repeat(colors[faces].mean(axis=1), 3, axis=0)
        v = v[faces.ravel()]
        faces = np.arange(len(v)).reshape(-1, 3)
    else:
        if obj.geometry_id not in cache:
            cache[obj.geometry_id] = records.local_normals(obj.geometry_id)
        local_normal = cache[obj.geometry_id]
        if obj.local_turn is not None:
            local_normal = local_normal @ np.asarray(obj.local_turn).T
        orient = rotation(obj.rotation)
        for _, matrix in obj.pivot_turns:
            orient = np.asarray(matrix) @ orient
        if obj.world_turn is not None:
            orient = np.asarray(obj.world_turn) @ orient
        if np.all(scale != 0):
            # Inverse transpose of rotation times scale. Also correct for mirrored (negative) scale.
            normal = unit((local_normal / scale) @ orient.T)
        else:
            # Upstream's normal matrix is all zeros when the determinant is zero
            # (math.js normalMatrix), and raster.js leaves a zero normal at zero.
            normal = np.zeros_like(local_normal)
        point = v
    # The fast renderer uses 8-bit sRGB lookup indices. Flat faces use the
    # mean of their three corner colors before quantization.
    albedo = rgb(mat["color"]) if colors is None else np.floor(colors*255 + .5)/255
    emit = obj.pulse if obj.pulse is not None else float(mat.get("emissive", 0))

    def lighting(n):
        return _vertex_light(n, albedo, emit, mat.get("specular", .25), direction, energy, ambient)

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
    return v, faces, np.hstack(row)


def _prepare(records, block, stride, lead=None):
    """Pack visible objects in submission order, after an optional lead block (the floor)."""
    positions, triangles, attrs, offsets = [], [], [], {}
    offset = shift = 0
    ranges = []
    if lead is not None:
        v, faces, row = lead
        ranges.append((0, 0, len(faces)))
        positions.append(v)
        attrs.append(row)
        triangles.append(faces)
        offset, shift = len(v), len(faces)
    for slot, obj in enumerate(records.instances):
        if not obj.visible:
            continue
        v, faces, row = block(records, obj)
        offsets[slot] = slice(offset, offset + len(v))
        ranges.append((offset, obj.face_range[0] + shift, obj.face_range[1] + shift))
        positions.append(v)
        attrs.append(row)
        triangles.append(faces+offset)
        offset += len(v)
    if not positions:
        return records.vertices, records.faces, np.empty((0, stride)), ranges, offsets
    return np.vstack(positions), np.vstack(triangles), np.vstack(attrs), ranges, offsets


def _orbit_batches(records, offsets, materials, normals, two):
    """Group rigid, smooth objects by orientation. Other materials use _block."""
    groups = {}
    swinging = set(records.swing_slots)
    if not two:
        for slot in records.motion_slots:
            obj = records.instances[slot]
            mat = materials[obj.material_id]
            if (not obj.visible or obj.wind is not None or slot in swinging or obj.orbit is None or obj.spin is not None
                    or obj.bob is not None or obj.pulse is not None or obj.track is not None
                    or obj.geometry_id in records.vertex_colors
                    # Singular transforms use the individual zero-normal path.
                    or any(component == 0 for component in obj.scale)
                    or mat.get("flat") or mat.get("emissive")):
                continue
            groups.setdefault((obj.orbit, obj.rotation), []).append(slot)
    covered, batches = set(), []
    for (_, angles), slots in groups.items():
        if len(slots) < 2:
            continue
        src, dst, local, albedo, spec = [], [], [], [], []
        for slot in slots:
            obj = records.instances[slot]
            mat = materials[obj.material_id]
            n = normals[obj.geometry_id] / obj.scale
            local.append(n)
            src.append(np.arange(*obj.vertex_range, dtype=np.int64))
            dst.append(np.arange(offsets[slot].start, offsets[slot].stop))
            albedo.append(np.broadcast_to(linear(rgb(mat["color"])), n.shape))
            spec.append(np.full((len(n), 1), mat.get("specular", .25), dtype=float))
        covered.update(slots)
        batches.append((slots[0], rotation(angles), np.concatenate(src), np.concatenate(dst),
                        np.vstack(local), np.ascontiguousarray(np.vstack(albedo)), np.vstack(spec)))
    return batches, tuple(s for s in records.motion_slots if s not in covered)


class _FlatUpdate:
    """Stage one-sided rigid faces together. Keep separate coordinates per corner."""

    def __init__(self, records, slots, offsets, materials):
        self.first = slots[0]
        dst, src, albedo, specular = [], [], [], []
        for slot in slots:
            obj = records.instances[slot]
            mat = materials[obj.material_id]
            faces = records.faces[slice(*obj.face_range)]
            src.append(faces)
            dst.append(np.arange(offsets[slot].start, offsets[slot].stop))
            albedo.append(np.broadcast_to(rgb(mat["color"]), (len(faces), 3)))
            specular.append(np.full((len(faces), 1), mat.get("specular", .25)))
        self.src = np.vstack(src)
        self.dst = np.concatenate(dst)
        self.albedo = np.vstack(albedo)
        self.specular = np.vstack(specular)

    def stage(self, records, direction, energy):
        v = records.vertices[self.src]
        a, b, c = v.astype("f4").astype(float).transpose(1, 0, 2)
        normal = unit(np.cross(b-a, c-a))
        base, gloss = _vertex_light(normal, self.albedo, 0, self.specular, direction, energy)
        attrs = np.hstack(((a+b+c)/3, normal, base, gloss))
        if not np.isfinite(attrs).all():
            raise ValueError("Nonfinite flat preview data")
        return self.dst, v.reshape(-1, 3), np.repeat(attrs, 3, axis=0)


class Preview:
    """Reuse geometry across cameras and absolute swing and orbit samples.

    Set optimize_orbit=False for the original NumPy update path. Projection
    and rasterization use the same native kernels in both configurations.
    """

    def __init__(self, scene, width=768, height=512, *, time=None, optimize_orbit=True,
                 texture_root=Path(__file__).resolve().parent):
        native.resolve("native")
        w, h = int(width), int(height)
        if not (0 < w <= 8192 and 0 < h <= 8192):
            raise ValueError("Preview dimensions must be in 1..8192")
        self.records = prepare(scene, time=time)
        scene = self.records.document
        env = scene.get("environment", {})
        key = env.get("light", {})
        direction = unit(np.asarray(key["direction"], float))
        energy = linear(rgb(key.get("color", "#ffffff"))) * 1.4 * key.get("intensity", 1)
        light = native._array(np.r_[direction, energy], (6,))
        fog = fog_params(env)
        fog_on = fog[0] >= 0
        modes = self.records.face_modes()
        two = np.any(modes & TWO_SIDED)
        stride = (16 if two else 11) + int(fog_on)
        self._materials = _preview_materials(self.records, texture_root)
        self._lighting = ({}, direction, energy, fog_on, two)
        # Upstream draws the floor before every object. Its faces come first.
        lead = _ground_block(direction, energy, fog_on, two) if env["ground"] else None
        self._ground_faces = 0 if lead is None else len(lead[1])
        modes = np.r_[np.zeros(self._ground_faces, np.uint8), modes]
        vertices, faces, attrs, ranges, self._offsets = _prepare(self.records, self._block,
                                                                 stride, lead)
        n, nf = len(vertices), len(faces)
        if max(n, nf) >= 2**28:
            raise ValueError("Scene exceeds preview index capacity")
        vertices = native._array(vertices, (n, 3))
        attrs = native._array(attrs, (n, stride))
        self._attrs = attrs
        self._batches, self._individual = _orbit_batches(self.records, self._offsets,
                                                         self._materials, self._lighting[0], two)
        self._plan = OrbitPlan.create(self.records, rotation) if optimize_orbit and self._batches else None
        self._smooth = [SmoothUpdate(b) for b in self._batches] if self._plan else []
        self._flat = None
        if self._plan:
            flat = []
            for slot in self._individual:
                mat = self._materials[self.records.instances[slot].material_id]
                if (mat.get("flat") and not mat.get("emissive")
                        and self.records.instances[slot].geometry_id not in self.records.vertex_colors):
                    flat.append(slot)
            if len(flat) > 1:
                self._flat = _FlatUpdate(self.records, flat, self._offsets, self._materials)
                grouped = set(flat)
                self._individual = tuple(s for s in self._individual if s not in grouped)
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
        if hasattr(native._LIB, "preview_v7"):
            native._LIB.preview_v7.argtypes = self._draw.argtypes + [ct.c_int]
            native._LIB.preview_v7.restype = ct.c_int
            native._LIB.preview_projected_v6.argtypes = self._projected.argtypes + [ct.c_int]
            native._LIB.preview_projected_v6.restype = None

    def _block(self, records, obj):
        return _block(records, obj, self._materials[obj.material_id], *self._lighting)

    def seek(self, time):
        """Replace just the moving blocks. Keep previously returned visibility snapshots valid."""
        records = self._pose(time)
        if records is not self.records:
            updates = self._updates(records)
            self._commit(records, updates)

    def _pose(self, time):
        if self._plan:
            return self._plan.sample(self.records, time)
        return prepare(self.records, time=time)

    def _positions_only(self, obj, previous):
        # Smooth preview lighting uses the transformed *local* normal. Wind and
        # translation move the lighting point but leave the diffuse/specular
        # inputs unchanged. Flat faces derive new normals from world positions.
        return (type(self)._block is Preview._block
                and not self._materials[obj.material_id].get("flat")
                and obj.rotation == previous.rotation and obj.scale == previous.scale
                and obj.local_turn == previous.local_turn and obj.world_turn == previous.world_turn
                and obj.pivot_turns == previous.pivot_turns and obj.pulse == previous.pulse)

    def _updates(self, records):
        updates = []
        direction, energy = self._lighting[1:3]
        if self._flat and "transform" in records.instances[self._flat.first].changes:
            updates.append(self._flat.stage(records, direction, energy))
        for batch in self._smooth:
            if "transform" in records.instances[batch.first].changes:
                for region, attrs in batch.stage(records, direction, energy):
                    updates.append((region, attrs[:, :3], attrs))
        numpy_batches = () if self._smooth else self._batches
        for first, rotation0, src, dst, local, albedo, spec in numpy_batches:
            obj = records.instances[first]
            if "transform" not in obj.changes:
                continue
            orient = rotation0 if obj.world_turn is None else np.asarray(obj.world_turn) @ rotation0
            normal = unit(local @ orient.T)
            diffuse = np.maximum(0, dot(normal, direction))[:, None]
            ground = np.array([.12, .10, .09])
            hemi = normal[:, 1:2]*.5+.5
            light = ground + (np.array([.30, .33, .40])-ground)*hemi + energy*diffuse
            v = records.vertices[src]
            attrs = np.hstack((v, normal, albedo*light, (diffuse > 0)*spec))
            if not np.isfinite(attrs).all():
                raise ValueError("Nonfinite orbital preview data")
            updates.append((dst, v, attrs))
        for slot in self._individual:
            obj = records.instances[slot]
            if obj.visible and ("transform" in obj.changes or "emission" in obj.changes):
                if self._positions_only(obj, self.records.instances[slot]):
                    # prepare() already rejected nonfinite world coordinates.
                    v = records.vertices[slice(*obj.vertex_range)]
                    updates.append((self._offsets[slot], v, v))
                    continue
                v, _, attrs = self._block(records, obj)
                if not (np.isfinite(v).all() and np.isfinite(attrs).all()):
                    raise ValueError(f"{obj.object_id}: nonfinite preview data")
                updates.append((self._offsets[slot], v, attrs))
        return updates

    def _commit(self, records, updates):
        # Validate every update before changing any array borrowed by C.
        for region, v, attrs in updates:
            self._vertices[region] = v
            self._attrs[region, :attrs.shape[1]] = attrs
        self.records = records

    def frame(self, camera=None, *, time=None):
        """Return a borrowed RGB array. Copy it before rendering again to retain it."""
        if time is not None:
            self.seek(time)
        return self._frame(camera, None)

    def frame_with_ids(self, camera=None, *, time=None):
        """Return borrowed RGB and an owned same-pass face map."""
        if time is not None:
            self.seek(time)
        faces = np.empty(self.depth.shape, dtype=np.int32)
        pixels = self._frame(camera, faces.ctypes.data_as(ct.POINTER(ct.c_int32)))
        if self._ground_faces:
            # Map back to scene faces. The floor is not an object: report it like the sky.
            faces -= self._ground_faces
            faces[faces < 0] = -1
        return pixels, Visibility(self.records, faces)

    def frame_with_buffers(self, camera=None, *, time=None):
        """Return independent RGB, Visibility and float32 inverse depth, even after a seek."""
        pixels, visible = self.frame_with_ids(camera, time=time)
        return pixels.copy(), visible, self.depth.copy()

    def _frame(self, camera, winner):
        cam = self._camera if camera is None else camera
        h, w = self.depth.shape
        self._view[:] = camera_view(cam, h)
        buf = self._buffer
        ortho = orthographic(cam)
        if ortho and not hasattr(native._LIB, "preview_v7"):
            raise RuntimeError("Rebuild the native library for orthographic preview")
        draw = native._LIB.preview_v7 if ortho else self._draw
        flags = (1,) if ortho else ()
        status = draw(*self._args, buf.grid, buf.inv, buf.colors, buf.codes,
                      self.depth, self._pixels, winner, *flags)
        if status & 2:
            raise ValueError("Nonfinite camera coordinates")
        if status:
            faces, sources = buf.clip(self._vertices, self._faces, self._view, w, h, ortho=ortho)
            projected = native._LIB.preview_projected_v6 if ortho else self._projected
            projected(w, h, len(faces), faces, sources, self._modes, buf.grid, buf.inv,
                      buf.colors, self._sky, self.depth, self._pixels, winner, *flags)
        return self._pixels


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path, nargs="?", default=Path(__file__).with_name("chess.json"))
    parser.add_argument("--width", type=int, default=768)
    parser.add_argument("--height", type=int, default=512)
    parser.add_argument("--time", type=float, default=0., help="Object animation time in seconds")
    camera_options(parser)
    parser.add_argument("--no-fog", action="store_true", help="Disable scene fog for this render")
    parser.add_argument("-o", "--output", type=Path, default=Path("preview.png"))
    args = parser.parse_args()
    doc = json.loads(args.scene.read_text(encoding="utf-8"))
    if args.no_fog:
        # A missing fog key now means upstream's default fog, so set it to null.
        if doc.get("environment") is None:
            doc["environment"] = {}
        doc["environment"]["fog"] = None
    try:
        renderer = Preview(doc, args.width, args.height, time=args.time,
                           texture_root=args.scene.resolve().parent)
        camera = camera_override(renderer.records, args)
        Image.fromarray(renderer.frame(camera)).save(args.output)
    except (ValueError, RuntimeError) as exc:
        parser.error(str(exc))
    print(f"Saved {args.output}")
