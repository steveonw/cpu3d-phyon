"""Step 07J. Original JS lighting probes and tests of the public frame paths."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import atmosphere as a
import cpu3d as c
from shadow_cache import ShadowCache
import validation

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT/"tests/atmosphere/results"
PROBES = json.loads((RESULTS/"probes.json").read_text())
BACKENDS = ("numpy", "native") if c.native.threads() else ("numpy",)
MEDIA = dict(color="#0c3a48", rayColor="#a6ecff", density=.85, rays=2.6, scale=3.2, speed=.3, far=42)


def scene():
    return dict(camera=dict(position=[.5, 1., 5.], target=[0, 0, 0], fov=66),
                environment=dict(ground=False, fog=None, light=dict(direction=[.5, 1, .25]),
                                 atmosphere=MEDIA.copy()),
                objects=[dict(id="box", shape=dict(type="box"), rotation=[15, 10, 0])])


def inputs(row):
    return [np.array(row["base"], "u1").reshape(5, 7, 3),
            np.array(row["depth"], "f4").reshape(5, 7), np.array(row["col"]),
            np.array(row["row"]), np.array(row["shadow"]).reshape(4, 4), np.array(row["p"])]


class Medium(unittest.TestCase):
    def test_upstream_defaults(self):
        self.assertEqual(validation.atmosphere({}), dict(color="#20586a", rayColor="#bfefff",
                         density=.35, rays=1, scale=3, speed=.3, far=60))
        self.assertIsNone(validation.atmosphere(None))
        doc = scene()
        doc["environment"]["atmosphere"] = dict(color="#abc", rayColor=[1, .5, 0])
        filled = c.prepare(doc).document["environment"]["atmosphere"]
        self.assertEqual((filled["color"], filled["rayColor"]), ("#aabbcc", "#ff8000"))
        self.assertNotIn("speed", doc["environment"]["atmosphere"])

    def test_invalid_media(self):
        for value in (False, [], "water", dict(color="red"), dict(rayColor=[4]),
                      dict(speed=101), dict(scale=0), dict(far=float("nan")), dict(density=-1),
                      dict(rays=True), dict(rays=4.1), dict(far=100001), dict(scale=10001)):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "atmosphere"):
                validation.environment({"atmosphere": value})

    def test_js_inputs(self):
        for probe in PROBES:
            for backend in BACKENDS:
                for mode in ("reference", "high"):
                    for key in ("lit", "clear"):
                        with self.subTest(name=probe["name"], mode=mode, key=key, backend=backend):
                            args = inputs(probe)
                            if key == "clear":
                                args[4] = None
                            actual = a.composite(*args, mode, backend, steps=probe["steps"])
                            np.testing.assert_array_equal(actual.reshape(-1, 3), probe[key])

    def test_invalid_buffers(self):
        for backend in BACKENDS:
            for slot, bad in ((0, np.zeros((5, 7, 4))), (1, np.zeros((5, 6))),
                              (1, np.full((5, 7), -1.)), (2, np.full(7, np.nan)),
                              (3, np.full(5, np.inf)), (4, np.zeros((2, 3))),
                              (4, np.full((4, 4), np.nan)), (5, np.ones(36))):
                args = inputs(PROBES[0])
                args[slot] = bad
                with self.assertRaises(ValueError):
                    a.composite(*args, "high", backend)
            for field, v in ((0, 1e16), (9, 7), (24, -1), (30, np.inf), (32, 0),
                             (34, .01), (35, 1e50), (36, 99)):
                args = inputs(PROBES[0])
                args[5][field] = v
                with self.assertRaises(ValueError):
                    a.composite(*args, "balanced", backend)
            with self.assertRaises(ValueError):
                a.composite(*inputs(PROBES[0]), "high", backend, steps=11)

    def test_no_input_aliases(self):
        args = inputs(PROBES[0])
        originals = deepcopy(args)
        for m in a.MODES:
            for b in BACKENDS:
                image = a.composite(*args, m, b)
                image[:] = 0
                for x, y in zip(args, originals):
                    np.testing.assert_array_equal(x, y)

    def test_dark_and_unblocked(self):
        args = inputs(PROBES[0])
        # Bias a single shadow texel to cover every sample.
        args[4] = np.full((1, 1), 1e6)
        args[5][15:24] = [0, 0, 0, 0, 0, 0, 0, 0, 1]
        for b in BACKENDS:
            for m in ("high", "balanced", "reference"):
                out = a.composite(*args, m, b)
                np.testing.assert_array_equal(out, a.composite(*args, "economy", b))
                clear = a.composite(*args[:4], None, args[5], m, b)
                self.assertTrue(np.any(clear != out))

    def test_bounded_grid(self):
        for b in BACKENDS:
            for scale in (.01, 42/64, 1e4):
                args = inputs(PROBES[0])
                args[5][32] = scale
                args[5][35] = -1.5e10
                out = a.composite(*args, "high", b)
                np.testing.assert_array_equal(out, a.composite(*args, "reference", b))
                if scale == .01:
                    np.testing.assert_array_equal(out, a.composite(*args, "balanced", b))

    def test_depth_extinction(self):
        for b in BACKENDS:
            args = inputs(PROBES[0])
            args[2].fill(0)
            args[3].fill(0)
            rgb, z = args[:2]
            arg = args[5]
            dist = np.minimum(42, 1/np.where(z > 0, z.astype(float), 1/42))
            factor = 1-np.exp(-.085*dist)
            expect = (rgb+(arg[24:27]*255-rgb)*factor[..., None]).astype("u1")
            np.testing.assert_array_equal(a.composite(*args, "economy", b), expect)
            arg[31] = 0
            np.testing.assert_array_equal(a.composite(*args, "high", b), expect)

    def test_single_pixel(self):
        for b in BACKENDS:
            for mode in a.MODES:
                args = inputs(PROBES[0])
                args[:4] = [args[0][:1, :1], args[1][:1, :1], args[2][:1], args[3][:1]]
                self.assertEqual(a.composite(*args, mode, b).shape, (1, 1, 3))

    def test_odd_and_multibatch(self):
        for m in ("high", "balanced", "reference", "economy"):
            args = inputs(PROBES[0])
            args[0] = np.resize(args[0], (263, 257, 3))
            args[1] = np.resize(args[1], (263, 257))
            args[2] = np.linspace(-1, 1, 257)
            args[3] = np.linspace(.5, -.5, 263)
            actual = a.composite(*args, m, "auto")
            np.testing.assert_array_equal(actual, a.composite(*args, m, "numpy"))

    def test_old_native_library(self):
        args = inputs(PROBES[0])
        with patch.object(c.native, "_LIB", object()):
            np.testing.assert_array_equal(a.composite(*args, "high", "native").reshape(-1, 3),
                                          PROBES[0]["lit"])

    def test_live_evidence(self):
        one, eight = [json.loads((RESULTS/f"live-{n}.json").read_text()) for n in (1, 8)]
        self.assertEqual((one.pop("workers"), eight.pop("workers")), (1, 8))
        self.assertEqual(one, eight)
        self.assertEqual((len(one["cases"]), one["pixels"], one["shadow_pixels"]),
                         (22, 12670283, 202793))
        self.assertEqual(one["exact"], ["high", "reference"])
        self.assertEqual(one["conditions"], ["shadow", "no_shadow"])
        self.assertEqual(one["cases"][1]["reference"], one["cases"][10]["reference"])
        for row in one["cases"]:
            self.assertNotEqual(row["reference"], row["no_shadow"])
            self.assertLessEqual(row["balanced"]["max"], 5)


class Frames(unittest.TestCase):
    def test_invalid_mode(self):
        for m in ("auto", True, 2, "fog"):
            with self.assertRaises(ValueError):
                c.AnimatedView(scene(), atmosphere=m)
            with self.assertRaises(ValueError):
                c.StaticView(scene(), atmosphere=m)

    def test_default_and_disabled(self):
        doc = scene()
        for backend in BACKENDS:
            for value in (None, dict(density=0)):
                doc["environment"]["atmosphere"] = value
                ref = c.StaticView(doc, 49, 28, False, backend).frame()
                for m in a.MODES:
                    frame = c.StaticView(doc, 49, 28, False, backend, atmosphere=m).frame()
                    self.assertEqual(frame.tobytes(), ref.tobytes())

    def test_static_render_and_visibility(self):
        doc = scene()
        for b in BACKENDS:
            orig, ids = c.StaticView(doc, 83, 47, True, b).frame_with_ids()
            self.assertGreater(ids.report()["box"]["pixels"], 0)
            for m in a.MODES[1:]:
                still = c.StaticView(doc, 83, 47, True, b, time=2, atmosphere=m)
                image, vis = still.frame_with_ids()
                fresh = c.render(c.build(doc, time=2), doc["camera"], doc["environment"],
                                 83, 47, True, b, atmosphere=m)
                self.assertNotEqual(orig.tobytes(), image.tobytes())
                self.assertEqual(image.tobytes(), fresh.tobytes())
                self.assertEqual(image.tobytes(), still.frame().tobytes())
                np.testing.assert_array_equal(vis.faces, ids.faces)

    def test_water_time_and_seek(self):
        for b in BACKENDS:
            player = c.AnimatedView(scene(), 91, 51, False, b, atmosphere="high")
            x, owners = player.frame_with_ids(2.75)
            y, again = player.frame_with_ids(7.25)
            self.assertNotEqual(x.tobytes(), y.tobytes())
            self.assertEqual(x.tobytes(), player.frame(2.75).tobytes())
            np.testing.assert_array_equal(owners.faces, again.faces)
            self.assertEqual(x.tobytes(), c.StaticView(scene(), 91, 51, False, b, time=2.75,
                                                       atmosphere="reference").frame().tobytes())

    def test_shadow_projection(self):
        doc = scene()
        for backend in BACKENDS:
            mesh = c.build(doc)
            direction = c.unit(np.array(doc["environment"]["light"]["direction"]))
            shadow = c.shadow_pass(mesh, direction, 23, backend)
            matrix, center, scale, xy, _ = c._shadow_projection(mesh[0], direction, 23)
            with patch.object(a, "composite", wraps=a.composite) as spy:
                c._draw(mesh, doc["camera"], doc["environment"], 51, 39, backend, shadow,
                        atmosphere="high")
            p = spy.call_args.args[5]
            projected = (mesh[0] @ p[15:21].reshape(2, 3).T-p[21:23])*p[23]
            np.testing.assert_allclose(projected, xy, atol=1e-10)
            self.assertEqual(spy.call_args.args[4].shape, (23, 23))

    def test_fog_and_camera_overrides(self):
        doc = scene()
        doc["environment"]["fog"] = dict(near=2, far=8)
        for b in BACKENDS:
            view = c.StaticView(doc, 59, 37, False, b, atmosphere="high")
            cam = dict(yaw=45, fov=36, pitch=13)
            self.assertNotEqual(view.frame().tobytes(), view.frame(cam).tobytes())
            doc2 = deepcopy(doc)
            doc2["environment"]["fog"] = None
            other = c.StaticView(doc2, 59, 37, False, b, atmosphere="high")
            self.assertNotEqual(view.frame().tobytes(), other.frame().tobytes())

    @unittest.skipUnless(c.native.threads(), "native renderer required")
    def test_cached_shadow_and_seagrass(self):
        doc = json.loads((ROOT/"seagrass.json").read_bytes())
        player = c.AnimatedView(doc, 161, 91, True, "native", atmosphere="high")
        cache = ShadowCache([])
        for t in (1.37, 6., 1.37):
            cam = c.camera_at(player._base, t)
            frame, owners = player.frame_with_ids(t, cam)
            cached, other = cache.render(player.mesh_at(t), cam, doc["environment"], 161, 91,
                                         capture=True, atmosphere="high")
            self.assertEqual(frame.tobytes(), cached.tobytes())
            np.testing.assert_array_equal(owners.faces, other.faces)
