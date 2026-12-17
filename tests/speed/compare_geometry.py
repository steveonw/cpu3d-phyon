"""Compare clipping and two-sided drawing with a previous CPU3D checkout."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import clipping
import native_backend as native
from scene_records import TWO_SIDED


def compare(base):
    path = base/'clipping.py'
    if path.resolve() == Path(clipping.__file__).resolve():
        raise ValueError("Supply the prior engine checkout")
    spec = importlib.util.spec_from_file_location('old_clipping', path)
    old = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(old)
    if not hasattr(native._LIB, 'raster_modes_v1'):
        raise RuntimeError('Build the Step 09 native library first')
    seed = 91805
    rng = np.random.default_rng(seed)
    w, h = 64, 48
    view = np.r_[np.zeros(3), np.eye(3).ravel(), 512., .5, 12.]
    count = pieces = 0
    for i in range(1000):
        ortho = bool(i % 2)
        # Exact near/far boundaries, side crossings, shared vertices and
        # occasional repeated indices. Preserve multi-channel payloads.
        v = rng.uniform(-18., 18., size=(64, 3))
        v[:6, 2] = [-.5, -12., -.5, -12., 0., -1.]
        faces = rng.integers(0, len(v), size=(int(rng.integers(0, 160)), 3))
        attrs = (rng.normal(size=(len(v), 4)), rng.random(len(v)))
        args = v, faces, attrs, view, w, h
        ref = old.project(*args, ortho=ortho)
        got = clipping.project(*args, ortho=ortho)
        for lhs, rhs in zip(ref, got, strict=True):
            np.testing.assert_array_equal(lhs, rhs)
        xy, z, triangles, ids, _ = got
        grid = np.floor(xy*16+.5).astype(np.int64)
        modes = rng.integers(0, 2, size=len(faces), dtype=np.uint8)*TWO_SIDED
        if ids is not None:
            modes = modes[ids]
        explicit = native.orient(grid, triangles, False, modes)
        a = native.raster(grid, z, explicit, w, h, ortho=ortho)
        b = native.raster(grid, z, triangles, w, h, modes=modes, ortho=ortho)
        for lhs, rhs in zip(a, b, strict=True):
            np.testing.assert_array_equal(lhs, rhs)
        count += len(faces)
        pieces += len(triangles)
    return dict(seed=seed, baseline_clipper_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                workers=native.threads(), perspective=500, orthographic=500,
                input_faces=count, output_faces=pieces, different_arrays=0)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline', type=Path)
    print(json.dumps(compare(p.parse_args().baseline), indent=2))
