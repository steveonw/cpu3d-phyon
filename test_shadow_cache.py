"""Step 05E. Split and regional shadow maps for interleaved casters."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np

import cpu3d
from shadow_cache import ShadowCache

LAB = Path(__file__).resolve().parent/"tests/castle"
sys.path.insert(0, str(LAB))
try:
    from check_shadows import DOC, FLAGS, CHECKPOINTS, TIMES, controls, off_camera, pair, verify
    from report_shadows import summarize
finally:
    sys.path.pop(0)

DATA = LAB/"shadows"


class ShadowEvidence(unittest.TestCase):
    def test_limits(self):
        for value in (float("nan"), 0, -1, 1.01):
            with self.assertRaises(ValueError):
                ShadowCache([], max_fraction=value)
        self.assertEqual(ShadowCache(FLAGS).depth_bytes, 0)

    def test_recorded_summary(self):
        self.assertEqual(summarize(DATA), json.loads((DATA/"summary.json").read_text()))

    def test_incomplete_trial_and_stale_footprint(self):
        with TemporaryDirectory() as tmp:
            dest = Path(tmp)
            for name in ("workers-1.json", "workers-8.json", "checks.json"):
                (dest/name).write_bytes((DATA/name).read_bytes())
            timing = dest/"workers-8.json"
            raw = json.loads(timing.read_text())
            raw["trials"][2]["region"]["frame_ns"].pop()
            timing.write_text(json.dumps(raw))
            with self.assertRaisesRegex(ValueError, "360 positive"):
                summarize(dest)
            trace = dest/"checks.json"
            checks = json.loads(trace.read_text())
            checks["sweep"]["trace"][1]["restored"] = 0
            trace.write_text(json.dumps(checks))
            with self.assertRaisesRegex(ValueError, "restoration"):
                summarize(dest)

    def test_saved_sequence(self):
        checks = json.loads((DATA/"checks.json").read_text())
        rows = checks["sweep"]["trace"]
        self.assertEqual([r["time"] for r in rows], TIMES)
        self.assertEqual([(r["time"], r["hidden"]) for r in checks["removals"]],
                         [(TIMES[i], key) for i in CHECKPOINTS for key in FLAGS])
        self.assertEqual(sum(r["changed_texels"] for r in rows), checks["sweep"]["changed_texels"])
        self.assertGreater(sum(r["stale_rgb"] for r in rows), 0)


@unittest.skipUnless(cpu3d.native.threads(), "Requires native shadow rasterization")
class CachedShadows(unittest.TestCase):
    def test_saved_castle_poses(self):
        state = cpu3d.prepare(DOC)
        caches = pair()
        previous_area = 0
        for i in CHECKPOINTS:
            state = cpu3d.prepare(state, time=TIMES[i])
            verify(cpu3d.build(state), DOC, caches)
            c = caches["region"]
            self.assertEqual(c.path, "region")
            self.assertEqual(c.restored, previous_area)
            self.assertEqual(c.depth_bytes, 8*(1024**2+c.drawn))
            self.assertEqual(caches["split"].depth_bytes, 8*1024**2)
            self.assertEqual(c.rebuilds, 1)
            previous_area = c.drawn

    def test_edit_fallback_and_recovery(self):
        report = controls()
        self.assertEqual(report, json.loads((DATA/"checks.json").read_text())["controls"])
        self.assertEqual({r["path"] for r in report},
                         {"dynamic", "projection", "no-static", "static", "empty", "area"})

    def test_off_camera(self):
        self.assertEqual(off_camera(), dict(caster_pixels=0, receiver_changes=[504, 324, 324]))

    def test_draw_api_and_capture(self):
        base = cpu3d.prepare(DOC)
        c = ShadowCache(FLAGS)
        for t in (0, .375, .75, .375):
            mesh = cpu3d.build(base, time=t)
            actual, vis = c.render(mesh, DOC["camera"], DOC["environment"], 360, 200, capture=True)
            expected, ids = cpu3d.StaticView(mesh.records, 360, 200, backend="native").frame_with_ids()
            np.testing.assert_array_equal(np.asarray(actual), np.asarray(expected))
            np.testing.assert_array_equal(vis.faces, ids.faces)
            self.assertIs(vis.records, mesh.records)
            self.assertEqual(c.path, "region")
        self.assertEqual(c.rebuilds, 1)
        self.assertIsNone(c.update(cpu3d.build(dict(objects=[], environment=dict(ground=False))), {}))

    def test_undeclared_mover_rebuilds(self):
        # A moving object accidentally classified as static must cause a miss.
        cache = ShadowCache(FLAGS[1:])
        for i, time in enumerate((0, .375, 1.125), 1):
            verify(cpu3d.build(DOC, time=time), DOC, {"partial": cache}, size=(160, 90))
            self.assertEqual(cache.rebuilds, i)

    def test_partial_cast_switch_and_id_types(self):
        doc = cpu3d.prepare(DOC).edit_copy()
        a, b = (next(o for o in doc["objects"] if o["id"] == key) for key in FLAGS[:2])
        a["id"], b["id"] = 5, "5"
        caches = pair([5, "5", *FLAGS[2:]])
        for i, flag in enumerate((a, b, a, b)):
            flag["material"]["castShadow"] = i >= 2
            verify(cpu3d.build(doc, time=i/5), doc, caches, size=(192, 108))
        self.assertTrue(all(c.rebuilds == 1 for c in caches.values()))

    def test_disappearance_and_return(self):
        state = cpu3d.prepare(DOC, time=.375)
        caches = pair()
        for key in FLAGS:
            doc = state.edit_copy()
            doc["objects"] = [o for o in doc["objects"] if o["id"] != key]
            for mesh in (cpu3d.build(doc, time=.375), cpu3d.build(state)):
                verify(mesh, DOC, caches, size=(192, 108))
                self.assertEqual(caches["region"].rebuilds, 1)


if __name__ == "__main__":
    unittest.main()
