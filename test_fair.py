"""Fair geometry, world motion, camera sampling and picking regression tests."""
from hashlib import sha256
import json
import math
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import cpu3d as c
from preview import Preview

ROOT = Path(__file__).resolve().parent
DOC = json.loads((ROOT/"fair.json").read_bytes())


def tube(**kw):
    return dict({"type": "tube", "path": [[0, 0, 0], [0, 0, 2]], "sides": 8}, **kw)


def lathe(**kw):
    return dict({"type": "lathe", "profile": [[0, 0], [1, 0], [1, 2], [0, 2]],
                 "segments": 4, "phiLength": 90}, **kw)


def flow(spec, **motion):
    return dict(objects=[dict(id="part", position=[1, 0, 0], scale=[2, 3, 4],
                              material=dict(emissive=2), shape=dict(type="box"),
                              animation=dict(flow=spec, **motion))])


class Surfaces(unittest.TestCase):
    def test_cut_walls_and_caps(self):
        v, f = c.geometry(lathe())
        self.assertEqual((len(v), len(f)), (28, 28))
        np.testing.assert_array_equal(f[:2], [[0, 5, 1], [1, 5, 6]])
        self.assertFalse(np.any(np.ptp(f[:24] % 5, axis=1) > 1))
        np.testing.assert_allclose(v[20:24], v[0:20:5])
        np.testing.assert_allclose(v[24:], v[4:20:5])
        a, b, d = v[f[-4:]].transpose(1, 0, 2)
        normal = np.cross(b-a, d-a)
        self.assertTrue(np.all(normal[:2, 2] < 0))
        self.assertTrue(np.all(normal[2:, 0] < 0))

    def test_reverse_and_offset(self):
        profile = [[.2, 0], [1, 0], [1, 1], [.2, 1], [.2, 0]]
        for length in (90, 360):
            v, f = c.geometry(lathe(profile=profile, phiStart=-90, phiLength=length))
            backward = c.geometry(lathe(profile=profile[::-1], phiStart=-90, phiLength=length))
            self.assertEqual(len(f), 36 if length < 360 else 32)
            np.testing.assert_allclose(v[0], [0, 0, -.2], atol=1e-15)
            # Reversing a closed loop changes its starting vertex.
            for points in (v, backward[0]):
                width = 4 if length == 360 else 5
                np.testing.assert_array_equal(points[:width], points[4*width:5*width])
            self.assertEqual(set(map(tuple, v)), set(map(tuple, backward[0])))

    def test_open_profile_has_no_cut_caps(self):
        v, f = c.geometry(lathe(profile=[[1, 0], [1, 2]], phiLength=135, phiStart=25))
        self.assertEqual((v.shape, f.shape), ((10, 3), (8, 3)))
        np.testing.assert_allclose(v[4], [math.cos(math.radians(160)), 0, math.sin(math.radians(160))])

    def test_expansion_and_angle_limits(self):
        large = dict(type="radial", count=32, shape=lathe(segments=512, profile=[[0, 0]]*40))
        for bad in (lathe(phiLength=0), lathe(phiLength=361), lathe(phiStart=math.inf),
                    lathe(phiStart=-36001), tube(phiLength=90), large,
                    tube(path=dict(type="helix", steps=4096), sides=512)):
            with self.subTest(bad=bad), patch.object(c, "_geometry", side_effect=AssertionError), self.assertRaises(ValueError):
                c.geometry(bad)

    def test_open_tube_equals_swept_circle(self):
        path = dict(type="helix", turns=1.25, steps=24)
        shape = dict(type="sweep", path=path, shape=dict(type="circle", points=8, radius=.1))
        for caps in (True, False):
            v, f = c.geometry(tube(path=path, caps=caps, twist=90, scaleEnd=.25))
            a, b = c.geometry(dict(shape, caps=caps, twist=90, scaleEnd=.25))
            np.testing.assert_array_equal(v, a)
            np.testing.assert_array_equal(f, b)
            self.assertEqual((len(v), len(f)), (200+18*caps, 384+16*caps))

    def test_closed_seam_and_winding(self):
        for kind in ("circle", "torusKnot"):
            v, f = c.geometry(tube(path=dict(type=kind, steps=64)))
            self.assertEqual((len(v), len(f)), (512, 1024))
            self.assertTrue(np.any(f[-16:] < 8))
            edges = np.sort(np.vstack([f[:, pair] for pair in ([0, 1], [1, 2], [2, 0])]), axis=1)
            self.assertTrue(np.all(np.unique(edges, axis=0, return_counts=True)[1] == 2))
            a, b, d = v[f].transpose(1, 0, 2)
            self.assertGreater((a*np.cross(b, d)).sum(), 0)

    def test_bad_tube_paths(self):
        for shape in (tube(closed=True), tube(sides=2), tube(sides=True), tube(radius=0),
                      tube(path=dict(type="circle", steps=2)), tube(path=dict(type="helix", turns=0)),
                      tube(path=dict(type="torusKnot", q=0)), tube(path=dict(type="helix", turn=5)),
                      tube(path=dict(type="unknown")), tube(path=[[0, 0, 0]]*3)):
            with self.subTest(shape=shape), self.assertRaises(ValueError):
                c.geometry(shape)

    def test_carousel_and_coaster(self):
        records = c.prepare(DOC)
        for slot in (95, 96):
            obj = records.instances[slot]
            self.assertEqual(np.diff(obj.face_range).item(), 360)
            self.assertEqual(np.diff(obj.vertex_range).item(), 360)
        for slot, width in ((176, 6), (177, 6), (178, 8)):
            obj = records.instances[slot]
            v, f = records.geometries[obj.geometry_id]
            self.assertEqual((len(v), len(f)), (240*width, 480*width))
            path = DOC["objects"][slot]["shape"]["path"]
            np.testing.assert_allclose(v.reshape(240, width, 3).mean(1), path, atol=2e-6, rtol=0)
            self.assertEqual(records.source(obj.face_range[1]-1), (obj.object_id, len(f)-1))


