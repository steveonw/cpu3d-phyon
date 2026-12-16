"""Compare opt-in native shadow caches to a fresh shaded Castle draw."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from check_motion import CHECKPOINTS, FLAGS, HERE, SIZE, TIMES, cpu3d
from shadow_cache import ShadowCache

DOC = json.loads((HERE.parents[1]/"castle.json").read_text())


def pair(ids=FLAGS, **opts):
    return dict(split=ShadowCache(ids, regional=False), region=ShadowCache(ids, **opts))


def equal(label, expected, actual):
    if not np.array_equal(expected, actual):
        raise AssertionError(f"{label} differs from a fresh draw")


def camera_buffers(mesh, camera, env, size, shadow):
    result = cpu3d.camera_pass(mesh, camera, *size, "native")
    eye, inv, grid, depth, faces = result
    image = cpu3d._shade(result.draw_mesh, env, *size, "native", shadow, eye, inv, grid,
                         result.pieces)
    ids = cpu3d.Visibility(mesh.records, faces.reshape(size[::-1])).object_ids()
    return np.asarray(image), depth, faces, ids


def verify(mesh, doc, caches, *, size=SIZE, resolution=1024):
    camera, env = doc["camera"], doc["environment"]
    light = cpu3d.unit(np.asarray(env["light"]["direction"]))
    ref = cpu3d.shadow_pass(mesh, light, resolution, "native") if len(mesh[1]) else None
    expected = camera_buffers(mesh, camera, env, size, ref)
    for name, cache in caches.items():
        candidate = cache.update(mesh, env, resolution)
        if (candidate is None) != (ref is None):
            raise AssertionError(f"{name} empty shadow mismatch")
        if ref is not None:
            for key, a, b in zip(("basis", "center", "scale", "depth", "resolution"),
                                 ref, candidate, strict=True):
                equal(name+" shadow "+key, a, b)
        actual = camera_buffers(mesh, camera, env, size, candidate)
        for key, a, b in zip(("RGB", "inverse depth", "face", "object ID"),
                             expected, actual, strict=True):
            equal(name+" "+key, a, b)
    return ref, expected


def sweep():
    caches = pair()
    state = cpu3d.prepare(DOC)
    history = json.loads((HERE/"motion.json").read_text())["checkpoints"]
    previous = None
    trace = []
    hashes = {k: sha256() for k in ("shadow", "rgb", "depth", "faces")}
    for i, time in enumerate(TIMES):
        state = cpu3d.prepare(state, time=time)
        mesh = cpu3d.build(state)
        shadow, (rgb, z, faces, ids) = verify(mesh, DOC, caches)
        cache = caches["region"]
        if any(c.path != name or c.rebuilds != 1 for name, c in caches.items()):
            raise AssertionError(f"Unexpected fallback or rebuild at {time}")
        if cache.restored != (trace[-1]["drawn"] if trace else 0):
            raise AssertionError("Old shadow rectangle was not restored")
        data = [shadow[3].astype("<f8", copy=False), rgb, z.astype("<f4", copy=False),
                faces.astype("<i4", copy=False)]
        for h, buf in zip(hashes.values(), data, strict=True):
            h.update(buf)
        if i in CHECKPOINTS:
            saved = history[CHECKPOINTS.index(i)]
            for a, digest in zip(data, [saved["shadow_sha256"], saved["shaded_sha256"],
                                        saved["sha256"]["depth"], saved["sha256"]["faces"]], strict=True):
                equal("05D checkpoint", digest, sha256(a).hexdigest())
        changed = wrong = 0
        if previous is not None:
            changed = int(np.count_nonzero(previous[3] != shadow[3]))
            if changed:
                stale = cpu3d._draw(mesh, DOC["camera"], DOC["environment"], *SIZE,
                                    "native", previous)
                wrong = int(np.count_nonzero(np.any(np.asarray(stale) != rgb, axis=2)))
        trace.append(dict(time=time, drawn=cache.drawn, restored=cache.restored,
                          depth_bytes=cache.depth_bytes, changed_texels=changed,
                          stale_rgb=wrong))
        previous = shadow
    return dict(frames=len(trace), size=list(SIZE), shadow_size=1024,
                map_samples_per_mode=len(trace)*1024**2, pixels_per_mode=len(trace)*SIZE[0]*SIZE[1],
                sha256={key: h.hexdigest() for key, h in hashes.items()},
                stale_rgb=sum(row["stale_rgb"] for row in trace),
                changed_texels=sum(row["changed_texels"] for row in trace),
                paths={k: v.rebuilds for k, v in caches.items()}, trace=trace)


def removals():
    caches = pair()
    results = []
    base = cpu3d.prepare(DOC)
    for idx in CHECKPOINTS:
        state = cpu3d.prepare(base, time=TIMES[idx])
        ref, (_, _, _, before) = verify(cpu3d.build(state), DOC, caches)
        for key in FLAGS:
            doc = state.edit_copy()
            next(o for o in doc["objects"] if o["id"] == key)["visible"] = False
            hidden = cpu3d.prepare(doc, previous=state)
            shadow, (_, _, _, after) = verify(cpu3d.build(hidden), doc, caches)
            mask = before == key
            equal("removal mask", mask, before != after)
            if not mask.any() or any(c.rebuilds != 1 or c.path != k for k, c in caches.items()):
                raise AssertionError("Ineffective removal control")
            results.append(dict(time=state.time, hidden=key, pixels=int(mask.sum()),
                                changed_texels=int(np.count_nonzero(ref[3] != shadow[3]))))
    return results


def controls():
    """One continuous history per strategy, including recovery after fallbacks."""
    caches = pair()
    trace = []

    def check(name, doc, path="dynamic", rebuild=False, resolution=512):
        old = [c.rebuilds for c in caches.values()]
        result = verify(cpu3d.build(doc, time=.375), doc, caches, size=(240, 135), resolution=resolution)
        for (mode, c), count in zip(caches.items(), old, strict=True):
            expected = mode if path == "dynamic" else path
            if path == "area" and mode == "split":
                expected = "split"
            if c.path != expected or c.rebuilds-count != int(rebuild):
                raise AssertionError((name, mode, c.path, c.rebuilds-count))
        trace.append(dict(case=name, path=path, rebuilt=rebuild))
        return result

    def copy():
        return base.edit_copy()

    def obj(d, key):
        return next(o for o in d["objects"] if o["id"] == key)

    base = cpu3d.prepare(DOC)
    check("cold", DOC, rebuild=True)
    doc = copy()
    doc["camera"].update(yaw=-45, distance=10)
    check("camera cut", doc)
    doc["environment"]["light"]["intensity"] *= .6
    obj(doc, "obj_82")["material"]["color"] = "#5678ab"
    check("intensity and color", doc)
    doc = copy()
    obj(doc, FLAGS[0])["position"] = obj(doc, FLAGS[1])["position"]
    check("overlapping flags", doc)
    doc = copy()
    for key in FLAGS:
        obj(doc, key)["position"][0] += 24
    check("disjoint footprint", doc)
    for key in FLAGS:
        obj(doc, key)["visible"] = False
    check("all flags hidden", doc, "static")
    doc["objects"] = [o for o in doc["objects"] if o["id"] not in FLAGS]
    check("all flags deleted", doc, "static")
    check("flags restored", DOC)
    doc = copy()
    for key in FLAGS:
        obj(doc, key)["material"]["castShadow"] = False
    check("visible non-casting flags", doc, "static")
    obj(doc, FLAGS[0])["position"][0] += 400
    check("receiver changes fit", doc, "projection")
    obj(doc, FLAGS[0])["material"]["castShadow"] = True
    check("caster changes fit", doc, "projection")
    check("recover original fit", DOC)
    doc = copy()
    for key in FLAGS:
        obj(doc, key)["position"][0] *= 11
    check("oversized footprint", doc, "area")
    check("recover small region", DOC)
    doc = copy()
    doc["environment"]["light"]["direction"] = [-.4, 1., .2]
    check("light direction", doc, rebuild=True)
    check("resolution", doc, resolution=384, rebuild=True)
    check("original light and size", DOC, rebuild=True)
    doc = copy()
    obj(doc, "obj_82")["position"][0] += .5
    check("fixed geometry moved", doc, rebuild=True)
    obj(doc, "obj_82")["material"]["castShadow"] = False
    check("fixed caster disabled", doc, rebuild=True)
    doc["objects"].reverse()
    check("reordered objects", doc, rebuild=True)
    doc["objects"] = [o for o in doc["objects"] if o["id"] in FLAGS]
    check("only flags", doc, "no-static")
    doc["objects"] = []
    check("empty", doc, "empty")
    check("return from empty", DOC, rebuild=True)
    return trace


def off_camera():
    """A moving panel stays outside the camera while its shadow crosses the receiver."""
    def panel(key, x, z, size):
        return dict(id=key, shape=dict(type="plane", width=size, depth=size),
                    rotation=[90, 0, 0], position=[x, 0, z], material=dict(color="#eeeeee"))

    doc = dict(camera=dict(yaw=0, pitch=0, target=[0, 0, 0], distance=4),
               environment=dict(light=dict(direction=[1, 0, 1], color="#ffffff"), ground=False, fog=None),
               objects=[panel("receiver", 0, 0, 5), panel("caster", 2, 2, .8)])
    caches = pair(["caster"])
    caster = doc["objects"][1]
    frames = []
    for x, cast, angle in ((2, True, 90), (2.6, True, -90), (2.6, False, -90), (2, True, -90)):
        caster["position"][0] = x
        caster["rotation"][0] = angle
        caster["material"]["castShadow"] = cast
        _, (rgb, _, _, ids) = verify(cpu3d.build(doc), doc, caches, size=(96, 96))
        if (ids == "caster").any() or any(c.rebuilds != 1 for c in caches.values()):
            raise AssertionError("The moving caster must stay outside the camera")
        frames.append(rgb)
    equal("reversed panel", frames[0], frames[3])
    counts = [int(np.any(a != b, axis=2).sum()) for a, b in zip(frames, frames[1:])]
    if not all(counts) or counts[-1] != 324:
        raise AssertionError(counts)
    return dict(caster_pixels=0, receiver_changes=counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, required=True, choices=(1, 8))
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if cpu3d.native.threads() != args.workers:
        parser.error("Set OMP_NUM_THREADS and build the native renderer")
    result = dict(controls=controls(), off_camera=off_camera(), sweep=sweep(), removals=removals())
    data = json.dumps(result, indent=2)+"\n"
    if args.output:
        with args.output.open("x") as f:
            f.write(data)
    elif data != (HERE/"shadows/checks.json").read_text():
        raise AssertionError("Shadow evidence changed. Use --output to investigate.")
    print("Both strategies matched 123 frames, 28 removals, editing and off-camera controls.")


if __name__ == "__main__":
    main()
