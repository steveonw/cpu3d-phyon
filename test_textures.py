"""Offline Step 08C checks. No upstream JavaScript or network required."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import cpu3d as c
import textures as tx
from shadow_cache import ShadowCache

ROOT = Path(__file__).resolve().parent
EXAMPLE = ROOT/"examples"
DOC = json.loads((EXAMPLE/"painted.json").read_bytes())
REPORT = json.loads((ROOT/"tests/textures/results/views.json").read_bytes())
CHART = np.array([[[255, 0, 0], [0, 255, 0]], [[0, 0, 255], [255, 255, 255]]], "u1")


def mapping(mode, bounds=((-1, -1, -1), (1, 1, 1)), repeat=1):
    return tx.Mapping.create(CHART, dict(mapping=mode, repeat=repeat), np.array(bounds, float))


def part(**extra):
    return dict(id="part", shape=dict(type="box"), position=[0, 0, 0],
                material=dict(color="#ffffff", texture="textures/dial.png", **extra))


class Projection(unittest.TestCase):
    def test_centers_clamp_and_wrapped_taps(self):
        u = np.array([.25, .75, .25, .75, -.75, 1.25, 0., 1.])
        v = np.array([.25, .25, .75, .75, .25, .25, 0., 1.])
        repeat = tx.bilinear(CHART, u, v, True)
        np.testing.assert_equal(repeat[:4], CHART.reshape(4, 3)/255)
        np.testing.assert_equal(repeat[4:6], [[1, 0, 0]]*2)
        np.testing.assert_equal(repeat[6:], .5)
        np.testing.assert_equal(tx.bilinear(CHART, u, v, False)[6:], [[1, 0, 0], [1, 1, 1]])

    def test_thin_axes_orientation_and_ties(self):
        for axis, point in enumerate(((0, 1, 1), (-1, 0, -1), (-1, 1, 0))):
            extent = np.ones(3)
            extent[axis] = 0
            m = mapping("planar", (-extent, extent))
            self.assertEqual(m.thin, axis)
            np.testing.assert_equal(m.sample(np.array([point]), None, None), [[1, 0, 0]])
        self.assertEqual(mapping("planar").thin, 2)
        self.assertEqual(mapping("planar", ((0, 0, 0), (4, 2, 2))).thin, 2)
        self.assertEqual(mapping("planar", ((0, 0, 0), (1, 1, 2))).thin, 1)

    def test_repeat_scalar_pair_and_fraction(self):
        point = np.array([[-.75, .75, 0.], [.25, -.25, 0.]])
        for repeat in (2, [2, 2]):
            np.testing.assert_equal(mapping("planar", repeat=repeat).sample(point, None, None),
                                    [[1, 0, 0]]*2)
        q = mapping("planar", repeat=[2, .5])
        np.testing.assert_equal(q.sample(np.zeros((1, 3)), None, None), [[.5, .5, 0]])

    def test_poles_center_and_seam(self):
        for mode in ("sphere", "cylinder"):
            m = mapping(mode)
            p = np.array([[1e-9, .4, -1], [-1e-9, .4, -1],
                          [0, 1, 0], [0, -1, 0], [0, 0, 0]])
            colors = m.sample(p, None, None)
            np.testing.assert_allclose(colors[0], colors[1], atol=1e-8)
            np.testing.assert_allclose(colors[2:], .5)
            bounds = np.array([[-1, -1, -1], [1, 1, 1]])
            offset = [12, -3, -1]
            shifted = mapping(mode, bounds+offset).sample(p+offset, None, None)
            np.testing.assert_allclose(colors, shifted, atol=1e-8)

    def test_box_weights_and_nonuniform_transform(self):
        m = mapping("box")
        p = np.array([[.5, -.5, .5]]*3)
        n = np.array([[1., 0, 0], [0, 0, 1], [.5, 0, 1]])
        # X sees green, Z sees red. The scale balances the third pair.
        colors = m.sample(p, n, np.diag([2., 1., 1.]))
        np.testing.assert_equal(colors, [[0, 1, 0], [1, 0, 0], [.5, .5, 0]])
        r = c.rotation([13, 42, 7])
        np.testing.assert_allclose(m.sample(p, n @ r.T, r @ np.diag([2., 1., 1.])), colors,
                                   atol=1e-13)

    def test_invalid_options(self):
        for key, bad in [("mapping", ["", "uv", 1, []]), ("repeat", [0, .009, -1, True,
                         [1], [2, 3, 4], [1, False], 1001, float("inf"), float("nan")]),
                         ("texture", [True, 3, {}])]:
            for value in bad:
                obj = part()
                obj["material"][key] = value
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, key):
                    c.prepare(dict(objects=[obj]))
        for repeat in (None, .01, 1000, [.01, 1000]):
            c.prepare(dict(objects=[part(mapping=None, repeat=repeat)]))

    def test_local_paths_hidden_and_alpha(self):
        with TemporaryDirectory() as name:
            path = Path(name)
            Image.new("RGBA", (1, 1), (36, 82, 129, 0)).save(path/"a.png")
            np.testing.assert_equal(tx.load_png(path, "a.png"), [[[36, 82, 129]]])
            obj = part()
            for src in ("no.png", "../a.png", "/absolute.png", "https://host/a.png", "a.jpg"):
                obj["material"]["texture"] = src
                with self.assertRaisesRegex(ValueError, "texture"):
                    c.StaticView(dict(objects=[obj]), 16, 16, shadows=False, texture_root=path)
            obj["visible"] = False
            c.StaticView(dict(objects=[obj]), 16, 16, shadows=False, texture_root=path).frame()

    def test_once_per_player(self):
        doc = deepcopy(DOC)
        with patch.object(tx, "load_png", wraps=tx.load_png) as load:
            view = c.AnimatedView(doc, 92, 92, False, "numpy", texture_root=EXAMPLE)
            original = np.array(view.frame(0))
            view.frame(2)
            np.testing.assert_equal(original, np.asarray(view.frame(0)))
            self.assertEqual(load.call_count, 3)
        self.assertEqual(doc, DOC)

    def test_clipped_mesh_vertex_colors_and_ground(self):
        shape = dict(type="mesh", positions=[-.8, -.4, 0, .8, -.4, 0, .2, .5, .72],
                     colors=[1, .2, .1, 0, 1, .3, 1, 1, 1], indices=[0, 1, 2])
        obj = dict(part(), shape=shape)
        camera = dict(yaw=0, pitch=0, target=[0, 0, 0], distance=1, near=.55, far=5)
        doc = dict(camera=camera, objects=[obj], environment=dict(ground=True))
        view = c.StaticView(doc, 90, 70, False, "numpy", texture_root=EXAMPLE)
        image, vis = view.frame_with_ids()
        mesh = view._mesh
        local, _ = view._textures.bind(mesh, c.rotation)
        r = c.camera_pass(mesh, camera, 90, 70, "numpy", local=local)
        self.assertEqual((r.sources == 0).sum(), 2)
        idx = r.draw_mesh[1][r.sources == 0]
        np.testing.assert_allclose(r.local[idx], r.draw_mesh[0][idx], atol=1e-7)
        self.assertTrue((vis.faces == 0).any())
        del obj["material"]["texture"]
        control, faces = c.StaticView(doc, 90, 70, False, "numpy").frame_with_ids()
        np.testing.assert_equal(vis.faces, faces.faces)
        changed = (np.asarray(image) != np.asarray(control)).any(2)
        self.assertTrue(changed.any())
        self.assertFalse(changed[vis.faces == -1].any())

    def test_reference_coverage(self):
        self.assertEqual(REPORT["png_count"], 14)
        self.assertEqual(len(REPORT["views"]), 12)
        self.assertEqual(sum(v["samples"] for v in REPORT["views"]), 474217)
        for v in REPORT["views"]:
            self.assertGreater(v["samples"], 0)
            self.assertLessEqual(v["js_max"], 1)
            self.assertEqual(v["js_depth_changed"], 0)
            self.assertEqual(v["native_numpy_changed"], 0)

    def test_saved_numpy_colors_and_owners(self):
        # Tick the three distinct scene inputs against fixed references, without Node.
        for name in ("phone", "neon", "painted"):
            root = EXAMPLE if name == "painted" else ROOT
            doc = json.loads((root/(name+".json")).read_bytes())
            row = next(v for v in REPORT["views"] if v["scene"] == name)
            view = c.StaticView(doc, *REPORT["size"], False, "numpy", texture_root=root)
            image, ids = view.frame_with_ids(row["camera"])
            self.assertEqual(sha256(image.tobytes()).hexdigest(), row["shaded_rgb"])
            self.assertEqual(sha256(ids.faces.tobytes()).hexdigest(), row["faces"])


@unittest.skipUnless(c.native.threads(), "native renderer required")
class Native(unittest.TestCase):
    def test_all_cameras(self):
        self.assertTrue(hasattr(c.native._LIB, "shade_textures_v1"))
        for name in ("phone", "neon", "painted"):
            root = EXAMPLE if name == "painted" else ROOT
            doc = json.loads((root/(name+".json")).read_bytes())
            view = c.StaticView(doc, *REPORT["size"], False, "native", texture_root=root)
            for row in REPORT["views"]:
                if row["scene"] == name:
                    with self.subTest(view=row["view"]):
                        image, ids = view.frame_with_ids(row["camera"])
                        self.assertEqual(sha256(image.tobytes()).hexdigest(), row["shaded_rgb"])
                        self.assertEqual(sha256(ids.faces.tobytes()).hexdigest(), row["faces"])

    def test_pose_and_seek(self):
        obj = dict(part(mapping="box"), scale=[1.22, .7, .8], rotation=[15, 37, 3],
                   animation=dict(spin=dict(axis=[1, 1, 0], speed=48),
                                  orbit=dict(speed=16, center=[.1, 0, 0])))
        doc = dict(objects=[obj], camera=dict(yaw=20, pitch=15, distance=2, target=[0, 0, 0]))
        view = c.AnimatedView(doc, 128, 96, False, "native", texture_root=EXAMPLE)
        shots = []
        for time in (0, .43, 2., .43):
            frame = view.frame(time)
            fresh = c.StaticView(doc, 128, 96, False, "numpy", time=time, texture_root=EXAMPLE)
            np.testing.assert_equal(np.asarray(frame), np.asarray(fresh.frame()))
            shots.append(frame.tobytes())
        self.assertEqual(len(set(shots)), 3)
        self.assertEqual(shots[1], shots[-1])

    def test_shadows_and_cached_draw(self):
        mesh = c.build(DOC)
        env, cam = DOC["environment"], DOC["camera"]
        regular = c.render(mesh, cam, env, 156, 144, texture_root=EXAMPLE)
        cached = ShadowCache([]).render(mesh, cam, env, 156, 144, texture_root=EXAMPLE)
        self.assertEqual(cached.tobytes(), regular.tobytes())

    def test_repeated_clipped_vertex_tint(self):
        obj = dict(part(mapping="planar", repeat=[3, 2], doubleSided=True, flat=True),
                   shape=dict(type="mesh", positions=[-.8, -.4, 0, .8, -.4, 0, .2, .5, .72],
                              indices=[0, 2, 1], colors=[1, .3, .3, .5, .8, .5, .2, .4, .95]))
        camera = dict(yaw=0, pitch=0, target=[0, 0, 0], distance=1, near=.55, far=5)
        scene = dict(camera=camera, objects=[obj], environment=dict(ground=True))
        draws = [c.StaticView(scene, 140, 96, False, b, texture_root=EXAMPLE).frame_with_ids()
                 for b in ("native", "numpy")]
        self.assertGreater((draws[0][1].faces == 0).sum(), 100)
        self.assertEqual(draws[0][0].tobytes(), draws[1][0].tobytes())

    def test_texture_table_validation(self):
        for image in (np.zeros((0, 2, 3), "u1"), np.zeros((1, 1, 4), "u1"),
                      np.zeros((2, 2, 3), float), CHART[:, ::-1]):
            m = tx.Mapping.create(image, {}, np.array([[-1., -1, -1], [1., 1, 1]]))
            with self.assertRaisesRegex(ValueError, "RGB"):
                c.native._texture_table(1, {0: (m, None)})
