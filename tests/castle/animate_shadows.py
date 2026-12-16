"""Two synchronized Castle cameras and a deliberate frozen-shadow control."""
import argparse
from pathlib import Path
import subprocess

import numpy as np

from check_shadows import DOC, FLAGS, ShadowCache, cpu3d

FLAG = dict(yaw=24, pitch=-3, distance=1.55, target=[5.28, 9.62, 5.18])
WALL = dict(yaw=3, pitch=-4, distance=2.85, target=[-.6, 4.2, .8])
SIZE = 720, 512
RESOLUTION = 4096  # Enlarge the flag's shadow for inspection. Timings use 1024.


def frames():
    base = cpu3d.prepare(DOC)
    env = DOC["environment"]
    light = cpu3d.unit(np.asarray(env["light"]["direction"]))
    cache = ShadowCache(FLAGS)
    frozen = cpu3d.shadow_pass(cpu3d.build(base, time=.75), light, RESOLUTION, "native")
    for i in range(75):
        mesh = cpu3d.build(base, time=i/50)
        current = cache.update(mesh, env, RESOLUTION)
        if cache.path != "region" or cache.rebuilds != 1:
            raise AssertionError("Unexpected rebuild in demonstration")
        if i in (0, 19, 37, 56, 74):
            fresh = cpu3d.shadow_pass(mesh, light, RESOLUTION, "native")
            if not np.array_equal(fresh[3], current[3]):
                raise AssertionError("Shadow map differs from full draw")
            del fresh
        panels = []
        for camera, shadow in ((FLAG, current), (WALL, current), (WALL, frozen)):
            image, ids = cpu3d._draw(mesh, camera, env, *SIZE, "native", shadow, capture=True)
            if (ids.report()["obj_76"]["pixels"] > 0) != (camera is FLAG):
                raise AssertionError("Expected flag only in first camera")
            panels.append(np.asarray(image))
        yield np.concatenate(panels, axis=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    filters = ("scale=1080:256:flags=lanczos,pad=1080:306:0:50:color=0x102933,"
               "drawbox=x=359:y=0:w=2:h=306:c=0x102933:t=fill,"
               "drawbox=x=719:y=0:w=2:h=306:c=0x102933:t=fill,")
    for i, (label, color) in enumerate((("Castle flag", "white"), ("Updated shadow", "0x78e3c6"),
                                        ("Frozen at 0.75 s", "0xffc18a"))):
        filters += (f"drawtext=font='DejaVu Sans Bold':text='{label}':fontsize=19:"
                    f"fontcolor={color}:x={180+360*i}-tw/2:y=24-th/2,")
    filters += "split[a][b];[a]palettegen[p];[b][p]paletteuse=dither=none:diff_mode=rectangle"
    cmd = ["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "2160x512", "-r", "50", "-i", "-", "-filter_complex_threads", "1",
           "-filter_complex", filters, "-loop", "0", "-f", "gif", str(args.output)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as ffmpeg:
        for frame in frames():
            ffmpeg.stdin.write(frame.tobytes())
    if ffmpeg.returncode:
        raise SystemExit("FFmpeg could not write the loop")


if __name__ == "__main__":
    main()
