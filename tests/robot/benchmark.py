"""Time native full, full-sized split and local shadow passes. Run in fresh processes."""
import argparse
from hashlib import sha256
from itertools import permutations
import json
from pathlib import Path
import platform
import resource
import sys
from time import perf_counter_ns

import numpy as np
from PIL import __version__ as pillow

from verify import ROOT, SIZE, controls, verify_walk
import cpu3d
from regional import ShadowCache, full
from robot_scene import MOVING, scene

HERE = Path(__file__).resolve().parent
MODES = ("full", "split", "region")
ORDERS = tuple(permutations(MODES))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def measure(scope, documents, meshes):
    # The same camera, light and snapshot feed every mode in a timed group.
    trials = []
    for trial in range(3):
        modes = dict(split=ShadowCache(MOVING, regional=False), region=ShadowCache(MOVING))
        samples = {m: [] for m in MODES}
        for lap in range(-1, 6):
            for i, doc in enumerate(documents):
                order = ORDERS[(i + lap + 2*trial) % 6]
                if trial == 1:
                    order = order[::-1]
                outputs = {}
                for mode in order:
                    cache = modes.get(mode)
                    start = perf_counter_ns()
                    mesh = cpu3d.build(doc) if scope == "build_frame" else meshes[i]
                    env = doc["environment"]
                    shadow = full(mesh, env) if cache is None else cache.update(mesh, env)
                    if scope == "shadow":
                        result = shadow[3]
                    else:
                        result = cpu3d._draw(mesh, doc["camera"], env, *SIZE, "native", shadow)
                    elapsed = perf_counter_ns() - start
                    if cache and (cache.path != mode or cache.rebuilds != 1):
                        raise RuntimeError(f"Unexpected fallback or rebuild in {mode} at pose {i}")
                    if lap >= 0:
                        samples[mode].append(elapsed)
                    # Each cache has distinct storage. Compare before its next update.
                    outputs[mode] = result
                for mode in MODES[1:]:
                    if not np.array_equal(outputs[mode], outputs["full"]):
                        raise AssertionError(f"{scope}, {mode}, lap {lap}, pose {i}")
        trials.append(samples)
    return trials


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, required=True, choices=(1, 8))
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Build the native renderer and set OMP_NUM_THREADS to the requested limit")
    args.output.mkdir(exist_ok=True, parents=True)
    outfile = args.output / f"workers-{args.workers}.json"
    if outfile.exists():
        parser.error(f"Choose a fresh directory to preserve {outfile}")
    walk = verify_walk()
    checks = controls()
    print(args.workers, "workers verified", len(walk["trace"]), "frames and", len(checks), "controls", flush=True)
    documents = [scene(i) for i in range(12)]
    meshes = [cpu3d.build(doc) for doc in documents]
    times = {}
    for scope in ("shadow", "prepared_frame", "build_frame"):
        times[scope] = measure(scope, documents, meshes)
        print(scope, "passed", flush=True)
    files = [ROOT / name for name in ("cpu3d.py", "clipping.py", "render_cpu.c", "native_backend.py",
                                       "scene_records.py", "validation.py", "build_native.py")]
    files += [HERE / name for name in ("walk.json", "robot_scene.py", "regional.py",
                                       "verify.py", "benchmark.py")]
    cpu = next((line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
                if line.startswith("model name")), "unknown") if Path("/proc/cpuinfo").exists() else "unknown"
    result = dict(worker_limit=args.workers, python=platform.python_version(),
                  numpy=np.__version__, pillow=pillow, cpu=cpu, platform=platform.platform(),
                  native_sha256=digest(cpu3d.native._PATH),
                  source_sha256={str(f.relative_to(ROOT)): digest(f) for f in files},
                  walk=walk, controls=checks,
                  peak_rss_kib_linux=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  times_ns=times)
    with outfile.open("x", encoding="utf-8") as stream:
        json.dump(result, stream, separators=(",", ":"))
        stream.write("\n")


if __name__ == "__main__":
    main()
