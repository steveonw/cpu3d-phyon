"""Render Phone's original turntable with optional planar display sampling."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "castle"))
from check_castle import ROOT, SIZE, Preview
from screen import load_screen, map_screen


def movie(output, fast=False):
    doc = json.loads((ROOT/"phone.json").read_bytes())
    texture = None if fast else load_screen()
    fps = 30
    frames = round(doc["animation"]["duration"] * fps)
    player = Preview(doc, 2*SIZE[0], 2*SIZE[1])
    cmd = ["ffmpeg", "-loglevel", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "1920x1080", "-framerate", str(fps), "-i", "-", "-an",
           "-vf", "scale=960:540:flags=lanczos", "-c:v", "libx264", "-threads", "4",
           "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart", str(output)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        for frame in range(frames):
            t = frame / fps
            if fast:
                rgb = player.frame(time=t)
            else:
                rgb, vis = player.frame_with_ids(time=t)
                map_screen(rgb, vis, doc["camera"], texture)
            proc.stdin.write(rgb.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--fast", action="store_true", help="Use the fast preview mean screen color")
    args = parser.parse_args()
    movie(args.output, args.fast)
