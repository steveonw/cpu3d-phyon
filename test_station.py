"""Step 07A geometry, Station playback and indexed vertex colors."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d as c
from preview import Preview
import validation

ROOT = Path(__file__).resolve().parent
DOC = json.loads((ROOT/"station.json").read_text())
REPORT = json.loads((ROOT/"tests/station/results/station.json").read_text())
SIZE = 960, 540


def triangle():
    shape = dict(type="mesh", positions=[-.4, -.25, 0, .4, -.25, 0, 0, .007, .995],
                 indices=[0, 1, 2], colors=[1, 0, 0, 0, 1, 0, 0, 0, 1])
    return dict(camera=dict(yaw=0, pitch=0, distance=1, target=[0, 0, 0]),
                environment=dict(fog=None, ground=False),
                objects=[dict(id="sail", shape=shape,
                              material=dict(color="#ffff00", specular=0, doubleSided=True))])


class Geometry(unittest.TestCase):
    def test_station_ids_and_coverage(self):
        records = c.prepare(DOC)
        self.assertEqual((len(records.instances), len(records.geometries), len(records.vertices),
                          len(records.faces)), (37, 19, 11313, 18876))
        self.assertEqual(sha256((ROOT/"station.json").read_bytes()).hexdigest(), REPORT["scene_sha256"])
        self.assertEqual(sha256(records.faces.astype("<i4").tobytes()).hexdigest(),
                         REPORT["geometry"]["indices_sha256"])
        for obj in records.instances:
            start, end = obj.face_range
            self.assertEqual(records.source(start), (obj.object_id, 0))
            self.assertEqual(records.source(end-1), (obj.object_id, end-start-1))
            v = records.vertices[slice(*obj.vertex_range)]
            np.testing.assert_array_equal(obj.bounds, (v.min(0), v.max(0)))
        self.assertEqual(records.source(18875), ("obj_37", 399))
        self.assertEqual(len(REPORT["samples"]), 158)
        self.assertTrue(all(REPORT["samples"][0]["pixels"]))

    def test_sphere_pole_rims_and_winding(self):
        v, f = c.geometry(dict(type="sphere"))
        self.assertEqual((len(v), len(f)), (544, 1024))
        np.testing.assert_allclose(np.linalg.norm(v, axis=1), .5)
        np.testing.assert_array_equal(f[62:64], [[31, 63, 0], [0, 63, 32]])
        a, b, d = v[f].transpose(1, 0, 2)
        n = np.cross(b-a, d-a)
        self.assertTrue(np.all(c.dot(n, a)[np.linalg.norm(n, axis=1) > 1e-12] > 0))
        v, f = c.geometry(dict(type="sphere", radius=2, segments=3, rings=2))
        self.assertEqual((len(v), len(f)), (9, 12))
        np.testing.assert_allclose(v[:, 1], np.repeat([-2, 0, 2], 3))

    def test_torus_closes_both_seams_and_faces_out(self):
        v, f = c.geometry(dict(type="torus"))
        self.assertEqual((len(v), len(f)), (768, 1536))
        np.testing.assert_allclose(v[0], [.5, .15, 0], atol=1e-15)
        np.testing.assert_allclose(v[4], [.35, 0, 0], atol=1e-15)
        np.testing.assert_array_equal(f[-2:], [[767, 752, 15], [752, 0, 15]])
        a, b, d = v[f].transpose(1, 0, 2)
        centers = .5*c.unit(a*[1, 0, 1])
        self.assertTrue(np.all(c.dot(np.cross(b-a, d-a), a-centers) > 0))
        edges = np.concatenate((f[:, :2], f[:, 1:], f[:, [2, 0]]))
        _, counts = np.unique(np.sort(edges, axis=1), axis=0, return_counts=True)
        self.assertTrue(np.all(counts == 2))

    def test_invalid_surface_dimensions(self):
        for kind, key, value in (("sphere", "segments", 513), ("sphere", "rings", True),
                                 ("sphere", "rings", 1), ("sphere", "radius", 0),
                                 ("torus", "tube", np.inf), ("torus", "sides", 2),
                                 ("torus", "sides", 6.), ("torus", "segments", -1)):
            with self.subTest(field=key, value=value), self.assertRaisesRegex(ValueError, key):
                c.geometry({"type": kind, key: value})

    def test_reject_invalid_hidden_mesh_before_expansion(self):
        for key, bad in (("positions", []), ("positions", [1, 2]), ("positions", [0, 0, 1e80]),
                         ("positions", [0, True, 1]), ("positions", [np.nan, 1, 1]),
                         ("indices", [0, 1, -1]), ("indices", [0, 1, 3]), ("indices", []),
                         ("indices", [[0, 1, 2]]), ("indices", [0, 1, True]),
                         ("indices", [0, 1, 2.]), ("colors", [1, 0, 0]),
                         ("colors", [0, 0, 2]*3), ("colors", [0, 1, np.nan]*3)):
            doc = triangle()
            doc["objects"][0]["visible"] = False
            doc["objects"][0]["shape"][key] = bad
            with self.subTest(value=bad), self.assertRaisesRegex(ValueError, "sail.shape."+key):
                c.prepare(doc)
        with patch.object(validation, "MAX_TRIANGLES", 0), patch.object(c, "_geometry") as expand:
            with self.assertRaisesRegex(ValueError, "limit"):
                c.prepare(triangle())
            expand.assert_not_called()
        big = triangle()
        big["objects"][0]["shape"]["positions"].extend([1, 2, 3])
        with patch.object(validation, "MAX_TRIANGLES", 1):
            with self.assertRaisesRegex(ValueError, "positions.*limit"):
                c.prepare(big)

    def test_shared_indices_unreferenced_vertices_and_color_edits(self):
        doc = triangle()
        shape = doc["objects"][0]["shape"]
        shape["positions"] += [2, 2, 0, 10, 0, 0]
        shape["colors"] += [1, 1, 1, 0, 0, 0]
        shape["indices"] += [3, 2, 1]
        doc["objects"].append(dict(id="copy", shape=deepcopy(shape)))
        first = c.prepare(doc)
        key = first.instances[0].geometry_id
        self.assertEqual(len(first.geometries), 1)
        self.assertFalse(first.vertex_colors[key].flags.writeable)
        np.testing.assert_array_equal(first.faces, [[0, 1, 2], [3, 2, 1], [5, 6, 7], [8, 7, 6]])
        shape["colors"][0] = .5
        second = c.prepare(doc, previous=first)
        self.assertEqual(first.vertex_colors[key][0, 0], 1)
        self.assertEqual(second.instances[0].changes, {"geometry"})
        self.assertIs(second.vertex_colors[key], first.vertex_colors[key])
        self.assertEqual(second.source(3), ("copy", 1))

    def test_clipped_shaded_colors_and_source(self):
        doc = triangle()
        mesh = c.build(doc)
        result = c.camera_pass(mesh, doc["camera"], 128, 96, "numpy")
        cut = result.draw_mesh
        self.assertEqual(len(cut[1]), 2)
        np.testing.assert_allclose(cut.colors.sum(axis=1), 1)
        self.assertTrue(np.any((cut.colors[:, 2] > 0) & (cut.colors[:, 2] < 1)))
        np.testing.assert_array_equal(result.sources, [0, 0])
        image, vis = c.StaticView(doc, 128, 96, shadows=False, backend="numpy").frame_with_ids()
        hit = vis.faces >= 0
        self.assertEqual(set(vis.object_ids()[hit]), {"sail"})
        self.assertEqual(set(np.asarray(image)[hit].argmax(axis=1)), {0, 1, 2})

    def test_bob_after_orbit_and_per_instance_pulse(self):
        doc = triangle()
        obj = doc["objects"][0]
        obj.update(position=[2, 0, 0], animation=dict(orbit=dict(speed=90),
                   bob=dict(axis=[2, 0, 0], amplitude=.5, period=4),
                   pulse=dict(period=4, min=0, max=2)))
        other = deepcopy(obj)
        other.update(id="still", animation={})
        doc["objects"].append(other)
        base = c.prepare(doc)
        at_one = c.prepare(base, time=1)
        self.assertEqual(at_one.instances[0].changes, {"transform", "emission"})
        np.testing.assert_allclose(at_one.vertices[0], [.5, -.25, -1.6], atol=1e-12)
        np.testing.assert_array_equal(c.build(at_one)[4][:, 5], [2, 0])
        np.testing.assert_array_equal(c.prepare(at_one, time=0).vertices, base.vertices)

    def test_blink_ignores_wall_clock(self):
        doc = triangle()
        obj = doc["objects"][0]
        obj.update(animation=dict(pulse=dict(period=4, blink=True)))
        base = c.prepare(doc)
        moved = c.prepare(base, time=1)
        self.assertIs(base.vertices, moved.vertices)
        self.assertEqual(moved.instances[0].changes, {"emission"})
        self.assertEqual([c.build(base, time=t)[4][0, 5] for t in (0, 1, 3, 1)], [.5, 1.5, .5, 1.5])

    def test_invalid_motion(self):
        for name, spec in (("bob", {"axis": [0, 0, 0]}), ("pulse", {"period": 0}),
                           ("pulse", {"blink": 1}), ("pulse", {"max": 25}),
                           ("bob", {"phase": True}), ("pulse", [])):
            doc = triangle()
            doc["objects"][0]["animation"] = {name: spec}
            with self.assertRaisesRegex(ValueError, "sail.animation."+name):
                c.prepare(doc)


@unittest.skipUnless(c.native.threads(), "native renderer required")
class StationDraw(unittest.TestCase):
    def test_reference_views_and_backward_seek(self):
        view = Preview(DOC, *SIZE)
        for i in (0, 6, 18, 35, 36, 66, 96, 126, 156, 157):
            sample = REPORT["samples"][i]
            rgb, vis = view.frame_with_ids(sample["camera"], time=sample["time"])
            for key, data in (("rgb", rgb), ("depth", view.depth), ("faces", vis.faces)):
                self.assertEqual(sha256(data.tobytes()).hexdigest(), sample["sha256"][key], (i, key))
            self.assertEqual([r["pixels"] for r in vis.report_rows()], sample["pixels"])

    def test_retained_emission_and_shadows(self):
        player = c.AnimatedView(DOC, 160, 90)
        before = player.mesh_at(0)
        saved = before[4].copy()
        for t in (.75, 1.25, 3., 0):
            actual = player.mesh_at(t)
            fresh = c.build(DOC, time=t)
            for a, b in zip(actual, fresh, strict=True):
                np.testing.assert_array_equal(a, b)
            shaded = c.render(fresh, DOC["camera"], DOC["environment"], 160, 90)
            np.testing.assert_array_equal(player.frame(t), shaded)
        np.testing.assert_array_equal(before[4], saved)

    def test_colored_preview_clipping_and_picking(self):
        doc = triangle()
        view = Preview(doc, 128, 96)
        rgb, vis = view.frame_with_ids()
        hit = vis.faces >= 0
        self.assertGreater(hit.sum(), 100)
        self.assertEqual(set(rgb[hit].argmax(axis=1)), {0, 1, 2})
        self.assertEqual(set(vis.object_ids()[hit]), {"sail"})
        np.testing.assert_array_equal(vis.faces, c.StaticView(doc, 128, 96).frame_with_ids()[1].faces)
        doc["objects"][0]["material"]["flat"] = True
        flat = Preview(doc, 128, 96).frame()
        self.assertEqual(len(np.unique(flat[hit], axis=0)), 1)

    def test_native_color_payload_and_ground(self):
        doc = triangle()
        doc["environment"]["ground"] = True
        doc["objects"][0]["animation"] = {"pulse": {"period": 4}}
        view = c.AnimatedView(doc, 128, 96, shadows=False)
        other = c.AnimatedView(doc, 128, 96, shadows=False, backend="numpy")
        for t in (0, 1, .5):
            actual, ids = view.frame_with_ids(t)
            expected, ref = other.frame_with_ids(t)
            np.testing.assert_array_equal(actual, expected)
            np.testing.assert_array_equal(ids.faces, ref.faces)
            self.assertGreater((ids.faces == 0).sum(), 0)


if __name__ == "__main__":
    unittest.main()
