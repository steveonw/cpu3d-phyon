"""Package the three measured examples for offline inspection in a modern browser."""
import argparse
from base64 import b64encode
import json
from pathlib import Path
import sys
import zlib

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from dataset import Dataset


def pack(a):
    return b64encode(zlib.compress(a.tobytes(), 7)).decode()


def sample(path):
    batch = Dataset(path)
    opts = batch.options
    frames = []
    for i, frame in enumerate(batch):
        rgb = (path/f"frames/{i:06d}/rgb.png").read_bytes()
        # Embed only the values used for inspection. The ZIP retains all files.
        frames.append(dict(rgb=b64encode(rgb).decode(), depth=pack(frame.depth),
                           ids=pack(frame.ids), time=frame.metadata["time"],
                           angle=frame.metadata["orbit_degrees"],
                           visible=frame.metadata["visible"]))
    return dict(w=opts["width"], h=opts["height"], objects=batch.objects, frames=frames)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    data = {name: sample(args.folder/name) for name in ("pilot", "occlusion", "clipped")}
    template = (HERE/"viewer.html").read_text()
    payload = json.dumps(data, separators=(",", ":")).replace("<", r"\u003c")
    args.output.write_text(template.replace("/*DATA*/null", payload), encoding="utf-8")
