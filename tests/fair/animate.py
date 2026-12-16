"""Render the original 24-second Fair camera spline, rides and fireworks."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "castle"))
from check_castle import ROOT, SIZE, Preview
from cpu3d import AnimatedView, camera_at, prepare


def movie(output, fast=False):
    doc = json.loads((ROOT/"fair.json").read_bytes())
    fps = 30
    frames = round(doc["animation"]["duration"] * fps)
    records = prepare(doc)
    size = (2*SIZE[0], 2*SIZE[1])
    player = Preview(records, *size) if fast else AnimatedView(records, *size, backend="native")
    cmd = ["ffmpeg", "-loglevel", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "1920x1080", "-framerate", str(fps), "-i", "-", "-an",
           "-vf", "scale=960:540:flags=lanczos", "-c:v", "libx264", "-threads", "4",
           "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart", str(output)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for frame in range(frames):
            t = frame / fps
            cam = camera_at(records, t)
            rgb = player.frame(cam, time=t) if fast else player.frame(t, cam)
            proc.stdin.write(rgb.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fast", action="store_true", help="Use preview lighting without cast shadows")
    args = parser.parse_args()
    movie(args.output, args.fast)
