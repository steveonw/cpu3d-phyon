"""Read either a fresh run or the published measurements, with no native code."""
import argparse
import json
from pathlib import Path
from statistics import median

from run import BASE, MODES, SOURCE, CLIP_SOURCE, PREVIEW_SOURCE, LIGHTING_SOURCE, FOG_SOURCE, PLAYBACK_SOURCE, STATION_SOURCE
from scenes import NAMES


def require(condition, label):
    if not condition:
        raise ValueError(label)


def timing(laps, stock, count):
    require(len(laps) == len(MODES), "wrong number of timed laps")
    require(all(len(lap) == count for lap in laps), "wrong number of poses")
    values = sorted(t for lap in laps for t in lap)
    require(all(type(t) is int and t > 0 for t in values), "invalid duration")
    gains = [100*(1-median(a)/median(b)) for a, b in zip(laps, stock, strict=True)]
    return dict(median_ms=round(median(values)/1e6, 4),
                p95_ms=round(values[(95*len(values)+99)//100-1]/1e6, 4),
                paired_gain_pct=round(median(gains), 2),
                faster_laps=sum(g > 0 for g in gains))


def summarize(folder):
    def read(name):
        return json.loads((folder / name).read_text())
    build = read("build.json")
    source = build["source_sha256"]["render_cpu.c"]
    historical = build["commit"] == BASE and source == SOURCE
    current = build.get("renderer") == "step04" and source == CLIP_SOURCE
    selective = build.get("renderer") == "step04b" and source == PREVIEW_SOURCE
    lighting = build.get("renderer") == "step05b" and source == LIGHTING_SOURCE
    fog = build.get("renderer") == "step05c" and source == FOG_SOURCE
    playback = build.get("renderer") == "step06b" and source == PLAYBACK_SOURCE
    station = build.get("renderer") == "step07a" and source == STATION_SOURCE
    require(historical or current or selective or lighting or fog or playback or station,
            "unexpected renderer revision")
    require(len(set(build["binary_sha256"].values())) == len(MODES), "missing or duplicate binary")
    require(set(build["binary_sha256"]) == set(MODES) and not build["smoke"], "incomplete build")
    inputs, times, memory = {}, {}, {}
    timed = checks = 0
    for n in (1, 8):
        run = read(f"workers-{n}.json")
        require(run["worker_limit"] == n, "worker limit")
        memory[n] = run["process_peak_rss_kib"]
        require([s["scene"] for s in run["scenes"]] == list(NAMES), "incomplete scene list")
        times[n] = {}
        for row in run["scenes"]:
            name = row["scene"]
            raw = row.pop("times_ns")
            require(set(raw) == set(MODES), "missing timing mode")
            count = row["poses"]
            size = (row["width"], row["height"], count)
            require(size == ((768, 512, 36) if name == "chess" else (384, 256, 12)), "wrong workload")
            require(0 < row["single_pixel_runs"] <= row["runs"] <= row["foreground"], "invalid coverage")
            require(0 <= row["reused_pixels"] <= row["foreground"], "invalid reuse count")
            require(bool(row["reused_pixels"]) == (name == "motion"), "unexpected reuse")
            require(bool(row["stationary_rgb_changes"]) == (name == "shadow_motion"), "shadow control")
            require(row == inputs.setdefault(name, row), f"{name} differs across worker limits")
            times[n][name] = {m: timing(raw[m], raw["stock"], count) for m in MODES}
            timed += count*len(MODES)**2
            checks += count*len(MODES)
    return dict(timed_draws=timed, verification_draws=checks,
                timed_candidate_comparisons=timed*(len(MODES)-1)//len(MODES),
                peak_rss_kib=memory, workloads=inputs, times=times)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--check", action="store_true", help="Check a saved summary without overwriting it")
    args = parser.parse_args()
    report = summarize(args.folder)
    path = args.folder / "summary.json"
    text = json.dumps(report, indent=2)+"\n"
    if args.check:
        require(path.read_text() == text, "saved summary differs from measurements")
    else:
        path.write_text(text)
    print(report["timed_draws"], "timed draws.", report["verification_draws"], "verification draws.")
    print("Median paired lap gain (%). Positive means faster.")
    print("Workers Scene", *MODES[1:])
    for n, scenes in report["times"].items():
        for name, row in scenes.items():
            print(n, name, *(row[k]["paired_gain_pct"] for k in MODES[1:]))


if __name__ == "__main__":
    main()
