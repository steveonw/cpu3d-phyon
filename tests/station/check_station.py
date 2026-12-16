"""Check the unmodified Station scene against pinned CPU3D fast and fresh shaded frames."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

from station import HERE, ROOT, SIZE, Preview, cameras, original
from check_castle import PIN, cpu3d, digest
sys.path.insert(0, str(HERE.parent / "motion"))
from check_motion_scenes import equal, nearby, times, verify_pose
from preview import _normals


def views(root, doc):
    camera = doc["camera"]
    rows = [dict(camera, name=f"yaw{i}", yaw=(camera["yaw"]+10*i) % 360)
            for i in range(36)]
    timeline = times(doc)
    rows.extend(dict(cam, name=f"pose{i}", time=t) for i, (t, cam) in
                enumerate(zip(timeline, cameras(root, timeline), strict=True)))
    return rows


def topology(base, doc, data):
    counts = len(base.instances), len(base.vertices), len(base.faces)
    equal("Station counts", counts, (37, 11313, 18876))
    for obj, item, source in zip(base.instances, data, doc["objects"], strict=True):
        key = obj.object_id
        equal("source ID", key, item["id"])
        for field in ("positions", "indices", "normals"):
            item[field] = np.array(item[field]).reshape(-1, 3)
        item["flat"] = source["material"].get("flat", False)
        local, faces = base.geometries[obj.geometry_id]
        expected = item["positions"]
        if key == "obj_2":
            # The spine cap centers average a 20-point ring. Libraries differ
            # in the last bits of trig functions, leaving near-zero residuals.
            mask = np.ones(local.shape, bool)
            mask[[60, 81], 0] = False
            equal("spine rim", local[mask], expected[mask])
            nearby("spine cap x", local[~mask], expected[~mask], 1e-15)
        else:
            equal(key+" local positions", local, expected)
        equal(key+" ordered indices", faces, item["indices"])
        equal(key+" smooth normals", _normals(local, faces), item["normals"])
        first, end = obj.face_range
        equal(key+" draw faces", base.faces[first:end], faces + obj.vertex_range[0])
        for j in range(end-first):
            equal("face mapping", base.source(first+j), (key, j))
    return dict(objects=counts[0], vertices=counts[1], faces=counts[2],
                shared_recipes=len(base.geometries), materials=len(base.materials),
                indices_sha256=digest(base.faces.astype("<i4")),
                cap_x_atol=1e-15, world_atol=1e-12, normal_atol=1e-10)


def verify(root, folder, still):
    doc = original(root)
    requests = views(root, doc)
    subprocess.run(["node", HERE.parent/"castle/reference.mjs", root, folder],
                   input=json.dumps(dict(example="station", motion=True, views=requests)),
                   text=True, check=True)
    data = json.loads((folder/"meshes.json").read_text())
    base = cpu3d.prepare(doc)
    result = topology(base, doc, data)
    player = Preview(base, *SIZE)
    playback = cpu3d.AnimatedView(base, *SIZE, backend="native")
    if playback._plan is None:
        raise AssertionError("Rebuild the native playback kernel")
    matrices = {o["id"]: o["matrix"] for o in data}
    slots = np.r_[base.face_instance, len(base.instances)]
    rows = []
    for request in requests:
        name, time = request["name"], request.get("time", 0)
        cam = {k: request[k] for k in doc["camera"]}
        if "time" in request:
            matrices = json.loads((folder/(name+".json")).read_text())
        rgb, vis = player.frame_with_ids(cam, time=time)
        verify_pose(player, data, matrices)
        raw = np.fromfile(folder/(name+".rgba"), "u1").reshape(*SIZE[::-1], 4)
        z = np.fromfile(folder/(name+".depth"), "<f4").reshape(SIZE[::-1])
        face = np.fromfile(folder/(name+".faces"), "<i4").reshape(SIZE[::-1])
        equal(name+" RGB", rgb, raw[:, :, :3])
        equal(name+" depth", player.depth, z)
        equal(name+" faces", vis.faces, face)
        count = np.bincount(slots[face.ravel()], minlength=len(base.instances)+1)[:-1]
        equal(name+" visibility", [r["pixels"] for r in vis.report_rows()], count)
        row = dict(view=name, time=time, camera=cam, pixels=count.tolist(),
                   sha256=dict(rgb=digest(rgb), depth=digest(z), faces=digest(face)))
        if name == "yaw0":
            if still:
                Image.fromarray(rgb).save(still)
            else:
                with Image.open(ROOT/"docs/station.png") as saved:
                    equal("saved preview", rgb, np.asarray(saved))
        if "time" in request:
            mesh = playback.mesh_at(time)
            fresh = cpu3d.build(base, time=time)
            for j, label in enumerate(("vertices", "indices", "normals", "material IDs", "materials")):
                equal(name+" "+label, mesh[j], fresh[j])
            equal(name+" modes", mesh.modes, fresh.modes)
            equal(name+" flat normals", mesh.flat_normals, fresh.flat_normals)
            equal(name+" sampled preview", player.records.vertices, fresh[0])
            if name in ("pose0", "pose30", "pose60", "pose90", "pose120", "pose121"):
                reference = cpu3d.render(fresh, cam, doc["environment"], *SIZE, backend="native")
                image, shaded = playback.frame_with_ids(time, cam)
                equal(name+" shaded RGB", image, reference)
                equal(name+" shaded owners", shaded.faces, face)
                row["sha256"]["shaded"] = digest(np.asarray(image))
        rows.append(row)
    pixels = np.array([row["pixels"] for row in rows])
    objects = [dict(id=obj.object_id, name=doc["objects"][i]["name"],
                    visible_views=int(np.count_nonzero(pixels[:, i])),
                    max_pixels=int(pixels[:, i].max()))
               for i, obj in enumerate(base.instances)]
    return dict(upstream=PIN, scene_sha256=sha256((ROOT/"station.json").read_bytes()).hexdigest(),
                size=SIZE, geometry=result, views=len(rows), pixel_positions=len(rows)*SIZE[0]*SIZE[1],
                objects=objects, samples=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--workers", required=True, type=int, choices=(1, 8))
    parser.add_argument("--output", type=Path, help="Write the report and preview to a new folder")
    args = parser.parse_args()
    if args.workers != cpu3d.native.threads():
        parser.error("Build with OpenMP and match OMP_NUM_THREADS to --workers")
    if args.output:
        args.output.mkdir(parents=True)
    with TemporaryDirectory() as tmp:
        report = verify(args.upstream, Path(tmp), args.output/"station.png" if args.output else None)
    text = json.dumps(report, indent=2)+"\n"
    if args.output:
        (args.output/"station.json").write_text(text)
    elif text != (HERE/"results/station.json").read_text():
        raise AssertionError("Evidence changed. Use --output to inspect the new report")
    print(report["views"], "matched views,", report["pixel_positions"], "pixel positions")
