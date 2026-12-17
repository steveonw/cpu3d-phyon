"""Verify upstream wind projection, moving kelp shadows and atmosphere controls."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import ROOT, cpu3d as c, digest, pinned

TIMES = (0, .375, 1.37, 6.9, 12, 24, 1.37)
SIZE = 1024


def verify(root, folder):
    pinned(root)
    raw = (ROOT/"seagrass.json").read_bytes()
    if raw != (root/"examples/seagrass.json").read_bytes():
        raise AssertionError("Original scene required")
    base = c.prepare(json.loads(raw))
    light = c.unit(np.array(base.document["environment"]["light"]["direction"]))
    cases = []
    for t in TIMES:
        vertices = c.prepare(base, time=t).vertices
        matrix, center, scale, _, _ = c._shadow_projection(vertices, light, SIZE)
        r, u, l = matrix.T
        cases.append(dict(time=t, size=SIZE, scale=scale, R=r.tolist(), U=(-u).tolist(), L=l.tolist(),
                          ox=center[0]-SIZE/(2*scale), oy=-center[1]-SIZE/(2*scale)))
    subprocess.run(["node", HERE/"controls.mjs", root, folder], input=json.dumps(cases),
                   text=True, check=True)
    effects = json.loads((folder/"atmosphere.json").read_text())
    if effects["fast"] or not effects["high"]:
        raise AssertionError(f"Unexpected atmosphere behavior {effects}")
    results = []
    for i, t in enumerate(TIMES):
        mesh = c.build(base, time=t)
        _, _, _, xy, z = c._shadow_projection(mesh[0], light, SIZE)
        grid = np.floor(xy*16+.5).astype("i4")
        for subset in ("scene", "kelp"):
            def read(name, dtype):
                return np.fromfile(folder/(subset+str(i)+"."+name), dtype)
            casters = [obj for obj in mesh.records.instances
                       if (subset == "scene" or obj.wind is not None)
                       and not (mesh.modes[obj.face_range[0]] & c.NO_SHADOW)]
            indices = np.concatenate([np.arange(*o.vertex_range) for o in casters])
            np.testing.assert_array_equal(grid[indices, 0], read("x", "<i4"))
            np.testing.assert_array_equal(grid[indices, 1], read("y", "<i4"))
            np.testing.assert_array_equal(z[indices].astype("f4"), read("z", "<f4"))
            if subset == "scene":
                depth = c.shadow_pass(mesh, light, SIZE, "native")[3].ravel()
                exact = c.shadow_pass(mesh, light, SIZE, "native", reference=True)[3]
            else:
                if len(casters) != 1 or base.document["objects"][49]["id"] != casters[0].object_id:
                    raise AssertionError("Expected only the tall kelp to cast among the wind patches")
                faces = mesh[1][slice(*casters[0].face_range)]
                depth = c.rasterize(xy, z, faces, SIZE, SIZE, "native", shadow=True)[1].ravel()
                exact = c.reference_shadow_depth(xy, z, faces, SIZE)
            ref = read("depth", "<f4")
            np.testing.assert_array_equal(exact, ref)
            mask = np.isfinite(ref)
            mismatch = int(np.sum(mask != np.isfinite(depth)))
            both = mask & np.isfinite(depth)
            err = float(np.max(abs(depth[both]-ref[both])))
            if not np.any(mask):
                raise AssertionError("No shadow samples")
            different = int(np.count_nonzero(np.abs(depth[both]-ref[both]) > 1e-5))
            results.append(dict(time=t, subset=subset, vertices=len(indices), covered=int(mask.sum()),
                                default_coverage_deltas=mismatch, default_depth_deltas_above_threshold=different,
                                default_max_error=err, reference_mode_errors=0, grid_hash=digest(grid[indices]),
                                reference_depth=digest(ref), python_depth=digest(depth)))
    if results[4:6] != results[-2:] or results[1]["grid_hash"] == results[3]["grid_hash"]:
        raise AssertionError("Shadow seek or movement failed")
    return dict(size=SIZE, default_depth_threshold=1e-5, atmosphere_changed_pixels=effects, samples=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.workers != c.native.threads():
        parser.error("Match OMP_NUM_THREADS to --workers")
    with TemporaryDirectory() as tmp:
        data = verify(args.upstream, Path(tmp))
    print(len(data["samples"]), "reference shadow maps matched")
    if args.output:
        args.output.write_text(json.dumps(data, indent=2)+"\n")
    elif data != json.loads((HERE/"results/shadows.json").read_text()):
        raise AssertionError("Shadow evidence changed")
