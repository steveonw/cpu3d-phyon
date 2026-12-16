"""Recompute the Step 03B summary from raw timings, without building the renderer."""
import argparse
import json
from pathlib import Path
from statistics import median

MODES = ("full", "split", "region")
SCOPES = ("shadow", "prepared_frame", "build_frame")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def metric(trials, mode):
    require(len(trials) == 3, "expected three trials")
    medians, tails = [], []
    for row in trials:
        require(set(row) == set(MODES), "missing shadow mode")
        samples = row[mode]
        require(len(samples) == 72 and all(type(n) is int and n > 0 for n in samples),
                "expected 72 positive nanosecond readings")
        medians.append(median(samples))
        tails.append(sorted(samples)[(95*len(samples)+99)//100-1])
    return dict(median_ms=round(median(medians)/1e6, 5),
                worst_p95_ms=round(max(tails)/1e6, 5),
                trial_medians_ms=[round(m/1e6, 5) for m in medians])


def summarize(folder):
    runs = [json.loads((folder / f"workers-{n}.json").read_text()) for n in (1, 8)]
    for key in ("native_sha256", "source_sha256", "walk", "controls", "cpu", "python", "numpy", "pillow"):
        require(runs[0][key] == runs[1][key], f"worker disagreement on {key}")
    walk = runs[0]["walk"]
    trace = walk["trace"]
    require([row["pose"] for row in trace] == list(range(12)) + [5, 1, 8, 0], "invalid walk order")
    require(walk["map_and_frame_mismatches"] == 0 and
            walk["stationary_changes"] > 0 and walk["stale_shadow_rgb_errors"] > 0,
            "failed comparison or negative control")
    require(walk["camera_size"] == [384, 256] and walk["shadow_size"] == 1024, "dimensions")
    require(walk["checked_modes"] == ["split", "region"], "missing map comparison")
    require(len(runs[0]["controls"]) == 21, "missing edit controls")
    old = 0
    for row in trace:
        require(0 < row["drawn"] <= 1024**2 and old == row["restored"], "invalid restore count")
        require(0 < row["visible_parts"] <= 22 and row["robot_pixels"] > 0, "missing robot")
        old = row["drawn"]
    area = [r["drawn"]*100/1024**2 for r in trace[:12]]
    result = dict(checked_poses=12, seeks=4, controls=21,
                  stationary_changes=walk["stationary_changes"],
                  stale_shadow_rgb_errors=walk["stale_shadow_rgb_errors"],
                  footprint_min_median_max_pct=[round(x, 5) for x in (min(area), median(area), max(area))],
                  shadow_buffer_bytes=2*1024**2*8, times={}, peak_rss_kib_linux={})
    for n, run in zip((1, 8), runs):
        require(run["worker_limit"] == n, "unexpected worker limit")
        require(set(run["times_ns"]) == set(SCOPES), "missing timing scope")
        result["peak_rss_kib_linux"][str(n)] = run["peak_rss_kib_linux"]
        times = result["times"][str(n)] = {}
        for scope in SCOPES:
            trials = run["times_ns"][scope]
            m = {mode: metric(trials, mode) for mode in MODES}
            for mode in MODES[1:]:
                m[mode]["reduction_pct"] = round(100*(1-m[mode]["median_ms"]/m["full"]["median_ms"]), 2)
            times[scope] = m
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = summarize(args.folder)
    path = args.folder / "summary.json"
    if args.check:
        require(json.loads(path.read_text()) == result, "saved summary differs from measurements")
    else:
        with path.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
    print("Worker limit, scope, full / split / regional medians (ms), regional reduction (%)")
    for n, rows in result["times"].items():
        for label, row in rows.items():
            print(n, label, *(row[m]["median_ms"] for m in MODES), row["region"]["reduction_pct"])
