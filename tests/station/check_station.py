"""Check the unmodified Station scene against pinned CPU3D fast and fresh shaded frames."""
import argparse
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from station import HERE, cameras, original
from check_castle import cpu3d
sys.path.insert(0, str(HERE.parent / "motion"))
from check_motion_scenes import times
from check_gallery import verify_scene


def views(root, doc):
    camera = doc["camera"]
    rows = [dict(camera, name=f"yaw{i}", yaw=(camera["yaw"]+10*i) % 360)
            for i in range(36)]
    timeline = times(doc)
    rows.extend(dict(cam, name=f"pose{i}", time=t) for i, (t, cam) in
                enumerate(zip(timeline, cameras(root, timeline), strict=True)))
    return rows


def cap_override(source):
    return ([60, 81], 0) if source["id"] == "obj_2" else None


def verify(root, folder, output):
    doc = original(root)
    return verify_scene(root, folder, "station", doc, views(root, doc),
                        (37, 11313, 18876), cap_override, {"yaw0": "station.png"},
                        output, cap_label="cap_x_atol")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path, help="Write the report and preview to a new folder")
    args = parser.parse_args()
    if args.workers != cpu3d.native.threads():
        parser.error("Build with OpenMP and match OMP_NUM_THREADS to --workers")
    if args.output:
        args.output.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        report = verify(args.upstream, Path(tmp), args.output)
    text = json.dumps(report, indent=2)+"\n"
    if args.output:
        (args.output/"station.json").write_text(text)
    elif text != (HERE/"results/station.json").read_text():
        raise AssertionError("Evidence changed. Use --output to inspect the new report")
    print(report["views"], "matched views,", report["pixel_positions"], "pixel positions")
