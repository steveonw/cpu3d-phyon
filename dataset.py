"""Export and read synchronized CPU3D training frames. See tests/dataset/README.md."""
import argparse
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

if __package__:
    from . import cpu3d as c
    from .kit_render import matrices
    from .preview import Preview
    from .textures import load_png
else:
    import cpu3d as c
    from kit_render import matrices
    from preview import Preview
    from textures import load_png


FORMAT = "cpu3d-dataset-v1"
CONVENTIONS = dict(
    raster="H x W, rows top down, pixel centers (x + 0.5, y + 0.5) from top left",
    camera="right-handed, +X right, +Y up, forward -Z, vertical fov in degrees",
    matrices="column-major, clip = projection @ view @ world, NDC Z from -1 to +1",
    depth="positive -Z in camera space, scene units, 0 for no hit",
    inverse_depth="1 / depth in reciprocal scene units, 0 for no hit",
    faces="original zero-based scene triangle, -1 for floor and sky",
    ids="1-based object table codes, 0 for floor and sky",
    masks="mask = ids > 0, coverage = inverse_depth > 0, white means true",
    bbox="left, top, right, bottom with exclusive upper limits",
    sampling="first view follows the camera, remaining views use a seeded Y orbit")
EXTENDED = dict(CONVENTIONS,
    camera="right-handed, +X right, +Y up, forward -Z, vertical fov degrees or ortho_height in scene units",
    reference_depth="optional uint16 depth.png, 0 for no hit, (q-32768)/54500 toward camera from target plane")


def _format(records, opts):
    if (opts.get("depth_png") or opts["renderer"] == "unlit"
            or c.validation.orthographic(opts["camera"] or records.document["camera"])):
        return "cpu3d-dataset-v2", EXTENDED
    return FORMAT, CONVENTIONS


ARRAYS = {"depth": "<f4", "inverse_depth": "<f4", "ids": "<u4", "faces": "<i4"}


def _require(condition, message):
    if not condition:
        raise ValueError(message)


def _json(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, indent=2)+"\n"


def _write_json(path, data):
    path.write_bytes(_json(data).encode("utf-8"))


def _hash(path):
    h = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _check(path, expected):
    _require(_hash(path) == expected, f"Checksum mismatch in {path}")


def _table(records):
    # Retain a slot for disabled and fully occluded objects. JSON keys would
    # conflate a numeric ID with a string containing the same digits.
    return [dict(code=i, id=obj.object_id, enabled=obj.visible, faces=list(obj.face_range))
            for i, obj in enumerate(records.instances, 1)]


def _source(scene, root, dest):
    """Freeze the inputs, using controlled filenames even for user-supplied paths."""
    doc = json.loads(_json(c.prepare(scene).document))
    dest.mkdir()
    images = {}
    for obj in doc["objects"]:
        mat = obj["material"]
        src = mat.get("texture")
        if not src or not obj.get("visible", True):
            continue
        if src not in images:
            name = f"image-{len(images):04d}.png"
            Image.fromarray(load_png(root, src)).save(dest/name)
            images[src] = name
        mat["texture"] = images[src]
    _write_json(dest/"scene.json", doc)
    return {p.name: _hash(p) for p in sorted(dest.iterdir())}


def _inputs(folder, digests):
    _require(isinstance(digests, dict) and "scene.json" in digests, "Missing source scene")
    names = {"scene.json"} | {f"image-{i:04d}.png" for i in range(len(digests)-1)}
    _require(set(digests) == names, "Unexpected source file")
    for name in names:
        _check(folder/name, digests[name])
    doc = json.loads((folder/"scene.json").read_bytes())
    for obj in doc["objects"]:
        src = obj["material"].get("texture")
        if src and obj.get("visible", True):
            _require(src in names and src != "scene.json", "Untracked texture")
    return c.prepare(doc)


