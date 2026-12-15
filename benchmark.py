"""Measure the same render on all available backends, with an RGB check."""
import json
from pathlib import Path
from statistics import median
from time import perf_counter

import numpy as np

import cpu3d


def measure(fn):
    times = []
    for i in range(14):
        start = perf_counter()
        result = fn()
        if i >= 5:
            times.append(1000 * (perf_counter() - start))
    return median(times), np.asarray(result)


def main():
    scene = json.loads(Path(__file__).with_name("chess.json").read_text("utf-8"))
    mesh = cpu3d.build(scene)
    camera, env = scene["camera"], scene["environment"]
    threads = cpu3d.native.threads()
    print("Chess at 768 × 512 with shadows, median of 9 frames after 5 warmups.")
    if threads:
        print(f"Native worker limit {threads}")
    else:
        print("NumPy only. Run python build_native.py for the optional native timings.")
    backends = ["numpy", "hybrid", "native"] if threads else ["numpy"]
    print(f"{'Backend':10} {'Frame ms':>10} {'Speedup':>10} {'Pixels changed':>17} {'Max RGB delta':>15}")
    for backend in backends:
        ms, rgb = measure(lambda: cpu3d.render(mesh, camera, env, backend=backend))
        if backend == "numpy":
            baseline_ms, baseline_rgb = ms, rgb
        delta = np.abs(rgb.astype(np.int16) - baseline_rgb)
        count = np.count_nonzero(delta.any(axis=2))
        print(f"{backend:10} {ms:10.2f} {baseline_ms/ms:9.2f}x {count:17d} {delta.max():15d}",
              flush=True)


if __name__ == "__main__":
    main()
