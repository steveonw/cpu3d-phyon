"""Render the authored Seagrass path through the public Step 07J API."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cpu3d as c


def frames(mode):
    scene = c.prepare(json.loads((ROOT/"seagrass.json").read_bytes()))
    player = c.AnimatedView(scene, 1920, 1080, backend="native", atmosphere=mode)
    for frame in range(720):
        t = frame/30
        yield player.frame(t, c.camera_at(scene, t))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--atmosphere", choices=c.medium.MODES, default="high")
    args = parser.parse_args()
    command = ["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "1920x1080", "-framerate", "30", "-i", "-", "-an",
               "-vf", "scale=960:540:flags=lanczos", "-c:v", "libx264", "-threads", "3",
               "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(args.output)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as video:
        for n, frame in enumerate(frames(args.atmosphere)):
            video.stdin.write(frame.tobytes())
            if n % 60 == 0:
                print(n, flush=True)
        video.stdin.close()
        if video.wait():
            raise SystemExit("FFmpeg failed")
