"""Camera visibility tests. The saved JS answers require no Node installation."""
import json
from pathlib import Path
import unittest

import numpy as np

import cpu3d


BACKENDS = ("numpy", "native", "hybrid") if cpu3d.native.threads() else ("numpy",)
CASES = json.loads((Path(__file__).parent / "tests/round2/results/depth-1.json").read_text())["cases"]


def boxes(case):
    colors = {"red": "#ff0000", "green": "#00ff00"}
    objects = [
        {"id": color, "position": [0, 0, z], "shape": {"type": "box"},
         "material": {"color": colors[color], "emissive": 1, "specular": 0}}
        for color, z in zip(case["order"], case["positions"])
    ]
    return {"objects": objects,
            "camera": {"yaw": 0, "pitch": 0, "distance": 4.5, "target": [0, 0, 0]}}


class TestDepth(unittest.TestCase):
    def test_box_winners_and_shaded_pixels(self):
        self.assertEqual(len(CASES), 12)
        for case in CASES:
            scene = boxes(case)
            mesh = cpu3d.build(scene)
            ref = case["reference"]["fast"]
            high = case["reference"]["high"]
            self.assertEqual((ref["winner"], ref["depth"]), (high["winner"], high["depth"]))
            for backend in BACKENDS:
                with self.subTest(backend=backend, order=case["order"], z=case["positions"]):
                    _, _, _, depth, owner = cpu3d.camera_pass(mesh, scene["camera"], 64, 64, backend)
                    center = 32 * 64 + 32
                    self.assertGreaterEqual(owner[center], 0)
                    self.assertEqual(case["order"][mesh[3][owner[center]]], ref["winner"])
                    self.assertEqual(float(depth[center]), ref["depth"])
                    view = cpu3d.StaticView(scene, 64, 64, shadows=False, backend=backend)
                    image, visibility = view.frame_with_ids()
                    self.assertEqual(visibility.at(32, 32), ref["winner"])
                    red, green, _ = image.getpixel((32, 32))
                    self.assertGreater(red if ref["winner"] == "red" else green,
                                       green if ref["winner"] == "red" else red)

    def test_box_depths_across_batch_boundary(self):
        # Two faces covering the same pixel, separated by the 1,024-face split.
        xy = np.tile([[-1., -1.], [-1., 3.], [3., -1.]], (2, 1))
        faces = np.zeros((1025, 3), dtype=np.int64)
        faces[-2:] = np.arange(6).reshape(2, 3)
        for case in CASES:
            z = np.repeat([1 / (4 - p) for p in case["positions"]], 3)
            ref = case["reference"]["fast"]
            for backend in BACKENDS:
                with self.subTest(backend=backend, order=case["order"], z=case["positions"]):
                    _, depth, owner = cpu3d.rasterize(xy, z, faces, 1, 1, backend)
                    self.assertEqual(owner[0], 1023 + case["order"].index(ref["winner"]))
                    self.assertEqual(float(depth[0]), ref["depth"])

    def test_long_sequence_against_sequential_writes(self):
        rng = np.random.default_rng(312)
        xy = np.tile([[-1., -1.], [-1., 3.], [3., -1.]], (3075, 1))
        faces = np.arange(len(xy)).reshape(-1, 3)
        for rounded in (0.125, 0.25, 0.5):
            candidates = rounded + rng.integers(-15, 16, size=len(faces)) * 1e-9
            stored, expected = 0., -1
            for i, value in enumerate(candidates):
                if value > stored:
                    stored, expected = float(np.float32(value)), i
            for backend in BACKENDS:
                with self.subTest(backend=backend, rounded=rounded):
                    _, depth, owner = cpu3d.rasterize(xy, np.repeat(candidates, 3), faces, 1, 1, backend)
                    self.assertEqual((float(depth[0]), owner[0]), (stored, expected))

    def test_numpy_reduction_against_sequential_writes(self):
        # Five draws per pixel, covering all 9**5 ways of approaching three
        # adjacent float32 depths from above, exactly, or below.
        levels = np.array([.24999998, .25, .25000003], dtype=np.float32).astype(float)
        values = (levels[:, None] + [-1e-10, 0, 1e-10]).ravel()
        draws = values[np.indices((9,) * 5).reshape(5, -1)]
        n = draws.shape[1]
        expected = np.zeros(n, np.float32)
        owner = np.full(n, -1, np.int32)
        for i, draw in enumerate(draws):
            update = draw > expected
            expected[update] = draw[update]
            owner[update] = i

        depth = np.zeros_like(expected)
        winner = np.full_like(owner, -1)
        for start, end in [(0, 2), (2, 5)]:
            p = np.tile(np.arange(n), end - start)
            face = np.repeat(np.arange(start, end), n)
            cpu3d._camera_winners(depth, winner, p, face, draws[start:end].ravel())
        np.testing.assert_array_equal(depth, expected)
        np.testing.assert_array_equal(winner, owner)

        # A shuffled batch is valid if it retains each candidate's original rank.
        # Deliberately replacing ranks with descending object IDs is a negative
        # control. The depth image still passes, but the visible surfaces change.
        perm = np.array([3, 1, 4, 0, 2])
        for ranks, errors in ((perm, 0), (4-perm, 21594)):
            depth.fill(0)
            winner.fill(-1)
            cpu3d._camera_winners(depth, winner, np.tile(np.arange(n), 5),
                                  np.repeat(ranks, n), draws[perm].ravel())
            np.testing.assert_array_equal(depth, expected)
            decoded = perm[np.argsort(ranks)][winner]
            self.assertEqual(np.count_nonzero(decoded != owner), errors)

    def test_preclipped_fan(self):
        # Input to rasterization after a near-plane cut. Two vertices lie on
        # the cut at inverse depth 0.5. A second coincident fan must lose.
        xy = np.array([[1., 1.], [0., 5.], [6., 5.], [5., 1.]])
        faces = np.array([[0, 1, 2], [0, 2, 3]] * 2)
        z = np.array([.5, .25, .25, .5])
        expected = .5 - (np.arange(4) + .5) / 16
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                _, depth, owner = cpu3d.rasterize(xy, z, faces, 6, 6, backend)
                np.testing.assert_array_equal(depth.reshape(6, 6)[1:5, 1:5],
                                              np.repeat(expected[:, None], 4, axis=1))
                self.assertEqual(set(owner), {-1, 0, 1})

    def test_shared_edge_and_viewport_clipping(self):
        # A two-face fan extending past all four sides. Its diagonal runs through
        # pixel centers. Reversing submission must leave each edge pixel on the same face.
        xy = np.array([[-2., -2.], [-2., 6.], [6., 6.], [6., -2.]])
        faces = np.array([[0, 1, 2], [0, 2, 3]])
        z = np.array([.25, .375, .5, .375])
        y, x = np.mgrid[:4, :4]
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                _, depth, owner = cpu3d.rasterize(xy, z, faces, 4, 4, backend)
                _, other, reverse = cpu3d.rasterize(xy, z, faces[::-1], 4, 4, backend)
                self.assertEqual(depth.dtype, np.float32)
                np.testing.assert_array_equal(depth.reshape(4, 4), .25 + (x + y + 5) / 64)
                np.testing.assert_array_equal(depth, other)
                np.testing.assert_array_equal(owner, 1 - reverse)
                np.testing.assert_array_equal(owner.reshape(4, 4), (x >= y).astype(int))

    def test_camera_background_and_signed_shadows(self):
        xy = np.array([[0., 0.], [0., 2.], [2., 0.]])
        faces = np.array([[0, 1, 2]])
        for backend in BACKENDS:
            with self.subTest(backend=backend):
                _, depth, owner = cpu3d.rasterize(xy, np.full(3, .25), faces, 2, 2, backend)
                np.testing.assert_array_equal(depth, [.25, 0, 0, 0])
                np.testing.assert_array_equal(owner, [0, -1, -1, -1])
                signed = -0.25 - 1e-10
                _, shadow, _ = cpu3d.rasterize(xy, np.full(3, signed), faces, 2, 2,
                                               backend, shadow=True)
                self.assertEqual(shadow.dtype, np.float64)
                np.testing.assert_array_equal(shadow, [signed, -np.inf, -np.inf, -np.inf])


if __name__ == "__main__":
    unittest.main()