class Flow(unittest.TestCase):
    def test_fade_and_repeat(self):
        scene = flow(dict(fade=.25))
        r = c.prepare(scene)
        for t, offset, gain in ((0, 0, 0), (.25, .5, .5), (.5, 1, 1), (1.75, 3.5, .5),
                                (2., 0, 0), (-.25, 3.5, .5), (.25, .5, .5)):
            r = c.prepare(r, time=t)
            obj = r.instances[0]
            np.testing.assert_allclose(np.mean(obj.bounds, axis=0), [1+offset, 0, 0])
            np.testing.assert_allclose(obj.scale, np.array([2, 3, 4])*max(.001, gain))
            self.assertEqual(obj.pulse, gain*2)
            np.testing.assert_array_equal(r.vertices, c.prepare(scene, time=t).vertices)
            self.assertEqual(c.build(r)[4][0, 5], gain*2)

    def test_world_travel_after_mixed_motion(self):
        doc = flow(dict(speed=-1, phase=.75, axis=[0, 0, 8], fade=0),
                   orbit=dict(axis=[0, 0, 1], speed=90, center=[0, 0, 0]),
                   spin=dict(axis=[1, 0, 0], speed=45),
                   bob=dict(axis=[0, 1, 0], amplitude=2, period=4))
        obj = c.prepare(doc, time=1).instances[0]
        np.testing.assert_allclose(np.mean(obj.bounds, axis=0), [0, 3, 2], atol=1e-14)
        self.assertEqual(obj.pulse, 2)

    def test_keyed_size_and_light_with_pulse(self):
        doc = flow(dict(fade=.25), pulse=dict(min=.25, max=.25),
                   keys=[dict(t=0, scale=2, emissive=4), dict(t=.5, scale=4, emissive=8)])
        r = c.prepare(doc, time=.5)
        for t in (.25, 0, .25):
            r = c.prepare(r, time=t)
            o = r.instances[0]
            self.assertEqual(o.pulse, .75 if t else 0)
            self.assertEqual(o.scale, (1.5,)*3 if t else (.002,)*3)
            self.assertEqual(r.materials[o.material_id]["emissive"], 2)

    def test_zero_speed_and_instant_reset(self):
        r = c.prepare(flow(dict(speed=0, phase=-.25, fade=0)))
        new = c.prepare(r, time=99)
        self.assertIs(r.vertices, new.vertices)
        self.assertEqual(new.instances[0].bob, (3., 0, 0))
        self.assertEqual(c.prepare(flow(dict(fade=0)), time=2).instances[0].scale, (2, 3, 4))

    def test_reject_malformed_and_recover(self):
        r = c.prepare(flow({}))
        for bad in (False, None, dict(axis=[0, 0, 0]), dict(distance=.0001), dict(speed=True),
                    dict(phase=math.nan), dict(fade=-.1), dict(fade=.51), dict(fades=.1)):
            doc = flow(bad)
            doc["objects"][0]["visible"] = False
            with self.assertRaisesRegex(ValueError, "part.animation.flow"):
                c.prepare(doc, previous=r)
        with self.assertRaises(ValueError):
            c.prepare(r, time=1e308)
        np.testing.assert_array_equal(c.prepare(r, time=.5).vertices, c.prepare(flow({}), time=.5).vertices)

    def test_all_five_balloon_paths(self):
        r = c.prepare(DOC)
        for t in (0, .72, 1.44, 6, 11.999, 12, 24, .72):
            r = c.prepare(r, time=t)
            for i in range(5):
                spec = DOC["objects"][241+i]["animation"]["flow"]
                k = (t/12 + i/5) % 1
                a = np.array(spec["axis"])
                obj = r.instances[241+i]
                np.testing.assert_allclose(obj.bob, a*(32*k/np.linalg.norm(a)), atol=1e-12)
                u = min(1, k/.12, (1-k)/.12)
                base = np.array(DOC["objects"][241+i]["scale"])
                np.testing.assert_allclose(obj.scale, base*max(.001, u*u*(3-2*u)), atol=1e-12)



