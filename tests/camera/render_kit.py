"""Render the pinned Round 2 Kai shots with Python and the native CPU preview."""
import argparse
from hashlib import sha1
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"kai"))
from run_kai import KAI, MODELS, cpu3d, load, prepare_scene, preview, scene

CAMERAS = "5ad43c2439ca5f3a2aaeff4964367138b89f3cc8"


def calibration(kit):
    raw = (kit/"data/round2/cameras.json").read_bytes()
    if sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest() != CAMERAS:
        raise ValueError(f"Use data/round2/cameras.json from {KAI}")
    return json.loads(raw)["views"]


def kit_camera(view):
    """Match r2_shots.py and r2_render.mjs, including the offset image center."""
    origin, right, down, toward = (np.asarray(view[key], float)
                                   for key in ("origin", "right", "down", "toward_camera"))
    scale = view["pixels_per_unit"]
    cx, cy = view["centre_px"]
    target = origin + right*(640-cx)/scale + down*(640-cy)/scale
    return dict(position=(target + toward*30).tolist(), target=target.tolist(),
                fov=2*math.degrees(math.atan(640/scale/30)), near=1, far=200)


class KitPreview(preview.Preview):
    """Keep the kit's neutral background, direct light and hemispherical fill."""
    def __init__(self, arrays, width=640, height=640):
        positions, faces, self.colors = arrays
        doc = scene()
        doc["environment"].update(background=dict(top="#e6e6e6", bottom="#e6e6e6"),
                                  light=dict(direction=[.3, .6, .8], color="#808080", intensity=1))
        records = prepare_scene(doc, None, lambda _: (positions, faces), cpu3d.rotation)
        super().__init__(records, width, height)

    def _block(self, records, obj):
        return preview._block(records, obj, self._materials[obj.material_id], *self._lighting,
                              colors=self.colors.astype(float),
                              ambient=(np.full(3, .78), np.full(3, .6)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path, help="Pinned model repository root")
    parser.add_argument("output", type=Path, help="New directory for the PNGs")
    parser.add_argument("--model", choices=MODELS, default="small")
    parser.add_argument("--views", nargs="+", type=int, choices=range(1, 27), default=[1, 10])
    args = parser.parse_args()
    views = calibration(args.kit)
    player = KitPreview(load(args.kit/"results/round2", args.model))
    args.output.mkdir(parents=True)
    for number in args.views:
        view = views[number-1]
        rgb = player.frame(kit_camera(view))
        Image.fromarray(rgb).save(args.output/(view["id"]+".png"))


if __name__ == "__main__":
    main()
