"""Retain topology, material mapping and static normals for one fixed document."""
import ctypes as ct

import numpy as np

if __package__:
    from . import native_backend as native
    from .orbit_update import OrbitPlan
    from .scene_records import Mesh, _readonly
else:
    import native_backend as native
    from orbit_update import OrbitPlan
    from scene_records import Mesh, _readonly


def _ranges(records):
    """Merge adjacent movers. Object vertex and face blocks never share vertices."""
    spans = []
    for slot in records.motion_slots:
        obj = records.instances[slot]
        if not obj.visible:
            continue
        a, b = obj.vertex_range
        first, end = obj.face_range
        if spans and spans[-1][1] == a and spans[-1][3] == first:
            a, _, first, _ = spans.pop()
        spans.append((a, b, first, end))
    return _readonly(np.asarray(spans, dtype=np.int64).reshape(-1, 4))


class MeshPlan:
    def __init__(self, template, rotation):
        self.template = template
        for array in (*template, template.modes, template.flat_normals):
            if array is not None:
                _readonly(array)
        self.spans = _ranges(template.records)
        # Shaded materials have one row per visible instance, even when shared.
        visible = (i for i, obj in enumerate(template.records.instances) if obj.visible)
        self.pulses = [(row, slot) for row, slot in enumerate(visible)
                       if template.records.instances[slot].pulse is not None]
        self.orbit = OrbitPlan.create(template.records, rotation)
        self.kernel = native._LIB.motion_normals_v1
        d, i = native.pointer("f8"), native.pointer("i8")
        self.kernel.argtypes = [ct.c_int64]*3 + [i, d, i, d, d, ct.c_int]
        self.kernel.restype = ct.c_int

    def sample(self, time, prepare):
        template = self.template
        base = template.records
        records = (self.orbit.sample(base, time) if self.orbit else
                   prepare(base, time=time))
        vertices, faces, normals, ids, materials = template
        if self.pulses:
            materials = materials.copy()
            for row, slot in self.pulses:
                materials[row, 5] = records.instances[slot].pulse
            _readonly(materials)
        flat = template.flat_normals
        if records.vertices is not base.vertices:
            # Only the optional ground grid lies beyond the authored vertices.
            floor = vertices[len(base.vertices):]
            vertices = records.vertices
            if len(floor):
                vertices = _readonly(np.vstack((vertices, floor)))
            normals = normals.copy()
            scratch = flat.copy() if flat is not None else np.empty((len(faces), 3))
            if self.kernel(len(vertices), len(faces), len(self.spans), self.spans,
                           vertices, faces, normals, scratch, flat is not None):
                raise ValueError("Invalid animated mesh range")
            records.weld_normals(normals, records.motion_slots)
            _readonly(normals)
            if flat is not None:
                flat = _readonly(scratch)
        return Mesh((vertices, faces, normals, ids, materials), records, template.modes, flat, template.colors)
