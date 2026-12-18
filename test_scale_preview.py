"""Fast preview accepts zero, flat and mirrored scales like upstream, including grow-from-zero keyframes.

References are SHA-256 hashes of upstream fast RGB and depth (tests/scale/reference.json),
made with tests/scale/export_reference.py and reference.mjs. Node is not needed to run this test.
"""
from copy import deepcopy
import hashlib
import json
import unittest
from pathlib import Path

import numpy as np

import cpu3d
from preview import Preview

REF = json.loads((Path(__file__).parent / "tests/scale/reference.json").read_text())


def digest(a):
    return hashlib.sha256(np.ascontiguousarray(a).tobytes()).hexdigest()


@unittest.skipUnless(cpu3d.native.threads(), "Requires the native preview")
class ScalePreviewTest(unittest.TestCase):
    def test_matches_upstream(self):
        for name, case in REF["cases"].items():
            with self.subTest(name):
                p = Preview(case["scene"], REF["width"], REF["height"])
                self.assertEqual(digest(p.frame(time=case["time"])), case["rgb"])
                self.assertEqual(digest(p.depth), case["depth"])

    def test_reused_preview_grows_from_zero(self):
        cases = [REF["cases"][k] for k in ("grow t=0.5", "grow t=0", "grow t=1", "grow t=0")]
        p = Preview(cases[0]["scene"], REF["width"], REF["height"])
        for case in cases:
            self.assertEqual(digest(p.frame(time=case["time"])), case["rgb"])


    def test_singular_scales_in_grouped_orbits(self):
        # Two nonsingular objects remain optimized; the singular one uses
        # the individual path. Test both completely absent and flat objects.
        scene = deepcopy(REF["cases"]["mirror x"]["scene"])
        scene["objects"] = []
        orbit = dict(speed=60, axis=[0, 1, 0], center=[0, 0, 0])
        for i, scale in enumerate(([1, 0, 1], [-1, 1, 1], [1, 1, 1])):
            scene["objects"].append(dict(
                id=f"part{i}", shape=dict(type="box", size=[1, 1, 1]),
                rotation=[20, 35, -10], scale=scale, position=[i-1, 0, 0],
                material=dict(color="#c84" if i == 0 else "#48c", specular=.5),
                animation=dict(orbit=orbit)))
        for singular in ([1, 0, 1], [0, 0, 0]):
            with self.subTest(scale=singular), np.errstate(divide="raise", invalid="raise", over="raise"):
                scene["objects"][0]["scale"] = singular
                reused = Preview(scene, 128, 96)
                self.assertEqual(len(reused._batches), 1)
                self.assertIn(0, reused._individual)
                for time in (0, .7, .41, 2, 0, .41):
                    rgb = reused.frame(time=time).copy()
                    depth = reused.depth.copy()
                    fresh = Preview(scene, 128, 96, time=time, optimize_orbit=False)
                    np.testing.assert_array_equal(rgb, fresh.frame())
                    np.testing.assert_array_equal(depth, fresh.depth)
                    self.assertTrue(np.isfinite(reused._attrs).all())


if __name__ == "__main__":
    unittest.main()
