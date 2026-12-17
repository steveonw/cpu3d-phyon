"""Render the Step 08A.1 comparison. Requires FFmpeg and DejaVu Sans."""
import argparse
from functools import lru_cache
from pathlib import Path
import subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from check_stability import scene, delta, c, require

SIZE = (1440, 810)
FPS = 24
INK, WHITE, DIM, GOLD, MINT = "#081423", "#f1f6ff", "#a8bfd3", "#ffcc64", "#60e1cf"


@lru_cache(None)
def font(size, bold):
    return ImageFont.truetype("DejaVuSans" + ("-Bold" if bold else "") + ".ttf", size)


def label(image, x, y, text, size=24, color=WHITE, bold=False):
    ImageDraw.Draw(image).text((x, y), text, font=font(size, bold), fill=color, anchor="lt")


def canvas(title, subtitle, page):
    frame = Image.new("RGB", SIZE, INK)
    label(frame, 50, 32, "CPU3D    /    SHADOW STABILITY                                        "
          + " " * 14 + page, 19, MINT, True)
    label(frame, 1246, 32, "STEP 08A.1", 19, DIM, True)
    label(frame, 48, 75, title, 46, WHITE, True)
    label(frame, 50, 141, subtitle, 25, DIM)
    return frame


def heat(d):
    palette = np.array([[18, 36, 56], [30, 88, 103], [79, 189, 176], [255, 204, 100]])
    rgb = np.stack([np.interp(d, [0, 2, 5, 12], ch) for ch in palette.T], axis=2)
    return Image.fromarray(np.rint(rgb).astype("uint8"))


def globe(stills):
    doc = scene("globe")
    times = [i/96 for i in range(193)]
    views = [c.AnimatedView(doc, 384, 384, shadow_fit=fit)
             for fit in (None, "live", c.fit_shadow(doc, times))]
    first = [v.frame(0) for v in views]
    for i, t in enumerate(times[:-1]):
        images = [v.frame(t) for v in views]
        diff = [delta(a, b) for a, b in zip(images, first)]
        count, live, fixed = map(np.count_nonzero, diff)
        require(live == fixed == 0, t, "unstable")
        if t == 1:
            require(count == 12222, "globe control")
        f = canvas("The globe is still. Which pixels changed?",
                   "Only a sphere outside the camera view moves. It casts no shadow.", "01   /   02")
        for x, title, pic in zip((50, 528, 1006),
                                ("Original render", "Original fit  /  change", "Live fit  /  change"),
                                (images[0], heat(diff[0]), heat(diff[1]))):
            label(f, x, 207, title, 24, WHITE, True)
            f.paste(pic, (x, 252))
        label(f, 50, 659, f"Moved {min(t, 2-t)*.01:.4f} units", 26, DIM, True)
        label(f, 528, 659, f"{count:,} pixels", 29, GOLD, True)
        label(f, 1006, 659, f"{live} pixels", 29, MINT, True)
        label(f, 50, 733, "Compared with frame one at 384 × 384. Brighter colors show larger changes.", 22, DIM)
        label(f, 1006, 733, f"Fixed fit also held at {fixed}.", 22, MINT)
        if stills and t == 1:
            f.save(stills/"stability-demo.png")
        yield f


def motion():
    doc = scene("orrery")
    times = [i/12 for i in range(288)]
    shot = c.AnimatedView(doc, 880, 605, shadow_fit=c.fit_shadow(doc, times))
    panel = c.AnimatedView(scene("panel"), 384, 384, shadow_fit="live")
    for t in times:
        f = canvas("Real shadows still move",
                   "The light uses a stable grid. The renderer measures new depths as the objects move.",
                   "02   /   02")
        f.paste(shot.frame(t), (50, 182))
        label(f, 989, 214, "LIVE FIT", 20, MINT, True)
        label(f, 989, 250, "Off-camera caster", 28, WHITE, True)
        f.paste(panel.frame(t % 2), (989, 302))
        label(f, 989, 712, "Only the shadow enters", 24, DIM)
        label(f, 989, 748, "the camera view.", 24, DIM)
        ImageDraw.Draw(f).rectangle((50, 738, 929, 786), fill="#122438")
        label(f, 74, 753, "FIXED FIT", 19, MINT, True)
        label(f, 221, 753, "Orrery   /   18 moving parts   /   2× speed", 19)
        label(f, 814, 753, f"{t:05.2f} s", 19, GOLD)
        yield f


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("movie", type=Path)
    parser.add_argument("--stills", type=Path)
    args = parser.parse_args()
    if args.stills:
        args.stills.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-s", "1440x810",
           "-pix_fmt", "rgb24", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
           "-threads", "4", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags",
           "+faststart", str(args.movie)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as process:
        for frames in (globe(args.stills), motion()):
            for frame in frames:
                process.stdin.write(frame.tobytes())
    if process.returncode:
        raise SystemExit(process.returncode)


if __name__ == "__main__":
    main()
