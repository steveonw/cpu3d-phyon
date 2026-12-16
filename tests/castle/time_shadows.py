"""Paired native Castle timings for full, split and regional shadow draws."""
import argparse
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import resource
import sys
from time import perf_counter_ns

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d
from shadow_cache import ShadowCache

MODES = ("full", "split", "region")
ORDERS = tuple(permutations(MODES))
FLAGS = ("obj_61", "obj_66", "obj_71", "obj_76")
SIZE = 960, 540
TIMES = [i*1.5/120 for i in range(120)]


def measure(base, camera, env, trial):
    caches = {mode: ShadowCache(FLAGS, regional=mode == "region") for mode in MODES[1:]}
    rows = {mode: dict(shadow_ns=[], frame_ns=[], depth_bytes=0) for mode in MODES}
    for lap in range(-1, 3):
        for i, time in enumerate(TIMES):
            outputs = {}
            for mode in ORDERS[(i+lap+2*trial) % len(ORDERS)]:
                cache = caches.get(mode)
                start = perf_counter_ns()
                mesh = cpu3d.build(base, time=time)
                ready = perf_counter_ns()
                shadow = (cpu3d._shadow_for(mesh, env, "native") if cache is None
                          else cache.update(mesh, env))
                projected = perf_counter_ns()
                image = cpu3d._draw(mesh, camera, env, *SIZE, "native", shadow)
                stop = perf_counter_ns()
                row = rows[mode]
                if cache:
                    if cache.path != mode or cache.rebuilds != 1:
                        raise AssertionError((mode, cache.path, cache.rebuilds))
                    row["depth_bytes"] = max(row["depth_bytes"], cache.depth_bytes)
                if lap == -1 and i == 0:
                    row["first_shadow_ns"] = projected-ready
                    row["first_frame_ns"] = stop-start
                elif lap >= 0:
                    row["shadow_ns"].append(projected-ready)
                    row["frame_ns"].append(stop-start)
                outputs[mode] = shadow[3], np.asarray(image)
            # All maps are live until the next update. Exclude comparisons from time.
            for mode in MODES[1:]:
                for a, b in zip(outputs["full"], outputs[mode], strict=True):
                    if not np.array_equal(a, b):
                        raise AssertionError((mode, lap, time))
        print("Trial", trial+1, "cycle", lap+1, "checked", flush=True)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, required=True, choices=(1, 8))
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Build the native renderer and set OMP_NUM_THREADS to match --workers")
    if args.output.exists():
        parser.error("Use a fresh output path")
    files = ("cpu3d.py", "scene_records.py", "native_backend.py", "render_cpu.c", "castle.json",
             "shadow_cache.py", "tests/castle/time_shadows.py", "clipping.py", "validation.py")
    hashes = {name: sha256((ROOT/name).read_bytes()).hexdigest() for name in files}
    doc = json.loads((ROOT/"castle.json").read_text())
    base = cpu3d.prepare(doc)
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")), "unknown")
    data = dict(workers=args.workers, size=list(SIZE), shadow_size=1024, samples=len(TIMES),
                warmup_cycles=1, measured_cycles=3, python=platform.python_version(),
                numpy=np.__version__, cpu=cpu, platform=platform.machine(),
                openblas_threads=os.environ.get("OPENBLAS_NUM_THREADS"),
                source_sha256=hashes, native_sha256=sha256(cpu3d.native._PATH.read_bytes()).hexdigest(),
                trials=[measure(base, doc["camera"], doc["environment"], i) for i in range(3)],
                peak_rss_kib_linux=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    with args.output.open("x") as f:
        json.dump(data, f, separators=(",", ":"))
        f.write("\n")


if __name__ == "__main__":
    main()
