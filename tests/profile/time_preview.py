"""Step 06A. Measure plain preview calls and split a separate diagnostic lap."""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic_ns as clock

import numpy as np

from time_shaded import ROOT, HERE, SIZE, cpu3d, digest, metadata, save, times
from preview import Preview
from orbit_update import OrbitPlan


def traced_kernel(directory):
    """Use the production build flags on a disposable copy. Do not edit the checkout."""
    for name in ("build_native.py", "orbit_update.c"):
        shutil.copyfile(ROOT/name, directory/name)
    code = (ROOT/"render_cpu.c").read_text()
    marker = "    if (needs_clip) return needs_clip;"
    if code.count(marker) != 1:
        raise ValueError("Review the preview kernel boundary before profiling")
    prefix = """#define _POSIX_C_SOURCE 200809L
#include <time.h>
static _Thread_local long long last_projection;
long long projection_end(void) { return last_projection; }
"""
    stamp = """    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    last_projection = (long long)ts.tv_sec * 1000000000 + ts.tv_nsec;
"""
    (directory/"render_cpu.c").write_text(prefix + code.replace(marker, stamp + marker))
    subprocess.run([sys.executable, directory/"build_native.py"], check=True)
    path = directory/"_cpu3d.so"
    lib = ct.CDLL(str(path))
    lib.projection_end.restype = ct.c_longlong
    lib.projection_end.argtypes = []
    lib.thread_count.restype = ct.c_int
    if lib.thread_count() != cpu3d.native.threads():
        raise AssertionError("Instrumented worker count changed")
    return lib, digest(path)


def frame_stages(player, lib, t):
    start = clock()
    records = player._pose(t)
    posed = clock()
    updates = player._updates(records)
    lit = clock()
    player._commit(records, updates)
    written = clock()
    rgb = player._frame(None, None)
    end = clock()
    projected = lib.projection_end()
    row = [end-start, posed-start, lit-posed, written-lit, projected-written, end-projected]
    if min(row) <= 0 or sum(row[1:]) != row[0]:
        raise AssertionError("Invalid projection boundary")
    return rgb, row


def make_player(base, variant):
    player = Preview(base, *SIZE, optimize_orbit=variant in ("lighting", "combined"))
    if variant == "pose":
        player._plan = OrbitPlan.create(base, cpu3d.rotation)
    if variant == "lighting":
        player._plan = None
    return player


def retained_bytes(player):
    """Extra persistent ndarray storage unique to the pose and lighting helpers."""
    arrays = {}
    def count(x):
        if isinstance(x, np.ndarray):
            while isinstance(x.base, np.ndarray):
                x = x.base
            arrays[id(x)] = x.nbytes
        elif isinstance(x, (tuple, list)):
            for el in x:
                count(el)
    count(player._batches)
    common = sum(arrays.values())
    for helper in [player._plan, player._flat, *player._smooth]:
        if helper is not None:
            for val in vars(helper).values():
                count(val)
    return sum(arrays.values())-common


def measure(base, timeline, variant, lib, expected):
    start = clock()
    player = make_player(base, variant)
    setup = clock()-start
    plain = player._draw
    traced = lib.preview_v6
    traced.argtypes, traced.restype = plain.argtypes, plain.restype
    rgba = np.full((*SIZE[::-1], 4), 255, 'u1')
    samples, stages = [], []
    for lap in range(-1, 4):
        # Three normal laps have no extra clocks, tracing or hashing. A separate
        # fourth lap uses the one timestamp inserted in the C projection loop.
        player._draw = traced if lap == 3 else plain
        h = hashlib.sha256()
        for i, t in enumerate(timeline):
            if lap == 3:
                rgb, row = frame_stages(player, lib, t)
                stages.append(row)
            else:
                start = clock()
                rgb = player.frame(time=t)
                elapsed = clock()-start
                if lap >= 0:
                    samples.append(elapsed)
                    continue
                if i == 0:
                    first = elapsed
            rgba[:, :, :3] = rgb
            h.update(rgba)
            h.update(player.depth)
        if lap in (-1, 3) and h.hexdigest() != expected:
            raise AssertionError(f"JavaScript RGB/depth mismatch in lap {lap}")
    return dict(setup_ns=setup, first_ns=first, samples_ns=samples, profile_ns=stages,
                pose_plan=player._plan is not None, smooth_batches=len(player._smooth),
                flat_batch=player._flat is not None, extra_array_bytes=retained_bytes(player),
                rgba_depth_sha256=expected)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene", choices=["chess", "castle"])
    p.add_argument("workers", type=int, choices=(1, 8))
    p.add_argument("variant", choices=("reference", "pose", "lighting", "combined"))
    p.add_argument("output", type=Path)
    args = p.parse_args()
    if args.output.exists() or (args.scene == "castle" and args.variant != "combined"):
        p.error("Choose a fresh output path. Castle uses the standard swing path only.")
    report = metadata(args.scene, args.workers, __file__)
    for path in ("orbit_update.py", "orbit_update.c"):
        report["source_sha256"][path] = digest(ROOT/path)
    doc = json.loads((ROOT/(args.scene+".json")).read_text())
    expected = json.loads((HERE.parent/"motion/results"/(args.scene+"-checks.json")).read_text())
    start = clock()
    base = cpu3d.prepare(doc)
    report.update(prepare_ns=clock()-start, variant=args.variant,
                  stages=["total", "pose", "lighting", "write", "project", "raster"])
    with TemporaryDirectory() as tmp:
        lib, report["trace_sha256"] = traced_kernel(Path(tmp))
        report["trials"] = [measure(base, times(doc)[:120], args.variant, lib,
                                    expected["first_lap_rgba_depth_sha256"]) for _ in range(3)]
    save(args, report)


if __name__ == "__main__":
    main()
