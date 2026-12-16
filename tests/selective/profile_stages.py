"""Instrument one build. Keep this separate from uninstrumented frame times."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns
from unittest.mock import patch

ROOT = Path(sys.argv[1]).resolve()
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(HERE.parent/"clipping")]
import clipping
import cpu3d
import preview
from fixtures import offscreen
from clip_cases import close_cameras


def profile(p, cameras):
    stages, times = {}, []

    def instrument(obj, name, field):
        fn = getattr(obj, name)

        def wrapped(*args):
            t = perf_counter_ns()
            value = fn(*args)
            stages[field] = stages.get(field, 0) + perf_counter_ns()-t
            return value
        stack.enter_context(patch.object(obj, name, wrapped))

    with ExitStack() as stack:
        instrument(p, "_draw", "native_setup")
        instrument(p, "_projected", "raster")
        instrument(clipping, "_cut", "polygon_cuts")
        if hasattr(p, "_buffer"):
            instrument(p._buffer, "clip", "fallback")
        else:
            instrument(preview, "project", "fallback")
        for i in range(60):
            stages.clear()
            start = perf_counter_ns()
            p.frame(cameras[i % len(cameras)])
            stages["frame"] = perf_counter_ns()-start
            if "fallback" not in stages:
                raise ValueError("Expected a clipped frame")
            stages.setdefault("polygon_cuts", 0)
            stages["other_fallback"] = stages["fallback"]-stages["polygon_cuts"]
            if i >= 10:
                times.append(stages.copy())
    return {key: round(median(t[key] for t in times)/1e6, 4) for key in times[0]}


if __name__ == "__main__":
    if cpu3d.native.threads() != int(os.environ["OMP_NUM_THREADS"]):
        raise ValueError("Check build or OMP_NUM_THREADS")
    doc = json.loads((ROOT/"chess.json").read_text())
    print(json.dumps(dict(workers=cpu3d.native.threads(),
                          crossing=profile(offscreen(doc, "crossing", crossing=1), [None]),
                          rejected=profile(offscreen(doc, "rejected"), [None]),
                          close=profile(preview.Preview(doc, 256, 160), close_cameras())), indent=2))
