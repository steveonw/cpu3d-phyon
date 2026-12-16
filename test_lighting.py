"""Step 05B. Camera coverage, normal choice and shadow casting are independent."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d
from preview import Preview
from scene_records import FLAT, NO_SHADOW, TWO_SIDED

ROOT = Path(__file__).resolve().parent
LAB = ROOT/"tests/castle"
BACKENDS = ("numpy", "native", "hybrid") if cpu3d.native.threads() else ("numpy",)
CAMERA = dict(yaw=0, pitch=0, target=[0, 0, 0], distance=4)
ENV = dict(light=dict(direction=[1, 0, 1], color="#ffffff"), ground=False, fog=None)


def sheet(key, x=0, z=0, angle=90, size=2, **material):
    return dict(id=key, shape=dict(type="plane", width=size, depth=size),
                rotation=[angle, 0, 0], position=[x, 0, z],
                material=dict(color="#eeeeee", **material))


def scene(*objects, camera=CAMERA):
    return dict(camera=camera, environment=ENV, objects=list(objects))


class Lighting(unittest.TestCase):
    def test_materials_survive_hidden_and_shared_recipes(self):
        rec = cpu3d.prepare(scene(dict(sheet(0), visible=False), sheet(1),
                                  sheet(2, doubleSided=True, flat=True, castShadow=False)))
        mesh = cpu3d.build(rec)
        self.assertEqual(len(mesh), 5)
        self.assertEqual(len(rec.geometries), 1)
        flags = TWO_SIDED | FLAT | NO_SHADOW
        np.testing.assert_array_equal(mesh.modes, [0, 0, flags, flags])
        edit = rec.edit_copy()
        edit["objects"][2]["material"].update(doubleSided=False, castShadow=True)
        after = cpu3d.prepare(edit, previous=rec)
        self.assertEqual(after.instances[2].changes, {"material"})
        np.testing.assert_array_equal(after.face_modes(), [0, 0, FLAT, FLAT])
        np.testing.assert_array_equal(rec.face_modes(), mesh.modes)

    def test_open_surface_and_eye_facing_normal(self):
        for backend in BACKENDS:
            for flat in (True, False):
                def render(angle, two):
                    doc = scene(sheet("panel", angle=angle, flat=flat, doubleSided=two))
                    return cpu3d.StaticView(doc, 96, 96, shadows=False, backend=backend).frame_with_ids()
                front, ids = render(90, False)
                _, culled = render(-90, False)
                back, visible = render(-90, True)
                self.assertTrue(np.all(culled.faces == -1))
                self.assertGreater(int((ids.faces >= 0).sum()), 1000)
                np.testing.assert_array_equal(ids.faces >= 0, visible.faces >= 0)
                np.testing.assert_array_equal(front, back)

    def test_per_face_culling_and_unchanged_submission(self):
        # Four-pixel edges give exactly representable depth increments.
        # A rounded-down float32 depth would let a later duplicate win.
        xy = np.array([[1., 1.], [1., 5.], [5., 1.]])
        z = np.array([.25, .75, .5])
        tri = np.array([[0, 2, 1], [0, 2, 1], [0, 1, 2]])
        original = tri.copy()
        for backend in BACKENDS:
            _, depth, hit = cpu3d.rasterize(xy, z, tri, 8, 8, backend,
                                            modes=np.array([FLAT, TWO_SIDED, 0], "u1"))
            _, ref, front = cpu3d.rasterize(xy, z, tri[2:], 8, 8, backend)
            np.testing.assert_array_equal(depth, ref)
            np.testing.assert_array_equal(hit, np.where(front < 0, -1, 1))
            np.testing.assert_array_equal(tri, original)

    def test_clipped_back_face_keeps_source_and_plane(self):
        # The preceding 12 box faces are rejected. Both fan pieces must
        # inherit the material of source 12, even in the selective preview.
        cam = dict(CAMERA, target=[0, 0, -4])
        box = dict(id="behind", position=[0, 0, 2], shape=dict(type="box"))
        panel = sheet("panel", angle=0, flat=True, doubleSided=True)
        xyz = np.array([[-.8, -.6, -2.], [.8, -.6, -2.], [0., .3, .2]])
        generate = cpu3d._geometry
        def fixture(shape):
            if shape["type"] == "plane":
                return xyz, np.array([[0, 2, 1]])
            return generate(shape)

        with patch.object(cpu3d, "_geometry", fixture):
            rec = cpu3d.prepare(scene(box, panel, camera=cam))
        mesh = cpu3d.build(rec)
        for backend in BACKENDS:
            result = cpu3d.camera_pass(mesh, cam, 96, 96, backend)
            self.assertGreaterEqual(len(result.sources), 2)
            np.testing.assert_array_equal(result.sources, 12)
            np.testing.assert_array_equal(result.draw_mesh.modes, FLAT | TWO_SIDED)
            for normal in result.draw_mesh.flat_normals:
                np.testing.assert_array_equal(normal, mesh.flat_normals[12])
            self.assertGreater(int((result[4] == 12).sum()), 100)
        if cpu3d.native.threads():
            p = Preview(rec, 96, 96)
            pixels, visible = p.frame_with_ids()
            np.testing.assert_array_equal(visible.faces.ravel(), result[4])
            np.testing.assert_array_equal(p.depth.ravel(), result[3])
            self.assertEqual(len(np.unique(pixels[visible.faces == 12], axis=0)), 1)

    def test_flat_cone_differs_from_smooth(self):
        cone = dict(id="tree", shape=dict(type="cone", segments=5, radius=1, height=2))
        images = []
        for flat in (False, True):
            doc = scene(dict(cone, material=dict(flat=flat, specular=0)))
            views = [cpu3d.StaticView(doc, 96, 96, shadows=False, backend=b) for b in BACKENDS]
            rgb, visible = views[0].frame_with_ids()
            for view in views[1:]:
                other, ids = view.frame_with_ids()
                np.testing.assert_array_equal(rgb, other)
                np.testing.assert_array_equal(visible.faces, ids.faces)
            images.append(np.asarray(rgb))
        self.assertGreater(np.any(images[0] != images[1], axis=2).sum(), 100)

    def test_reversed_shadow_depth_with_slopes_and_degenerates(self):
        xy = np.array([[-2., 0.], [3., 17.], [16., 3.]])
        faces = np.array([[0, 0, 1], [0, 1, 2]])
        z = np.array([-2., -.625, .25])
        ref = cpu3d.rasterize(xy, z, faces, 16, 16, "numpy", shadow=True)
        self.assertGreater(np.isfinite(ref[1]).sum(), 50)
        for backend in BACKENDS:
            for winding in (faces, faces[:, [0, 2, 1]]):
                _, depth, owner = cpu3d.rasterize(xy, z, winding, 16, 16, backend, shadow=True)
                np.testing.assert_allclose(depth, ref[1], atol=1e-15, rtol=0)
                np.testing.assert_array_equal(owner, ref[2])

    def test_off_camera_caster_and_cast_shadow_switch(self):
        for backend in BACKENDS:
            def draw(angle, cast):
                caster = sheet("caster", 2, 2, angle, .8, castShadow=cast)
                doc = scene(sheet("receiver", size=5), caster)
                view = cpu3d.StaticView(doc, 96, 96, backend=backend)
                image, ids = view.frame_with_ids()
                self.assertEqual(ids.report()["caster"]["pixels"], 0)
                return np.asarray(image)
            a, b, off = draw(90, True), draw(-90, True), draw(-90, False)
            np.testing.assert_array_equal(a, b)
            self.assertEqual(int(np.any(a != off, axis=2).sum()), 324)
            self.assertTrue(np.all(a[48, 48] < off[48, 48]))


class CastleLighting(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((ROOT/"castle.json").read_text())
        cls.history = json.loads((LAB/"results.json").read_text())
        cls.results = json.loads((LAB/"lighting.json").read_text())

    def test_five_flag_pixels_against_the_control(self):
        rec = cpu3d.prepare(self.doc)
        changed = rec.edit_copy()
        for obj in changed["objects"]:
            obj["material"]["doubleSided"] = False
        control = cpu3d.prepare(changed, previous=rec)
        rows = self.history["sweep"]["two_sided_face_differences"]
        self.assertEqual(len(rows), 5)
        for view in sorted({r["view"] for r in rows}):
            d, i = map(int, view.split("_"))
            cam = dict(self.doc["camera"], distance=d, yaw=32+10*i)
            expected = set()
            cases = [r for r in rows if r["view"] == view]
            for backend in BACKENDS[:2]:
                a, b = (cpu3d.camera_pass(cpu3d.build(r), cam, 960, 540, backend)[4]
                        for r in (rec, control))
                for row in cases:
                    pos = row["y"]*960+row["x"]
                    expected.add(pos)
                    self.assertEqual(rec.source(a[pos]), (row["id"], row["js_face"]))
                    self.assertEqual(control.source(b[pos]), (row["id"], row["python_face"]))
                self.assertEqual(set(np.flatnonzero(a != b)), expected)

    @unittest.skipUnless(cpu3d.native.threads(), "Requires native fast lighting")
    def test_full_preview_sweep(self):
        clear = dict(self.doc, environment=dict(self.doc["environment"], fog=None))
        p = Preview(clear, 960, 540)
        checksum = sha256()
        for d in (29, 20, 10):
            for i in range(36):
                cam = dict(self.doc["camera"], distance=d, yaw=32+10*i)
                checksum.update(p.frame(cam))
        self.assertEqual(checksum.hexdigest(), self.results["sweep"]["no_fog_rgb_sha256"])

    @unittest.skipUnless(cpu3d.native.threads(), "Requires native shadow map")
    def test_shadow_map_against_full_redraw(self):
        mesh = cpu3d.build(self.doc)
        v, f = mesh[:2]
        direction = cpu3d.unit(np.array(self.doc["environment"]["light"]["direction"]))
        flags = (mesh.modes & TWO_SIDED) != 0
        def draw(faces):
            return cpu3d.shadow_pass((v, faces), direction, 1024, "native")[3]
        z = draw(f)
        np.testing.assert_array_equal(z, draw(f[:, [0, 2, 1]]))
        base = draw(f[~flags])
        np.testing.assert_array_equal(z, np.maximum(base, draw(f[flags])))
        self.assertEqual(int((base != z).sum()), 10)


if __name__ == "__main__":
    unittest.main()
