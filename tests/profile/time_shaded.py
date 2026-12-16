"""Step 06A. Time complete native draws and match cached depth and RGB per pose."""
import argparse
from collections import Counter
import hashlib
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import resource
import sys
from time import perf_counter_ns as clock

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE.parent/"motion"))
from reference_run import times, SIZE, PIN
import cpu3d
from shadow_cache import ShadowCache


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def metadata(scene, workers, script):
    if cpu3d.native.threads() != workers or len(os.sched_getaffinity(0)) < workers:
        raise ValueError("Check native build, OMP_NUM_THREADS and CPU affinity")
    files = ["cpu3d.py", "preview.py", "scene_records.py", "validation.py", "native_backend.py",
             "shadow_cache.py", "render_cpu.c", "clipping.py", "build_native.py", "chess.json",
             "castle.json", "tests/motion/reference_run.py", "tests/motion/time_reference.mjs",
             "tests/profile/time_shaded.py"]
    name = str(Path(script).resolve().relative_to(ROOT))
    if name not in files:
        files.append(name)
    cpu = next(s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
               if s.startswith("model name"))
    return dict(example=scene, workers=workers, cpu=cpu, affinity=sorted(os.sched_getaffinity(0)),
                python=platform.python_version(), numpy=np.__version__, size=SIZE, upstream=PIN,
                openblas=os.environ.get("OPENBLAS_NUM_THREADS"), native_sha256=digest(cpu3d.native._PATH),
                source_sha256={p: digest(ROOT/p) for p in files})


def draw(base, t, camera, env, cache, profile):
    start = clock()
    mesh = cpu3d.build(base, time=t)
    if profile:
        built = clock()
    shadow = cpu3d._shadow_for(mesh, env, "native") if cache is None else cache.update(mesh, env)
    if profile:
        lit = clock()
        result = cpu3d.camera_pass(mesh, camera, *SIZE, "native")
        eye, inv, grid, _, _ = result
        projected = clock()
        image = cpu3d._shade(result.draw_mesh, env, *SIZE, "native", shadow,
                             eye, inv, grid, result.pieces)
    else:
        image = cpu3d._draw(mesh, camera, env, *SIZE, "native", shadow)
    end = clock()
    row = [end-start]
    if profile:
        row.extend([built-start, lit-built, projected-lit, end-projected])
    return row, shadow[3], np.asarray(image)


def trial(doc, base, scene, index):
    movers = [base.instances[i].object_id for i in base.motion_slots]
    modes = {"full": None, "region": ShadowCache(movers)}
    if scene == "chess":
        modes["wide"] = ShadowCache(movers, max_fraction=1)
    orders = list(permutations(modes))
    control = index  # rotate the uninstrumented lap across trials
    data = {k: dict(rows_ns=[], paths=Counter(), retained_bytes=0) for k in modes}
    lap_hashes = []
    for lap in range(-1, 3):
        h = hashlib.sha256()
        for i, t in enumerate(times(doc)[:120]):
            outputs = {}
            for k in orders[(i+lap+2*index) % len(orders)]:
                cache = modes[k]
                row, shadow, rgb = draw(base, t, doc["camera"], doc["environment"], cache,
                                        lap >= 0 and lap != control)
                outputs[k] = shadow, rgb
                entry = data[k]
                if lap == -1 and i == 0:
                    entry["first_ns"] = row[0]
                if lap >= 0:
                    entry["rows_ns"].append(row)
                    entry["paths"][cache.path if cache else "full"] += 1
                if cache:
                    entry["retained_bytes"] = max(entry["retained_bytes"], cache.depth_bytes)
                    entry["rebuilds"] = cache.rebuilds
            for key in modes:
                if key != "full" and not all(np.array_equal(a,b) for a,b in
                                             zip(outputs[key], outputs["full"], strict=True)):
                    raise AssertionError((scene, index, lap, i, key))
            # Only hash the full frame after all stop times. Depth is compared above.
            h.update(outputs["full"][1])
            del outputs, shadow, rgb
        lap_hashes.append(h.hexdigest())
        print(scene, index+1, lap, "verified", flush=True)
    if len(set(lap_hashes)) != 1:
        raise AssertionError("Shaded output depends on profiling or lap")
    return dict(control_lap=control, rgb_sha256=lap_hashes[0], modes=data)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", choices=["chess", "castle"])
    p.add_argument("workers", type=int, choices=(1, 8))
    p.add_argument("output", type=Path)
    args = p.parse_args()
    if args.output.exists():
        p.error("Use a fresh output path")
    return args


def save(args, result):
    result["rss_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with args.output.open("x") as f:
        json.dump(result, f, separators=(",", ":"))
        f.write("\n")


if __name__ == "__main__":
    args = arguments()
    report = metadata(args.scene, args.workers, __file__)
    doc = json.loads((ROOT/(args.scene+".json")).read_text())
    start = clock()
    base = cpu3d.prepare(doc)
    report.update(prepare_ns=clock()-start, movers=len(base.motion_slots),
                  shadow_size=1024, stages=["total", "mesh", "shadow", "camera", "shade"])
    report["trials"] = [trial(doc, base, args.scene, i) for i in range(3)]
    save(args, report)
