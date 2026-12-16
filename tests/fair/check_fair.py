"""Check the original Fair rides, flow, cut surfaces, key boundaries and camera path."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import ROOT, cpu3d, pinned
sys.path.insert(0, str(HERE.parent/"motion"))
from check_motion_scenes import times
from check_gallery import verify_scene

WHEEL = dict(yaw=6, pitch=3, distance=26, target=[-14, 11.5, -4])
BALLOONS = dict(yaw=12, pitch=3, distance=32, target=[4.5, 12, 16])


def views(doc):
    cam = doc["camera"]
    rows = [dict(cam, name=f"yaw{i}", yaw=(cam["yaw"]+10*i) % 360) for i in range(36)]
    rows.extend([dict(WHEEL, name="wheel"), dict(BALLOONS, name="balloons"),
                 dict(name="canopy", yaw=22, pitch=15, distance=17, target=[12, 4, 4]),
                 dict(name="rails", yaw=48, pitch=14, distance=14, target=[30, 10, -31])])
    timeline = times(doc)
    rows.extend(dict(name=f"pose{i}", time=t) for i, t in enumerate(timeline))
    keys = {k["t"] for obj in doc["objects"] for k in obj.get("animation", {}).get("keys", [])}
    rows.extend(dict(name=f"key{i}", time=t) for i, t in enumerate(sorted(keys-set(timeline))))
    for label, camera, samples in (
        ("ride", WHEEL, (0, .75, 2.25, 6, 12, 18, 24, .75)),
        ("float", BALLOONS, (0, .72, 1.44, 6, 10.56, 11.28, 11.999, 12, 12.001, .72))
    ):
        rows.extend(dict(camera, fixed=True, name=f"{label}{i}", time=t) for i, t in enumerate(samples))
    return rows


def cap_override(source):
    # Only the cap center coordinates that have platform-dependent trig residuals.
    if source["id"] in ("obj_10", "obj_13"):
        return ([15, 21, 43, 103, 109, 175, 191, 197, 241, 279, 285, 329],
                [1, 1, 1, 0, 0, 1, 1, 1, 0, 0, 0, 1])
    shape = source["shape"]
    if shape["type"] == "radial":
        shape = shape["shape"]
    if shape["type"] == "cylinder" and shape.get("segments") == 6:
        return [18, 25], 2


def verify(root, folder, output):
    pinned(root)
    raw = (ROOT/"fair.json").read_bytes()
    if raw != (root/"examples/fair.json").read_bytes():
        raise ValueError("Use the unchanged Fair example")
    doc = json.loads(raw)
    report = verify_scene(root, folder, "fair", doc, views(doc), (339, 62738, 98046),
                          cap_override, {"yaw0": "fair.png", "wheel": "fair-wheel.png",
                                         "canopy": "fair-canopy.png", "rails": "fair-rails.png"},
                          output, cap_label="cap_center_atol", camera_path=True,
                          normal_atol={"obj_10": 1e-14, "obj_13": 1e-14})
    rows = {row["view"]: row for row in report["samples"]}
    for a, b in (("ride1", "ride7"), ("float1", "float9"), ("pose30", "pose121")):
        if rows[a]["sha256"] != rows[b]["sha256"]:
            raise AssertionError("Backward seek changed "+a)
    return report


def encode(report):
    """Keep the GitHub evidence small and put each view on a single line."""
    fields = []
    for name, value in report.items():
        if name in ("objects", "samples"):
            lines = (json.dumps(row, separators=(",", ":")) for row in value)
            content = "[\n    " + ",\n    ".join(lines) + "\n  ]"
        else:
            content = json.dumps(value)
        fields.append(json.dumps(name)+": "+content)
    return "{\n  " + ",\n  ".join(fields) + "\n}\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path, help="Write report and previews to a new folder")
    args = parser.parse_args()
    if args.workers != cpu3d.native.threads():
        parser.error("Build with OpenMP and match OMP_NUM_THREADS to --workers")
    if args.output:
        args.output.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        report = verify(args.upstream, Path(tmp), args.output)
    text = encode(report)
    if args.output:
        (args.output/"fair.json").write_text(text)
    elif text != (HERE/"results/fair.json").read_text():
        raise AssertionError("Evidence changed. Use --output to inspect the new report")
    print(report["views"], "matched views,", report["pixel_positions"], "pixel positions")
