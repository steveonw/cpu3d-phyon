"""Recompute the Step 05E report from saved timings and the exactness checks."""
import argparse
import json
from pathlib import Path
from statistics import median

MODES = ("full", "split", "region")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def metric(trials, mode, scope):
    values = [t[mode][scope+"_ns"] for t in trials]
    first = [t[mode]["first_"+scope+"_ns"] for t in trials]
    require(all(len(a) == 360 and all(type(t) is int and t > 0 for t in a) for a in values),
            "Expected 360 positive readings per timed trial")
    require(all(type(t) is int and t > 0 for t in first), "Invalid first sample")
    medians = [median(a) / 1e6 for a in values]
    tails = [sorted(a)[341] / 1e6 for a in values]  # nearest rank, ceil(.95*360)
    return dict(median_ms=round(median(medians), 5), worst_p95_ms=round(max(tails), 5),
                first_median_ms=round(median(first)/1e6, 5),
                trial_medians_ms=[round(x, 5) for x in medians],
                trial_p95_ms=[round(x, 5) for x in tails])


def summarize(folder):
    checks = json.loads((folder/"checks.json").read_text())
    sweep = checks["sweep"]
    rows = sweep["trace"]
    require([r["time"] for r in rows] == [i/80 for i in range(120)]+[1.5, 3, .375],
            "Missing shadow poses or seek")
    require(sweep["paths"] == {"split": 1, "region": 1}, "Unexpected cache reset")
    old = 0
    for row in rows:
        require(row["restored"] == old and 0 < row["drawn"] <= 1024**2, "Incorrect restoration")
        require(row["depth_bytes"] == 8*(1024**2+row["drawn"]), "Incorrect depth bytes")
        old = row["drawn"]
    require(len(checks["controls"]) == 23 and len(checks["removals"]) == 28,
            "Missing edit checks")
    require(checks["off_camera"] == dict(caster_pixels=0, receiver_changes=[504, 324, 324]),
            "Ineffective off-camera test")
    require(0 < sweep["stale_rgb"] == sum(r["stale_rgb"] for r in rows),
            "Ineffective stale shadow test")
    areas = [r["drawn"] for r in rows[:120]]
    sizes = dict(full=0, split=8*1024**2, region=8*(1024**2+max(areas)))
    result = dict(frames=len(rows), controls=len(checks["controls"]), removals=len(checks["removals"]),
                  wrong_rgb_with_previous_map=sweep["stale_rgb"],
                  min_median_max_area_pct=[round(x*100/1024**2, 5)
                                           for x in (min(areas), median(areas), max(areas))],
                  peak_retained_depth_bytes=sizes, times={}, peak_rss_kib_linux={})
    one, eight = [json.loads((folder/f"workers-{n}.json").read_text()) for n in (1, 8)]
    for key in ("cpu", "platform", "python", "numpy", "source_sha256", "native_sha256"):
        require(one[key] == eight[key], f"Worker runs disagree on {key}")
    for n, run in ((1, one), (8, eight)):
        require(run["workers"] == n and run["openblas_threads"] == "1", "Worker settings")
        require(run["size"] == [960, 540] and run["shadow_size"] == 1024 and
                (run["samples"], run["warmup_cycles"], run["measured_cycles"]) == (120, 1, 3),
                "Unexpected workload")
        trials = run["trials"]
        require(len(trials) == 3, "Expected three trials")
        for t in trials:
            require(set(t) == set(MODES), "Missing method")
            for mode, row in t.items():
                require(row["depth_bytes"] == sizes[mode], "Wrong retained depth size")
                require(all(frame >= shadow for frame, shadow in zip(row["frame_ns"],
                                                                     row["shadow_ns"])),
                        "Shadow stage exceeds frame time")
        result["peak_rss_kib_linux"][str(n)] = run["peak_rss_kib_linux"]
        times = result["times"][str(n)] = {}
        for scope in ("shadow", "frame"):
            table = times[scope] = {mode: metric(trials, mode, scope) for mode in MODES}
            for mode in MODES[1:]:
                ratio = table[mode]["median_ms"]/table["full"]["median_ms"]
                table[mode]["median_reduction_pct"] = round(100*(1-ratio), 2)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = summarize(args.folder)
    path = args.folder/"summary.json"
    if args.check:
        require(json.loads(path.read_text()) == result, "Summary differs from saved results")
    else:
        with path.open("x") as stream:
            stream.write(json.dumps(result, indent=2)+"\n")
    for n, times in result["times"].items():
        for scope, row in times.items():
            print(n, scope, *(row[m]["median_ms"] for m in MODES), row["region"]["median_reduction_pct"])
