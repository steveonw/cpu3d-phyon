"""Worker subprocess for the Step 03A experiment. Invoke through run.py."""
import ctypes as ct
from hashlib import sha256
import json
from pathlib import Path
import resource
import sys
from time import perf_counter_ns

import numpy as np
from PIL import __version__ as pillow

from run import MODES, digest
from scenes import NAMES, poses


def reusable(old, view, camera):
    """A conservative proof restricted to immutable, prepared Step 03 views."""
    if old is None:
        return None
    prev, cam, _, _ = old
    if (cam != camera or prev._width != view._width or prev._height != view._height
            or prev._env != view._env):
        return None
    if prev is view:
        return np.ones(len(view.records.faces), "u1")
    if prev._shadow is not None or view._shadow is not None:
        return None  # Even stationary receivers may have changed.
    keep = np.zeros(len(view.records.faces), "u1")
    for a, b in zip(prev.records.instances, view.records.instances):
        # Full instance equality includes recipe, transform, object ID and both
        # packed ranges. Reject uncertain correspondences including shifts.
        if a == b and b.visible:
            keep[slice(*b.face_range)] = 1
    return keep


class Draw:
    """Install a shader for one call only. This runs in a private single-caller process."""

    def __init__(self, tmp, workers):
        import cpu3d
        import native_backend as native
        self.native = native
        self.stock = native._LIB.shade
        self.libs = {}
        for mode in MODES[1:]:
            lib = ct.CDLL(str(tmp / (mode+".so")))
            lib.trial.argtypes = self.stock.argtypes + [ct.c_int, ct.c_void_p, ct.c_void_p, ct.c_void_p]
            lib.trial.restype = ct.c_int
            self.libs[mode] = lib
        if any(lib.thread_count() != workers for lib in [native._LIB, *self.libs.values()]):
            raise RuntimeError("Native worker limit mismatch")
        self.setup_size = self.libs["table"].setup_bytes()
        self.old = None
        original = cpu3d.camera_pass

        def capture(*args):
            result = original(*args)
            if result.sources is not None:
                raise ValueError("Astra requires original face indices for its reuse table")
            self.depth = result[3]
            return result
        cpu3d.camera_pass = capture

    def trial(self, *args):
        # All arrays except the optional history were validated by native_backend.
        keep = prior = rgb = None
        if self.mode == "reuse":
            keep = reusable(self.old, self.view, self.camera)
            if keep is not None:
                _, _, prior, rgb = self.old
        def pointer(a):
            return a.ctypes.data if a is not None else None
        if self.libs[self.mode].trial(*args, len(args[2]), pointer(prior), pointer(rgb), pointer(keep)):
            raise MemoryError("Cannot allocate per-face setup table")
        if self.mode == "reuse":
            self.keep = keep
            self.old = self.view, self.camera, args[5], args[-1]

    def draw(self, mode, view, camera):
        self.mode, self.view, self.camera = mode, view, camera
        self.native._LIB.shade = self.stock if mode == "stock" else self.trial
        try:
            start = perf_counter_ns()
            image, owners = view.frame_with_ids(camera)
            elapsed = perf_counter_ns() - start
        finally:
            self.native._LIB.shade = self.stock
        return elapsed, image, self.depth, owners


def fingerprints(image, depth, owners):
    return [sha256(a).hexdigest() for a in
            (image.tobytes(), depth, owners.faces)]


def check(actual, expected, context):
    for channel, a, b in zip(("RGB", "depth", "faces", "IDs"), actual, expected, strict=True):
        if a != b:
            raise AssertionError(f"{context}: {channel} mismatch")


def id_hash(owners):
    # Encode each distinct scene ID once, then hash its per-pixel index.
    ids = [o.object_id for o in owners.records.instances]
    slots = np.full(owners.faces.shape, -1, "i4")
    hit = owners.faces >= 0
    slots[hit] = owners.records.face_instance[owners.faces[hit]]
    h = sha256(json.dumps(ids).encode())
    h.update(slots)
    return h.hexdigest()


