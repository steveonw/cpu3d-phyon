"""Shared scene snapshots and optional same-pass pixel ownership."""
from copy import deepcopy
from dataclasses import dataclass, replace
from hashlib import sha256
import json
import math
from types import MappingProxyType

import numpy as np

if __package__:
    from . import validation
    from . import procedural
    from .keyframes import Track, compile_track
else:
    import validation
    import procedural
    from keyframes import Track, compile_track

# Per-source-face material bits, shared with the native renderer.
TWO_SIDED, FLAT, NO_SHADOW = 1, 2, 4


@dataclass(frozen=True)
class Spin:
    axis: tuple
    speed: float
    step: float | None
    pivot: tuple | None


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
    local_turn: tuple | None = None
    orbit: tuple | None = None
    world_turn: tuple | None = None
    bob: tuple | None = None  # Combined world offset after orbit (bob and flow).
    pulse: float | None = None
    track: Track | None = None
    spin: Spin | None = None
    pivot_turns: tuple = ()
    wind: tuple | None = None


@dataclass(frozen=True, eq=False)
class SceneRecords:
    """Instance slots are internal to this snapshot. Only object_id survives edits."""
    _document: dict
    instances: tuple
    _geometries: dict
    _colors: dict
    _seams: dict
    _normals: dict
    _materials: dict
    vertices: np.ndarray
    faces: np.ndarray
    face_instance: np.ndarray
    local_face: np.ndarray
    _removed: dict
    retired: frozenset
    changes: frozenset
    time: float
    swing_slots: tuple
    motion_slots: tuple
    camera_track: Track | None

    @property
    def document(self):
        """An independent JSON copy. In-place edits cannot change this snapshot."""
        return deepcopy(self._document)

    @property
    def materials(self):
        return deepcopy(self._materials)

    @property
    def geometries(self):
        return MappingProxyType(self._geometries)

    @property
    def vertex_colors(self):
        """Optional sRGB triples, keyed by the same recipe ID as positions."""
        return MappingProxyType(self._colors)

    @property
    def removed(self):
        return MappingProxyType(self._removed)

    def local_normals(self, geometry_id):
        """Reference preview normals, including post-displacement seams."""
        if geometry_id in self._normals:
            return self._normals[geometry_id]
        return procedural.normals(*self._geometries[geometry_id], self._seams.get(geometry_id))

    def weld_normals(self, normals, slots=None):
        """Share smooth shaded normals across local seams without changing face IDs."""
        if not self._seams:
            return
        for slot in range(len(self.instances)) if slots is None else slots:
            obj = self.instances[slot]
            groups = self._seams.get(obj.geometry_id)
            if obj.visible and groups is not None:
                procedural.weld(normals[slice(*obj.vertex_range)], groups)

    def face_modes(self):
        """Pack flags once in submission order. Clipped pieces inherit the source byte."""
        by_slot = np.zeros(len(self.instances), np.uint8)
        for i, obj in enumerate(self.instances):
            m = self._materials[obj.material_id]
            by_slot[i] = (TWO_SIDED * m.get("doubleSided", False)
                          | FLAT * m.get("flat", False)
                          | NO_SHADOW * (not m.get("castShadow", True)))
        return by_slot[self.face_instance]

    def source(self, face):
        """Look up a submitted source face, independent of clipped draw order."""
        if face < 0 or face >= len(self.faces):
            raise IndexError("Expected a submitted face")
        obj = self.instances[self.face_instance[face]]
        return obj.object_id, int(self.local_face[face])

    def edit_copy(self):
        """Start an edit with generated IDs retained, without modifying this snapshot."""
        return self.document


