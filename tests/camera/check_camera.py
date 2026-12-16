"""Compare Python to the original Camera, including its fast raster and clipped face IDs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from render_kit import CAMERAS, HERE, KAI, MODELS, KitPreview, calibration, cpu3d, kit_camera, load
from check_castle import PIN, pinned


def controls():
    target = [0, .5, 0]
    front = dict(position=[.48, .63, 1.4], target=target, fov=43)
    straight = dict(position=[0, .5, 1], target=target, fov=60)
    return [dict(name=name, width=w, height=h, camera=cam) for name, w, h, cam in (
        ("wide", 640, 360, front), ("portrait", 360, 640, front),
        ("roll", 640, 360, dict(front, up=[1, 1, .2], fov=67)),
        ("vertical", 640, 360, dict(position=[0, 2, 0], target=target, up=[0, 0, -1], fov=30)),
        ("near-vertical", 640, 360, dict(position=[1e-7, 2, -2e-7], target=target, fov=30)),
        ("near-cut", 640, 360, dict(straight, near=.9821)),
        ("far-cut", 640, 360, dict(straight, far=.9613)),
        ("both-cut", 640, 360, dict(straight, near=.9821, far=1.0293)),
    )]


def reference(upstream, kit, folder, arrays):
    for arr, dtype, name in zip(arrays, ("<f4", "<u4", "<f4"), ("positions", "indices", "colors"), strict=True):
        arr.astype(dtype).tofile(folder/name)
    subprocess.run(["node", HERE/"reference.mjs", upstream.resolve(),
                    kit.resolve()/"data/round2/cameras.json"], cwd=folder, check=True,
                   text=True, input=json.dumps(controls()))
    return json.loads((folder/"reference.json").read_text())


def check_matrices(camera, w, h, js):
    view = cpu3d.camera_view(camera, h)
    eye, *axes = view[:12].reshape(4, 3)
    matrix = np.eye(4)
    matrix[:3, :3] = axes
    matrix[:3, 3] = -np.array(axes) @ eye
    f, n, z = view[12:]
    proj = np.array([[f/(8*w), 0, 0, 0], [0, f/(8*h), 0, 0],
                     [0, 0, (z+n)/(n-z), 2*z*n/(n-z)], [0, 0, -1, 0]])
    for actual, name in ((matrix, "view"), (proj, "projection")):
        np.testing.assert_allclose(actual.T.ravel(), js[name], rtol=1e-13, atol=1e-13)


def equal(name, a, b):
    if not np.array_equal(a, b):
        raise AssertionError((name, int(np.count_nonzero(a != b)), np.max(abs(a.astype(float)-b))))


def digest(a):
    return sha256(np.ascontiguousarray(a)).hexdigest()


def shaded(mesh, env, cam, w, h, faces):
    # Same colored surface on both Python paths. Lighting differs from JS fast.
    native, vis = cpu3d._draw(mesh, cam, env, w, h, "native", None, capture=True)
    numpy, other = cpu3d._draw(mesh, cam, env, w, h, "numpy", None, capture=True)
    equal("native picking", vis.faces, faces)
    equal("numpy picking", other.faces, faces)
    equal("shaded", np.asarray(native), np.asarray(numpy))
    return digest(native)


def check(views, model, arrays, folder, matrices):
    rows, size, player = {}, None, None
    mesh = None
    for item in views:
        name, cam, w, h = (item[k] for k in ("name", "camera", "width", "height"))
        matrix = matrices[name]
        check_matrices(cam, w, h, matrix)
        if size != (w, h):
            size = w, h
            player = KitPreview(arrays, w, h)
        rgb, vis = player.frame_with_ids(cam)
        raw = np.fromfile(folder/(name+".rgba"), "u1").reshape(h, w, 4)
        depth = np.fromfile(folder/(name+".depth"), "<f4").reshape(h, w)
        faces = np.fromfile(folder/(name+".faces"), "<i4").reshape(h, w)
        equal(name+" RGB", rgb, raw[:, :, :3])
        equal(name+" depth", player.depth, depth)
        equal(name+" faces", vis.faces, faces)
        pixels = int(np.count_nonzero(depth))
        if pixels < 100 or not np.array_equal(depth > 0, faces >= 0):
            raise AssertionError(name+" missing foreground")
        if name.endswith("-cut") and matrix["clipped"] <= 0:
            raise AssertionError(name+" missing clipping")
        row = dict(pixels=pixels, clipped=matrix["clipped"], rgb=digest(rgb),
                   depth=digest(player.depth), faces=digest(vis.faces))
        if name in ("R2-01", "R2-10", "R2-18", "portrait", "both-cut"):
            if mesh is None:
                base = cpu3d.build(player.records)
                mesh = cpu3d.Mesh(tuple(base), base.records, base.modes, base.flat_normals,
                                  arrays[2].astype(float)**2.2)
            env = player.records.document["environment"]
            row["shaded"] = shaded(mesh, env, cam, w, h, faces)
        rows[name] = row
    return dict(model=model, blob=MODELS[model][1], triangles=len(arrays[1]),
                pixels=sum(x["width"]*x["height"] for x in views), results=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("kit", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path, help="Save results to a new directory instead of comparing")
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Build with OpenMP and match OMP_NUM_THREADS to --workers")
    pinned(args.upstream)
    views = [dict(name=v["id"], width=640, height=640, camera=kit_camera(v))
             for v in calibration(args.kit)] + controls()
    if args.output:
        args.output.mkdir(parents=True)
    for model in MODELS:
        arrays = load(args.kit/"results/round2", model)
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            matrices = reference(args.upstream, args.kit, folder, arrays)
            report = check(views, model, arrays, folder, matrices)
        report.update(kit=KAI, upstream=PIN, calibration=CAMERAS)
        files = {model+".json": report}
        if model == "small":
            files["cameras.json"] = [dict(v, view=matrices[v["name"]]["view"],
                                          projection=matrices[v["name"]]["projection"]) for v in views]
        for name, data in files.items():
            if args.output:
                (args.output/name).write_text(json.dumps(data, indent=2)+"\n")
            elif data != json.loads((HERE/"results"/name).read_text()):
                raise AssertionError("Saved results changed for "+name)
        print(model, args.workers, len(report["results"]), "matched views", flush=True)


if __name__ == "__main__":
    main()
