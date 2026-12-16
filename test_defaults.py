"""Missing scene fields get upstream's defaults: camera, fog, ground floor, lights, colors.

Reference hashes come from alparn/cpu3d 122de8a through its own scene loader
(tests/defaults/reference.mjs), so no Node installation is needed here.
"""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

import numpy as np

import cpu3d
from shadow_cache import ShadowCache

LAB = Path(__file__).resolve().parent/"tests/defaults"
sys.path.insert(0, str(LAB))
try:
    from default_cases import SIZE, BOX, cameras, cases
finally:
    sys.path.pop(0)
REFERENCE = json.loads((LAB/"reference.json").read_text())


def digest(array):
    return sha256(np.ascontiguousarray(array).tobytes()).hexdigest()


class FilledDocument(unittest.TestCase):
    def test_same_camera_and_environment_as_upstream(self):
        for name, scene in cases().items():
            with self.subTest(name=name):
                doc = cpu3d.prepare(scene).document
                saved = REFERENCE["cases"][name]
                self.assertEqual(doc["camera"], saved["camera"])
                # Atmosphere is not supported here; everything else must agree.
                expected = {k: v for k, v in saved["environment"].items() if k != "atmosphere"}
                self.assertEqual(doc["environment"], expected)

    def test_idempotent_and_explicit_off(self):
        doc = cpu3d.prepare(dict(objects=[BOX])).document
        self.assertEqual(cpu3d.prepare(doc).document, doc)
        for off in (None, False):
            env = cpu3d.prepare(dict(objects=[], environment=dict(fog=off))).document["environment"]
            self.assertIsNone(env["fog"])
        env = cpu3d.prepare(dict(objects=[], environment=dict(ground=False))).document["environment"]
        self.assertFalse(env["ground"])

    def test_light_fields_fill_individually(self):
        env = cpu3d.validation.environment(dict(
            light=dict(intensity=.8), lights=[dict(color="#f00")]*6))
        self.assertEqual(env["light"], dict(direction=[.55, .85, .4], color="#fff5e6",
                                            intensity=.8, softness=.1))
        self.assertEqual(len(env["lights"]), 4)  # Upstream keeps the first four.
        self.assertEqual(env["lights"][0], dict(direction=[0, 1, 0], color="#ff0000", intensity=.5))
        for bad in (dict(light=dict(direction=[1, 0])), dict(light=dict(intensity=21)),
                    dict(lights=[dict(color="red")]), dict(lights={}), dict(light=[])):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                cpu3d.validation.environment(bad)

    def test_missing_material_is_upstream_gray(self):
        scene = cases()["no-material"]
        base = cpu3d.prepare(scene)
        self.assertNotIn("material", scene["objects"][0])
        self.assertEqual(base.document["objects"][0]["material"]["color"], "#c8c8c8")
        explicit = base.edit_copy()
        explicit["objects"][0]["material"] = {"color": [200, 200, 200]}
        other = cpu3d.prepare(explicit, previous=base)
        self.assertEqual(base.instances[0].material_id, other.instances[0].material_id)
        self.assertNotIn("material", other.instances[0].changes)
        np.testing.assert_array_equal(cpu3d.build(base)[4][0, :3], np.full(3, 200/255))

    def test_camera_limits(self):
        cam = cpu3d.validation.camera(dict(pitch=120, distance=0))
        self.assertEqual((cam["pitch"], cam["distance"], cam["yaw"]), (89, .1, 35))
        with self.assertRaises(ValueError):
            cpu3d.validation.camera(dict(yaw="35"))


