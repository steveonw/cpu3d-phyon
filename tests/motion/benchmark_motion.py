"""Step 06. Paired full and cached animation, plus preview on the same timeline."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import permutations
import json
import os
from pathlib import Path
import platform
import resource
from time import perf_counter_ns

import numpy as np

from reference_run import ROOT, SIZE, times
import cpu3d
from preview import Preview
from shadow_cache import ShadowCache


def measure(example, base, camera, env, timeline, trial):
    moving = [base.instances[i].object_id for i in base.motion_slots]
    modes = {"full": None, "region": ShadowCache(moving)}
    if example == "chess":
        modes["wide"] = ShadowCache(moving, max_fraction=1)
    orders = tuple(permutations(modes))
    rows = {name: dict(frame_ns=[], shadow_ns=[], paths=Counter(),
                       rebuilds=0, retained_bytes=0) for name in modes}
    t0 = perf_counter_ns()
    preview = Preview(base, *SIZE)
    setup = perf_counter_ns()-t0
    samples = []
    for lap in range(-1, 3):
        for i, t in enumerate(timeline):
            start = perf_counter_ns()
            preview.frame(time=t)
            elapsed = perf_counter_ns()-start
            if lap >= 0:
                samples.append(elapsed)
            output = {}
            for name in orders[(i+lap+trial*2) % len(orders)]:
                cache = modes[name]
                start = perf_counter_ns()
                mesh = cpu3d.build(base, time=t)
                ready = perf_counter_ns()
                s = cpu3d._shadow_for(mesh, env, "native") if cache is None else cache.update(mesh, env)
                shaded = perf_counter_ns()
                image = cpu3d._draw(mesh, camera, env, *SIZE, "native", s)
                stop = perf_counter_ns()
                row = rows[name]
                if lap == -1 and i == 0:
                    row["first_ns"] = stop-start
                    row["first_shadow_ns"] = shaded-ready
                if lap >= 0:
                    row["shadow_ns"].append(shaded-ready)
                    row["frame_ns"].append(stop-start)
                    row["paths"][cache.path if cache else "full"] += 1
                if cache:
                    row["rebuilds"] = cache.rebuilds
                    row["retained_bytes"] = max(row["retained_bytes"], cache.depth_bytes)
                output[name] = s[3], np.asarray(image)
            # Do not hold a borrowed map across a second update, or time comparisons.
            for name in modes:
                if name != "full" and not all(np.array_equal(a, b) for a, b in
                                              zip(output[name], output["full"], strict=True)):
                    raise AssertionError((example, t, name))
        print(example, "trial", trial+1, "lap", lap+1, "checked", flush=True)
    return dict(preview_setup_ns=setup, preview_ns=samples, shaded=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("example", choices=("chess", "castle"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, required=True, choices=(1, 8))
    args = parser.parse_args()
    if args.workers != cpu3d.native.threads():
        parser.error("Set OMP_NUM_THREADS to the requested worker limit")
    if args.output.exists():
        parser.error("Use a new output path")
    doc = json.loads((ROOT/(args.example+".json")).read_text())
    timeline = times(doc)[:120]
    files = ("cpu3d.py", "scene_records.py", "preview.py", "shadow_cache.py", "render_cpu.c",
             "native_backend.py", "clipping.py", "validation.py", "tests/motion/reference_run.py",
             "tests/motion/benchmark_motion.py", "castle.json", "chess.json")
    start = perf_counter_ns()
    base = cpu3d.prepare(doc)
    setup = perf_counter_ns()-start
    cpu = next(line.split(":", 1)[1].strip() for line in Path("/proc/cpuinfo").read_text().splitlines()
               if line.startswith("model name"))
    data = dict(example=args.example, workers=args.workers, size=list(SIZE), shadow_size=1024,
                duration=doc["animation"]["duration"], samples=120, warmup_laps=1, timed_laps=3,
                cpu=cpu, affinity=sorted(os.sched_getaffinity(0)), python=platform.python_version(),
                numpy=np.__version__, openblas_threads=os.environ.get("OPENBLAS_NUM_THREADS"),
                native_sha256=sha256(cpu3d.native._PATH.read_bytes()).hexdigest(),
                source_sha256={p: sha256((ROOT/p).read_bytes()).hexdigest() for p in files},
                prepare_ns=setup, movers=len(base.motion_slots),
                trials=[measure(args.example, base, doc["camera"], doc["environment"], timeline, i)
                        for i in range(3)], rss_kib_linux=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    with args.output.open("x") as stream:
        json.dump(data, stream, separators=(",", ":"))
        stream.write("\n")


if __name__ == "__main__":
    main()
