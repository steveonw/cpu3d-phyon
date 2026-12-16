"""Reproduce the close-up Chess sequence, keeping raw upstream buffers in memory."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d
from preview import Preview
from check_clipping import JS, REFERENCE
from clip_cases import close_cameras


def step04_ranks(records):
    """Convert only extrusion face ranks to Step 04's interleaved caps first."""
    ranks = np.arange(len(records.faces)+1, dtype="<i4")
    ranks[-1] = -1  # background
    for obj, spec in zip(records.instances, records.document["objects"], strict=True):
        if not obj.visible or spec["shape"]["type"] != "extrude":
            continue
        n = len(spec["shape"]["shape"])
        start, stop = obj.face_range
        # Current order is 2n walls, n-2 front faces, n-2 back faces.
        front = np.arange(0, 2*(n-2), 2)
        ranks[start:stop] = start + np.r_[2*(n-2)+np.arange(2*n), front, front+1]
    return ranks


def sequence(upstream, strip):
    for name, expected in JS.items():
        if sha256((upstream / "src" / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Use upstream {REFERENCE} with unmodified {name}")
    w, h = 256, 160
    doc = json.loads((ROOT / "chess.json").read_text())
    cameras = close_cameras()
    request = json.dumps(dict(width=w, height=h, chess=doc, cameras=cameras))
    raw = subprocess.check_output(["node", str(HERE / "chess.mjs"), upstream], input=request.encode())
    if len(raw) != 8*w*h*len(cameras):
        raise ValueError("Incomplete reference draw")
    records = cpu3d.prepare(doc)
    mesh = cpu3d.build(records)
    preview = Preview(records, w, h)
    shaded = cpu3d.StaticView(records, w, h, backend="native")
    legacy = json.loads((HERE / "close-chess-04.json").read_text())["trace"]
    old_rank = step04_ranks(records)
    frames, trace = [], []
    for i, cam in enumerate(cameras):
        rgb = np.frombuffer(raw, "u1", 4*w*h, i*w*h*8).reshape(h, w, 4)[:, :, :3]
        z = np.frombuffer(raw, "<f4", w*h, (i*8+4)*w*h).reshape(h, w)
        pixels, owners = preview.frame_with_ids(cam)
        np.testing.assert_array_equal(pixels, rgb, err_msg=f"Preview RGB {i}")
        np.testing.assert_array_equal(preview.depth, z, err_msg=f"Preview depth {i}")
        image, visible = shaded.frame_with_ids(cam)
        np.testing.assert_array_equal(visible.faces, owners.faces, err_msg=f"Shaded faces {i}")
        for backend in ("native", "numpy"):
            res = cpu3d.camera_pass(mesh, cam, w, h, backend)
            np.testing.assert_array_equal(res[3], z.ravel(), err_msg=f"{backend} depth {i}")
            np.testing.assert_array_equal(res[4], owners.faces.ravel(), err_msg=f"{backend} faces {i}")
        if sha256(old_rank[owners.faces]).hexdigest() != legacy[i]["faces"]:
            raise AssertionError(f"Step 04 face winner changed at view {i}")
        if i in (0, 2, 6, 9):
            frames.append(pixels.copy())
        trace.append(dict(distance=cam["distance"], clipped_path=res.sources is not None,
                          emitted=len(res.draw_mesh[1]), visible_objects=sum(
                              row["pixels"] > 0 for row in owners.report().values()),
                          preview_rgb=sha256(pixels).hexdigest(), depth=sha256(z).hexdigest(),
                          faces=sha256(owners.faces.astype("<i4")).hexdigest(),
                          shaded_rgb=sha256(image.tobytes()).hexdigest()))
    if strip:
        Image.fromarray(np.concatenate(frames, axis=1)).save(strip)
    return dict(reference=REFERENCE, size=[w, h], pixels=len(cameras)*w*h,
                mismatches=0, trace=trace)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 8), required=True)
    parser.add_argument("--strip", type=Path)
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Build C and set OMP_NUM_THREADS to match --workers")
    print(json.dumps(sequence(args.upstream, args.strip), indent=2))
