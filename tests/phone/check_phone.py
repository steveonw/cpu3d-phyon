"""Compare Phone geometry, loaded PNG color, orbit and picking with pinned CPU3D."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "castle"))
from check_castle import ROOT, SIZE, Preview, cpu3d, digest, pinned
sys.path.insert(0, str(HERE.parent / "motion"))
from check_motion_scenes import equal, times
from check_gallery import verify_scene
from preview import _png_average, _normals
from screen import SCREEN, load_screen, map_screen

SCREEN_VIEWS = ("yaw0", "front", "island", "edge", "pose9", "pose12", "pose112", "pose115")
SCREEN_HASH = "c5a0623fa63f6ab112c2d12f07dc9506d4569efa0d627bb454857ff018bcaf81"
DECODER_HASH = "347f6d3e8d573b0cfbba6e934ee92166fddfb049890b09a799f3bc89160f53e0"


def views(doc):
    camera = doc["camera"]
    rows = [dict(camera, name=f"yaw{i}", yaw=(camera["yaw"]+10*i) % 360)
            for i in range(36)]
    rows.extend([
        dict(name="front", yaw=16, pitch=-10, distance=1.8, target=[-.49, .92, .39]),
        dict(name="island", yaw=16, pitch=-10, distance=.35, target=[-.52, 1.57, .28]),
        dict(name="edge", yaw=-23, pitch=35, distance=.53, target=[-.52, 1.57, .28]),
        dict(name="lenses", yaw=22, pitch=10, distance=.83, target=[.44, 1.42, -.28]),
    ])
    rows.extend(dict(camera, name=f"pose{i}", time=t) for i, t in enumerate(times(doc)))
    return rows


def cap_override(source):
    # Only three lens barrel cylinders have nonzero near-origin residuals.
    if source["id"] in ("obj_53", "obj_57", "obj_61"):
        return [144, 193], 2


def texture_control(doc, folder, opening):
    """Disable the screen independently in both renderers. Only its pixels may change."""
    average = _png_average(ROOT, SCREEN)
    equal("decoded mean", average, json.loads((folder/"screen.json").read_text()))
    plain = deepcopy(doc)
    display = plain["objects"][25]
    equal("screen ID", display["id"], "obj_26")
    equal("texture source", display["material"].pop("texture"), SCREEN)
    player = Preview(plain, *SIZE)
    rgb, vis = player.frame_with_ids()
    ref = np.fromfile(folder/"untextured.rgba", "u1").reshape(*SIZE[::-1], 4)
    loaded = np.fromfile(folder/"yaw0.rgba", "u1").reshape(*SIZE[::-1], 4)
    equal("untextured RGB", rgb, ref[:, :, :3])
    equal("untextured depth", player.depth.ravel(), np.fromfile(folder/"untextured.depth", "<f4"))
    equal("unchanged depth", digest(player.depth), opening["sha256"]["depth"])
    equal("unchanged faces", digest(vis.faces), opening["sha256"]["faces"])
    changed = np.any(rgb != loaded[:, :, :3], axis=2)
    equal("screen coverage", changed, vis.object_ids() == display["id"])
    if not changed.any():
        raise AssertionError("Missing display")
    return dict(png_sha256=SCREEN_HASH, average_srgb=average.tolist(),
                changed_pixels=int(changed.sum()), untextured_rgb_sha256=digest(rgb))


def recipe_controls(root):
    """Cover smooth, clamped, circular, thin and limiting profiles outside Phone."""
    variants = [
        {}, dict(segments=1), dict(segments=64, smooth=True),
        dict(width=.212, height=.062, radius=.031, segments=10),
        dict(width=.212, height=.062, radius=.032, segments=10, smooth=True),
        dict(width=2, height=1, radius=1, smooth=True), dict(radius=8), dict(radius=0),
        dict(width=.0001, height=.0001, segments=64, radius=.5), dict(height=1.5, radius=.5),
    ]
    shapes = [dict(type="extrude", shape=dict(type="roundedRect", **kw)) for kw in variants]
    script = """
    import {buildShape} from './src/index.js';
    import {readFileSync} from 'node:fs';
    const controls = JSON.parse(readFileSync(0, 'utf8')).map(s => {
        const g = buildShape(s);
        return [[...g.positions], [...g.indices], [...g.normals]];
    });
    console.log(JSON.stringify(controls));
    """
    raw = subprocess.check_output(["node", "--input-type=module", "-e", script],
                                  cwd=root, text=True, input=json.dumps(shapes))
    for i, (shape, (v, f, n)) in enumerate(zip(shapes, json.loads(raw), strict=True)):
        vertices, faces = cpu3d.geometry(shape)
        local = vertices.astype("f4").astype(float)
        equal(f"control {i} positions", local.ravel(), v)
        equal(f"control {i} indices", faces.ravel(), f)
        equal(f"control {i} normals", _normals(local, faces).ravel(), n)


def screen_samples(doc, folder, samples, output):
    """Compare the movie's display to JS high-mode albedo before lighting."""
    texture = load_screen()
    player = Preview(doc, *SIZE)
    rows = []
    for sample in samples:
        name, cam = sample["view"], sample["camera"]
        if name not in SCREEN_VIEWS:
            continue
        rgb, vis = player.frame_with_ids(cam, time=sample["time"])
        before = rgb.copy()
        map_screen(rgb, vis, cam, texture)
        display = vis.object_ids() == "obj_26"
        equal(name+" outside display", rgb[~display], before[~display])
        equal(name+" owner count", int(display.sum()), sample["pixels"][25])
        js = np.fromfile(folder/(name+".albedo"), "u1").reshape(*SIZE[::-1], 4)
        delta = np.abs(rgb[display].astype(int)-js[display, :3])
        if not len(delta) or np.max(delta) > 1:
            raise AssertionError(name+" screen albedo mismatch")
        rows.append(dict(view=name, pixels=len(delta), max_channel_error=int(delta.max()),
                         different_pixels=int(np.any(delta, axis=1).sum()), rgb_sha256=digest(rgb)))
        if name in ("yaw0", "edge"):
            filename = "phone-screen.png" if name == "yaw0" else "phone-screen-edge.png"
            if output:
                Image.fromarray(rgb).save(output/filename)
            else:
                with Image.open(ROOT/"docs"/filename) as saved:
                    equal(name+" mapped still", rgb, np.asarray(saved))
    equal("screen controls", [r["view"] for r in rows], SCREEN_VIEWS)
    return rows


