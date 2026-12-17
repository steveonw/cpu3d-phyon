"""Check all gallery objects against CPU3D, using the saved reference or a pinned checkout."""
import argparse
from base64 import b64decode
from collections import Counter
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
# Four points determine the affine component. Wind needs the actual mesh.
BASIS = dict(type="mesh", positions=[0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1],
             indices=[0, 1, 2, 0, 2, 3, 0, 3, 1, 1, 3, 2])


def generate(root):
    pinned(root)  # Check all source files and examples before importing any JS.
    raw = subprocess.check_output(["node", HERE / "reference.mjs", root],
                                  input=json.dumps(dict(times=TIMES)).encode())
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
    types = ("<f4", "<u4", "<f4") + (("<f4",) if len(raw) == 4 else ())
    return tuple(np.frombuffer(b64decode(part, validate=True), dtype).reshape(-1, 3)
                 for part, dtype in zip(raw, types, strict=True))


def check_mesh(label, geom, reference, smooth=None, colors=None):
    vertices, faces = geom
    pos, indices, normals, *tint = reference
    if bool(tint) != (colors is not None):
        raise AssertionError(label + " vertex color presence mismatch")
    if tint:
        compare(label + " colors", colors, tint[0])
    compare(label + " triangle", faces, indices)
    exact = compare(label + " vertex", vertices, pos, 1e-15)
    compare(label + " normal", _normals(vertices, faces) if smooth is None else smooth, normals, 1e-10)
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
    # The matrix excludes wind. Test that deformation separately on real blades.
    rigid = {k: v for k, v in obj["animation"].items() if k != "wind"}
    return dict(obj, shape=BASIS, animation=rigid,
                material={"emissive": obj["material"].get("emissive", 0)})


def check_wind(label, obj, wind):
    base = cpu3d.prepare(dict(objects=[obj]))
    n = obj["shape"]["shape"]["segments"]
    rows = [0, 2*(n//2), 2*n, len(base.vertices)-1]
    compare(label+" wind indices", rows, wind["vertices"])
    for t, expected in zip(TIMES, wind["points"], strict=True):
        pose = cpu3d.prepare(base, time=t)
        compare(f"{label} t={t} wind", pose.vertices[rows], expected, 1e-12)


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
    stats = Counter()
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
        if type(row["mesh"]) is not int or not 0 <= row["mesh"] < len(meshes):
            raise AssertionError(label + " invalid mesh index")
        base = cpu3d.prepare({"objects": [dict(id=key, shape=obj["shape"])]})
        gid = base.instances[0].geometry_id
        exact = check_mesh(label, base.geometries[gid], meshes[row["mesh"]],
                           base.local_normals(gid), base.vertex_colors.get(gid))
        stats["geometry"] += 1
        stats["exact_vertices"] += int(exact)
        if ("wind" in obj.get("animation", {})) != ("wind" in row):
            raise AssertionError(label + " missing or unexpected wind reference")
        if "wind" in row:
            check_wind(label, obj, row["wind"])
            stats["wind_checked"] += 1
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
            probes.append(probe(obj))
            samples.append(row["samples"])
            stats["motion_checked"] += 1
        cpu3d.prepare(dict(objects=[obj]))
        stats["prepared"] += 1
    check_motion(name, probes, samples)
    records = cpu3d.prepare(doc)
    compare(name + " scene faces", len(records.faces), scene["triangles"])
    stats["scenes_loaded"] += 1
    return dict(counts=dict(stats), blocked={})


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
