"""Compare camera clipping to an independent upstream draw and record exact hashes."""
import argparse
from base64 import b64decode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

from clip_cases import SIZE, cases

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import cpu3d
from preview import Preview

REFERENCE = "122de8a48c802065fd8a606f075f2939429d155e"
JS = {"raster.js": "cd2a8ec7efbd3cccd91ca39206bdeaf6def59aabf589688b97707246f5aee2f2",
      "scene.js": "dea3764a578ba65306756485acc2533cef184ff9b09f2dc0e614f595aab13a0d"}


def decode(row, key, dtype, channels=1):
    w, h = SIZE
    return np.frombuffer(b64decode(row[key], validate=True), dtype).reshape(h, w, channels)


def digest(data):
    return sha256(data.tobytes()).hexdigest()


def compare(upstream, strip=None):
    docs = cases()
    w, h = SIZE
    for name, expected in JS.items():
        if sha256((upstream / "src" / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f"Use upstream {REFERENCE} with unmodified {name}")
    request = json.dumps(dict(width=w, height=h, cases=list(docs.values())))
    refs = json.loads(subprocess.check_output(
        ["node", str(HERE / "reference.mjs"), upstream], input=request.encode()))
    results, frames = {}, []
    for (name, doc), row in zip(docs.items(), refs, strict=True):
        depth = decode(row, "depth", "<f4")[:, :, 0]
        rgb = decode(row, "rgba", "u1", 4)[:, :, :3]
        slots = decode(row, "ids", "i1")[:, :, 0]
        keys = np.array([o["id"] for o in doc["objects"]] + [None], object)
        expected = keys[slots]
        preview = Preview(doc, w, h)
        pixels, owners = preview.frame_with_ids()
        np.testing.assert_array_equal(pixels, rgb, err_msg=f"{name} fast RGB")
        np.testing.assert_array_equal(preview.depth, depth, err_msg=f"{name} fast depth")
        np.testing.assert_array_equal(owners.object_ids(), expected, err_msg=f"{name} fast IDs")
        if name in ("approach-0", "approach-2", "approach-4", "approach-7"):
            frames.append(pixels.copy())

        mesh = cpu3d.build(doc)
        shaded = None
        for backend in ("numpy", "hybrid", "native"):
            result = cpu3d.camera_pass(mesh, doc["camera"], w, h, backend)
            image, visible = cpu3d.StaticView(doc, w, h, shadows=False,
                                             backend=backend).frame_with_ids()
            label = f"{name} {backend}"
            np.testing.assert_array_equal(result[3], depth.ravel(), err_msg=label)
            np.testing.assert_array_equal(result[4], owners.faces.ravel(), err_msg=label)
            np.testing.assert_array_equal(visible.faces, owners.faces, err_msg=label)
            np.testing.assert_array_equal(visible.object_ids(), expected, err_msg=label)
            if shaded is None:
                shaded = np.asarray(image)
            else:
                np.testing.assert_array_equal(shaded, np.asarray(image), err_msg=label)

        results[name] = dict(js_clipped=row["clipped"], foreground=int((depth > 0).sum()),
                             object_pixels=[int((slots == i).sum()) for i in range(len(keys)-1)],
                             triangles=len(result.draw_mesh[1]), fast_rgb=digest(rgb),
                             depth=digest(depth), slots=digest(slots),
                             faces=digest(owners.faces.astype("<i4")), shaded_rgb=digest(shaded))
    if strip:
        Image.fromarray(np.concatenate(frames, axis=1)).save(strip)
    return dict(reference=REFERENCE, size=SIZE, pixels=len(docs)*w*h,
                comparisons=["preview RGB vs JS fast", "all depth and object IDs vs JS fast",
                             "source faces across Python paths", "shaded RGB across Python paths"],
                mismatches=0, cases=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 8), required=True)
    parser.add_argument("--strip", type=Path)
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Build C and set OMP_NUM_THREADS to match --workers")
    print(json.dumps(compare(args.upstream, args.strip), indent=2))
