"""Compatibility checks for the original chess scene and raster rules."""
from hashlib import sha256
import json
from pathlib import Path
import unittest

import numpy as np

import cpu3d


class TestRenderer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scene = json.loads(Path(__file__).with_name("chess.json").read_text("utf-8"))
        cls.mesh = cpu3d.build(cls.scene)

    def test_scene(self):
        self.assertEqual(len(self.mesh[4]), 109)
        self.assertEqual(len(self.mesh[1]), 40224)

    def test_chess_depth(self):
        # Hash of the original JS fast renderer's depth buffer. See README.md.
        depth = cpu3d.camera_pass(self.mesh, self.scene["camera"], 768, 512)[3]
        expected = "813b7d7e1796fde89b6b79f4f167e8df966ba216638f3d5fc2729f8bd15771ca"
        self.assertEqual(sha256(np.maximum(depth, 0).astype("<f4").tobytes()).hexdigest(), expected)

    def test_shared_edges(self):
        center = [259, 263]
        pts = [[-40, -40], [552, -40], [552, 552], [-40, 552]]
        triangles = np.array([[center, a, b] for a, b in zip(pts, pts[1:] + pts[:1])])
        _, x, y = cpu3d.spans(triangles, 32, 32)
        self.assertTrue(np.array_equal(np.sort(32*y + x), np.arange(1024)))

    def test_coverage(self):
        # Same sequence as test/raster.test.js in alparn/cpu3d.
        seed = 12345
        def random_coordinate():
            nonlocal seed
            seed = (seed * 1103515245 + 12345) & 0xffffffff
            return ((seed >> 8) % (48 * 16 + 160)) - 80

        tri = np.array([random_coordinate() for _ in range(1500 * 6)]).reshape(-1, 3, 2)
        a, b, c = tri.transpose(1, 0, 2)
        area = cpu3d.turn(a.T, b.T, c.T)
        tri[area < 0] = tri[area < 0, ::-1]
        tri = tri[area != 0]
        y, x = np.mgrid[:48, :48] * 16 + 8
        for start in range(0, len(tri), 50):
            chunk = tri[start:start+50]
            inside = np.ones((len(chunk), 48, 48), dtype=bool)
            for i in range(3):
                ax, ay = chunk[:, i].T[:, :, None, None]
                bx, by = chunk[:, (i+1) % 3].T[:, :, None, None]
                edge = (bx-ax)*(y-ay) - (by-ay)*(x-ax)
                inclusive = (by < ay) | ((by == ay) & (bx > ax))
                inside &= (edge > 0) | ((edge == 0) & inclusive)
            t, px, py = cpu3d.spans(chunk, 48, 48)
            actual = np.zeros_like(inside)
            actual[t, py, px] = True
            np.testing.assert_array_equal(actual, inside)

    def test_image(self):
        im = cpu3d.render(self.mesh, self.scene["camera"], self.scene["environment"], 128, 96)
        self.assertEqual(im.size, (128, 96))
        self.assertGreater(np.asarray(im).std(), 20)


    @unittest.skipUnless(cpu3d.native.threads(), "Optional C backend has not been built")
    def test_native_and_numpy(self):
        env = self.scene["environment"]
        for w, h, yaw, shadows in [(768, 512, 20, True), (317, 223, -31, False),
                                    (271, 193, 147, True)]:
            with self.subTest(width=w, height=h, shadows=shadows):
                camera = dict(self.scene["camera"], yaw=yaw)
                ref = cpu3d.camera_pass(self.mesh, camera, w, h, "numpy")
                fast = cpu3d.camera_pass(self.mesh, camera, w, h, "native")
                np.testing.assert_array_equal(ref[3].astype("<f4"), fast[3].astype("<f4"))
                np.testing.assert_array_equal(ref[4], fast[4])
                rgb = cpu3d.render(self.mesh, camera, env, w, h, shadows, "numpy")
                for mode in ("hybrid", "native"):
                    image = cpu3d.render(self.mesh, camera, env, w, h, shadows, mode)
                    np.testing.assert_array_equal(np.asarray(image), np.asarray(rgb))

    @unittest.skipUnless(cpu3d.native.threads(), "Optional C backend has not been built")
    def test_native_triangles(self):
        rng = np.random.default_rng(131)
        xy = rng.integers(-128, 768, (3000, 2)) / 16
        z = rng.uniform(-1, 1, len(xy))
        faces = np.arange(len(xy)).reshape(-1, 3)
        ref = cpu3d.rasterize(xy, z, faces, 37, 35, "numpy")
        fast = cpu3d.rasterize(xy, z, faces, 37, 35, "native")
        np.testing.assert_array_equal(ref[1].astype("<f4"), fast[1].astype("<f4"))
        np.testing.assert_array_equal(ref[2], fast[2])

    @unittest.skipUnless(cpu3d.native.threads(), "Optional C backend has not been built")
    def test_invalid_index(self):
        with self.assertRaises(ValueError):
            cpu3d.rasterize(np.zeros((3, 2)), np.ones(3), np.array([[0, 1, 3]]),
                            8, 8, "native")


if __name__ == "__main__":
    unittest.main()
