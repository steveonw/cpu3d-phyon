"""Compare the original per-frame light fit with one fixed fit per shot."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import cpu3d as c
from shadow_cache import ShadowCache


def scene(name):
    return c.prepare(json.loads((HERE/(name+".json")).read_bytes()))


def delta(a, b):
    return np.abs(np.asarray(a, dtype=np.int16)-np.asarray(b, dtype=np.int16)).max(axis=2)


def require(condition, *detail):
    if not condition:
        raise AssertionError(detail)


def digest(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def check(name, width, height, times):
    base = scene(name)
    fit = c.fit_shadow(base, times)
    light = np.asarray(fit.direction)
    animated = c.AnimatedView(base, width, height, backend="native", shadow_fit=fit)
    automatic = c.AnimatedView(base, width, height, backend="native")
    clear = c.AnimatedView(base, width, height, False, "native")
    cache = ShadowCache([base.instances[i].object_id for i in base.motion_slots], shadow_fit=fit)
    env = base.document["environment"]
    tracker = c.ShadowTracker()
    live = c.AnimatedView(base, width, height, backend="native", shadow_fit=tracker)
    live_cache = ShadowCache([base.instances[i].object_id for i in base.motion_slots], shadow_fit="live")
    live_fits, live_depths = set(), set()
    live_frames = hashlib.sha256()
    start = {}
    scales, depths = set(), set()
    counts = []
    frames = hashlib.sha256()
    reference = None
    for i, t in enumerate(times):
        mesh = animated.mesh_at(t)
        xyz = mesh[0]
        _, center, scale, _, _ = c._shadow_projection(xyz, light, 1024)
        scales.add((*center, float(scale)))
        fixed, ids = animated.frame_with_ids(t)
        original, other = automatic.frame_with_ids(t)
        require(np.array_equal(ids.faces, other.faces), name, t, "face IDs")
        frames.update(fixed.tobytes())
        tracked, tracked_ids = live.frame_with_ids(t)
        require(np.array_equal(ids.faces, tracked_ids.faces), name, t, "live face IDs")
        live_frames.update(tracked.tobytes())
        live_fits.add(tracker.current)
        live_map = c.shadow_pass(mesh, light, 1024, "native", shadow_fit=tracker.current)
        live_depths.add(digest(live_map[3]))
        for a, b in zip(live_map, live_cache.update(mesh, env)):
            require(np.array_equal(a, b), name, t, "live cache", live_cache.path)
        # Compare the cache with the explicit full depth pass on the same fit.
        fresh = c.shadow_pass(mesh, light, 1024, "native", shadow_fit=fit)
        cached = cache.update(mesh, env)
        for a, b in zip(fresh, cached):
            require(np.array_equal(a, b), name, t, "cache", cache.path)
        depths.add(digest(fresh[3]))
        if reference is None:
            reference = fresh[:3]
        for a, b in zip(fresh[:3], reference):
            require(np.array_equal(a, b), name, t, "light projection")
        if name == "orrery":
            if i in (0, len(times)//2, len(times)-1):
                replay = c.StaticView(base, width, height, time=t, shadow_fit=fit).frame()
                require(np.array_equal(fixed, replay), name, t, "fresh frame")
            if not i:
                first = fixed
            elif i == len(times)-1:
                require(np.array_equal(first, fixed), "orrery loop")
            continue
        invisible = "caster" if name == "panel" else "offscreen"
        require(ids.report()[invisible]["pixels"] == 0, name, t, invisible)
        trio = {"automatic": original, "fixed": fixed, "live": tracked, "disabled": clear.frame(t)}
        if not start:
            start = trio
        row = {"time": t}
        for key, image in trio.items():
            d = delta(image, start[key])
            row[key] = int(np.count_nonzero(d))
            if key == "automatic" and t == 1:
                row["peak_channel_difference"] = int(d.max())
                row["at_least_eight"] = int((d >= 8).sum())
        require(row["disabled"] == 0, name, t, "control")
        if name == "globe":
            require(row["live"] == row["fixed"] == 0, name, t, "unexpected change")
        else:
            require(np.array_equal(original, fixed), name, t, "caster shadow mismatch")
        counts.append(row)
    if name == "globe":
        peak = counts[len(times)//2]
        require((peak["automatic"], peak["at_least_eight"], peak["peak_channel_difference"])
                == (12222, 1422, 25), peak)
        require(len(depths) == len(live_depths) == 1, "stationary caster depth")
    else:
        require(len(depths) > 1 and len(live_depths) > 1, name, "stale shadow")
    if name == "panel":
        require(counts[len(times)//2]["fixed"] == 504, "moving shadow")
        require(counts[len(times)//2]["live"] == 570, "live moving shadow")
    return dict(scene=name, size=[width, height], frames=len(times), seconds=times[-1],
                original_projections=len(scales), fixed_projections=1, depth_maps=len(depths),
                live_projections=len(live_fits), live_depth_maps=len(live_depths),
                live_rgb_sha256=live_frames.hexdigest(),
                projection=dict(center=reference[1].tolist(), scale=reference[2]),
                fixed_rgb_sha256=frames.hexdigest(), changes_from_first_frame=counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.workers or c.native.threads() != args.workers:
        parser.error("Build native and match OMP_NUM_THREADS to --workers")
    short = [i/24 for i in range(49)]
    results = []
    for config in [("globe", 384, 384, short), ("panel", 96, 96, short),
                   ("orrery", 480, 330, [i/4 for i in range(97)])]:
        row = check(*config)
        results.append(row)
        print(row["scene"], row["frames"], row["original_projections"], row["depth_maps"], flush=True)
    args.output.write_text(json.dumps(results, indent=2, allow_nan=False)+"\n")
