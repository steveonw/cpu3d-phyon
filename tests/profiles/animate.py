"""Render six four-second shots of the gallery, with continuous Watch time."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"castle"))
from check_castle import ROOT, SIZE, Preview
from cpu3d import AnimatedView, camera_at, prepare


def shots():
    for name, start in (("watch", 0), ("watch", 4), ("showcase", 0),
                        ("garage", 2), ("engine", 0), ("neon", 4)):
        doc = json.loads((ROOT/(name+".json")).read_bytes())
        records = prepare(doc)
        size = (SIZE[0]*2, SIZE[1]*2)
        # Neon uses the verified preview averages of ten PNG files.
        if name == "neon":
            player = Preview(records, *size)
        else:
            player = AnimatedView(records, *size, backend="native")
        for frame in range(120):
            time = start + frame/30
            cam = camera_at(records, time)
            if name == "watch" and start:
                cam = dict(target=[-.26, .58, .52], pitch=68, yaw=14, distance=2.35)
            elif name == "showcase":
                cam.update(yaw=cam["yaw"] + 14*time, distance=9.8)
            if name == "neon":
                yield player.frame(cam, time=time)
            else:
                yield player.frame(time, cam)


def movie(output):
    command = ["ffmpeg", "-loglevel", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "1920x1080", "-framerate", "30", "-i", "-", "-an",
               "-vf", "scale=960:540:flags=lanczos", "-c:v", "libx264", "-threads", "4",
               "-pix_fmt", "yuv420p", "-crf", "16", "-movflags", "+faststart", str(output)]
    with subprocess.Popen(command, stdin=subprocess.PIPE) as proc:
        for frame in shots():
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("Video encoding failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    movie(parser.parse_args().output)
