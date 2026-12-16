"""Step 03. Object identity survives edits and is independent of draw order."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import unittest

import numpy as np

import cpu3d
import orbit
from preview import Preview

BACKENDS = ["numpy"] + (["native", "hybrid"] if cpu3d.native.threads() else [])


def boxes():
    return dict(camera=dict(yaw=0, pitch=0, distance=4.5, target=[0, 0, 0]),
                objects=[dict(id=i, shape=dict(type="box", width=1, height=1, depth=1),
                              material=dict(color="#ff0000", flat=True)) for i in (42, 0)])


def views(scene, w=64, h=64):
    for backend in BACKENDS:
        yield cpu3d.StaticView(scene, w, h, shadows=False, backend=backend)
    if cpu3d.native.threads():
        yield Preview(scene, w, h)


class TestScene(unittest.TestCase):
    def test_chess_sources_and_hidden_first_instance(self):
        doc = json.loads(Path(__file__).with_name("chess.json").read_text())
        initial = cpu3d.prepare(doc)
        ids = [o["id"] for o in doc["objects"]]
        self.assertEqual((len(ids), len(initial.geometries), len(initial.materials)), (109, 13, 8))
        self.assertEqual(len(initial.faces), 40224)
        doc["objects"][0]["visible"] = False
        edited = cpu3d.prepare(doc, previous=initial)
        self.assertEqual(edited.instances[0].face_range, (0, 0))
        self.assertEqual(edited.instances[0].changes, {"visibility"})
        self.assertIsNone(edited.instances[0].bounds)
        self.assertEqual(edited.instances[0].previous_bounds, initial.instances[0].bounds)
        for records in (initial, edited):
            mesh = cpu3d.build(records)
            self.assertEqual(len(mesh), 5)
            self.assertIs(mesh.records, records)
            self.assertEqual([o.object_id for o in records.instances], ids)
            for i, obj in enumerate(records.instances):
                if not obj.visible:
                    continue
                start, stop = obj.face_range
                self.assertEqual(records.source(start), (ids[i], 0))
                self.assertEqual(records.source(stop-1), (ids[i], stop-start-1))
                np.testing.assert_array_equal(records.face_instance[start:stop], i)
                np.testing.assert_array_equal(records.local_face[start:stop], np.arange(stop-start))
                np.testing.assert_array_equal(mesh[3][start:stop], i - int(records is edited))
                self.assertIs(records.geometries[obj.geometry_id], initial.geometries[obj.geometry_id])
            for index in (-1, len(records.faces)):
                with self.assertRaises(IndexError):
                    records.source(index)
        doc["objects"][0]["visible"] = True
        restored = cpu3d.prepare(doc, previous=edited)
        self.assertEqual(restored.instances[0].revision, 3)
        self.assertEqual(restored.instances[0].bounds, initial.instances[0].bounds)
        self.assertEqual(restored.instances[1:], cpu3d.prepare(initial.edit_copy(), previous=initial).instances[1:])

    def test_changes_and_bounds(self):
        records = cpu3d.prepare(boxes())
        self.assertEqual((len(records.geometries), len(records.materials)), (1, 1))
        doc = records.edit_copy()
        doc["objects"][0].update(position=[1, 2, 3], scale=2)
        doc["objects"][1]["material"]["emissive"] = .5
        doc.update(environment={"lights": [], "fog": None})
        doc["camera"]["yaw"] = 90
        moved = cpu3d.prepare(doc, previous=records)
        a, b = moved.instances
        self.assertEqual(moved.changes, {"camera", "environment"})
        self.assertEqual((a.changes, b.changes), ({"transform"}, {"emission"}))
        self.assertEqual(a.previous_bounds, ((-.5,)*3, (.5,)*3))
        self.assertEqual(a.bounds, ((0, 1, 2), (2, 3, 4)))
        self.assertEqual(b.revision, 2)
        doc["objects"][1]["material"]["color"] = "#0000ff"
        doc["objects"][1]["shape"]["height"] = 2
        changed = cpu3d.prepare(doc, previous=moved)
        self.assertEqual(changed.instances[1].changes, {"geometry", "material"})
        self.assertEqual(changed.instances[0].revision, 2)
        self.assertFalse(changed.instances[0].changes)

    def test_generated_and_deleted_ids(self):
        doc = boxes()
        for obj in doc["objects"]:
            del obj["id"]
        records = cpu3d.prepare(doc)
        self.assertNotIn("id", doc["objects"][0])
        edit = records.edit_copy()
        removed = edit["objects"].pop(0)
        edit["objects"].append(doc["objects"][0])
        next_scene = cpu3d.prepare(edit, previous=records)
        self.assertEqual([o.object_id for o in next_scene.instances], ["obj_2", "obj_3"])
        self.assertEqual(next_scene.removed, {"obj_1": records.instances[0].bounds})
        edit["objects"].append(removed)
        with self.assertRaisesRegex(ValueError, "retired"):
            cpu3d.prepare(edit, previous=next_scene)

    def test_invalid_ids(self):
        for key in (0, False, "", 1.5, []):
            scene = boxes()
            scene["objects"][0]["id"] = key
            with self.assertRaisesRegex(ValueError, "id"):
                cpu3d.prepare(scene)


class TestVisibility(unittest.TestCase):
    def test_submission_wins_and_owned_maps(self):
        records = cpu3d.prepare(boxes())
        doc = records.edit_copy()
        doc["objects"].reverse()
        reverse = cpu3d.prepare(doc, previous=records)
        self.assertEqual(reverse.changes, {"order"})
        for scene, first, second in [(records, 42, 0), (reverse, 0, 42)]:
            for view in views(scene):
                self.assertIs(view.records, scene)
                original = np.array(view.frame())
                rgb, result = view.frame_with_ids()
                np.testing.assert_array_equal(rgb, original)
                self.assertEqual(result.at(32, 32), first)
                self.assertIsNone(result.at(0, 0))
                with self.assertRaises(IndexError):
                    result.at(-1, 0)
                rows, cols = np.where(result.faces >= 0)
                report = result.report()
                self.assertEqual(report[first]["bbox"], (cols.min(), rows.min(), cols.max()+1, rows.max()+1))
                self.assertEqual(report[first]["pixels"], len(rows))
                self.assertEqual(report[second], dict(visible=True, pixels=0, bbox=None))
                previous = result.faces.copy()
                _, later = view.frame_with_ids(dict(doc["camera"], target=[100, 0, 0]))
                self.assertIsNone(later.at(32, 32))
                np.testing.assert_array_equal(result.faces, previous)

    def test_hidden_and_shared_material(self):
        doc = boxes()
        doc["objects"][0]["visible"] = False
        for view in views(cpu3d.prepare(doc)):
            _, result = view.frame_with_ids()
            self.assertEqual(result.at(32, 32), 0)
            self.assertEqual(set(result.object_ids().ravel()), {0, None})
            self.assertEqual(result.report()[42], dict(visible=False, pixels=0, bbox=None))

    def test_pitch_clamps(self):
        scene = cpu3d.prepare(boxes())
        for view in views(scene):
            for sign in (-1, 1):
                images = [np.array(view.frame(dict(scene.document["camera"], yaw=45, pitch=sign*p)))
                          for p in (89, 89.2, 90)]
                for image in images[1:]:
                    np.testing.assert_array_equal(image, images[0])

    def test_empty_and_hidden_sky(self):
        for hidden in (False, True):
            doc = boxes()
            if hidden:
                for obj in doc["objects"]:
                    obj["visible"] = False
            else:
                doc["objects"].clear()
            scene = cpu3d.prepare(doc)
            for height in (1, 3):
                sky = np.array([[23, 26, 33], [53, 58, 67], [84, 89, 102]])[:height]
                renderers = [cpu3d.StaticView(scene, 5, height, backend=k) for k in BACKENDS]
                if cpu3d.native.threads():
                    renderers.append(Preview(scene, 5, height))
                for view in renderers:
                    rgb, result = view.frame_with_ids()
                    np.testing.assert_array_equal(rgb, np.repeat(sky[:, None], 5, axis=1))
                    np.testing.assert_array_equal(result.faces, -1)
                    self.assertEqual(set(result.object_ids().ravel()), {None})
                    self.assertEqual(len(result.report()), len(doc["objects"]))
                    if isinstance(view, Preview):
                        np.testing.assert_array_equal(view.depth, 0)

    def test_empty_rasters_and_shadow_lookup(self):
        for backend in BACKENDS:
            for shadow in (False, True):
                _, depth, winner = cpu3d.rasterize(np.empty((0, 2)), np.empty(0),
                                                   np.empty((0, 3), np.int64), 2, 3,
                                                   backend, shadow=shadow)
                np.testing.assert_array_equal(depth, -np.inf if shadow else 0)
                np.testing.assert_array_equal(winner, -1)
        lookup = cpu3d.shadow_pass(cpu3d.build(boxes()), np.array([0., 1., 0.]), 32)
        np.testing.assert_array_equal(lookup(np.array([[100., 0., 0.]]), np.zeros((1, 3))), [1.])

    def test_empty_and_generator_comparisons(self):
        with self.assertRaises(ValueError):
            orbit.compare(None, None, iter(()))
        class OnePixel:
            depth = np.zeros((1, 1), "f4")
            def frame(self, camera):
                return np.zeros((1, 1, 3), "u1")
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as dest, redirect_stdout(io.StringIO()):
            for suffix in ("depth", "rgba"):
                (Path(dest) / f"0.{suffix}").write_bytes(bytes(4))
            self.assertTrue(orbit.compare(Path(dest), OnePixel(), iter([{}])))


if __name__ == "__main__":
    unittest.main()
