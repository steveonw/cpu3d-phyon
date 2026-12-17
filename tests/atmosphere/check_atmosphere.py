"""Replay 22 upstream lighting captures. Geometry and JS shading are held fixed."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import PIN, ROOT, pinned, cpu3d as c
import atmosphere


def digest(a):
    return sha256(a.tobytes()).hexdigest()


def verify(root, tmp, workers):
    pinned(root)
    if (ROOT/"seagrass.json").read_bytes() != (root/"examples/seagrass.json").read_bytes():
        raise ValueError("Use the original Seagrass scene")
    subprocess.run(["node", HERE/"capture.mjs", root, tmp], check=True)
    data = json.loads((tmp/"cases.json").read_text())
    cases = []
    for d in data["results"]:
        name, w, h, s = d["name"], d["W"], d["H"], d["size"]

        def read(key, dtype="f4"):
            return np.fromfile(tmp/(name+"."+key), dtype)

        def rgb(key):
            return read(key, "u1").reshape(h, w, 4)[:, :, :3]

        base, lit, clear = map(rgb, ("base", "lit", "noshadow"))
        shadow = read("shadow").reshape(s, s)
        args = base, read("depth").reshape(h, w), read("dx"), read("dy")
        affected = np.any(lit != clear, axis=2)
        if not affected.any():
            raise AssertionError((name, "shadow control did not change any pixels"))
        row = dict(name=name, t=d["t"], size=[w, h], steps=d["steps"],
                   shadow_pixels=int(affected.sum()), pixels=w*h,
                   reference=digest(lit), no_shadow=digest(clear))
        for mode in ("reference", "high", "balanced", "economy"):
            for with_shadow in (True, False):
                target = lit if with_shadow else clear
                sm = shadow if with_shadow else None
                a = atmosphere.composite(*args, sm, d["m"], mode, "native", steps=d["steps"])
                if mode in ("reference", "high") and not np.array_equal(a, target):
                    raise AssertionError((name, mode, with_shadow, "JS mismatch", (a != target).sum()))
                if name == "odd" and workers == 8:
                    b = atmosphere.composite(*args, sm, d["m"], mode, "numpy", steps=d["steps"])
                    if not np.array_equal(a, b):
                        raise AssertionError((name, mode, "NumPy mismatch", (a != b).sum()))
                if with_shadow:
                    prev = a
                    if mode in ("balanced", "economy"):
                        error = np.abs(a.astype("i2")-lit)
                        row[mode] = dict(max=int(error.max()), sum=int(error.sum()),
                                         changed=int(np.any(error, axis=2).sum()), sha256=digest(a))
                        if mode == "balanced" and error.max() > 5:
                            raise AssertionError("Light map error exceeds study envelope")
                elif mode == "economy" and not np.array_equal(prev, a):
                    raise AssertionError("Tint must not depend on shadow samples")
        cases.append(row)
    if len(cases) != 22 or cases[1]["reference"] != cases[10]["reference"]:
        raise AssertionError("Unexpected capture sequence or backward seek")
    return dict(upstream=PIN, workers=workers, node=data["node"], pixels=sum(r["pixels"] for r in cases),
                shadow_pixels=sum(r["shadow_pixels"] for r in cases),
                exact=["high", "reference"], conditions=["shadow", "no_shadow"], cases=cases)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.workers != c.native.threads():
        parser.error("Set OMP_NUM_THREADS to match --workers")
    with TemporaryDirectory() as folder:
        result = verify(args.upstream, Path(folder), args.workers)
    with args.output.open("x") as out:
        json.dump(result, out, indent=2)
        out.write("\n")
    print(result["pixels"], "exact pixels per reference comparison")
