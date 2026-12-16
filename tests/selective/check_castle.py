"""Project upstream Castle meshes at time zero. No Python Castle loader or lighting required."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
import cpu3d
import preview
from scene_records import SceneRecords


def audit(root):
    raw = (root/"examples/castle.json").read_bytes()
    if sha256(raw).hexdigest() != "8ac09cd3115395680357ff57b503320c166b891968520237905bcc98585d7758":
        raise ValueError("Use alparn/cpu3d 122de8a")
    doc = json.loads(raw)
    meshes = json.loads(subprocess.check_output(["node", HERE/"castle.mjs", root]))
    vertices, faces, ranges = [], [], []
    counts = Counter()
    nv = nf = 0
    for obj, mesh in zip(doc["objects"], meshes, strict=True):
        if mesh["id"] != obj["id"]:
            raise ValueError("Upstream order changed")
        shape = obj["shape"]
        kind = shape["type"]
        counts[kind] += 1
        v = np.array(mesh["v"]).reshape(-1, 3)
        f = np.array(mesh["f"]).reshape(-1, 3)
        model = np.array(mesh["model"]).reshape(4, 4).T
        vertices.append(v @ model[:3, :3].T + model[:3, 3])
        faces.append(f + nv)
        ranges.append((nv, nf, nf+len(f)))
        nv += len(v)
        nf += len(f)
        if kind not in ("cylinder", "cone"):
            continue
        if kind == "cone":
            # Probe the existing cylinder recipe without enabling cone loading.
            shape = dict(type="cylinder", radiusBottom=shape["radius"], radiusTop=0,
                         height=shape["height"], segments=shape["segments"])
        pv, pf = cpu3d.geometry(shape)
        if len(f) != len(pf):
            raise ValueError(f"Face count at {obj['id']}")
        a, b, c = pv[pf].transpose(1, 0, 2)
        normal = np.cross(b-a, c-a)
        caps = (a[:, 1] == b[:, 1]) & (a[:, 1] == c[:, 1])
        if not np.all(normal[caps, 1]*a[caps, 1] > 0):
            raise ValueError(f"Inward cap at {obj['id']}")
        counts["outward_caps"] += int(caps.sum())
        if kind == "cone":
            counts["zero_area_cone_faces"] += int(np.all(normal == 0, axis=1).sum())
    v, f = np.vstack(vertices), np.vstack(faces)
    # Use the actual native projector with neutral test colors. Only compare
    # submitted face numbers and inverse depths. There is no Python scene here.
    neutral = (v, f, np.zeros((nv, 11)), ranges, {})
    with (patch.object(preview, "_prepare", return_value=neutral),
          patch.object(SceneRecords, "face_modes", return_value=np.zeros(nf, "u1"))):
        p = preview.Preview(dict(doc, objects=[], environment=dict(ground=False, fog=None)), 960, 540)
    saved, summary = None, {}
    for distance in (29, 20, 10):
        straddling = []
        for i in range(36):
            cam = dict(doc["camera"], yaw=doc["camera"]["yaw"]+10*i, distance=distance)
            _, vis = p.frame_with_ids(cam)
            ref = cpu3d.camera_pass((v, f), cam, 960, 540, "native")
            np.testing.assert_array_equal(p.depth.ravel(), ref[3])
            np.testing.assert_array_equal(vis.faces.ravel(), ref[4])
            buf = p._buffer
            a, b, c = buf.codes[f].T
            direct = int(((a | b | c) == 0).sum())
            reject = int(((a & b & c) != 0).sum())
            straddling.append(nf-direct-reject)
            if saved is None:
                inside = int((np.bitwise_or.reduceat(buf.codes, buf.starts) == 0).sum())
                outside = int((np.bitwise_and.reduceat(buf.codes, buf.starts) != 0).sum())
                saved = dict(direct=direct, rejected=reject, crossing=straddling[0],
                             inside_objects=inside, outside_objects=outside,
                             mixed_objects=len(ranges)-inside-outside)
        summary[distance] = dict(views=len(straddling), minimum=min(straddling),
                                 median=float(np.median(straddling)), maximum=max(straddling))
    return dict(objects=len(ranges), vertices=nv, triangles=nf, geometry=counts,
                saved=saved, crossing_faces=summary, depth_and_face_mismatches=0)


if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1])), indent=2))
