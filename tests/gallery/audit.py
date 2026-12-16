"""Check all gallery objects against CPU3D, using the saved reference or a pinned checkout."""
import argparse
from base64 import b64decode
from collections import Counter, defaultdict
import json
import lzma
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "castle"))
from check_castle import PIN, cpu3d, pinned
from preview import _normals

RESULTS = HERE / "results"
FIXTURE = "reference.json.xz"
TIMES = [0, .001, .125, .25, .375, .5, .75, 1, 1.4, 1.999, 2, 2.001,
         2.5, 3, 3.5, 4, 5, 6, 8, 10, 12, 15, 24, 60, 1.4, 0]
# Affine transformations are determined by four points. Probe even when the
# object's own geometry or pattern cannot yet load, without changing its motion.
BASIS = dict(type="mesh", positions=[0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1],
             indices=[0, 1, 2, 0, 2, 3, 0, 3, 1, 1, 3, 2])


def shape_gap(shape):
    """Expected gaps, independent of the implementation. Remove a case when ported."""
    while shape["type"] == "radial":
        shape = shape["shape"]
    kind = shape["type"]
    if kind in ("tube", "scatter", "terrain"):
        return kind
    if shape.get("holes"):
        return "holes"
    if shape.get("noise"):
        return "noise"
    if shape.get("phiStart", 0) or shape.get("phiLength", 360) != 360:
        return "partial revolution"
    profile = shape.get("shape")
    if kind == "extrude" and isinstance(profile, dict) and profile["type"] != "roundedRect":
        return "outline " + profile["type"]


def motion_gaps(obj):
    a = obj.get("animation", {})
    fields = ["animation." + k for k in a if k in ("flow", "wind")]
    if "pivot" in a.get("swing", {}):
        fields.append("animation.swing.pivot")
    return fields


def generate(root):
    pinned(root)  # Check all source files and examples before importing any JS.
    folder = root / "examples"
    include = {}
    for item in json.loads((folder / "index.json").read_text()):
        name = item["id"]
        doc = json.loads((folder / (name + ".json")).read_text())
        include[name] = [o["id"] for o in doc["objects"] if not shape_gap(o["shape"])]
    raw = subprocess.check_output(["node", HERE / "reference.mjs", root],
                                  input=json.dumps(dict(times=TIMES, include=include)).encode())
    return dict(upstream=PIN, times=TIMES, scenes=json.loads(raw))


def load():
    with lzma.open(RESULTS / FIXTURE, "rt", encoding="utf8") as f:
        return json.load(f)


def compare(label, actual, expected, atol=0):
    a, b = np.asarray(actual), np.asarray(expected)
    if a.shape != b.shape:
        raise AssertionError(f"{label} shape {a.shape} != {b.shape}")
    with np.errstate(invalid="ignore", over="ignore"):
        bad = ~np.isfinite(a) | ~np.isfinite(b)
        bad = bad | (np.abs(a-b) > atol if atol else a != b)
    if bad.any():
        index = tuple(int(i) for i in np.unravel_index(bad.argmax(), bad.shape))
        raise AssertionError(f"{label}{index} got {a[index]}, expected {b[index]} (atol {atol})")
    return bool(np.array_equal(a, b))


def as_mesh(raw):
    return tuple(np.frombuffer(b64decode(part, validate=True), dtype).reshape(-1, 3)
                 for part, dtype in zip(raw, ("<f4", "<u4", "<f4"), strict=True))


def check_mesh(label, geom, reference):
    vertices, faces = geom
    pos, indices, normals = reference
    compare(label + " triangle", faces, indices)
    exact = compare(label + " vertex", vertices, pos, 1e-15)
    compare(label + " normal", _normals(vertices, faces), normals, 1e-10)
    return exact


def reject(label, obj, field):
    try:
        cpu3d.prepare({"objects": [obj]})
    except ValueError as exc:
        path = str(exc).partition(":")[0]
        expected = f"{obj['id']}.{field}"
        if path != expected and not path.startswith(expected + "."):
            raise AssertionError(f"{label} expected rejection at {field}, got {exc}") from exc
    else:
        raise AssertionError(f"{label} silently accepted {field} or needs a new comparison")


def probe(obj):
    return dict(obj, shape=BASIS, material={"emissive": obj["material"].get("emissive", 0)})


def check_motion(scene, probes, samples):
    if not probes:
        return
    records = cpu3d.prepare(dict(objects=probes))
    matrices = np.asarray([[m for m, e in row] for row in samples])
    emissions = np.asarray([[e for m, e in row] for row in samples])
    compare(scene + " matrix shape", matrices.shape, (len(probes), len(TIMES), 16))
    compare(scene + " emission shape", emissions.shape, (len(probes), len(TIMES)))
    for j, t in enumerate(TIMES):
        records = cpu3d.prepare(records, time=t)
        # JS stores columns contiguously. The first point is the origin.
        cols = matrices[:, j].reshape(-1, 4, 4)[:, :, :3]
        expected = cols[:, [3, 0, 1, 2]].copy()
        expected[:, 1:] += cols[:, 3:4]
        actual = records.vertices.reshape(-1, 4, 3)
        light = np.array([r.pulse if r.pulse is not None else o["material"]["emissive"]
                          for r, o in zip(records.instances, probes, strict=True)])
        for name, a, b in (("transform", actual, expected), ("emissive", light, emissions[:, j])):
            try:
                compare(name, a, b, 1e-12)
            except AssertionError:
                for obj, x, y in zip(probes, a, b, strict=True):
                    compare(f"{scene}/{obj['id']} t={t} {name}", x, y, 1e-12)
                raise


