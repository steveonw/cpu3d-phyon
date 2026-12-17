"""Regression and failure controls for the last gallery scene."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d as c
from preview import Preview
import procedural
from shadow_cache import ShadowCache

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT/"tests/seagrass/results"
DOC = json.loads((ROOT/"seagrass.json").read_bytes())
BLADE = dict(type="blade", height=2, segments=2, width=.5, bend=-.3, taper=.71)
PATCH = dict(type="scatter", shape=BLADE, count=5, seed=404, width=5, depth=7,
             height=[-1, 3], yaw=False, tilt=60, round=True, clump=1, scale=[.5, 1.6])


def scene(shape=BLADE, **kwargs):
    return dict(environment=dict(ground=False),
                objects=[dict(id="kelp", shape=shape, **kwargs)])


def digest(array):
    return sha256(array.tobytes()).hexdigest()


class PlantGeometry(unittest.TestCase):
    def test_ribbon_and_tip(self):
        v, f = c.geometry(BLADE)
        self.assertEqual(v.shape, (5, 3))
        np.testing.assert_array_equal(f, [[0, 1, 3], [0, 3, 2], [2, 3, 4]])
        np.testing.assert_array_equal(v[:, 2], np.float32([0, 0, -.15, -.15, -.6]))
        self.assertGreater(v[0, 0]*-1, v[3, 0])
        self.assertEqual(v[-1, 0], 0)
        for n in (1, 4, 32):
            v, f = c.geometry(dict(BLADE, segments=n))
            self.assertEqual((len(v), len(f), f.max()), (2*n+1, 2*n-1, 2*n))

    def test_pinned_round_clump_and_no_yaw(self):
        # Independent geometry.js scatter() with disk and clump rejection.
        r = c.prepare(scene(PATCH))
        smooth = r.local_normals(r.instances[0].geometry_id)
        np.testing.assert_array_equal(np.column_stack((r.vertices, smooth))[[0, 4, 10, 24]], [
            [-.8902347683906555, 1.9543215036392212, 2.769371509552002,
             .11445461958646774, .48278164863586426, .8682292699813843],
            [-.3072076141834259, 2.9154529571533203, 1.9301247596740723,
             .19832271337509155, .6832202076911926, .7027646899223328],
            [-.49196600914001465, .6716554760932922, 1.891417384147644,
             .10448895394802094, .1489403396844864, .9833101630210876],
            [-2.900132656097412, 3.5244922637939453, 2.392303943634033,
             -.09641151130199432, -.04897540807723999, .9941359162330627]])
        self.assertFalse(smooth.flags.writeable)
        # Recomputing normals from the rounded coordinates loses precision.
        self.assertFalse(np.array_equal(smooth, procedural.normals(r.vertices, r.faces)))

    def test_seed_edit_and_face_identity(self):
        base = c.prepare(scene(PATCH))
        doc = base.document
        doc["objects"][0]["shape"]["seed"] += 1
        new = c.prepare(doc, previous=base)
        self.assertEqual(new.instances[0].changes, {"geometry"})
        self.assertFalse(np.array_equal(base.vertices, new.vertices))
        np.testing.assert_array_equal(base.faces, new.faces)
        np.testing.assert_array_equal(base.faces[-3:], base.faces[:3]+20)
        self.assertEqual(base.source(14), ("kelp", 14))
        np.testing.assert_array_equal(c.prepare(scene(PATCH)).vertices, base.vertices)

    def test_defaults_and_scalar_ranges(self):
        spec = dict(type="scatter", shape=BLADE, width=7, scale=.25, height=4)
        explicit = dict(spec, count=100, depth=7, yaw=True, tilt=0, round=False, seed=1,
                        height=[0, 4], scale=[.25, .25], clump=0)
        for a, b in zip(c.geometry(spec), c.geometry(explicit), strict=True):
            np.testing.assert_array_equal(a, b)

    def test_nested_copies(self):
        radial = dict(type="radial", shape=PATCH, count=3, radius=4)
        r = c.prepare(scene(dict(PATCH, shape=radial)))
        self.assertEqual((len(r.vertices), len(r.faces)), (375, 225))
        self.assertTrue(np.isfinite(r.local_normals(r.instances[0].geometry_id)).all())
        for shape in (dict(PATCH, shape=dict(type="terrain", resolution=3)),
                      dict(PATCH, shape=dict(BLADE, noise={})), dict(PATCH, noise={})):
            self.assertFalse(c.prepare(scene(shape)).vertex_colors)

    def test_budget_before_allocation(self):
        with patch.object(procedural, "blade", side_effect=AssertionError("allocated")):
            for shape in (dict(PATCH, count=200000, shape=dict(BLADE, segments=32)),
                          dict(PATCH, shape=dict(PATCH, shape=dict(PATCH, shape=PATCH))),
                          dict(type="radial", shape=dict(PATCH, count=80000), count=5)):
                with self.assertRaisesRegex(ValueError, "expansion limit|nested"):
                    c.prepare(scene(shape, visible=False))

    def test_invalid_fields(self):
        for item in (dict(segments=0), dict(segments=True), dict(segments=33), dict(bend=-11),
                     dict(height=0), dict(width=0), dict(taper=1.1), dict(tappers=1)):
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, "kelp.shape"):
                c.prepare(scene(dict(BLADE, **item), visible=False))
        for item in (dict(count=0), dict(count=200001), dict(count=2.5), dict(tilt=91),
                     dict(seed=True), dict(seed=-1), dict(scale=[1]), dict(scale=[1, np.nan]),
                     dict(height=-2), dict(height=[1, True]), dict(depth=0), dict(clump=-.1),
                     dict(yaw=2), dict(round="yes"), dict(clumps=1), dict(shape=None)):
            with self.subTest(item=item), self.assertRaisesRegex(ValueError, "kelp.shape"):
                c.prepare(scene(dict(PATCH, **item), visible=False))


class Wind(unittest.TestCase):
    def test_pinned_offset_and_anchor(self):
        spec = dict(strength=.35, wavelength=1.7, speed=-2.4, direction=[-1, 2])
        r = c.prepare(scene(dict(BLADE, bend=0), position=[1.25, 0, 2.3],
                            animation=dict(wind=spec)), time=1.9)
        np.testing.assert_array_equal(r.vertices[:2], [[1, 0, 2.3], [1.5, 0, 2.3]])
        # Direct call to upstream windAt. The tip loses height as it bends.
        np.testing.assert_allclose(r.vertices[-1]-[1.25, 2, 2.3],
                                   [-.5189976135287516, -.34815418320313596, 1.0379952270575032],
                                   rtol=0, atol=1e-14)

    def test_zero_strength_and_direction_normalization(self):
        base = c.prepare(scene(PATCH))
        def displaced(spec):
            return c.prepare(scene(PATCH, animation=dict(wind=spec)), time=3).vertices
        np.testing.assert_array_equal(base.vertices, displaced(dict(strength=0)))
        np.testing.assert_array_equal(displaced(dict(direction=[42, 0])), displaced({}))
        self.assertFalse(np.array_equal(displaced({}), base.vertices))

    def test_base_uses_local_height(self):
        kwargs = dict(rotation=[0, 5, 90], scale=[1, 2, 3], position=[2, 3, -1])
        base = c.prepare(scene(**kwargs))
        moved = c.prepare(scene(animation=dict(wind={}), **kwargs), time=.375)
        np.testing.assert_array_equal(base.vertices[:2], moved.vertices[:2])
        self.assertLess(moved.vertices[-1, 1], base.vertices[-1, 1])

    def test_seek_with_orbit_keys_and_wind(self):
        doc = scene(PATCH, animation=dict(wind={}, orbit=dict(speed=42), swing={},
                                          keys=[dict(t=0, scale=1), dict(t=2, scale=2)]))
        base = c.prepare(doc)
        old = base.vertices.copy()
        r = base
        for t in (.375, 3, 1.5, 0, .375):
            r = c.prepare(r, time=t)
            fresh = c.prepare(doc, time=t)
            np.testing.assert_array_equal(r.vertices, fresh.vertices)
            self.assertEqual(r.instances[0].bounds, fresh.instances[0].bounds)
            self.assertEqual(r.instances[0].changes, {"transform"})
            self.assertIs(r.faces, base.faces)
        np.testing.assert_array_equal(old, base.vertices)

    def test_edit_and_rollback(self):
        r = c.prepare(scene(PATCH, animation=dict(wind={})))
        edit = r.document
        edit["objects"][0]["animation"]["wind"]["strength"] = 1
        other = c.prepare(edit, previous=r)
        self.assertEqual(other.instances[0].changes, {"transform"})
        self.assertEqual(other.instances[0].previous_bounds, r.instances[0].bounds)
        gid = r.instances[0].geometry_id
        self.assertIs(r.local_normals(gid), other.local_normals(gid))
        edit["objects"][0]["animation"]["wind"]["direction"] = [0, 0]
        with self.assertRaisesRegex(ValueError, "kelp.animation.wind.direction"):
            c.prepare(edit, previous=r)
        self.assertEqual(r.document["objects"][0]["animation"]["wind"], {})

    def test_wind_rejections(self):
        for spec in (None, [], False, dict(direction=[0, 0]), dict(direction=[1]),
                     dict(direction=[1, False]), dict(direction=[1, 2, 3]), dict(speed=np.nan),
                     dict(wavelength=0), dict(speed=-10001), dict(strength=101), dict(strenght=.3)):
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, "kelp.animation.wind"):
                c.prepare(scene(animation=dict(wind=spec), visible=False))

    def test_gallery_evidence(self):
        r = c.prepare(DOC)
        self.assertEqual((len(r.instances), len(r.motion_slots), len(r.vertices), len(r.faces)),
                         (55, 53, 269223, 204162))
        self.assertEqual(sum(o.wind is not None for o in r.instances), 49)
        self.assertEqual(sum(o["shape"].get("count", 0) for o in DOC["objects"]
                             if o["shape"].get("shape", {}).get("type") == "blade"), 35222)
        saved = json.loads((RESULTS/"seagrass.json").read_text())
        self.assertEqual(saved["geometry"]["indices_sha256"], digest(r.faces.astype("<i4")))
        self.assertEqual(saved["scene_sha256"], sha256((ROOT/"seagrass.json").read_bytes()).hexdigest())
        self.assertEqual(saved["wind"]["samples"], 35036400)
        self.assertTrue(all(o["visible_views"] > 0 for o in saved["objects"]))
        rows = {s["view"]: s for s in saved["samples"]}
        self.assertEqual(len(rows), 168)
        for a, b in (("pose30", "pose121"), ("fixed2", "fixed7")):
            self.assertEqual(rows[a]["sha256"], rows[b]["sha256"])

    def test_shadow_edges(self):
        # The right triangle includes the pixel on its diagonal in JS shadows.
        xy = np.array([[0, 0], [3, 0], [0, 3]], float)
        z = np.array([-1., -1., -1.])
        for f in (np.array([[0, 1, 2]]), np.array([[0, 2, 1]])):
            d = c.reference_shadow_depth(xy, z, f, 4)
            self.assertEqual(np.isfinite(d).sum(), 6)
            self.assertEqual(d[5], -1)
            self.assertEqual(np.isfinite(c.rasterize(xy, z, f, 4, 4, "numpy", shadow=True)[1]).sum(), 3)


@unittest.skipUnless(c.native.threads(), "native renderer required")
class SeagrassDraw(unittest.TestCase):
    def test_frames_and_seeks(self):
        data = json.loads((RESULTS/"seagrass.json").read_text())
        rows = {row["view"]: row for row in data["samples"]}
        player = Preview(DOC, *data["size"])
        for label in ("yaw0", "bed", "canopy", "pose30", "pose60", "pose120", "pose121", "fixed3"):
            row = rows[label]
            rgb, vis = player.frame_with_ids(row["camera"], time=row["time"])
            for name, array in (("rgb", rgb), ("depth", player.depth), ("faces", vis.faces)):
                self.assertEqual(digest(array), row["sha256"][name], (label, name))
            self.assertEqual([o["pixels"] for o in vis.report_rows()], row["pixels"])

    def test_shaded_frame_and_reference_shadow(self):
        data = json.loads((RESULTS/"seagrass.json").read_text())
        shadows = json.loads((RESULTS/"shadows.json").read_text())
        base = c.prepare(DOC)
        player = c.AnimatedView(base, *data["size"], backend="native")
        pose = next(row for row in data["samples"] if row["view"] == "pose60")
        image, vis = player.frame_with_ids(pose["time"], pose["camera"])
        self.assertEqual(digest(image), pose["sha256"]["shaded"])
        self.assertEqual(digest(vis.faces), pose["sha256"]["faces"])
        light = c.unit(np.array(DOC["environment"]["light"]["direction"]))
        ref = next(r for r in shadows["samples"] if r["subset"] == "scene" and r["time"] == 12)
        mesh = player.mesh_at(12)
        depth = c.shadow_pass(mesh, light, 1024, "native", reference=True)[3]
        self.assertEqual(digest(depth.astype("f4")), ref["reference_depth"])
        self.assertTrue(all(r["reference_mode_errors"] == 0 for r in shadows["samples"]))

    def test_static_shadow_cache_invalidates(self):
        doc = scene(PATCH, animation=dict(wind={}))
        doc["objects"].append(dict(id="floor", shape=dict(type="box", width=42, depth=42)))
        cache = ShadowCache(set())
        base = c.prepare(doc)
        env = base.document["environment"]
        light = c.unit(np.array(env["light"]["direction"]))
        for t in (0, .625, 2, .625):
            mesh = c.build(base, time=t)
            got = cache.update(mesh, env, 128)
            expected = c.shadow_pass(mesh, light, 128, "native")
            np.testing.assert_array_equal(got[3], expected[3])
        self.assertGreater(cache.rebuilds, 1)


if __name__ == "__main__":
    unittest.main()