class Mesh(tuple):
    """Preserve the original five-array sequence and expose its source mapping."""
    def __new__(cls, arrays, records, modes, flat_normals, colors=None):
        mesh = super().__new__(cls, arrays)
        mesh.records = records
        mesh.modes = modes
        mesh.flat_normals = flat_normals
        mesh.colors = colors  # Linear RGB, including any newly cut vertices.
        return mesh

    def __getnewargs__(self):
        return tuple(self), self.records, self.modes, self.flat_normals, self.colors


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

    def report_rows(self):
        """JSON-friendly rows preserve distinct numeric and string object IDs."""
        return [dict(id=key, **row) for key, row in self.report().items()]


def _key(data, path):
    try:
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{path}: expected finite JSON data") from exc
    return sha256(canonical.encode()).hexdigest()


def _vector(obj, field, default):
    value = obj.get(field, default)
    if field == "scale" and np.isscalar(value):
        value = (value,)*3
    path = f"{obj['id']}.{field}"
    if (not isinstance(value, (tuple, list, np.ndarray)) or
            (isinstance(value, np.ndarray) and value.ndim != 1) or len(value) != 3):
        raise ValueError(f"{path}: expected three finite numbers")
    return tuple(float(validation.number(x.item() if isinstance(x, np.generic) else x,
                                          f"{path}[{i}]")) for i, x in enumerate(value))


def _spin(obj):
    animation = obj.get("animation")
    if not animation or "spin" not in animation:
        return None
    spec = animation["spin"]
    path = f"{obj['id']}.animation.spin"
    if not isinstance(spec, dict):
        raise ValueError(f"{path}: expected an object")
    axis = _vector(dict(spec, id=path), "axis", (0, 1, 0))
    length = math.hypot(*axis)
    if not length or not math.isfinite(length):
        raise ValueError(f"{path}.axis: expected a nonzero direction")
    speed = validation.number(spec.get("speed", 90), path+".speed", -1e5, 1e5)
    step = validation.number(spec["step"], path+".step", .001, 3600) if "step" in spec else None
    pivot = _vector(dict(spec, id=path), "pivot", None) if "pivot" in spec else None
    return Spin(axis, speed, step, pivot)


def _pose_turns(obj, spin, time):
    """Postmultiply local turns and premultiply world turns in authored order."""
    local = None
    pivots = []
    if spin is not None:
        turn = _spin_turn(obj, spin, time)
        if spin.pivot is None:
            local = turn
        elif turn is not None:
            pivots.append((spin.pivot, turn))
    swing, pivot = _swing_turn(obj, time)
    if swing is not None:
        if pivot is not None:
            pivots.append((pivot, swing))
        elif local is None:
            local = swing
        else:
            local = tuple(map(tuple, (np.asarray(local) @ swing).tolist()))
    return local, tuple(pivots)


def _spin_turn(obj, spin, time):
    if spin.step is not None:
        ticks = time / spin.step
        if not math.isfinite(ticks):
            raise ValueError(f"{obj['id']}.animation.spin: time too large for step")
        time = spin.step * math.floor(ticks + 1e-9)
    degrees = spin.speed * time
    if not math.isfinite(degrees):
        raise ValueError(f"{obj['id']}.animation.spin: time too large for speed")
    return _turn(spin.axis, math.hypot(*spin.axis), math.radians(degrees))


def _swing_turn(obj, time):
    """Return the sampled rotation and an optional world-space pivot."""
    animation = obj.get("animation")
    if not isinstance(animation, dict) or "swing" not in animation:
        return None, None
    spec = animation["swing"]
    path = f"{obj['id']}.animation.swing"
    if not isinstance(spec, dict):
        raise ValueError(f"{path}: expected an object")
    pivot = _vector(dict(spec, id=path), "pivot", None) if "pivot" in spec else None
    axis = _vector(dict(spec, id=path), "axis", (0, 1, 0))
    length = math.hypot(*axis)
    if not length or not math.isfinite(length):
        raise ValueError(f"{path}.axis: expected a nonzero direction")
    amplitude = validation.number(spec.get("amplitude", 15), f"{path}.amplitude", 0, 3600)
    angle = math.radians(amplitude * _wave(spec, path, time, 2))
    return _turn(axis, length, angle), pivot


