"""Step 05C. Scene fog, saved JS probe hashes and camera invariants without Node."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

import numpy as np

import cpu3d
from preview import Preview

ROOT = Path(__file__).resolve().parent
LAB = ROOT/"tests/castle"
sys.path.insert(0, str(LAB))
try:
    from check_castle import cameras, fog_cases, probe_frame
finally:
    sys.path.remove(str(LAB))

RESULT = json.loads((LAB/"fog.json").read_text())
CASTLE = json.loads((ROOT/"castle.json").read_text())
BACKENDS = ("numpy", "hybrid", "native") if cpu3d.native.threads() else ("numpy",)
BOTTOM = [17, 51, 85]


def panel(fog, *, flat=False, two=False):
    camera = dict(yaw=0, pitch=0, distance=4, target=[0, 0, 0])
    bg = dict(top="#abcdef", bottom="#113355")
    obj = dict(id="wall", shape=dict(type="plane", width=3, depth=3), rotation=[90, 0, 0],
               material=dict(color="#faf5ed", specular=0, doubleSided=two, flat=flat))
    return dict(camera=camera, objects=[obj], environment=dict(background=bg, fog=fog, ground=False))


class SceneFog(unittest.TestCase):
    def test_disabled_forms_preserve_input_and_color(self):
        expected = None
        for option in (None, False, "missing"):
            doc = panel(option)
            if option == "missing":
                del doc["environment"]["fog"]
            rec = cpu3d.prepare(doc)
            # Upstream fills a missing fog key with near 16, far 45. Beyond 4 units it has no effect here.
            self.assertEqual(rec.document["environment"]["fog"],
                             dict(near=16, far=45) if option == "missing" else None)
            self.assertEqual(rec.document["objects"], doc["objects"])
            image = cpu3d.StaticView(rec, 65, 65, backend="numpy", shadows=False).frame()
            if expected is None:
                expected = np.asarray(image)
            np.testing.assert_array_equal(image, expected)

    def test_reject_invalid_distances_and_color(self):
        for value in (True, 0, "off", [], {}, {"near": 0}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "environment.fog"):
                cpu3d.prepare(panel(value))
        for field in ("near", "far"):
            for value in (-1, 100001, float("inf"), float("nan"), True, "3", None):
                data = dict(near=2, far=8)
                data[field] = value
                with self.subTest(field=field, value=value), self.assertRaisesRegex(
                        ValueError, "environment.fog."+field):
                    cpu3d.prepare(panel(data))
        doc = panel(dict(near=0, far=1))
        doc["environment"]["background"]["bottom"] = "#notrgb"
        with self.assertRaisesRegex(ValueError, "background.bottom"):
            cpu3d.prepare(doc)

    def test_environment_only_edit(self):
        rec = cpu3d.prepare(panel(None))
        edited = rec.edit_copy()
        edited["environment"]["fog"] = dict(near=0, far=100000)
        updated = cpu3d.prepare(edited, previous=rec)
        self.assertEqual(updated.changes, {"environment"})
        self.assertFalse(updated.instances[0].changes)
        self.assertIsNone(rec.document["environment"]["fog"])
        key = rec.instances[0].geometry_id
        self.assertIs(rec.geometries[key], updated.geometries[key])
        np.testing.assert_array_equal(cpu3d.fog_params(updated.document["environment"]),
                                      [0, 100000, *BOTTOM])

    def test_eye_distance_and_limits(self):
        points = np.array([[0., 0, 2], [0, 0, 3], [0, 0, 4], [3, 0, 4], [0, 0, 6]])
        for limits, expected in [([3, 5], [0, 0, .5, 1, 1]), ([3, 3], [0, 0, 1, 1, 1]),
                                 ([5, 3], [1, 1, .5, 0, 0])]:
            np.testing.assert_array_equal(cpu3d._fog_fraction(points, limits), expected)

    def test_shaded_fog_varies_across_flat_surface(self):
        for backend in BACKENDS:
            def frame(fog):
                v = cpu3d.StaticView(panel(fog, flat=True), 65, 65, backend=backend, shadows=False)
                rgb, ids = v.frame_with_ids()
                return np.asarray(rgb), ids.faces
            clear, face = frame(None)
            partial, partial_face = frame(dict(near=4, far=4.1))
            opaque, opaque_face = frame(dict(near=1, far=2))
            np.testing.assert_array_equal(face, partial_face)
            np.testing.assert_array_equal(face, opaque_face)
            np.testing.assert_array_equal(clear[32, 32], partial[32, 32])
            np.testing.assert_array_equal(partial[32, 49], BOTTOM)
            self.assertFalse(np.array_equal(clear[32, 49], BOTTOM))
            self.assertTrue(np.all(opaque[face >= 0] == BOTTOM))
            self.assertTrue(np.any(face < 0))
            np.testing.assert_array_equal(opaque[face < 0], clear[face < 0])

    def test_empty_scene_preserves_sky(self):
        doc = dict(panel(dict(near=0, far=1)), objects=[])
        views = [cpu3d.StaticView(doc, 9, 1, backend=b) for b in BACKENDS]
        if cpu3d.native.threads():
            views.append(Preview(doc, 9, 1))
        for view in views:
            rgb, ids = view.frame_with_ids()
            np.testing.assert_array_equal(ids.faces, -1)
            self.assertTrue(np.all(np.asarray(rgb) == [171, 205, 239]))

    def test_saved_shaded_castle(self):
        expected = RESULT["shaded"]["rgb_sha256"]
        for backend in BACKENDS:
            frame = cpu3d.StaticView(CASTLE, 960, 540, backend=backend).frame()
            self.assertEqual(sha256(frame.tobytes()).hexdigest(), expected, backend)


@unittest.skipUnless(cpu3d.native.threads(), "Requires native fog preview")
class PreviewFog(unittest.TestCase):
    def test_reference_probes(self):
        self.assertEqual([c["name"] for c in fog_cases()], list(RESULT["probes"]))
        for case in fog_cases():
            with self.subTest(case=case["name"]):
                image, z = probe_frame(CASTLE, case)
                expected = RESULT["probes"][case["name"]]
                self.assertEqual(sha256(image).hexdigest(), expected["rgb_sha256"])
                self.assertEqual(sha256(z.astype("<f4")).hexdigest(), expected["depth_sha256"])
                self.assertEqual(image[48, 48].tolist(), expected["center_rgb"])
                if case["flat"]:
                    self.assertEqual(len(np.unique(image[z > 0], axis=0)), 1)
                else:
                    self.assertGreater(len(np.unique(image[z > 0], axis=0)), 1)

    def test_one_sided_and_two_sided_layouts(self):
        for flat in (True, False):
            for two in (True, False):
                doc = panel(dict(near=1, far=2), flat=flat, two=two)
                view = Preview(doc, 65, 65)
                a, ids = view.frame_with_ids()
                self.assertGreater((ids.faces >= 0).sum(), 100)
                self.assertTrue(np.all(a[ids.faces >= 0] == BOTTOM))
                self.assertFalse(np.array_equal(a[0, 0], BOTTOM))

    def test_camera_change_and_return(self):
        view = Preview(CASTLE, 960, 540)
        rgb = view.frame().copy()
        depth = view.depth.copy()
        self.assertFalse(np.array_equal(rgb, view.frame(dict(CASTLE["camera"], distance=10))))
        np.testing.assert_array_equal(rgb, view.frame())
        np.testing.assert_array_equal(depth, view.depth)
        self.assertEqual(sha256(rgb).hexdigest(), RESULT["saved"]["rgb_sha256"])

    def test_sweep_color_depth_and_face_ids(self):
        view = Preview(CASTLE, 960, 540)
        rgb, depth, faces = sha256(), sha256(), sha256()
        for pose in cameras(CASTLE):
            cam = dict(CASTLE["camera"], yaw=pose["yaw"], distance=pose["distance"])
            frame, ids = view.frame_with_ids(cam)
            rgb.update(frame)
            depth.update(view.depth.astype("<f4", copy=False))
            faces.update(ids.faces.astype("<i4", copy=False))
        for name, actual in (("rgb", rgb), ("depth", depth), ("faces", faces)):
            self.assertEqual(actual.hexdigest(), RESULT["sweep"][name+"_sha256"], name)


if __name__ == "__main__":
    unittest.main()
