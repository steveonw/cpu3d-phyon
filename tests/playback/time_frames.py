"""Paired Step 06B trials. Only the temporary shader uses dynamic scheduling."""
import argparse
import ctypes as ct
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
import sys
import tempfile
from time import perf_counter_ns as clock

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cpu3d as c

SIZE = 960, 540


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def dynamic_shader(folder):
    """Build an isolated copy. Keep projection, coverage and pixel arithmetic fixed."""
    path = ROOT/"render_cpu.c"
    lib = folder/"dynamic.so"
    subprocess.run(["gcc", "-std=c11", "-O3", "-ffp-contract=off", "-fno-math-errno",
                    "-Wall", "-Wextra", "-shared", "-fPIC", "-fopenmp", "-DCPU3D_DYNAMIC_SHADING", str(path),
                    "-lm", "-o", str(lib)], check=True)
    variant = ct.CDLL(str(lib))
    if variant.thread_count() != c.native.threads() or variant.dynamic_shading_v1() != 2:
        raise ValueError("Worker limits changed")
    variant.shade.argtypes = c.native._LIB.shade.argtypes
    variant.shade.restype = None
    return variant.shade, digest(lib)


def storage(plan):
    """Additional persistent arrays over a prepared base, counting shared buffers once."""
    seen = set()
    def count(obj):
        if id(obj) in seen:
            return 0
        seen.add(id(obj))
        if isinstance(obj, np.ndarray):
            return obj.nbytes if obj.base is None else count(obj.base)
        if isinstance(obj, (list, tuple)):
            return sum(map(count, obj))
        if isinstance(obj, dict):
            return sum(map(count, obj.values()))
        return 0
    m = plan.template
    count(vars(m.records))
    return count((m, m.modes, m.flat_normals, plan.spans,
                  vars(plan.orbit) if plan.orbit else None))


def draw(base, player, t, fresh, control, env, cam):
    start = clock()
    mesh = c.build(base, time=t) if fresh else player.mesh_at(t)
    if control:
        shadow = c._shadow_for(mesh, env, "native")
        rgb = c._draw(mesh, cam, env, *SIZE, "native", shadow)
        row = [clock()-start]
    else:
        ready = clock()
        shadow = c._shadow_for(mesh, env, "native")
        lit = clock()
        camera = c.camera_pass(mesh, cam, *SIZE, "native")
        eye, inv, grid, _, _ = camera
        projected = clock()
        rgb = c._shade(camera.draw_mesh, env, *SIZE, "native", shadow, eye, inv, grid, camera.pieces)
        end = clock()
        row = [end-start, ready-start, lit-ready, projected-lit, end-projected]
    return row, np.asarray(rgb)


def measure(scene, workers, folder):
    doc = json.loads((ROOT/(scene+".json")).read_text())
    timeline = [doc["animation"]["duration"]*i/120 for i in range(120)]
    start = clock()
    base = c.prepare(doc)
    prepare = clock()-start
    stock = c.native._LIB.shade
    shaders = {"fresh": stock, "retained": stock}
    trial_sha = None
    if workers == 8:
        shaders["dynamic"], trial_sha = dynamic_shader(folder)
    orders = list(permutations(shaders))
    trials = []
    for trial in range(3):
        start = clock()
        player = c.AnimatedView(base, *SIZE, backend="native")
        setup = clock()-start
        if player._plan is None:
            raise ValueError("Rebuild the native library")
        out = {mode: [] for mode in shaders}
        first = {}
        hashes = []
        for lap in range(-1, 3):
            h = sha256()
            for i, t in enumerate(timeline):
                frames = {}
                for mode in orders[(i+trial*2+lap) % len(orders)]:
                    c.native._LIB.shade = shaders[mode]
                    row, frames[mode] = draw(base, player, t, mode == "fresh", lap == trial,
                                             doc["environment"], doc["camera"])
                    if lap >= 0:
                        out[mode].append(row)
                    elif i == 0:
                        first[mode] = row[0]
                for mode in shaders:
                    if mode != "fresh" and not np.array_equal(frames[mode], frames["fresh"]):
                        raise AssertionError((scene, workers, mode, t))
                h.update(frames["fresh"])
            hashes.append(h.hexdigest())
            print(scene, workers, trial+1, lap, "matched", flush=True)
        if len(set(hashes)) != 1:
            raise AssertionError("RGB changed between laps")
        trials.append(dict(control_lap=trial, setup_ns=setup, first_ns=first, samples_ns=out,
                           rgb_sha256=hashes[0], extra_array_bytes=storage(player._plan)))
    paths = ("cpu3d.py", "animated_mesh.py", "orbit_update.c", "orbit_update.py",
             "native_backend.py", "scene_records.py", "render_cpu.c", "build_native.py",
             "validation.py", "clipping.py", "tests/playback/time_frames.py", scene+".json")
    return dict(scene=scene, workers=workers, size=SIZE, shadow_size=1024, prepare_ns=prepare,
                python=platform.python_version(), numpy=np.__version__, trials=trials,
                stages=["frame", "mesh", "shadow", "camera", "shade"],
                affinity=sorted(os.sched_getaffinity(0)), openblas=os.getenv("OPENBLAS_NUM_THREADS"),
                wait_policy=os.getenv("OMP_WAIT_POLICY", "default"),
                cpu=next(line.split(":",1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                         if line.startswith("model name")),
                peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                sources={name:digest(ROOT/name) for name in paths},
                native_sha256=digest(c.native._PATH), dynamic_sha256=trial_sha)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", choices=["chess", "castle"])
    parser.add_argument("workers", type=int, choices=[1, 8])
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.workers != c.native.threads():
        parser.error("Need a new output file and the indicated OpenMP worker limit")
    if hasattr(c.native._LIB, "dynamic_shading_v1"):
        parser.error("Use the standard build for the fixed-row control")
    stock = c.native._LIB.shade
    try:
        with tempfile.TemporaryDirectory() as tmp:
            data = measure(args.scene, args.workers, Path(tmp))
    finally:
        c.native._LIB.shade = stock
    with args.output.open("x") as fp:
        json.dump(data, fp, separators=(",", ":"))
        fp.write("\n")


if __name__ == "__main__":
    main()
