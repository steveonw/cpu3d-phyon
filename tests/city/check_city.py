"""Check the unmodified City scene against pinned CPU3D fast and fresh shaded frames."""
import argparse
import json
import re
import subprocess
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "castle"))
from check_castle import ROOT, cpu3d, pinned
sys.path.insert(0, str(HERE.parent / "motion"))
from check_motion_scenes import equal, times
from preview import _normals
from check_gallery import verify_scene


def recipe_controls(root):
    """Exercise parameters outside the two City recipes with the same JS builder."""
    shapes = [dict(type="roundedBox", width=1.25, height=1, depth=.32, radius=.11,
                   cornerRadius=.25, smooth=bool(n % 2), segments=n)
              for n in (1, 2, 3, 6, 13, 32)]
    for i, axis in enumerate("xyz"):
        shapes.append(dict(type="radial", count=i+2, shape=shapes[i], axis=axis,
                           angle=-205, rotation=[35, 15, 23], offset=[.04, -.005, .15],
                           radius=2, startAngle=20))
    shapes.append(dict(type="radial", count=2, axis="z", shape=shapes[-1], radius=4))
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


def views(doc):
    camera = doc["camera"]
    rows = [dict(camera, name=f"yaw{i}", yaw=(camera["yaw"]+10*i) % 360)
            for i in range(36)]
    for i, (yaw, pitch) in enumerate(((45, -17), (145, -15), (220, -20), (315, -17))):
        rows.append(dict(name=f"close{i}", yaw=yaw, pitch=pitch, distance=14, target=[27, 29, 0]))
    rows.extend(dict(name=f"pose{i}", time=t) for i, t in enumerate(times(doc)))
    return rows


def cap_override(source):
    shape = source["shape"]
    if shape["type"] == "cylinder" and shape["segments"] == 6:
        return [18, 25], 2


def count_fins(row, base, face):
    start, end = base.instances[-2].face_range
    if end-start != 4*784:
        raise AssertionError("Unexpected fin topology")
    hits = face[(face >= start) & (face < end)]
    row["fin_pixels"] = np.bincount((hits-start)//784, minlength=4).tolist()
    if sum(row["fin_pixels"]) != row["pixels"][-2]:
        raise AssertionError("Fin pixels disagree with the parent ID")


def verify(root, folder, output):
    pinned(root)
    raw = (ROOT/"city.json").read_bytes()
    if raw != (root/"examples/city.json").read_bytes():
        raise ValueError("The bundled City scene differs from upstream")
    recipe_controls(root)
    doc = json.loads(raw)
    report = verify_scene(root, folder, "city", doc, views(doc), (319, 15378, 17694),
                          cap_override, {"yaw0": "city.png", "close1": "city-blimp.png"},
                          output, cap_label="six_segment_cap_z_atol", camera_path=True,
                          inspect=count_fins)
    close = [r for r in report["samples"] if r["view"].startswith("close")]
    if not any(min(r["fin_pixels"] + r["pixels"][-1:]) > 0 for r in close):
        raise AssertionError("Expected to see all four fins and gondola in a close-up")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path, help="Write the report and previews to a new folder")
    args = parser.parse_args()
    if args.workers != cpu3d.native.threads():
        parser.error("Build with OpenMP and match OMP_NUM_THREADS to --workers")
    if args.output:
        args.output.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        report = verify(args.upstream, Path(tmp), args.output)
    text = json.dumps(report, indent=2)+"\n"
    # Keep the 319 per-object pixel counts on a single line for each view.
    text = re.sub(r"\[\s*\d+(?:,\s*\d+){10,}\s*\]", lambda m: json.dumps(json.loads(m[0])), text)
    if args.output:
        (args.output/"city.json").write_text(text)
    elif text != (HERE/"results/city.json").read_text():
        raise AssertionError("Evidence changed. Use --output to inspect the new report")
    print(report["views"], "matched views,", report["pixel_positions"], "pixel positions")
