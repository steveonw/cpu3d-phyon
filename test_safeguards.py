"""Step 04A scene boundaries and CI negative controls."""
import json
import unittest
from unittest.mock import patch

import numpy as np

import check_suite
import cpu3d
from scene_records import Visibility


def scene(**kw):
    obj = dict(id="part", shape=dict(type="box"))
    obj.update(kw)
    return dict(objects=[obj])


class InputChecks(unittest.TestCase):
    def test_structure(self):
        for doc in (None, {}, [], dict(objects={}), dict(objects=[None])):
            with self.assertRaisesRegex(ValueError, "objects"):
                cpu3d.prepare(doc)

    def test_material_limits(self):
        for field, lo, hi in (("specular", 0, 2), ("shininess", 1, 256),
                              ("emissive", 0, 10), ("metalness", 0, 1), ("roughness", 0, 1)):
            for value in (lo, hi):
                cpu3d.build(scene(material={field: value}))
            for value in (lo-.01, hi+.01, "1", True, np.inf, np.nan, 10**400):
                with self.subTest(field=field, value=value), self.assertRaisesRegex(
                        ValueError, f"part.material.{field}"):
                    cpu3d.prepare(scene(material={field: value}))
        cpu3d.prepare(scene(material=dict(roughness=None)))

    def test_color(self):
        for color in ("#ffcc55", "00aaBB", "#fc5", [1, .8, .2], [255, 204, 51]):
            cpu3d.build(scene(material=dict(color=color)))
        same = [cpu3d.prepare(scene(material=dict(color=c))).instances[0].material_id
                for c in ("#fc5", "#FFCC55", [255, 204, 85])]
        self.assertEqual(len(set(same)), 1)
        for color in (None, "#ffff", "#aaZZbb", "##ababab", [1, 1], ["1", 1, 1], [1, 1, float("nan")]):
            with self.assertRaisesRegex(ValueError, "material.color"):
                cpu3d.prepare(scene(material=dict(color=color)))

    def test_boolean_fields(self):
        for bad in (1, None, "false"):
            for field in ("flat", "doubleSided", "castShadow"):
                with self.assertRaisesRegex(ValueError, field):
                    cpu3d.prepare(scene(material={field: bad}))
            with self.assertRaisesRegex(ValueError, "visible"):
                cpu3d.prepare(scene(visible=bad))
            with self.assertRaisesRegex(ValueError, "caps"):
                cpu3d.geometry(dict(type="cylinder", caps=bad))

    def test_vectors(self):
        cpu3d.prepare(scene(scale=np.array([1, 2, 3], dtype="f4")))
        for field in ("position", "rotation", "scale"):
            for value in ([], [True, 1, 1], [[], 0, 1], [0, 1, np.inf], "2"):
                with self.assertRaisesRegex(ValueError, field):
                    cpu3d.prepare(scene(**{field: value}))

    def test_dimensions_and_segments(self):
        cpu3d.geometry(dict(type="box", width=.0001, depth=1e6))
        for kind, field, bad in (("box", "width", -1), ("box", "height", 0),
                                 ("box", "depth", 1e6+1), ("cylinder", "radiusBottom", -1),
                                 ("cylinder", "radiusTop", np.nan), ("extrude", "depth", False)):
            with self.assertRaisesRegex(ValueError, field):
                cpu3d.geometry({"type": kind, field: bad})
        for n in (2, 513, 3.5, 3., "3", True):
            with self.assertRaisesRegex(ValueError, "segments"):
                cpu3d.geometry(dict(type="cylinder", segments=n))

    def test_hidden_objects_checked_before_packing(self):
        for shape in (dict(type="unknown"), dict(type="lathe", profile=[[1, 0], [-1, 2]]),
                      dict(type="extrude", shape=[[0, 1], [0, 0]]),
                      dict(type="extrude", shape=[[0, 0], [1, 1], [0, 1e100]])):
            with self.assertRaisesRegex(ValueError, "part.shape"):
                cpu3d.prepare(scene(visible=False, shape=shape))
        with self.assertRaisesRegex(ValueError, "material"):
            cpu3d.prepare(scene(visible=False, material=None))
        hidden = cpu3d.prepare(scene(visible=False))
        self.assertEqual(len(hidden.vertices), 0)
        self.assertIsNone(hidden.instances[0].bounds)

    def test_budget_before_expansion(self):
        with patch.object(cpu3d, "_geometry") as expand:
            for n in (978, 20_001):
                with self.assertRaisesRegex(ValueError, "profile"):
                    cpu3d.prepare(scene(shape=dict(type="lathe", segments=512,
                                                   profile=[[1, 1]]*n)))
            expand.assert_not_called()

    def test_bad_mesh_cannot_enter_cache(self):
        for vertex, idx in ((np.inf, 0), (1e40, 0), (1, -1), (1, 1)):
            mesh = np.full((1, 3), vertex), np.full((1, 3), idx)
            with patch.object(cpu3d, "_geometry", return_value=mesh), self.assertRaisesRegex(
                    ValueError, "part.shape"):
                cpu3d.prepare(scene())


