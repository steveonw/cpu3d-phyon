"""Check live shaded camera passes and the two fresh box probes from tests/round2."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d
from orbit import _read_buffer


def check_boxes(out):
    baseline = json.loads((ROOT / "tests/round2/results/depth-1.json").read_text())["cases"]
    results = []
    for n in (1, 8):
        run = json.loads((out / f"depth-{n}.json").read_text())
        if run["workers"] != n or len(run["cases"]) != 12:
            raise ValueError(f"Expected 12 box cases with {n} workers")
        for i, (case, saved) in enumerate(zip(run["cases"], baseline, strict=True)):
            for key in ("order", "positions", "reference"):
                if case[key] != saved[key]:
                    raise ValueError(f"Box case {i} changed {key} from the pinned reference")
            ref = case["reference"]["fast"]
            for backend in ("preview", "native", "numpy"):
                for key in ("winner", "depth"):
                    if case[backend][key] != ref[key] or ref[key] != case["reference"]["high"][key]:
                        raise ValueError(f"Case {i}, {n} workers, {backend} disagreed on {key}")
            if n == 1:
                results.append(dict(order=case["order"], z=case["positions"],
                                    winner=ref["winner"], depth=ref["depth"]))
    return dict(worker_limits=[1, 8], matched=["JS fast", "JS high", "preview", "native", "numpy"],
                cases=results)


def check_orbit(out):
    scene = json.loads((ROOT / "chess.json").read_text())
    mesh = cpu3d.build(scene)
    count = 0
    for i in range(36):
        cam = dict(scene["camera"], yaw=scene["camera"]["yaw"] + 10 * i)
        ref = _read_buffer(out / "buffers" / f"{i}.depth", "f4", (768 * 512,))
        *_, depth, face = cpu3d.camera_pass(mesh, cam, 768, 512, "native")
        *_, other, owner = cpu3d.camera_pass(mesh, cam, 768, 512, "numpy")
        np.testing.assert_array_equal(depth, ref, err_msg=f"Native depth, view {i}")
        np.testing.assert_array_equal(other, ref, err_msg=f"NumPy depth, view {i}")
        np.testing.assert_array_equal(face, owner, err_msg=f"Visible triangle, view {i}")
        count += ref.size
    return dict(views=36, pixels=count, worker_limit=cpu3d.native.threads(),
                native_vs_js_depth_differences=0, numpy_vs_js_depth_differences=0,
                native_vs_numpy_face_differences=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path, help="Directory containing buffers/, depth-1.json and depth-8.json")
    args = parser.parse_args()
    print(json.dumps(dict(boxes=check_boxes(args.out), chess=check_orbit(args.out)), indent=2))
