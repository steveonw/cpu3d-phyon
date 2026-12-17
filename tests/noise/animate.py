"""Three eight-second shaded shots, supersampled at 1920 × 1080."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"castle"))
from check_castle import ROOT, SIZE
from cpu3d import AnimatedView, camera_at, prepare


def shots():
    for name in ("garden", "lighthouse", "plush"):
        records = prepare(json.loads((ROOT/(name+".json")).read_bytes()))
        player = AnimatedView(records, 2*SIZE[0], 2*SIZE[1], backend="native")
        for frame in range(240):
            t = frame/30
            cam = camera_at(records, t)
            if name == "garden":
                cam.update(yaw=-30+12*t, pitch=22-t, distance=21-t, target=[0, 2.3, 0])
            elif name == "lighthouse":
                cam.update(yaw=-24+11*t, pitch=23-1.6*t, distance=28-1.65*t,
                           target=[0, 4+.15*t, 6-.7*t])
            else:
                cam["distance"] *= .9
            yield player.frame(t, cam)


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
