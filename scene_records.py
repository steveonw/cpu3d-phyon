"""Shared scene snapshots and optional same-pass pixel ownership."""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json

import numpy as np


@dataclass(frozen=True)
class Instance:
    object_id: str | int
    geometry_id: str
    material_id: str
    position: tuple
    rotation: tuple
    scale: tuple
    visible: bool
    vertex_range: tuple
    face_range: tuple
    bounds: tuple | None
    previous_bounds: tuple | None
    revision: int
    changes: frozenset


@dataclass(frozen=True, eq=False)
class SceneRecords:
    """Instance slots are internal to this snapshot. Only object_id survives edits."""
    document: dict
    instances: tuple
    geometries: dict
    materials: dict
    vertices: np.ndarray
    faces: np.ndarray
    face_instance: np.ndarray
    local_face: np.ndarray
    removed: dict
    retired: frozenset
    changes: frozenset

    def source(self, face):
        """The face index is its submission rank, independent of object/material ID."""
        if face < 0 or face >= len(self.faces):
            raise IndexError("Expected a submitted face")
        obj = self.instances[self.face_instance[face]]
        return obj.object_id, int(self.local_face[face])

    def edit_copy(self):
        """Start an edit with generated IDs retained, without modifying this snapshot."""
        return deepcopy(self.document)


class Mesh(tuple):
    """Preserve the original five-array sequence and expose its source mapping."""
    def __new__(cls, arrays, records):
        mesh = super().__new__(cls, arrays)
        mesh.records = records
        return mesh

    def __getnewargs__(self):
        return tuple(self), self.records


@dataclass(frozen=True, eq=False)
class Visibility:
    """Owned H x W face indices from the draw that produced the returned image."""
    records: SceneRecords
    faces: np.ndarray

    def at(self, x, y):
        if not (0 <= x < self.faces.shape[1] and 0 <= y < self.faces.shape[0]):
            raise IndexError("Pixel outside frame")
        face = self.faces[y, x]
        return None if face < 0 else self.records.source(face)[0]

    def object_ids(self):
        """Resolve scene IDs on demand. None marks the background, including empty frames."""
        ids = np.asarray([i.object_id for i in self.records.instances], dtype=object)
        result = np.full(self.faces.shape, None, dtype=object)
        hit = self.faces >= 0
        result[hit] = ids[self.records.face_instance[self.faces[hit]]]
        return result

    def report(self):
        """Per-object pixel count and (left, top, right, bottom), upper limits exclusive."""
        n = len(self.records.instances)
        y, x = np.nonzero(self.faces >= 0)
        slots = self.records.face_instance[self.faces[y, x]]
        counts = np.bincount(slots, minlength=n)
        lo = np.full((2, n), max(self.faces.shape), dtype=np.int64)
        hi = np.zeros((2, n), dtype=np.int64)
        for axis, coord in enumerate((x, y)):
            np.minimum.at(lo[axis], slots, coord)
            np.maximum.at(hi[axis], slots, coord + 1)
        return {obj.object_id: dict(visible=obj.visible, pixels=int(counts[i]),
                                    bbox=tuple(map(int, (*lo[:, i], *hi[:, i]))) if counts[i] else None)
                for i, obj in enumerate(self.records.instances)}


def _key(data):
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(canonical.encode()).hexdigest()


def _vector(obj, field, default):
    value = np.asarray(obj.get(field, default), dtype=float)
    if field == "scale" and value.ndim == 0:
        value = np.repeat(value, 3)
    if value.shape != (3,) or not np.isfinite(value).all():
        raise ValueError(f"{obj['id']}.{field}: expected three finite numbers")
    return tuple(map(float, value))


def _assign_ids(objects, reserved):
    used = set()
    for i, obj in enumerate(objects):
        key = obj.get("id")
        if key is None:
            continue
        if type(key) not in (int, str) or key == "" or key in used or key in reserved:
            raise ValueError(f"objects[{i}].id: invalid, duplicate or retired ID {key!r}")
        used.add(key)
    counter = 1
    for obj in objects:
        if obj.get("id") is None:
            while f"obj_{counter}" in used or f"obj_{counter}" in reserved:
                counter += 1
            obj["id"] = f"obj_{counter}"
            used.add(obj["id"])
    return used


