"""24-second Python shaded demo. The water treatment is a movie-only experiment."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"castle"))
from check_castle import ROOT, SIZE, cpu3d as c


def water(image, depth, cam, t):
    """Attenuate with distance and sample moving light shafts along each camera ray."""
    h, w = depth.shape
    eye, right, up, back = np.asarray(c.camera_vectors(cam)[0], "f4").reshape(4, 3)
    f = h/(2*np.tan(np.deg2rad(55/2)))
    y, x = np.ogrid[:h, :w]
    dx, dy = ((x+.5-w/2)/f).astype("f4"), ((h/2-y-.5)/f).astype("f4")
    distance = np.sqrt(1+dx*dx+dy*dy)/np.maximum(depth, .02)
    transmission = np.exp(-.066*distance)
    transmission[depth == 0] = 0
    # Compute the light field on a lower resolution grid. Columns are aligned
    # to the key light, with phase changing slowly at the water surface.
    def ray(i):
        return dx[:, 2::4]*right[i]+dy[2::4]*up[i]-back[i]
    u, v = ray(0)-.5*ray(1), ray(2)-.25*ray(1)
    beam = np.zeros_like(u)
    for z in np.linspace(1, 22, 12, dtype="f4"):
        a = (eye[0]-.5*eye[1]+z*u)*1.12
        b = (eye[2]-.25*eye[1]+z*v)*1.12
        wave = np.sin(a+.5*t+.7*np.sin(b-.3*t)) + np.cos(1.4*b+.35*t+.8*np.sin(a))
        beam += np.maximum(0, wave-.86)**2 * np.exp(-.055*z)
    light = np.array(Image.fromarray(beam).resize((w, h), Image.Resampling.BILINEAR))
    rise = np.clip((dy*up[1]-back[1]+.18)*1.6, 0., 1.)
    out = np.asarray(image, dtype="f4")
    for i, (deep, surface, shaft, absorption) in enumerate(
            [(5, 26, 11, 1.75), (52, 124, 18, 1.0), (66, 154, 17, .83)]):
        tr = transmission**absorption
        medium = deep+(surface-deep)*rise+shaft*light
        out[:, :, i] = out[:, :, i]*tr + (1-tr)*medium
    return Image.fromarray(np.clip(out+.5, 0, 255).astype("u1"))


def shots(frames=range(720)):
    doc = json.loads((ROOT/"seagrass.json").read_bytes())
    env = doc["environment"]
    env["light"]["intensity"] = 1.45
    records = c.prepare(doc)
    w, h = 2*SIZE[0], 2*SIZE[1]
    player = c.AnimatedView(records, w, h, backend="native")
    for frame in frames:
        t = frame/30
        cam = c.camera_at(records, t)
        cam["pitch"] -= 4
        cam["distance"] *= 1.16
        cam["target"] = list(cam["target"])
        cam["target"][1] += .9
        mesh = player.mesh_at(t)
        result = c.camera_pass(mesh, cam, w, h, "native")
        eye, inv, grid, depth, _ = result
        shadow = c._shadow_for(mesh, env, "native")
        image = c._shade(result.draw_mesh, env, w, h, "native", shadow, eye, inv, grid,
                         result.pieces)
        yield water(image, depth.reshape(h, w), cam, t)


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
