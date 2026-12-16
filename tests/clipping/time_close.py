"""Measure the ten close cameras with prepared views and check each frame after timing."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
from statistics import median
import sys
from time import perf_counter_ns

from clip_cases import close_cameras

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d
from preview import Preview


def timing(view, key, rows):
    cameras = close_cameras()
    trials = []
    for trial in range(3):
        samples = []
        for lap in range(-1, 5):
            for cam, row in zip(cameras, rows, strict=True):
                start = perf_counter_ns()
                pixels = view.frame(cam)
                elapsed = perf_counter_ns() - start
                if sha256(pixels.tobytes()).hexdigest() != row[key]:
                    raise AssertionError((key, trial, lap, cam))
                if lap >= 0:
                    samples.append(elapsed)
        trials.append(samples)
    return dict(median_ms=round(median(median(x) for x in trials)/1e6, 4),
                worst_p95_ms=round(max(sorted(x)[47] for x in trials)/1e6, 4),
                trials_ns=trials)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, choices=(1, 8), required=True)
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Set OMP_NUM_THREADS and build the OpenMP library")
    saved = json.loads((HERE / "close-chess.json").read_text())
    w, h = saved["size"]
    doc = json.loads((ROOT / "chess.json").read_text())
    records = cpu3d.prepare(doc)
    fast = Preview(records, w, h)
    shaded = cpu3d.StaticView(records, w, h, backend="native")
    result = dict(worker_limit=args.workers, size=[w, h], python=platform.python_version(),
                  native_sha256=sha256(cpu3d.native._PATH.read_bytes()).hexdigest(),
                  preview=timing(fast, "preview_rgb", saved["trace"]),
                  shaded=timing(shaded, "shaded_rgb", saved["trace"]))
    print(json.dumps(result, indent=2))
