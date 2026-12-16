"""Step 07G. Outlines, through-cuts, compound turns and pinned gallery frames."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d as c
from preview import Preview, _png_average

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT/"tests/profiles/results"
SCENES = ("watch", "showcase", "garage", "neon", "engine")
WATCH = json.loads((ROOT/"watch.json").read_bytes())
RECT = dict(type="rect", width=4, height=3)
SQUARE = [[-.5, -.5], [.5, -.5], [.5, .5], [-.5, .5]]


def plate(profile=RECT, *holes):
    return dict(type="extrude", shape=profile, depth=1, holes=list(holes))


def part(**motion):
    return dict(objects=[dict(id="part", shape=dict(type="box"), position=[2, 0, 0],
                              scale=[1, 2, 3], animation=motion)])


def report(name):
    return json.loads((RESULTS/(name+".json")).read_bytes())


class Profiles(unittest.TestCase):
    def test_showcase_star_local_order(self):
        obj = json.loads((ROOT/"showcase.json").read_bytes())["objects"][3]
        self.assertEqual(obj["id"], "obj_4")
        v, f = c.geometry(obj["shape"])
        self.assertEqual((len(v), len(f)), (60, 36))
        np.testing.assert_allclose(v[0, :2], [0, .75], atol=1e-15)
        np.testing.assert_allclose(np.linalg.norm(v[:40:4, :2], axis=1), [.75, .32]*5)
        np.testing.assert_array_equal(f[:2], [[0, 1, 2], [0, 2, 3]])

    def test_shared_profile_generators(self):
        for kind, width in (("rect", 4), ("star", 10), ("polygon", 6), ("circle", 32)):
            shape = dict(type=kind)
            a, b = c.geometry(plate(shape))
            self.assertEqual((len(a), len(b)), (6*width, 4*width-4))
            v, _ = c.geometry(dict(type="sweep", shape=shape, path=dict(type="line"), caps=False))
            self.assertEqual(len(v), 2*width)

    def test_hole_order_normals_and_area(self):
        v, f = c.geometry(plate(RECT, SQUARE))
        self.assertEqual((len(v), len(f)), (52, 32))
        # The inner walls point into the opening. No face spans the bridge.
        a, b, d = v[f].transpose(1, 0, 2)
        normals = np.cross(b-a, d-a)
        self.assertTrue(np.all(c.dot(normals[:8], a[:8]) > 0))
        self.assertTrue(np.all(c.dot(normals[8:16], a[8:16]) < 0))
        self.assertTrue(np.all(normals[16:24, 2] > 0))
        np.testing.assert_array_equal(f[24:], f[16:24, [0, 2, 1]]+10)
        self.assertAlmostEqual(normals[16:24, 2].sum()/2, 11)

    def test_reversed_input_does_not_change_order(self):
        outer = [[-2, -1], [2, -1], [2, 1], [-2, 1]]
        a = c.geometry(plate(outer, SQUARE))
        b = c.geometry(plate(outer[::-1], SQUARE[::-1]))
        for x, y in zip(a, b):
            np.testing.assert_array_equal(x, y)
        self.assertEqual(outer[0], [-2, -1])

    def test_multiple_holes_and_sharp_cuts(self):
        holes = [(np.array(SQUARE)+[dx, 0]).tolist() for dx in (-1, 1)]
        v, f = c.geometry(plate(RECT, *holes))
        self.assertEqual((len(v), len(f)), (80, 52))
        a, b, d = v[f[24:38]].transpose(1, 0, 2)
        self.assertAlmostEqual(np.cross(b-a, d-a)[:, 2].sum()/2, 10)
        v, f = c.geometry(plate(RECT, dict(type="polygon", sides=8)))
        self.assertEqual((len(v), len(f)), (76, 48))

    def test_nine_watch_profiles_and_partial_cut(self):
        rows = [(o["id"], o["shape"]) for o in WATCH["objects"] if o["shape"].get("holes")]
        self.assertEqual(len(rows), 9)
        for key, s in rows:
            n = len(s["shape"])+sum(map(len, s["holes"]))
            h = len(s["holes"])
            expected = (640, 326) if key == "obj_20" else (6*n+4*h, 4*n+4*h-4)
            v, f = c.geometry(s)
            self.assertEqual((len(v), len(f)), expected, key)
            self.assertTrue(np.all(f[:2*n] < 4*n))
            self.assertTrue(np.all(f[2*n:] >= 4*n))

    def test_bad_profiles_and_cuts(self):
        cross = [[0, 0], [1, 1], [0, 1], [2, 0]]
        bad = [dict(type="rect", width=0), dict(type="rect", depth=1),
               dict(type="circle", points=3.5), dict(type="star", points=True),
               dict(type="star", outer=-1), dict(type="polygon", sides=513),
               dict(type="star", inner=np.nan), [], cross, SQUARE+[SQUARE[0]]]
        for x in bad:
            for s in (plate(x), plate(RECT, x)):
                with self.subTest(recipe=s), self.assertRaises(ValueError):
                    c.geometry(s)
        for holes in (None, {}, [SQUARE]*257, [SQUARE, SQUARE],
                      [SQUARE, dict(type="circle", radius=.1)], [[[5, 5], [6, 5], [5, 6]]]):
            with self.assertRaisesRegex(ValueError, "holes"):
                c.geometry(dict(plate(), holes=holes))
        with self.assertRaisesRegex(ValueError, "holes"):
            c.geometry(dict(type="box", holes=[SQUARE]))

    def test_guard_before_allocation(self):
        star = dict(type="star", points=512)
        huge = plate(RECT, *([star]*20))
        repeated = dict(type="radial", count=250, shape=plate(RECT, star))
        with patch.object(c, "_geometry", side_effect=AssertionError("allocated")):
            for recipe in (huge, repeated, plate(RECT, dict(type="star", points=0))):
                with self.assertRaisesRegex(ValueError, r"gear.shape.*(holes|expansion)"):
                    c.prepare(dict(objects=[dict(id="gear", shape=recipe, visible=False)]))


class Pivots(unittest.TestCase):
    def test_watch_both_extrema_and_seek(self):
        base = c.prepare(WATCH)
        pose = base
        pivot = np.array([-.5, .6, .8])
        for t, angle in ((.25, 150), (.75, -150), (1, 0), (.25, 150), (0, 0)):
            pose = c.prepare(pose, time=t)
            for slot in range(23, 31):
                obj = pose.instances[slot]
                self.assertEqual(obj.object_id, "obj_"+str(slot+1))
                block = slice(*obj.vertex_range)
                expected = (base.vertices[block]-pivot) @ c.rotation([0, angle, 0]).T + pivot
                np.testing.assert_allclose(pose.vertices[block], expected, atol=1e-13, rtol=0)
        np.testing.assert_array_equal(base.vertices, pose.vertices)

    def test_local_spin_then_pivot_then_orbit_and_bob(self):
        doc = part(spin=dict(axis=[0, 0, 1], speed=45), bob=dict(amplitude=2, period=4),
                   swing=dict(axis=[1, 0, 0], pivot=[0, 1, 0], period=4, amplitude=90),
                   orbit=dict(speed=30))
        xyz = c.geometry(dict(type="box"))[0] @ c.rotation([0, 0, 45]).T
        xyz = (xyz*[1, 2, 3]+[2, -1, 0]) @ c.rotation([90, 0, 0]).T + [0, 1, 0]
        xyz = xyz @ c.rotation([0, 30, 0]).T + [0, 2, 0]
        np.testing.assert_allclose(c.prepare(doc, time=1).vertices, xyz, atol=1e-14)

    def test_two_distinct_pivots_with_stepped_spin(self):
        doc = part(spin=dict(axis=[0, 0, 2], speed=45, step=2, pivot=[1, 0, 0]),
                   swing=dict(axis=[0, 1, 0], pivot=[0, 0, 2], period=10, amplitude=90))
        # At 2.5 seconds spin samples 2, swing still samples 2.5.
        xyz = c.geometry(dict(type="box"))[0]*[1, 2, 3]+[2, 0, 0]
        xyz = (xyz-[1, 0, 0]) @ c.rotation([0, 0, 90]).T + [1, 0, 0]
        xyz = (xyz-[0, 0, 2]) @ c.rotation([0, 90, 0]).T + [0, 0, 2]
        state = c.prepare(doc, time=2.5)
        np.testing.assert_allclose(state.vertices, xyz, atol=1e-14)
        self.assertEqual(len(state.instances[0].pivot_turns), 2)

    def test_pivot_spin_and_local_swing(self):
        doc = part(spin=dict(axis=[0, 0, 1], speed=90, pivot=[1, 0, 0]),
                   swing=dict(period=4, amplitude=45))
        xyz = c.geometry(dict(type="box"))[0] @ c.rotation([0, 45, 0]).T
        xyz = (xyz*[1, 2, 3]+[1, 0, 0]) @ c.rotation([0, 0, 90]).T + [1, 0, 0]
        np.testing.assert_allclose(c.prepare(doc, time=1).vertices, xyz, atol=1e-14)

    def test_invalid_pivot_even_at_zero(self):
        for pivot in (None, False, [0, 0], [0, 0, np.inf], [True, 1, 0]):
            doc = part(swing=dict(pivot=pivot))
            doc["objects"][0]["visible"] = False
            with self.assertRaisesRegex(ValueError, r"part.animation.swing.pivot"):
                c.prepare(doc)

    def test_edit_revises_bounds_without_mutating_source(self):
        base = c.prepare(part(swing=dict(pivot=[1, 0, 0], amplitude=90, period=4)), time=1)
        edit = base.document
        edit["objects"][0]["animation"]["swing"]["pivot"] = [0, 0, 0]
        changed = c.prepare(edit, previous=base, time=1)
        self.assertIn("transform", changed.instances[0].changes)
        self.assertEqual(changed.instances[0].previous_bounds, base.instances[0].bounds)
        self.assertNotEqual(changed.instances[0].bounds, base.instances[0].bounds)
        np.testing.assert_allclose(base.vertices.mean(0), [1, 0, -1], atol=1e-14)


class GalleryEvidence(unittest.TestCase):
    def test_five_scenes_and_847_views(self):
        total = 0
        for name in SCENES:
            saved = report(name)
            raw = (ROOT/(name+".json")).read_bytes()
            r = c.prepare(json.loads(raw))
            self.assertEqual(sha256(raw).hexdigest(), saved["scene_sha256"])
            self.assertEqual(sha256(r.faces.astype("<i4").tobytes()).hexdigest(),
                             saved["geometry"]["indices_sha256"])
            self.assertEqual([o.object_id for o in r.instances], [o["id"] for o in saved["objects"]])
            self.assertEqual(len(r.faces), saved["geometry"]["faces"])
            self.assertEqual(saved["views"], 171 if name == "watch" else 169)
            samples = {s["view"]: s for s in saved["samples"]}
            self.assertEqual(len(samples), saved["views"])
            for a, b in (("fixed2", "fixed9"), ("pose30", "pose121")):
                self.assertEqual(samples[a]["sha256"], samples[b]["sha256"])
            self.assertEqual(saved["different_faces"], 0)
            total += saved["views"]
        self.assertEqual(total, 847)

    def test_frozen_rounding_differences(self):
        data = json.loads((RESULTS/"differences.json").read_bytes())
        expected = dict(watch=(0, 1), garage=(0, 2), neon=(85, 0), engine=(0, 0), showcase=(0, 0))
        for name in SCENES:
            rows = data[name]
            self.assertEqual(len({(r["view"], r["x"], r["y"]) for r in rows}), len(rows))
            for r in rows:
                self.assertLessEqual(np.abs(np.subtract(r["python"], r["js"])).max(), 1)
                depths = np.array([r["python_depth"], r["js_depth"]], dtype="f4").view("i4")
                self.assertEqual(int(depths[0]-depths[1]), r["steps"])
                self.assertLessEqual(abs(r["steps"]), 1)
            self.assertEqual((sum(r["python"] != r["js"] for r in rows),
                              sum(r["steps"] != 0 for r in rows)), expected[name])

    def test_ten_neon_png_means(self):
        means = report("neon")["png_means"]
        self.assertEqual(len(means), 10)
        for src, expected in means.items():
            np.testing.assert_array_equal(_png_average(ROOT, src), expected)


@unittest.skipUnless(c.native.threads(), "native renderer required")
class ProfileDraw(unittest.TestCase):
    def test_pinned_playback_and_picking(self):
        deltas = json.loads((RESULTS/"differences.json").read_bytes())
        for name in SCENES:
            saved = report(name)
            player = Preview(json.loads((ROOT/(name+".json")).read_bytes()), *saved["size"])
            samples = {s["view"]: s for s in saved["samples"]}
            for view in ["yaw0", "pose30", "fixed2", "fixed6", "fixed9", "pose121",
                         *sorted({r["view"] for r in deltas[name]})]:
                row = samples[view]
                rgb, vis = player.frame_with_ids(row["camera"], time=row["time"])
                for key, a in (("rgb", rgb), ("depth", player.depth), ("faces", vis.faces)):
                    self.assertEqual(sha256(a.tobytes()).hexdigest(), row["sha256"][key],
                                     (name, view, key))
                self.assertEqual([r["pixels"] for r in vis.report_rows()], row["pixels"])
                for diff in deltas[name]:
                    if diff["view"] == view:
                        y, x = diff["y"], diff["x"]
                        self.assertEqual(rgb[y, x].tolist(), diff["python"])
                        self.assertEqual(player.depth[y, x], diff["python_depth"])
                        self.assertEqual(vis.records.source(vis.faces[y, x]), (diff["object"], diff["face"]))

    def test_pick_through_a_cut(self):
        scene = dict(camera=dict(yaw=0, pitch=0, distance=7, target=[0, 0, 0]),
                     environment=dict(ground=False),
                     objects=[dict(id="frame", shape=plate(RECT, SQUARE), material=dict(color="#ff0000")),
                              dict(id="back", shape=dict(type="box"), position=[0, 0, -2],
                                   material=dict(color="#00ff00"))])
        _, vis = Preview(scene, 201, 201).frame_with_ids()
        self.assertEqual(vis.object_ids()[100, 100], "back")
        self.assertEqual(vis.object_ids()[100, 132], "frame")

    def test_watch_shaded_and_fixed_cameras(self):
        player = c.AnimatedView(WATCH, 960, 540, backend="native")
        preview = Preview(WATCH, 960, 540)
        samples = {r["view"]: r for r in report("watch")["samples"]}
        for key in ("pose0", "fixed2", "fixed6", "pose30", "fixed9"):
            row = samples[key]
            t, cam = row["time"], row["camera"]
            rgb, vis = player.frame_with_ids(t, cam)
            _, fast = preview.frame_with_ids(cam, time=t)
            np.testing.assert_array_equal(vis.faces, fast.faces)
            if "shaded" in row["sha256"]:
                self.assertEqual(sha256(np.asarray(rgb).tobytes()).hexdigest(), row["sha256"]["shaded"])
            np.testing.assert_array_equal(player.mesh_at(t)[0], c.prepare(WATCH, time=t).vertices)


if __name__ == "__main__":
    unittest.main()
