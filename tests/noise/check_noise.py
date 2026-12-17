"""Compare terrain, fur and complete moving scenes to the pinned JS renderer."""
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
from check_gallery import encode, verify_scene

COUNTS = dict(garden=(83, 38625, 73316), lighthouse=(11, 26768, 52246),
              plush=(62, 41976, 76990))
DETAILS = {
    "garden": (("slope", 60, 16, 13.2, [0, 2.2, 0]), ("overhead", -20, 54, 24, [0, 1, 0])),
    "lighthouse": (("shore", -20, 30, 27, [0, 4, 7]), ("tower", 50, 14, 14, [0, 5, 1])),
    "plush": (("fur", 32, 6, 1.4, [0, 1.02, .15]), ("tail", 155, 9, 1.7, [0, .59, 0])),
}


def views(name, doc):
    cam = doc["camera"]
    requests = [dict(cam, name=f"yaw{i}", yaw=(cam["yaw"]+10*i) % 360) for i in range(36)]
    requests.extend(dict(name=label, yaw=yaw, pitch=pitch, distance=distance, target=target)
                    for label, yaw, pitch, distance, target in DETAILS[name])
    requests.extend(dict(name=f"pose{i}", time=t) for i, t in enumerate(times(doc)))
    return requests


def verify(root, folder, name, output):
    raw = (ROOT/(name+".json")).read_bytes()
    if raw != (root/"examples"/(name+".json")).read_bytes():
        raise ValueError("Use the unchanged "+name+" example")
    doc = json.loads(raw)
    stills = {"yaw0": name+".png", DETAILS[name][0][0]: name+"-detail.png"}
    report = verify_scene(root, folder, name, doc, views(name, doc), COUNTS[name], lambda o: None,
                          stills, output, cap_label="local_position_atol", camera_path=True,
                          position_atol=1e-15)
    rows = {row["view"]: row for row in report["samples"]}
    if rows["pose30"]["sha256"] != rows["pose121"]["sha256"]:
        raise AssertionError("Backward seek changed pose30")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--scene", choices=COUNTS)
    parser.add_argument("--output", type=Path, help="Write evidence to a new folder")
    args = parser.parse_args()
    if args.workers != cpu3d.native.threads():
        parser.error("Build with OpenMP and match OMP_NUM_THREADS to --workers")
    pinned(args.upstream)
    if args.output:
        args.output.mkdir(parents=True)
    for name in [args.scene] if args.scene else COUNTS:
        with TemporaryDirectory() as tmp:
            report = verify(args.upstream, Path(tmp), name, args.output)
        text = encode(report)
        if args.output:
            (args.output/(name+".json")).write_text(text)
        elif text != (HERE/"results"/(name+".json")).read_text():
            raise AssertionError(name+" evidence changed. Use --output to inspect differences")
        print(name, report["views"], "views,", report["pixel_positions"], "exact pixels", flush=True)