def _wave(spec, path, time, default_period):
    period = validation.number(spec.get("period", default_period), f"{path}.period", .01, 1e4)
    phase = validation.number(spec.get("phase", 0), f"{path}.phase", -1e4, 1e4)
    wave = math.tau * (time / period + phase)
    if not math.isfinite(wave):
        raise ValueError(f"{path}: time too large for this period")
    return math.sin(wave)


def _bob(obj, time):
    animation = obj.get("animation")
    if not isinstance(animation, dict) or "bob" not in animation:
        return None
    spec = animation["bob"]
    path = f"{obj['id']}.animation.bob"
    if not isinstance(spec, dict):
        raise ValueError(f"{path}: expected an object")
    axis = _vector(dict(spec, id=path), "axis", (0, 1, 0))
    length = math.hypot(*axis)
    if not length or not math.isfinite(length):
        raise ValueError(f"{path}.axis: expected a nonzero direction")
    amplitude = validation.number(spec.get("amplitude", .1), f"{path}.amplitude", -1e4, 1e4)
    delta = amplitude * _wave(spec, path, time, 2) / length
    return tuple(x * delta for x in axis)


def _flow(obj, time, bob, scale, pulse):
    """Apply world travel after bob and fade the authored size and sampled light."""
    spec = obj["animation"]["flow"]
    path = f"{obj['id']}.animation.flow"
    if not isinstance(spec, dict):
        raise ValueError(f"{path}: expected an object")
    axis = _vector(dict(spec, id=path), "axis", (1, 0, 0))
    length = math.hypot(*axis)
    if not length or not math.isfinite(length):
        raise ValueError(f"{path}.axis: expected a nonzero direction")
    distance = validation.number(spec.get("distance", 4), path+".distance", .001, 1e4)
    speed = validation.number(spec.get("speed", 2), path+".speed", -1e4, 1e4)
    phase = validation.number(spec.get("phase", 0), path+".phase", -1e4, 1e4)
    fade = validation.number(spec.get("fade", .2), path+".fade", 0, .5)
    cycles = time*speed/distance + phase
    if not math.isfinite(cycles):
        raise ValueError(f"{path}: time too large for speed and distance")
    # Match JS signed remainder followed by wrapping, also at negative times.
    k = (math.fmod(cycles, 1.) + 1.) % 1.
    u = min(1., k/fade, (1.-k)/fade) if fade else 1.
    gain = u*u*(3.-2.*u)
    travel = k*distance/length
    offset = tuple(b + a*travel for b, a in zip(bob or (0, 0, 0), axis))
    if pulse is None:
        pulse = obj["material"].get("emissive", 0)
    return offset, tuple(x*max(.001, gain) for x in scale), pulse*gain


def _pulse(obj, time, emission=None):
    """An instance's sampled emission. A shared material always keeps its base value."""
    animation = obj.get("animation")
    if not isinstance(animation, dict) or "pulse" not in animation:
        return emission
    spec = animation["pulse"]
    path = f"{obj['id']}.animation.pulse"
    if not isinstance(spec, dict):
        raise ValueError(f"{path}: expected an object")
    low = validation.number(spec.get("min", .5), f"{path}.min", 0, 20)
    high = validation.number(spec.get("max", 1.5), f"{path}.max", 0, 20)
    blink = validation.boolean(spec.get("blink", False), f"{path}.blink")
    wave = _wave(spec, path, time, 1.5)
    k = float(wave > 0) if blink else .5 + .5 * wave
    base = obj["material"].get("emissive") if emission is None else emission
    return (base or 1) * (low + (high-low)*k)


def _turn(axis, length, angle):
    if angle == 0:
        return None
    x, y, z = np.array(axis)/length
    # Rodrigues' formula. Store a tuple so snapshot comparisons remain scalar.
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    turn = np.eye(3) + math.sin(angle)*skew + (1-math.cos(angle))*(skew @ skew)
    return tuple(map(tuple, turn.tolist()))


