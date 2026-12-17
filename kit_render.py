"""Native CPU preview for the reconstruction kit's Round 1, Round 2 and mug jobs."""
import argparse
import ctypes as ct
import json
import math
from pathlib import Path
import re

import numpy as np
from PIL import Image

if __package__:
    from . import cpu3d
    from . import preview
    from .scene_records import prepare_scene
else:
    import cpu3d
    import preview
    from scene_records import prepare_scene


# Only match the three bare arrays in the order written by the kit. Unusual
# field orders, extra metadata and other encodings use the JSON decoder.
_FLAT = re.compile(rb'\{ *"positions": *\[([^\[\]]*)\], *"indices": *\[([^\[\]]*)\], *"colors": *\[([^\[\]]*)\]\}')


def _flat_model(data):
    lib = cpu3d.native._LIB
    if not hasattr(lib, "kit_numbers_v1"):
        return None
    match = _FLAT.fullmatch(data)
    if not match:
        return None
    parse = lib.kit_numbers_v1
    parse.argtypes = [ct.c_char_p, ct.c_size_t, ct.c_size_t, ct.c_size_t,
                      ct.c_void_p, ct.c_void_p]
    parse.restype = ct.c_int
    arrays = []
    for i in (1, 2, 3):
        start, end = match.span(i)
        a = np.empty(data.count(b",", start, end)+1, dtype="i8" if i == 2 else "f8")
        args = (None, a.ctypes.data) if i == 2 else (a.ctypes.data, None)
        if not parse(data, start, end, a.size, *args):
            return None
        arrays.append(a)
    return arrays


def _normals(vertices, faces):
    if vertices.ndim != 2 or faces.ndim != 2 or vertices.shape[1] != 3 or faces.shape[1] != 3:
        raise ValueError("Expected three columns for positions and faces")
    accumulate = cpu3d.native._LIB.kit_accumulate_v1
    ptr = cpu3d.native.pointer
    accumulate.argtypes = [ct.c_int64, ct.c_int64, ptr("f8"), ptr("i8"), ptr("f4")]
    accumulate.restype = ct.c_int
    normals = np.zeros(vertices.shape, "f4")
    if not accumulate(len(vertices), len(faces), vertices.astype(float, order='C'), faces, normals):
        raise ValueError("Invalid vertex index")
    return cpu3d.procedural._unit(normals.astype(float)).astype("f4").astype(float)


def load_model(path):
    """Read the kit's already-wound, zero-based JSON. Never flip these indices again."""
    data = Path(path).read_bytes()
    arrays = _flat_model(data)
    if arrays is None:
        model = json.loads(data)
        if not isinstance(model, dict):
            raise ValueError("Expected a model object")
        arrays = [np.asarray(model.get(k)) for k in ("positions", "indices", "colors")]
    if any(a.ndim != 1 or not a.size or a.size % 3 or a.dtype.kind not in "iuf" for a in arrays):
        raise ValueError("Expected flat numeric triples for positions, indices and colors")
    return _model_arrays(*(a.reshape(-1, 3) for a in arrays))


def _model_arrays(vertices, faces, colors):
    for a in (vertices, faces, colors):
        if (not isinstance(a, np.ndarray) or a.ndim != 2 or a.shape[1] != 3
                or not len(a) or a.dtype.kind not in "iuf"):
            raise ValueError("Expected nonempty numeric arrays with three columns")
    if faces.dtype.kind not in "iu" or faces.min() < 0 or faces.max() >= len(vertices):
        raise ValueError("Invalid vertex index")
    if not np.isfinite(vertices).all() or np.abs(vertices).max() > np.finfo("f4").max:
        raise ValueError("Positions must be finite float32 values")
    if colors.shape != vertices.shape or not np.isfinite(colors).all() or colors.min() < 0 or colors.max() > 1:
        raise ValueError("Expected one RGB triple in [0, 1] per vertex")
    v = vertices.astype("f4", order="C")
    f = faces.astype("i8", order="C")
    attrs = {"colors": colors.astype("f4").astype(float)}
    if hasattr(cpu3d.native._LIB, "kit_accumulate_v1"):
        attrs["normals"] = _normals(v, f)
    return v, f, attrs


def _scene(objects, bg, direction, color, geometry):
    env = dict(background=dict(top=bg, bottom=bg), ground=False, fog=None,
               light=dict(direction=direction, color=color, intensity=1))
    return prepare_scene(dict(environment=env, objects=objects), None, geometry, cpu3d.rotation)