class ShadedDefaults(unittest.TestCase):
    def test_light_without_direction_renders(self):
        # This used to raise KeyError in the shaded view while the preview rendered.
        scene = dict(objects=[BOX], environment=dict(light=dict(intensity=.8), lights=[{}]))
        for backend in ("numpy", "native") if cpu3d.native.threads() else ("numpy",):
            image = cpu3d.StaticView(scene, 64, 48, backend=backend).frame()
            self.assertEqual(image.size, (64, 48))
        mesh = cpu3d.build(dict(objects=[BOX]))
        cpu3d.render(mesh, dict(yaw=0, pitch=20, distance=5, target=[0, 0, 0]),
                     dict(light=dict(color="#ffffff")), 32, 24, backend="numpy")

    def test_floor_is_drawn_but_never_reported_as_an_object(self):
        scene = dict(objects=[BOX])
        mesh = cpu3d.build(scene)
        floor = len(mesh[1]) - len(mesh.records.faces)
        self.assertEqual(floor, 3200)  # grid(40, 40, 40, 40), two triangles per cell
        cam = cpu3d.prepare(scene).document["camera"]
        result = cpu3d.camera_pass(mesh, cam, *SIZE, "numpy")
        self.assertLess(result[4].max(), len(mesh.records.faces))
        drawn = np.count_nonzero(result[3])
        boxed = np.count_nonzero(result[4] >= 0)
        self.assertGreater(drawn, boxed)  # The floor has depth but no object ID.
        _, vis = cpu3d.StaticView(scene, *SIZE, backend="numpy", shadows=False).frame_with_ids()
        self.assertEqual(set(vis.report()), {"obj_1"})
        np.testing.assert_array_equal(vis.faces.ravel(), result[4])

    def test_partial_camera_for_direct_render_and_view(self):
        scene = cases()["partial"]
        mesh = cpu3d.build(scene)
        saved = mesh.records.document
        full = cpu3d.StaticView(saved, *SIZE, backend="numpy", shadows=False)
        direct = cpu3d.render(mesh, scene["camera"], scene["environment"], *SIZE,
                              shadows=False, backend="numpy")
        np.testing.assert_array_equal(np.asarray(direct), np.asarray(full.frame()))
        np.testing.assert_array_equal(np.asarray(full.frame(scene["camera"])), np.asarray(direct))

    def test_floor_order_and_material_mapping(self):
        mesh = cpu3d.build(cases()["coplanar"])
        for distance in (9, 40):
            result = cpu3d.camera_pass(mesh, dict(distance=distance), 384, 256, "numpy")
            self.assertTrue(np.any(result.sources < 2))
            self.assertTrue(np.any(result.sources >= 2))
            np.testing.assert_array_equal(result.draw_mesh[3], mesh[3][result.sources])
            self.assertEqual(np.count_nonzero(np.diff(result.sources < 2)), 1)
            self.assertGreaterEqual(result.sources[0], 2)
            self.assertLess(result.sources[-1], 2)
            self.assertGreater(np.count_nonzero(result[3]), np.count_nonzero(result[4] >= 0))

    def test_empty_scene_shows_the_floor(self):
        image = np.asarray(cpu3d.StaticView(dict(objects=[]), *SIZE, backend="numpy").frame())
        clear = np.asarray(cpu3d.StaticView(dict(objects=[], environment=dict(ground=False)),
                                            *SIZE, backend="numpy").frame())
        self.assertTrue(np.any(image != clear))


@unittest.skipUnless(cpu3d.native.threads(), "Requires the native preview")
class PreviewMatchesUpstream(unittest.TestCase):
    def test_reference_views(self):
        from preview import Preview
        self.assertEqual(list(SIZE), REFERENCE["size"])
        views = cameras()
        for name, scene in cases().items():
            p = Preview(scene, *SIZE)
            for i, cam in enumerate(views):
                with self.subTest(name=name, view=i):
                    rgb = p.frame(cam)
                    saved = REFERENCE["cases"][name]["views"][i]
                    self.assertEqual(digest(rgb), saved["rgb"])
                    self.assertEqual(digest(p.depth.astype("<f4")), saved["depth"])

    def test_preview_and_shaded_agree_on_objects(self):
        from preview import Preview
        for name, scene in cases().items():
            with self.subTest(name=name):
                _, fast = Preview(scene, *SIZE).frame_with_ids()
                _, shaded = cpu3d.StaticView(scene, *SIZE, backend="native").frame_with_ids()
                np.testing.assert_array_equal(fast.faces, shaded.faces)

    def test_coplanar_clipped_and_direct_picking(self):
        from preview import Preview
        doc = cases()["coplanar"]
        mesh = cpu3d.build(doc)
        preview = Preview(doc, 384, 256)
        for camera in (None, {"yaw": 0, "distance": 40}):
            _, fast = preview.frame_with_ids(camera)
            for backend in ("numpy", "native"):
                result = cpu3d.camera_pass(mesh, camera, 384, 256, backend)
                np.testing.assert_array_equal(fast.faces.ravel(), result[4])
                np.testing.assert_array_equal(preview.depth.ravel(), result[3])
                self.assertTrue(np.any(result[4] >= 0))

    def test_shadow_cache_with_floor(self):
        scene = dict(objects=[dict(BOX, id="mover"), dict(BOX, id="still", position=[2, .5, 0])])
        base = cpu3d.prepare(scene)
        cache = ShadowCache(["mover"])
        for x in (0, .3, 0):
            doc = base.edit_copy()
            doc["objects"][0]["position"] = [x, .5, 0]
            mesh = cpu3d.build(doc)
            env = mesh.records.document["environment"]
            got, vis = cache.render(mesh, doc["camera"], env, *SIZE, capture=True)
            want, ids = cpu3d.StaticView(mesh.records, *SIZE, backend="native").frame_with_ids()
            np.testing.assert_array_equal(np.asarray(got), np.asarray(want))
            np.testing.assert_array_equal(vis.faces, ids.faces)
        self.assertEqual(cache.rebuilds, 1)


if __name__ == "__main__":
    unittest.main()