def _wind(obj):
    animation = obj.get("animation") or {}
    if "wind" not in animation:
        return None
    w = animation["wind"]
    path = f"{obj['id']}.animation.wind"
    if not isinstance(w, dict):
        raise ValueError(f"{path}: expected an object")
    strength = validation.number(w.get("strength", .08), path+".strength", 0, 100)
    wavelength = validation.number(w.get("wavelength", 4), path+".wavelength", .01, 1e4)
    speed = validation.number(w.get("speed", 1.5), path+".speed", -1e4, 1e4)
    d = w.get("direction", [1, 0])
    if not isinstance(d, list) or len(d) != 2:
        raise ValueError(f"{path}.direction: expected [x, z]")
    x, z = (validation.number(v, path+".direction") for v in d)
    length = math.hypot(x, z)
    if not length or not math.isfinite(length):
        raise ValueError(f"{path}.direction: expected a nonzero direction")
    return strength, wavelength, speed, x/length, z/length


def _orbit(obj):
    animation = obj.get("animation")
    if not isinstance(animation, dict) or "orbit" not in animation:
        return None
    spec = animation["orbit"]
    path = f"{obj['id']}.animation.orbit"
    if not isinstance(spec, dict):
        raise ValueError(f"{path}: expected an object")
    axis = _vector(dict(spec, id=path), "axis", (0, 1, 0))
    length = math.hypot(*axis)
    if not length or not math.isfinite(length):
        raise ValueError(f"{path}.axis: expected a nonzero direction")
    center = _vector(dict(spec, id=path), "center", (0, 0, 0))
    speed = validation.number(spec.get("speed", 30), f"{path}.speed", -1e5, 1e5)
    return axis, center, speed


def _orbit_turn(orbit, time, cache):
    """One absolute world rotation per distinct axis and speed in this pose."""
    if orbit is None:
        return None
    axis, _, speed = orbit
    key = axis, speed
    if key not in cache:
        degrees = speed*time
        if not math.isfinite(degrees):
            raise ValueError("animation.orbit: time too large for this speed")
        # An exact whole turn returns the original coordinates even at shared edges.
        angle = 0. if degrees % 360 == 0 else math.radians(degrees)
        cache[key] = _turn(axis, math.hypot(*axis), angle)
    return cache[key]


def _readonly(array):
    array.flags.writeable = False
    return array


def _local_mesh(shape, geometry):
    # External mesh adapters return just the two arrays.
    result = geometry(shape)
    local, indices, attributes = (*result, {}) if len(result) == 2 else result
    if (local.ndim != 2 or local.shape[1] != 3 or len(local) == 0 or
            not np.isfinite(local).all() or np.max(np.abs(local)) > np.finfo(np.float32).max):
        raise ValueError("expected finite vertices representable in float32")
    if (indices.ndim != 2 or indices.shape[1] != 3 or indices.dtype.kind not in "iu" or
            (indices.size and (indices.min() < 0 or indices.max() >= len(local)))):
        raise ValueError("invalid triangle indices")
    return (_readonly(local.astype(np.float32).astype(float)), _readonly(indices)), attributes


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


def _world(local, turn, scale, rotation, position, key, orbit, world_turn, bob, pivot_turns, wind, time):
    source = local
    with np.errstate(over="ignore", invalid="ignore"):
        if turn is not None:
            local = local @ np.asarray(turn).T
        for center, matrix in pivot_turns:
            left, pivot = np.asarray(matrix), np.asarray(center)
            rotation = left @ rotation
            position = left @ position + (pivot - left @ pivot)
        if world_turn is not None:
            # Apply the orbit on the left, after local swing and object scale.
            left, center = np.asarray(world_turn), np.asarray(orbit[1])
            rotation = left @ rotation
            position = left @ position + (center - left @ center)
        if bob is not None:
            position = np.add(position, bob)  # World-space translation after orbit.
        world = (local * scale) @ rotation.T + position
    if wind is not None and wind[0]:
        procedural.bend_wind(world, source, wind, time)
    if not np.isfinite(world).all():
        raise ValueError(f"{key}.shape: nonfinite world vertices")
    # For long XYZ blocks avoid a three-element reduction per vertex.
    if len(world) >= 512:
        return world, (tuple(float(axis.min()) for axis in world.T),
                       tuple(float(axis.max()) for axis in world.T))
    return world, (tuple(world.min(0).tolist()), tuple(world.max(0).tolist()))


