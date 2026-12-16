"""Check Step 06A evidence and summarize the repeated timing distributions."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean, median

PIN = "122de8a48c802065fd8a606f075f2939429d155e"
PROFILES = ("reference", "pose", "lighting", "combined")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def ms(nanos):
    return round(nanos / 1e6, 4)


def stats(trials, count):
    require(len(trials) == 3 and all(len(row) == count and
            all(type(v) is int and v > 0 for v in row) for row in trials), "Unexpected samples")
    centers = [median(row) for row in trials]
    tails = [sorted(row)[(95*count+99)//100 - 1] for row in trials]
    return dict(median_ms=ms(median(centers)), worst_p95_ms=ms(max(tails)),
                medians_ms=list(map(ms, centers)), p95_ms=list(map(ms, tails)))


def stages(trials, names, count):
    for rows in trials:
        require(all(len(row) == len(names) and row[0] == sum(row[1:]) for row in rows),
                "Stage boundaries do not sum to the frame time")
    result = {}
    slow = [sorted(rows, key=lambda row: row[0])[-(count//20):] for rows in trials]
    for i, name in enumerate(names):
        times = [[r[i] for r in rows] for rows in trials]
        entry = stats(times, count)
        tail = mean(r[i] for rows in slow for r in rows)
        entry.update(slow_mean_ms=ms(tail), all_mean_ms=ms(mean(t for row in times for t in row)))
        result[name] = entry
    return result


def verify_common(data, scene, workers):
    require((data["example"], data["workers"], data["size"]) == (scene, workers, [960, 540]),
            "Scene, workers or resolution changed")
    require(data["upstream"] == PIN and data["openblas"] == "1" and
            data["affinity"] == list(range(workers)), "Reference or execution settings changed")
    require(len(data["trials"]) == 3 and data["prepare_ns"] > 0 and data["rss_kib"] > 0,
            "Missing setup or trials")


def preview(data, variant, js):
    require(data["variant"] == variant and
            data["stages"] == ["total", "pose", "lighting", "write", "project", "raster"],
            "Unexpected preview profile")
    trials = data["trials"]
    chess = data["example"] == "chess"
    for trial in trials:
        require(trial["rgba_depth_sha256"] == js["warmup_rgba_depth_sha256"],
                "Mismatched color/depth digest")
        light = chess and variant in ("lighting", "combined")
        require(trial["smooth_batches"] == int(light) and trial["flat_batch"] == light and
                trial["pose_plan"] == (chess and variant in ("pose", "combined")),
                "Wrong implementation selected")
        require(trial["setup_ns"] > 0 and trial["first_ns"] > 0, "Missing startup samples")
    retained = {t["extra_array_bytes"] for t in trials}
    require(len(retained) == 1 and (min(retained) > 0) == (chess and variant != "reference"),
            "Unexpected extra array storage")
    frame = stats([t["samples_ns"] for t in trials], 360)
    return dict(frame=frame, stages=stages([t["profile_ns"] for t in trials], data["stages"], 120),
                prepare_ms=ms(data["prepare_ns"]), setup_ms=ms(median(t["setup_ns"] for t in trials)),
                first_ms=ms(median(t["first_ns"] for t in trials)), extra_array_bytes=min(retained),
                peak_mib=round(data["rss_kib"]/1024, 2))


def shaded(data, checks):
    require(data["movers"] == checks["movers"] and data["shadow_size"] == 1024 and
            data["stages"] == ["total", "mesh", "shadow", "camera", "shade"], "Wrong shaded workload")
    trials = data["trials"]
    modes = ["full", "region"] + (["wide"] if data["example"] == "chess" else [])
    require([t["control_lap"] for t in trials] == [0, 1, 2] and
            all(set(t["modes"]) == set(modes) for t in trials), "Wrong modes or control laps")
    require(len({t["rgb_sha256"] for t in trials}) == 1, "Shaded trials disagree")
    results = {}
    for mode in modes:
        paths = Counter("full" if mode == "full" else
                        "area" if mode == "region" and size > 1024**2//4 else "region"
                        for size in checks["patch_texels"][:120])
        plain, split, all_times, retained, first = [], [], [], [], []
        for t in trials:
            entry = t["modes"][mode]
            require(entry["paths"] == {k: 3*v for k, v in paths.items()} and
                    entry.get("rebuilds", 0) == int(mode != "full"), "Unexpected cache path")
            rows = entry["rows_ns"]
            require(all(len(r) == (1 if i//120 == t["control_lap"] else 5)
                        for i, r in enumerate(rows)), "Wrong timer coverage")
            plain.append([r[0] for r in rows if len(r) == 1])
            split.append([r for r in rows if len(r) > 1])
            all_times.append([r[0] for r in rows])
            retained.append(entry["retained_bytes"])
            first.append(entry["first_ns"])
        require(len(set(retained)) == 1 and (retained[0] == 0) == (mode == "full") and min(first) > 0,
                "Invalid cache storage or setup")
        results[mode] = dict(frame=stats(all_times, 360), control=stats(plain, 120),
                             stages=stages(split, data["stages"], 240), retained_bytes=retained[0],
                             paths_per_lap=dict(paths), first_ms=ms(median(first)))
    return dict(prepare_ms=ms(data["prepare_ns"]), peak_mib=round(data["rss_kib"]/1024, 2), modes=results)


def summary(directory):
    def read(name):
        return json.loads((directory/(name+".json")).read_text())

    builds, hosts, results = {}, set(), {}
    for scene in ("chess", "castle"):
        checks = json.loads((Path(__file__).parent.parent/"motion/results"/(scene+"-checks.json")).read_text())
        require(checks["upstream"] == PIN and checks["frames"] == 122 and checks["errors"] == 0,
                "Missing verified sweep")
        shaded_hashes = set()
        for workers in (1, 8):
            key = f"{scene}-{workers}"
            js, shade = read("js-"+key), read("shade-"+key)
            require((js["example"], js["workers"], js["size"], js["duration"]) ==
                    (scene, workers, checks["size"], checks["duration"]) and
                    js["warmup_rgba_depth_sha256"] == checks["first_lap_rgba_depth_sha256"],
                    "Wrong JavaScript reference")
            modes = PROFILES if scene == "chess" else ("combined",)
            views = {mode: read(mode+"-"+key) for mode in modes}
            for data in [shade, *views.values()]:
                verify_common(data, scene, workers)
                sources = data["source_sha256"]
                require(data["cpu"] == js["cpu"] and sources[scene+".json"] == js["document_sha256"],
                        "Different host or scene bytes")
                hosts.add((js["cpu"], js["node"], data["python"], data["numpy"]))
                for f in ("cpu3d.py", "render_cpu.c", "clipping.py", "native_backend.py",
                          "shadow_cache.py", "tests/motion/time_reference.mjs"):
                    require(sources[f] == shade["source_sha256"][f], "Shared kernel changed")
                kind = "shaded" if data is shade else "preview"
                signature = (sources, data["native_sha256"], data.get("trace_sha256"))
                require(builds.setdefault(kind, signature) == signature, "Mixed builds")
            js_stats = stats(js["trials_ns"], 360)
            views = {mode: preview(data, mode, js) for mode, data in views.items()}
            for v in views.values():
                v["over_js"] = round(v["frame"]["median_ms"] / js_stats["median_ms"], 4)
            shaded_hashes.add(shade["trials"][0]["rgb_sha256"])
            results[key] = dict(js=js_stats, preview=views, shaded=shaded(shade, checks))
        require(len(shaded_hashes) == 1, "Shaded outputs differ across worker counts")
    require(len(hosts) == 1, "Different host or runtimes")
    return results


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    p.add_argument("--check", action="store_true")
    args = p.parse_args()
    output = args.directory/"summary.json"
    result = summary(args.directory)
    if args.check:
        require(json.loads(output.read_text()) == result, "Stale profile summary")
    else:
        with output.open("x") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
    for key, row in result.items():
        print(key, "preview/JS", row["preview"]["combined"]["over_js"],
              "full shaded p95", row["shaded"]["modes"]["full"]["frame"]["worst_p95_ms"])
