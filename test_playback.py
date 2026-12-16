"""Step 06B. Exact animated snapshots, visibility, fallbacks and evidence."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import cpu3d as c

ROOT = Path(__file__).resolve().parent
for folder in ("kai", "playback"):
    sys.path.insert(0, str(ROOT/"tests"/folder))
try:
    import run_kai
    import report_playback as report
finally:
    for folder in ("kai", "playback", "castle"):
        sys.path.remove(str(ROOT/"tests"/folder))


def scene(name):
    return json.loads((ROOT/(name+".json")).read_text())


def small(*, floor=False, flat=False):
    orbit = dict(speed=30, axis=[.2, 1, 0], center=[.4, 0, 0])
    boxes = []
    for i in range(4):
        obj = dict(id=i, shape=dict(type="box"), position=[i-1.5, .6, 0],
                   scale=[.7, 1, .35], rotation=[10, 15, 0],
                   material=dict(flat=flat and i == 2, doubleSided=i == 3))
        if i != 1:
            obj["animation"] = dict(orbit=orbit)
        boxes.append(obj)
    return dict(objects=boxes, environment=dict(ground=floor, fog=dict(near=0, far=9)))


def check_mesh(test, actual, expected):
    test.assertEqual(actual.records.instances, expected.records.instances)
    test.assertEqual(actual.records.time, expected.records.time)
    for got, ref in zip((*actual, actual.flat_normals, actual.modes),
                        (*expected, expected.flat_normals, expected.modes), strict=True):
        if ref is None:
            test.assertIsNone(got)
        else:
            np.testing.assert_array_equal(got, ref)
            test.assertEqual(got.dtype, ref.dtype)


class Fallback(unittest.TestCase):
    def test_numpy_and_document_edit(self):
        doc = small()
        player = c.AnimatedView(doc, 96, 54, backend="numpy", shadows=False)
        self.assertIsNone(player._plan)
        before = player.frame(.25)
        doc["objects"][0]["visible"] = False
        np.testing.assert_array_equal(player.frame(.25), before)
        replacement = c.AnimatedView(doc, 96, 54, backend="numpy", shadows=False)
        check_mesh(self, replacement.mesh_at(.25), c.build(c.prepare(doc), time=.25))
        self.assertLess(len(replacement.mesh_at(.25)[0]), len(player.mesh_at(.25)[0]))

    def test_unrecognized_kai_asset(self):
        with tempfile.TemporaryDirectory() as folder:
            p = Path(folder)
            (p/run_kai.MODELS["full"][0]).write_bytes(b"wrong revision")
            with self.assertRaisesRegex(ValueError, "Use kai_r2_final"):
                run_kai.load(p, "full")


@unittest.skipUnless(c.native.threads(), "Native playback required")
class Playback(unittest.TestCase):
    def player(self, doc):
        view = c.AnimatedView(doc, 160, 90, backend="native")
        self.assertIsNotNone(view._plan, "Rebuild the optional native library")
        return view

    def test_chess_shared_orbit(self):
        base = c.prepare(scene("chess"))
        view = self.player(base)
        self.assertIsNotNone(view._plan.orbit)
        self.assertEqual(len(view._plan.spans), 2)
        for t in (0, .5, 1.23, 15, 60, 15, -5, 0):
            check_mesh(self, view.mesh_at(t), c.build(base, time=t))

    def test_castle_sparse_swing(self):
        base = c.prepare(scene("castle"), time=.375)
        view = self.player(base)
        self.assertIsNone(view._plan.orbit)
        ranges = view._plan.spans
        self.assertEqual(sum(ranges[:, 3]-ranges[:, 2]), 32)
        for t in (.375, 0, -.4, 3, 12, .375):
            check_mesh(self, view.mesh_at(t), c.build(base, time=t))

    def test_snapshots_and_failed_seek(self):
        base = c.prepare(small(flat=True))
        view = self.player(base)
        first = view.mesh_at(2)
        old = [a.copy() for a in (*first, first.modes, first.flat_normals)]
        for t in (False, "1", float("nan"), 1e308):
            with self.assertRaises(ValueError):
                view.mesh_at(t)
        with patch.object(view._plan, "kernel", return_value=1):
            with self.assertRaisesRegex(ValueError, "mesh range"):
                view.mesh_at(5)
        second = view.mesh_at(6)
        check_mesh(self, second, c.build(base, time=6))
        for x, prior in zip((*first, first.modes, first.flat_normals), old, strict=True):
            self.assertFalse(x.flags.writeable)
            np.testing.assert_array_equal(x, prior)
        for col in (1, 3, 4):
            self.assertIs(first[col], second[col])
        self.assertIsNot(first[2], second[2])

    def test_ground_clipping_and_visibility(self):
        doc = small(floor=True, flat=True)
        view = self.player(doc)
        camera = dict(yaw=32, pitch=10, target=[0, .4, 0], distance=.7)
        for t in (1., 0., 2.25, 1.):
            check_mesh(self, view.mesh_at(t), c.build(c.prepare(doc), time=t))
            image, ids = view.frame_with_ids(t, camera)
            old = c.StaticView(doc, 160, 90, time=t, backend="native")
            reference, owners = old.frame_with_ids(camera)
            np.testing.assert_array_equal(image, reference)
            np.testing.assert_array_equal(ids.faces, owners.faces)
            np.testing.assert_array_equal(ids.object_ids(), owners.object_ids())

    def test_no_flat_and_hidden_mover(self):
        doc = small()
        doc["objects"][0]["visible"] = False
        doc["objects"][2]["animation"]["swing"] = {}
        base = c.prepare(doc)
        view = self.player(base)
        self.assertIsNone(view._plan.orbit)
        for t in (0, .7, -3, 2):
            check_mesh(self, view.mesh_at(t), c.build(base, time=t))

    def test_static_empty_and_no_shadows(self):
        for objects in ([], [small()["objects"][1]]):
            doc = dict(objects=objects, environment=dict(ground=False))
            view = c.AnimatedView(doc, 64, 40, shadows=False, backend="native")
            ref = c.StaticView(doc, 64, 40, shadows=False, backend="native")
            np.testing.assert_array_equal(view.frame(4), ref.frame())

    def test_old_native_library(self):
        base = c.prepare(small())
        with patch.object(c.native, "_LIB", object()):
            view = c.AnimatedView(base, backend="native")
        self.assertIsNone(view._plan)
        check_mesh(self, view.mesh_at(.8), c.build(base, time=.8))

    def test_kai_adapter_uses_vertex_colors(self):
        v = np.array([[-.25,.3,0], [.25,.3,0], [0,.8,0]], dtype="f4")
        f = np.array([[0,1,2]], dtype="i8")
        view = run_kai.ColoredPreview((v, f, np.eye(3, dtype="f4")), 160, 90)
        rgb, ids = view.frame_with_ids()
        self.assertGreater(int((ids.faces==0).sum()), 100)
        self.assertEqual(set(rgb[ids.faces==0].argmax(axis=1)), {0,1,2})
        self.assertEqual(ids.report()["kai"]["pixels"], int((ids.faces==0).sum()))


class Evidence(unittest.TestCase):
    playback = ROOT/"tests/playback/results"
    kai = ROOT/"tests/kai/results"

    def test_exact_report(self):
        self.assertEqual(report.summarize(self.playback, self.kai),
                         report.read(self.playback/"summary.json"))

    def test_reject_altered_color_or_timer(self):
        d = report.read(self.playback/"chess-8.json")
        d["trials"][1]["rgb_sha256"] = "changed"
        with self.assertRaisesRegex(ValueError, "RGB"):
            report.playback(d, "chess", 8)
        d["trials"][1]["rgb_sha256"] = d["trials"][0]["rgb_sha256"]
        d["trials"][0]["samples_ns"]["dynamic"][0].append(1)
        with self.assertRaisesRegex(ValueError, "stage coverage"):
            report.playback(d, "chess", 8)

    def test_reject_wrong_model_and_empty_view(self):
        d = report.read(self.kai/"full-8.json")
        with self.assertRaisesRegex(ValueError, "asset"):
            report.character(dict(d, blob="wrong"), "full", 8)
        d["coverage"][17] = 0
        with self.assertRaisesRegex(ValueError, "sweep"):
            report.character(d, "full", 8)

    def test_mesh_diagnostic(self):
        from statistics import median
        data = report.read(self.playback/"parts.json")
        for name, nfaces in (("chess", 40224), ("castle", 4703)):
            d = data[name]
            self.assertEqual(len(d["samples_ns"]), 120)
            self.assertEqual(len(d["foreground"]), 120)
            self.assertEqual(len(d["peak_over_mean_row_hits"]), 120)
            self.assertTrue(all(0 < n <= 960*540 for n in d["foreground"]))
            self.assertTrue(all(1 <= n <= 8 for n in d["peak_over_mean_row_hits"]))
            self.assertEqual(d["corner_and_cross_bytes"], nfaces*(9+3)*8)
            self.assertEqual(d["medians_ms"], [report.ms(median(col)) for col in
                                              zip(*d["samples_ns"], strict=True)])
