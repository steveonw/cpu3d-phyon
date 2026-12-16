"""Desk geometry, dial, material and reference-image controls."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import cpu3d as c
from preview import Preview, _preview_materials
import validation

ROOT = Path(__file__).resolve().parent
DOC = json.loads((ROOT/"desk.json").read_bytes())
REPORT = json.loads((ROOT/"tests/desk/results/desk.json").read_bytes())
SIZE = (960, 540)


def sweep(**fields):
    return dict({"type": "sweep", "shape": {"type": "roundedRect", "segments": 2},
                 "path": [[0, 0, 0], [0, 1, 0], [0, 2, 0]]}, **fields)


def moving(spin, **fields):
    return dict(objects=[dict(id="part", shape=dict(type="box"), position=[2, 0, 0],
                              animation=dict(spin=spin, **fields))])


def digest(a):
    return sha256(a.tobytes()).hexdigest()


class Desk(unittest.TestCase):
    def test_original_scene_and_ranges(self):
        self.assertEqual(sha256((ROOT/"desk.json").read_bytes()).hexdigest(), REPORT["scene_sha256"])
        r = c.prepare(DOC)
        self.assertEqual((len(r.instances), len(r.vertices), len(r.faces)), (49, 18325, 28308))
        self.assertEqual((len(r.geometries), len(r.materials)), (47, 35))
        self.assertEqual(r.motion_slots, (19, 20))
        for slot, start in ((29, 20032), (30, 20368)):
            obj = r.instances[slot]
            self.assertEqual(obj.face_range, (start, start+336))
            self.assertEqual(r.source(start+335), (obj.object_id, 335))
            points = r.vertices[slice(*obj.vertex_range)]
            self.assertEqual(len(points), 226)
            np.testing.assert_array_equal(obj.bounds, [points.min(0), points.max(0)])

    def test_transported_profile(self):
        for o in DOC["objects"][29:31]:
            path = np.asarray(o["shape"]["path"])
            v, f = c.geometry(o["shape"])
            rims = v[:168].reshape(6, 28, 3)
            np.testing.assert_allclose(rims.mean(1), path, atol=1e-15)
            chords = np.vstack((path[1]-path[0], path[2:]-path[:-2], path[-1]-path[-2]))
            distances = ((rims-path[:, None])*chords[:, None]).sum(2)
            np.testing.assert_allclose(distances, 0, atol=1e-15)
            np.testing.assert_array_equal(v[168:196], rims[0])
            np.testing.assert_array_equal(v[197:225], rims[-1])
            np.testing.assert_array_equal(f[[0, 280, 308]], [[0, 1, 28], [196, 169, 168], [225, 197, 198]])
            a, b, d = v[f].transpose(1, 0, 2)
            self.assertGreater((a*np.cross(b, d)).sum(), 0)

    def test_twist_taper_and_no_caps(self):
        line = {"type": "line", "steps": 2}
        shape = sweep(path=line, shape=dict(type="circle", points=4), caps=False,
                      twist=90, scaleEnd=.5)
        v, f = c.geometry(shape)
        self.assertEqual((len(v), len(f)), (12, 16))
        np.testing.assert_allclose(v[0], [.5, 0, 0])
        np.testing.assert_allclose(v[8], [0, 1, -.25], atol=1e-15)
        np.testing.assert_array_equal(f[0], [0, 4, 1])
        for profile, n in ((dict(type="star", points=5), 10), ([[0, 1], [-1, 0], [1, 0]], 3)):
            v, f = c.geometry(sweep(shape=profile))
            self.assertEqual((len(v), len(f)), (5*n+2, 6*n))

    def test_bad_paths_and_frames(self):
        for path in ([], [[0, 0, 0]], [[0, 0, 0], [0, 0, 0]], [[0, 0, 0], [1, 0, 0], [0, 0, 0]],
                     [[0, 0, 0], [0, 1, 0], [1, 0, 0]], [[0, 0, 0], [np.inf, 1, 2]],
                     dict(type="line", steps=0), dict(type="helix", turns=0), [[1, 2], [3, 4]]):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "path"):
                c.geometry(sweep(path=path))
        for kw in (dict(closed=1), dict(caps=1), dict(scaleEnd=-1), dict(twist=np.nan),
                   dict(shape=dict(type="star", points=1)), dict(shape=dict(type="circle", points=513)),
                   dict(shape=dict(type="roundedRect", segments=65)), dict(pathh=[])):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                c.geometry(sweep(**kw))

    def test_budget_before_allocation(self):
        large = sweep(shape=dict(type="circle", points=512), path=dict(type="line", steps=1000))
        nested = dict(type="radial", shape=sweep(shape=dict(type="star", points=512)), count=200)
        with patch.object(c, "_sweep", side_effect=AssertionError("unexpected allocation")):
            for shape in large, nested:
                with self.assertRaisesRegex(ValueError, "expansion limit"):
                    c.geometry(shape)

    def test_first_tick_and_backwards(self):
        start = c.prepare(DOC)
        before = c.prepare(start, time=1.999)
        self.assertIs(before.vertices, start.vertices)
        tick = c.prepare(before, time=2)
        self.assertIs(tick.vertices, c.prepare(tick, time=2.001).vertices)
        np.testing.assert_array_equal(c.prepare(tick, time=0).vertices, start.vertices)
        changed = [o.object_id for o in tick.instances if "transform" in o.changes]
        self.assertEqual(changed, ["obj_20", "obj_21"])
        pivot = np.array([.4, .85, .02])
        axis = c.rotation([0, 45, 0])
        for slot, center in ((19, np.array([.59, .815, .009])), (20, pivot)):
            block = slice(*start.instances[slot].vertex_range)
            expected = (start.vertices[block]-center) @ axis.T + center
            np.testing.assert_allclose(tick.vertices[block], expected, atol=1e-14)

    def test_signed_and_default_spins(self):
        for spec, time, yaw in (({}, 1, 90), (dict(speed=-30), 1, -30),
                                (dict(speed=30, step=2), -.1, -60), (dict(speed=0), 9, 0)):
            doc = moving(spec)
            v = c.prepare(doc, time=time).vertices
            expected = c.geometry(dict(type="box"))[0] @ c.rotation([0, yaw, 0]).T + [2, 0, 0]
            np.testing.assert_allclose(v, expected, atol=1e-14)

    def test_local_spin_swing_scale_orbit_and_bob(self):
        doc = moving(dict(axis=[0, 0, 2], speed=45), swing=dict(period=4, amplitude=30),
                     orbit=dict(speed=15), bob=dict(period=4, amplitude=2))
        doc["objects"][0]["scale"] = [1, 2, 3]
        local = c.geometry(dict(type="box"))[0]
        local = local @ c.rotation([0, 30, 0]).T @ c.rotation([0, 0, 45]).T
        expected = (local*[1, 2, 3]+[2, 0, 0]) @ c.rotation([0, 15, 0]).T + [0, 2, 0]
        np.testing.assert_allclose(c.prepare(doc, time=1).vertices, expected, atol=1e-14)

    def test_pivot_before_orbit(self):
        doc = moving(dict(axis=[0, 0, 1], pivot=[1, 0, 0]), orbit=dict(speed=90))
        r = c.prepare(doc, time=1)
        np.testing.assert_allclose(r.vertices.mean(0), [0, 1, -1], atol=1e-14)
        self.assertEqual(r.instances[0].position, (2, 0, 0))

    def test_spin_validation_and_recovery(self):
        for value in (None, [], dict(axis=[0, 0, 0]), dict(speed=True), dict(speed=100001),
                      dict(step=0), dict(step=3601), dict(pivot=[0, 0]), dict(pivot=[0, None, 0])):
            doc = moving(value)
            doc["objects"][0]["visible"] = False
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, r"part\.animation\.spin"):
                c.prepare(doc)
        base = c.prepare(moving(dict(step=.001)))
        with self.assertRaisesRegex(ValueError, "time too large"):
            c.prepare(base, time=1e308)
        np.testing.assert_array_equal(c.prepare(base, time=1).vertices, c.prepare(moving({}), time=1).vertices)

    def test_pattern_mean_and_authored_color(self):
        r = c.prepare(DOC)
        before = r.document
        materials = _preview_materials(r, ROOT)
        self.assertEqual(materials[r.instances[29].material_id]["color"], "#5f3218")
        self.assertEqual(c.pattern_color(dict(colors=["#fff", "#000", "#f00"])), "#808080")
        self.assertEqual(c.pattern_color(dict(colors=["#fff", "#000", "#0ff"])), "#808080")
        np.testing.assert_allclose(c.build(r)[4][29, :3], c.rgb("#5f3218"))
        self.assertEqual(before, r.document)

    def test_pattern_validation(self):
        base = dict(type="leather", colors=["#123", "#456"])
        for field, value in (("type", "other"), ("scale", 0), ("bump", 3), ("colors", ["#fff"]),
                             ("colors", ["#fff", "#aaa", "bad"]), ("colors", ["#123"]*4), ("scle", 1)):
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, "pattern"):
                validation.material(dict(pattern=dict(base, **{field: value})), "part.material")
        for kind in validation.PATTERNS:
            validation.material(dict(pattern=dict(base, type=kind)), "part.material")

    def test_pattern_priority_preserves_path_checks(self):
        doc = deepcopy(DOC)
        mat = doc["objects"][29]["material"]
        mat["texture"] = "examples/textures/screen.png"
        r = c.prepare(doc)
        self.assertEqual(_preview_materials(r, ROOT)[r.instances[29].material_id]["color"], "#5f3218")
        mat["texture"] = "../escape.png"
        with self.assertRaisesRegex(ValueError, "texture"):
            _preview_materials(c.prepare(doc), ROOT)

    def test_all_camera_keys_and_visible_parts(self):
        r = c.prepare(DOC)
        for sample in REPORT["samples"]:
            if sample["view"].startswith(("pose", "boundary")):
                self.assertEqual(c.camera_at(r, sample["time"]), sample["camera"])
        self.assertEqual(REPORT["views"], 166)
        self.assertEqual({o["id"] for o in REPORT["objects"] if not o["visible_views"]},
                         {"obj_17", "obj_19"})


@unittest.skipUnless(c.native.threads(), "native preview required")
class DeskDraw(unittest.TestCase):
    def test_saved_views_and_seeks(self):
        player = Preview(DOC, *SIZE)
        images = {"yaw0": "desk", "dial": "desk-dial", "left": "desk-strap"}
        for row in REPORT["samples"]:
            name = row["view"]
            if name not in images and name not in ("pose0", "pose30", "pose60", "pose90", "pose120",
                                                    "pose121", "boundary0", "boundary1", "boundary2", "boundary3"):
                continue
            rgb, vis = player.frame_with_ids(row["camera"], time=row["time"])
            self.assertEqual(digest(rgb), row["sha256"]["rgb"])
            self.assertEqual(digest(vis.faces), row["sha256"]["faces"])
            self.assertEqual(digest(player.depth), row["sha256"]["depth"])
            if name in images:
                with Image.open(ROOT/"docs"/(images[name]+".png")) as saved:
                    np.testing.assert_array_equal(rgb, np.asarray(saved))

    def test_fixed_tick_and_pattern_controls(self):
        p = Preview(DOC, *SIZE)
        controls = REPORT["controls"]
        for row in controls["ticks"]:
            rgb, vis = p.frame_with_ids(controls["camera"], time=row["time"])
            self.assertEqual([digest(a) for a in (rgb, p.depth, vis.faces)],
                             [row[k] for k in ("rgb", "depth", "faces")])
        doc = deepcopy(DOC)
        for o in doc["objects"]:
            o["material"].pop("pattern", None)
        plain = Preview(doc, *SIZE)
        a, va = plain.frame_with_ids()
        b, vb = p.frame_with_ids()
        self.assertEqual(digest(a), controls["plain_rgb"])
        self.assertEqual(np.any(a != b, axis=2).sum(), controls["changed_pixels"])
        np.testing.assert_array_equal(plain.depth, p.depth)
        np.testing.assert_array_equal(va.faces, vb.faces)

    def test_internal_lens_elements(self):
        for key, row in REPORT["controls"]["isolated"].items():
            part = next(o for o in DOC["objects"] if o["id"] == key)
            player = Preview(dict(DOC, objects=[part]), *SIZE)
            rgb, vis = player.frame_with_ids(REPORT["controls"]["lens_camera"])
            self.assertEqual(digest(rgb), row["rgb"])
            self.assertEqual(digest(player.depth), row["depth"])
            self.assertEqual((vis.faces >= 0).sum(), row["pixels"])

    def test_orbit_optimization_excludes_spin(self):
        doc = moving(dict(step=2), orbit=dict(speed=30))
        doc["objects"].append(dict(doc["objects"][0], id="b", position=[-2, 0, 0]))
        p = Preview(doc, 320, 180)
        self.assertIsNone(p._plan)
        self.assertFalse(p._batches)
        for t in (2, 4, 2, 0):
            np.testing.assert_array_equal(p.frame(time=t), Preview(doc, 320, 180, time=t).frame())

    def test_retained_mesh(self):
        view = c.AnimatedView(DOC, 320, 180, backend="native")
        for t in (0, 1.999, 2, 2.001, 14, 16, 2):
            mesh = view.mesh_at(t)
            fresh = c.build(DOC, time=t)
            for a, b in zip(mesh, fresh, strict=True):
                np.testing.assert_array_equal(a, b)


if __name__ == "__main__":
    unittest.main()