def verify(draw, frames, name):
    expected = []
    hits = runs = singles = reused = pairs = 0
    receiver_changes = revealed = 0
    prior = None
    digest_all = sha256()
    draw.old = None
    for i, (view, camera) in enumerate(frames):
        for mode in MODES:
            prev = draw.old
            _, rgb, depth, owners = draw.draw(mode, view, camera)
            hashes = fingerprints(rgb, depth, owners) + [id_hash(owners)]
            if mode == "stock":
                expected.append(hashes)
                digest_all.update("".join(hashes).encode())
                faces = owners.faces
                if not np.array_equal(depth.reshape(faces.shape)>0, faces>=0):
                    raise AssertionError("Inconsistent coverage")
                hits += int((faces>=0).sum())
                if name in ("motion", "shadow_motion"):
                    first = view.records.instances[-1].face_range[0]
                    stationary = (faces >= 0) & (faces < first)
                    if prior is not None:
                        old_face, old_rgb = prior
                        revealed += int((stationary & (old_face >= first)).sum())
                        changed = np.any(np.asarray(rgb) != old_rgb, axis=2)
                        receiver_changes += int((stationary & (faces == old_face) & changed).sum())
                    prior = faces, np.array(rgb)
                for row in faces:
                    edges = np.flatnonzero(np.r_[True, row[1:] != row[:-1], True])
                    lengths = np.diff(edges)[row[edges[:-1]] >= 0]
                    runs += len(lengths)
                    singles += int((lengths == 1).sum())
                    pairs += int((lengths//2).sum())
            else:
                check(hashes, expected[i], f"{name} {mode} pose {i}")
                if mode == "reuse" and draw.keep is not None:
                    f = owners.faces.ravel()
                    hit = (f>=0) & (f==prev[2])
                    reused += int(draw.keep[f[hit]].sum())
    if not hits or (name == "motion" and not reused) or (name != "motion" and reused):
        raise AssertionError(f"Unexpected coverage or temporal behavior for {name}")
    if name in ("motion", "shadow_motion"):
        if not revealed or bool(receiver_changes) != (name == "shadow_motion"):
            raise AssertionError("The sequence did not exercise the expected reveals and shadows")
    return expected, dict(foreground=hits, runs=runs, single_pixel_runs=singles,
                          revealed=revealed, stationary_rgb_changes=receiver_changes,
                          simd_pairs=pairs, reused_pixels=reused, output_sha256=digest_all.hexdigest())


def run_scene(draw, tmp, name, smoke, reverse=False):
    frames = poses(name, tmp, smoke)
    view = frames[0][0]
    w, h, nf = view._width, view._height, len(view.records.faces)
    expected, stats = verify(draw, frames, name)
    result = dict(scene=name, width=w, height=h, triangles=nf, poses=len(frames),
                  shadows=view._shadow is not None, table_bytes=nf*draw.setup_size,
                  history_buffer_bytes=w*h*7, **stats)
    if not smoke:
        # Verification already warmed each path for one lap. Rotate the seven
        # draws so each mode occupies every position once per camera.
        times = {mode: [] for mode in MODES}
        for lap in range(len(MODES)):
            draw.old = None
            for mode in MODES:
                times[mode].append([])
            for i, (current, cam) in enumerate(frames):
                shift = (i + lap) % len(MODES)
                order = MODES[shift:] + MODES[:shift]
                for m in (order[::-1] if reverse else order):
                    ns, image, depth, owners = draw.draw(m, current, cam)
                    times[m][-1].append(ns)
                    # Same immutable scene and exact face indices imply the same IDs.
                    hashes = fingerprints(image, depth, owners)
                    if owners.records is not current.records or hashes != expected[i][:3]:
                        raise AssertionError(f"Timed output changed: {name} {m} lap {lap}, pose {i}")
        result["times_ns"] = times
    draw.old = None
    return result


def edit_checks(draw):
    """Stress cache invalidation in one continuous sequence, including empty views."""
    from copy import deepcopy
    import cpu3d
    from scenes import CAMERA, ENV, room

    draw.old = None
    doc = dict(camera=dict(CAMERA), environment=deepcopy(ENV), objects=room())
    original = deepcopy(doc)
    count = 0

    def compare(view, cam):
        nonlocal count
        for mode in MODES:
            _, image, depth, owners = draw.draw(mode, view, cam)
            values = fingerprints(image, depth, owners) + [id_hash(owners)]
            if mode == "stock":
                target = values
            else:
                check(values, target, f"edit {count} {mode}")
        count += 1

    def make(w=111, h=69, shadows=False):
        return cpu3d.StaticView(doc, w, h, shadows=shadows, backend="native")

    first = make()
    for yaw in (0, 0, 20, 0):
        compare(first, dict(CAMERA, yaw=yaw))
    doc["objects"][0]["material"]["emissive"] = .75
    compare(make(), CAMERA)
    doc["environment"]["light"]["intensity"] = .2
    compare(make(), CAMERA)
    doc["objects"].reverse()
    compare(make(), CAMERA)
    doc["objects"][0]["visible"] = False
    compare(make(), CAMERA)
    for obj in doc["objects"]:
        obj["visible"] = False
    compare(make(), CAMERA)
    doc["objects"].clear()
    compare(make(1, 1), CAMERA)
    doc = original
    compare(make(1, 1), CAMERA)
    compare(make(112, 70, True), CAMERA)
    compare(first, CAMERA)
    draw.old = None
    return count


def main():
    tmp, out = map(Path, sys.argv[1:3])
    workers = int(sys.argv[3])
    config = json.loads((out / "build.json").read_text())
    for mode, expected in config["binary_sha256"].items():
        if digest(tmp / ("_cpu3d.so" if mode == "stock" else mode+".so")) != expected:
            raise RuntimeError("Wrong library")
    sys.path.insert(0, str(tmp))
    draw = Draw(tmp, workers)
    results = []
    for name in NAMES:
        results.append(run_scene(draw, tmp, name, config["smoke"], config.get("reverse", False)))
        print(workers, name, results[-1]["foreground"], "foreground pixels verified", flush=True)
    result = dict(worker_limit=workers, numpy=np.__version__, pillow=pillow, scenes=results,
                  process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if config["smoke"]:
        result["edits_checked"] = edit_checks(draw)
        print(workers, result["edits_checked"], "edit and boundary cases verified", flush=True)
    (out / f"workers-{workers}.json").write_text(json.dumps(result, separators=(",", ":"))+"\n")


if __name__ == "__main__":
    main()