def _sample(records, time, rotation, *, packed=None):
    """Share topology, recipes and unchanged instances. Never rotate a prior frame.

    A retained preview may supply the common orbit, fresh vertices and exact
    per-slot bounds together. Both paths keep the same edit and revision rules.
    """
    if time == records.time:
        return records
    instances = list(records.instances)
    vertices = records.vertices
    turns, rotations = {}, {}
    moving = set(records.motion_slots)
    for slot, obj in enumerate(instances):
        turn, world_turn, pivot_turns = obj.local_turn, obj.world_turn, obj.pivot_turns
        bob, pulse = obj.bob, obj.pulse
        position, angles, scale = obj.position, obj.rotation, obj.scale
        if packed is not None and slot in moving:
            world_turn = packed[0]
        elif slot in moving:
            authored = records._document["objects"][slot]
            if bob is not None:
                bob = _bob(authored, time)
            if obj.track is not None:
                pose = obj.track.at(time)
                position = pose.get("position", position)
                angles = pose.get("rotation", angles)
                scale = pose.get("scale", scale)
                pulse = _pulse(authored, time, pose.get("emissive"))
            elif pulse is not None:
                pulse = _pulse(authored, time)
            if "flow" in authored["animation"]:
                # Never multiply a previous sample's already faded scale.
                base = _vector(authored, "scale", (1, 1, 1))
                scale = pose.get("scale", base) if obj.track is not None else base
                bob, scale, pulse = _flow(authored, time, bob, scale, pulse)
            turn, pivot_turns = _pose_turns(authored, obj.spin, time)
            world_turn = _orbit_turn(obj.orbit, time, turns)
        if (obj.wind is None and turn == obj.local_turn and pivot_turns == obj.pivot_turns
                and world_turn == obj.world_turn and bob == obj.bob
                and position == obj.position and angles == obj.rotation and scale == obj.scale):
            if pulse != obj.pulse:
                instances[slot] = replace(obj, pulse=pulse, changes=frozenset({"emission"}),
                                          previous_bounds=obj.bounds, revision=obj.revision+1)
            elif obj.changes or obj.previous_bounds != obj.bounds:
                instances[slot] = replace(obj, changes=frozenset(), previous_bounds=obj.bounds)
            continue
        bounds = None
        if packed is not None:
            vertices, bounds = packed[1], packed[2][slot]
        elif obj.visible:
            local = records._geometries[obj.geometry_id][0]
            if angles not in rotations:
                rotations[angles] = rotation(angles)
            world, bounds = _world(local, turn, scale, rotations[angles],
                                   position, obj.object_id, obj.orbit, world_turn, bob, pivot_turns, obj.wind, time)
            if vertices is records.vertices:
                vertices = vertices.copy()
            vertices[slice(*obj.vertex_range)] = world
        changes = {"transform"}
        if pulse != obj.pulse:
            changes.add("emission")
        instances[slot] = replace(obj, position=position, rotation=angles, scale=scale,
                                  local_turn=turn, pivot_turns=pivot_turns, world_turn=world_turn,
                                  bob=bob, pulse=pulse,
                                  bounds=bounds, previous_bounds=obj.bounds,
                                  revision=obj.revision+1, changes=frozenset(changes))
    return replace(records, time=time, vertices=_readonly(vertices), instances=tuple(instances),
                   changes=frozenset(), _removed={})


