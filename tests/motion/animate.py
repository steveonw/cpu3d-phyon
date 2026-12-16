"""Render the complete 60-second Chess turn in eight seconds of video."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cpu3d


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--strip", type=Path, help="Save frames at 0, 7.5 and 15 seconds")
    args = parser.parse_args()
    doc = json.loads((ROOT/"chess.json").read_text())
    base = cpu3d.prepare(doc)
    panels = []
    args_ffmpeg = ["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
                   "-s", "960x540", "-r", "30", "-i", "-", "-an", "-c:v", "libx264",
                   "-crf", "17", "-threads", "2", "-pix_fmt", "yuv420p",
                   "-movflags", "+faststart", str(args.output)]
    with subprocess.Popen(args_ffmpeg, stdin=subprocess.PIPE) as encoder:
        with encoder.stdin:
            for i in range(240):
                mesh = cpu3d.build(base, time=i/4)
                image = cpu3d.render(mesh, doc["camera"], doc["environment"], 960, 540,
                                     backend="native")
                encoder.stdin.write(image.tobytes())
                if args.strip and i in (0, 30, 60):
                    panels.append(np.asarray(image.resize((384, 216), Image.Resampling.LANCZOS)))
        if encoder.wait():
            raise SystemExit("Video encoding failed")
    if args.strip:
        Image.fromarray(np.hstack(panels)).save(args.strip)


if __name__ == "__main__":
    main()