def check_scene(name, scene):
    doc, rows = scene["input"], scene["rows"]
    meshes = [as_mesh(m) for m in scene["meshes"]]
    stats, blocked = Counter(), defaultdict(list)
    camera = cpu3d.prepare(dict(doc, objects=[]))
    stats["camera_paths"] = int(camera.camera_track is not None)
    for t, ref in zip(TIMES, scene["cameras"], strict=True):
        view = cpu3d.camera_at(camera, t)
        for field in ("yaw", "pitch", "distance", "target"):
            compare(f"{name} t={t} camera.{field}", view[field], ref[field], 1e-12)
    probes, samples = [], []
    ids = set()
    for obj, row in zip(doc["objects"], rows, strict=True):
        key = obj["id"]
        label = name + "/" + key
        if key in ids or key != row["id"]:
            raise AssertionError(label + " duplicate or misaligned ID")
        ids.add(key)
        stats["objects"] += 1
        gap = shape_gap(obj["shape"])
        if bool(gap) != (row["mesh"] is None):
            raise AssertionError(label + " reference selection changed, regenerate from JS")
        if gap:
            blocked[gap].append(key)
            reject(label, dict(id=key, shape=obj["shape"]), "shape")
        else:
            if not 0 <= row["mesh"] < len(meshes):
                raise AssertionError(label + " invalid mesh index")
            base = cpu3d.prepare({"objects": [dict(id=key, shape=obj["shape"])]})
            geo = base.geometries[base.instances[0].geometry_id]
            exact = check_mesh(label, geo, meshes[row["mesh"]])
            stats["geometry"] += 1
            stats["exact_vertices"] += int(exact)
        motion = motion_gaps(obj)
        pattern = obj["material"].get("pattern") is not None
        if pattern:
            material = obj["material"]
            cpu3d.prepare({"objects": [dict(id=key, shape=BASIS, material=material)]})
            if cpu3d.pattern_color(material["pattern"]) != row["tint"]:
                raise AssertionError(label + " fast pattern color mismatch")
            stats["patterns_checked"] += 1
        if ("animation" in obj) != (row["samples"] is not None):
            raise AssertionError(label + " missing or unexpected motion reference")
        if "animation" in obj:
            stats["animated"] += 1
            if len(row["samples"]) != len(TIMES):
                raise AssertionError(label + " incomplete motion reference")
            for field in motion:
                blocked[field].append(key)
                channel = field.split(".")[1]
                # Isolate each feature, including objects using both spin and flow.
                reject(label, dict(probe(obj), animation={channel: obj["animation"][channel]}), field)
            if not motion:
                probes.append(probe(obj))
                samples.append(row["samples"])
                stats["motion_checked"] += 1
        # Exercise the untouched object too. A matching shape alone is insufficient.
        if motion:
            reject(label, obj, motion[0])
        elif gap:
            reject(label, obj, "shape")
        else:
            cpu3d.prepare(dict(objects=[obj]))
            stats["prepared"] += 1
    check_motion(name, probes, samples)
    if not blocked:
        records = cpu3d.prepare(doc)
        compare(name + " scene faces", len(records.faces), scene["triangles"])
        stats["scenes_loaded"] += 1
    else:
        try:
            cpu3d.prepare(doc)
        except ValueError:
            pass
        else:
            raise AssertionError(name + " unexpectedly loaded an incomplete scene")
    return dict(counts=dict(stats), blocked=dict(sorted(blocked.items())))


def audit(data):
    if data["upstream"] != PIN or data["times"] != TIMES or len(data["scenes"]) != 16:
        raise AssertionError("Unexpected reference version, times or gallery size")
    scenes = {name: check_scene(name, scene) for name, scene in data["scenes"].items()}
    totals, gaps = Counter(), Counter()
    for item in scenes.values():
        totals.update(item["counts"])
        gaps.update({k: len(v) for k, v in item["blocked"].items()})
    return dict(upstream=PIN, times=TIMES, counts=dict(totals), gaps=dict(sorted(gaps.items())),
                scenes=scenes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", type=Path, help="generate fresh data with pinned Node sources")
    parser.add_argument("--record", type=Path, help="write a new fixture and report in an empty folder")
    args = parser.parse_args()
    if args.record and not args.upstream:
        parser.error("--record requires --upstream")
    data = generate(args.upstream) if args.upstream else load()
    report = audit(data)
    print(json.dumps(report["counts"]))
    if args.record:
        args.record.mkdir(parents=True, exist_ok=True)
        if any(args.record.iterdir()):
            parser.error("choose an empty output directory")
        raw = json.dumps(data, separators=(",", ":"), allow_nan=False).encode()
        (args.record / FIXTURE).write_bytes(lzma.compress(raw, preset=4))
        (args.record / "audit.json").write_text(json.dumps(report, indent=2) + "\n")
    elif report != json.loads((RESULTS / "audit.json").read_text()):
        raise SystemExit("Gallery coverage changed. Inspect object IDs before updating results.")


if __name__ == "__main__":
    main()
