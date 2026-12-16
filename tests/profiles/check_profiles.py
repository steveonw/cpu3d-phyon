"""Compare profiles, pivot motion, Engine and the textured Neon preview to pinned JS."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import ROOT, cpu3d, pinned
from preview import _png_average
sys.path.insert(0, str(HERE.parent/"motion"))
from check_motion_scenes import equal, times
from check_gallery import encode, verify_scene

COUNTS = dict(showcase=(9, 10667, 20844), watch=(170, 30468, 32758), garage=(131, 36598, 60220),
              neon=(462, 30186, 29082), engine=(69, 101323, 143338))
DETAILS = {
    "showcase": ("star", 4, 7, 2.8, [-.7566, 1, 3.3148]),
    "watch": ("balance", 12, 74, 1.8, [-.5, .6, .8]),
    "garage": ("lamp", 18, -12, 7, [0, 23, 0]),
    "neon": ("lantern", 26, 5, 5, [-6.675, 7.26, -14]),
    "engine": ("fan", 20, 5, 2.6, [0, 1.5, .7]),
}
DECODER = "347f6d3e8d573b0cfbba6e934ee92166fddfb049890b09a799f3bc89160f53e0"


def views(name, doc):
    cam = doc["camera"]
    rows = [dict(cam, name=f"yaw{i}", yaw=(cam["yaw"]+10*i) % 360) for i in range(36)]
    label, yaw, pitch, distance, target = DETAILS[name]
    fixed = dict(yaw=yaw, pitch=pitch, distance=distance, target=target)
    rows.append(dict(fixed, name=label))
    if name == "watch":
        rows.extend([dict(name="escape", yaw=24, pitch=81, distance=.98, target=[.69, .5, .69]),
                     dict(name="gears", yaw=-42, pitch=70, distance=3, target=[0, .5, 0])])
    rows.extend(dict(name=f"pose{i}", time=t) for i, t in enumerate(times(doc)))
    # The half-second Watch timeline alone would miss both extrema of its one-second swing.
    period = dict(watch=1, garage=6, neon=3, showcase=12, engine=12)[name]
    rows.extend(dict(fixed, name=f"fixed{i}", fixed=True, time=period*step/8)
                for i, step in enumerate([*range(9), 2]))
    return rows


def frame_differences(view, base, faces, rgb, reference, depth, z):
    """Measure every differing pixel. Face IDs are checked exactly by verify_scene."""
    delta = np.abs(rgb.astype(int)-reference)
    steps = depth.view("i4").astype("i8")-z.view("<i4")
    if delta.max() > 1 or np.abs(steps).max() > 1 or not np.isfinite(depth).all():
        raise AssertionError(view+" changed by more than one code or float32 step")
    for y, x in zip(*np.nonzero((depth != z) | np.any(delta, axis=2))):
        key, local = base.source(faces[y, x])
        yield dict(view=view, x=int(x), y=int(y), object=key, face=int(local),
                   python=rgb[y, x].tolist(), js=reference[y, x].tolist(),
                   python_depth=float(depth[y, x]), js_depth=float(z[y, x]), steps=int(steps[y, x]))


def verify(root, folder, name, output):
    pinned(root)
    raw = (ROOT/(name+".json")).read_bytes()
    if raw != (root/"examples"/(name+".json")).read_bytes():
        raise ValueError("Use the unchanged "+name+" example")
    doc = json.loads(raw)
    if name == "neon":
        equal("PNG decoder", sha256((root/"server/png.js").read_bytes()).hexdigest(), DECODER)
        sources = sorted({o["material"]["texture"] for o in doc["objects"] if o["material"].get("texture")})
        equal("PNG count", len(sources), 10)
        for src in sources:
            equal(src, (root/src).read_bytes(), (ROOT/src).read_bytes())
    stills = {"yaw0": name+".png"}
    if name == "watch":
        stills.update(balance="watch-balance.png", gears="watch-gears.png", escape="watch-escape.png")
    differences = []

    def compare(*args):
        differences.extend(frame_differences(*args))

    report = verify_scene(root, folder, name, doc, views(name, doc), COUNTS[name], lambda o: None,
                          stills, output, cap_label="local_position_atol", camera_path=True,
                          position_atol=1e-15, compare_frame=compare)
    # No tolerance for added, moved or changed exceptions, even by one color code.
    expected = json.loads((HERE/"results/differences.json").read_text())[name]
    if differences != expected:
        raise AssertionError(f"{name} pixel differences changed: {differences[:3]}")
    report["different_pixels"] = len(differences)
    report["different_rgb"] = sum(row["python"] != row["js"] for row in differences)
    report["different_depth"] = sum(row["steps"] != 0 for row in differences)
    report["different_faces"] = 0
    rows = {row["view"]: row for row in report["samples"]}
    for a, b in (("pose30", "pose121"), ("fixed2", "fixed9")):
        if rows[a]["sha256"] != rows[b]["sha256"]:
            raise AssertionError("Backward seek changed "+a)
    if name == "neon":
        means = json.loads((folder/"means.json").read_text())
        equal("Texture list", sorted(means), sources)
        for src in sources:
            equal(src, _png_average(ROOT, src), means[src])
        report["png_means"] = means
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
        print(name, report["views"], "views,", report["different_pixels"], "differing pixels of",
              report["pixel_positions"], flush=True)
