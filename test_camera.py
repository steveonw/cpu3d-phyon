"""Look-at cameras, independent saved JS projections and real clipping/picking."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import clipping
import cpu3d as c
from preview import Preview
import validation


ROOT = Path(__file__).resolve().parent
SHOTS = json.loads((ROOT/"tests/camera/results/cameras.json").read_text())
LOOK = dict(position=[0, 0, 3], target=[0, 0, 0])
ORBIT = dict(yaw=0, pitch=0, distance=3, target=[0, 0, 0])
BOX = dict(id="test", shape=dict(type="box", width=1, height=1, depth=1),
           material=dict(doubleSided=True, color="#904e35"))
SCENE = dict(objects=[BOX], camera=LOOK, environment=dict(ground=False, fog=None))


class CameraInputs(unittest.TestCase):
    def test_defaults_and_copy(self):
        data = dict(pos=[1, 2, 3])
        cam = validation.camera(data)
        self.assertEqual(cam, dict(position=[1, 2, 3], target=[0, 0, 0], up=[0, 1, 0],
                                   fov=55, near=.1, far=200))
        self.assertEqual(validation.camera(cam), cam)
        data["pos"][1] = 42
        self.assertEqual(cam["position"][1], 2)
        self.assertEqual(validation.camera(None), validation.DEFAULT_CAMERA)

    def test_orbit_preserves_limits_and_projection(self):
        for distance in (0, 3, 50):
            cam = dict(ORBIT, distance=distance, pitch=120)
            d = max(.1, distance)
            view = c.camera_view(cam, 103)
            self.assertEqual(view[1], d*math.sin(math.radians(89)))
            self.assertEqual(view[12], 103*8/math.tan(math.radians(55/2)))
            self.assertEqual(tuple(view[13:]), (max(.01, d/500), max(200, d*20)))
            np.testing.assert_array_equal(view, c.camera_view(dict(cam, fov=55), 103))
        np.testing.assert_array_equal(c.camera_view(ORBIT, 65),
                                      c.camera_view(dict(LOOK, near=.01), 65))

    def test_reject_degenerate_frame(self):
        for bad in (dict(position=[0, 0, 0]), dict(up=[0, 0, 0]), dict(up=[0, 0, -1]),
                    dict(position=[2, 4, 6], up=[1, 2, 3]),
                    dict(position=[0, 2, 0]), dict(position=[1e308, 0, 0], target=[-1e308, 0, 0])):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "camera"):
                c.prepare(dict(SCENE, camera=dict(LOOK, **bad)))

    def test_reject_invalid_values(self):
        for key, values in {
            "fov": [0, -1, 180, 210, True, "30", math.nan, math.inf, 1e-320],
            "near": [0, -.1, 200, 500, 1e-60, math.nan, True],
            "far": [-1, .1, math.inf, False],
            "position": [[0, 0], [0, 0, math.inf], "bad"],
            "target": [None, [True, 0, 0]], "up": [[], [0, math.nan, 1]],
        }.items():
            for value in values:
                with self.subTest(field=key, value=value), self.assertRaises(ValueError):
                    c.camera_view(dict(LOOK, **{key: value}), 96)

    def test_conflicts_and_failed_edits(self):
        base = c.prepare(SCENE)
        before = base.document
        for name in ("yaw", "pitch", "distance", "pos"):
            scene = base.edit_copy()
            scene["camera"][name] = 0
            with self.assertRaises(ValueError):
                c.prepare(scene, previous=base)
        with self.assertRaises(ValueError):
            validation.camera(dict(ORBIT, up=[0, 1, 0]))
        track = dict(camera=dict(keys=[dict(t=0, yaw=0), dict(t=2, yaw=30)]))
        with self.assertRaisesRegex(ValueError, "animation.camera"):
            c.prepare(dict(SCENE, animation=track))
        self.assertEqual(base.document, before)

    def test_camera_at_and_orbit_tracks(self):
        base = c.prepare(SCENE)
        cam = c.camera_at(base, 1)
        cam["up"][1] = -1
        self.assertEqual(c.camera_at(base, 1)["up"], [0, 1, 0])
        track = dict(camera=dict(keys=[dict(t=0, yaw=0), dict(t=2, yaw=30)]))
        doc = dict(SCENE, camera=dict(ORBIT, fov=24, near=.01, far=77), animation=track)
        self.assertEqual(c.camera_at(doc, 2), dict(doc["camera"], yaw=30))

    def test_shared_cli_overrides(self):
        parser = argparse.ArgumentParser()
        c.camera_options(parser)
        parser.set_defaults(time=0)
        base = c.prepare(dict(SCENE, camera=ORBIT))
        def camera(args):
            return c.camera_override(base, parser.parse_args(args.split()))
        options = "--position 1 2 3 --up 1 0 0 --target 0 1 0 --fov 40 --near 1 --far 10"
        self.assertEqual(camera(options), dict(position=[1, 2, 3], up=[1, 0, 0], target=[0, 1, 0],
                                                fov=40, near=1, far=10))
        self.assertEqual(camera("--yaw 40"), dict(ORBIT, yaw=40))
        for suffix in ("--yaw 0", "--camera-path", "--pitch 0", "--distance 4"):
            with self.assertRaises(ValueError):
                camera(options+" "+suffix)
        self.assertEqual(camera(""), ORBIT)


class KitControls(unittest.TestCase):
    def test_off_center_and_vertical_fov(self):
        with patch.object(sys, "path", [str(ROOT/"tests/camera"), *sys.path]):
            from render_kit import kit_camera
        cam = kit_camera(dict(origin=[0, .5, 0], right=[1, 0, 0], down=[0, -1, 0],
                              toward_camera=[0, 0, 1], pixels_per_unit=1000, centre_px=[620, 680]))
        np.testing.assert_allclose(cam["target"], [.02, .54, 0])
        np.testing.assert_allclose(cam["position"], [.02, .54, 30])
        view = c.camera_view(cam, 640)
        self.assertAlmostEqual(view[12]/(16*30), 500)
        self.assertEqual(tuple(view[13:]), (1, 200))

    def test_saved_kit_frames(self):
        report = json.loads((ROOT/"tests/camera/results/full.json").read_text())
        for name, shot in (("body", "R2-02"), ("head", "R2-10")):
            with Image.open(ROOT/f"docs/kai-{name}.png") as img:
                self.assertEqual(img.size, (640, 640))
                self.assertEqual(sha256(img.tobytes()).hexdigest(), report["results"][shot]["rgb"])


class Projections(unittest.TestCase):
    def test_original_js_matrices_and_projected_points(self):
        self.assertEqual(len({s["name"] for s in SHOTS}), 34)
        for row in SHOTS:
            with self.subTest(name=row["name"]):
                w, h, cam = row["width"], row["height"], row["camera"]
                view = c.camera_view(cam, h)
                eye, right, up, back = view[:12].reshape(4, 3)
                matrix = np.array(row["view"]).reshape(4, 4).T
                projection = np.array(row["projection"]).reshape(4, 4).T
                np.testing.assert_allclose([right, up, back], matrix[:3, :3], atol=1e-13, rtol=1e-13)
                np.testing.assert_allclose(matrix @ [*eye, 1], [0, 0, 0, 1], atol=1e-13)
                np.testing.assert_allclose([view[12]/(8*w), view[12]/(8*h)],
                                           [projection[0, 0], projection[1, 1]], rtol=1e-13)
                for z, sign in zip(view[13:], (-1, 1)):
                    clip = projection @ [0, 0, -z, 1]
                    self.assertAlmostEqual(clip[2]/clip[3], sign, places=11)
                distance = min(max(math.dist(eye, cam["target"]), view[13]*1.005), view[14]*.995)
                center = eye - back*distance
                delta = distance*h/view[12]
                points = np.array([center, center+delta*right, center+delta*up])
                xy, inv, *_ = clipping.project(points, np.array([[0, 1, 2]]), (), view, w, h)
                clip = np.c_[points, np.ones(3)] @ (projection @ matrix).T
                expected = [w/2, h/2] + clip[:, :2]/clip[:, 3:]*[w/2, -h/2]
                np.testing.assert_allclose(xy, expected, atol=1e-8, rtol=0)
                np.testing.assert_allclose(inv, 1/clip[:, 3], atol=1e-13, rtol=1e-13)

    def test_rolled_camera(self):
        vectors, near = c.camera_vectors(dict(LOOK, up=[8, 0, 5], near=.75))
        self.assertEqual(near, .75)
        np.testing.assert_allclose(vectors[3:], [0, -1, 0, 1, 0, 0, 0, 0, 1])

    def test_top_and_near_top(self):
        top = c.camera_view(dict(position=[0, 5, 0], up=[0, 0, -1]), 90)
        epsilon = c.camera_view(dict(position=[0, 5, 1e-15]), 90)
        np.testing.assert_allclose(top, epsilon, atol=1e-14)
        self.assertEqual(top[10], 1)
        self.assertGreater(top[10], c.camera_view(dict(ORBIT, pitch=90), 90)[10])

    def test_clip_slab_and_source_faces(self):
        points = np.array([[-.4, -.2, -.5], [.4, -.2, -2], [0, .3, -4]])
        vertices = np.vstack((points+[0, 0, -6], points))
        faces = np.arange(6).reshape(2, 3)
        cam = dict(position=[0, 0, 0], target=[0, 0, -1], near=1, far=3, fov=53)
        result = c.camera_pass((vertices, faces), cam, 120, 96, "numpy")
        self.assertGreater(len(result.sources), 1)
        self.assertEqual(set(result.sources), {1})
        depth, owner = result[3:]
        self.assertEqual(set(owner), {-1, 1})
        self.assertTrue(np.all((depth[owner == 1] >= 1/3) & (depth[owner == 1] <= 1)))

    def test_fov_and_aspect(self):
        def mask(w, fov):
            cam = dict(LOOK, fov=fov)
            return c.camera_pass(c.build(SCENE), cam, w, 120, "numpy")[4].reshape(120, w) >= 0
        wide = mask(200, 50)
        np.testing.assert_array_equal(wide[:, 60:140], mask(80, 50))
        self.assertGreater(wide.sum(), mask(200, 80).sum())

    def test_shaded_override_and_picking(self):
        player = c.StaticView(SCENE, 101, 81, backend="numpy", shadows=False)
        first, ids = player.frame_with_ids()
        self.assertEqual(ids.at(50, 40), "test")
        self.assertIsNone(ids.at(0, 0))
        other, hidden = player.frame_with_ids(dict(LOOK, far=2))
        self.assertIsNone(hidden.at(50, 40))
        self.assertFalse(np.array_equal(first, other))
        np.testing.assert_array_equal(first, player.frame())


@unittest.skipUnless(c.native.threads(), "native renderer required")
class CameraDraw(unittest.TestCase):
    def test_both_renderers_across_clipped_views(self):
        fast = Preview(SCENE, 128, 96)
        shaded = c.StaticView(SCENE, 128, 96, shadows=False, backend="native")
        for cam in (LOOK, dict(LOOK, position=[1.2, .3, 3], near=2.9, far=3.5, fov=37),
                    dict(LOOK, position=[0, 4, 0], up=[1, 0, 0]), dict(LOOK, far=1)):
            _, preview_ids = fast.frame_with_ids(cam)
            pixels, ids = shaded.frame_with_ids(cam)
            np.testing.assert_array_equal(preview_ids.faces, ids.faces)
            np.testing.assert_array_equal(fast.depth > 0, ids.faces >= 0)
            reference = c.render(c.build(SCENE), cam, SCENE["environment"], 128, 96, False, "numpy")
            np.testing.assert_array_equal(reference, pixels)

    def test_override_does_not_change_snapshot(self):
        player = Preview(SCENE, 97, 73)
        rgb, ids = player.frame_with_ids()
        copy = rgb.copy()
        owned = ids.faces.copy()
        with self.assertRaises(ValueError):
            player.frame(dict(LOOK, fov=-5))
        self.assertFalse(np.array_equal(player.frame(dict(LOOK, up=[1, 1, 0])), copy))
        np.testing.assert_array_equal(player.frame(), copy)
        np.testing.assert_array_equal(ids.faces, owned)
        self.assertEqual(player.records.document["camera"], validation.camera(LOOK))

    def test_equivalent_orbit_and_position(self):
        scene = json.loads((ROOT/"desk.json").read_text())
        player = Preview(scene, 192, 108)
        cam = dict(ORBIT, target=[0, .5, 0])
        rgb, ids = player.frame_with_ids(cam)
        pixels, depth = rgb.copy(), player.depth.copy()
        image, other = player.frame_with_ids(dict(position=[0, .5, 3], target=cam["target"], near=.01))
        self.assertGreater(np.count_nonzero(depth), 1000)
        np.testing.assert_array_equal(image, pixels)
        np.testing.assert_array_equal(player.depth, depth)
        np.testing.assert_array_equal(other.faces, ids.faces)


if __name__ == "__main__":
    unittest.main()