def _settings(width, height, times, views, seed, camera, renderer, backend, shadows,
              atmosphere, instance_masks, depth_png=False):
    _require(renderer in ("preview", "shaded", "unlit"), "Choose preview, shaded or unlit")
    _require(type(depth_png) is bool, "Expected a depth PNG flag")
    if renderer == "unlit":
        shadows = False
        _require(atmosphere == "off", "Unlit output requires atmosphere off")
    limit = 8192 if renderer == "preview" else 16384
    _require(all(type(n) is int and 0 < n <= limit for n in (width, height)),
             f"Width and height must be integers from 1 to {limit}")
    _require(type(views) is int and views > 0, "views must be a positive integer")
    _require(type(seed) is int, "seed must be an integer")
    _require(type(instance_masks) is bool and type(shadows) is bool, "Expected mask and shadow flags")
    _require(not isinstance(times, (str, bytes)), "Expected a sequence of times")
    times = [float(c.validation.number(t, "time")) for t in times]
    _require(times, "Supply at least one time")
    camera = None if camera is None else c.validation.camera(camera)
    if renderer == "preview":
        _require(backend in ("auto", "native"), "Preview requires the native backend")
        _require(atmosphere == "off", "Atmosphere requires shaded rendering")
        backend, shadows = "native", False
    _require(backend in ("auto", "native", "hybrid", "numpy"), "Unknown backend")
    return dict(width=width, height=height, times=times, views=views, seed=seed, camera=camera,
                **({"depth_png": True} if depth_png else {}),
                renderer=renderer, backend=backend, shadows=shadows,
                atmosphere=c.medium.quality(atmosphere), instance_masks=instance_masks)


def _shot(records, options, time, i):
    # A deterministic phase independent of RNG state and the number of times.
    seed = str(options["seed"]).encode("ascii")
    phase = (int.from_bytes(sha256(seed).digest()[:6], "big") / 2**48 - .5)*.8
    count = options["views"]
    base = options["camera"] or c.camera_at(records, time)
    camera = dict(base)
    angle = 360*(i+phase)/count if i else 0.
    if i and "position" in base:
        target = np.array(base["target"])
        turn = c.rotation([0, angle, 0])
        camera["position"] = (turn @ (np.array(base["position"])-target)+target).tolist()
        camera["up"] = (turn @ base["up"]).tolist()
    elif i:
        camera["yaw"] += angle
    return time, i, angle, c.validation.camera(camera)


def _shots(records, options):
    for time in options["times"]:
        for index in range(options["views"]):
            yield _shot(records, options, time, index)


def _calibration(camera, w, h):
    v = c.camera_view(camera, h)
    focal, near, far = v[12:]
    lens = (dict(ortho_height=camera["ortho_height"], pixels_per_unit=focal/16)
            if c.validation.orthographic(camera) else dict(fov=camera.get("fov", 55)))
    return dict(camera=camera, eye=v[:3].tolist(), **lens,
                near=near, far=far, fx=focal/16, fy=focal/16, cx=w/2, cy=h/2,
                **matrices(camera, w, h))


def _linear(inverse):
    _require(np.isfinite(inverse).all() and (inverse >= 0).all(), "Invalid inverse depth")
    with np.errstate(over="ignore"):
        z = np.divide(1., inverse, out=np.zeros_like(inverse), where=inverse > 0)
    _require(np.isfinite(z).all(), "Depth outside float32 range")
    return z


def _codes(visibility):
    result = np.zeros(visibility.faces.shape, dtype="<u4")
    mask = visibility.faces >= 0
    result[mask] = 1 + visibility.records.face_instance[visibility.faces[mask]]
    return result


def _player(records, root, opts):
    if opts["renderer"] == "preview":
        return Preview(records, opts["width"], opts["height"], texture_root=root)
    return c.AnimatedView(records, opts["width"], opts["height"], opts["shadows"],
                          opts["backend"], atmosphere=opts["atmosphere"], texture_root=root,
                          unlit=opts["renderer"] == "unlit")


def _draw(player, time, camera):
    if isinstance(player, Preview):
        image, vis, inv = player.frame_with_buffers(camera, time=time)
    else:
        image, vis, inv = player.frame_with_buffers(time, camera)
    return np.asarray(image), vis, inv


