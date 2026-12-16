"""Castle geometry and saved time-zero masks. These checks run without Node."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

import numpy as np
from PIL import Image

import cpu3d
from preview import Preview
from scene_records import Visibility

ROOT = Path(__file__).resolve().parent
LAB = ROOT/"tests/castle"
RESULTS = json.loads((LAB/"results.json").read_text())
FLAGS = ("obj_61", "obj_66", "obj_71", "obj_76")


class Primitives(unittest.TestCase):
    def test_plane_origin_and_normal(self):
        v, f = cpu3d.geometry(dict(type="plane", width=6, depth=10))
        np.testing.assert_array_equal(v, [[-3, 0, -5], [3, 0, -5], [-3, 0, 5], [3, 0, 5]])
        np.testing.assert_array_equal(f, [[0, 2, 1], [1, 2, 3]])
        a, b, c = v[f].transpose(1, 0, 2)
        np.testing.assert_array_equal(np.cross(b-a, c-a), [[0, 60, 0]]*2)
        v, _ = cpu3d.geometry(dict(type="plane"))
        np.testing.assert_array_equal(np.ptp(v, axis=0), [1, 0, 1])

    def test_cone_sides_base_and_apex(self):
        self.assertEqual(len(cpu3d.geometry(dict(type="cone"))[1]), 96)
        for n in (3, 11, 28, 512):
            v, f = cpu3d.geometry(dict(type="cone", radius=2, height=6, segments=n))
            self.assertEqual(len(v), 3*n+1)
            self.assertEqual(len(f), 3*n)
            np.testing.assert_array_equal(v[n:2*n], np.tile([0, 3, 0], (n, 1)))
            np.testing.assert_array_equal(f[2*n:, 0], np.full(n, 3*n))
            a, b, c = v[f].transpose(1, 0, 2)
            normal = np.cross(b-a, c-a)
            self.assertTrue(np.all(normal[:2*n:2, 1] > 0))
            self.assertTrue(np.all(normal[1:2*n:2] == 0))
            self.assertTrue(np.all(normal[2*n:, 1] < 0))

    def test_segment_and_size_limits(self):
        for kind, field, value in (("plane", "width", 0), ("plane", "depth", -1),
                                   ("plane", "depth", float("inf")), ("cone", "radius", 0),
                                   ("cone", "height", True), ("cone", "segments", 2),
                                   ("cone", "segments", 3.5), ("cone", "segments", 513)):
            with self.subTest(kind=kind, field=field, value=value):
                with self.assertRaisesRegex(ValueError, field):
                    cpu3d.geometry({"type": kind, field: value})

    def test_cylinder_cap_first_corner(self):
        v, _ = cpu3d.geometry(dict(type="cylinder", segments=28, height=2.6))
        np.testing.assert_array_equal(v[-29:, 1], np.full(29, 1.3))
        _, f = cpu3d.geometry(dict(type="cylinder", segments=4))
        np.testing.assert_array_equal(f[[8, 11, 12, 15]],
                                      [[12, 8, 9], [12, 11, 8], [17, 14, 13], [17, 13, 16]])

    def test_extruded_wall_and_cap_order(self):
        pts = [[0, 0], [.8, .22], [0, .45]]
        for loop in (pts, pts[::-1]):
            v, f = cpu3d.geometry(dict(type="extrude", shape=loop, depth=.03))
            np.testing.assert_array_equal(f, [[0, 1, 2], [0, 2, 3], [4, 5, 6], [4, 6, 7],
                                              [8, 9, 10], [8, 10, 11], [14, 12, 13], [17, 16, 15]])
            np.testing.assert_array_equal(v[12:, 2], [.015]*3+[-.015]*3)

    def test_phase_before_scale_and_edit_tracking(self):
        obj = dict(id="flag", shape=dict(type="plane"), scale=[2, 3, 4],
                   animation=dict(swing=dict(amplitude=90, phase=.25, axis=[0, 2, 0])))
        first = cpu3d.prepare(dict(objects=[obj]))
        np.testing.assert_allclose(first.vertices[0], [-1, 0, 2], atol=1e-12)
        edited = first.edit_copy()
        edited["objects"][0]["animation"]["swing"]["phase"] = 0
        second = cpu3d.prepare(edited, previous=first)
        np.testing.assert_array_equal(second.vertices[0], [-1, 0, -2])
        self.assertEqual(second.instances[0].changes, {"transform"})
        self.assertEqual(second.instances[0].previous_bounds, first.instances[0].bounds)

    def test_invalid_phase_input(self):
        for field, value in (("axis", [0, 0, 0]), ("period", 0), ("amplitude", "15"),
                             ("phase", np.nan), ("pivot", [1, 0, 0])):
            doc = dict(objects=[dict(id="flag", shape=dict(type="plane"),
                                     animation=dict(swing={field: value}))])
            with self.assertRaisesRegex(ValueError, "flag.animation.swing."+field):
                cpu3d.prepare(doc)


class Castle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raw = (ROOT/"castle.json").read_bytes()
        if sha256(raw).hexdigest() != "8ac09cd3115395680357ff57b503320c166b891968520237905bcc98585d7758":
            raise AssertionError("Castle fixture changed")
        cls.doc = json.loads(raw)
        cls.mesh = cpu3d.build(cls.doc)
        cls.rec = cls.mesh.records

    def test_ordered_topology(self):
        rec = self.rec
        self.assertEqual(rec.document, self.doc)
        self.assertEqual((len(rec.instances), len(rec.vertices), len(rec.faces)), (156, 5538, 4703))
        self.assertEqual(len(rec.geometries), 22)
        self.assertEqual(sha256(rec.faces.astype("<i4")).hexdigest(), RESULTS["geometry"]["indices_sha256"])
        for obj in rec.instances:
            start, stop = obj.face_range
            for i in range(start, stop):
                self.assertEqual(rec.source(i), (obj.object_id, i-start))

    def test_apex_slots_survive_packing(self):
        total = 0
        for src, obj in zip(self.doc["objects"], self.rec.instances, strict=True):
            if src["shape"]["type"] != "cone":
                continue
            a, b, c = self.rec.vertices[self.rec.faces[slice(*obj.face_range)]].transpose(1, 0, 2)
            total += int(np.all(np.cross(b-a, c-a) == 0, axis=1).sum())
        self.assertEqual(total, 455)

    def test_four_distinct_starting_orientations(self):
        flags = [o for o in self.rec.instances if o.object_id in FLAGS]
        self.assertEqual(len({o.geometry_id for o in flags}), 1)
        for obj, angle in zip(flags, (-30, -16.11, -33.48, -43.02), strict=True):
            local = self.rec.geometries[obj.geometry_id][0]
            expected = local @ cpu3d.rotation([0, angle, 0]).T + obj.position
            np.testing.assert_allclose(self.rec.vertices[slice(*obj.vertex_range)], expected,
                                       rtol=0, atol=8e-5)

    def check_view(self, depth, vis):
        saved = RESULTS["saved"]
        self.assertEqual(sha256(depth.astype("<f4")).hexdigest(), saved["depth_sha256"])
        self.assertEqual(sha256(vis.faces.astype("<i4")).hexdigest(), saved["faces_sha256"])
        ids = vis.object_ids()
        for key in (*FLAGS, "obj_82"):
            with Image.open(LAB/"masks"/(key+".png")) as file:
                mask = np.array(file) > 0
            self.assertEqual(sha256(mask.astype("u1")).hexdigest(), saved["masks"][key]["mask_sha256"])
            np.testing.assert_array_equal(ids == key, mask, err_msg=key)

    def test_numpy_camera(self):
        result = cpu3d.camera_pass(self.mesh, self.doc["camera"], 960, 540, "numpy")
        self.check_view(result[3], Visibility(self.rec, result[4].reshape(540, 960)))

    @unittest.skipUnless(cpu3d.native.threads(), "Requires native Castle preview")
    def test_native_preview_and_individual_removal(self):
        view = Preview(self.rec, 960, 540)
        image, vis = view.frame_with_ids()
        self.check_view(view.depth, vis)
        result = cpu3d.camera_pass(self.mesh, self.doc["camera"], 960, 540, "native")
        np.testing.assert_array_equal(vis.faces.ravel(), result[4])
        np.testing.assert_array_equal(view.depth.ravel(), result[3])
        before = vis.object_ids()
        for key in (*FLAGS, "obj_82"):
            edit = self.rec.edit_copy()
            next(o for o in edit["objects"] if o["id"] == key)["visible"] = False
            changed = cpu3d.prepare(edit, previous=self.rec)
            rgb, now = Preview(changed, 960, 540).frame_with_ids()
            np.testing.assert_array_equal(before != now.object_ids(), before == key)
            np.testing.assert_array_equal(np.any(image != rgb, axis=2), before == key)


if __name__ == "__main__":
    unittest.main()
