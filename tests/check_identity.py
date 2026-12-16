"""Live Step 03 oracle. Requires the pinned JS checkout and fresh Chess buffers."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d
from orbit import _read_buffer
from preview import Preview


def boxes(yaw=0, pitch=0, reverse=False, asymmetric=False):
    positions = [[.5, 0, -.4], [-.6, .1, .35]] if asymmetric else [[0, 0, 0], [0, 0, 0]]
    objects = []
    for i, (pos, color) in enumerate(zip(positions, ["#ff0000", "#00ff00"])):
        shape = dict(type="box", width=1, height=1, depth=1)
        if asymmetric:
            shape.update(width=.8 if i else .5, depth=.4 if i else .9)
        objects.append(dict(id=f"obj_{i+1}", position=pos, rotation=[0, 0, 0], scale=[1, 1, 1],
                            visible=True, shape=shape, material=dict(color=color, emissive=1, specular=0)))
    return dict(objects=objects[::-1] if reverse else objects,
                environment=dict(ground=False, background=dict(top="#171a21", bottom="#545a66")),
                camera=dict(yaw=yaw, pitch=pitch, distance=4.5, target=[0, 0, 0]))


def box_checks(upstream):
    slopes = [boxes(y, p, rev) for y, p in [(0, 0), (30, 0), (30, 17), (45, 30), (83, -22)]
              for rev in (False, True)]
    vertical = [boxes(y, p, asymmetric=True) for p in (89, 89.18, 89.2, 89.99, 90, -89, -89.2, -90)
                for y in (0, 45, 90)]
    empty, hidden = boxes(), boxes()
    empty["objects"].clear()
    for obj in hidden["objects"]:
        obj["visible"] = False
    cases = slopes + vertical + [empty, hidden]
    answers = json.loads(subprocess.check_output(
        ["node", str(Path(__file__).with_name("identity.mjs")), str(upstream)],
        input=json.dumps(cases), text=True))
    counts = []
    for i, (doc, js) in enumerate(zip(cases, answers, strict=True)):
        cam = doc["camera"]
        np.testing.assert_equal(js["normalized"], np.clip(cam["pitch"], -89, 89))
        owner = np.array(js["fast"]["owner"]).reshape(64, 64)
        depth = np.array(js["fast"]["depth"], np.float32).reshape(64, 64)
        np.testing.assert_array_equal(js["high"]["owner"], owner.ravel())
        expected = np.array(["obj_1", "obj_2", None], object)[owner]
        records = cpu3d.prepare(doc)
        mesh = cpu3d.build(records)
        preview = Preview(records, 64, 64)
        for backend in ("preview", "native", "numpy"):
            view = preview if backend == "preview" else cpu3d.StaticView(
                records, 64, 64, backend=backend, shadows=False)
            image, vis = view.frame_with_ids()
            rgb = np.asarray(image)
            label = f"case {i}, {backend}"
            np.testing.assert_array_equal(vis.object_ids(), expected, err_msg=label)
            if view is preview:
                faces = vis.faces
                z = view.depth
            else:
                *_, z, raw = cpu3d.camera_pass(mesh, cam, 64, 64, backend)
                np.testing.assert_array_equal(raw, faces.ravel(), err_msg=label)
                np.testing.assert_array_equal(vis.faces, faces, err_msg=label)
            np.testing.assert_array_equal(z.reshape(64, 64), depth, err_msg=label)
            # Independent of the ID lookup, test which color was actually drawn.
            sign = np.sign(rgb[:, :, 0].astype(int) - rgb[:, :, 1])
            hit = owner >= 0
            np.testing.assert_array_equal(sign[hit], 1 - 2 * owner[hit], err_msg=label)
            if js["fast"]["sky"] is not None:
                sky = np.array(js["fast"]["sky"]).reshape(64, 64, 4)
                np.testing.assert_array_equal(rgb, sky[:, :, :3], err_msg=label)
        if i < len(slopes):
            counts.append(dict(yaw=cam["yaw"], pitch=cam["pitch"], first=doc["objects"][0]["id"],
                               red=int((owner == 0).sum()), green=int((owner == 1).sum())))
    return dict(coincident=counts, pitch_cases=len(vertical), sky_cases=2,
                pixels_per_backend=len(cases)*4096, js_fast_vs_high_owner_differences=0,
                preview_native_numpy_vs_js_owner_differences=0, depth_differences_vs_fast=0,
                foreground_color_winner_differences=0, sky_rgb_differences=0)


def chess_checks(buffers):
    doc = json.loads((ROOT / "chess.json").read_text())
    records = cpu3d.prepare(doc)
    preview = Preview(records)
    shaded = cpu3d.StaticView(records, backend="native")
    ids = {o["id"] for o in doc["objects"]}
    visible_counts = []
    for i in range(36):
        camera = dict(doc["camera"], yaw=doc["camera"]["yaw"] + 10*i)
        rgb, fast = preview.frame_with_ids(camera)
        _, high = shaded.frame_with_ids(camera)
        ref = _read_buffer(buffers / f"{i}.rgba", "u1", (512, 768, 4))
        depth = _read_buffer(buffers / f"{i}.depth", "f4", (512, 768))
        np.testing.assert_array_equal(rgb, ref[:, :, :3], err_msg=f"RGB {i}")
        np.testing.assert_array_equal(preview.depth, depth, err_msg=f"depth {i}")
        np.testing.assert_array_equal(fast.faces, high.faces, err_msg=f"faces {i}")
        np.testing.assert_array_equal(fast.faces >= 0, depth > 0)
        report = fast.report()
        if report.keys() != ids or sum(r["pixels"] for r in report.values()) != np.count_nonzero(depth):
            raise AssertionError(f"Object coverage failed for view {i}")
        missing = [key for key, row in report.items() if not row["pixels"]]
        if missing:
            raise AssertionError(f"Missing Chess objects for view {i}: {missing}")
        visible_counts.append(sum(r["pixels"] > 0 for r in report.values()))
    return dict(views=36, pixels=36*768*512, objects=len(ids), geometries=len(records.geometries),
                materials=len(records.materials), minimum_visible=min(visible_counts),
                maximum_visible=max(visible_counts), preview_vs_native_face_differences=0,
                preview_vs_js_fast_rgb_differences=0, preview_vs_js_fast_depth_differences=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("buffers", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 8), required=True)
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error(f"Expected {args.workers} native workers, got {cpu3d.native.threads()}. "
                     "Rebuild and set OMP_NUM_THREADS before starting Python.")
    print(json.dumps(dict(worker_limit=args.workers, boxes=box_checks(args.upstream),
                          chess=chess_checks(args.buffers)), indent=2))