def kai_scene(model, *, first=False, arrays=None):
    # Key lights round to the nearest sRGB byte. Background bytes truncate.
    bg, key, spec = ("#e5e5e5", "#8c8c8c", .05) if first else ("#e6e6e6", "#808080", .04)
    obj = dict(id="kai", shape=dict(type="box"),
               material=dict(color="#ffffff", specular=spec, doubleSided=True))
    def geometry(_):
        return load_model(model) if arrays is None else _model_arrays(*arrays)

    return _scene([obj], bg, [.3, .6, .8], key, geometry)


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
    return _round2_job(json.loads(Path(path).read_bytes()))


def _round2_job(job):
    if not isinstance(job, dict) or not all(type(job.get(k)) is int and 1 <= job[k] <= 8192
                                            for k in ("W", "H")):
        raise ValueError("Expected integer W and H in 1..8192")
    for field in ("model", "out"):
        if not isinstance(job.get(field), str) or not job[field]:
            raise ValueError(f"Expected a {field} path")
    if not isinstance(job.get("shots"), list) or not job["shots"]:
        raise ValueError("Expected a nonempty list of shots")
    for key in ("depth_png", "unlit"):
        cpu3d.validation.boolean(job.get(key, False), key)
    shots = []
    for shot in job["shots"]:
        if not isinstance(shot, dict) or "name" not in shot:
            raise ValueError("Each shot needs a name")
        name = shot["name"]
        if not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9._-]*", name):
            raise ValueError("Expected a plain shot name")
        if "calibration" in shot:
            if any(k in shot for k in ("pos", "target", "fov")):
                raise ValueError("Calibrated shots cannot include perspective settings")
            cam = cpu3d.calibrated_camera(shot["calibration"], job["W"], job["H"])
        else:
            if job.get("depth_png") or not all(k in shot for k in ("pos", "target", "fov")):
                raise ValueError("Expected a calibration or perspective pos, target and fov")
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
    """Column-major world-to-view and projection matrices. NDC depth spans −1 to 1."""
    view = cpu3d.camera_view(camera, height)
    eye, *axes = view[:12].reshape(4, 3)
    matrix = np.eye(4)
    matrix[:3, :3] = axes
    matrix[:3, 3] = -np.asarray(axes) @ eye
    f, n, z = view[12:]
    proj = np.array([[f/(8*width), 0, 0, 0], [0, f/(8*height), 0, 0],
                     [0, 0, (z+n)/(n-z), 2*z*n/(n-z)], [0, 0, -1, 0]])
    if cpu3d.validation.orthographic(camera):
        proj[2:] = [[0, 0, 2/(n-z), (z+n)/(n-z)], [0, 0, 0, 1]]
    return dict(view=matrix.T.ravel().tolist(), projection=proj.T.ravel().tolist())


def render_shots(player, shots, out, *, buffers=False, depth=False, depth_png=False):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cameras = {}
    for name, camera in shots:
        if buffers or depth_png:
            rgb, ids, inverse = player.frame_with_buffers(camera)
            h, w = inverse.shape
        else:
            rgb = player.frame(camera)
            if depth:
                inverse = player.depth
        if depth_png:
            codes = cpu3d.reference_depth(inverse, camera)
            Image.fromarray(codes).save(out/(name+".depth.png"))
        if buffers:
            cameras[name] = matrices(camera, w, h)
            mask = ids.faces >= 0
            if not np.array_equal(mask, inverse > 0):
                raise ValueError(f"Face coverage and depth disagree for {name}")
            Image.fromarray(mask.astype("uint8")*255).save(out/(name+".mask.png"))
        Image.fromarray(np.asarray(rgb)).convert("RGBA").save(out/(name+".png"))
        if depth or buffers:
            inverse.astype("<f4", copy=False).tofile(out/(name+".depth"))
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


def render_kit(mode, paths, *, buffers=False, arrays=None):
    """Render exported data in this interpreter, optionally reusing the arrays just written."""
    cpu3d.native.resolve("native")
    if mode == "mug":
        render_mug(Path(paths[0]), buffers=buffers)
    elif mode == "round1":
        scene = kai_scene(paths[0], first=True, arrays=arrays)
        player = KitPreview(scene, 512, 640, .75, .55)
        render_shots(player, round1_shots(), paths[1], buffers=buffers)
    elif mode == "round2":
        job = json.loads(Path(paths[0]).read_bytes())
        model, out, w, h, shots = _round2_job(job)
        records = kai_scene(model, arrays=arrays)
        player = (cpu3d.StaticView(records, w, h, unlit=True) if job.get("unlit") else
                  KitPreview(records, w, h, .78, .6))
        render_shots(player, shots, out, buffers=buffers, depth_png=job.get("depth_png", False))
    else:
        raise ValueError("Expected round1, round2 or mug")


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
    paths = {"mug": ("out",), "round1": ("model", "out"), "round2": ("job",)}
    try:
        render_kit(args.mode, [getattr(args, k) for k in paths[args.mode]], buffers=args.buffers)
    except (ValueError, OSError, RuntimeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
