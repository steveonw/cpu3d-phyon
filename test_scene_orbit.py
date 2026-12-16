"""Step 06. World-space object motion at a stationary camera."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

import numpy as np

import cpu3d
from preview import Preview
from shadow_cache import ShadowCache

ROOT = Path(__file__).resolve().parent
LAB = ROOT/"tests/motion"
DOC = json.loads((ROOT/"chess.json").read_text())


def box(**spec):
    obj = deepcopy(DOC["objects"][0])
    obj.update(position=[2, 3, 4], animation=dict(orbit=spec))
    return dict(objects=[obj])


class OrbitRecords(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = cpu3d.prepare(DOC)

    def test_table_stays_fixed(self):
        base = self.base
        self.assertEqual((len(base.motion_slots), base.swing_slots), (108, ()))
        fixed, = (obj for i, obj in enumerate(base.instances) if i not in base.motion_slots)
        self.assertEqual(fixed.object_id, "obj_69")
        sample = cpu3d.prepare(base, time=15)
        r = slice(*fixed.vertex_range)
        np.testing.assert_array_equal(sample.vertices[r], base.vertices[r])
        np.testing.assert_allclose(np.mean(sample.instances[0].bounds, axis=0), [3.5, .1, 3.5])
        self.assertEqual(sample.instances[0].position, (-3.5, .1, 3.5))

    def test_revision_bounds_and_source_order(self):
        old = self.base
        new = cpu3d.prepare(old, time=17)
        for prop in ("face_instance", "faces", "local_face"):
            self.assertIs(getattr(new, prop), getattr(old, prop))
        self.assertFalse(new.vertices.flags.writeable)
        for i, (a, b) in enumerate(zip(old.instances, new.instances)):
            self.assertEqual(a.bounds, b.previous_bounds)
            self.assertEqual(a.revision+(i in old.motion_slots), b.revision)
            self.assertEqual(a.object_id, b.object_id)
            self.assertEqual(a.face_range, b.face_range)
            self.assertEqual(a.geometry_id, b.geometry_id)

    def test_no_drift_and_repeat(self):
        pose = self.base
        for t in (.2, 30, -15, 51, 15, .2, 60):
            pose = cpu3d.prepare(pose, time=t)
            np.testing.assert_array_equal(pose.vertices, cpu3d.prepare(self.base, time=t).vertices)
            self.assertIs(cpu3d.prepare(pose, time=t), pose)
        np.testing.assert_array_equal(pose.vertices, self.base.vertices)

    def test_signed_speed_center_and_axis(self):
        for spec, time, want in [({}, 3, [4, 3, -2]),
                                 (dict(center=[1, 1, 1], axis=[0, 0, 7], speed=-90), 1, [3, 0, 4]),
                                 (dict(speed=90), -1, [-4, 3, 2]),
                                 (dict(speed=0), 11, [2, 3, 4])]:
            obj = cpu3d.prepare(box(**spec), time=time).instances[0]
            np.testing.assert_allclose(np.mean(obj.bounds, axis=0), want, atol=1e-14)

    def test_local_swing_then_scale_then_rotation_then_orbit(self):
        doc = box(speed=90)
        obj = doc["objects"][0]
        obj.update(scale=[2, 3, 4], rotation=[0, 0, 90])
        obj["animation"]["swing"] = dict(axis=[1, 0, 0], amplitude=90, period=4)
        pose = cpu3d.prepare(doc, time=1)
        self.assertEqual(pose.swing_slots, (0,))
        self.assertEqual(pose.motion_slots, (0,))
        x, y, z = pose.geometries[pose.instances[0].geometry_id][0].T
        want = np.column_stack([4+4*y, 3+2*x, -2-3*z])
        np.testing.assert_allclose(pose.vertices, want, atol=1e-14, rtol=0)

    def test_edits_and_hidden_objects(self):
        doc = box(speed=6)
        obj = doc["objects"][0]
        obj["visible"] = False
        hidden = cpu3d.prepare(cpu3d.prepare(doc), time=15)
        self.assertIsNone(hidden.instances[0].bounds)
        obj["visible"] = True
        shown = cpu3d.prepare(doc, previous=hidden)
        np.testing.assert_array_equal(shown.vertices, cpu3d.prepare(doc, time=15).vertices)
        obj["animation"]["orbit"]["speed"] = -6
        changed = cpu3d.prepare(doc, previous=shown)
        self.assertIn("transform", changed.instances[0].changes)
        self.assertEqual(changed.instances[0].previous_bounds, shown.instances[0].bounds)
        self.assertEqual(changed.time, 15)
        removed = cpu3d.prepare(dict(objects=[]), previous=changed)
        self.assertEqual(removed.motion_slots, ())
        self.assertIn(obj["id"], removed.retired)

    def test_invalid_orbit_even_when_hidden(self):
        for spec in (False, [], None, {"axis": [0, 0, 0]}, {"axis": [1, 4]},
                     {"center": [0, True, 0]}, {"center": [0, 1, np.inf]},
                     {"speed": True}, {"speed": "6"}, {"speed": -100001}, {"speed": np.nan}):
            doc = box()
            doc["objects"][0].update(visible=False, animation=dict(orbit=spec))
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, "orbit"):
                cpu3d.prepare(doc)
        with self.assertRaisesRegex(ValueError, "too large"):
            cpu3d.prepare(box(speed=1e5), time=1e308)


@unittest.skipUnless(cpu3d.native.threads(), "needs native renderer")
class OrbitRendering(unittest.TestCase):
    def test_pinned_preview_loop_and_backwards(self):
        checks = json.loads((LAB/"results/chess-checks.json").read_text())
        view = Preview(DOC, *checks["size"])
        sums = {k: sha256() for k in ("rgb", "depth", "faces")}
        for t in [i/2 for i in range(121)]+[15]:
            rgb, ids = view.frame_with_ids(time=t)
            for name, data in (("rgb", rgb), ("depth", view.depth), ("faces", ids.faces)):
                sums[name].update(data)
        for name, digest in sums.items():
            self.assertEqual(digest.hexdigest(), checks["sweep_sha256"][name])

    def test_shared_lighting_and_mixed_fallback(self):
        doc = deepcopy(DOC)
        doc["objects"] = doc["objects"][:6]
        doc["environment"]["fog"] = json.loads((ROOT/"castle.json").read_text())["environment"]["fog"]
        a, b, c, d, e, f = doc["objects"]
        a["scale"] = [.7, 2, 1]
        b["material"]["specular"] = .07
        c["material"]["flat"] = True
        d["material"]["emissive"] = .5
        e["animation"]["swing"] = dict(axis=[1, 2, 0])
        f["visible"] = False
        for two in (False, True):
            c["material"]["doubleSided"] = two
            view = Preview(doc, 320, 180)
            self.assertEqual(bool(view._batches), not two)
            for t in (21, 9, 0):
                rgb, ids = view.frame_with_ids(time=t)
                ref = Preview(doc, 320, 180, time=t)
                fresh, original = ref.frame_with_ids()
                np.testing.assert_array_equal(view._attrs, ref._attrs)
                np.testing.assert_array_equal(rgb, fresh)
                np.testing.assert_array_equal(ids.faces, original.faces)

    def test_cache_area_and_recovery(self):
        base = cpu3d.prepare(DOC)
        movers = [base.instances[i].object_id for i in base.motion_slots]
        cache = ShadowCache(movers)
        wide = ShadowCache(movers, max_fraction=1)
        for t, path in [(0, "area"), (8, "region"), (15, "area"), (8, "region")]:
            mesh = cpu3d.build(base, time=t)
            env = DOC["environment"]
            fresh = cpu3d._shadow_for(mesh, env, "native")
            for candidate, expected in [(cache, path), (wide, "region")]:
                np.testing.assert_array_equal(candidate.update(mesh, env)[3], fresh[3])
                self.assertEqual(candidate.path, expected)
        self.assertEqual((cache.rebuilds, wide.rebuilds), (1, 1))

    def test_undeclared_orbit_invalidates_static_layer(self):
        cache = ShadowCache([DOC["objects"][1]["id"]], max_fraction=1)
        for t in [0, 15]:
            mesh = cpu3d.build(DOC, time=t)
            env = DOC["environment"]
            fresh = cpu3d._shadow_for(mesh, env, "native")
            np.testing.assert_array_equal(cache.update(mesh, env)[3], fresh[3])
        self.assertEqual(cache.rebuilds, 2)

    def test_shaded_numpy_and_native(self):
        doc = deepcopy(DOC)
        doc["objects"] = doc["objects"][:10]
        for t in (2.75, 15):
            frames = [cpu3d.StaticView(doc, 160, 90, time=t, backend=b).frame_with_ids()
                      for b in ("numpy", "native")]
            (a, ids), (b, other) = frames
            self.assertTrue(np.any(ids.faces >= 0))
            np.testing.assert_array_equal(ids.faces, other.faces)
            np.testing.assert_allclose(np.asarray(a), np.asarray(b), atol=1, rtol=0)


sys.path.insert(0, str(LAB))
try:
    from report import analyze, summary, timing
finally:
    sys.path.pop(0)


class MotionEvidence(unittest.TestCase):
    def test_saved_trials(self):
        directory = LAB/"results"
        self.assertEqual(summary(directory), json.loads((directory/"summary.json").read_text()))

    def test_nearest_rank_and_missing_samples(self):
        samples = list(range(1, 361))
        self.assertEqual(timing([[v*1000000 for v in samples]]*3)["worst_p95_ms"], 342)
        for bad in (samples[:-1], [0]+samples[1:]):
            with self.assertRaises(ValueError):
                timing([bad, samples, samples])

    def test_reject_mismatched_render_or_path(self):
        def load(name):
            return json.loads((LAB/"results"/(name+".json")).read_text())

        checks, native, js = [load(f) for f in ("chess-checks", "chess-8", "js-chess-8")]
        for obj, key, value in [(js, "warmup_rgba_depth_sha256", "corrupt"),
                                (checks["checkpoints"][5]["sha256"], "faces", "corrupt"),
                                (native["trials"][0]["shaded"]["wide"], "paths", {"area": 360})]:
            old, obj[key] = obj[key], value
            with self.assertRaises(ValueError):
                analyze("chess", 8, checks, native, js)
            obj[key] = old