def _save_frame(folder, player, shot, opts):
    time, view_index, angle, cam = shot
    rgb, vis, inv = _draw(player, time, cam)
    ids = _codes(vis)
    arrays = dict(faces=vis.faces, ids=ids, inverse_depth=inv, depth=_linear(inv))
    folder.mkdir(parents=True)
    Image.fromarray(rgb).save(folder/"rgb.png")
    if opts.get("depth_png"):
        Image.fromarray(c.reference_depth(inv, cam)).save(folder/"depth.png")
    for key, dtype in ARRAYS.items():
        np.save(folder/(key+".npy"), arrays[key].astype(dtype, copy=False), allow_pickle=False)
    for name, mask in (("mask", ids > 0), ("coverage", inv > 0)):
        Image.fromarray(mask.astype("u1")*255).save(folder/(name+".png"))
    visible = []
    for code, row in enumerate(vis.report_rows(), 1):
        if not row["pixels"]:
            continue
        visible.append(dict(code=code, pixels=row["pixels"], bbox=row["bbox"]))
        if opts["instance_masks"]:
            (folder/"masks").mkdir(exist_ok=True)
            Image.fromarray((ids == code).astype("u1")*255).save(folder/f"masks/{code:06d}.png")
    files = {p.relative_to(folder).as_posix(): _hash(p) for p in sorted(folder.rglob("*")) if p.is_file()}
    meta = dict(time=time, view_index=view_index, orbit_degrees=angle, visible=visible,
                object_pixels=int(np.count_nonzero(ids)), surface_pixels=int(np.count_nonzero(inv)),
                files=files, **_calibration(cam, opts["width"], opts["height"]))
    _write_json(folder/"frame.json", meta)
    return _hash(folder/"frame.json")


