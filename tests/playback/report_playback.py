"""Validate the raw Step 06B and Kai trials, including the untimed RGB/depth comparisons."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"profile"))
try:
    from profile_report import PIN, ms, require, stages, stats
finally:
    sys.path.pop(0)

NAMES = ("frame", "mesh", "shadow", "camera", "shade")
KAI = "f9df5f8c6984ce4cc0b0965e3bb4317f70a2948b"
MODELS = {"small": (55550, 111084, "5f829255659df18d77f36b7834fd20d096786fb5"),
          "full": (334644, 668896, "f9ec3d4e243449b4518ceef31909429c2148618d")}


def read(path):
    return json.loads(path.read_text())


def playback(d, scene, n):
    require((d["scene"], d["workers"], d["size"], d["shadow_size"]) ==
            (scene, n, [960, 540], 1024), "Wrong shaded workload")
    require(tuple(d["stages"]) == NAMES and d["openblas"] == "1" and len(d["affinity"]) == n,
            "Wrong stage or worker settings")
    require(bool(d["dynamic_sha256"]) == (n == 8), "Missing dynamic shader or wrong worker count")
    baseline = read(HERE.parent/"profile/results"/f"shade-{scene}-{n}.json")
    trials = d["trials"]
    require([t["control_lap"] for t in trials] == [0, 1, 2], "Wrong control laps")
    modes = ["fresh", "retained"] + (["dynamic"] if n == 8 else [])
    for t in trials:
        require(t["rgb_sha256"] == baseline["trials"][0]["rgb_sha256"], "Shaded RGB changed")
        require(set(t["samples_ns"]) == set(t["first_ns"]) == set(modes), "Wrong playback modes")
        require(t["setup_ns"] > 0 and min(t["first_ns"].values()) > 0, "Missing startup measurements")
    sizes = {t["extra_array_bytes"] for t in trials}
    require(len(sizes) == 1 and min(sizes) > 0, "Inconsistent retained storage")
    results = {}
    for mode in modes:
        times, controls, measured = [], [], []
        for t in trials:
            rows = t["samples_ns"][mode]
            require(all(len(row) == (1 if i//120 == t["control_lap"] else 5)
                        for i, row in enumerate(rows)), "Wrong stage coverage")
            times.append([row[0] for row in rows])
            controls.append([row[0] for row in rows if len(row) == 1])
            measured.append([row for row in rows if len(row) > 1])
        results[mode] = dict(frame=stats(times, 360), control=stats(controls, 120),
                             stages=stages(measured, NAMES, 240),
                             first_ms=ms(median(t["first_ns"][mode] for t in trials)))
    return dict(modes=results, prepare_ms=ms(d["prepare_ns"]), extra_array_bytes=min(sizes),
                setup_ms=ms(median(t["setup_ns"] for t in trials)), peak_mib=round(d["peak_kib"]/1024, 2))


def character(d, model, n):
    require((d["model"], d["workers"], d["views"], d["size"]) ==
            (model, n, 36, [960, 540]), "Wrong Kai workload")
    require((d["vertices"], d["triangles"], d["blob"]) == MODELS[model] and
            (d["kai"], d["upstream"]) == (KAI, PIN), "Different Kai asset or renderer")
    require(len(d["coverage"]) == 36 and min(d["coverage"]) >= 10000 and
            max(d["coverage"]) <= 960*540 and d["errors"] == 0 and len(d["rgb_depth_sha256"]) == 64,
            "Invalid Kai sweep")
    require(d["load_ns"] > 0 and d["setup_ns"] > 0 and len(d["affinity"]) == n, "Invalid setup")
    return dict(preview=stats(d["preview_ns"], 36), js=stats(d["js_ns"], 36),
                load_ms=ms(d["load_ns"]), setup_ms=ms(d["setup_ns"]), peak_mib=round(d["peak_kib"]/1024, 2))


def summarize(play_dir, kai_dir):
    shaded, kai, builds, images = {}, {}, {}, {}
    for n in (1, 8):
        for scene in ("chess", "castle"):
            key = f"{scene}-{n}"
            d = read(play_dir/(key+".json"))
            shaded[key] = playback(d, scene, n)
            build = (d["sources"], d["native_sha256"], d["wait_policy"], d["cpu"], d["python"], d["numpy"])
            require(builds.setdefault(scene, build) == build, "Mixed shaded builds")
        for model in MODELS:
            key = f"{model}-{n}"
            d = read(kai_dir/(key+".json"))
            kai[key] = character(d, model, n)
            build = (d["sources"], d["native_sha256"], d["node"], d["python"], d["numpy"])
            require(builds.setdefault("kai", build) == build, "Mixed Kai builds")
            signature = (d["rgb_depth_sha256"], d["coverage"])
            require(images.setdefault(model, signature) == signature, "Kai changed across workers")
    require(len({b[1] for b in builds.values()}) == 1, "Different native binaries")
    return dict(shaded=shaded, kai=kai)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("playback", type=Path)
    parser.add_argument("kai", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    summary = summarize(args.playback, args.kai)
    target = args.playback/"summary.json"
    if args.check:
        require(read(target) == summary, "Summary is stale")
    else:
        with target.open("x") as f:
            json.dump(summary, f, indent=2)
            f.write("\n")
    for key, case in summary["shaded"].items():
        for mode, row in case["modes"].items():
            print(key, mode, row["frame"]["median_ms"], row["frame"]["worst_p95_ms"])
    for key, case in summary["kai"].items():
        print(key, "preview", case["preview"]["median_ms"], "JS", case["js"]["median_ms"])
