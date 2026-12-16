"""Check recorded or freshly generated evidence. --strict also enforces the proposed fixes."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

HERE = Path(__file__).resolve().parent
SCENES = set(("castle chess city desk engine fair garage garden lighthouse neon "
              "phone plush seagrass showcase station watch").split())


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate(folder):
    def load(filename):
        return json.loads((folder / filename).read_text(encoding="utf-8"))

    blockers = []
    checks = load("checks.json")
    for variant in ("stock", "local", "restart32"):
        for workers in (1, 8):
            name = f"{variant}{workers}"
            run = checks[name]
            require(run["workers"] == workers, f"{name} worker count")
            require(run["mismatches"] == {"rgb": 0, "depth": 0}, f"{name} Chess mismatch")
            ms = run["medians_ms"]
            require(len(ms) == 3 and all(math.isfinite(n) and n > 0 for n in ms),
                    f"{name} missing timings")
            print(f"{variant:10}  {workers} worker(s)   {median(ms):.3f} ms   RGB and depth match")
    for row in ("default", "1"):
        png = checks["stock8"]["png"][row]
        require(png["median_ms"] > 0 and png["median_size_bytes"] > 0, "Missing PNG output")
    require(checks["stock8"]["shadedVisibleObjects"] == [109, 109, 109], "Chess visibility")
    probe = checks["corruptionTest"]
    require("1 RGB mismatches, 0 depth mismatches" in probe["summary"],
            "The corruption probe did not detect the one altered pixel")
    if probe["exit"] == 0:
        blockers.append("orbit.py returned success for a corrupted reference")

    py, js = load("ties.json"), load("reference-ties.json")
    for mode in ("fast", "high"):
        require(js[mode]["depth"] == 0.25 and js[mode]["rgb"][0] > js[mode]["rgb"][1],
                f"Unexpected {mode} reference winner")
    require(py["previewDepth"] == py["shadedDepth"] == 0.25, "Coincident boxes have different depths")
    require(py["previewRGB"][0] > py["previewRGB"][1], "Unexpected preview winner")
    if py["shadedID"] != "obj_1" or py["shadedRGB"][0] <= py["shadedRGB"][1]:
        blockers.append("Shaded Python and upstream disagree on the equal-depth winner")

    flags = load("flags.json")
    expected = {(mode, t) for mode in ("fast", "high") for t in (0, .375, .75, 1.125)}
    require(len(flags) == 8 and {(r["quality"], r["t"]) for r in flags} == expected,
            "Expected four Castle times in each of two modes")
    for r in flags:
        if r["t"] == 0:
            require(r["control"] == 0, "Repeated intact Castle frame changed")
            if r["quality"] == "fast":
                require(len(r["individual"]) == 4 and min(r["individual"]) > 0,
                        "A reference flag did not affect any pixels")
        require(r["changed"] > 0 and len(r["perChannelMAE"]) == 3 and
                max(r["perChannelMAE"]) <= 3 < r["peakBlockMAE"],
                "Expected a localized missing-flag error below the whole-image limit")
    print("Castle controls reproduced the blind spot in a whole-image average.")

    motion = load("motion.json")
    require(set(motion) == SCENES, "Incomplete gallery")
    for name, scene in motion.items():
        require(0 <= scene["dynamic"] <= scene["objects"], f"{name} object counts")
        require(0 <= scene["dynamicTriangles"] <= scene["triangles"], f"{name} triangle counts")
        require(scene["returnToZero"] == 0, f"{name} changed after seeking back to zero")
        for key, limit, pct in (("union", 960 * 540, "percentPixels"), ("tiles", 2040, "percentTiles"),
                                ("rows", 540, "percentRows")):
            q = scene[key]
            require(0 <= q["min"] <= q["median"] <= q["p95"] <= q["max"] <= limit,
                    f"{name} invalid {key} statistics")
            require(math.isclose(q["median"] * 100 / limit, scene[pct]), f"{name} invalid {pct}")
    print("All 16 upstream scenes returned to the same fast frame at time zero.")
    return blockers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path, nargs="?", default=HERE / "results")
    parser.add_argument("--strict", action="store_true", help="fail on unresolved renderer defects")
    args = parser.parse_args()
    print(f"Checking {args.results}")
    try:
        blockers = validate(args.results)
    except (ValueError, OSError, KeyError, TypeError, IndexError) as exc:
        parser.error(str(exc))
    for issue in blockers:
        print(f"OPEN  {issue}")
    print(f"Evidence checks passed. {len(blockers)} open renderer defects in these results.")
    return 1 if args.strict and blockers else 0


if __name__ == "__main__":
    raise SystemExit(main())
