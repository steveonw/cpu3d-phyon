"""Native CPU preview for the reconstruction kit's Round 1, Round 2 and mug jobs."""
import argparse
import json
import math
from pathlib import Path
import re

import numpy as np
from PIL import Image

import cpu3d
import preview
from scene_records import prepare_scene


def load_model(path):
    """Read the kit's already-wound, zero-based JSON. Never flip these indices again."""
    model = json.loads(Path(path).read_bytes())
    if not isinstance(model, dict):
        raise ValueError("Expected a model object")
    arrays = []
    for name in ("positions", "indices", "colors"):
        raw = np.asarray(model.get(name))
        if raw.ndim != 1 or not raw.size or raw.size % 3 or raw.dtype.kind not in "iuf":
            raise ValueError(f"Expected flat numeric {name} triples")
        arrays.append(raw.reshape(-1, 3))
    vertices, faces, colors = arrays
    if faces.dtype.kind not in "iu" or faces.min() < 0 or faces.max() >= len(vertices):
        raise ValueError("Invalid vertex index")
    if not np.isfinite(vertices).all() or np.abs(vertices).max() > np.finfo("f4").max:
        raise ValueError("Positions must be finite float32 values")
    if colors.shape != vertices.shape or not np.isfinite(colors).all() or colors.min() < 0 or colors.max() > 1:
        raise ValueError("Expected one RGB triple in [0, 1] per vertex")
    return vertices.astype("f4"), faces.astype("i8"), {"colors": colors.astype("f4").astype(float)}


def _scene(objects, bg, direction, color, geometry):
    env = dict(background=dict(top=bg, bottom=bg), ground=False, fog=None,
               light=dict(direction=direction, color=color, intensity=1))
    return prepare_scene(dict(environment=env, objects=objects), None, geometry, cpu3d.rotation)


def kai_scene(model, *, first=False):
    # Key lights round to the nearest sRGB byte. Background bytes truncate.
    bg, key, spec = ("#e5e5e5", "#8c8c8c", .05) if first else ("#e6e6e6", "#808080", .04)
    obj = dict(id="kai", shape=dict(type="box"),
               material=dict(color="#ffffff", specular=spec, doubleSided=True))
    return _scene([obj], bg, [.3, .6, .8], key, lambda _: load_model(model))


class KitPreview(preview.Preview):
    """Use the kit's linear hemisphere colors with the usual fast Gouraud path."""
    def __init__(self, records, width, height, sky, ground):
        self.ambient = np.broadcast_to(np.array([sky, ground], float).reshape(2, -1), (2, 3))
        super().__init__(records, width, height)

    def _block(self, records, obj):
        return preview._block(records, obj, self._materials[obj.material_id],
                              *self._lighting, ambient=self.ambient)


def round1_shots():
    def shot(name, degrees, elevation):
        a, e = degrees*math.pi/180, elevation*math.pi/180
        eye = [-9*math.cos(e)*math.sin(a), .5+9*math.sin(e), 9*math.cos(e)*math.cos(a)]
        return name, dict(position=eye, target=[0, .5, 0], fov=7.4, near=1, far=30)

    for angle in range(0, 360, 45):
        yield shot(f"view_{angle}", angle, 0)
    yield shot("new_high", 30, 25)
    yield shot("new_back", 200, 10)
    for i in range(72):
        yield shot(f"turn_{i:03d}", i*5, 8)


