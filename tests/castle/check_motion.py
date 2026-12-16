"""Compare 120 swing samples, loop boundaries and a backward seek to JavaScript."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from check_castle import FLAGS, GATE, HERE, PIN, SIZE, Preview, cpu3d, digest, pinned

TIMES = [i * 1.5 / 120 for i in range(120)] + [1.5, 3., .375]
CHECKPOINTS = (0, 30, 60, 90, 120, 121, 122)


def request(doc):
    camera = doc["camera"]
    return dict(probes=[], views=[dict(name=str(i), time=t, yaw=camera["yaw"],
                                       distance=camera["distance"]) for i, t in enumerate(TIMES)])


def positions(records, matrices):
    """Check every flag vertex against the actual reference transform."""
    angles = {}
    for slot in records.swing_slots:
        obj = records.instances[slot]
        matrix = np.array(matrices[obj.object_id]).reshape(4, 4).T
        local = records.geometries[obj.geometry_id][0]
        expected = local @ matrix[:3, :3].T + matrix[:3, 3]
        world = records.vertices[slice(*obj.vertex_range)]
        np.testing.assert_allclose(world, expected, rtol=0, atol=1e-12, err_msg=obj.object_id)
        degrees = np.degrees(np.arctan2(matrix[0, 2], matrix[0, 0]))
        angles[obj.object_id] = round(float(degrees), 8)
    if tuple(angles) != FLAGS:
        raise AssertionError("Missing flag")
    return angles


def hide_each(image, vis):
    records = vis.records
    before = vis.object_ids()
    counts = {}
    for key in FLAGS:
        edit = records.edit_copy()
        next(o for o in edit["objects"] if o["id"] == key)["visible"] = False
        updated = cpu3d.prepare(edit, previous=records)
        rgb, after = Preview(updated, *SIZE).frame_with_ids()
        mask = before == key
        if not mask.any():
            raise AssertionError(f"No visible pixels for {key} at {records.time}")
        np.testing.assert_array_equal(mask, before != after.object_ids())
        np.testing.assert_array_equal(mask, np.any(image != rgb, axis=2))
        counts[key] = int(mask.sum())
    counts[GATE] = int((before == GATE).sum())
    return counts


def full_redraw(doc, image, vis, depth):
    """Rebuild from the document, then draw each shaded backend from scratch."""
    records = vis.records
    fresh = cpu3d.prepare(doc, time=records.time)
    np.testing.assert_array_equal(records.vertices, fresh.vertices)
    check = Preview(fresh, *SIZE)
    rgb, ids = check.frame_with_ids()
    np.testing.assert_array_equal(image, rgb)
    np.testing.assert_array_equal(depth, check.depth)
    np.testing.assert_array_equal(vis.faces, ids.faces)
    view = cpu3d.StaticView(records, *SIZE, backend="native")
    shaded, owners = view.frame_with_ids()
    np.testing.assert_array_equal(owners.faces, vis.faces)
    ref = cpu3d.StaticView(fresh, *SIZE, backend="native")
    for actual, expected in zip(view._shadow, ref._shadow, strict=True):
        np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(np.asarray(shaded), np.asarray(ref.frame()))
    for backend in ("numpy", "hybrid"):
        test = cpu3d.StaticView(fresh, *SIZE, backend=backend)
        result, owners = test.frame_with_ids()
        np.testing.assert_array_equal(owners.faces, vis.faces)
        np.testing.assert_array_equal(np.asarray(shaded), np.asarray(result))
    return digest(np.asarray(shaded)), digest(view._shadow[3].astype("<f8"))


def compare(doc, ref):
    from hashlib import sha256

    initial = cpu3d.prepare(doc)
    p = Preview(initial, *SIZE)
    clear_doc = initial.edit_copy()
    clear_doc["environment"]["fog"] = None
    clear = Preview(clear_doc, *SIZE)
    shape = SIZE[::-1]
    hashes = {key: sha256() for key in ("rgb", "clear", "faces", "depth")}
    checkpoints = []
    for i, time in enumerate(TIMES):
        matrices = json.loads((ref/f"{i}.json").read_text())
        rgb, vis = p.frame_with_ids(time=time)
        plain, ids = clear.frame_with_ids(time=time)
        angles = positions(vis.records, matrices)
        np.testing.assert_array_equal(vis.faces, ids.faces)
        np.testing.assert_array_equal(clear.depth, p.depth)
        buffers = dict(rgb=rgb, clear=plain, faces=vis.faces.astype("<i4"), depth=p.depth.astype("<f4"))
        for name, actual in buffers.items():
            extension = "rgba" if name == "rgb" else name
            raw = np.fromfile(ref/f"{i}.{extension}", actual.dtype)
            expected = raw.reshape(*shape, 4)[:, :, :3] if actual.ndim == 3 else raw.reshape(shape)
            np.testing.assert_array_equal(actual, expected, err_msg=f"{name} at {time} s")
            hashes[name].update(actual.tobytes())
        if i in CHECKPOINTS:
            counts = hide_each(rgb, vis)
            shaded, shadow = full_redraw(doc, rgb, vis, p.depth)
            checkpoints.append(dict(time=time, degrees_y=angles, pixels=counts,
                                    sha256={k: digest(a) for k, a in buffers.items()},
                                    shaded_sha256=shaded, shadow_sha256=shadow))
    for a, b in ((0, 4), (0, 5), (1, 6)):
        for key in ("degrees_y", "pixels", "sha256", "shaded_sha256", "shadow_sha256"):
            if checkpoints[a][key] != checkpoints[b][key]:
                raise AssertionError(f"Loop or seek mismatch at {b} in {key}")
    return dict(upstream=PIN, size=list(SIZE), samples_per_cycle=120, cycle_seconds=1.5,
                extra_times=TIMES[120:], frames=len(TIMES), pixels_per_mode=len(TIMES)*SIZE[0]*SIZE[1],
                fast_errors=dict(rgb=0, clear=0, depth=0, source_face=0),
                vertex_atol=1e-12, individual_removals=4*len(checkpoints),
                shaded_backends=["native", "hybrid", "numpy"], shadow_size=1024,
                sweep_sha256={k: h.hexdigest() for k, h in hashes.items()}, checkpoints=checkpoints)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", type=int, required=True)
    parser.add_argument("--output", type=Path, help="Save a new report instead of comparing")
    args = parser.parse_args()
    if not args.workers or cpu3d.native.threads() != args.workers:
        parser.error("Set OMP_NUM_THREADS to match --workers and build the native renderer")
    doc = pinned(args.upstream)
    with TemporaryDirectory() as tmp:
        subprocess.run(["node", HERE/"reference.mjs", args.upstream, tmp],
                       input=json.dumps(request(doc)), text=True, check=True)
        result = compare(doc, Path(tmp))
    data = json.dumps(result, indent=2)+"\n"
    if args.output:
        with args.output.open("x") as f:
            f.write(data)
    elif data != (HERE/"motion.json").read_text():
        raise AssertionError("Motion changed. Use --output to inspect the differences")
    print(f"Checked {len(TIMES)} poses, two fog modes, {result['individual_removals']} removals,"
          " full shadows and backward seek.")


if __name__ == "__main__":
    main()