def verify(root, folder, output):
    pinned(root)
    raw = (ROOT/"phone.json").read_bytes()
    if raw != (root/"examples/phone.json").read_bytes():
        raise ValueError("The bundled Phone scene differs from upstream")
    for path, expected in ((root/"server/png.js", DECODER_HASH),
                           (root/SCREEN, SCREEN_HASH), (ROOT/SCREEN, SCREEN_HASH)):
        if sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Use the original {path}")
    recipe_controls(root)
    doc = json.loads(raw)
    report = verify_scene(root, folder, "phone", doc, views(doc), (65, 15606, 25188),
                          cap_override, {"yaw0": "phone.png", "edge": "phone-edge.png"},
                          output, cap_label="lens_cap_z_atol", albedo=SCREEN_VIEWS)
    report["texture"] = texture_control(doc, folder, report["samples"][0])
    report["screen_samples"] = screen_samples(doc, folder, report["samples"], output)
    if not all(obj["visible_views"] for obj in report["objects"]):
        raise AssertionError("A Phone object was never seen")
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
        (args.output/"phone.json").write_text(text)
    elif text != (HERE/"results/phone.json").read_text():
        raise AssertionError("Evidence changed. Use --output to inspect the new report")
    print(report["views"], "matched views,", report["pixel_positions"], "pixel positions")