def round2_job(path):
    """Resolve paths against the caller's working directory, just like r2_render.mjs."""
    job = json.loads(Path(path).read_bytes())
    if not isinstance(job, dict) or not all(type(job.get(k)) is int and 1 <= job[k] <= 8192
                                            for k in ("W", "H")):
        raise ValueError("Expected integer W and H in 1..8192")
    for field in ("model", "out"):
        if not isinstance(job.get(field), str) or not job[field]:
            raise ValueError(f"Expected a {field} path")
    if not isinstance(job.get("shots"), list) or not job["shots"]:
        raise ValueError("Expected a nonempty list of shots")
    shots = []
    for shot in job["shots"]:
        if not isinstance(shot, dict) or not all(k in shot for k in ("name", "pos", "target", "fov")):
            raise ValueError("Each shot needs name, pos, target and fov")
        name = shot["name"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", name):
            raise ValueError("Expected a plain shot name")
        cam = dict(position=shot["pos"], target=shot["target"], fov=shot["fov"], near=1, far=200)
        cpu3d.camera_view(cam, job["H"])
        shots.append((name, cam))
    return Path(job["model"]), Path(job["out"]), job["W"], job["H"], shots


def mug_scene():
    """Rebuild gt.mjs in Y-up coordinates, including separate corners for each face."""
    profile = [[0, 0], [.4, 0], [.42, .03]]
    profile.extend([.42, y/1000] for y in range(50, 1000, 25))
    profile.extend([[.42, 1], [.38, 1]])
    profile.extend([.38, y/1000] for y in range(975, 110, -25))
    profile.extend([[.38, .10], [.2, .10], [0, .10]])
    angles = [-math.pi/2+math.pi*i/24 for i in range(25)]
    path = [[.4+.24*math.cos(a), .52+.27*math.sin(a), 0] for a in angles]
    shapes = [dict(type="lathe", profile=profile, segments=64),
              dict(type="tube", path=path, radius=.045, sides=14)]
    objects = [dict(id=name, shape=shape, material=dict(color="#cccccc", specular=.15))
               for name, shape in zip(("body", "handle"), shapes)]

    def geometry(shape):
        vertices, faces = cpu3d.geometry(shape)
        corners = vertices[faces].astype("f4").astype(float)
        colors = np.tile([.15, .35, .75], (len(faces), 1))
        if shape["type"] == "lathe":
            x, y, z = corners.mean(axis=1).T
            colors[(y <= .55) | (y >= .70)] = [.93, .90, .84]
            colors[(np.hypot(x, z) < .395) & (y > .095)] = [.55, .42, .33]
        attr = {"colors": np.repeat(colors.astype("f4").astype(float), 3, axis=0)}
        return corners.reshape(-1, 3), np.arange(faces.size).reshape(-1, 3), attr

    return _scene(objects, "#f7f7f7", [.4, .8, .5], "#ffffff", geometry)


def mug_cameras():
    angles = [(i*45, 25) for i in range(8)] + [(22.5+i*90, 60) for i in range(4)]
    for i, (az, el) in enumerate(angles):
        a, e = az*math.pi/180, el*math.pi/180
        eye = [.08+3.2*math.cos(e)*math.sin(a), .5+3.2*math.sin(e), 3.2*math.cos(e)*math.cos(a)]
        yield dict(file=f"views/{i:02d}.png", az=az, el=el, position=eye,
                   target=[.08, .5, 0], fov=35, W=384, H=384)


def _write_obj(records, path):
    with path.open("w") as f:
        for obj in records.instances:
            vertices, faces = records.geometries[obj.geometry_id]
            for x, y, z in vertices:
                f.write(f"v {x} {y} {z}\n")
            for a, b, c in faces+obj.vertex_range[0]+1:
                f.write(f"f {a} {b} {c}\n")


def matrices(camera, width, height):
    """Column-major world-to-view and perspective matrices, like the JS Camera."""
    view = cpu3d.camera_view(camera, height)
    eye, *axes = view[:12].reshape(4, 3)
    matrix = np.eye(4)
    matrix[:3, :3] = axes
    matrix[:3, 3] = -np.asarray(axes) @ eye
    f, n, z = view[12:]
    proj = np.array([[f/(8*width), 0, 0, 0], [0, f/(8*height), 0, 0],
                     [0, 0, (z+n)/(n-z), 2*z*n/(n-z)], [0, 0, -1, 0]])
    return dict(view=matrix.T.ravel().tolist(), projection=proj.T.ravel().tolist())


def render_shots(player, shots, out, *, buffers=False, depth=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    h, w = player.depth.shape
    cameras = {}
    for name, camera in shots:
        if buffers:
            rgb, ids = player.frame_with_ids(camera)
            cameras[name] = matrices(camera, w, h)
            mask = ids.faces >= 0
            if not np.array_equal(mask, player.depth > 0):
                raise ValueError(f"Face coverage and depth disagree for {name}")
            Image.fromarray(mask.astype("uint8")*255).save(out/(name+".mask.png"))
        else:
            rgb = player.frame(camera)
        Image.fromarray(rgb).convert("RGBA").save(out/(name+".png"))
        if depth or buffers:
            player.depth.astype("<f4", copy=False).tofile(out/(name+".depth"))
    if buffers:
        (out/"matrices.json").write_text(json.dumps(cameras, indent=2)+"\n")


def render_mug(out, *, buffers=False):
    records = mug_scene()
    player = KitPreview(records, 384, 384, [.55, .55, .6], [.3, .28, .26])
    cameras = list(mug_cameras())
    shots = [(f"{i:02d}", dict(position=c["position"], target=c["target"],
                               fov=c["fov"], near=.1, far=20)) for i, c in enumerate(cameras)]
    render_shots(player, shots, out/"views", buffers=buffers, depth=True)
    (out/"cameras.json").write_text(json.dumps(cameras, indent=1)+"\n")
    _write_obj(records, out/"mug.obj")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmds = parser.add_subparsers(dest="mode", required=True)
    r1 = cmds.add_parser("round1")
    r1.add_argument("model", type=Path)
    r1.add_argument("out", type=Path)
    r2 = cmds.add_parser("round2")
    r2.add_argument("job", type=Path)
    mug = cmds.add_parser("mug")
    mug.add_argument("out", type=Path)
    for command in (r1, r2, mug):
        command.add_argument("--buffers", action="store_true",
                             help="Also export inverse depth, coverage masks and camera matrices")
    args = parser.parse_args()
    try:
        if args.mode == "mug":
            render_mug(args.out, buffers=args.buffers)
        elif args.mode == "round1":
            player = KitPreview(kai_scene(args.model, first=True), 512, 640, .75, .55)
            render_shots(player, round1_shots(), args.out, buffers=args.buffers)
        else:
            model, out, w, h, shots = round2_job(args.job)
            player = KitPreview(kai_scene(model), w, h, .78, .6)
            render_shots(player, shots, out, buffers=args.buffers)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
