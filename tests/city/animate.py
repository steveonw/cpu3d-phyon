"""Render the original City camera and object tracks in Python at twice the output size."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "castle"))
from check_castle import ROOT, SIZE, Preview, cpu3d


def movie(output):
    doc = json.loads((ROOT/"city.json").read_bytes())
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
            camera = cpu3d.camera_at(player.records, t)
            proc.stdin.write(player.frame(camera, time=t).tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    movie(args.output)
