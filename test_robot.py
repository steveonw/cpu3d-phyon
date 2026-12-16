"""Step 03B controls for the recorded walk, signed shadow depth and timing evidence."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
import cpu3d

LAB = Path(__file__).resolve().parent / "tests/robot"
original_path = sys.path.copy()
sys.path.insert(0, str(LAB))
try:
    from robot_scene import DATA, MOVING, scene
    from regional import ShadowCache, full
    from verify import buffers, compare_frame, compare_map, controls, verify_walk
    from report_robot import summarize
finally:
    sys.path[:] = original_path


class RobotFixture(unittest.TestCase):
    def test_walk(self):
        self.assertEqual(len(DATA["poses"]), 12)
        self.assertEqual(MOVING, frozenset(range(1000, 1022)))
        for i in range(12):
            doc = scene(i)
            self.assertEqual([o["id"] for o in doc["objects"][3:]], sorted(MOVING))
            mesh = cpu3d.build(doc)
            self.assertEqual((len(mesh[0]), len(mesh[1])), (2538, 3720))

    def test_independent_snapshots(self):
        first, other = scene(0), scene(0)
        other["objects"][3]["position"][0] += 10
        other["objects"][3]["shape"]["height"] = 3
        other["camera"]["target"][1] = 99
        other["environment"]["light"]["direction"][1] = -1
        self.assertEqual(scene(0), first)
        self.assertNotEqual(first, scene(1))

    def test_region_limits(self):
        for fraction in (0, -1, 1.01, float("nan")):
            with self.assertRaises(ValueError):
                ShadowCache(MOVING, max_fraction=fraction)

    def test_differential_guards(self):
        with self.assertRaises(AssertionError):
            compare_map(None, (0, 0, 1, np.array([-2.]), 1))
        for check, count in ((compare_frame, 4), (compare_map, 5)):
            expected = [np.array([-2.]) for _ in range(count)]
            for i in range(count):
                actual = expected.copy()
                actual[i] = np.nextafter(expected[i], 0.)
                with self.subTest(check=check.__name__, channel=i), self.assertRaises(AssertionError):
                    check(expected, actual)

    def test_saved_summary(self):
        results = LAB / "results"
        self.assertEqual(summarize(results), json.loads((results / "summary.json").read_text()))

    def test_incomplete_or_inconsistent_evidence(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for limit in (1, 8):
                name = f"workers-{limit}.json"
                (folder / name).write_bytes((LAB / "results" / name).read_bytes())
            path = folder / "workers-8.json"
            data = json.loads(path.read_text())
            data["times_ns"]["build_frame"][2]["region"].pop()
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "72 positive"):
                summarize(folder)
            data["walk"]["trace"][1]["restored"] = 0
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError, "worker disagreement"):
                summarize(folder)


@unittest.skipUnless(cpu3d.native.threads(), "requires native library")
class LiveShadows(unittest.TestCase):
    def test_walk_and_seeks(self):
        result = verify_walk()
        self.assertEqual([r["pose"] for r in result["trace"]], list(range(12)) + [5, 1, 8, 0])
        self.assertGreater(result["stationary_changes"], 0)
        self.assertGreater(result["stale_shadow_rgb_errors"], 0)

    def test_scene_edits(self):
        trace = controls()
        self.assertEqual(len(trace), 21)
        self.assertEqual({row[1] for row in trace},
                         {"region", "static", "projection", "no-static", "interleaved", "empty", "area"})
        # The whole-group controls also need a counterpart for one missing part.
        for regional in (True, False):
            cache = ShadowCache(MOVING, regional=regional)
            doc = scene(8)
            env = doc["environment"]
            for visible in (True, False, True):
                doc["objects"][4]["visible"] = visible
                mesh = cpu3d.build(doc)
                expected = full(mesh, env, 256)
                actual = cache.update(mesh, env, 256)
                self.assertEqual(cache.path, "region" if regional else "split")
                compare_map(expected, actual)
                compare_frame(buffers(mesh, doc, expected, (129, 87)),
                              buffers(mesh, doc, actual, (129, 87)))
            self.assertEqual(cache.rebuilds, 1)

    def test_alternating_area_fallback(self):
        # Force both successful and oversized poses on the same projection.
        cache = ShadowCache(MOVING, max_fraction=.0032)
        paths = []
        for i in list(range(12)) + [0]:
            doc = scene(i)
            mesh, env = cpu3d.build(doc), doc["environment"]
            compare_map(full(mesh, env), cache.update(mesh, env))
            paths.append(cache.path)
        self.assertEqual(set(paths), {"region", "area"})
        self.assertEqual(paths[-1], "region")
        self.assertEqual(cache.rebuilds, 1)


if __name__ == "__main__":
    unittest.main()
