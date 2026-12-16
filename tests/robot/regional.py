"""Step 03B experiment. One caller per cache. Only opaque native shadow depth."""
import numpy as np

import cpu3d
from scene_records import NO_SHADOW


def direction(env):
    light = env.get("light", {}).get("direction", [.5, .85, .45])
    return cpu3d.unit(np.asarray(light, dtype=float))


def full(mesh, env, resolution=1024):
    if not len(mesh[1]):
        return None
    return cpu3d.shadow_pass(mesh, direction(env), resolution, "native")


class ShadowCache:
    """Cache static casters and draw one union of all moving casters.

    Inputs come from cpu3d.build(). Treat them as immutable. Returned maps are
    borrowed until the next update. Set regional=False for the full-size split
    control, which draws all dynamic casters into a second full resolution map.
    """

    def __init__(self, moving_ids, *, regional=True, max_fraction=.25):
        if not 0 < max_fraction <= 1:
            raise ValueError("Expected a fraction in (0, 1]")
        self.moving_ids = frozenset(moving_ids)
        self.regional = regional
        self.max_fraction = max_fraction
        self.rebuilds = 0
        self.key = self.saved = self.working = self.window = None

    def _reset(self, vertices, faces, light, resolution, key):
        fixed = (vertices, faces)
        matrix, center, scale, depth, size = cpu3d.shadow_pass(fixed, light, resolution, "native")
        projection = (vertices @ matrix)[:, :2]
        self.minimum = projection.min(axis=0)
        self.maximum = projection.max(axis=0)
        self.matrix, self.center, self.scale = matrix, center, scale
        self.saved = depth.reshape(size, size)
        self.working = self.saved.copy()
        self.key = key
        self.window = None
        self.rebuilds += 1

    def _restore(self):
        if self.window is not None:
            self.restored = self.working[self.window].size
            self.working[self.window] = self.saved[self.window]
            self.window = None

    def update(self, mesh, env, resolution=1024):
        cpu3d.native.validate_size(resolution, resolution)
        self.restored = self.drawn = 0
        vertices, faces = mesh[:2]
        records = mesh.records
        light = direction(env)

        def fallback(reason):
            # The cached buffers are untouched. The next eligible update
            # still restores the last region that actually modified them.
            self.path = reason
            self.drawn = resolution**2 if len(faces) else 0
            return full(mesh, env, resolution)

        if not len(faces):
            return fallback("empty")
        if np.any(mesh.modes & NO_SHADOW):
            return fallback("caster-mask")
        fixed = []
        nv = nf = 0
        moving = False
        for obj in records.instances:
            if not obj.visible:
                continue
            if obj.object_id in self.moving_ids:
                moving = True
            elif moving:
                return fallback("interleaved")
            else:
                fixed.append((obj.object_id, obj.geometry_id, obj.position, obj.rotation,
                              obj.scale, obj.local_turn, obj.vertex_range, obj.face_range))
                nv, nf = obj.vertex_range[1], obj.face_range[1]
        if not nf:
            return fallback("no-static")
        key = (resolution, tuple(light), tuple(fixed))
        if self.key != key:
            self._reset(vertices[:nv], faces[:nf], light, resolution, key)

        result = self.matrix, self.center, self.scale, self.working.ravel(), resolution
        if nf == len(faces):
            self._restore()
            self.path = "static"
            return result

        world = vertices[nv:] @ self.matrix
        # The stock projection fits all vertices. It remains unchanged only
        # if the moving geometry stays inside the original light-space extents.
        if (np.any(world[:, :2] < self.minimum) or np.any(world[:, :2] > self.maximum)):
            return fallback("projection")

        xy = (world[:, :2] - self.center) * [self.scale, -self.scale] + resolution/2
        grid = np.floor(xy * 16 + .5).astype(np.int64)
        if self.regional:
            x0, y0 = map(int, np.maximum(0, grid.min(0)//16 - 1))
            x1, y1 = map(int, np.minimum(resolution, grid.max(0)//16 + 2))
            if x1 <= x0 or y1 <= y0 or (x1-x0)*(y1-y0) > self.max_fraction*resolution**2:
                return fallback("area")
            # Snap on the original 1/16-pixel grid before translating the origin.
            grid -= [16*x0, 16*y0]
        else:
            x0 = y0 = 0
            x1 = y1 = resolution
        _, local, _ = cpu3d.native.raster(grid, world[:, 2], faces[nf:] - nv,
                                         x1-x0, y1-y0, shadow=True)
        if self.regional:
            self._restore()
        window = np.s_[y0:y1, x0:x1]
        np.maximum(self.saved[window], local.reshape(y1-y0, x1-x0), out=self.working[window])
        self.window = window
        self.drawn = local.size
        self.path = "region" if self.regional else "split"
        return result
