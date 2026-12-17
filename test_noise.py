"""Seeded surfaces, complete gallery scenes and playback against pinned frames."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d as c
from preview import Preview
import procedural as p

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT/"tests/noise/results"
SCENES = ("garden", "lighthouse", "plush")


def scene(shape, **kwargs):
    return dict(objects=[dict(id="part", shape=shape, **kwargs)])


def report(name):
    return json.loads((RESULTS/(name+".json")).read_bytes())


class NoiseMath(unittest.TestCase):
    def test_pinned_samples(self):
        # Direct fbm and noise3 calls in upstream recipes.js and geometry.js.
        for x, y, z, seed, terrain, surface in (
                (0, 0, 0, 0, 0, -1),
                (-4.25, 1.75, -3.1, 1, .4891424278163607, .690719905355036),
                (23.41, -19.5, 2.01, 999999, .32897672835966046, -.46465562080971573),
                (-1, -2, -3, 1000000, .18885019738021794, .8994494909186497),
                (4294967296.5, -1.25, 1, 70, .5491925452875065, -.048107954895672794)):
            self.assertEqual(p.fbm(x, y, seed), terrain)
            self.assertEqual(p.noise3(x, y, z, seed), surface)
            self.assertEqual(p.noise3([x], [y], [z], seed)[0], surface)

    def test_grid_order_and_dimensions(self):
        v, f = c.geometry(dict(type="terrain", resolution=2, width=8, depth=5, height=0))
        self.assertEqual(v.shape, (9, 3))
        np.testing.assert_array_equal(v[[0, 1, 8]], [[-4, 0, -2.5], [0, 0, -2.5], [4, 0, 2.5]])
        np.testing.assert_array_equal(f[:2], [[0, 3, 1], [1, 3, 4]])
        np.testing.assert_array_equal(f[-2:], [[4, 7, 5], [5, 7, 8]])
        self.assertTrue((p.normals(v, f)[:, 1] == 1).all())

    def test_defaults_and_water_limit(self):
        default = dict(type="terrain")
        full = dict(default, seed=1, scale=.08, width=20, depth=20, resolution=96,
                    waterLevel=.35, height=4, colorize=True)
        a, b = c.prepare(scene(default)), c.prepare(scene(full))
        self.assertEqual(len(a.faces), 18432)
        np.testing.assert_array_equal(a.vertices, b.vertices)
        self.assertGreater(a.vertices[:, 1].max(), 0)
        with np.errstate(all="raise"):
            for changes in (dict(waterLevel=1), dict(height=0)):
                r = c.prepare(scene(dict(default, width=9, resolution=3, **changes)))
                self.assertEqual(r.vertices[:, 1].max(), 0)
                self.assertEqual(r.vertices[:, 2].max(), 4.5)
                colors = r.vertex_colors[r.instances[0].geometry_id]
                np.testing.assert_array_equal(colors, np.tile(np.float32([.15, .33, .52]), (16, 1)))

    def test_color_priority(self):
        y = [0, .00099, .001, .055, .06, .75, .76, .78]
        ny = [1, 0, 0, 1, .72, .6, .6, .61]
        v = np.zeros((len(y), 3))
        v[:, 1] = y
        n = np.zeros_like(v)
        n[:, 1] = ny
        with patch.object(p, "normals", return_value=n):
            colors = p.terrain_colors(v, None, 1)
        water, sand, stone = [.15, .33, .52], [.74, .68, .48], [.45, .42, .4]
        expected = [water, water, sand, sand, [.289, .474, .203], stone, stone, [.94, .95, .97]]
        np.testing.assert_array_equal(colors, np.float32(expected))

    def test_colors_shared_and_optional(self):
        shape = dict(type="terrain", resolution=8)
        r = c.prepare(dict(objects=[dict(shape=shape), dict(shape=shape, position=[5, 0, 0]),
                                    dict(shape=dict(shape, colorize=False))]))
        self.assertEqual(len(r.vertex_colors), 1)
        gid = r.instances[0].geometry_id
        self.assertEqual(gid, r.instances[1].geometry_id)
        self.assertFalse(r.vertex_colors[gid].flags.writeable)
        next_scene = c.prepare(r.document, previous=r)
        self.assertIs(next_scene.vertex_colors[gid], r.vertex_colors[gid])
        colors = c.build(r).colors
        np.testing.assert_array_equal(colors[:81], colors[81:162])
        np.testing.assert_array_equal(colors[:81], r.vertex_colors[gid]**2.2)

    def test_displacement_defaults_and_sign(self):
        shape = dict(type="plane", width=2, depth=3)
        base, faces = c.geometry(shape)
        v, f = c.geometry(dict(shape, noise={}))
        np.testing.assert_array_equal(faces, f)
        settings = dict(amplitude=.02, seed=1, octaves=3, scale=10)
        np.testing.assert_array_equal(v, c.geometry(dict(shape, noise=settings))[0])
        down, _ = c.geometry(dict(shape, noise=dict(settings, amplitude=-.02)))
        np.testing.assert_array_equal(down+v, 2*base)
        self.assertGreater(abs(v[:, 1]).max(), 0)
        self.assertLessEqual(abs(v[:, 1]).max(), .02)

    def test_weld_before_and_after(self):
        shape = dict(type="box")
        v, f = c.geometry(shape)
        r = c.prepare(scene(dict(shape, noise=dict(amplitude=.7))))
        normals = r.local_normals(r.instances[0].geometry_id)
        self.assertEqual(len(np.unique(r.vertices, axis=0)), 8)
        for corner in np.unique(v, axis=0):
            group = np.all(v == corner, axis=1)
            self.assertEqual(len(np.unique(normals[group], axis=0)), 1)
            self.assertEqual(len(np.unique(r.vertices[group], axis=0)), 1)
        np.testing.assert_array_equal(r.faces, f)

    def test_seed_edit_and_repeat(self):
        shape = dict(type="sphere", noise=dict(seed=4, octaves=6))
        a = c.prepare(scene(shape))
        doc = a.document
        doc["objects"][0]["shape"]["noise"]["seed"] = 5
        b = c.prepare(doc, previous=a)
        self.assertEqual(b.instances[0].changes, {"geometry"})
        self.assertFalse(np.array_equal(a.vertices, b.vertices))
        np.testing.assert_array_equal(a.vertices, c.prepare(scene(shape), previous=b).vertices)
        np.testing.assert_array_equal(a.faces, b.faces)

    def test_nested_attributes(self):
        shape = dict(type="terrain", resolution=3)
        radial = dict(type="radial", count=3, shape=shape)
        r = c.prepare(scene(radial))
        values = r.vertex_colors[r.instances[0].geometry_id]
        np.testing.assert_array_equal(values, np.tile(values[:16], (3, 1)))
        # JS displaceNoise returns new geometry with no input vertex colors.
        for item in (dict(radial, noise={}), dict(radial, shape=dict(shape, noise={}))):
            a = c.prepare(scene(item))
            self.assertFalse(a.vertex_colors)
            self.assertEqual(len(a.faces), 54)

    def test_noise_preflight(self):
        for spec in (None, False, 0, [], dict(amplitude=-11), dict(amplitude=float("nan")),
                     dict(scale=0), dict(scale=1001), dict(seed=-1), dict(seed=True), dict(seed=1000001),
                     dict(octaves=1.5), dict(octaves=7), dict(octaves=0), dict(octave=3)):
            shape = dict(type="sphere", noise=spec)
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, "part.shape.*noise"):
                c.prepare(scene(shape, visible=False))

    def test_terrain_preflight(self):
        for item in (dict(width=0), dict(depth=-2), dict(seed=.2), dict(seed=-1), dict(waterLevel=1.1),
                     dict(scale=float("inf")), dict(scale=0), dict(height=-1), dict(colorize=0),
                     dict(resolution=1), dict(resolution=True), dict(resolution=701), dict(res=32)):
            shape = dict(type="terrain", **item)
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, "part.shape"):
                c.prepare(scene(shape, visible=False))
        with patch.object(p, "terrain", side_effect=AssertionError("allocated")):
            with self.assertRaisesRegex(ValueError, "expansion limit"):
                c.geometry(dict(type="radial", count=2, shape=dict(type="terrain", resolution=700)))

    def test_three_scenes(self):
        for name, count in zip(SCENES, [62, 3, 54], strict=True):
            raw = (ROOT/(name+".json")).read_bytes()
            saved = report(name)
            r = c.prepare(json.loads(raw))
            self.assertEqual(len(r.motion_slots), count)
            self.assertEqual(sha256(raw).hexdigest(), saved["scene_sha256"])
            self.assertEqual(sha256(r.faces.astype("<i4").tobytes()).hexdigest(),
                             saved["geometry"]["indices_sha256"])
            self.assertEqual([obj.object_id for obj in r.instances], [obj["id"] for obj in saved["objects"]])
            samples = {s["view"]: s for s in saved["samples"]}
            self.assertEqual(len(samples), 160)
            self.assertEqual(samples["pose30"]["sha256"], samples["pose121"]["sha256"])
            self.assertEqual(saved["pixel_positions"], 82944000)
            self.assertTrue(all(row["pixels"][0] > 0 for row in samples.values()))


@unittest.skipUnless(c.native.threads(), "native renderer required")
class NoiseDraw(unittest.TestCase):
    def test_pinned_frames(self):
        for name, detail in zip(SCENES, ["slope", "shore", "fur"], strict=True):
            saved = report(name)
            player = Preview(json.loads((ROOT/(name+".json")).read_bytes()), *saved["size"])
            samples = {s["view"]: s for s in saved["samples"]}
            for view in ("yaw0", "yaw18", detail, "pose30", "pose60", "pose120", "pose121"):
                row = samples[view]
                rgb, vis = player.frame_with_ids(row["camera"], time=row["time"])
                for key, a in (("rgb", rgb), ("depth", player.depth), ("faces", vis.faces)):
                    self.assertEqual(sha256(a.tobytes()).hexdigest(), row["sha256"][key],
                                     (name, view, key))
                self.assertEqual([r["pixels"] for r in vis.report_rows()], row["pixels"])

    def test_shaded_seek(self):
        for name in SCENES:
            saved = report(name)
            player = c.AnimatedView(json.loads((ROOT/(name+".json")).read_bytes()),
                                    *saved["size"], backend="native")
            samples = {s["view"]: s for s in saved["samples"]}
            for view in ("pose60", "pose30", "pose121"):
                row = samples[view]
                image, vis = player.frame_with_ids(row["time"], row["camera"])
                for key, data in (("shaded", image), ("faces", vis.faces)):
                    self.assertEqual(sha256(data.tobytes()).hexdigest(), row["sha256"][key],
                                     (name, view, key))


if __name__ == "__main__":
    unittest.main()
