"""Re-render 07I and 07J controls alongside separately named live-shadow stills."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d as c


def capture(out):
    base = c.prepare(json.loads((ROOT/"seagrass.json").read_bytes()))
    out.mkdir(exist_ok=True, parents=True)
    rows = []
    for mode in ("off", "high"):
        frames = []
        for style in (None, "live"):
            player = c.AnimatedView(base, 1920, 1080, backend="native",
                                    atmosphere=mode, shadow_fit=style)
            img, ids = player.frame_with_ids(9, c.camera_at(base, 9))
            image = img.resize((960, 540), Image.Resampling.LANCZOS)
            if style is None:
                with Image.open(ROOT/f"docs/atmosphere-{mode}.png") as old:
                    np.testing.assert_array_equal(old, image)
                original = ids.faces
            else:
                np.testing.assert_array_equal(original, ids.faces)
                image.save(out/f"stability-{mode}.png")
            frames.append(np.asarray(image))
        changes = np.abs(frames[0].astype(int)-frames[1]).max(axis=2)
        rows.append(dict(time=9, atmosphere=mode, internal=[1920,1080], output=[960,540],
                         changed_pixels=int((changes > 0).sum()), max_delta=int(changes.max()),
                         mean_max_channel_delta=float(changes.mean()),
                         old_rgb=hashlib.sha256(frames[0].tobytes()).hexdigest(),
                         live_rgb=hashlib.sha256(frames[1].tobytes()).hexdigest(),
                         shared_faces=hashlib.sha256(original.tobytes()).hexdigest()))
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = capture(args.output)
    (args.output/"seagrass.json").write_text(json.dumps(rows, indent=2)+"\n")
    print([(r["atmosphere"], r["changed_pixels"]) for r in rows])
