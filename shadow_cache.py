"""Experimental native shadow reuse. One caller per cache, no camera culling."""
import numpy as np

if __package__:
    from . import cpu3d
    from .shadow_tracking import LiveProjection, ShadowTracker, tracker
    from .scene_records import NO_SHADOW
else:
    import cpu3d
    from shadow_tracking import LiveProjection, ShadowTracker, tracker
    from scene_records import NO_SHADOW


class ShadowCache:
    """Update signed light depths for a set of stable moving object IDs.

    Use unmodified meshes from cpu3d.build(). A returned map is borrowed until
    the next update. Only depth is cached. Shade every camera pixel afresh.
    With regional=False the moving layer spans the full map for comparison.
    An optional ShadowFit is honored even when the cache falls back to a full draw.
    """

    def __init__(self, moving_ids, *, regional=True, max_fraction=.25, shadow_fit=None):
        if not 0 < max_fraction <= 1:
            raise ValueError("Expected a fraction in (0, 1]")
        self.shadow_fit = tracker(shadow_fit)
        self.moving_ids = frozenset(moving_ids)
        self.regional = regional
        self.max_fraction = max_fraction
        self.rebuilds = 0
        self._key = self._map = self._window = self._backup = None

    @property
    def depth_bytes(self):
        """Persistent depth buffers only, excluding temporary raster storage."""
        return sum(a.nbytes for a in (self._map, self._backup) if a is not None)

    def update(self, mesh, env, resolution=1024):
        cpu3d.native.resolve("native")
        cpu3d.native.validate_size(resolution, resolution)
        self.restored = self.drawn = 0
        vertices, faces = mesh[:2]
        if not len(faces):
            self.path = "empty"
            return None

        env = cpu3d.validation.environment(env)
        light = cpu3d.unit(np.asarray(env["light"]["direction"], float))
        fit = self.shadow_fit
        if isinstance(fit, ShadowTracker):
            fit = fit.update(mesh, light, resolution)
            if fit is None:
                self.path = "no-casters"
                return None
        live = isinstance(fit, LiveProjection)
        records = mesh.records
        # Flags in Castle are interleaved with towers. Split light-space faces
        # by object slot without changing camera order or local face numbers.
        moving = np.array([o.object_id in self.moving_ids for o in records.instances], bool)
        # Faces after the scene's own (the ground floor) are always static.
        dynamic = np.zeros(len(faces), bool)
        dynamic[:len(records.faces)] = moving[records.face_instance]
        casts = (mesh.modes & NO_SHADOW) == 0
        fixed = tuple((o.object_id, o.geometry_id, o.position, o.rotation, o.scale, o.local_turn,
                       o.orbit, o.world_turn, o.bob, o.pivot_turns, o.wind,
                       records.time if o.wind is not None else None,
                       bool(o.face_range[0] < o.face_range[1] and casts[o.face_range[0]]))
                      for i, o in enumerate(records.instances) if not moving[i] and o.visible
                      and (not live or (o.face_range[0] < o.face_range[1] and casts[o.face_range[0]])))
        key = resolution, tuple(light), fixed, len(faces) - len(records.faces), fit

        def fallback(reason):
            # Leave the last backup intact for a subsequent return to this fit.
            self.path = reason
            self.drawn = resolution**2
            return cpu3d.shadow_pass(mesh, light, resolution, "native", shadow_fit=fit)

        if not np.any(~dynamic & casts):
            return fallback("no-static")
        # A noncaster cannot affect a live map. Exclude it from the dynamic
        # grid too, to avoid expanding a patch to its off-screen coordinates.
        ranges = [o.vertex_range for i, o in enumerate(records.instances)
                  if moving[i] and o.visible and
                  (not live or (o.face_range[0] < o.face_range[1] and casts[o.face_range[0]]))]
        if self._key != key:
            # Per-frame fits need the static bounds for the fallback below.
            stationary = np.ones(len(vertices), bool)
            for start, end in ranges:
                stationary[start:end] = False
            matrix, center, scale, xy, z = cpu3d._shadow_projection(
                vertices, light, resolution, fit)
            fixed_xy = (vertices @ matrix)[stationary, :2]
            minimum, maximum = fixed_xy.min(0), fixed_xy.max(0)
        else:
            matrix, center, scale, minimum, maximum = self._projection

        if ranges:
            # Keep the original backup intact when a per-frame fit changes.
            indices = np.concatenate([np.arange(start, end) for start, end in ranges])
            world = vertices[indices] @ matrix
            if isinstance(fit, cpu3d.ShadowFit):
                fit._check_bounds(world[:, :2])
            elif fit is None and (np.any(world[:, :2] < minimum) or np.any(world[:, :2] > maximum)):
                return fallback("projection")

        active = faces[dynamic & casts]
        if len(active):
            points = (world[:, :2]-center)*[scale, -scale] + resolution/2
            # Snap on the global grid first. An integer origin shift preserves
            # the native edge tests and the barycentric depth calculation.
            grid = np.floor(points*16 + .5).astype(np.int64)
            x0 = y0 = 0
            x1 = y1 = resolution
            if self.regional:
                x0, y0 = map(int, np.maximum(0, grid.min(0)//16 - 1))
                x1, y1 = map(int, np.minimum(resolution, grid.max(0)//16 + 2))
                area = (x1-x0)*(y1-y0)
                if x1 <= x0 or y1 <= y0 or area > self.max_fraction*resolution**2:
                    return fallback("area")
                grid -= (16*x0, 16*y0)
            # A global-to-packed lookup is linear even for the 40k-face Chess
            # orbit. Build it only after the area guard accepts the update.
            remap = np.empty(len(vertices), dtype=np.int64)
            remap[indices] = np.arange(len(indices))
            compact = remap[active]
            self.drawn = (x1-x0)*(y1-y0)
            _, local, _ = cpu3d.native.raster(grid, world[:, 2], compact,
                                               x1-x0, y1-y0, shadow=True)
            local = local.reshape(y1-y0, x1-x0)

        if self._key != key:
            _, depth, _ = cpu3d.rasterize(xy, z, faces[~dynamic & casts], resolution,
                                          resolution, "native", shadow=True)
            self._map = depth.reshape(resolution, resolution)
            self._projection = matrix, center, scale, minimum, maximum
            self._key = key
            self._window = self._backup = None
            self.rebuilds += 1
        elif self._backup is not None:
            self.restored = self._backup.size
            self._map[self._window] = self._backup
            self._window = self._backup = None

        result = self._map
        if not len(active):
            self.path = "static"
        elif self.regional:
            # Restore BEFORE saving the next patch, even for overlapping poses.
            # Only the overwritten static rectangle needs a second copy.
            self.path = "region"
            self._window = np.s_[y0:y1, x0:x1]
            patch = self._map[self._window]
            self._backup = patch.copy()
            np.maximum(patch, local, out=patch)
        else:
            self.path = "split"
            result = np.maximum(self._map, local, out=local)
        return matrix, center, scale, result.ravel(), resolution

    def render(self, mesh, camera, env, width=768, height=512, *, capture=False, atmosphere="off",
               texture_root=None):
        """Opt-in native shaded draw. Return an image, plus Visibility if requested."""
        cpu3d.native.validate_size(width, height)
        env = cpu3d.validation.environment(env)
        shadow = self.update(mesh, env)
        return cpu3d._draw(mesh, camera, env, width, height, "native", shadow,
                           capture=capture, atmosphere=atmosphere, texture_root=texture_root)
