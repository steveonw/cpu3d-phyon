"""Step 07C Phone geometry, fast preview PNGs and planar screen controls."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import cpu3d as c
from preview import Preview, _normals, _png_average, _preview_materials

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT/"tests/phone"))
from screen import SCREEN, bilinear, load_screen, map_screen

DOC = json.loads((ROOT/"phone.json").read_bytes())
REPORT = json.loads((ROOT/"tests/phone/results/phone.json").read_bytes())
SIZE = 960, 540


def rounded(**kw):
    return dict(type="extrude", shape=dict(type="roundedRect", **kw))


def digest(array):
    return sha256(array.tobytes()).hexdigest()


class Geometry(unittest.TestCase):
    def test_counts_and_identity(self):
        records = c.prepare(DOC)
        self.assertEqual((len(records.instances), len(records.vertices), len(records.faces),
                          len(records.geometries), len(records.materials), len(records.motion_slots)),
                         (65, 15606, 25188, 19, 17, 64))
        self.assertEqual(sha256((ROOT/"phone.json").read_bytes()).hexdigest(), REPORT["scene_sha256"])
        self.assertEqual(digest(records.faces.astype("<i4")), REPORT["geometry"]["indices_sha256"])
        self.assertEqual(records.source(8544), ("obj_26", 0))
        self.assertEqual(records.source(8715), ("obj_26", 171))
        self.assertEqual(records.source(8716), ("obj_27", 0))
        self.assertEqual(records.source(8883), ("obj_27", 167))
        self.assertTrue(all(REPORT["samples"][36]["pixels"]))

    def test_profile_defaults_and_corner_order(self):
        v, f = c.geometry(rounded())
        self.assertEqual((len(v), len(f)), (168, 108))
        np.testing.assert_allclose(v[0], [.4, -.5, -.1])
        np.testing.assert_allclose(v[24], [.5, -.4, -.1])
        np.testing.assert_array_equal(f[0:2], [[0, 1, 2], [0, 2, 3]])
        np.testing.assert_array_equal(f[56], [139, 112, 113])
        for n in (1, 64):
            v, f = c.geometry(rounded(segments=n))
            self.assertEqual((len(v), len(f)), (24*(n+1), 16*(n+1)-4))

    def test_cap_winding_and_closed_area(self):
        for index, expected in ((25, 42), (26, 40)):
            v, f = c.geometry(DOC["objects"][index]["shape"])
            self.assertEqual((len(v), len(f)), (264, 88+2*expected))
            a, b, d = v[f].transpose(1, 0, 2)
            normals = np.cross(b-a, d-a)
            self.assertTrue(np.all(c.dot(normals[:88], a[:88]) >= -1e-18))
            self.assertTrue(np.all(normals[88:88+expected, 2] > 0))
            self.assertTrue(np.all(normals[88+expected:, 2] < 0))
            outline = v[:176:4]
            area2 = np.cross(outline, np.roll(outline, -1, axis=0))[:, 2].sum()
            self.assertAlmostEqual(normals[88:88+expected, 2].sum(), area2)
            self.assertAlmostEqual(normals[88+expected:, 2].sum(), -area2)

    def test_duplicate_walls_keep_face_numbers(self):
        v, f = c.geometry(DOC["objects"][26]["shape"])
        a, b, d = v.astype("f4").astype(float)[f].transpose(1, 0, 2)
        zero = np.flatnonzero(np.linalg.norm(np.cross(b-a, d-a), axis=1) == 0)
        np.testing.assert_array_equal(zero, [20, 21, 64, 65])
        np.testing.assert_array_equal(f[88], [219, 176, 177])
        np.testing.assert_array_equal(f[-1], [231, 252, 247])

    def test_smooth_curve_and_clamped_radius(self):
        regular, _ = c.geometry(rounded(segments=2))
        smooth, _ = c.geometry(rounded(segments=2, smooth=True))
        self.assertGreater(smooth[4, 0], regular[4, 0])
        self.assertLess(smooth[4, 1], regular[4, 1])
        for r, limit in ((0, 1e-5), (4, .5)):
            for a, b in zip(c.geometry(rounded(radius=r)), c.geometry(rounded(radius=limit))):
                np.testing.assert_array_equal(a, b)

    def test_tiny_walls_and_zero_normals(self):
        v, f = c.geometry(rounded(radius=8))
        normals = _normals(v.astype("f4").astype(float), f)
        length = np.linalg.norm(normals, axis=1)
        self.assertTrue(np.all((length == 0) | np.isclose(length, 1)))
        self.assertTrue(np.any(length == 0))
        self.assertTrue(np.all(np.isfinite(normals)))

    def test_profile_validation_and_hidden_inputs(self):
        for key, bad in (("width", False), ("height", .00001), ("radius", -1),
                         ("radius", np.nan), ("smooth", 1), ("segments", 0),
                         ("segments", 65), ("segments", 4.0), ("segments", True)):
            with self.subTest(key=key, bad=bad), self.assertRaisesRegex(ValueError, key):
                c.prepare(dict(objects=[dict(shape=rounded(**{key: bad}), visible=False)]))
        with self.assertRaisesRegex(ValueError, "shape.type"):
            c.geometry(dict(type="extrude", shape=dict(type="unknown")))
        with self.assertRaisesRegex(ValueError, "holes"):
            c.geometry(dict(rounded(), holes=[[[0, 0], [1, 0], [0, 1]]]))

    def test_radial_budget_and_original_point_lists(self):
        pattern = dict(type="radial", shape=rounded(segments=64), count=1000)
        with patch.object(c, "_geometry", side_effect=AssertionError("allocated")):
            with self.assertRaisesRegex(ValueError, "expansion"):
                c.geometry(pattern)
        for bad in ([[0, 0], [1, 0], [2, 0]], [[0, 0], [1, 1], [0, 0]]):
            with self.assertRaisesRegex(ValueError, "triangulate"):
                c.geometry(dict(type="extrude", shape=bad))

    def test_turntable_seeks(self):
        original = c.prepare(DOC)
        half = c.prepare(original, time=12)
        end = original.instances[0].vertex_range[1]
        np.testing.assert_array_equal(original.vertices[:end], half.vertices[:end])
        np.testing.assert_allclose(half.vertices[end:], original.vertices[end:]*[-1, 1, -1],
                                   atol=1e-14, rtol=0)
        np.testing.assert_array_equal(c.prepare(half, time=24).vertices, original.vertices)
        np.testing.assert_array_equal(c.prepare(half, time=6).vertices, c.prepare(DOC, time=6).vertices)


class Textures(unittest.TestCase):
    def test_pinned_png_and_independent_materials(self):
        self.assertEqual(sha256((ROOT/SCREEN).read_bytes()).hexdigest(), REPORT["texture"]["png_sha256"])
        np.testing.assert_array_equal(_png_average(ROOT, SCREEN), REPORT["texture"]["average_srgb"])
        records = c.prepare(DOC)
        key = records.instances[25].material_id
        self.assertEqual(_preview_materials(records, ROOT)[key]["color"], "#606895")
        self.assertEqual(records.materials[key]["color"], "#ffffff")

    def test_tint_rounding_alpha_and_shared_image(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.fromarray(np.array([[[80, 100, 120, 0], [81, 128, 200, 255]]], "u1")).save(root/"a.png")
            objects = [dict(shape=dict(type="box"), material=dict(color=color, texture="a.png"))
                       for color in ("#ffffff", "#0080ff")]
            records = c.prepare(dict(objects=objects))
            with patch("preview._png_average", wraps=_png_average) as load:
                colors = _preview_materials(records, root)
                load.assert_called_once()
            self.assertEqual([colors[o.material_id]["color"] for o in records.instances],
                             ["#5172a0", "#0039a0"])

    def test_missing_unsupported_and_outside_paths(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"bad.png").write_bytes(b"not a png")
            for path in ("missing.png", "../screen.png", "/absolute.png", "bad.png",
                         "https://example.com/a.png", "image.jpg", None):
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, "texture"):
                    _png_average(root, path)
            if sys.platform != "win32":
                (root/"escape.png").symlink_to(ROOT/SCREEN)
                with self.assertRaisesRegex(ValueError, "outside"):
                    _png_average(root, "escape.png")

    def test_bilinear_centers_clamp_and_mean(self):
        image = np.array([[[0, 0, 0], [200, 0, 0]], [[0, 200, 0], [0, 0, 200]]], "u1")
        coords = np.array([[-1, -1], [.75, .25], [.25, .75], [2, 2], [.5, .5]])
        np.testing.assert_array_equal(bilinear(image, coords),
                                      [[0]*3, [200, 0, 0], [0, 200, 0], [0, 0, 200], [50]*3])


@unittest.skipUnless(c.native.threads(), "native renderer required")
class PhoneDraw(unittest.TestCase):
    def test_fast_saved_frames(self):
        player = Preview(DOC, *SIZE)
        for i in (0, 7, 18, 35, 36, 37, 38, 39, 40, 70, 100, 130, 160, 161):
            sample = REPORT["samples"][i]
            rgb, vis = player.frame_with_ids(sample["camera"], time=sample["time"])
            for name, data in (("rgb", rgb), ("faces", vis.faces), ("depth", player.depth)):
                self.assertEqual(digest(data), sample["sha256"][name], (i, name))
            self.assertEqual([r["pixels"] for r in vis.report_rows()], sample["pixels"])

    def test_remove_display_and_island(self):
        for i in (0, 37):
            cam = REPORT["samples"][i]["camera"]
            rgb, vis = Preview(DOC, *SIZE).frame_with_ids(cam)
            owners = vis.object_ids()
            for j in (25, 26):
                doc = deepcopy(DOC)
                item = doc["objects"][j]
                item["visible"] = False
                changed, other = Preview(doc, *SIZE).frame_with_ids(cam)
                mask = owners == item["id"]
                self.assertTrue(mask.any())
                np.testing.assert_array_equal(other.object_ids() != owners, mask)
                np.testing.assert_array_equal(rgb[~mask], changed[~mask])
                self.assertTrue(np.any(rgb[mask] != changed[mask]))

    def test_texture_disabled_control(self):
        plain = deepcopy(DOC)
        del plain["objects"][25]["material"]["texture"]
        player = Preview(plain, *SIZE)
        rgb, vis = player.frame_with_ids()
        self.assertEqual(digest(rgb), REPORT["texture"]["untextured_rgb_sha256"])
        original = REPORT["samples"][0]["sha256"]
        self.assertEqual(digest(vis.faces), original["faces"])
        self.assertEqual(digest(player.depth), original["depth"])
        changed = np.any(rgb != Preview(DOC, *SIZE).frame(), axis=2)
        np.testing.assert_array_equal(changed, vis.object_ids() == "obj_26")

    def test_screen_projection_and_occlusion(self):
        player = Preview(DOC, *SIZE)
        rows = {row["view"]: row for row in REPORT["samples"]}
        screen = load_screen()
        for control in REPORT["screen_samples"]:
            row = rows[control["view"]]
            rgb, vis = player.frame_with_ids(row["camera"], time=row["time"])
            original = rgb.copy()
            map_screen(rgb, vis, row["camera"], screen)
            self.assertEqual(digest(rgb), control["rgb_sha256"])
            mask = vis.object_ids() == "obj_26"
            np.testing.assert_array_equal(original[~mask], rgb[~mask])
        rgb, vis = player.frame_with_ids(time=12)
        before = rgb.copy()
        map_screen(rgb, vis, DOC["camera"], screen)
        np.testing.assert_array_equal(before, rgb)

    def test_shaded_playback_and_backwards(self):
        player = c.AnimatedView(DOC, 160, 90)
        for t in (3.5, 12, 24, 6):
            fresh = c.render(c.build(DOC, time=t), DOC["camera"], DOC["environment"], 160, 90)
            np.testing.assert_array_equal(player.frame(t), fresh)
