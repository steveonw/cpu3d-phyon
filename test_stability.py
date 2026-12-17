"""Step 08A.1. Stabilize light sampling without freezing real shadow motion."""
from copy import deepcopy
from dataclasses import FrozenInstanceError
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

import cpu3d as c
from shadow_cache import ShadowCache

ROOT = Path(__file__).resolve().parent
HERE = ROOT/"tests/stability"
BACKENDS = ("numpy", "native") if c.native.threads() else ("numpy",)


def scene(name):
    return json.loads((HERE/(name+".json")).read_bytes())


def changes(a, b):
    delta = np.abs(np.asarray(a, dtype=int)-np.asarray(b, dtype=int)).max(axis=2)
    return int((delta > 0).sum()), int((delta >= 8).sum()), int(delta.max())


class ShadowPlanning(unittest.TestCase):
    def test_union_and_order(self):
        d = scene("globe")
        original = deepcopy(d)
        base = c.prepare(d, time=.375)
        samples = [0, .25, 1, .5, 2]
        fit = c.fit_shadow(base, reversed(samples))
        snapshots = [c.prepare(base, time=t) for t in samples]
        self.assertEqual(fit, c.fit_shadow_scenes(snapshots))
        self.assertEqual(fit, c.fit_shadow(d, samples+[0]))
        self.assertEqual(d, original)
        self.assertEqual(base.time, .375)
        with self.assertRaises(FrozenInstanceError):
            fit.high = (0, 1)
        # Independent projection of the concatenated poses.
        all_v = np.vstack([p.vertices for p in snapshots])
        light = c.unit(np.array(d["environment"]["light"]["direction"]))
        m, center, scale, xy, depth = c._shadow_projection(all_v, light, 256)
        start = 0
        for p in snapshots:
            stop = start + len(p.vertices)
            got = c._shadow_projection(p.vertices, light, 256, fit)
            for a, b in zip(got, (m, center, scale, xy[start:stop], depth[start:stop])):
                np.testing.assert_allclose(a, b, atol=1e-12, rtol=0)
            start = stop

    def test_one_pose_and_ground(self):
        d = scene("panel")
        d["environment"]["ground"] = True
        d["objects"][0]["material"]["castShadow"] = False
        fit = c.fit_shadow(d, [1])
        m = c.build(d, time=1)
        a = c._shadow_for(m, d["environment"], "numpy")
        b = c._shadow_for(m, d["environment"], "numpy", fit)
        for x, y in zip(a.projection, b.projection):
            np.testing.assert_array_equal(x, y)

    def test_bounds_and_padding(self):
        d = scene("globe")
        view = c.AnimatedView(d, 70, 49, shadow_fit=c.fit_shadow(d, [0, 2]))
        first = view.frame(0)
        with self.assertRaisesRegex(ValueError, "exceeds shadow fit"):
            view.frame(1)
        self.assertEqual(first.tobytes(), view.frame(0).tobytes())
        padded = c.fit_shadow(d, [0, 2], padding=.02)
        self.assertEqual(c.StaticView(d, 70, 49, time=1, shadow_fit=padded).frame().size, (70, 49))

    def test_distinct_documents(self):
        a = scene("globe")
        b = deepcopy(a)
        b["objects"][1].pop("animation")
        b["objects"][1]["position"][0] = 4.01
        fit = c.fit_shadow_scenes([a, b])
        self.assertEqual(fit, c.fit_shadow(a, [0, 1]))
        for backend in BACKENDS:
            pair = [c.StaticView(x, 96, 96, backend=backend, shadow_fit=fit).frame() for x in (a, b)]
            np.testing.assert_array_equal(*pair)

    def test_invalid_sample_lists(self):
        for times in ([], "", {}, None, 0, [False], [None], [float("nan")], [float("inf")]):
            with self.subTest(times=times), self.assertRaises(ValueError):
                c.fit_shadow(scene("panel"), times)
        for pad in (-1, True, float("inf"), float("nan")):
            with self.assertRaises(ValueError):
                c.fit_shadow(scene("globe"), [0], padding=pad)

    def test_invalid_fit(self):
        for direction, lo, hi in [((0, 0, 0), (0, 0), (1, 1)), ((0, 1, 0), (1, 0), (0, 1)),
                                  ((0, 1, 0), (0, 0), (float("nan"), 1)), ((0, 1, 0), (0,), (1, 1))]:
            with self.assertRaises(ValueError):
                c.ShadowFit(direction, lo, hi)
        with self.assertRaises(ValueError):
            c.StaticView(scene("panel"), 64, 64, shadow_fit=True)
        with self.assertRaises(ValueError):
            c.shadow_pass(c.build(scene("panel")), c.unit(np.array([1, 0, 1])), 8,
                          shadow_fit=c.fit_shadow(scene("panel"), [0, 1]))

    def test_lighting(self):
        d = scene("panel")
        fit = c.fit_shadow(d, [0, 1])
        other = deepcopy(d)
        light = other["environment"]["light"]
        light.update(direction=[2, 0, 2], intensity=1.5)
        c.StaticView(other, 64, 64, shadow_fit=fit)
        light["direction"] = [0, 1, 0]
        with self.assertRaisesRegex(ValueError, "direction"):
            c.fit_shadow_scenes([d, other])
        with self.assertRaisesRegex(ValueError, "direction"):
            c.StaticView(other, 64, 64, shadow_fit=fit)
        light["direction"] = [0, 0, 0]
        with self.assertRaisesRegex(ValueError, "nonzero"):
            c.fit_shadow(other, [0])

    def test_hidden_and_empty(self):
        d = scene("globe")
        d["objects"][1]["visible"] = False
        self.assertEqual(c.fit_shadow(d, [0]), c.fit_shadow(d, [0, 1]))
        d["objects"].clear()
        with self.assertRaisesRegex(ValueError, "nonempty"):
            c.fit_shadow(d, [0])
        fit = c.fit_shadow_scenes([d, scene("globe")])
        _, ids = c.StaticView(d, 32, 32, shadow_fit=fit).frame_with_ids()
        self.assertEqual(ids.report(), {})

    def test_exact_agent_probe(self):
        doc = scene("globe")
        fit = c.fit_shadow(doc, [0, 1])
        for backend in BACKENDS:
            for plan, expected in ((None, (12222, 1422, 25)), (fit, (0, 0, 0))):
                player = c.AnimatedView(doc, 384, 384, backend=backend, shadow_fit=plan)
                a, initial = player.frame_with_ids(0)
                b, moved = player.frame_with_ids(1)
                self.assertEqual(changes(a, b), expected)
                self.assertEqual(initial.report()["globe"]["pixels"], 77526)
                self.assertEqual(moved.report()["offscreen"]["pixels"], 0)
                np.testing.assert_array_equal(initial.faces, moved.faces)
                np.testing.assert_array_equal(a, player.frame(0))

    def test_real_off_camera_shadow(self):
        doc = scene("panel")
        fit = c.fit_shadow(doc, [0, 1, 2])
        for backend in BACKENDS:
            player = c.AnimatedView(doc, 96, 96, backend=backend, shadow_fit=fit)
            a, first = player.frame_with_ids(0)
            b, second = player.frame_with_ids(1)
            np.testing.assert_array_equal(first.faces, second.faces)
            self.assertEqual(first.report()["caster"]["pixels"], 0)
            self.assertEqual(changes(a, b)[0], 504)
            for t, image in ((0, a), (1, b), (2, a)):
                raw = c.render(c.build(doc, time=t), doc["camera"], doc["environment"],
                               96, 96, backend=backend, shadow_fit=fit)
                np.testing.assert_array_equal(raw, image)
                np.testing.assert_array_equal(raw, c.StaticView(doc, 96, 96, time=t, backend=backend).frame())

    def test_depth_updates_and_reference(self):
        d = scene("panel")
        fit = c.fit_shadow(d, [0, 1])
        light = c.unit(np.array([1, 0, 1]))
        for ref in (False, True):
            a, b = [c.shadow_pass(c.build(d, time=t), light, 128, reference=ref,
                                  shadow_fit=fit).projection for t in (0, 1)]
            for x, y in zip(a[:3], b[:3]):
                np.testing.assert_array_equal(x, y)
            self.assertTrue(np.any(a[3] != b[3]))

    def test_shadow_disable_and_atmosphere(self):
        d = scene("globe")
        d["environment"]["atmosphere"] = dict(density=.5, rays=2, speed=0)  # Isolate the projection from moving shafts.
        fit = c.fit_shadow(d, [0, 1])
        for backend in BACKENDS:
            for shadows in (True, False):
                v = c.AnimatedView(d, 96, 72, shadows, backend, shadow_fit=fit, atmosphere="high")
                a, ids = v.frame_with_ids(0)
                b, after = v.frame_with_ids(1)
                np.testing.assert_array_equal(a, b)
                np.testing.assert_array_equal(ids.faces, after.faces)

    def test_cli(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)/"out.png"
            command = [sys.executable, str(ROOT/"cpu3d.py"), str(HERE/"globe.json"), "--time", "1",
                       "--width", "80", "--height", "60", "-o", str(dest), "--shadow-times", "0"]
            bad = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertIn("exceeds shadow fit", bad.stderr)
            subprocess.run(command+["1"], check=True, capture_output=True)
            d = scene("globe")
            with Image.open(dest) as image:
                expected = c.StaticView(d, 80, 60, time=1, shadow_fit=c.fit_shadow(d, [0, 1]))
                np.testing.assert_array_equal(image, expected.frame())


