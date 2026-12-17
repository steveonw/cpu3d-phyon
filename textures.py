"""Object-space PNG projection from alparn/cpu3d (MIT, see LICENSE-cpu3d)."""
from dataclasses import dataclass
from pathlib import Path
import re

import numpy as np
from PIL import Image


def load_png(root, src):
    """Resolve a local PNG inside the project. As in fast mode, ignore alpha."""
    if (not isinstance(src, str) or not re.fullmatch(r"[A-Za-z0-9_./-]+\.png", src)
            or ".." in src or src.startswith("/")):
        raise ValueError("texture: expected a project-relative PNG path")
    try:
        root = Path(root).resolve()
        path = (root/src).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise ValueError(f"texture: missing or outside the project: {src}")
        with Image.open(path, formats=["PNG"]) as image:
            if image.width * image.height > 16_777_216:
                raise ValueError("texture: PNG exceeds 16 megapixels")
            return np.asarray(image.convert("RGB"))
    except (OSError, RuntimeError, Image.DecompressionBombError) as exc:
        raise ValueError(f"texture: could not load {src}") from exc


def bilinear(image, u, v, wrap):
    """Filter in sRGB, addressing pixel centers. Wrap both neighboring taps."""
    h, w = image.shape[:2]
    def axis(value, size):
        if wrap:
            value = value - np.floor(value)
        p = value*size - .5
        i = np.floor(p).astype(np.int64)
        a = (p-i)[:, None]
        if wrap:
            return i % size, (i+1) % size, a
        return np.clip(i, 0, size-1), np.clip(i+1, 0, size-1), a
    x, xx, fx = axis(u, w)
    y, yy, fy = axis(v, h)
    return ((image[y, x]*((1-fx)*(1-fy)) + image[y, xx]*(fx*(1-fy))
             + image[yy, x]*((1-fx)*fy) + image[yy, xx]*(fx*fy)) / 255)


@dataclass(frozen=True)
class Mapping:
    image: np.ndarray
    mode: str
    repeat: tuple
    thin: int
    minimum: np.ndarray
    inverse: np.ndarray
    center: np.ndarray
    big: float

    @classmethod
    def create(cls, image, material, local):
        repeat = material.get("repeat")
        if repeat is None:
            repeat = 1
        if isinstance(repeat, (float, int)):
            repeat = (repeat, repeat)
        lo, hi = local.min(0), local.max(0)
        extent = hi-lo
        # In a tie the original renderer prefers Z, then Y, then X.
        thin = 2-int(np.argmin(extent[::-1]))
        return cls(image, material.get("mapping") or "planar", tuple(repeat), thin,
                   lo, 1/np.where(extent == 0, 1, extent), (lo+hi)*.5,
                   1/(extent.max() or 1))

    def sample(self, point, normal, model):
        ru, rv = self.repeat
        x, y, z = point.T
        if self.mode == "planar":
            a, b, c = ((point-self.minimum)*self.inverse).T
            u = 1-c if self.thin == 0 else a
            v = c if self.thin == 1 else 1-b
            return bilinear(self.image, u*ru, v*rv, self.repeat != (1, 1))
        if self.mode in ("cylinder", "sphere"):
            dx, dy, dz = (point-self.center).T
            # Compute longitude after interpolation, never interpolate across the seam.
            u = .5 + np.arctan2(dx, dz)/(2*np.pi)
            if self.mode == "sphere":
                length = np.sqrt(dx*dx + dy*dy + dz*dz)
                v = np.arccos(np.clip(dy/np.where(length == 0, 1, length), -1, 1))/np.pi
            else:
                v = 1-(y-self.minimum[1])*self.inverse[1]
            return bilinear(self.image, u*ru, v*rv, True)
        # Box mapping uses the transpose of the linear transform to recover
        # object-space normals. The original denominator includes small weights.
        weights = (normal @ model)**4
        total = weights.sum(axis=1)
        out = np.zeros_like(point, dtype=float)
        k = self.big
        for axis, (u, v) in enumerate(((-z*k*ru, 1-y*k*rv), (x*k*ru, z*k*rv),
                                       (x*k*ru, 1-y*k*rv))):
            take = weights[:, axis] > .01*total
            if np.any(take):
                out[take] += bilinear(self.image, u[take], v[take], True)*weights[take, axis, None]
        return out/np.where(total == 0, 1, total)[:, None]


def model_matrix(obj, rotation):
    """Local turn, scale, authored rotation, pivot turns, then world orbit."""
    model = rotation(obj.rotation)*obj.scale
    if obj.local_turn is not None:
        model = model @ obj.local_turn
    for _, left in obj.pivot_turns:
        model = np.asarray(left) @ model
    if obj.world_turn is not None:
        model = np.asarray(obj.world_turn) @ model
    return model


class TexturePlan:
    """One immutable local coordinate stream per view, one decode per visible PNG."""
    def __init__(self, records, root=None):
        self.assets = {}
        self.points = None
        if not any(m.get("texture") for m in records._materials.values()):
            return
        cache = {}
        visible = (o for o in records.instances if o.visible)
        for row, obj in enumerate(visible):
            material = records._materials[obj.material_id]
            src = material.get("texture")
            if not src:
                continue
            if src not in cache:
                cache[src] = load_png(Path(__file__).parent if root is None else root, src)
            local = records.geometries[obj.geometry_id][0]
            if self.points is None:
                self.points = np.zeros_like(records.vertices)
            self.points[slice(*obj.vertex_range)] = local
            self.assets[row] = Mapping.create(cache[src], material, local)
        if self.points is not None:
            self.points.flags.writeable = False

    def bind(self, mesh, rotation):
        if not self.assets:
            return None
        # Only the optional ground extends the vertex arrays past the document.
        local = self.points
        if len(local) != len(mesh[0]):
            local = np.pad(local, ((0, len(mesh[0])-len(local)), (0, 0)))
        objects = [o for o in mesh.records.instances if o.visible]
        maps = {i: (m, model_matrix(objects[i], rotation) if m.mode == "box" else None)
                for i, m in self.assets.items()}
        return local, maps


def modulate(textures, rows, indices, weights, normals, albedo):
    """Apply texture to the existing linear material or interpolated vertex color."""
    local, maps = textures
    for row in np.unique(rows):
        if row not in maps:
            continue
        mapping, model = maps[row]
        mask = rows == row
        xyz = np.einsum("ij,ijk->ik", weights[mask], local[indices[mask]])
        albedo[mask] *= mapping.sample(xyz, normals[mask], model)**2.2
