"""Step 05A. Verify Python Castle geometry against the original JavaScript."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
import cpu3d
from preview import Preview

PIN = "122de8a48c802065fd8a606f075f2939429d155e"
SIZE = 960, 540
FLAGS = ("obj_61", "obj_66", "obj_71", "obj_76")
GATE = "obj_82"


def pinned(root):
    for folder, pattern, expected in (
        ("src", "*.js", "8b0c462519681a3fdacc6d83bb1758e721a23eb8a21ef799ecf121dce2171f45"),
        ("examples", "*.json", "ed3ca9a96841ae65162558f8d231b1f8a6e9e491a5147d3742b7c39dc5cb6742")
    ):
        h = sha256()
        for p in sorted((root/folder).glob(pattern)):
            h.update(p.name.encode()+b"\0"+sha256(p.read_bytes()).digest())
        if h.hexdigest() != expected:
            raise ValueError(f"Use the unmodified {folder} directory from alparn/cpu3d {PIN}")
    raw = (root/"examples/castle.json").read_bytes()
    if raw != (ROOT/"castle.json").read_bytes():
        raise ValueError("The bundled Castle scene differs from upstream")
    return json.loads(raw)


def gallery(root):
    rows = {}
    for item in json.loads((root/"examples/index.json").read_text()):
        key = item["id"]
        doc = json.loads((root/"examples"/(key+".json")).read_text())
        count = 0
        for obj in doc["objects"]:
            try:
                cpu3d.geometry(obj["shape"])
            except ValueError:
                continue
            count += 1
        try:
            faces = len(cpu3d.build(doc)[1])
        except ValueError:
            faces = None
        if faces is not None and faces != item["triangles"]:
            raise AssertionError(f"Unexpected face count for {key}")
        rows[key] = dict(recipes=count, total=len(doc["objects"]), built_faces=faces)
    return dict(complete=sum(r["built_faces"] is not None for r in rows.values()),
                recipes=sum(r["recipes"] for r in rows.values()),
                total=sum(r["total"] for r in rows.values()), scenes=rows)


def verify_mesh(records, path):
    """Compare in order, with no sorting or cyclic triangle rotation."""
    upstream = json.loads(path.read_text())
    nv = nf = 0
    index_hash = sha256()
    for slot, (obj, ref) in enumerate(zip(records.instances, upstream, strict=True)):
        if ref["id"] != obj.object_id:
            raise AssertionError(f"Object order at {slot}")
        v = np.array(ref["positions"]).reshape(-1, 3)
        f = np.array(ref["indices"]).reshape(-1, 3)
        matrix = np.array(ref["matrix"]).reshape(4, 4).T
        local, indices = records.geometries[obj.geometry_id]
        np.testing.assert_array_equal(local, v, err_msg=ref["id"])
        np.testing.assert_array_equal(indices, f, err_msg=ref["id"])
        world = v @ matrix[:3, :3].T + matrix[:3, 3]
        np.testing.assert_allclose(records.vertices[nv:nv+len(v)], world, rtol=0, atol=1e-12,
                                   err_msg=ref["id"])
        np.testing.assert_array_equal(records.faces[nf:nf+len(f)], f+nv)
        index_hash.update((f+nv).astype("<i4").tobytes())
        for j in range(len(f)):
            if records.source(nf+j) != (ref["id"], j):
                raise AssertionError(f"Lost local face {j} on {ref['id']}")
        nv += len(v)
        nf += len(f)
    if (nv, nf) != (len(records.vertices), len(records.faces)):
        raise AssertionError("Trailing geometry")
    return dict(objects=len(upstream), recipes=len(records.geometries), vertices=nv, faces=nf,
                indices_sha256=index_hash.hexdigest(),
                local_position_errors=0, ordered_index_errors=0, source_errors=0,
                world_coordinate_atol=1e-12)


def digest(array):
    return sha256(array.tobytes()).hexdigest()


def removal(records, image, owners, hidden):
    doc = records.edit_copy()
    for obj in doc["objects"]:
        if obj["id"] in hidden:
            obj["visible"] = False
    edited = cpu3d.prepare(doc, previous=records)
    rgb, after = Preview(edited, *SIZE).frame_with_ids()
    mask = np.isin(owners, list(hidden))
    np.testing.assert_array_equal(owners != after.object_ids(), mask)
    delta = np.abs(image.astype(np.int16)-rgb)
    changed = np.any(delta, axis=2)
    np.testing.assert_array_equal(changed, mask)
    y, x = np.nonzero(changed)
    blocks = sorted(set(zip(x//16, y//16)))
    peak = max(delta[16*y:16*y+16, 16*x:16*x+16].mean() for x, y in blocks)
    return dict(changed=int(changed.sum()), max_channel=int(delta.max()),
                mean_per_channel=delta.mean(axis=(0, 1)).round(8).tolist(),
                peak_block_mean=round(float(peak), 8), blocks_xy=np.asarray(blocks).tolist())


def saved_view(mesh, image, vis, depth, ref, out):
    rec = mesh.records
    for backend in ("numpy", "native"):
        result = cpu3d.camera_pass(mesh, rec.document["camera"], *SIZE, backend)
        np.testing.assert_array_equal(depth.ravel(), result[3], err_msg=backend)
        np.testing.assert_array_equal(vis.faces.ravel(), result[4], err_msg=backend)
    rgb = np.fromfile(ref/"saved.rgba", "u1").reshape(*depth.shape, 4)[:, :, :3]
    delta = np.abs(image.astype(np.int16)-rgb)
    owners = vis.object_ids()
    masks, controls = {}, {}
    if out:
        (out/"masks").mkdir()
        Image.fromarray(image).save(out/"castle-preview.png")
    for key in (*FLAGS, GATE):
        mask = owners == key
        if not mask.any():
            raise AssertionError(f"No visible pixels for {key}")
        masks[key] = dict(pixels=int(mask.sum()), bbox=vis.report()[key]["bbox"],
                          mask_sha256=digest(mask.astype("u1")))
        if out:
            Image.fromarray(mask.astype("u1")*255).save(out/"masks"/(key+".png"))
        controls[key] = removal(rec, image, owners, [key])
    controls["all_flags"] = removal(rec, image, owners, FLAGS)
    return dict(depth_sha256=digest(depth.astype("<f4")),
                faces_sha256=digest(vis.faces.astype("<i4")), visible_objects=sum(v["pixels"] > 0 for v in vis.report().values()),
                depth_errors=0, face_errors=0, masks=masks, hidden=controls,
                rgb_diagnostic=dict(different_pixels=int(np.any(delta, axis=2).sum()),
                                    max_channel=int(delta.max()),
                                    mean_per_channel=delta.mean(axis=(0, 1)).round(8).tolist()))


def compare(doc, ref, out):
    mesh = cpu3d.build(doc)
    rec = mesh.records
    topology = verify_mesh(rec, ref/"meshes.json")
    p = Preview(rec, *SIZE)
    slots = np.r_[rec.face_instance, -1]
    saved = None
    face_diffs, depth_diffs = [], []
    views = cameras(doc)
    for view in views:
        name = view["name"]
        cam = dict(doc["camera"], distance=view["distance"], yaw=view["yaw"])
        image, vis = p.frame_with_ids(cam)
        z = np.fromfile(ref/(name+".depth"), "<f4").reshape(p.depth.shape)
        faces = np.fromfile(ref/(name+".faces"), "<i4").reshape(p.depth.shape)
        front = np.fromfile(ref/(name+".culled"), "<i4").reshape(p.depth.shape)
        np.testing.assert_array_equal(slots[vis.faces], slots[faces], err_msg=name)
        np.testing.assert_array_equal(vis.faces, front, err_msg=name+" single-sided control")
        if name == "saved":
            np.testing.assert_array_equal(vis.faces, faces)
            np.testing.assert_array_equal(p.depth, z)
            saved = saved_view(mesh, image, vis, z, ref, out)
        for y, x in zip(*np.nonzero(faces != vis.faces)):
            key, local = rec.source(faces[y, x])
            if key not in FLAGS:
                raise AssertionError(f"Unexpected source mismatch in {name}")
            face_diffs.append(dict(view=name, x=int(x), y=int(y), id=key,
                                   js_face=local, python_face=rec.source(vis.faces[y, x])[1]))
        for y, x in zip(*np.nonzero(z != p.depth)):
            steps = int(p.depth.view("i4")[y, x])-int(z.view("<i4")[y, x])
            if abs(steps) > 1:
                raise AssertionError(f"Depth drift in {name} at {x},{y}")
            key, local = rec.source(faces[y, x])
            depth_diffs.append(dict(view=name, x=int(x), y=int(y), id=key, local_face=local,
                                    float32_steps=steps))
    return dict(upstream=PIN, size=SIZE, geometry=topology, saved=saved,
                sweep=dict(views=len(views), pixels=len(views)*int(np.prod(SIZE)),
                           object_errors=0, single_sided_face_errors=0,
                           two_sided_face_differences=face_diffs, depth_differences=depth_diffs))


def cameras(doc):
    c = doc["camera"]
    return [dict(name="saved" if d == c["distance"] and i == 0 else f"{d}_{i}",
                 yaw=c["yaw"]+10*i, distance=d) for d in (c["distance"], 20, 10) for i in range(36)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", type=int, choices=(1, 8), required=True)
    parser.add_argument("--output", type=Path, help="Write fresh evidence to a new directory")
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Build the native renderer and set OMP_NUM_THREADS to match --workers")
    doc = pinned(args.upstream)
    if args.output:
        args.output.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        subprocess.run(["node", HERE/"reference.mjs", args.upstream, tmp],
                       input=json.dumps(cameras(doc)), text=True, check=True)
        result = compare(doc, Path(tmp), args.output)
    for name, data in (("results.json", result), ("gallery.json", gallery(args.upstream))):
        text = json.dumps(data, indent=2)+"\n"
        if args.output:
            (args.output/name).write_text(text)
        elif text != (HERE/name).read_text():
            raise AssertionError(f"{name} changed. Use --output to inspect the differences")
    print("Castle geometry, saved view, masks and 108 views checked.")
    print("Sweep differences versus upstream:",
          len(result["sweep"]["two_sided_face_differences"]), "flag faces,",
          len(result["sweep"]["depth_differences"]), "depth values.")


if __name__ == "__main__":
    main()
