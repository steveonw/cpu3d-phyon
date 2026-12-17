"""Shared checks for gallery geometry, animated poses and native playback."""
from hashlib import sha256
import json
import subprocess

import numpy as np
from PIL import Image

from check_castle import PIN, ROOT, SIZE, Preview, cpu3d, digest
from check_motion_scenes import equal, nearby, verify_pose


def topology(base, doc, data, expected_counts, cap_override, cap_label, normal_atol, position_atol):
    counts = len(base.instances), len(base.vertices), len(base.faces)
    equal("scene counts", counts, expected_counts)
    materials = base.materials
    ids = cpu3d.build(base)[3]
    for slot, (obj, item, source) in enumerate(zip(base.instances, data, doc["objects"], strict=True)):
        key = obj.object_id
        equal("source ID", key, item["id"])
        for field in ("positions", "indices", "normals"):
            item[field] = np.array(item[field]).reshape(-1, 3)
        item["flat"] = source["material"].get("flat", False)
        local, faces = base.geometries[obj.geometry_id]
        expected = item["positions"]
        cap = cap_override(source)
        if cap:
            # Averaging a ring leaves tiny residuals from platform trig functions.
            centers, axis = cap
            mask = np.ones(local.shape, bool)
            mask[centers, axis] = False
            equal(key+" rim", local[mask], expected[mask])
            nearby(key+" cap center", local[~mask], expected[~mask], 1e-15)
        elif position_atol:
            nearby(key+" local positions", local, expected, position_atol)
        else:
            equal(key+" local positions", local, expected)
        equal(key+" ordered indices", faces, item["indices"])
        nearby(key+" smooth normals", base.local_normals(obj.geometry_id), item["normals"], normal_atol.get(key, 0))
        first, end = obj.face_range
        if materials[obj.material_id] != source["material"] or not np.all(ids[first:end] == slot):
            raise AssertionError(key+" material or face assignment mismatch")
        equal(key+" draw faces", base.faces[first:end], faces + obj.vertex_range[0])
        for j in range(end-first):
            equal("face mapping", base.source(first+j), (key, j))
    return dict(objects=counts[0], vertices=counts[1], faces=counts[2],
                shared_recipes=len(base.geometries), materials=len(base.materials),
                indices_sha256=digest(base.faces.astype("<i4")),
                **{cap_label: position_atol or 1e-15}, world_atol=1e-12, normal_atol=1e-10)


def verify_scene(root, folder, example, doc, requests, expected_counts, cap_override,
                 stills, output, *, cap_label, camera_path=False, inspect=None, albedo=(), normal_atol=None,
                 position_atol=0, compare_frame=None):
    subprocess.run(["node", ROOT/"tests/castle/reference.mjs", root, folder],
                   input=json.dumps(dict(example=example, motion=True, views=requests,
                                         path=camera_path, albedo=albedo)),
                   text=True, check=True)
    data = json.loads((folder/"meshes.json").read_text())
    base = cpu3d.prepare(doc)
    result = topology(base, doc, data, expected_counts, cap_override, cap_label, normal_atol or {}, position_atol)
    player = Preview(base, *SIZE)
    playback = cpu3d.AnimatedView(base, *SIZE, backend="native")
    if playback._plan is None:
        raise AssertionError("Rebuild the native playback kernel")
    matrices = {o["id"]: o["matrix"] for o in data}
    slots = np.r_[base.face_instance, len(base.instances)]
    rows = []
    wind = None
    for request in requests:
        name, time = request["name"], request.get("time", 0)
        if "time" in request and not request.get("fixed"):
            cam = cpu3d.camera_at(base, time)
        else:
            cam = {k: request[k] for k in doc["camera"]}
        if camera_path:
            expected = json.loads((folder/(name+".camera")).read_text())
        else:
            expected = {k: request[k] for k in doc["camera"]}
        if cam != expected:
            raise AssertionError(f"{name} camera mismatch")
        if "time" in request:
            matrices = json.loads((folder/(name+".json")).read_text())
        rgb, vis = player.frame_with_ids(cam, time=time)
        if example == "seagrass" and ("time" in request or wind is None):
            wind = np.fromfile(folder/(name+".wind"), "<f8").reshape(-1, 3)
        verify_pose(player, data, matrices, wind)
        raw = np.fromfile(folder/(name+".rgba"), "u1").reshape(*SIZE[::-1], 4)
        z = np.fromfile(folder/(name+".depth"), "<f4").reshape(SIZE[::-1])
        face = np.fromfile(folder/(name+".faces"), "<i4").reshape(SIZE[::-1])
        equal(name+" faces", vis.faces, face)
        if compare_frame:
            compare_frame(name, base, face, rgb, raw[:, :, :3], player.depth, z)
        else:
            equal(name+" RGB", rgb, raw[:, :, :3])
            equal(name+" depth", player.depth, z)
        count = np.bincount(slots[face.ravel()], minlength=len(base.instances)+1)[:-1]
        equal(name+" visibility", [r["pixels"] for r in vis.report_rows()], count)
        row = dict(view=name, time=time, camera=expected, pixels=count.tolist(),
                   sha256=dict(rgb=digest(rgb), depth=digest(z), faces=digest(face)))
        if compare_frame:
            row["sha256"].update(depth=digest(player.depth), js_depth=digest(z),
                                 js_rgb=digest(raw[:, :, :3]))
        if inspect:
            inspect(row, base, face)
        if name in stills:
            filename = stills[name]
            if output:
                Image.fromarray(rgb).save(output/filename)
            else:
                with Image.open(ROOT/"docs"/filename) as saved:
                    equal(name+" saved preview", rgb, np.asarray(saved))
        if "time" in request:
            mesh = playback.mesh_at(time)
            fresh = cpu3d.build(base, time=time)
            for j, label in enumerate(("vertices", "indices", "normals", "material IDs", "materials")):
                equal(name+" "+label, mesh[j], fresh[j])
            equal(name+" modes", mesh.modes, fresh.modes)
            equal(name+" flat normals", mesh.flat_normals, fresh.flat_normals)
            equal(name+" sampled preview", player.records.vertices, fresh[0][:len(base.vertices)])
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
    return dict(upstream=PIN, scene_sha256=sha256((ROOT/(example+".json")).read_bytes()).hexdigest(),
                size=SIZE, geometry=result, views=len(rows), pixel_positions=len(rows)*SIZE[0]*SIZE[1],
                objects=objects, samples=rows)


def encode(report):
    """Keep the GitHub evidence small and put each view on a single line."""
    fields = []
    for name, value in report.items():
        if name in ("objects", "samples"):
            lines = (json.dumps(row, separators=(",", ":")) for row in value)
            content = "[\n    " + ",\n    ".join(lines) + "\n  ]"
        else:
            content = json.dumps(value)
        fields.append(json.dumps(name)+": "+content)
    return "{\n  " + ",\n  ".join(fields) + "\n}\n"
