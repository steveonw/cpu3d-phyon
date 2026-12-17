"""Check the proposed cameras with a second renderer and isolated scene copies."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d as c
from framing import Framer

TIMES = (0, 6, 12, 18, 6)


def require(ok, *detail):
    if not ok:
        raise AssertionError(detail)


def box(mask):
    y, x = np.nonzero(mask)
    return [int(x.min()), int(y.min()), int(x.max()+1), int(y.max()+1)] if x.size else None


def verify(shot, renderer, single):
    w, h, t, camera = (shot[k] for k in ("width", "height", "time", "camera"))
    _, visible = renderer.frame_with_ids(t, camera)
    masks = visible.object_ids()
    combined = np.zeros((h, w), dtype=bool)
    for row in shot["subjects"]:
        key = row["id"]
        hit = masks == key
        combined |= hit
        _, solo = single[key].frame_with_ids(t, camera)
        silhouette = solo.faces >= 0
        require(not np.any(hit & ~silhouette), key, t, "silhouette")
        require(int(hit.sum()) == row["pixels"] and box(hit) == row["bbox"], key, t, "visible")
        require(int(silhouette.sum()) == row["isolated_pixels"], key, t, "isolated")
        require(hit.sum()/silhouette.sum() == row["visible_fraction"], key, t, "fraction")
        losers = silhouette & ~hit
        require(sum(b["pixels"] for b in row["blockers"]) == losers.sum(), key, t, "lost")
        for b in row["blockers"]:
            require(int(np.sum(losers & (masks == b["id"]))) == b["pixels"], key, t, b)
        require(row["visible_fraction"] >= shot["min_visible"], key, t, row)
    l, u, r, b = box(combined)
    require(shot["pixels"] == combined.sum() and shot["bbox"] == [l, u, r, b], shot)
    require(shot["margin"] == min(l, u, w-r, h-b) >= shot["requested_margin"], shot)


def sweep(scene, w, h):
    doc = json.loads((ROOT/(scene+".json")).read_bytes())
    original = deepcopy(doc)
    fair = scene == "fair"
    name = "Gondola" if fair else "Kelp"
    selected = [o for o in doc["objects"] if o.get("name") == name]
    require(len(selected) == (16 if fair else 1), name)
    ids = [o["id"] for o in selected]
    f = Framer(doc, w, h, backend="native")
    if fair:
        lookup = f.frame(name=name)
        require(lookup["reason"] == "ambiguous" and lookup["matches"] == ids, lookup)
    shaded = c.AnimatedView(doc, w, h, False, "native", atmosphere="off" if fair else "high")
    single = {o["id"]: c.AnimatedView(dict(doc, objects=[o], environment=dict(ground=False)),
                                     w, h, False, "native") for o in selected}
    shots = []
    for t in TIMES:
        choices = ids + [[ids[0], ids[8]]] if fair else [None]
        batch = []
        for key in choices:
            shot = f.frame(key, name=None if fair else name, time=t, margin=h//10)
            require(shot["ok"], shot)
            verify(shot, shaded, single)
            batch.append(shot)
        shots.append(batch)
        print(scene, w, t, len(batch), min(s["margin"] for s in batch), flush=True)
    require(shots[1] == shots[-1], "backward seek")
    require(len({tuple(batch[0]["camera"]["target"]) for batch in shots}) == 4, "stale bounds")
    require(doc == original, "document changed")
    return dict(scene=scene, width=w, height=h, times=TIMES, shots=shots)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not args.workers or args.workers != c.native.threads():
        parser.error("Set OMP_NUM_THREADS to --workers and build the native renderer")
    results = [sweep(scene, w, h) for scene in ("fair", "seagrass")
               for w, h in ((480, 270), (960, 540))]
    args.output.write_text(json.dumps(results, allow_nan=False, indent=2)+"\n")
