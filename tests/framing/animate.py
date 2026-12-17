"""Show one full Fair revolution with a fixed view and a verified group shot."""
import argparse
from pathlib import Path
import json
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cpu3d as c
from framing import Framer

W, H = 640, 520
FPS = 24
KEYS = ["obj_29", "obj_30"]
WIDE = dict(yaw=170, pitch=3, distance=28, target=[-14, 11.5, -4])
WHITE, MINT, DIM, GOLD = "#f7f6f0", "#69edd3", "#a9b7cb", "#ffc35d"


def frames():
    scene = c.prepare(json.loads((ROOT/"fair.json").read_text()))
    player = c.AnimatedView(scene, W, H, backend="native")
    framer = Framer(scene, W, H, backend="native")
    title = ImageFont.truetype("DejaVuSans-Bold.ttf", 29)
    label = ImageFont.truetype("DejaVuSans.ttf", 19)
    small = ImageFont.truetype("DejaVuSansMono.ttf", 17)
    stats = ImageFont.truetype("DejaVuSansMono-Bold.ttf", 22)
    for n in range(24*FPS):
        t = n/FPS
        # Stay on one side of the wheel. Show obstructions as they happen.
        shot = framer.frame(KEYS, time=t, margin=99, camera=WIDE, search=False)
        overview, ids = player.frame_with_ids(t, WIDE)
        close, checked = player.frame_with_ids(t, shot["camera"])
        report = checked.report()
        assert all(report[r["id"]]["pixels"] == r["pixels"] for r in shot["subjects"])
        frame = Image.new("RGB", (1280, 720), "#0d1626")
        frame.paste(overview, (0, 96))
        frame.paste(close, (640, 96))
        draw = ImageDraw.Draw(frame)
        draw.line((639, 96, 639, 615), "#0d1626", 3)
        draw.text((30, 15), "Following the red gondola", WHITE, font=title)
        draw.text((30, 62), "01    Fixed camera", DIM, font=label)
        draw.text((670, 62), "02    Automatic framing", MINT, font=label)
        draw.text((1250, 22), "CPU3D   /   08A", DIM, font=small, anchor="ra")
        draw.text((1250, 63), f"{t:05.2f} s", WHITE, font=small, anchor="ra")
        wide = ids.report()
        boxes = [wide[k]["bbox"] for k in KEYS if wide[k]["pixels"]]
        if boxes:
            l, u, r, b = zip(*boxes)
            draw.rounded_rectangle((min(l)-9, min(u)+87, max(r)+8, max(b)+104),
                                   radius=6, outline=MINT, width=3)
        for x, row, name in zip((30, 273), shot["subjects"], ("Body visible", "Roof visible")):
            draw.text((x, 637), name, DIM, font=label)
            draw.text((x, 667), f'{100*row["visible_fraction"]:.1f}%', WHITE, font=stats)
        draw.text((670, 637), "Edge margin", DIM, font=label)
        draw.text((670, 667), f'{shot["margin"]} px', WHITE, font=stats)
        draw.text((920, 637), "At least half of each part visible", DIM, font=label)
        draw.text((920, 667), "PASS" if shot["ok"] else "OBSTRUCTED",
                  MINT if shot["ok"] else GOLD, font=stats)
        draw.rectangle((0, 716, round(1280*(n+1)/(24*FPS)), 719), fill=MINT)
        yield frame

    # Freeze the pose so only the viewing direction changes.
    t = 15.75
    frame = Image.new("RGB", (1280, 720), "#0d1626")
    draw = ImageDraw.Draw(frame)
    draw.text((30, 15), "A second angle clears the roof", WHITE, font=title)
    draw.text((1250, 22), "CPU3D   /   08A", DIM, font=small, anchor="ra")
    draw.text((1250, 63), "Same pose   /   15.75 s", WHITE, font=small, anchor="ra")
    for x, search, accent, caption in ((0, False, GOLD, "01    Original direction"),
                                       (W, True, MINT, "02    Automatic search")):
        shot = framer.frame(KEYS, time=t, camera=WIDE, margin=99, search=search)
        assert shot["ok"] == search and shot["attempts"] == 1+int(search)
        image, ids = player.frame_with_ids(t, shot["camera"])
        frame.paste(image, (x, 96))
        draw.text((x+30, 62), caption, accent, font=label)
        for i, (row, name) in enumerate(zip(shot["subjects"], ("Body visible", "Roof visible"))):
            assert ids.report()[row["id"]]["pixels"] == row["pixels"]
            left = x+30+i*183
            draw.text((left, 637), name, DIM, font=label)
            draw.text((left, 667), f'{100*row["visible_fraction"]:.1f}%', WHITE, font=stats)
        draw.text((x+432, 637), "Result", DIM, font=label)
        draw.text((x+432, 667), "PASS" if search else "OBSTRUCTED", accent, font=stats)
        draw.rectangle((x, 716, x+W-1, 719), fill=accent)
    draw.line((639, 96, 639, 615), "#0d1626", 3)
    for _ in range(4*FPS):
        yield frame


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stills", type=Path, help="also save the two illustrated checkpoints")
    args = parser.parse_args()
    if args.stills:
        args.stills.mkdir(parents=True, exist_ok=True)
    cmd = ["ffmpeg", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "1280x720", "-framerate", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
           "-threads", "3", "-crf", "16", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           str(args.output)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as video:
        for n, frame in enumerate(frames()):
            if args.stills and n in (int(4.5*FPS), 24*FPS):
                frame.save(args.stills/("framing-fair.png" if n < 24*FPS else "framing-search.png"))
            video.stdin.write(frame.tobytes())
            if n % FPS == 0:
                print(n, flush=True)
        video.stdin.close()
        if video.wait():
            raise SystemExit("FFmpeg failed")
