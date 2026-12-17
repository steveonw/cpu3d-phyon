"""Check fixed-camera motion against JavaScript fast and fresh native shaded frames."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

from reference_run import HERE, PIN, SIZE, generate, times
from check_castle import digest, cpu3d, Preview
from shadow_cache import ShadowCache

CHECKPOINTS = (0, 30, 60, 90, 120, 121)


def equal(label, a, b):
    if not np.array_equal(a, b):
        raise AssertionError(f"{label} mismatch")


def nearby(label, a, b, atol):
    if not np.allclose(a, b, atol=atol, rtol=0):
        raise AssertionError(f"{label} max error {np.max(np.abs(np.asarray(a)-b))}")


def verify_pose(player, geometry, matrices, wind=None):
    """Matrix transforms, true world bounds and smooth inverse-transpose normals."""
    records = player.records
    cursor = 0
    for slot, (obj, item) in enumerate(zip(records.instances, geometry, strict=True)):
        key = obj.object_id
        if key != item["id"]:
            raise AssertionError(f"Object order changed at {slot}")
        matrix = np.asarray(matrices[key]).reshape(4, 4).T
        orient = matrix[:3, :3]
        if obj.wind is not None:
            if wind is None:
                raise AssertionError(key+" missing wind reference")
            end = cursor+len(item["positions"])
            expected = wind[cursor:end]
            cursor = end
        else:
            expected = item["positions"] @ orient.T + matrix[:3, 3]
        nearby(key, records.vertices[slice(*obj.vertex_range)], expected, 1e-12)
        nearby(key+" bounds", obj.bounds, np.stack([expected.min(0), expected.max(0)]), 1e-12)
        normal = player._attrs[player._offsets[slot], 3:6]
        if item["flat"]:
            # Flat shading uses a face normal from float32 world corners.
            a, b, c = expected.astype("f4").astype(float)[item["indices"]].transpose(1, 0, 2)
            n = np.repeat(cpu3d.unit(np.cross(b-a, c-a)), 3, axis=0)
        else:
            n = cpu3d.unit(item["normals"] @ np.linalg.inv(orient))
        nearby(key+" normals", normal, n, 1e-10)
    if wind is not None:
        equal("wind vertex count", cursor, len(wind))


def verify(example, doc, ref):
    base = cpu3d.prepare(doc)
    player = Preview(base, *SIZE)
    playback = cpu3d.AnimatedView(base, *SIZE, backend="native")
    if playback._plan is None:
        raise AssertionError("Rebuild the native playback kernel")
    movers = [base.instances[i].object_id for i in base.motion_slots]
    caches = {"region": ShadowCache(movers)}
    if example == "chess":
        caches["wide"] = ShadowCache(movers, max_fraction=1)
    counts = {mode: Counter() for mode in caches}
    geometry = json.loads((ref/"meshes.json").read_text())
    for obj, item, source in zip(base.instances, geometry, doc["objects"], strict=True):
        for key in ("positions", "indices", "normals"):
            item[key] = np.array(item[key]).reshape(-1, 3)
        item["flat"] = source["material"].get("flat", False)
        local, faces = base.geometries[obj.geometry_id]
        equal("local mesh", local, item["positions"])
        equal("ordered triangles", faces, item["indices"])
    sums = {k: sha256() for k in ("rgb", "depth", "faces", "shaded", "shadow")}
    warmup = sha256()
    checkpoints = []
    windows = []
    timeline = times(doc)
    for i, t in enumerate(timeline):
        rgb, vis = player.frame_with_ids(time=t)
        verify_pose(player, geometry, json.loads((ref/f"{i}.json").read_text()))
        raw = np.fromfile(ref/f"{i}.rgba", "u1").reshape(*SIZE[::-1], 4)
        z = np.fromfile(ref/f"{i}.depth", "<f4").reshape(SIZE[::-1])
        face = np.fromfile(ref/f"{i}.faces", "<i4").reshape(SIZE[::-1])
        equal("JS fast RGB", rgb, raw[:, :, :3])
        equal("JS depth", player.depth, z)
        equal("JS face", vis.faces, face)
        if i < 120:
            warmup.update(raw)
            warmup.update(z)
        preview_mesh = cpu3d.build(player.records)
        mesh = playback.mesh_at(t)
        fresh = cpu3d.build(base, time=t)
        equal("world vertices", preview_mesh[0], fresh[0])
        equal("shaded normals", preview_mesh[2], fresh[2])
        if mesh.records.instances != fresh.records.instances:
            raise AssertionError("Playback changed object records")
        for name, x, y in zip(("vertices", "faces", "normals", "material IDs", "materials"),
                              mesh, fresh, strict=True):
            equal(name, x, y)
        equal("flat normals", mesh.flat_normals, fresh.flat_normals)
        equal("modes", mesh.modes, fresh.modes)
        camera, env = doc["camera"], doc["environment"]
        full = cpu3d._shadow_for(fresh, env, "native")
        shaded, owners = cpu3d._draw(fresh, camera, env, *SIZE, "native", full, capture=True)
        ids = vis.object_ids()
        equal("reference face", owners.faces, face)
        equal("reference stable IDs", owners.object_ids(), ids)
        for mode, cache in caches.items():
            candidate = cache.update(mesh, env)
            counts[mode][cache.path] += 1
            for key, x, y in zip(("basis", "center", "scale", "shadow depth", "map size"),
                                 full, candidate, strict=True):
                equal(key, x, y)
            result = cpu3d.camera_pass(mesh, camera, *SIZE, "native")
            eye, inv, grid, depth, winners = result
            image = cpu3d._shade(result.draw_mesh, env, *SIZE, "native", candidate,
                                 eye, inv, grid, result.pieces)
            equal("shaded RGB", np.asarray(image), np.asarray(shaded))
            equal("camera inverse depth", depth, z.ravel())
            equal("source face", winners, face.ravel())
            equal("stable IDs", cpu3d.Visibility(mesh.records, winners.reshape(face.shape)).object_ids(), ids)
        c = caches.get("wide", caches["region"])
        if c.path != "region":
            raise AssertionError("The widest tested setting must actually use the cache")
        windows.append(c.drawn)
        frames = dict(rgb=rgb, depth=z, faces=face, shaded=np.asarray(shaded), shadow=full[3])
        for key, data in frames.items():
            sums[key].update(data)
        if i == 0:
            start_shadow = full[3].copy()
        if i == 120:
            # Castle's sine at eight periods is not exactly zero in either evaluator.
            # Only the comparison across times allows roundoff. Same-time maps
            # and every displayed buffer still require exact equality.
            last = full[3]
            nearby("loop shadow", start_shadow, last, 1e-12 if example == "castle" else 0)
            diff = start_shadow != last
            loop = dict(changed=int(diff.sum()),
                        max_abs=float(np.abs(start_shadow[diff]-last[diff]).max(initial=0)))
        if i in CHECKPOINTS:
            direct = Preview(doc, *SIZE, time=t)
            one, original = direct.frame_with_ids()
            equal("fresh preview", one, rgb)
            equal("fresh depth", direct.depth, z)
            equal("fresh faces", original.faces, face)
            animated, visibility = playback.frame_with_ids(t)
            equal("public playback RGB", np.asarray(animated), np.asarray(shaded))
            equal("public playback faces", visibility.faces, face)
            snapshot = cpu3d.StaticView(doc, *SIZE, time=t, backend="native")
            equal("fresh shade", np.asarray(snapshot.frame()), np.asarray(shaded))
            checkpoints.append(dict(time=t, visible=sum(v["pixels"] > 0 for v in vis.report().values()),
                                    sha256={k: digest(v) for k, v in frames.items()}))
    for a, b in ((0, 4), (1, 5)):
        for k, value in checkpoints[a]["sha256"].items():
            if example == "castle" and b == 4 and k == "shadow":
                continue
            if value != checkpoints[b]["sha256"][k]:
                raise AssertionError(f"Loop or backward seek failed for {k} at {checkpoints[b]['time']} s")
    return dict(example=example, upstream=PIN, duration=timeline[-2], size=list(SIZE),
                frames=len(timeline), pixels=len(timeline)*SIZE[0]*SIZE[1],
                shadow_texels_per_mode=len(timeline)*1024**2, movers=len(movers),
                objects=len(base.instances), vertices=len(base.vertices), triangles=len(base.faces),
                positions_atol=1e-12, normals_atol=1e-10, errors=0,
                first_lap_rgba_depth_sha256=warmup.hexdigest(),
                sweep_sha256={k: h.hexdigest() for k, h in sums.items()},
                checkpoints=checkpoints, loop_shadow=loop, paths=counts,
                rebuilds={k: c.rebuilds for k, c in caches.items()}, patch_texels=windows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", type=int, required=True, choices=(1, 8))
    parser.add_argument("--output", type=Path, help="Save a fresh report in a new directory")
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Build the renderer and set OMP_NUM_THREADS to match --workers")
    if args.output:
        args.output.mkdir(parents=True)
    for scene in ("chess", "castle"):
        with TemporaryDirectory() as tmp:
            doc = generate(args.upstream, scene, Path(tmp))
            result = verify(scene, doc, Path(tmp))
        name = scene+"-checks.json"
        if args.output:
            (args.output/name).write_text(json.dumps(result, indent=2)+"\n")
        elif result != json.loads((HERE/"results"/name).read_text()):
            raise AssertionError(f"{scene} changed. Use --output to investigate.")
        print(scene, "122 poses checked", result["paths"], flush=True)


if __name__ == "__main__":
    main()