def prepare_scene(scene, previous, geometry, rotation, time=None):
    """Build in submission order. Never sort by resource key or scene ID."""
    if time is not None:
        time = float(validation.number(time, "time"))
    if isinstance(scene, SceneRecords):
        if previous is not None:
            raise ValueError("Pass an edited document when specifying previous")
        return scene if time is None else _sample(scene, time, rotation)
    if time is None:
        time = previous.time if previous is not None else 0.
    if not isinstance(scene, dict) or not isinstance(scene.get("objects"), list):
        raise ValueError("scene.objects: expected a list")
    doc = deepcopy(scene)
    # Fill missing camera and environment fields with upstream's defaults, so
    # a short agent-written scene renders like alparn/cpu3d. Idempotent.
    doc["camera"] = validation.camera(doc.get("camera"))
    doc["environment"] = validation.environment(doc.get("environment"))
    animation = doc.get("animation")
    if animation is None:
        animation = {}
    if not isinstance(animation, dict):
        raise ValueError("animation: expected an object")
    validation.check_fields(animation, "animation", ("camera", "duration"))
    camera_track = compile_track(animation.get("camera"), "animation.camera", camera=True)
    if camera_track is not None and "position" in doc["camera"]:
        raise ValueError("animation.camera requires an orbit camera")
    objects = doc["objects"]
    for i, obj in enumerate(objects):
        if not isinstance(obj, dict):
            raise ValueError(f"objects[{i}]: expected an object")
        mat = obj.setdefault("material", {})
        if isinstance(mat, dict):
            # Canonicalize before hashing so implicit and explicit gray share a material.
            mat["color"] = validation.color(mat.get("color", "#c8c8c8"),
                                            f"objects[{i}].material.color")
    old = {r.object_id: r for r in previous.instances} if previous else {}
    retired = previous.retired if previous else frozenset()
    # Allocate anonymous IDs outside both the current and the previous namespace.
    explicit = {o["id"] for o in objects if type(o.get("id")) in (int, str)}
    active = _assign_ids(objects, retired | (old.keys() - explicit))
    removed = {key: old[key].bounds for key in old.keys() - active}
    instances, geometries, materials, colors, seams = [], {}, {}, {}, {}
    vertices, faces, slots, locals_ = [], [], [], []
    normals = {}
    swing_slots, motion_slots, turns = [], [], {}
    v0 = f0 = 0
    for slot, obj in enumerate(objects):
        key = obj["id"]
        prior = old.get(key)
        visible = validation.boolean(obj.get("visible", True), f"{key}.visible")
        position = _vector(obj, "position", (0, 0, 0))
        angles = _vector(obj, "rotation", (0, 0, 0))
        scale = _vector(obj, "scale", (1, 1, 1))
        track = compile_track(obj.get("animation"), f"{key}.animation")
        pose = track.at(time) if track else {}
        position = pose.get("position", position)
        angles = pose.get("rotation", angles)
        scale = pose.get("scale", scale)
        spin = _spin(obj)
        turn, pivot_turns = _pose_turns(obj, spin, time)
        orbit = _orbit(obj)
        wind = _wind(obj)
        world_turn = _orbit_turn(orbit, time, turns)
        swinging = isinstance(obj.get("animation"), dict) and "swing" in obj["animation"]
        if swinging:
            swing_slots.append(slot)
        shape = obj.get("shape", {})
        mat = obj.get("material", {})
        validation.material(mat, f"{key}.material")
        bob, pulse = _bob(obj, time), _pulse(obj, time, pose.get("emissive"))
        if "flow" in (obj.get("animation") or {}):
            bob, scale, pulse = _flow(obj, time, bob, scale, pulse)
        if swinging or spin or wind is not None or orbit is not None or bob is not None or pulse is not None or track:
            motion_slots.append(slot)
        try:
            validation.shape(shape)
        except ValueError as exc:
            raise ValueError(f"{key}.shape.{exc}") from exc
        gid, mid = _key(shape, f"{key}.shape"), _key(mat, f"{key}.material")
        materials.setdefault(mid, mat)
        changes = set()
        if prior is None:
            changes.add("added")
        else:
            if prior.geometry_id != gid:
                changes.add("geometry")
            if ((prior.position, prior.rotation, prior.scale) != (position, angles, scale)
                    or prior.local_turn != turn or prior.world_turn != world_turn
                    or prior.orbit != orbit or prior.bob != bob or prior.spin != spin
                    or prior.pivot_turns != pivot_turns or prior.wind != wind
                    or (wind is not None and previous.time != time)):
                changes.add("transform")
            if prior.visible != visible:
                changes.add("visibility")
            if prior.pulse != pulse:
                changes.add("emission")
            if prior.material_id != mid:
                before = previous._materials[prior.material_id]
                if before.get("emissive", 0) != mat.get("emissive", 0):
                    changes.add("emission")
                if any(before.get(k) != mat.get(k) for k in (before.keys() | mat.keys()) - {"emissive"}):
                    changes.add("material")
        v1, f1, bounds = v0, f0, None
        # Validate hidden recipes too. Only visible geometry enters the draw ranges.
        if gid not in geometries:
            if previous and gid in previous._geometries:
                geometries[gid] = previous._geometries[gid]
                if gid in previous._colors:
                    colors[gid] = previous._colors[gid]
                if gid in previous._normals:
                    normals[gid] = previous._normals[gid]
                if gid in previous._seams:
                    seams[gid] = previous._seams[gid]
            else:
                try:
                    geometries[gid], attributes = _local_mesh(shape, geometry)
                except (KeyError, TypeError, ValueError, OverflowError) as exc:
                    raise ValueError(f"{key}.shape: {exc}") from exc
                if "colors" in attributes:
                    colors[gid] = _readonly(attributes["colors"])
                if "normals" in attributes:
                    normals[gid] = _readonly(attributes["normals"])
                if "seams" in attributes:
                    seams[gid] = attributes["seams"]
        if visible:
            local, indices = geometries[gid]
            world, bounds = _world(local, turn, scale, rotation(angles), position, key,
                                   orbit, world_turn, bob, pivot_turns, wind, time)
            vertices.append(world)
            faces.append(indices + v0)
            slots.append(np.full(len(indices), slot, np.int32))
            locals_.append(np.arange(len(indices), dtype=np.int32))
            v1, f1 = v0 + len(world), f0 + len(indices)
        revision = prior.revision + bool(changes) if prior else 1
        instances.append(Instance(key, gid, mid, position, angles, scale, visible,
                                  (v0, v1), (f0, f1), bounds, prior.bounds if prior else None,
                                  revision, frozenset(changes), turn, orbit, world_turn, bob, pulse, track,
                                  spin, pivot_turns, wind))
        v0, f0 = v1, f1

    scene_changes = set()
    if previous:
        if list(old) != [r.object_id for r in instances]:
            scene_changes.add("order")
        if previous._document.get("camera") != doc.get("camera") or previous.camera_track != camera_track:
            scene_changes.add("camera")
        if previous._document.get("environment") != doc.get("environment"):
            scene_changes.add("environment")
    packed = (np.vstack(vertices) if vertices else np.empty((0, 3)),
              np.vstack(faces) if faces else np.empty((0, 3), np.int64),
              np.concatenate(slots) if slots else np.empty(0, np.int32),
              np.concatenate(locals_) if locals_ else np.empty(0, np.int32))
    return SceneRecords(doc, tuple(instances), geometries, colors, seams, normals, materials,
                        *map(_readonly, packed), removed, retired.union(removed),
                        frozenset(scene_changes), time, tuple(swing_slots), tuple(motion_slots), camera_track)
