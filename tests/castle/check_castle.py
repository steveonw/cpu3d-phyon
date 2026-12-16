"""Step 05C. Verify Castle geometry, lighting, shadows and fog against the original JavaScript."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest.mock import patch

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
            faces = len(cpu3d.prepare(doc).faces)  # The gallery excludes the optional ground grid.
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
        masks[key] = dict(pixels=int(mask.sum()), bbox=list(vis.report()[key]["bbox"]),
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


def triangle_probe(doc, ref):
    """Open surface, both windings. Hold material and camera fixed for each pair."""
    xyz = np.array([[-1., -.5, -1], [1., -.5, -1], [0., 1., -1]])
    camera = dict(target=[0, 0, -1], distance=3, pitch=0, yaw=0)
    rgb, shadow_counts = {}, []
    for rev in (0, 1):
        tri = np.array([[0, 2, 1] if rev else [0, 1, 2]])
        # Same light projection as the probe in reference.mjs. Flip Y to
        # compare map coordinates. No pixel center lies on a boundary edge.
        expected = np.fromfile(ref/f"shadow-{rev}", "<f4").reshape(64, 64)[::-1]
        xy = xyz[:, :2] * [16, -16] + 32
        for backend in ("numpy", "native"):
            _, depth, owner = cpu3d.rasterize(xy, xyz[:, 2], tri, 64, 64, backend, shadow=True)
            np.testing.assert_array_equal(depth.reshape(64, 64).astype("f4"), expected)
            np.testing.assert_array_equal(owner == 0, np.isfinite(expected.ravel()))
        shadow_counts.append(int(np.isfinite(expected).sum()))
        for flat in (0, 1):
            obj = dict(id="triangle", shape=dict(type="plane"),
                       material=dict(color="#ffcc33", flat=bool(flat), doubleSided=True))
            scene = dict(doc, objects=[obj], camera=camera)
            with patch.object(cpu3d, "_geometry", return_value=(xyz, tri)):
                p = Preview(scene, 96, 96)
            for yaw in (0, 180):
                name = f"triangle-{rev}-{flat}-{yaw}"
                reference = np.fromfile(ref/(name+".rgba"), "u1").reshape(96, 96, 4)
                z = np.fromfile(ref/(name+".depth"), "<f4").reshape(96, 96)
                image, win = p.frame_with_ids(dict(camera, yaw=yaw))
                np.testing.assert_array_equal(image, reference[:, :, :3], err_msg=name)
                np.testing.assert_array_equal(p.depth, z, err_msg=name)
                np.testing.assert_array_equal(win.faces == 0, z > 0)
                if not np.any(z > 0):
                    raise AssertionError(f"Triangle missing in {name}")
                rgb[name] = image[48, 48].tolist()
    if min(shadow_counts) == 0 or rgb['triangle-0-0-0'] == rgb['triangle-0-0-180']:
        raise AssertionError("Ineffective triangle control")
    return dict(cameras=len(rgb), rgb_errors=0, depth_errors=0, center_rgb=rgb,
                shadow_texels=shadow_counts, shadow_float32_errors=0)


def shadow_redraw(mesh, out):
    """At the same projection, compare every shadow texel with a full draw."""
    rec = mesh.records
    doc = rec.document
    light = cpu3d.unit(np.asarray(doc["environment"]["light"]["direction"]))
    v, f = mesh[:2]
    flags = np.array([o.object_id in FLAGS for o in rec.instances])[rec.face_instance]

    def full(faces):
        return cpu3d.shadow_pass((v, faces), light, 1024, "native")[3]

    a = cpu3d.shadow_pass(mesh, light, 1024, "native")
    z = a[3]
    np.testing.assert_array_equal(z, full(f[:, [0, 2, 1]]))
    base, moving = full(f[~flags]), full(f[flags])
    np.testing.assert_array_equal(z, np.maximum(base, moving))
    changed = int((z != base).sum())
    if not changed:
        raise AssertionError("Flags did not cast any measurable shadow")
    rgb = cpu3d.StaticView(rec, *SIZE, backend="native").frame()
    np.testing.assert_array_equal(np.asarray(rgb),
                                  np.asarray(cpu3d.render(mesh, doc["camera"], doc["environment"],
                                                          *SIZE, backend="numpy")))
    if out:
        rgb.save(out/"castle-shaded.png")
    return dict(size=1024, shaded_rgb_sha256=digest(np.asarray(rgb)),
                native_numpy_rgb_errors=0, reversed_depth_errors=0,
                split_depth_errors=0, texels_changed_without_flags=changed)


def compare(doc, ref, out):
    mesh = cpu3d.build(doc)
    rec = mesh.records
    topology = verify_mesh(rec, ref/"meshes.json")
    p = Preview(rec, *SIZE)
    control_doc = rec.edit_copy()
    for o in control_doc["objects"]:
        if o["id"] in FLAGS:
            o["material"]["doubleSided"] = False
    control = Preview(control_doc, *SIZE)
    slots = np.r_[rec.face_instance, -1]
    saved = None
    control_diffs, depth_diffs = [], []
    views = cameras(doc)
    visible = np.zeros(len(rec.faces), "i8")
    rgb_hash = sha256()
    history = json.loads((HERE/"results.json").read_text())
    for view in views:
        name = view["name"]
        cam = dict(doc["camera"], distance=view["distance"], yaw=view["yaw"])
        image, vis = p.frame_with_ids(cam)
        z = np.fromfile(ref/(name+".depth"), "<f4").reshape(p.depth.shape)
        faces = np.fromfile(ref/(name+".faces"), "<i4").reshape(p.depth.shape)
        front = np.fromfile(ref/(name+".culled"), "<i4").reshape(p.depth.shape)
        clear = np.fromfile(ref/(name+".clear"), "u1").reshape(*p.depth.shape, 4)[:, :, :3]
        np.testing.assert_array_equal(slots[vis.faces], slots[faces], err_msg=name)
        np.testing.assert_array_equal(vis.faces, faces, err_msg=name)
        np.testing.assert_array_equal(image, clear, err_msg=name+" without fog")
        rgb_hash.update(image)
        visible += np.bincount(faces[faces >= 0], minlength=len(visible))
        _, single = control.frame_with_ids(cam)
        np.testing.assert_array_equal(single.faces, front, err_msg=name+" one-sided control")
        result = cpu3d.camera_pass(mesh, cam, *SIZE, "native")
        np.testing.assert_array_equal(result[4], faces.ravel(), err_msg=name)
        np.testing.assert_array_equal(result[3], p.depth.ravel(), err_msg=name)
        if name == "saved":
            np.testing.assert_array_equal(p.depth, z)
            saved = saved_view(mesh, image, vis, z, ref, out)
        if np.any(faces != front):
            result = cpu3d.camera_pass(mesh, cam, *SIZE, "numpy")
            np.testing.assert_array_equal(result[4], faces.ravel(), err_msg=name)
            np.testing.assert_array_equal(result[3], p.depth.ravel(), err_msg=name)
        for y, x in zip(*np.nonzero(faces != front)):
            key, local = rec.source(faces[y, x])
            control_key, control_face = rec.source(front[y, x])
            if key not in FLAGS or control_key != key:
                raise AssertionError(f"Unexpected control mismatch in {name}")
            control_diffs.append(dict(view=name, x=int(x), y=int(y), id=key,
                                      js_face=local, python_face=control_face))
        for y, x in zip(*np.nonzero(z != p.depth)):
            steps = int(p.depth.view("i4")[y, x])-int(z.view("<i4")[y, x])
            key, local = rec.source(faces[y, x])
            depth_diffs.append(dict(view=name, x=int(x), y=int(y), id=key, local_face=local,
                                    float32_steps=steps))
    if (control_diffs != history["sweep"]["two_sided_face_differences"]
            or depth_diffs != history["sweep"]["depth_differences"]):
        raise AssertionError("Step 05A control or depth exceptions changed")
    if topology != history["geometry"] or saved != history["saved"]:
        raise AssertionError("Step 05A geometry, masks, removals or saved camera changed")
    flat, flags = {}, {}
    materials = rec.materials
    for obj in rec.instances:
        counts = visible[slice(*obj.face_range)]
        mat = materials[obj.material_id]
        if mat.get("flat"):
            flat[obj.object_id] = int(counts.sum())
        if mat.get("doubleSided"):
            flags[obj.object_id] = counts.tolist()
    if (len(flat) != 36 or min(flat.values()) <= 0 or set(flags) != set(FLAGS)
            or any(len(row) != 8 or min(row) <= 0 for row in flags.values())):
        raise AssertionError("Missing flat object or flag face in sweep")
    return dict(upstream=PIN, size=SIZE, geometry=topology, saved=saved,
                sweep=dict(views=len(views), pixels=len(views)*int(np.prod(SIZE)),
                           object_errors=0, single_sided_face_errors=0, two_sided_face_errors=0,
                           no_fog_rgb_errors=0, no_fog_rgb_sha256=rgb_hash.hexdigest(),
                           flat_pixels=flat, flag_pixels_by_local_face=flags,
                           single_sided_vs_original=len(control_diffs), depth_differences=depth_diffs),
                triangle=triangle_probe(doc, ref), shadows=shadow_redraw(mesh, out))


def fog_cases():
    """Geometry shared with the JS probe, including a near-plane crossing."""
    panel = [[-1, -.5, 0], [1, -.5, 0], [0, 1, 0]]
    crossing = [[-1, -.5, 0], [1, -.5, 0], [0, .75, 3.125]]
    rows = []
    for distance in (2, 3, 4, 5, 6):
        rows.append(dict(name=f"flat-{distance}", positions=panel, distance=distance,
                         flat=True, near=3, far=5))
    for flat in (False, True):
        rows.append(dict(name="cut-flat" if flat else "cut-smooth", positions=crossing,
                         distance=3, flat=flat, near=1, far=3.25))
    rows.append(dict(name="off-axis", positions=panel, distance=3, flat=False, near=3, far=3.5))
    for distance in (3, 4):
        rows.append(dict(name=f"step-{distance}", positions=panel, distance=distance,
                         flat=True, near=3, far=3))
    rows.append(dict(name="reversed", positions=panel, distance=3, flat=True, near=5, far=3))
    return rows


def probe_frame(doc, case):
    """Inject an open triangle into the scene loader for this test only."""
    camera = dict(yaw=0, pitch=0, distance=case["distance"], target=[0, 0, 0])
    env = dict(doc["environment"], fog=dict(near=case["near"], far=case["far"]))
    material = dict(color="#ffcc33", flat=case["flat"], doubleSided=True)
    obj = dict(id="probe", shape=dict(type="plane"), material=material)
    geo = np.array(case["positions"], float), np.array([[0, 1, 2]])
    with patch.object(cpu3d, "_geometry", return_value=geo):
        view = Preview(dict(camera=camera, objects=[obj], environment=env), 96, 96)
    image, visible = view.frame_with_ids()
    if not (visible.faces == 0).any():
        raise AssertionError("Missing probe triangle")
    return image, view.depth


def verify_fog_probes(doc, ref):
    results = {}
    for case in fog_cases():
        name = case["name"]
        image, depth = probe_frame(doc, case)
        rgba = np.fromfile(ref/("fog-"+name+".rgba"), "u1").reshape(96, 96, 4)
        z = np.fromfile(ref/("fog-"+name+".depth"), "<f4").reshape(96, 96)
        np.testing.assert_array_equal(image, rgba[:, :, :3], err_msg=name)
        np.testing.assert_array_equal(depth, z, err_msg=name)
        results[name] = dict(rgb_sha256=digest(image), depth_sha256=digest(z),
                             center_rgb=image[48, 48].tolist(), pixels=int((z > 0).sum()))
    return results


def shaded_fog(doc, clear, out):
    """Compare the independent Python per-pixel shader across backends."""
    view = cpu3d.StaticView(doc, *SIZE, backend="native")
    image, visible = view.frame_with_ids()
    rgb = np.asarray(image)
    for backend in ("numpy", "hybrid"):
        other, ids = cpu3d.StaticView(doc, *SIZE, backend=backend).frame_with_ids()
        np.testing.assert_array_equal(rgb, np.asarray(other), err_msg=backend)
        np.testing.assert_array_equal(visible.faces, ids.faces, err_msg=backend)
    before, ids = cpu3d.StaticView(clear, *SIZE, backend="native").frame_with_ids()
    np.testing.assert_array_equal(visible.faces, ids.faces)
    changed = np.any(rgb != np.asarray(before), axis=2)
    if not changed.any() or changed[visible.faces < 0].any():
        raise AssertionError("Shaded fog must affect geometry and leave the sky unchanged")
    if out:
        image.save(out/"castle-shaded-fog.png")
    return dict(rgb_sha256=digest(rgb), changed_pixels=int(changed.sum()),
                backend_rgb_errors=0, source_face_changes=0)


def compare_fog(doc, ref, out):
    """Run the original 05B checks on a clear copy and the new fog checks on the original."""
    clear = dict(doc, environment=dict(doc["environment"], fog=None))
    previous = compare(clear, ref, out)
    old = json.loads((HERE/"lighting.json").read_text())
    if json.loads(json.dumps(previous)) != old:
        raise AssertionError("Step 05B fog-off result changed")
    p, off = Preview(doc, *SIZE), Preview(clear, *SIZE)
    rgb_hash, depth_hash, face_hash = sha256(), sha256(), sha256()
    changed, saved = [], None
    for view in cameras(doc):
        name = view["name"]
        cam = dict(doc["camera"], distance=view["distance"], yaw=view["yaw"])
        rgb, ids = p.frame_with_ids(cam)
        plain, plain_ids = off.frame_with_ids(cam)
        original = np.fromfile(ref/(name+".rgba"), "u1").reshape(*p.depth.shape, 4)[:, :, :3]
        np.testing.assert_array_equal(rgb, original, err_msg=name+" fog on")
        np.testing.assert_array_equal(p.depth, off.depth, err_msg=name+" fog depth")
        np.testing.assert_array_equal(ids.faces, plain_ids.faces, err_msg=name+" fog faces")
        delta = np.any(rgb != plain, axis=2)
        if delta[ids.faces < 0].any():
            raise AssertionError(f"Sky changed at {name}")
        changed.append(int(delta.sum()))
        rgb_hash.update(rgb)
        depth_hash.update(p.depth.astype("<f4", copy=False))
        face_hash.update(ids.faces.astype("<i4", copy=False))
        if name == "saved":
            if out:
                Image.fromarray(rgb).save(out/"castle-fog.png")
            hidden = {key: removal(p.records, rgb, ids.object_ids(), [key])["changed"]
                      for key in (*FLAGS, GATE)}
            hidden["all_flags"] = removal(p.records, rgb, ids.object_ids(), FLAGS)["changed"]
            saved = dict(rgb_sha256=digest(rgb), changed_pixels=changed[-1], hidden=hidden)
    if saved["changed_pixels"] != old["saved"]["rgb_diagnostic"]["different_pixels"]:
        raise AssertionError("Saved fog diagnostic changed")
    sweep = old["sweep"]
    result = dict(upstream=PIN, size=SIZE, fog=doc["environment"]["fog"],
                  color=doc["environment"]["background"]["bottom"], saved=saved,
                  sweep=dict(views=len(changed), pixels_per_mode=sweep["pixels"],
                             rgb_errors_on=0, rgb_errors_off=0, source_face_errors=0,
                             fog_depth_changes=0, fog_face_changes=0, fog_sky_changes=0,
                             changed_pixels=sum(changed), changed_by_view=changed,
                             rgb_sha256=rgb_hash.hexdigest(), no_fog_rgb_sha256=sweep["no_fog_rgb_sha256"],
                             depth_sha256=depth_hash.hexdigest(), faces_sha256=face_hash.hexdigest(),
                             upstream_depth_differences=sweep["depth_differences"]),
                  probes=verify_fog_probes(doc, ref), shaded=shaded_fog(doc, clear, out))
    return previous, result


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
                       input=json.dumps(dict(views=cameras(doc), probes=fog_cases())),
                       text=True, check=True)
        result, fog = compare_fog(doc, Path(tmp), args.output)
    for name, data in (("lighting.json", result), ("fog.json", fog),
                       ("gallery.json", gallery(args.upstream))):
        text = json.dumps(data, indent=2)+"\n"
        if args.output:
            (args.output/name).write_text(text)
        elif text != (HERE/name).read_text():
            raise AssertionError(f"{name} changed. Use --output to inspect the differences")
    print("Castle geometry, saved view, masks and 108 views checked.")
    print("Sweep differences versus upstream:",
          result["sweep"]["two_sided_face_errors"], "faces,",
          fog["sweep"]["rgb_errors_on"], "RGB with fog,",
          result["sweep"]["no_fog_rgb_errors"], "RGB without fog,",
          len(result["sweep"]["depth_differences"]), "depth values.")


if __name__ == "__main__":
    main()
