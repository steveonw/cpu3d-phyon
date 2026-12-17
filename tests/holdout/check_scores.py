"""Audit an 08F comparison using the pinned OBJ, original PNGs and unlit renderer."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent/"kai")]
import cpu3d
from kit_render import kai_scene
from run_kai import load


def check_errors(values, row):
    # Independent calculation in world units. Include the full tails.
    a = np.abs(values)
    wanted = [np.mean(a), np.median(a), np.quantile(a, .9), np.mean(values), np.median(values)]
    keys = ("mae_pct", "median_abs_pct", "p90_abs_pct", "mean_bias_pct", "median_bias_pct")
    np.testing.assert_allclose([row[k] for k in keys], np.array(wanted)*100, atol=1e-12, rtol=0)


def verify(ref, z, row):
    r, p = np.isfinite(ref), np.isfinite(z)
    shared = r & p
    assert row["reference"] == r.sum() and row["predicted"] == p.sum()
    assert row["missing"] == (r & ~p).sum() and row["excess"] == (~r & p).sum()
    assert row["shared"] == shared.sum()
    assert row["iou"] == shared.sum() / (r | p).sum()
    check_errors((z-ref)[shared], row)


def audit(kit, folder, others):
    source = kit/"results/round2"
    pack = kit/"data/round2/holdout"
    historical = source/"scores/holdout_same_18_pictures.json"
    score = json.loads((folder/"scores.json").read_bytes())
    cams = json.loads((folder/"cameras.json").read_bytes())["views"]
    published = json.loads(historical.read_bytes())
    assert cams == published["cameras"] and len(cams) == len(score["views"]) == 8
    for key, digest in score["input_sha256"].items():
        path = historical if key == historical.name else pack/key
        assert sha256(path.read_bytes()).hexdigest() == digest
    arrays = load(source, "full")
    view = cpu3d.StaticView(kai_scene(None, arrays=arrays), 1280, 1280, unlit=True)
    rows = []
    for record, row in zip(cams, score["views"]):
        name = record["id"]
        assert row["id"] == name
        with Image.open(pack/"depth"/(name+".png")) as im:
            codes = np.asarray(im, dtype=np.uint16)
        ref = cpu3d.decode_reference_depth(codes)
        camera = cpu3d.calibrated_camera(record, 1280, 1280)
        _, visible, inv = view.frame_with_buffers(camera)
        with np.load(folder/(name+".npz")) as z:
            p, t = z["points"], z["triangles"]
            np.testing.assert_array_equal(z["reference"], ref)
        mask = visible.faces >= 0
        np.testing.assert_array_equal(mask, np.isfinite(t))
        distance = math.dist(camera["position"], camera["target"])
        np.testing.assert_array_equal(t[mask], distance - 1/inv[mask].astype(float))
        for other in others:
            with np.load(other/(name+".npz")) as z:
                np.testing.assert_array_equal(z["reference"], ref)
                np.testing.assert_array_equal(z["triangles"], t)
                if "points" in z:
                    np.testing.assert_array_equal(z["points"], p)
        paired = row["paired"]
        shared = np.isfinite(ref) & np.isfinite(p) & mask
        assert paired["common_pixels"] == shared.sum()
        verify(p,t,paired["triangles_vs_points"])
        for key, est in (("points",p), ("triangles",t)):
            verify(ref, est, row[key])
            check_errors((est-ref)[shared], paired[key])
            for mode in ("depth","outline"):
                with Image.open(folder/"maps"/f"{name}.{key}.{mode}.png") as im:
                    rgb = np.asarray(im)
                inside, pred = np.isfinite(ref), np.isfinite(est)
                for wanted, color in ((inside & ~pred,[255,102,139]), (~inside & pred,[254,213,85]),
                                      (~inside & ~pred,[18,32,48])):
                    np.testing.assert_array_equal(np.all(rgb==color, axis=2), wanted)
        rows.append(dict(id=name, shared=int(shared.sum()),
                         reference_pixels=int(np.count_nonzero(codes)),
                         triangle_pixels=int(mask.sum()),
                         inverse_sha256=sha256(inv.astype("<f4").tobytes()).hexdigest()))
        print(name, "verified", flush=True)
    for p in ("scores.json", "cameras.json"):
        assert json.loads((folder/p).read_bytes()) == json.loads((HERE/"results"/p).read_bytes())
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("others", nargs="*", type=Path, help="Additional triangle-only or complete runs")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = audit(args.kit, args.folder, args.others)
    args.output.write_text(json.dumps(result,indent=2)+"\n")
