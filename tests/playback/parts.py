"""Diagnose mesh construction and the distribution of visible pixels in the two test scenes."""
import argparse
import json
from pathlib import Path
from statistics import median

import numpy as np

from time_frames import ROOT, SIZE, c, clock


def sample(base, t):
    """Time the original build operations for these floor-free scenes, then verify equality."""
    start = clock()
    records = c.prepare(base, time=t)
    v, faces = records.vertices, records.faces
    posed = clock()
    entries = []
    materials = records.materials
    for obj in records.instances:
        m = materials[obj.material_id]
        entries.append([*c.rgb(m["color"]), m.get("specular", .25),
                        m.get("shininess", 24), m.get("emissive", 0)])
    ids = np.arange(len(entries), dtype=np.int64)[records.face_instance]
    table = np.asarray(entries, dtype=float)
    modes = records.face_modes()
    packed = clock()
    corners = v[faces]
    a, b, d = corners.transpose(1, 0, 2)
    normals = np.zeros_like(v)
    face_n = np.cross(b-a, d-a)
    crossed = clock()
    for column in faces.T:
        np.add.at(normals, column, face_n)
    reduced = clock()
    flat = c.unit(face_n) if np.any(modes & c.FLAT) else None
    unit = c.unit(normals)
    end = clock()
    reference = c.build(base, time=t)
    for x, y in zip((v, faces, unit, ids, table, modes, flat),
                    (*reference, reference.modes, reference.flat_normals), strict=True):
        if not np.array_equal(x, y):
            raise AssertionError("Review the diagnostic against build()")
    # Count winners per worker for the production schedule(static,4).
    *_, owners = c.camera_pass(reference, base._document["camera"], *SIZE, "native")
    hits = (owners.reshape(SIZE[::-1]) >= 0).sum(axis=1)
    load = np.bincount(np.arange(len(hits))//4 % 8, weights=hits, minlength=8)
    return ([posed-start, packed-posed, crossed-packed, reduced-crossed, end-reduced],
            hits.sum().item(), float(load.max()/load.mean()), corners.nbytes + face_n.nbytes)


def measure(scene):
    doc = json.loads((ROOT/(scene+".json")).read_text())
    base = c.prepare(doc)
    if doc["environment"]["ground"] or not all(o.visible for o in base.instances):
        raise ValueError("This diagnostic assumes all authored objects are visible and no floor")
    sample(base, 0)
    rows, counts, skew, memory = zip(*(sample(base, doc["animation"]["duration"]*i/120)
                                      for i in range(120)), strict=True)
    return dict(stages=["pose", "materials", "gather_cross", "accumulate", "normalize"],
                samples_ns=rows, foreground=counts, peak_over_mean_row_hits=skew,
                corner_and_cross_bytes=max(memory),
                medians_ms=[round(median(col)/1e6, 4) for col in zip(*rows, strict=True)])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    if c.native.threads() != 1:
        p.error("Use one native worker")
    with args.output.open("x") as f:
        json.dump({name: measure(name) for name in ("chess", "castle")}, f, separators=(",", ":"))
        f.write("\n")
