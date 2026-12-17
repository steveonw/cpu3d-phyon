"""Time complete Python frames. Includes the pose, camera, shadow and Pillow output."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import platform
import random
import sys
from time import perf_counter_ns
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import atmosphere
import cpu3d as c

VIEWS = (0., 3., 9., 15., 21.)
MODES = atmosphere.MODES


def stats(ns):
    ms = np.asarray(ns)/1e6
    return dict(median_ms=round(float(np.median(ms)), 3),
                p95_ms=round(float(np.percentile(ms, 95, method="higher")), 3))


def measure(scene, size, repeats):
    rng = random.Random(712)
    players = {m: c.AnimatedView(scene, *size, backend="native", atmosphere=m) for m in MODES}
    raw = {m: [] for m in MODES}
    hashes = {}
    times = []
    original = atmosphere.apply

    def timed(*args):
        start = perf_counter_ns()
        image = original(*args)
        times.append(perf_counter_ns()-start)
        return image

    for view in players.values():
        view.frame(0, c.camera_at(scene, 0))
    with patch.object(atmosphere, "apply", timed):
        for _ in range(repeats):
            for t in VIEWS:
                order = list(MODES)
                rng.shuffle(order)
                for mode in order:
                    times.clear()
                    start = perf_counter_ns()
                    image = players[mode].frame(t, c.camera_at(scene, t))
                    elapsed = perf_counter_ns()-start
                    digest = sha256(image.tobytes()).hexdigest()
                    if digest != hashes.setdefault(str(t), {}).setdefault(mode, digest):
                        raise AssertionError("Repeated pose changed")
                    if len(times) != (mode != "off"):
                        raise AssertionError("Unexpected atmosphere call count")
                    raw[mode].append([elapsed, sum(times)])
    summary = {m: dict(frame=stats(np.array(a)[:, 0]), effect=stats(np.array(a)[:, 1]))
               for m, a in raw.items()}
    return dict(size=size, summary=summary, rgb_sha256=hashes, frame_and_effect_ns=raw)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--workers", type=int, choices=(1, 8), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repeats < 1 or args.workers != c.native.threads():
        parser.error("Check the native build, OMP_NUM_THREADS and repeat count")
    scene = c.prepare(json.loads((ROOT/"seagrass.json").read_bytes()))
    report = dict(workers=args.workers, views=VIEWS, repeats=args.repeats,
                  python=platform.python_version(), numpy=np.__version__, platform=platform.platform(),
                  scene="seagrass.json", measurements=[])
    for size in [(960, 540), (1920, 1080)]:
        row = measure(scene, size, args.repeats)
        report["measurements"].append(row)
        print(size, row["summary"], flush=True)
    with args.output.open("x") as out:
        json.dump(report, out, indent=2)
        out.write("\n")