class LiveShadows(unittest.TestCase):
    def test_upstream_decisions(self):
        sys.path.insert(0, str(HERE))
        try:
            from check_reference import compare
        finally:
            sys.path.pop(0)
        rows = json.loads((HERE/"results/upstream.json").read_bytes())
        self.assertEqual(len(rows), 30)
        compare(rows)

    def test_live_globe(self):
        d = scene("globe")
        for backend in BACKENDS:
            v = c.AnimatedView(d, 384, 384, backend=backend, shadow_fit="live")
            a, ids = v.frame_with_ids(0)
            b, other = v.frame_with_ids(1)
            self.assertEqual(changes(a, b), (0, 0, 0))
            np.testing.assert_array_equal(ids.faces, other.faces)
            isolated = dict(d, objects=d["objects"][:1])
            np.testing.assert_array_equal(a, c.StaticView(isolated, 384, 384, backend=backend,
                                                          shadow_fit="live").frame())

    def test_live_panel(self):
        d = scene("panel")
        for backend in BACKENDS:
            v = c.AnimatedView(d, 96, 96, backend=backend, shadow_fit="live")
            a, ids = v.frame_with_ids(0)
            b, other = v.frame_with_ids(1)
            self.assertEqual(changes(a, b)[0], 570)
            np.testing.assert_array_equal(ids.faces, other.faces)
            self.assertEqual(ids.report()["caster"]["pixels"], 0)
            np.testing.assert_array_equal(v.frame(2), a)

    def test_no_casters_reset(self):
        d = scene("globe")
        history = c.ShadowTracker()
        c.StaticView(d, 48, 48, shadow_fit=history)
        self.assertIsNotNone(history.current)
        d["objects"][0]["material"]["castShadow"] = False
        without = c.StaticView(d, 48, 48, shadow_fit=history)
        self.assertIsNone(history.current)
        np.testing.assert_array_equal(without.frame(), c.StaticView(d, 48, 48, False).frame())

    def test_hysteresis_and_reset(self):
        d = scene("globe")
        history = c.ShadowTracker()
        def size(scale):
            d["objects"][0]["scale"] = [scale]*3
            return history.update(c.build(d), [0, 1, 0]).radius
        a = size(1.)
        self.assertAlmostEqual(size(1.15), a*1.25)
        self.assertAlmostEqual(size(1.), a*1.25)
        history.reset()
        self.assertAlmostEqual(size(1.), a)
        self.assertLess(size(.65), a)

    def test_wide_single_map_guard(self):
        d = scene("globe")
        d["objects"] = [dict(d["objects"][0], id=i, position=[x, 0, 0])
                        for i, x in enumerate((-97., 102.))]
        mesh = c.build(d)
        history = c.ShadowTracker()
        light = np.array([0., 0., 1.])
        fit = history.update(mesh, light, 64)
        xy = c._shadow_projection(mesh[0], light, 64, fit)[3]
        self.assertTrue(np.all((xy >= 2) & (xy <= 62)))

    def test_no_unbounded_projection(self):
        d = scene("globe")
        d["objects"][1].pop("animation")
        d["objects"][1]["position"][0] = 1e6
        c.StaticView(d, 48, 48, shadow_fit="live").frame()
        with self.assertRaises(ValueError):
            c.StaticView(d, 48, 48, shadow_fit="invalid")

    def test_floor_and_vertical_light(self):
        d = dict(objects=[], environment=dict(ground=True, light=dict(direction=[0, 1, 0])))
        tracker = c.ShadowTracker()
        c.StaticView(d, 48, 48, shadow_fit=tracker)
        matrix, uv, scale = tracker.current.parameters(1024)
        np.testing.assert_array_equal(matrix.T @ matrix, np.eye(3))
        self.assertGreater(scale, 0)
        self.assertTrue(np.isfinite(uv).all())


