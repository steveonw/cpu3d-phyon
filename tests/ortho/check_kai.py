"""Check the published Kai mesh and every distinct Round 2 camera at full resolution."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent/"kai")]
import cpu3d as c
from kit_render import kai_scene, matrices, KitPreview
from run_kai import load


def digest(a):
    return sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


def reference(record, matrix, path):
    """Reconstruct points from original PNGs and calibrated vectors, not engine geometry."""
    with Image.open(path) as im:
        q = np.asarray(im, dtype=np.uint16)
    y, x = np.nonzero(q)
    origin, r, down, t = [np.array(record[k]) for k in ("origin", "right", "down", "toward_camera")]
    cx, cy = record["centre_px"]
    u = (x+.5-cx)/record["pixels_per_unit"]
    v = (y+.5-cy)/record["pixels_per_unit"]
    z = (q[y, x].astype(float)-32768)/54500
    points = origin + u[:, None]*r + v[:, None]*down + z[:, None]*t
    view, proj = [np.reshape(matrix[k], (4, 4), order="F") for k in ("view", "projection")]
    camera = view @ np.column_stack((points, np.ones(len(x)))).T
    clip = proj @ camera
    np.testing.assert_array_equal(clip[3], 1.)
    error = max(abs(640*(1+clip[0])-x-.5).max(), abs(640*(1-clip[1])-y-.5).max())
    assert error < 1e-8
    inv = np.zeros(q.shape, "f4")
    inv[y, x] = -1./camera[2]
    # Map independent ground-truth samples through the renderer's actual encoder.
    np.testing.assert_array_equal(c.reference_depth(inv, c.calibrated_camera(record, 1280, 1280)), q)
    return dict(reference_pixels=len(x), max_pixel_error=float(error), reference_hash=digest(q))


def run(kit, folder, compare):
    folder.mkdir()
    root = kit/"data/round2"
    data = json.loads((root/"cameras.json").read_bytes())
    assert data["image_size_px"] == [1280, 1280] and data["projection"] == "orthographic"
    arrays = load(kit/"results/round2", "full")
    records = kai_scene(None, arrays=arrays)
    player = c.StaticView(records, 1280, 1280, unlit=True, backend="native")
    preview = KitPreview(records, 1280, 1280, .78, .6)
    numpy = c.StaticView(records, 1280, 1280, unlit=True, backend="numpy") if compare else None
    rows, cameras = {}, {}
    for record in data["views"][:18]:
        name = record["id"]
        camera = c.calibrated_camera(record, 1280, 1280)
        cameras[name] = matrices(camera, 1280, 1280)
        row = reference(record, cameras[name], root/"depth"/(name+".png"))
        image, vis, inv = player.frame_with_buffers(camera)
        fast, ids, depth = preview.frame_with_buffers(camera)
        np.testing.assert_array_equal(ids.faces, vis.faces)
        np.testing.assert_array_equal(depth, inv)
        if compare:
            color, ids, depth = numpy.frame_with_buffers(camera)
            np.testing.assert_array_equal(np.asarray(color), np.asarray(image))
            np.testing.assert_array_equal(ids.faces, vis.faces)
            np.testing.assert_array_equal(depth, inv)
        q = c.reference_depth(inv, camera)
        np.testing.assert_array_equal(q > 0, vis.faces >= 0)
        png = folder/(name+".depth.png")
        Image.fromarray(q).save(png)
        with Image.open(png) as im:
            np.testing.assert_array_equal(np.asarray(im), q)
        image.save(folder/(name+".png"))
        Image.fromarray(fast).save(folder/(name+".preview.png"))
        Image.fromarray((q > 0).astype("u1")*255).save(folder/(name+".mask.png"))
        row.update(pixels=int(np.count_nonzero(q)), unlit=digest(image), preview=digest(fast),
                   faces=digest(vis.faces), inverse_depth=digest(inv), depth_png=digest(q))
        rows[name] = row
        print(name, row["pixels"], flush=True)
    assert len(rows) == 18
    (folder/"matrices.json").write_text(json.dumps(cameras, indent=2)+"\n")
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 8), required=True)
    parser.add_argument("--numpy", action="store_true", help="Also compare the full NumPy render")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if c.native.threads() != args.workers:
        parser.error("Set OMP_NUM_THREADS to match --workers")
    args.output.write_text(json.dumps(run(args.kit, args.folder, args.numpy), indent=2)+"\n")