REPORT = json.loads((ROOT/"tests/fair/results/fair.json").read_text())
SAMPLES = {row["view"]: row for row in REPORT["samples"]}


def digest(a):
    return sha256(np.ascontiguousarray(a)).hexdigest()


class FairScene(unittest.TestCase):
    def test_unchanged_scene_and_coverage(self):
        self.assertEqual(sha256((ROOT/"fair.json").read_bytes()).hexdigest(), REPORT["scene_sha256"])
        r = c.prepare(DOC)
        self.assertEqual((len(r.instances), len(r.vertices), len(r.faces), len(r.motion_slots)),
                         (339, 62738, 98046, 202))
        self.assertEqual(digest(r.faces.astype("<i4")), REPORT["geometry"]["indices_sha256"])
        counts = np.array([row["pixels"] for row in REPORT["samples"]])
        self.assertEqual(counts.shape, (318, 339))
        self.assertTrue(np.all(counts.max(0) > 0))
        self.assertEqual(counts.max(0).tolist(), [obj["max_pixels"] for obj in REPORT["objects"]])

    def test_all_ride_keys_and_camera_path(self):
        keys = {k["t"] for o in DOC["objects"] for k in o.get("animation", {}).get("keys", [])}
        times = set()
        r = c.prepare(DOC)
        for name, row in SAMPLES.items():
            if name.startswith(("pose", "key")):
                self.assertEqual(c.camera_at(r, row["time"]), row["camera"])
                times.add(row["time"])
        self.assertFalse(keys-times)
        self.assertEqual(SAMPLES["pose30"]["sha256"], SAMPLES["pose121"]["sha256"])
        self.assertEqual(SAMPLES["ride1"]["sha256"], SAMPLES["ride7"]["sha256"])

    def test_all_gondolas_stay_upright(self):
        # In the world frame each cabin retains only its small authored sway.
        r = c.prepare(dict(objects=DOC["objects"][28:92]))
        center = np.array([-14, 12.5, -4])
        for t in (0, .75, 2.25, 6, 12, 18, 24, .75):
            r = c.prepare(r, time=t)
            orbit = c.rotation([0, 0, 15*t])
            for item in r.instances:
                source = DOC["objects"][int(item.object_id[4:])-1]
                sway = source["animation"]["swing"]
                angle = 3*math.sin(math.tau*(t/3+sway["phase"]))
                pivot = center + orbit @ (np.array(source["position"])-center)
                local = r.geometries[item.geometry_id][0]
                expected = local @ c.rotation([0, 0, angle]).T + pivot
                np.testing.assert_allclose(r.vertices[slice(*item.vertex_range)], expected, atol=1e-12, rtol=0)

    def test_mixed_pose_retention(self):
        r = c.prepare(DOC)
        for t in (.214, 7.1, 12, 23.786, .214):
            r = c.prepare(r, time=t)
            fresh = c.prepare(DOC, time=t)
            np.testing.assert_array_equal(r.vertices, fresh.vertices)
            self.assertEqual([o.pulse for o in r.instances], [o.pulse for o in fresh.instances])


