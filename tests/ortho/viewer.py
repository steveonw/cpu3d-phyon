"""Bundle four actual camera captures, plus full-resolution narrow-lens controls."""
import argparse
from base64 import b64encode
from io import BytesIO
import json
from pathlib import Path
import sys
import zlib

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1]), str(HERE.parent/"kai")]
import cpu3d as c
from kit_render import kai_scene
from run_kai import load


def pack(data):
    return b64encode(data).decode("ascii")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("captures", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    inputs = json.loads((args.kit/"data/round2/cameras.json").read_bytes())
    model = kai_scene(None, arrays=load(args.kit/"results/round2", "full"))
    player = c.StaticView(model, 1280, 1280, unlit=True)
    data = []
    for index in (1, 10, 14, 18):
        src = inputs["views"][index-1]
        name = src["id"]
        cam = c.calibrated_camera(src, 1280, 1280)
        target = np.asarray(cam["target"])
        eye = target+30*np.asarray(src["toward_camera"])
        fov = 2*np.degrees(np.arctan(640/src["pixels_per_unit"]/30))
        control = player.frame(dict(position=eye.tolist(), target=target.tolist(), up=cam["up"],
                                    near=1, far=200, fov=float(fov)))
        buf = BytesIO()
        control.save(buf, format="PNG")
        with Image.open(args.captures/(name+".depth.png")) as im:
            q = np.asarray(im, dtype="<u2")
        y, x = np.nonzero(q)
        z = c.decode_reference_depth(q)[y, x]
        shift = np.hypot(x+.5-640, y+.5-640)*abs(z/(30-z))
        data.append(dict(id=name, scale=src["pixels_per_unit"], perspective=pack(buf.getvalue()),
                         unlit=pack((args.captures/(name+".png")).read_bytes()),
                         preview=pack((args.captures/(name+".preview.png")).read_bytes()),
                         depth=pack(zlib.compress(q.tobytes(), 9)), count=len(x),
                         low=float(z.min()), high=float(z.max()), peak=float(shift.max())))
    template = (HERE/"viewer.html").read_text(encoding="utf-8")
    args.output.write_text(template.replace("/*DATA*/[]", json.dumps(data, separators=(",", ":"))),
                           encoding="utf-8")


if __name__ == "__main__":
    main()