def prepare_scene(scene, previous, geometry, rotation):
    """Build in submission order. Never sort by resource key or scene ID."""
    if isinstance(scene, SceneRecords):
        if previous is not None:
            raise ValueError("Pass an edited document when specifying previous")
        return scene
    doc = deepcopy(scene)
    objects = doc["objects"]
    old = {r.object_id: r for r in previous.instances} if previous else {}
    retired = previous.retired if previous else frozenset()
    # Allocate anonymous IDs outside both the current and the previous namespace.
    explicit = {o["id"] for o in objects if type(o.get("id")) in (int, str)}
    active = _assign_ids(objects, retired | (old.keys() - explicit))
    removed = {key: old[key].bounds for key in old.keys() - active}
    instances, geometries, materials = [], {}, {}
    vertices, faces, slots, locals_ = [], [], [], []
    v0 = f0 = 0
    for slot, obj in enumerate(objects):
        key = obj["id"]
        prior = old.get(key)
        visible = bool(obj.get("visible", True))
        position = _vector(obj, "position", (0, 0, 0))
        angles = _vector(obj, "rotation", (0, 0, 0))
        scale = _vector(obj, "scale", (1, 1, 1))
        shape = obj.get("shape", {})
        mat = obj.get("material", {})
        gid, mid = _key(shape), _key(mat)
        materials.setdefault(mid, mat)
        changes = set()
        if prior is None:
            changes.add("added")
        else:
            if prior.geometry_id != gid:
                changes.add("geometry")
            if (prior.position, prior.rotation, prior.scale) != (position, angles, scale):
                changes.add("transform")
            if prior.visible != visible:
                changes.add("visibility")
            if prior.material_id != mid:
                before = previous.materials[prior.material_id]
                if before.get("emissive", 0) != mat.get("emissive", 0):
                    changes.add("emission")
                if any(before.get(k) != mat.get(k) for k in (before.keys() | mat.keys()) - {"emissive"}):
                    changes.add("material")
        v1, f1, bounds = v0, f0, None
        if visible:
            if gid not in geometries:
                if previous and gid in previous.geometries:
                    geometries[gid] = previous.geometries[gid]
                else:
                    try:
                        local, indices = geometry(shape)
                    except (KeyError, TypeError, ValueError) as exc:
                        raise ValueError(f"{key}.shape: {exc}") from exc
                    local = local.astype(np.float32).astype(float)
                    local.flags.writeable = indices.flags.writeable = False
                    geometries[gid] = local, indices
            local, indices = geometries[gid]
            world = (local * scale) @ rotation(angles).T + position
            if not np.isfinite(world).all():
                raise ValueError(f"{key}.shape: nonfinite world vertices")
            bounds = (tuple(world.min(0).tolist()), tuple(world.max(0).tolist()))
            vertices.append(world)
            faces.append(indices + v0)
            slots.append(np.full(len(indices), slot, np.int32))
            locals_.append(np.arange(len(indices), dtype=np.int32))
            v1, f1 = v0 + len(world), f0 + len(indices)
        revision = prior.revision + bool(changes) if prior else 1
        instances.append(Instance(key, gid, mid, position, angles, scale, visible,
                                  (v0, v1), (f0, f1), bounds, prior.bounds if prior else None,
                                  revision, frozenset(changes)))
        v0, f0 = v1, f1

    scene_changes = set()
    if previous:
        if list(old) != [r.object_id for r in instances]:
            scene_changes.add("order")
        if previous.document.get("camera") != doc.get("camera"):
            scene_changes.add("camera")
        if previous.document.get("environment") != doc.get("environment"):
            scene_changes.add("environment")
    return SceneRecords(doc, tuple(instances), geometries, materials,
                        np.vstack(vertices) if vertices else np.empty((0, 3)),
                        np.vstack(faces) if faces else np.empty((0, 3), np.int64),
                        np.concatenate(slots) if slots else np.empty(0, np.int32),
                        np.concatenate(locals_) if locals_ else np.empty(0, np.int32),
                        removed, retired.union(removed), frozenset(scene_changes))