@unittest.skipUnless(c.native.threads(), "native renderer required")
class FairDraw(unittest.TestCase):
    def test_saved_views_and_high_face_ids(self):
        player = Preview(DOC, *REPORT["size"])
        images = {"yaw0": "fair", "wheel": "fair-wheel", "canopy": "fair-canopy", "rails": "fair-rails"}
        for name in (*images, "pose30", "pose60", "pose90", "pose120", "pose121",
                     "key0", "key100", "ride1", "ride3", "ride5", "ride7", "float1", "float6", "float7", "float9"):
            row = SAMPLES[name]
            rgb, vis = player.frame_with_ids(row["camera"], time=row["time"])
            self.assertEqual(digest(rgb), row["sha256"]["rgb"], name)
            self.assertEqual(digest(player.depth), row["sha256"]["depth"], name)
            self.assertEqual(digest(vis.faces), row["sha256"]["faces"], name)
            self.assertEqual([o["pixels"] for o in vis.report_rows()], row["pixels"])
            if name in images:
                with Image.open(ROOT/"docs"/(images[name]+".png")) as saved:
                    np.testing.assert_array_equal(rgb, saved)
            if name == "float1":
                first, end = player.records.instances[241].face_range
                self.assertGreater(first, 65535)
                pixels = np.argwhere((vis.faces >= first) & (vis.faces < end))
                self.assertEqual(len(pixels), 49)
                y, x = pixels[0]
                self.assertEqual(vis.at(x, y), "obj_242")

    def test_retained_shading_and_picking(self):
        player = c.AnimatedView(DOC, *REPORT["size"], backend="native")
        for name in ("pose0", "pose60", "pose120", "pose121"):
            row = SAMPLES[name]
            image, ids = player.frame_with_ids(row["time"], row["camera"])
            self.assertEqual(digest(image), row["sha256"]["shaded"])
            self.assertEqual(digest(ids.faces), row["sha256"]["faces"])

    def test_flow_excludes_pure_orbit_batch(self):
        orbit = dict(axis=[0, 1, 0], center=[0, 0, 0], speed=30)
        doc = flow({}, orbit=orbit)
        doc["objects"].append(dict(doc["objects"][0], id="other", position=[-2, 1, 1]))
        player = Preview(doc, 120, 80)
        self.assertIsNone(player._plan)
        self.assertFalse(player._batches)
        for t in (.12, .7, 1.95, 0):
            rgb = player.frame(time=t)
            fresh = Preview(doc, 120, 80, time=t)
            np.testing.assert_array_equal(rgb, fresh.frame())
            np.testing.assert_array_equal(player.depth, fresh.depth)


if __name__ == "__main__":
    unittest.main()
