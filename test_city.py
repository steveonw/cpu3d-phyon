"""City geometry, object channels, camera sampling and cross-renderer evidence."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d as c
from keyframes import compile_track
from preview import Preview

ROOT = Path(__file__).resolve().parent
DOC = json.loads((ROOT/"city.json").read_bytes())
REPORT = json.loads((ROOT/"tests/city/results/city.json").read_bytes())
SIZE = 960, 540
TRIANGLE = dict(type="mesh", positions=[0, 0, 0, 1, 0, 0, 0, 1, 0],
                indices=[0, 1, 2], colors=[1, 0, 0, 0, 1, 0, 0, 0, 1])


def radial(shape=TRIANGLE, **options):
    return dict(type="radial", shape=shape, **options)


def scene(shape, **options):
    return dict(objects=[dict(id="spokes", shape=shape, **options)])


class Geometry(unittest.TestCase):
    def test_scene_topology_and_coverage(self):
        r = c.prepare(DOC)
        self.assertEqual((len(r.instances), len(r.geometries), len(r.materials),
                          len(r.vertices), len(r.faces), len(r.motion_slots)),
                         (319, 173, 26, 15378, 17694, 32))
        self.assertEqual(sha256((ROOT/"city.json").read_bytes()).hexdigest(), REPORT["scene_sha256"])
        self.assertEqual(sha256(r.faces.astype("<i4").tobytes()).hexdigest(),
                         REPORT["geometry"]["indices_sha256"])
        self.assertEqual([o.object_id for o in r.instances], [o["id"] for o in REPORT["objects"]])
        self.assertTrue(all(o["visible_views"] for o in REPORT["objects"]))
        for i in range(4):
            self.assertEqual(r.source(13774+i*784), ("obj_318", i*784))
        self.assertEqual(r.source(17693), ("obj_319", 783))

    def test_rounded_box_rims_caps_and_winding(self):
        for n, smooth in ((1, False), (6, False), (32, True)):
            v, f = c.geometry(dict(type="roundedBox", segments=n, smooth=smooth,
                                   width=2, height=3, depth=.5, radius=.08, cornerRadius=.24))
            width = 4*(n+1)
            self.assertEqual(v.shape, ((2*n+4)*width+2, 3))
            self.assertEqual(f.shape, (16*(n+1)**2, 3))
            np.testing.assert_allclose(np.abs(v).max(0), [1, 1.5, .25])
            np.testing.assert_array_equal(v[:width], v[-2*width-2:-width-2])
            np.testing.assert_array_equal(v[-3*width-2:-2*width-2], v[-width-1:-1])
            a, b, d = v[f].transpose(1, 0, 2)
            self.assertTrue(np.all(c.dot(np.cross(b-a, d-a), a) > 0))

    def test_rounding_limits(self):
        s = dict(type="roundedBox", width=1, height=2, depth=.25)
        for x, y in ((dict(radius=0), dict(radius=1e-5)),
                     (dict(radius=9), dict(radius=.125, cornerRadius=.5))):
            np.testing.assert_array_equal(c.geometry(s | x)[0], c.geometry(s | y)[0])

    def test_turn_axes_and_signed_sweeps(self):
        for axis, second in (("x", [0, 0, 2]), ("y", [0, 0, -2]), ("z", [0, 2, 0])):
            v, f = c.geometry(radial(axis=axis, count=4, radius=2))
            np.testing.assert_allclose(v[3], second, atol=1e-14)
            np.testing.assert_allclose(v[9], np.negative(second), atol=1e-14)
            np.testing.assert_array_equal(f, np.arange(12).reshape(4, 3))
        v, _ = c.geometry(radial(axis="z", count=3, angle=-180, startAngle=90, radius=2))
        np.testing.assert_allclose(v[::3], [[0, 2, 0], [2, 0, 0], [0, -2, 0]], atol=1e-14)

    def test_single_copy_order_of_operations(self):
        v, _ = c.geometry(radial(axis="z", count=1, startAngle=90, angle=20, radius=1,
                                 offset=[1, 2, 3], rotation=[90, 0, 0]))
        np.testing.assert_allclose(v, [[-2, 2, 3], [-2, 3, 3], [-2, 2, 4]], atol=1e-14)

    def test_nested_colors_and_identity(self):
        pattern = radial(radial(radial(count=2), count=3), count=4)
        r = c.prepare(scene(pattern))
        obj, = r.instances
        self.assertEqual(obj.face_range, (0, 24))
        self.assertEqual(r.source(23), ("spokes", 23))
        colors = r.vertex_colors[obj.geometry_id]
        np.testing.assert_array_equal(colors, np.tile(np.eye(3), (24, 1)))
        self.assertFalse(colors.flags.writeable)
        edited = c.prepare(r.document, previous=r)
        self.assertIs(edited.vertex_colors[obj.geometry_id], colors)

    def test_invalid_children_and_parameters(self):
        for shape in (radial(None), radial(count=0), radial(count=2049), radial(count=True),
                      radial(angle=np.nan), radial(axis="xy"), radial(offset=[1, 2]),
                      radial(rotation=[np.inf, 0, 0]), radial(startAngle=-36001),
                      radial(radial(radial(radial()))), radial(dict(type="mesh")),
                      radial(offset=[1e55, 0, 0]), *(dict(type="roundedBox", **kw) for kw in
                      (dict(radius=-1), dict(smooth=1), dict(segments=33), dict(segments=True),
                       dict(width=0), dict(depth=np.inf), dict(cornerRadius=-1)))):
            with self.subTest(shape=shape), self.assertRaises(ValueError):
                c.prepare(scene(shape, visible=False))

    def test_preflight_before_expansion(self):
        unused = dict(TRIANGLE, positions=[0, 0, 0]*1500)
        del unused["colors"]
        for shape in (radial(dict(type="roundedBox"), count=2048),
                      radial(radial(count=2000), count=501), radial(unused, count=2048)):
            with patch.object(c, "_geometry", side_effect=AssertionError("allocated")):
                with self.assertRaisesRegex(ValueError, "expansion"):
                    c.geometry(shape)


class Keyframes(unittest.TestCase):
    def test_sparse_times_sort_merge_and_hold(self):
        track = compile_track(dict(keys=[dict(t=2, scale=2), dict(t=1.0001, scale=4),
                                          dict(t=.9999, scale=3, emissive=.5)],
                                   ease="linear"), "object")
        self.assertEqual(track.at(-10)["scale"], (3, 3, 3))
        self.assertEqual(track.at(1.5), dict(scale=(2.5,)*3, emissive=.5))
        self.assertEqual(track.at(20)["scale"], (2, 2, 2))

    def test_eases_and_interior_step_key(self):
        spec = dict(keys=[dict(t=t, emissive=v) for t, v in ((0, 0), (2, 4), (5, 3))])
        self.assertEqual(compile_track(spec, "a").at(.5)["emissive"], .625)
        self.assertEqual(compile_track(dict(spec, ease="linear"), "a").at(.5)["emissive"], 1)
        step = compile_track(dict(spec, ease="step"), "a")
        self.assertEqual([step.at(t)["emissive"] for t in (2, 2.001, 5)], [0, 4, 3])
        spline = compile_track(dict(spec, ease="spline"), "a")
        self.assertAlmostEqual(spline.at(1)["emissive"], 2.35)

    def test_blimp_parts_seek_together(self):
        start = c.prepare(DOC)
        now = start
        for t, center in ((6, (0, 29, 21)), (12, (-27, 29, 0)), (0, (27, 29, 0))):
            now = c.prepare(now, time=t)
            self.assertEqual({obj.position for obj in now.instances[-4:]}, {center})
            self.assertEqual(len({obj.rotation for obj in now.instances[-4:]}), 1)
            np.testing.assert_array_equal(now.vertices, c.prepare(DOC, time=t).vertices)
        np.testing.assert_array_equal(now.vertices, start.vertices)
        self.assertEqual(start.document["objects"][-1]["animation"], DOC["objects"][-1]["animation"])

    def test_emission_pulse_and_scale(self):
        keys = [dict(t=0, scale=1, emissive=1), dict(t=1, scale=[3, 1, 2], emissive=3)]
        doc = scene(TRIANGLE, material=dict(emissive=.5),
                    animation=dict(keys=keys, pulse=dict(min=2, max=2)))
        r = c.prepare(doc)
        changed = c.prepare(r, time=.5)
        o, = changed.instances
        self.assertEqual((o.scale, o.pulse), ((2, 1, 1.5), 4))
        self.assertEqual(o.changes, {"transform", "emission"})
        self.assertEqual(r.materials[o.material_id]["emissive"], .5)
        self.assertEqual(c.prepare(changed, time=0).instances[0].pulse, 2)

    def test_mixed_orbit_and_keys(self):
        keys = [dict(t=0, position=[0, 0, 0]), dict(t=2, position=[3, 1, 2])]
        d = scene(TRIANGLE, animation=dict(keys=keys, orbit=dict(speed=90)))
        r = c.prepare(d)
        np.testing.assert_allclose(c.prepare(r, time=1).vertices[0], [1, .5, -1.5], atol=1e-14)

    def test_camera_independent_and_optional(self):
        r = c.prepare(DOC)
        camera = c.camera_at(r, 12)
        self.assertEqual(camera, dict(yaw=78, pitch=21, distance=72, target=[0, 11, 0]))
        camera["target"][0] = -5
        self.assertEqual(c.camera_at(r, 12)["target"], [0, 11, 0])
        self.assertEqual(r.document["camera"], DOC["camera"])
        static = scene(TRIANGLE)
        self.assertEqual(c.camera_at(static, 10), c.prepare(static).document["camera"])
        static["animation"] = dict(camera=dict(keys=[dict(t=0, yaw=80)]))
        self.assertEqual(c.camera_at(static, 10), dict(c.prepare(static).document["camera"], yaw=80))

    def test_station_camera_path(self):
        r = c.prepare(json.loads((ROOT/"station.json").read_bytes()))
        data = json.loads((ROOT/"tests/station/results/station.json").read_bytes())
        for row in data["samples"][36:]:
            self.assertEqual(c.camera_at(r, row["time"]), row["camera"])

    def test_invalid_key_data(self):
        for spec in (dict(keys=[dict(t=0)]), dict(keys=[dict(t=0, scale=True)]),
                     dict(keys=[dict(t=np.nan, scale=1)]), dict(keys=[dict(t=-1, scale=1)]),
                     dict(keys=[dict(t=0, emissive=-1)]), dict(keys=[dict(t=0, scale=1)]*257),
                     dict(keys=[dict(t=0, scale=1)], ease="bad")):
            with self.assertRaises(ValueError):
                c.prepare(scene(TRIANGLE, animation=spec, visible=False))
        for spec in ([], dict(camera=[]), dict(camera=dict(keys=[dict(t=0, pitch=100)]))):
            with self.assertRaises(ValueError):
                c.prepare(dict(scene(TRIANGLE), animation=spec))
        with self.assertRaises(ValueError):
            c.camera_at(DOC, np.nan)


@unittest.skipUnless(c.native.threads(), "native renderer required")
class CityDraw(unittest.TestCase):
    def test_saved_frames_and_backward_seek(self):
        view = Preview(DOC, *SIZE)
        for i in (0, 17, 35, 36, 37, 38, 39, 40, 70, 100, 106, 130, 160, 161):
            sample = REPORT["samples"][i]
            t = sample["time"]
            cam = c.camera_at(view.records, t) if i >= 40 else sample["camera"]
            rgb, vis = view.frame_with_ids(cam, time=t)
            for name, data in (("rgb", rgb), ("depth", view.depth), ("faces", vis.faces)):
                self.assertEqual(sha256(data.tobytes()).hexdigest(), sample["sha256"][name], (i, name))
            self.assertEqual([r["pixels"] for r in vis.report_rows()], sample["pixels"])

    def test_remove_each_blimp_part(self):
        sample = REPORT["samples"][37]
        cam = sample["camera"]
        rgb, vis = Preview(DOC, *SIZE).frame_with_ids(cam)
        ids = vis.object_ids()
        self.assertTrue(all(sample["fin_pixels"]))
        for i in (-2, -1):
            doc = deepcopy(DOC)
            obj = doc["objects"][i]
            obj["visible"] = False
            actual, owners = Preview(doc, *SIZE).frame_with_ids(cam)
            mask = ids == obj["id"]
            self.assertEqual(int(mask.sum()), sample["pixels"][i])
            self.assertTrue(np.any(actual[mask] != rgb[mask]))
            np.testing.assert_array_equal(actual[~mask], rgb[~mask])
            np.testing.assert_array_equal(owners.object_ids() != ids, mask)

    def test_retained_and_fresh_shaded(self):
        r = c.prepare(DOC)
        player = c.AnimatedView(r, 160, 90)
        for t in (3.5, 13.2, 24, 0):
            cam = c.camera_at(r, t)
            fresh = c.render(c.build(DOC, time=t), cam, DOC["environment"], 160, 90)
            np.testing.assert_array_equal(player.frame(t, cam), fresh)