@unittest.skipUnless(c.native.threads(), "native cache and gallery")
class StableNative(unittest.TestCase):
    def test_live_cache_noncasters(self):
        d = scene("globe")
        s = c.prepare(d)
        env = s.document["environment"]
        cache = ShadowCache([], shadow_fit="live")
        a = cache.update(c.build(s), env, 128)[3].copy()
        b = cache.update(c.build(s, time=1), env, 128)[3]
        np.testing.assert_array_equal(a, b)
        self.assertEqual(cache.rebuilds, 1)
        d["objects"][0]["material"]["castShadow"] = False
        self.assertIsNone(cache.update(c.build(d), env))
        self.assertEqual(cache.path, "no-casters")

    def test_live_cache_reprojection(self):
        d = scene("panel")
        env = d["environment"]
        cache = ShadowCache(["caster"], shadow_fit="live")
        history = c.ShadowTracker()
        light = c.unit(np.array([1., 0., 1.]))
        obj = d["objects"][1]
        obj.pop("animation")
        for x in (2., 2.5, 9., 9.1, 2., 2.1):
            obj["position"][0] = x
            mesh = c.build(d)
            expected = c.shadow_pass(mesh, light, 256, "native", shadow_fit=history)
            actual = cache.update(mesh, env, 256)
            for got, want in zip(actual, expected):
                np.testing.assert_array_equal(got, want)
        self.assertGreater(cache.rebuilds, 1)

    def test_cached_and_full_paths(self):
        for name, mover, region, fraction, path in (("globe", "offscreen", True, .25, "static"),
                                                   ("panel", "caster", True, .25, "region"),
                                                   ("panel", "caster", False, .25, "split"),
                                                   ("panel", "caster", True, .001, "area")):
            d = scene(name)
            fit = c.fit_shadow(d, [0, 1])
            cache = ShadowCache([mover], shadow_fit=fit, regional=region, max_fraction=fraction)
            v = c.AnimatedView(d, 128, 96, shadow_fit=fit)
            for t in (0, 1, .4, 2, 1):
                a, ids = cache.render(v.mesh_at(t), d["camera"], d["environment"], 128, 96, capture=True)
                b, owners = v.frame_with_ids(t)
                self.assertEqual(cache.path, path)
                np.testing.assert_array_equal(a, b)
                np.testing.assert_array_equal(ids.faces, owners.faces)

    def test_cache_reject_and_recover(self):
        d = scene("globe")
        cache = ShadowCache(["offscreen"], shadow_fit=c.fit_shadow(d, [0]))
        env = d["environment"]
        a = cache.update(c.build(d), env, 128)[3].copy()
        with self.assertRaisesRegex(ValueError, "exceeds"):
            cache.update(c.build(d, time=1), env, 128)
        np.testing.assert_array_equal(a, cache.update(c.build(d), env, 128)[3])
        self.assertEqual(cache.rebuilds, 1)
        cache.shadow_fit = c.fit_shadow(d, [0, 1])
        cache.update(c.build(d, time=1), env, 128)
        self.assertEqual(cache.rebuilds, 2)

    def test_orrery_and_backward_seek(self):
        d = scene("orrery")
        fit = c.fit_shadow(d, [0, 1.5, 3, 6, 12, 18, 24])
        v = c.AnimatedView(d, 224, 160, shadow_fit=fit)
        first = v.frame(0)
        for t in (1.5, 6, 24, 3, 0):
            frame, ids = v.frame_with_ids(t)
            raw, owners = c.StaticView(d, 224, 160, time=t, shadow_fit=fit).frame_with_ids()
            np.testing.assert_array_equal(frame, raw)
            np.testing.assert_array_equal(ids.faces, owners.faces)
            if t in (24, 0):
                np.testing.assert_array_equal(first, frame)

    def test_wind_with_shaft_shadows(self):
        s = c.prepare(json.loads((ROOT/"seagrass.json").read_bytes()))
        fit = c.fit_shadow(s, [0, 3.25])
        cache = ShadowCache([s.instances[i].object_id for i in s.motion_slots], shadow_fit=fit)
        v = c.AnimatedView(s, 144, 96, shadow_fit=fit, atmosphere="high")
        for t in (0, 3.25, 0):
            actual = cache.render(v.mesh_at(t), s.document["camera"], s.document["environment"],
                                  144, 96, atmosphere="high")
            np.testing.assert_array_equal(actual, v.frame(t))


if __name__ == "__main__":
    unittest.main()