class GeometryAndIdentity(unittest.TestCase):
    def test_cap_orientation_and_apex_slots(self):
        for n in (3, 11, 512):
            for lo, hi in ((1, .5), (0, 1), (1, 0)):
                for caps in (False, True):
                    v, f = cpu3d.geometry(dict(type="cylinder", segments=n, radiusBottom=lo,
                                               radiusTop=hi, caps=caps))
                    a, b, c = v[f].transpose(1, 0, 2)
                    normal = np.cross(b-a, c-a)
                    cap = (a[:, 1] == b[:, 1]) & (b[:, 1] == c[:, 1])
                    self.assertEqual(cap.sum(), caps*n*((lo > 0)+(hi > 0)))
                    self.assertTrue(np.all(normal[cap, 1]*a[cap, 1] > 0))
                    self.assertEqual((~cap).sum(), 2*n)
                    self.assertEqual(np.all(normal == 0, axis=1).sum(), n if 0 in (lo, hi) else 0)

    def test_shared_buffers_are_read_only(self):
        first = cpu3d.prepare(scene())
        after = cpu3d.prepare(first.edit_copy(), previous=first)
        key = first.instances[0].geometry_id
        self.assertIs(first.geometries[key], after.geometries[key])
        for array in (*first.geometries[key], first.vertices, first.faces,
                      first.face_instance, first.local_face):
            with self.assertRaises(ValueError):
                array.flat[0] = 0
        for table in (after.geometries, after.removed):
            with self.assertRaises(TypeError):
                table[key] = None

    def test_edit_copy_isolated(self):
        doc = scene(material=dict(specular=1))
        state = cpu3d.prepare(doc)
        key = state.instances[0].material_id
        for source in (doc, state.document):
            source["objects"][0]["material"]["specular"] = 2
        state.materials[key]["specular"] = 0
        edited = state.edit_copy()
        self.assertEqual(edited["objects"][0]["material"]["specular"], 1)
        self.assertEqual(state.materials[key]["specular"], 1)
        edited["objects"][0]["visible"] = False
        self.assertIn("visibility", cpu3d.prepare(edited, previous=state).instances[0].changes)
        self.assertTrue(state.instances[0].visible)

    def test_json_keeps_integer_and_string_ids(self):
        state = cpu3d.prepare(dict(objects=[scene(id=i)["objects"][0] for i in (1, "1")]))
        vis = Visibility(state, np.array([[0, 12, 12, -1]]))
        rows = json.loads(json.dumps(vis.report_rows()))
        self.assertEqual([(r["id"], r["pixels"]) for r in rows], [(1, 1), ("1", 2)])


class CheckRunner(unittest.TestCase):
    def test_native_skips_fail(self):
        result = unittest.TestResult()
        with self.assertRaises(SystemExit):
            check_suite.check_result(result, 1)
        result.testsRun = 2
        result.addSkip(self, "unexpected")
        for limit in (0, 1, 8):
            with self.assertRaises(SystemExit):
                check_suite.check_result(result, limit)
