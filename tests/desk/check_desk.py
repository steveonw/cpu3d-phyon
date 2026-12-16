"""Check the unchanged Desk example, its animation and the fast pattern colors."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "castle"))
from check_castle import ROOT, SIZE, Preview, cpu3d, pinned, digest
sys.path.insert(0, str(HERE.parent / "motion"))
from check_motion_scenes import equal, times
from check_gallery import verify_scene

DIAL = dict(yaw=16, pitch=65, distance=.86, target=[.5, .84, .02])
LENS = dict(yaw=16, pitch=5, distance=.95, target=[.29, .37, .64])
TICKS = (0, 1.999, 2, 2.001, 4, 6, 8, 10, 12, 14, 15.999, 16, 2, 0)


def views(doc):
    cam = doc["camera"]
    requests = [dict(cam, name=f"yaw{i}", yaw=(cam["yaw"]+10*i) % 360) for i in range(36)]
    requests.extend([dict(DIAL, name="dial"),
                     dict(name="left", yaw=42, pitch=23, distance=1.7, target=[-.95, .18, .33]),
                     dict(name="right", yaw=155, pitch=34, distance=2.1, target=[1.42, .18, -.42]),
                     dict(name="above", yaw=0, pitch=88, distance=4.9, target=[.1, 0, 0])])
    requests.extend(dict(cam, name=f"pose{i}", time=t) for i, t in enumerate(times(doc)))
    requests.extend(dict(cam, name=f"boundary{i}", time=t)
                    for i, t in enumerate((1.999, 2, 2.001, 1.999)))
    return requests


def cap_override(source):
    return {"obj_14": ([288, 385], 0), "obj_24": ([257], 0),
            "obj_45": ([144, 193], 2)}.get(source["id"])


def controls(root, folder, doc):
    subprocess.run(["node", HERE/"controls.mjs", root, folder], check=True, text=True,
                   input=json.dumps(dict(camera=DIAL, times=TICKS, lens=LENS)))

    def compare(name, player, cam, t):
        rgb, vis = player.frame_with_ids(cam, time=t)
        raw = np.fromfile(folder/(name+".rgba"), "u1").reshape(*SIZE[::-1], 4)
        depth = np.fromfile(folder/(name+".depth"), "<f4").reshape(SIZE[::-1])
        equal(name+" RGB", rgb, raw[:, :, :3])
        equal(name+" depth", player.depth, depth)
        return rgb.copy(), vis.faces

    player = Preview(doc, *SIZE)
    ticks = []
    for i, t in enumerate(TICKS):
        rgb, faces = compare(f"tick{i}", player, DIAL, t)
        ticks.append(dict(time=t, rgb=digest(rgb), depth=digest(player.depth), faces=digest(faces)))
    for i, j in ((0, 1), (2, 3), (9, 10), (0, 11), (2, 12), (0, 13)):
        for field in ("rgb", "depth", "faces"):
            equal(f"hold or seek {i}/{j} {field}", ticks[i][field], ticks[j][field])
    if len({r["rgb"] for r in ticks}) != 8:
        raise AssertionError("Expected eight visible dial states")

    unpatterned = deepcopy(doc)
    slots = [i for i, o in enumerate(unpatterned["objects"]) if o["material"].pop("pattern", None)]
    equal("pattern count", len(slots), 30)
    plain = Preview(unpatterned, *SIZE)
    rgb, faces = compare("plain", plain, doc["camera"], 0)
    actual, vis = player.frame_with_ids(doc["camera"], time=0)
    equal("unchanged depth", plain.depth, player.depth)
    equal("unchanged winners", faces, vis.faces)
    changed = np.any(actual != rgb, axis=2)
    owner = np.r_[player.records.face_instance, -1][faces]
    if not changed.any() or not np.isin(owner[changed], slots).all():
        raise AssertionError("Pattern control did not isolate patterned surfaces")
    isolated = {}
    for key in ("obj_17", "obj_19"):
        part = next(o for o in doc["objects"] if o["id"] == key)
        alone = Preview(dict(doc, objects=[part]), *SIZE)
        image, winner = compare(key, alone, LENS, 0)
        if not (winner >= 0).any():
            raise AssertionError(key + " hidden in isolation")
        isolated[key] = dict(pixels=int((winner >= 0).sum()), rgb=digest(image), depth=digest(alone.depth))
    return dict(camera=DIAL, ticks=ticks, lens_camera=LENS, isolated=isolated, patterned_objects=len(slots),
                changed_pixels=int(changed.sum()), plain_rgb=digest(rgb))


def verify(root, folder, output):
    pinned(root)
    raw = (ROOT/"desk.json").read_bytes()
    if raw != (root/"examples/desk.json").read_bytes():
        raise ValueError("Use the unchanged Desk example")
    doc = json.loads(raw)
    report = verify_scene(root, folder, "desk", doc, views(doc), (49, 18325, 28308),
                          cap_override, {"yaw0": "desk.png", "dial": "desk-dial.png",
                                         "left": "desk-strap.png"},
                          output, cap_label="cap_center_atol", camera_path=True)
    report["controls"] = controls(root, folder, doc)
    unseen = {o["id"] for o in report["objects"] if not o["visible_views"]}
    if unseen != set(report["controls"]["isolated"]):
        raise AssertionError("Unexpected hidden parts: " + str(unseen))
    return report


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
    text = json.dumps(report, indent=2)+"\n"
    if args.output:
        (args.output/"desk.json").write_text(text)
    elif text != (HERE/"results/desk.json").read_text():
        raise AssertionError("Evidence changed. Use --output to inspect the new report")
    print(report["views"], "matched views,", report["pixel_positions"], "pixel positions")