def export_dataset(scene, output, *, width=640, height=480, times=(0.,), views=1, seed=0,
                   camera=None, renderer="shaded", backend="auto", shadows=True,
                   atmosphere="off", texture_root=None, instance_masks=False, depth_png=False):
    """Write a self-contained batch in a new directory. Reuse one player across views."""
    opts = _settings(width, height, times, views, seed, camera, renderer, backend, shadows,
                     atmosphere, instance_masks, depth_png)
    opts["backend"] = c.native.resolve(opts["backend"])
    dest = Path(output).absolute()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(f"Choose a new dataset directory: {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    root = Path(__file__).resolve().parent if texture_root is None else Path(texture_root)
    with TemporaryDirectory(dir=dest.parent, prefix=".cpu3d-") as stage:
        batch = Path(stage)/"batch"
        batch.mkdir()
        source = batch/"source"
        hashes = _source(scene, root, source)
        records = _inputs(source, hashes)
        fmt, conventions = _format(records, opts)
        if depth_png and not c.validation.orthographic(opts["camera"] or records.document["camera"]):
            raise ValueError("Depth PNG requires an orthographic camera")
        player = _player(records, source, opts)
        frames = []
        for index, shot in enumerate(_shots(records, opts)):
            frames.append(_save_frame(batch/f"frames/{index:06d}", player, shot, opts))
        _write_json(batch/"manifest.json", dict(format=fmt, conventions=conventions, options=opts,
                    objects=_table(records), source=hashes, frames=frames))
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(dest)
        batch.rename(dest)
    return Dataset(dest)


@dataclass
class Frame:
    """A loaded frame. Coordinates for lookups are integer x, y from the top left."""
    rgb: np.ndarray
    depth: np.ndarray
    inverse_depth: np.ndarray
    ids: np.ndarray
    faces: np.ndarray
    mask: np.ndarray
    coverage: np.ndarray
    metadata: dict
    objects: list

    def mask_for(self, object_id):
        for row in self.objects:
            if type(row["id"]) is type(object_id) and row["id"] == object_id:
                return self.ids == row["code"]
        raise KeyError(object_id)

    def object_at(self, x, y):
        self._bounds(x, y)
        code = int(self.ids[y, x])
        return self.objects[code-1]["id"] if code else None

    def _bounds(self, x, y):
        if not (0 <= x < self.ids.shape[1] and 0 <= y < self.ids.shape[0]):
            raise IndexError("Pixel outside frame")

    def world_at(self, x, y):
        """Back-project a pixel center with its axial depth. Sky has no world point."""
        self._bounds(x, y)
        m = self.metadata
        z = float(self.depth[y, x])
        if not z:
            return None
        scale = 1. if "ortho_height" in m else z
        point = np.array([(x+.5-m["cx"])*scale/m["fx"], (m["cy"]-y-.5)*scale/m["fy"], -z, 1.])
        return (np.linalg.inv(np.array(m["view"]).reshape(4, 4).T) @ point)[:3]


def _image(path, size, mode):
    with Image.open(path, formats=["PNG"]) as im:
        _require(im.mode == mode and im.size == size, f"Wrong image layout in {path}")
        return np.array(im)


def _mask(path, size):
    values = _image(path, size, "L")
    _require(((values == 0) | (values == 255)).all(), f"Non-binary mask in {path}")
    return values == 255


def _load_frame(folder, meta, options, objects):
    w, h = size = options["width"], options["height"]
    files = {"rgb.png", "mask.png", "coverage.png"} | {name+".npy" for name in ARRAYS}
    arrays = {}
    for name, dtype in ARRAYS.items():
        path = folder/(name+".npy")
        a = np.load(path, allow_pickle=False)
        _require(a.shape == (h, w) and a.dtype == np.dtype(dtype), f"Wrong array layout in {path}")
        arrays[name] = a
    frame = Frame(_image(folder/"rgb.png", size, "RGB"), **arrays,
                  mask=_mask(folder/"mask.png", size), coverage=_mask(folder/"coverage.png", size),
                  metadata=meta, objects=objects)
    faces, ids, inv = frame.faces, frame.ids, frame.inverse_depth
    _require(np.array_equal(frame.depth, _linear(inv)), "Depth mismatch")
    if options.get("depth_png"):
        files.add("depth.png")
        with Image.open(folder/"depth.png", formats=["PNG"]) as im:
            _require(im.mode in ("I;16", "I") and im.size == size and
                     np.array_equal(np.asarray(im), c.reference_depth(inv, meta["camera"])),
                     "Reference depth mismatch")
    _require(np.array_equal(frame.coverage, inv > 0), "Coverage mismatch")
    _require(np.array_equal(frame.mask, ids > 0) and not (frame.mask & ~frame.coverage).any(),
             "Object mask mismatch")
    ends = np.asarray([row["faces"][1] for row in objects], dtype=np.int64)
    _require((faces >= -1).all() and (faces < (ends[-1] if len(ends) else 0)).all(), "Invalid face")
    y, x = np.nonzero(faces >= 0)
    slots = np.searchsorted(ends, faces[y, x], side="right")
    _require(len(x) == int(frame.mask.sum()) and np.array_equal(ids[y, x], slots+1),
             "Face and object IDs disagree")
    _require(meta["object_pixels"] == len(x) and meta["surface_pixels"] == int(frame.coverage.sum()),
             "Pixel counts disagree")
    counts = np.bincount(slots, minlength=len(objects))
    lo = np.full((2, len(objects)), max(size), int)
    hi = np.zeros_like(lo)
    for axis, coord in enumerate((x, y)):
        np.minimum.at(lo[axis], slots, coord)
        np.maximum.at(hi[axis], slots, coord+1)
    rows = []
    for slot in np.flatnonzero(counts):
        code = int(slot)+1
        box = [*lo[:, slot], *hi[:, slot]]
        rows.append(dict(code=code, pixels=int(counts[slot]), bbox=box))
        if options["instance_masks"]:
            name = f"masks/{code:06d}.png"
            files.add(name)
            _require(np.array_equal(_mask(folder/name, size), ids == code), "Instance mask mismatch")
    _require(meta["visible"] == rows, "Visible object statistics disagree")
    _require(set(meta["files"]) == files, "File list mismatch")
    for name in sorted(files):
        _check(folder/name, meta["files"][name])
    return frame


class Dataset:
    """Open a batch. Check source hashes immediately and frame files on demand."""
    def __init__(self, folder):
        self.path = Path(folder).absolute()
        self.manifest = m = json.loads((self.path/"manifest.json").read_bytes())
        _require(m.get("format") in (FORMAT, "cpu3d-dataset-v2"), "Unsupported dataset format")
        self.options = _settings(**m["options"])
        _require(self.options == m["options"], "Inconsistent render options")
        self._records = _inputs(self.path/"source", m["source"])
        _require(_format(self._records, self.options) == (m["format"], m.get("conventions")),
                 "Unsupported dataset format or conventions")
        self.objects = _table(self._records)
        _require(_json(self.objects) == _json(m["objects"]), "Object table mismatch")
        _require(isinstance(m["frames"], list) and
                 len(m["frames"]) == self.options["views"]*len(self.options["times"]),
                 "Frame count mismatch")

    def __len__(self):
        return len(self.manifest["frames"])

    def __getitem__(self, index):
        if type(index) is not int or not 0 <= index < len(self):
            raise IndexError(index)
        folder = self.path/f"frames/{index:06d}"
        _check(folder/"frame.json", self.manifest["frames"][index])
        meta = json.loads((folder/"frame.json").read_bytes())
        time_slot, view_index = divmod(index, self.options["views"])
        time = self.options["times"][time_slot]
        _, _, angle, camera = _shot(self._records, self.options, time, view_index)
        expected = dict(time=time, view_index=view_index, orbit_degrees=angle,
                        **_calibration(camera, self.options["width"], self.options["height"]))
        _require(all(meta[k] == value for k, value in expected.items()), "Camera or time mismatch")
        return _load_frame(folder, meta, self.options, self.objects)

    def verify(self, *, redraw=False):
        """Read every file, and optionally compare against an independent render."""
        player = _player(self._records, self.path/"source", self.options) if redraw else None
        total = hits = 0
        for i, frame in enumerate(self):
            total += frame.ids.size
            hits += frame.metadata["object_pixels"]
            if player is not None:
                rgb, vis, inv = _draw(player, frame.metadata["time"], frame.metadata["camera"])
                for name, actual, expected in (("RGB", frame.rgb, rgb), ("faces", frame.faces, vis.faces),
                                               ("inverse depth", frame.inverse_depth, inv),
                                               ("object IDs", frame.ids, _codes(vis))):
                    _require(np.array_equal(actual, expected), f"Frame {i} redraw mismatch in {name}")
        return dict(frames=len(self), pixels=total, object_pixels=hits, redraw=redraw)

    def replay(self, output):
        """Regenerate views from the seed and frozen scene in a new directory."""
        return export_dataset(self._records.document, output, texture_root=self.path/"source", **self.options)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    export = sub.add_parser("export", help="Render to a new folder")
    export.add_argument("scene", type=Path)
    export.add_argument("output", type=Path)
    export.add_argument("--width", type=int, default=640)
    export.add_argument("--height", type=int, default=480)
    export.add_argument("--times", type=float, nargs="+", default=[0.], help="Absolute seconds")
    export.add_argument("--views", type=int, default=1, help="Views per time, including the authored camera")
    export.add_argument("--seed", type=int, default=0, help="Sets the angle offset of the additional views")
    export.add_argument("--camera", type=Path, help="Override the scene camera with a JSON camera file")
    export.add_argument("--renderer", choices=("shaded", "preview", "unlit"), default="shaded")
    export.add_argument("--backend", choices=("auto", "native", "numpy", "hybrid"), default="auto")
    export.add_argument("--no-shadows", action="store_false", dest="shadows")
    export.add_argument("--atmosphere", choices=c.medium.MODES, default="off")
    export.add_argument("--depth-png", action="store_true", help="Add signed Kai PNGs for orthographic shots")
    export.add_argument("--instance-masks", action="store_true", help="Write one PNG per winning object")
    verify = sub.add_parser("verify", help="Validate all files, calibration and pixel ownership")
    verify.add_argument("directory", type=Path)
    verify.add_argument("--redraw", action="store_true", help="Also compare with a fresh render")
    replay = sub.add_parser("replay", help="Regenerate from the source and seed in an exported batch")
    replay.add_argument("directory", type=Path)
    replay.add_argument("output", type=Path)
    args = vars(p.parse_args())
    command = args.pop("command")
    try:
        if command == "export":
            path = args.pop("scene").resolve()
            if args["camera"] is not None:
                args["camera"] = json.loads(args["camera"].read_bytes())
            batch = export_dataset(json.loads(path.read_bytes()), texture_root=path.parent, **args)
        elif command == "verify":
            print(json.dumps(Dataset(args["directory"]).verify(redraw=args["redraw"])))
            return
        else:
            batch = Dataset(args["directory"]).replay(args["output"])
        print(json.dumps(dict(frames=len(batch), directory=str(batch.path))))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
