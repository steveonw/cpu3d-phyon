"""Make the 08B comparison from kit renders with FFmpeg and DejaVu Sans."""
import argparse
from functools import lru_cache
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps

from check_kit import ARCHIVES, ROOT
import kit_render as kit

SIZE = 1440, 810
BG, TEXT, DIM, MINT, GOLD = "#081423", "#f3f8ff", "#abc1d5", "#65e4ce", "#fbc978"
X = (54, 509, 964)
SIDE = 422


@lru_cache(None)
def font(size, bold):
    return ImageFont.truetype("DejaVuSans"+("-Bold" if bold else "")+".ttf", size)


def put(im, x, y, label, size, color=TEXT, bold=False):
    ImageDraw.Draw(im).text((x, y), label, font=font(size, bold), fill=color, anchor="lt")


def panel(title, subtitle, views, footer):
    im = Image.new("RGB", SIZE, BG)
    put(im, 54, 36, "CPU3D    /    RECONSTRUCTION KIT", 20, MINT, True)
    put(im, 1264, 36, "STEP 08B", 20, DIM, True)
    put(im, 51, 84, title, 46, TEXT, True)
    put(im, 54, 150, subtitle, 24, DIM)
    for x, (pic, caption, note) in zip(X, views):
        pic = pic.convert("RGB")
        tile = ImageOps.pad(pic, (SIDE, SIDE), color=pic.getpixel((0, 0)),
                            method=Image.Resampling.LANCZOS)
        im.paste(tile, (x, 206))
        put(im, x, 650, caption, 25, TEXT, True)
        put(im, x, 691, note, 20, DIM)
    put(im, 54, 752, footer, 23, GOLD, True)
    return im


def buffers(rgb, z, mask):
    if not np.array_equal(z > 0, mask):
        raise ValueError("Coverage mismatch")
    # Map the visible range of view distances to color for display only.
    depth = 1/z[mask].astype(float)
    t = (depth-depth.min())/np.ptp(depth)
    colors = np.zeros((*z.shape, 3), "uint8")
    colors[:] = [20, 37, 58]
    colors[mask] = np.stack([np.interp(t, [0, .5, 1], channel) for channel in
                             [(255, 43, 73), (216, 188, 70), (102, 178, 149)]], axis=1)
    return [(rgb, "Rendered color", "Fast Gouraud shading"),
            (Image.fromarray(colors), "View distance", "Yellow is near, purple is far"),
            (Image.fromarray(mask), "Silhouette", "White marks covered pixels")]


def read(path):
    with Image.open(path) as im:
        return im.convert("RGB")


def still(r1, r2):
    player = kit.KitPreview(kit.mug_scene(), 384, 384, [.55, .55, .6], [.3, .28, .26])
    c = next(kit.mug_cameras())
    rgb = player.frame(dict(position=c["position"], target=c["target"], fov=35, near=.1, far=20))
    return panel("Python and Node matched across 290 views",
                 "Each camera was checked for color, inverse depth and silhouette coverage.",
                 [(read(r1/"view_0.png"), "Kai   /   Round 1", "82 views, including a turntable"),
                  (read(r2/"R2-10.png"), "Kai   /   Round 2", "98 views on each of two meshes"),
                  (Image.fromarray(rgb), "Hollow mug", "12 views at two elevations")],
                 "108,920,832 pixels compared per run     /     0 differences")


def frames(r1, r2, intro):
    for _ in range(72):
        yield intro
    for i in range(72):
        name = f"turn_{i:03d}.png"
        view = [9, 10, 11][i//24]
        frame = panel("Two reconstructions of Kai",
                      "Both models turn in five-degree steps. Each keeps its own camera and lighting.",
                      [(read(r1/name), "Round 1", "99,124 triangles"),
                       (read(r2/name), "Round 2", "668,896 triangles"),
                       (read(r2/f"R2-{view:02d}.png"), "Head detail", f"Calibrated view R2-{view:02d}")],
                      f"Turntable    /    {i*5:03d}°")
        yield frame
        yield frame
    for i in (9, 10, 11):
        name = f"R2-{i:02d}"
        z = np.fromfile(r2/(name+".depth"), "<f4").reshape(640, 640)
        mask = np.asarray(read(r2/(name+".mask.png")))[:, :, 0] > 0
        frame = panel("What the kit can read from a frame",
                      "These three outputs share one camera. The depth colors are scaled for display.",
                      buffers(read(r2/(name+".png")), z, mask),
                      f"{name}    /    {mask.sum():,} covered pixels    /    640 × 640")
        for _ in range(24):
            yield frame
    player = kit.KitPreview(kit.mug_scene(), 384, 384, [.55, .55, .6], [.3, .28, .26])
    for i in range(144):
        a, e = math.radians(2.5*i), math.radians(25+35*math.sin(math.pi*i/144)**2)
        pos = [.08+3.2*math.cos(e)*math.sin(a), .5+3.2*math.sin(e), 3.2*math.cos(e)*math.cos(a)]
        rgb, ids = player.frame_with_ids(dict(position=pos, target=[.08, .5, 0], fov=35, near=.1, far=20))
        yield panel("Looking into the mug",
                    "This extra camera orbit shows the inside wall and the opening in the handle.",
                    buffers(Image.fromarray(rgb), player.depth, ids.faces >= 0),
                    "Python preview    /    Additional orbit outside the 12 reference views")


def movie(r1, r2, output, poster):
    intro = still(r1, r2)
    if poster:
        intro.save(poster)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-s", "1440x810", "-pix_fmt", "rgb24",
           "-r", "24", "-i", "-", "-c:v", "libx264", "-threads", "4", "-crf", "16", "-pix_fmt",
           "yuv420p", "-movflags", "+faststart", str(output)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        for im in frames(r1, r2, intro):
            process.stdin.write(im.tobytes())
    if process.returncode:
        raise SystemExit(process.returncode)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kit", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--poster", type=Path)
    args = parser.parse_args()
    kit_root = args.kit.resolve()
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        shutil.copytree(kit_root/"kit", work/"kit")
        (work/"data").symlink_to(kit_root/"data", target_is_directory=True)
        for command in (["kit/kai_view.py", "demo", "--archive", kit_root/ARCHIVES["round1"]],
                        ["kit/r2_shots.py", kit_root/ARCHIVES["full"], "r2", "9,10,11",
                         "--turn", "72", "--buffers"]):
            subprocess.run([sys.executable, *command, "--renderer", "python"], check=True,
                           env=dict(os.environ, CPU3D_PYTHON=str(ROOT)), cwd=work)
        movie(work/"out/round1/render_demo", work/"r2", args.output, args.poster)


if __name__ == "__main__":
    main()
