"""Compare projected colors before lighting and test the actual shaded paths independently."""
import argparse
from base64 import b64encode
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import ROOT, PIN, pinned, cpu3d as c, Preview
from textures import TexturePlan, modulate, load_png

DECODER = "347f6d3e8d573b0cfbba6e934ee92166fddfb049890b09a799f3bc89160f53e0"
W, H = 480, 270
SHOTS = {
    "phone": dict(opening={}, front=dict(yaw=16, pitch=-10, distance=1.8, target=[-.49, .92, .39]),
                  edge=dict(yaw=-23, pitch=35, distance=.53, target=[-.52, 1.57, .28])),
    "neon": dict(avenue={}, west=dict(yaw=-21, distance=42), high=dict(yaw=0, pitch=17, distance=42)),
    "triangle": dict(near={}),
    "painted": dict(pilot={}, side=dict(yaw=94), seam=dict(yaw=179), overhead=dict(pitch=78),
                    boots=dict(target=[0, .39, 0], distance=1.76, pitch=28, yaw=-14)),
}


def digest(values):
    return sha256(np.ascontiguousarray(values).tobytes()).hexdigest()


def data():
    docs = {key: json.loads((ROOT/("examples" if key == "painted" else "")/(key+".json")).read_bytes())
            for key in SHOTS if key != "triangle"}
    shape = dict(type="mesh", positions=[-.8, -.4, 0, .8, -.4, 0, .2, .5, .72], indices=[0, 1, 2])
    mat = dict(color="#ffffff", texture="textures/dial.png", repeat=[2, 3])
    docs["triangle"] = dict(format="cpu3d-scene", version=1,
        camera=dict(yaw=0, pitch=0, target=[0, 0, 0], distance=1, near=.55, far=5),
        environment=dict(ground=False, fog=None), objects=[dict(id="cut", shape=shape, material=mat)])
    return docs


def albedo(mesh, plan, camera, backend):
    local, maps = plan.bind(mesh, c.rotation)
    result = c.camera_pass(mesh, camera, W, H, backend, local=local)
    if len(mesh[1]) == 1:
        assert list(result.sources) == [0, 0]
    _, inv, grid, depth, owners = result
    m = result.draw_mesh
    face = result.pieces
    textured = (face >= 0) & np.isin(m[3][face], list(maps))
    p = np.flatnonzero(textured)
    assert len(p) > 0
    idx = m[1][face[p]]
    weights = c.barycentric(grid[idx], p % W, p // W)*inv[idx]
    weights /= weights.sum(axis=1, keepdims=True)
    normals = c.unit(np.einsum("ij,ijk->ik", weights, m[2][idx]))
    if m.flat_normals is not None:
        flat = (m.modes[face[p]] & c.FLAT) != 0
        normals[flat] = m.flat_normals[face[p[flat]]]
    rows = m[3][face[p]]
    color = m[4][rows, :3]**2.2
    modulate((result.local, maps), rows, idx, weights, normals, color)
    # Suppress only roundoff from the inverse gamma operation before truncation.
    return np.clip(color**(1/2.2)*255 + 1e-10, 0, 255).astype("u1"), p, depth, owners


def check(name, doc, folder):
    root = ROOT/"examples" if name in ("painted", "triangle") else ROOT
    mesh = c.build(doc)
    plan = TexturePlan(mesh.records, root)
    fast = Preview(doc, W, H, texture_root=root)
    plain = deepcopy(doc)
    for obj in plain["objects"]:
        obj.get("material", {}).pop("texture", None)
    bare = c.StaticView(plain, W, H, shadows=False, backend="native")
    native = c.StaticView(doc, W, H, shadows=False, backend="native", texture_root=root)
    numpy = c.StaticView(doc, W, H, shadows=False, backend="numpy", texture_root=root)
    for key, pose in SHOTS[name].items():
        camera = dict(doc["camera"], **pose)
        actual, p, depth, owner = albedo(mesh, plan, camera, "native")
        expected = np.fromfile(folder/(key+".rgba"), "u1").reshape(-1, 4)[p, :3]
        ref_depth = np.fromfile(folder/(key+".depth"), "<f4")
        d = np.abs(actual.astype(int)-expected)
        image, visible = native.frame_with_ids(camera)
        other, alt = numpy.frame_with_ids(camera)
        unpainted, old = bare.frame_with_ids(camera)
        fast_rgb, fast_vis = fast.frame_with_ids(camera)
        for ids in (visible.faces, alt.faces, old.faces, fast_vis.faces):
            np.testing.assert_array_equal(ids.ravel(), owner)
        np.testing.assert_array_equal(fast.depth.ravel(), depth)
        control = c.camera_pass(bare._mesh, camera, W, H, "native")
        np.testing.assert_array_equal(control[3], depth)
        changed = (np.asarray(image) != np.asarray(unpainted)).any(2).ravel()
        assert changed.any()
        changed[p] = False
        assert not changed.any()
        delta = np.abs(np.asarray(image, dtype=int)-np.asarray(other))
        entry = dict(scene=name, view=key, camera=camera, samples=len(p),
                     js_changed=int(d.any(1).sum()), js_max=int(d.max()),
                     js_depth_changed=int((ref_depth != depth).sum()),
                     native_numpy_changed=int(delta.any(2).sum()), native_numpy_max=int(delta.max()),
                     fast_rgb=digest(fast_rgb), faces=digest(owner), depth=digest(depth),
                     shaded_rgb=digest(image), reference_rgb=digest(expected))
        print(key, len(p), *list(entry.values())[4:9], flush=True)
        if d.max() > 1 or entry["js_depth_changed"] or delta.max() != 0:
            raise AssertionError(entry)
        yield entry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if c.native.threads() != args.workers or not hasattr(c.native._LIB, "shade_textures_v1"):
        raise SystemExit("Rebuild the native library and set OMP_NUM_THREADS to --workers")
    pinned(args.upstream)
    assert sha256((args.upstream/"server/png.js").read_bytes()).hexdigest() == DECODER
    inputs = data()
    images = {}
    for name, doc in inputs.items():
        root = ROOT/"examples" if name in ("painted", "triangle") else ROOT
        for item in doc["objects"]:
            src = item["material"].get("texture")
            if src and src not in images:
                load_png(root, src)
                raw = (root/src).read_bytes()
                if name in ("phone", "neon"):
                    assert raw == (args.upstream/src).read_bytes()
                images[src] = b64encode(raw).decode("ascii")
    request = dict(inputs=inputs, captures=SHOTS, width=W, height=H, images=images)
    with TemporaryDirectory() as tmp:
        subprocess.run(["node", HERE/"reference.mjs", args.upstream, tmp], check=True,
                       input=json.dumps(request).encode())
        rows = [row for name, doc in inputs.items() for row in check(name, doc, Path(tmp))]
    report = dict(upstream=PIN, size=[W, H], png_count=len(images), views=rows)
    args.output.write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
