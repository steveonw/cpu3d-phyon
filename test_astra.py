"""Controls for Step 03A, including measurements that should fail validation."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

import numpy as np
import cpu3d

LAB = Path(__file__).parent / "tests/astra"
sys.path.insert(0, str(LAB))
try:
    from bench import check, fingerprints, id_hash, reusable
    from run import MODES
    from scenes import CAMERA, ENV, objects
    from summarize import summarize, timing
finally:
    sys.path.pop(0)


def room():
    return dict(camera=dict(CAMERA), environment=deepcopy(ENV), objects=objects("room"))


def prepare(doc, width=73):
    return cpu3d.StaticView(doc, width, 45, shadows=False, backend="numpy")


class TestAstra(unittest.TestCase):
    def test_pixel_controls(self):
        doc = room()
        view = prepare(doc)
        image, owners = view.frame_with_ids()
        depth = cpu3d.camera_pass(view._mesh, doc["camera"], 73, 45, "numpy")[3]
        expected = fingerprints(image, depth, owners) + [id_hash(owners)]
        rgb = np.array(image)
        rgb[0, 0, 0] ^= 1
        bad_depth = depth.copy()
        bad_depth[0] = np.nextafter(bad_depth[0], np.float32(np.inf))
        wrong = owners.faces.copy()
        wrong[0, 0] = 0 if wrong[0, 0] == -1 else -1
        bad = type(owners)(view.records, wrong)
        doc["objects"][0]["id"] = "replacement"
        renamed = type(owners)(cpu3d.prepare(doc), owners.faces)
        corrupted = fingerprints(rgb, bad_depth, bad) + [id_hash(renamed)]
        for i, label in enumerate(("RGB", "depth", "faces", "IDs")):
            sample = expected.copy()
            sample[i] = corrupted[i]
            with self.assertRaisesRegex(AssertionError, label):
                check(sample, expected, "deliberate corruption")

    def test_reuse_rejects_camera_light_resolution_and_shadow_edits(self):
        doc = room()
        view = prepare(doc)
        old = (view, doc["camera"], None, None)
        self.assertIsNone(reusable(None, view, doc["camera"]))
        self.assertIsNone(reusable(old, view, dict(doc["camera"], pitch=45)))
        self.assertIsNone(reusable(old, prepare(doc, 74), doc["camera"]))
        doc["environment"]["light"]["intensity"] = 2
        self.assertIsNone(reusable(old, prepare(doc), doc["camera"]))
        other = prepare(room())
        other._shadow = object()
        self.assertIsNone(reusable(old, other, doc["camera"]))
        np.testing.assert_array_equal(reusable(old, view, doc["camera"]), 1)

    def test_reuse_is_per_face_and_per_instance(self):
        doc = room()
        view = prepare(doc)
        old = (view, doc["camera"], None, None)
        for field, value in [("position", [1, 1, -3]), ("id", "different"),
                             ("material", dict(color="#55ee88")), ("shape", dict(type="box"))]:
            edit = deepcopy(doc)
            edit["objects"][0][field] = value
            keep = reusable(old, prepare(edit), edit["camera"])
            np.testing.assert_array_equal(keep[:12], 0)
            np.testing.assert_array_equal(keep[12:], 1)
        doc["objects"][0]["visible"] = False
        np.testing.assert_array_equal(reusable(old, prepare(doc), doc["camera"]), 0)

    def test_paired_laps_and_bad_samples(self):
        laps = [[j*1_000_000 for j in range(1, 21)] for _ in MODES]
        base = [[v*2 for v in lap] for lap in laps]
        self.assertEqual(timing(laps, base, 20), dict(median_ms=10.5, p95_ms=19.,
                                                    paired_gain_pct=50., faster_laps=7))
        for bad in (laps[:-1], [[]]+laps[1:], [[0]*20]+laps[1:]):
            with self.assertRaises(ValueError):
                timing(bad, base, 20)

    def test_published_evidence_and_worker_mismatch(self):
        folder = LAB / "results"
        result = summarize(folder)
        self.assertEqual(result["timed_draws"], 9408)
        self.assertEqual(result["verification_draws"], 1344)
        self.assertEqual(json.dumps(result, indent=2)+"\n", (folder / "summary.json").read_text())
        with TemporaryDirectory() as directory:
            dst = Path(directory)
            for name in ("build.json", "workers-1.json", "workers-8.json"):
                (dst / name).write_bytes((folder / name).read_bytes())
            path = dst / "workers-8.json"
            report = json.loads(path.read_text())
            report["scenes"][0]["output_sha256"] = "0"*64
            path.write_text(json.dumps(report))
            with self.assertRaisesRegex(ValueError, "worker limits"):
                summarize(dst)

    def test_reverse_series_uses_same_build_and_frames(self):
        first, second = LAB / "results", LAB / "reverse"
        one = json.loads((first / "build.json").read_text())
        two = json.loads((second / "build.json").read_text())
        self.assertFalse(one.get("reverse", False))
        self.assertTrue(two.pop("reverse"))
        self.assertEqual(one, two)
        repeat = summarize(second)
        self.assertEqual(repeat["workloads"], summarize(first)["workloads"])
        self.assertEqual(json.dumps(repeat, indent=2)+"\n", (second / "summary.json").read_text())


if __name__ == "__main__":
    unittest.main()
