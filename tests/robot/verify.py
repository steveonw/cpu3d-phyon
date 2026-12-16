"""Check the Step 03B walk, seeks and cache invalidation against complete redraws."""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import cpu3d
from regional import ShadowCache, full
from robot_scene import MOVING, block, robot, scene

SIZE = (384, 256)
ORDER = list(range(12)) + [5, 1, 8, 0]


def compare_map(reference, candidate):
    if reference is None or candidate is None:
        if reference is not candidate:
            raise AssertionError("Empty shadow mismatch")
        return
    for label, a, b in zip(("matrix", "center", "scale", "depth", "size"),
                           reference, candidate, strict=True):
        np.testing.assert_array_equal(a, b, err_msg=f"Shadow {label}")


def buffers(mesh, doc, shadow, size):
    result = cpu3d.camera_pass(mesh, doc["camera"], *size, "native")
    eye, inv, grid, depth, face = result
    rgb = cpu3d._shade(result.draw_mesh, doc["environment"], *size, "native", shadow,
                       eye, inv, grid, result.pieces)
    owners = cpu3d.Visibility(mesh.records, face.reshape(size[::-1]))
    return np.asarray(rgb), depth, owners.faces, owners.object_ids()


def compare_frame(reference, candidate):
    for label, a, b in zip(("RGB", "inverse depth", "face", "object ID"),
                           reference, candidate, strict=True):
        np.testing.assert_array_equal(a, b, err_msg=label)


def verify_walk():
    regional = ShadowCache(MOVING)
    split = ShadowCache(MOVING, regional=False)
    evidence = []
    digest = sha256()
    previous = None
    stale = old_shadow = 0
    for step, i in enumerate(ORDER):
        doc = scene(i)
        mesh = cpu3d.build(doc)
        env = doc["environment"]
        ref = full(mesh, env)
        expected = buffers(mesh, doc, ref, SIZE)
        for cache, name in ((regional, "region"), (split, "split")):
            actual = cache.update(mesh, env)
            if cache.path != name:
                raise AssertionError(f"Pose {i} used {cache.path} instead of {name}")
            compare_map(ref, actual)
            compare_frame(expected, buffers(mesh, doc, actual, SIZE))
        rgb, depth, face, ids = expected
        for data in (ref[3], rgb, depth, face):
            digest.update(data)
        digest.update(json.dumps([o.object_id for o in mesh.records.instances]).encode())
        robot_pixels = face >= mesh.records.instances[3].face_range[0]
        if not np.any(robot_pixels):
            raise AssertionError(f"Robot absent at {i}")
        if step < 12 and previous is not None:
            old_rgb, last_face, last_shadow = previous
            stationary = (face >= 0) & (face == last_face) & np.logical_not(robot_pixels)
            stale += int((stationary & np.any(rgb != old_rgb, axis=2)).sum())
            wrong = cpu3d._draw(mesh, doc["camera"], env, *SIZE, "native", last_shadow)
            old_shadow += int(np.any(rgb != np.asarray(wrong), axis=2).sum())
        previous = rgb, face, ref
        evidence.append(dict(pose=i, drawn=regional.drawn, restored=regional.restored,
                             robot_pixels=int(robot_pixels.sum()),
                             visible_parts=len(set(ids[robot_pixels]))))
    if regional.rebuilds != 1 or split.rebuilds != 1 or not stale or not old_shadow:
        raise AssertionError("Expected one static build and two effective negative controls")
    return dict(trace=evidence, sha256=digest.hexdigest(), stationary_changes=stale,
                stale_shadow_rgb_errors=old_shadow, triangles=len(mesh[1]),
                pose_count=12, seeks=4, shadow_size=1024, camera_size=list(SIZE),
                checked_modes=["split", "region"], map_and_frame_mismatches=0)


def controls():
    """One stateful sequence. Check each branch and recovery after fallbacks."""
    extra = {k+1000 for k in MOVING}
    cache = ShadowCache(MOVING | extra)
    trace = []

    def check(label, doc, path, *, resolution=256, size=(129, 87), rebuild=False):
        mesh = cpu3d.build(doc)
        env = doc["environment"]
        expected = full(mesh, env, resolution)
        before = cache.rebuilds
        actual = cache.update(mesh, env, resolution)
        if cache.path != path or cache.rebuilds - before != int(rebuild):
            raise AssertionError(f"{label}: {cache.path}, rebuilds={cache.rebuilds-before}")
        compare_map(expected, actual)
        compare_frame(buffers(mesh, doc, expected, size), buffers(mesh, doc, actual, size))
        trace.append([label, path, rebuild])

    check("cold", scene(0), "region", rebuild=True)
    doc = scene(1)
    doc["camera"].update(yaw=13, distance=8)
    check("camera and viewport", doc, "region", size=(151, 93))
    doc = scene(2)
    doc["environment"]["light"]["intensity"] *= .5
    doc["objects"][0]["material"]["color"] = "#00ddaa"
    check("relighting and color", doc, "region")
    doc = scene(4)
    for part in doc["objects"][3:]:
        part["visible"] = False
    check("hidden robot", doc, "static")
    check("return after hiding", scene(6), "region")
    doc = scene(4)
    doc["objects"] = doc["objects"][:3]
    check("removed robot", doc, "static")
    doc = scene(5)
    for part in robot(5):
        part["id"] += 1000
        part["position"][0] += .13
        doc["objects"].append(part)
    check("overlapping groups", doc, "region")
    check("second group removed", scene(5), "region")
    doc = scene(0)
    doc["environment"]["light"]["direction"] = [.1, 1, .4]
    check("direction", doc, "region", rebuild=True)
    doc["objects"][2]["position"][0] -= .4
    check("pillar moved", doc, "region", rebuild=True)
    doc["objects"][2]["shape"]["width"] = 1.3
    check("pillar resized", doc, "region", rebuild=True)
    doc["objects"][2]["visible"] = False
    check("pillar hidden", doc, "region", rebuild=True)
    check("map resolution", doc, "region", resolution=129, rebuild=True)
    check("restore scene", scene(7), "region", rebuild=True)
    doc = scene(0)
    doc["objects"][-1]["position"][0] = 15.
    check("outside light fit", doc, "projection")
    check("return after projection", scene(1), "region")
    doc = scene(0)
    doc["objects"].insert(0, doc["objects"].pop())
    check("interleaved", doc, "interleaved")
    doc = scene(0)
    doc["objects"] = doc["objects"][3:]
    check("no static casters", doc, "no-static")
    doc["objects"].clear()
    check("empty scene", doc, "empty")
    doc = scene(0)
    doc["objects"][3:] = [block(1000, [0, 1, -3], [12.9, 7.9, .1], "#442211")]
    check("large region", doc, "area")
    check("return after fallbacks", scene(2), "region")
    return trace


if __name__ == "__main__":
    print(json.dumps(dict(walk=verify_walk(), controls=controls()), indent=2))
