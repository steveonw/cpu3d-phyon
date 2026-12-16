"""Camera-plane cuts, ordering, interpolation and saved upstream comparisons."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

import numpy as np
import cpu3d
from preview import Preview

LAB = Path(__file__).resolve().parent / "tests/clipping"
sys.path.insert(0, str(LAB))
try:
    from clip_cases import SIZE, cases
finally:
    sys.path.pop(0)

CAMERA = dict(yaw=0, pitch=0, target=[0, 0, -4], distance=4)
BACKENDS = ("numpy", "native", "hybrid") if cpu3d.native.threads() else ("numpy",)
TRI = np.array([[0, 1, 2]], dtype=np.int64)


def vertices(depths, points=((-0.4, -0.4), (0.4, -0.4), (0, 0.4))):
    """Choose a known projected footprint independent of each eye distance."""
    z = np.array(depths, float)
    return np.column_stack((np.array(points)*z[:, None], -z))


def draw(v, faces=TRI, backend="numpy"):
    return cpu3d.camera_pass((v, faces), CAMERA, 96, 96, backend)


def digest(a):
    return sha256(a.tobytes()).hexdigest()


class CameraPlanes(unittest.TestCase):
    def test_outside_counts_and_winding(self):
        for outside, inside in ((.005, .02), (250., 100.)):
            for n, expected in enumerate((1, 2, 1, 0)):
                v = vertices([outside]*n + [inside]*(3-n))
                for backend in BACKENDS:
                    with self.subTest(plane=outside, outside=n, backend=backend):
                        result = draw(v, TRI, backend)
                        count = 1 if result.sources is None else len(result.sources)
                        self.assertEqual(count, expected)
                        self.assertEqual(np.any(result[3] > 0), n != 3)
                        self.assertTrue(np.isfinite(result[1]).all())
                        self.assertTrue(np.isfinite(result[3]).all())
                        np.testing.assert_array_equal(result[4], np.where(result[3] > 0, 0, -1))
                        reverse = draw(v, TRI[:, ::-1], backend)
                        self.assertTrue(np.all(reverse[4] == -1))

    def test_on_plane_eye_and_behind(self):
        for d in (.01, 200.):
            result = draw(vertices([d]*3))
            self.assertIsNone(result.sources)
            self.assertTrue(np.any(result[3] == np.float32(1/d)))
        for depths in ((.01, .005, .02), (200., 250., 100.), (0., 1., 1.), (-1., 1., 1.)):
            with np.errstate(all="raise"):
                result = draw(vertices(depths))
                self.assertTrue(np.isfinite(result[1]).all())
                self.assertTrue(np.isfinite(result[3]).all())
                self.assertTrue(np.all(result[1] <= 100))
        for depths in ((0, 0, 0), (-2, -1, 0), (.01, .009, .009)):
            self.assertTrue(np.all(draw(vertices(depths))[4] == -1))

    def test_both_planes_form_three_pieces(self):
        result = draw(vertices([.005, 100., 250.]))
        np.testing.assert_array_equal(result.sources, [0, 0, 0])
        self.assertTrue(np.all((result[1] >= 1/200) & (result[1] <= 100)))
        self.assertTrue(np.any(result[4] == 0))

    def test_shared_cut_has_no_holes_or_double_coverage(self):
        points = [(-.4, -.4), (.4, -.4), (.4, .4), (-.4, .4)]
        x, y = np.meshgrid(np.arange(96), np.arange(96))
        for left, right, plane in ((.005, .02, .01), (250., 100., 200.)):
            # Both left corners are outside. Compute the expected clipped
            # rectangle analytically, independently of the renderer's diagonals.
            t = (plane-left)/(right-left)
            low = (-.4*left*(1-t) + .4*right*t)/plane
            focal = 48 / np.tan(np.deg2rad(27.5))
            a, b = np.round([16*(48 + s*focal) for s in (low, .4)])
            expected = ((16*x+8 >= a) & (16*x+8 < b) &
                        (16*y+8 >= 96*16-b) & (16*y+8 < b))
            v = vertices([left, right, right, left], points)
            for pair in (((0, 1, 2), (0, 2, 3)), ((0, 1, 3), (1, 2, 3))):
                for backend in BACKENDS:
                    count = sum((draw(v, np.array([f]), backend)[4] >= 0).astype(int) for f in pair)
                    np.testing.assert_array_equal(count.reshape(96, 96), expected)

    def test_world_attributes_and_shaded_manual_cut(self):
        # Both intersections lie halfway from vertex zero to a retained vertex.
        v = vertices([.005, .015, .015])
        normals = np.eye(3)
        materials = np.array([[.8, .25, .1, .4, 24., 0.]])
        mesh = v, TRI, normals, np.array([0]), materials

        def cut(a):
            return np.array([(a[0]+a[1])/2, a[1], a[2], (a[0]+a[2])/2])

        manual = cut(v), np.array([[0, 1, 2], [0, 2, 3]]), cut(normals), np.array([0, 0]), materials
        for backend in BACKENDS:
            result = cpu3d.camera_pass(mesh, CAMERA, 96, 96, backend)
            np.testing.assert_array_equal(result.sources, [0, 0])
            np.testing.assert_array_equal(result.draw_mesh[3], [0, 0])
            np.testing.assert_allclose(result.draw_mesh[2][-4:], cut(normals), atol=1e-15)
            self.assertEqual(set(result.pieces), {-1, 0, 1})
            for shadows in (False, True):
                image = cpu3d.render(mesh, CAMERA, {}, 96, 96, shadows, backend)
                # Camera clipping must leave the original light-space casters intact.
                shadow = cpu3d._shadow_for(mesh, {}, backend) if shadows else None
                expected = cpu3d._draw(manual, CAMERA, {}, 96, 96, backend, shadow)
                np.testing.assert_array_equal(np.asarray(image), np.asarray(expected))

    def test_fan_across_batch_boundary(self):
        v = vertices([.005, .015, .015])
        pad = np.ones((1023, 3), dtype=np.int64)  # accepted but degenerate
        faces = np.vstack((pad, TRI, TRI))
        for backend in BACKENDS:
            single = draw(v, TRI, backend)
            result = draw(v, faces, backend)
            np.testing.assert_array_equal(result.sources[-4:], [1023, 1023, 1024, 1024])
            np.testing.assert_array_equal(single[3], result[3])
            self.assertTrue({1023, 1024}.issubset(set(result.pieces)))
            hit = result.pieces >= 0
            np.testing.assert_array_equal(result.sources[result.pieces[hit]], result[4][hit])
            if backend == "numpy":
                reference = result
            else:
                np.testing.assert_array_equal(result.pieces, reference.pieces)
                np.testing.assert_array_equal(result[4], reference[4])

    def test_guard_and_invalid_camera(self):
        v = np.array([[-1e8, -1e8, -1.], [1e8, -1e8, -1.], [0., 1e8, -1.]])
        for backend in BACKENDS:
            result = draw(v, TRI, backend)
            self.assertTrue(np.all(result[4] == 0))
            self.assertLessEqual(np.abs(result[2]).max(), 9*96*8)
        with self.assertRaises(ValueError):
            cpu3d.camera_pass((v, TRI), dict(CAMERA, distance=float("nan")), 64, 64)
        with self.assertRaises(ValueError):
            draw(v, np.array([[0, 1, -1]]))

    def test_saved_reference(self):
        saved = json.loads((LAB / "verified.json").read_text())
        self.assertEqual(list(cases()), list(saved["cases"]))
        self.assertEqual(list(SIZE), saved["size"])
        self.assertEqual(saved["pixels"], len(cases())*SIZE[0]*SIZE[1])
        for name, doc in cases().items():
            with self.subTest(name=name):
                row = saved["cases"][name]
                mesh = cpu3d.build(doc)
                result = cpu3d.camera_pass(mesh, doc["camera"], *SIZE, "numpy")
                self.assertEqual(len(result.draw_mesh[1]), row["triangles"])
                self.assertEqual(digest(result[3].astype("<f4")), row["depth"])
                self.assertEqual(digest(result[4].astype("<i4")), row["faces"])
                slots = np.r_[mesh.records.face_instance, -1][result[4]]
                self.assertEqual(digest(slots.astype("i1")), row["slots"])
                rgb = cpu3d.render(mesh, doc["camera"], doc["environment"], *SIZE, False, "numpy")
                self.assertEqual(digest(np.asarray(rgb)), row["shaded_rgb"])
                if cpu3d.native.threads():
                    view = Preview(doc, *SIZE)
                    image, vis = view.frame_with_ids()
                    self.assertEqual(digest(image), row["fast_rgb"])
                    self.assertEqual(digest(view.depth.astype("<f4")), row["depth"])
                    np.testing.assert_array_equal(vis.faces.ravel(), result[4])

    def test_seek_and_local_face_identity(self):
        docs = cases()
        scene = docs["approach-0"]
        mesh = cpu3d.build(scene)
        views = [cpu3d.StaticView(scene, *SIZE, backend=b, shadows=False) for b in BACKENDS]
        if cpu3d.native.threads():
            views.append(Preview(scene, *SIZE))
        for i in (0, 2, 7, 1, 8, 2):
            cam = docs[f"approach-{i}"]["camera"]
            ref = cpu3d.camera_pass(mesh, cam, *SIZE, "numpy")
            for view in views:
                image, owners = view.frame_with_ids(cam)
                np.testing.assert_array_equal(owners.faces.ravel(), ref[4])
                for face in np.unique(owners.faces[owners.faces >= 0]):
                    key, local = owners.records.source(face)
                    self.assertEqual(key, ("wall", "near")[face//12])
                    self.assertEqual(local, face % 12)
                if i == 2:
                    self.assertEqual(set(owners.object_ids().ravel()), {"near", "wall", None})


if __name__ == "__main__":
    unittest.main()
