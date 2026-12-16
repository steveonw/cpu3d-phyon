"""Compare the selective preview with the Step 04 projection and draw order."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

import clipping
import cpu3d
from preview import Preview

LAB = Path(__file__).resolve().parent / "tests"
sys.path[:0] = [str(LAB/"selective"), str(LAB/"clipping")]
try:
    from fixtures import insert
    from clip_cases import cases, document, SIZE
finally:
    del sys.path[:2]

VIEW = cpu3d.camera_view(dict(distance=4, target=[0, 0, -4], yaw=0, pitch=0), 96)


def reference(vertices, faces, colors, view, w, h):
    xy, inv, triangles, sources, payload = clipping.project(vertices, faces, (colors,), view, w, h)
    if sources is None:
        sources, payload = np.arange(len(faces)), colors
    return sources, np.floor(xy[triangles]*16+.5).astype("i8"), inv[triangles], payload[triangles]


def check(test, vertices, faces, ranges, *, expected_rows=None):
    n = len(vertices)
    buf = clipping.PreviewBuffer(n, len(faces), ranges)
    colors = np.arange(n*3, dtype=float).reshape(-1, 3)
    buf.colors[:] = colors
    # Simulate C projection without loading a native library in the NumPy job.
    x, y, z = clipping._coordinates(vertices, VIEW)
    for i, (axis, bound, side) in enumerate(clipping._planes(VIEW, 96, 96)):
        edge = bound if axis == 2 else bound*z
        bit = (([x, y, z][axis] - edge)*side < 0).astype("u1") << i
        if i == 0:
            buf.codes[:] = bit
        else:
            buf.codes |= bit
    inside = buf.codes == 0
    xy, inv, *_ = clipping.project(vertices[inside], np.empty((0, 3), int), (), VIEW, 96, 96)
    buf.inv.fill(np.nan)
    buf.grid.fill(-999999)
    buf.inv[inside], buf.grid[inside] = inv, np.floor(xy*16+.5)
    expected = reference(vertices, faces, colors, VIEW, 96, 96)
    with patch.object(clipping, "_coordinates", wraps=clipping._coordinates) as coords:
        new, source = buf.clip(vertices, faces, VIEW, 96, 96)
        if expected_rows is not None:
            test.assertEqual(sum(len(call.args[0]) for call in coords.call_args_list), expected_rows)
    for actual, target in zip((source, buf.grid[new], buf.inv[new], buf.colors[new]), expected):
        np.testing.assert_array_equal(actual, target)
    return source


class Selective(unittest.TestCase):
    def test_unreferenced_outside_vertex(self):
        v = np.array([[0, 0, -1], [0, .1, -1], [.1, 0, -1], [0, 0, 0.]])
        check(self, v, np.array([[0, 1, 2]]), [(0, 0, 1)], expected_rows=0)

    def test_direct_rejected_mixed_batches(self):
        base = np.array([[-.002, -.002, -1.], [.002, -.002, -1.], [0, .002, -1.]])
        outside = base.copy()
        outside[:, 2] = 1
        cut = base.copy()
        cut[0, 2] = -.005
        v = np.vstack((base, cut, outside, base))
        f = np.repeat(np.arange(12).reshape(-1, 3), [1023, 2, 100, 2], axis=0)
        ranges = [(0, 0, 1023), (3, 1023, 1025), (6, 1025, 1125), (9, 1125, 1127)]
        sources = check(self, v, f, ranges, expected_rows=6)
        np.testing.assert_array_equal(sources[-6:], [1023, 1023, 1024, 1024, 1125, 1126])

    def test_dense_six_plane_intersections(self):
        rng = np.random.default_rng(450)
        for n in (1, 7, 64, 1000):
            v = rng.uniform(-10, 10, (n*3, 3))
            v[:, 2] = -rng.choice([0., -.02, .005, .01, .5, 2., 200., 250.], len(v))
            check(self, v, np.arange(len(v)).reshape(-1, 3), [(0, 0, n)])

    def test_fully_rejected_and_short_polygons(self):
        v = np.array([[0, 0, -1.], [0, .1, 1.], [.1, 0, 1.]])
        v[0, 2] = 1
        f = np.array([[0, 1, 2]])
        self.assertEqual(len(check(self, v, f, [(0, 0, 1)], expected_rows=0)), 0)
        v[0, 2] = -.01
        self.assertEqual(len(check(self, v, f, [(0, 0, 1)], expected_rows=3)), 0)

    @unittest.skipUnless(cpu3d.native.threads(), "Requires native preview")
    def test_native_reuse_and_source_order(self):
        docs = cases()
        for key in ("both", "guard", "behind", "flat"):
            p = Preview(docs[key], *SIZE)
            for camera in ("approach-0", "approach-5", "approach-8", "approach-0"):
                cam = docs[camera]["camera"]
                pixels, owners = p.frame_with_ids(cam)
                buf = p._buffer
                if not buf.codes.any():
                    continue
                expected = reference(p._vertices, p._faces, buf.colors[:len(p._vertices)],
                                     p._view, *SIZE)
                faces, source = buf.clip(p._vertices, p._faces, p._view, *SIZE)
                for got, target in zip((source, buf.grid[faces], buf.inv[faces], buf.colors[faces]),
                                       expected):
                    np.testing.assert_array_equal(got, target)
                np.testing.assert_array_equal(owners.faces.ravel(), cpu3d.camera_pass(
                    cpu3d.build(docs[key]), cam, *SIZE, "numpy")[4])
                np.testing.assert_array_equal(pixels.copy(), p.frame(cam))
        # No referenced face touches the unused vertex behind the camera.
        v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 9.]])
        p = insert(document([]), v, [[0, 1, 2]], SIZE)
        with patch.object(clipping, "_cut", side_effect=AssertionError):
            self.assertTrue(np.any(p.frame_with_ids()[1].faces == 0))


if __name__ == "__main__":
    unittest.main()
