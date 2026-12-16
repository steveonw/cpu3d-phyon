"""Regression checks for the fast and shaded camera-only paths."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

import numpy as np

import cpu3d
from preview import Preview


class TestOrbit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads(Path(__file__).with_name("chess.json").read_text("utf-8"))

    @unittest.skipUnless(cpu3d.native.threads(), "Build the C backend to test fast preview")
    def test_against_cpu3d_fast(self):
        # Reference hashes from reference.mjs with alparn/cpu3d 122de8a.
        expected = [
            (20, "ad94dbffbed06528c3c8e3ad3fbb8e382936f3f300379d0692c395b58bdef66c",
             "813b7d7e1796fde89b6b79f4f167e8df966ba216638f3d5fc2729f8bd15771ca"),
            (110, "c3dc5f417c2e47526e78b64ce2a1d567827bbf90bcfecd16cbb150dd00749879",
             "b81bebdfb6792832adfec3cf9173b24e45882e3a684cc76cf006c6cf0821740c"),
            (300, "6d567d2700878cfc02de46e7b297abffe7f6a3276201b93b9652b2aa3739a614",
             "fb57fdec94df473b3d9da9a88de0ae56096ad0449227b73c57062e7d76371418"),
        ]
        view = Preview(self.doc)
        for yaw, colors, depths in expected:
            with self.subTest(yaw=yaw):
                frame = view.frame(dict(self.doc["camera"], yaw=yaw))
                self.assertEqual(sha256(frame.tobytes()).hexdigest(), colors)
                self.assertEqual(sha256(view.depth.astype("<f4").tobytes()).hexdigest(), depths)

    @unittest.skipUnless(cpu3d.native.threads(), "Build the C backend to test fast preview")
    def test_preview_reuse_and_near_plane(self):
        view = Preview(self.doc, 257, 169)
        first = view.frame().copy()
        self.assertEqual(first.shape, (169, 257, 3))
        close, owners = view.frame_with_ids(dict(self.doc["camera"], distance=.01))
        self.assertEqual(close.shape, first.shape)
        self.assertTrue(np.isfinite(view.depth).all())
        np.testing.assert_array_equal(view.depth > 0, owners.faces >= 0)
        self.assertFalse(np.array_equal(first, view.frame(dict(self.doc["camera"], yaw=73))))
        np.testing.assert_array_equal(first, view.frame())

    def test_static_view(self):
        scene = self.doc
        mesh = cpu3d.build(scene)
        cached = cpu3d.StaticView(scene, 173, 119)
        for yaw in (20, 91):
            camera = dict(scene["camera"], yaw=yaw)
            ref = cpu3d.render(mesh, camera, scene["environment"], 173, 119)
            np.testing.assert_array_equal(np.asarray(cached.frame(camera)), np.asarray(ref))


if __name__ == "__main__":
    unittest.main()
