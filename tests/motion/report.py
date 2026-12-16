"""Validate the motion comparison and summarize the three timing trials."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

PIN = "122de8a48c802065fd8a606f075f2939429d155e"


def require(ok, label):
    if not ok:
        raise ValueError(f"Invalid evidence for {label}")


def timing(rows):
    require(len(rows) == 3 and all(len(r) == 360 and all(type(v) is int and v > 0 for v in r)
                                   for r in rows), "3 trials of 360 frames")
    centers = [median(r) for r in rows]
    tails = [sorted(r)[341] for r in rows]  # nearest rank ceil(.95 * 360)
    return dict(median_ms=round(median(centers)/1e6, 4), worst_p95_ms=round(max(tails)/1e6, 4),
                p95_ms=[round(t/1e6, 4) for t in tails])


def analyze(scene, workers, checks, native, js):
    chess = scene == "chess"
    duration, movers, objects = (60, 108, 109) if chess else (12, 4, 156)
    for data in (checks, native, js):
        require((data["example"], data["duration"], data["size"]) ==
                (scene, duration, [960, 540]), "matched scene")
    require(native["workers"] == js["workers"] == workers and native["cpu"] == js["cpu"],
            "matched host and workers")
    require((native["samples"], native["warmup_laps"], native["timed_laps"],
             native["shadow_size"], native["openblas_threads"]) == (120, 1, 3, 1024, "1"), "settings")
    require(native["source_sha256"][scene+".json"] == js["document_sha256"] and
            checks["upstream"] == PIN and
            checks["first_lap_rgba_depth_sha256"] == js["warmup_rgba_depth_sha256"], "JS reference")
    require(checks["movers"] == native["movers"] == movers and checks["objects"] == objects
            and checks["frames"] == 122 and checks["pixels"] == 122*960*540
            and checks["shadow_texels_per_mode"] == 122*1024**2 and checks["errors"] == 0,
            "full sweep")
    frames = checks["checkpoints"]
    require([c["time"] for c in frames] == [0, duration/4, duration/2, 3*duration/4,
                                            duration, duration/4], "timeline")
    require(frames[1]["sha256"] == frames[5]["sha256"], "backward seek")
    for key in ("rgb", "depth", "faces", "shaded", "shadow"):
        if chess or key != "shadow":
            require(frames[0]["sha256"][key] == frames[4]["sha256"][key], "loop "+key)
    require(0 <= checks["loop_shadow"]["max_abs"] <= (0 if chess else 1e-12), "loop map")
    areas = checks["patch_texels"]
    require(len(areas) == 122 and min(areas) > 0 and max(areas) <= 1024**2, "light rectangles")
    trials = native["trials"]
    result = dict(js=timing(js["trials_ns"]), preview=timing([t["preview_ns"] for t in trials]),
                  prepare_ms=round(native["prepare_ns"]/1e6, 4),
                  preview_setup_ms=round(median(t["preview_setup_ns"] for t in trials)/1e6, 4),
                  process_peak_mib=round(native["rss_kib_linux"]/1024, 2))
    result["preview_over_js"] = round(result["preview"]["median_ms"]/result["js"]["median_ms"], 4)
    modes = {"full", "region", "wide"} if chess else {"full", "region"}
    require(all(set(t["shaded"]) == modes for t in trials), "mode set")
    for mode in sorted(modes):
        samples = [t["shaded"][mode] for t in trials]
        expected = ["area" if mode == "region" and a > 1024**2/4 else
                    ("full" if mode == "full" else "region") for a in areas]
        if mode != "full":
            require(checks["paths"][mode] == Counter(expected) and
                    checks["rebuilds"][mode] == 1, "observed paths")
        for sample in samples:
            require(sample["paths"] == Counter(expected[:120]*3) and
                    sample["rebuilds"] == int(mode != "full"), "timed paths")
            require(all(s < f for s, f in zip(sample["shadow_ns"], sample["frame_ns"], strict=True))
                    and 0 < sample["first_shadow_ns"] < sample["first_ns"], "shadow clock")
        result[mode] = dict(frame=timing([s["frame_ns"] for s in samples]),
                            shadow=timing([s["shadow_ns"] for s in samples]),
                            first_ms=round(median(s["first_ns"] for s in samples)/1e6, 4),
                            retained_bytes=max(s["retained_bytes"] for s in samples),
                            paths_per_lap=dict(Counter(expected[:120])))
    return result


def summary(directory):
    def read(name):
        return json.loads((directory/(name+".json")).read_text())

    result = {}
    builds = set()
    for scene in ("chess", "castle"):
        checks = read(scene+"-checks")
        for workers in (1, 8):
            key = f"{scene}-{workers}"
            native, js = read(key), read("js-"+key)
            builds.add((native["native_sha256"], json.dumps(native["source_sha256"], sort_keys=True),
                        native["cpu"], native["python"], native["numpy"], js["node"]))
            result[key] = analyze(scene, workers, checks, native, js)
    require(len(builds) == 1, "common source, host and build")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    output = args.directory/"summary.json"
    data = summary(args.directory)
    if args.check:
        require(json.loads(output.read_text()) == data, "saved summary")
    else:
        with output.open("x") as stream:
            json.dump(data, stream, indent=2)
            stream.write("\n")
    for key, row in data.items():
        print(key, "preview / JS", row["preview_over_js"], "full p95", row["full"]["frame"]["worst_p95_ms"])


if __name__ == "__main__":
    main()
