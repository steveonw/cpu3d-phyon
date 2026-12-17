"""Optional shared-orbit work for a retained preview, with immutable world poses."""
import ctypes as ct

import numpy as np

if __package__:
    from . import native_backend as native
    from .scene_records import _orbit_turn, _sample
    from . import validation
else:
    import native_backend as native
    from scene_records import _orbit_turn, _sample
    import validation


def available():
    return (hasattr(native._LIB, "orbit_translate_v1") and
            hasattr(native._LIB, "orbit_light_v1"))


def _runs(starts, ends, keys):
    """Coalesce consecutive equal transforms without changing submission order."""
    first, last, key = starts[0], ends[0], keys[0]
    for a, b, k in zip(starts[1:], ends[1:], keys[1:], strict=True):
        if a != last or k != key:
            yield slice(first, last), key
            first, key = a, k
        last = b
    yield slice(first, last), key


class OrbitPlan:
    """Reuse scaled local vertices while the authored document stays fixed."""
    @classmethod
    def create(cls, records, rotation):
        moving = [records.instances[i] for i in records.motion_slots]
        if (not available() or len(moving) < 2 or records.swing_slots or
                any(not o.visible or o.wind is not None or o.track is not None or o.bob is not None or o.pulse is not None
                    or o.spin is not None or o.orbit is None or o.orbit != moving[0].orbit for o in moving)):
            return None
        return cls(records, moving, rotation)

    def __init__(self, records, moving, rotation):
        self.orbit = moving[0].orbit
        self.rotation = rotation
        self.positions = np.array([o.position for o in moving], dtype=float)
        self.ranges = np.array([o.vertex_range for o in moving], dtype=np.int64)
        self.bounds = np.empty((len(moving), 2, 3))
        self.local = np.empty_like(records.vertices)
        for obj in moving:
            local = records.geometries[obj.geometry_id][0]
            self.local[slice(*obj.vertex_range)] = local * obj.scale
        a, b = self.ranges.T
        self.runs = [(region, rotation(angles)) for region, angles in
                     _runs(a, b, [o.rotation for o in moving])]
        D = native.pointer("f8")
        self.translate = native._LIB.orbit_translate_v1
        self.translate.argtypes = [ct.c_int, ct.c_int, native.pointer("i8"), D, D, D]
        self.translate.restype = ct.c_int

    def sample(self, records, time):
        if time is None:
            return records
        time = float(validation.number(time, "time"))
        if time == records.time:
            return records
        turn = _orbit_turn(self.orbit, time, {})
        if turn == records.instances[records.motion_slots[0]].world_turn:
            return _sample(records, time, self.rotation)
        vertices = records.vertices.copy()
        positions = self.positions
        left = None if turn is None else np.asarray(turn)
        with np.errstate(over="ignore", invalid="ignore"):
            if left is not None:
                center = np.asarray(self.orbit[1])
                # Batched matrix-vector products retain the single-object rounding.
                positions = (left @ positions[:, :, None])[:, :, 0] + (center - left @ center)
            for region, base in self.runs:
                orient = base if left is None else left @ base
                np.matmul(self.local[region], orient.T, out=vertices[region])
        if self.translate(len(vertices), len(positions), self.ranges, positions, vertices, self.bounds):
            raise ValueError("Invalid orbit bounds or nonfinite world vertices")
        bounds = {slot: (tuple(lo), tuple(hi)) for slot, (lo, hi) in
                  zip(records.motion_slots, self.bounds.tolist(), strict=True)}
        return _sample(records, time, self.rotation, packed=(turn, vertices, bounds))


class SmoothUpdate:
    """Calculate the ten changing attributes before committing any vertex changes."""
    def __init__(self, batch):
        self.first, self.base, self.src, dst, self.local, self.albedo, self.spec = batch
        self.staged = np.empty((len(dst), 10))
        self.rotated = np.empty_like(self.local)
        cuts = np.r_[0, np.flatnonzero(np.diff(dst) != 1)+1, len(dst)]
        self.spans = [(slice(dst[i], dst[j-1]+1), self.staged[i:j])
                      for i, j in zip(cuts[:-1], cuts[1:], strict=True)]
        self.light = native._LIB.orbit_light_v1
        self.light.argtypes = [ct.c_int, ct.c_int, native.pointer("i8")] + [native.pointer("f8")]*7
        self.light.restype = ct.c_int

    def stage(self, records, direction, energy):
        obj = records.instances[self.first]
        orient = self.base if obj.world_turn is None else np.asarray(obj.world_turn) @ self.base
        np.matmul(self.local, orient.T, out=self.rotated)
        if self.light(len(records.vertices), len(self.src), self.src, records.vertices,
                      self.rotated, self.albedo, self.spec, direction, energy, self.staged):
            raise ValueError("Invalid orbital preview data")
        return self.spans
