"""Render the texture comparison with cpu3d. FFmpeg and DejaVu Sans encode the optional movie."""
import argparse
from copy import deepcopy
from functools import lru_cache
import math
from pathlib import Path
import subprocess

from PIL import Image, ImageDraw, ImageFont

from check_textures import ROOT, c, data

FPS = 30
SIZE = (1280, 720)
BG, TYPE, MINT, MUTED = "#091626", "#f6f6f2", "#69edcf", "#afc4da"
TITLES = dict(phone=("Phone", "The display stays behind the camera lens."),
              neon=("Neon", "The windows and signs use ten PNGs across 85 surfaces."),
              painted=("Pilot", "Planar face, cylindrical chest, spherical shoulders and box-mapped boots."))


@lru_cache(None)
def font(size, bold):
    return ImageFont.truetype("DejaVuSans"+("-Bold" if bold else "")+".ttf", size)


def label(im, x, y, text, size, fill=TYPE, bold=False):
    ImageDraw.Draw(im).text((x, y), text, font=font(size, bold), fill=fill, anchor="lt")


def view(doc, name, w, h, plain=False):
    if plain:
        doc = deepcopy(doc)
        for obj in doc["objects"]:
            obj.get("material", {}).pop("texture", None)
    return c.StaticView(doc, w, h, backend="native", texture_root=ROOT/"examples" if name=="painted" else ROOT)


def poster(inputs):
    im = Image.new("RGB", SIZE, BG)
    label(im, 42, 32, "CPU3D     /     STEP 08C", 19, MINT, True)
    label(im, 40, 76, "Shaded textures", 45, TYPE, True)
    for i, (name, title, note) in enumerate([("phone", "Phone", "A screen behind the glass"),
                                              ("neon", "Neon", "Ten PNGs on 85 surfaces"),
                                              ("painted", "Pilot", "Four projections on one model")]):
        doc = inputs[name]
        camera = dict(doc["camera"])
        if name == "phone":
            camera.update(target=[-.51, .93, .1], distance=2.28, yaw=19, pitch=4)
        image = view(doc, name, 768, 876).frame(camera)
        x = 40+i*408
        im.paste(image.resize((384, 438), Image.Resampling.LANCZOS), (x, 157))
        label(im, x, 620, title, 27, TYPE, True)
        label(im, x, 662, note, 21, MUTED)
    return im


def frames(inputs):
    for name, seconds in (("phone", 4), ("neon", 4), ("painted", 8)):
        doc = inputs[name]
        title, note = TITLES[name]
        panel = Image.new("RGB", SIZE, BG)
        label(panel, 32, 25, "CPU3D    /    08C", 20, MINT, True)
        label(panel, 32, 72, "Material color", 26, MUTED, True)
        label(panel, 655, 72, "Shaded textures", 26, TYPE, True)
        label(panel, 32, 663, title, 23, MINT, True)
        label(panel, 164, 664, note, 21)
        views = [view(doc, name, 900, 792, plain) for plain in (True, False)]
        for i in range(seconds*FPS):
            t = i/(seconds*FPS-1)
            ease = .5-.5*math.cos(math.pi*t)
            camera = dict(doc["camera"])
            if name == "phone":
                camera.update(target=[-.48, .94+.19*ease, .16], distance=2.26-.6*ease,
                              yaw=32-46*ease, pitch=9-13*ease)
            elif name == "neon":
                camera.update(distance=56-26*ease, pitch=4+5*ease)
            else:
                camera.update(yaw=22+360*ease, pitch=10+14*math.sin(math.pi*t)**2)
            frame = panel.copy()
            for x, renderer in zip((32, 650), views):
                shot = renderer.frame(camera)
                frame.paste(shot.resize((600, 528), Image.Resampling.LANCZOS), (x, 114))
            yield frame


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--poster", type=Path)
    parser.add_argument("--movie", type=Path)
    args = parser.parse_args()
    inputs = data()
    if args.poster:
        poster(inputs).save(args.poster)
    if args.movie:
        cmd = ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
               "-s", "1280x720", "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264",
               "-threads", "3", "-preset", "fast", "-crf", "16", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(args.movie)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as enc:
            for im in frames(inputs):
                enc.stdin.write(im.tobytes())
            enc.stdin.close()
            if enc.wait():
                raise RuntimeError("FFmpeg failed")
