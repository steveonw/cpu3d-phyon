"""Reproduce Seagrass against the unmodified, pinned JavaScript checkout."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import ROOT, cpu3d, pinned
sys.path.insert(0, str(HERE.parent/"motion"))
from check_motion_scenes import equal, times
from check_gallery import encode, verify_scene


def views(doc):
    cam = doc["camera"]
    rows = [dict(cam, name=f"yaw{i}", yaw=(cam["yaw"]+10*i) % 360) for i in range(36)]
    rows += [dict(name="canopy", yaw=34, pitch=17, distance=17, target=[2, 2.7, -15]),
             dict(name="bed", yaw=-15, pitch=5, distance=4.5, target=[-4, .85, 3])]
    rows.extend(dict(name=f"pose{i}", time=t) for i, t in enumerate(times(doc)))
    # Isolate deformation from camera movement and test a non-grid time.
    rows.extend(dict(rows[36], name=f"fixed{i}", fixed=True, time=t)
                for i, t in enumerate((0, .375, 1.37, 6.9, 12, 18, 24, 1.37)))
    return rows


def verify(root, folder, output):
    pinned(root)
    raw = (ROOT/"seagrass.json").read_bytes()
    equal("unchanged example", raw, (root/"examples/seagrass.json").read_bytes())
    doc = json.loads(raw)
    stills = {"yaw0": "seagrass.png", "canopy": "seagrass-kelp.png", "bed": "seagrass-bed.png"}
    report = verify_scene(root, folder, "seagrass", doc, views(doc), (55, 269223, 204162),
                          lambda o: None, stills, output, cap_label="local_position_atol",
                          camera_path=True)
    rows = {row["view"]: row for row in report["samples"]}
    for a, b in (("pose30", "pose121"), ("fixed2", "fixed7"), ("canopy", "fixed0")):
        if rows[a]["sha256"] != rows[b]["sha256"]:
            raise AssertionError(f"{a} changed on seek to {b}")
    if rows["fixed0"]["sha256"]["faces"] == rows["fixed1"]["sha256"]["faces"]:
        raise AssertionError("No movement in the fixed camera")
    records = cpu3d.prepare(doc)
    wind = [o for o in records.instances if o.wind is not None]
    count = sum(o.vertex_range[1]-o.vertex_range[0] for o in wind)
    equal("wind objects and vertices", (len(wind), count), (49, 208550))
    report["wind"] = dict(objects=len(wind), vertices=count, samples=count*report["views"],
                          world_position_atol=1e-12)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path, help="Write evidence to a new folder")
    args = parser.parse_args()
    if args.workers != cpu3d.native.threads():
        parser.error("Build with OpenMP and match OMP_NUM_THREADS to --workers")
    if args.output:
        args.output.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        report = verify(args.upstream, Path(tmp), args.output)
    text = encode(report)
    if args.output:
        (args.output/"seagrass.json").write_text(text)
    elif text != (HERE/"results/seagrass.json").read_text():
        raise AssertionError("Evidence changed. Use --output to inspect differences")
    print(report["views"], "views,", report["pixel_positions"], "exact pixels")
