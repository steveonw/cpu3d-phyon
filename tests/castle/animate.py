"""Render one loop of the original Castle flags. FFmpeg only encodes the output."""
import argparse
from pathlib import Path
import subprocess
import sys
import json

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cpu3d

CAMERA = dict(yaw=24, pitch=-3, distance=1.42, target=[5.28, 9.62, 5.18])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--still", type=Path, help="Also save the 0.24 s frame as PNG")
    args = parser.parse_args()
    scene = cpu3d.prepare(json.loads((ROOT/"castle.json").read_text()))
    env = scene.document["environment"]
    command = ["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "1280x720", "-r", "50", "-i", "-", "-filter_complex_threads", "1",
               "-filter_complex", "scale=640:360:flags=lanczos,split[a][b];"
               "[a]palettegen[p];[b][p]paletteuse=dither=none:diff_mode=rectangle",
               "-loop", "0", "-f", "gif", str(args.output)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as ffmpeg:
        for i in range(75):
            mesh = cpu3d.build(scene, time=i/50)
            image = cpu3d.render(mesh, CAMERA, env, 1280, 720, backend="native")
            if i == 12 and args.still:
                image.save(args.still)
            ffmpeg.stdin.write(image.tobytes())
    if ffmpeg.returncode:
        raise SystemExit("FFmpeg could not write the animation")


if __name__ == "__main__":
    main()
