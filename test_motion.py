"""Absolute local swing, retained snapshots and the pinned JavaScript Castle loop."""
from hashlib import sha256
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d
from preview import Preview

ROOT = Path(__file__).resolve().parent
DOC = json.loads((ROOT/"castle.json").read_text())
RESULT = json.loads((ROOT/"tests/castle/motion.json").read_text())
STEPS = RESULT["checkpoints"]
SIZE = tuple(RESULT["size"])
FLAGS = ("obj_61", "obj_66", "obj_71", "obj_76")


def swing(**params):
    return dict(id="test", shape=dict(type="plane", width=4, depth=1),
                animation=dict(swing=params))


class Swing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = cpu3d.prepare(DOC)

    def test_local_axis_before_scale_and_base_rotation(self):
        obj = swing(axis=[4, 0, 0], amplitude=90, period=4)
        obj.update(scale=[2, 3, 4], rotation=[0, 0, 90], position=[5, 6, 7])
        base = cpu3d.prepare(dict(objects=[obj]))
        for t, x in ((1, 3.5), (-1, 6.5), (5, 3.5)):
            sample = cpu3d.prepare(base, time=t)
            np.testing.assert_allclose(sample.vertices[0], [x, 2, 7], rtol=0, atol=1e-12)

    def test_reference_poses_and_backward_seek(self):
        state = self.base
        for step in STEPS:
            state = cpu3d.prepare(state, time=step["time"])
            self.assertEqual(state.time, step["time"])
            self.assertEqual(tuple(state.instances[i].object_id for i in state.swing_slots), FLAGS)
            for i in state.swing_slots:
                obj = state.instances[i]
                degrees = step["degrees_y"][obj.object_id]
                local = state.geometries[obj.geometry_id][0]
                world = local @ cpu3d.rotation([0, degrees, 0]).T + obj.position
                np.testing.assert_allclose(state.vertices[slice(*obj.vertex_range)], world,
                                           atol=1e-10, rtol=0)
            fresh = cpu3d.prepare(DOC, time=state.time)
            np.testing.assert_array_equal(state.vertices, fresh.vertices)
            self.assertEqual(state.document, DOC)

    def test_unchanged_ranges_and_history(self):
        base = self.base
        old = base.vertices.copy()
        with patch.object(cpu3d, "_geometry", side_effect=AssertionError("rebuilt geometry")):
            after = cpu3d.prepare(base, time=.375)
        self.assertIs(after.faces, base.faces)
        self.assertIs(after.local_face, base.local_face)
        self.assertIs(after.face_instance, base.face_instance)
        self.assertIs(cpu3d.prepare(after, time=.375), after)
        self.assertFalse(after.vertices.flags.writeable)
        for prev, obj in zip(base.instances, after.instances, strict=True):
            self.assertEqual(prev.face_range, obj.face_range)
            self.assertEqual(obj.previous_bounds, prev.bounds)
            self.assertIs(base.geometries[prev.geometry_id], after.geometries[obj.geometry_id])
            moving = obj.object_id in FLAGS
            self.assertEqual(obj.changes, {"transform"} if moving else set())
            self.assertEqual(obj.revision, prev.revision + moving)
            region = slice(*obj.vertex_range)
            if not moving:
                np.testing.assert_array_equal(after.vertices[region], old[region])
            self.assertEqual(obj.bounds, (tuple(after.vertices[region].min(0)),
                                          tuple(after.vertices[region].max(0))))
        np.testing.assert_array_equal(base.vertices, old)

    def test_edit_preserves_time_and_retired_ids(self):
        state = cpu3d.prepare(self.base, time=.375)
        edited = state.edit_copy()
        edited["objects"] = [o for o in edited["objects"] if o["id"] != FLAGS[0]]
        child = cpu3d.prepare(edited, previous=state)
        self.assertEqual(child.time, .375)
        self.assertIn(FLAGS[0], child.removed)
        seek = cpu3d.prepare(child, time=0)
        self.assertFalse(seek.removed)
        self.assertIn(FLAGS[0], seek.retired)
        self.assertEqual(len(seek.swing_slots), 3)
        with self.assertRaisesRegex(ValueError, "retired"):
            cpu3d.prepare(DOC, previous=seek)

    def test_hidden_flag_and_changed_period(self):
        obj = swing(period=4, amplitude=90)
        obj["visible"] = False
        base = cpu3d.prepare(dict(objects=[obj]))
        hidden = cpu3d.prepare(base, time=1)
        self.assertIs(hidden.vertices, base.vertices)
        self.assertIsNone(hidden.instances[0].bounds)
        edit = hidden.edit_copy()
        edit["objects"][0]["visible"] = True
        visible = cpu3d.prepare(edit, previous=hidden)
        np.testing.assert_allclose(visible.vertices[0], [-.5, 0, 2], atol=1e-12)
        edit["objects"][0]["animation"]["swing"]["period"] = 2
        next_pose = cpu3d.prepare(edit, previous=visible)
        np.testing.assert_allclose(next_pose.vertices[0], [-2, 0, -.5], atol=1e-12)

    def test_reject_invalid_times(self):
        for time in (True, "0", float("inf"), float("nan"), -float("inf"), 10**400, 1e308):
            with self.subTest(time=time), self.assertRaisesRegex(ValueError, "time"):
                cpu3d.prepare(self.base, time=time)
            with self.assertRaisesRegex(ValueError, "time"):
                cpu3d.build(DOC, time=time)

    def test_stationary_and_empty_scenes(self):
        for objects in ([], [swing(amplitude=0)], [dict(shape=dict(type="plane"))]):
            base = cpu3d.prepare(dict(objects=objects))
            state = cpu3d.prepare(base, time=-.375)
            self.assertIs(state.vertices, base.vertices)
            self.assertFalse(state.instances and state.instances[0].changes)
            self.assertEqual(cpu3d.build(state).records.time, -.375)

    def test_numpy_checkpoint_depth_and_source_faces(self):
        for step in STEPS:
            mesh = cpu3d.build(self.base, time=step["time"])
            camera = cpu3d.camera_pass(mesh, DOC["camera"], *SIZE, "numpy")
            for name, data in zip(("depth", "faces"), camera[3:5]):
                a = data.astype("<f4" if name == "depth" else "<i4")
                self.assertEqual(sha256(a.tobytes()).hexdigest(), step["sha256"][name])

    def test_shaded_snapshot_with_fresh_shadows(self):
        earlier = cpu3d.prepare(self.base, time=3)
        view = cpu3d.StaticView(earlier, 192, 108, backend="numpy", time=.375)
        self.assertEqual(view.records.time, .375)
        expected = cpu3d.render(cpu3d.build(DOC, time=.375), DOC["camera"], DOC["environment"],
                                192, 108, backend="numpy")
        np.testing.assert_array_equal(np.asarray(view.frame()), np.asarray(expected))


@unittest.skipUnless(cpu3d.native.threads(), "Requires native motion preview")
class MotionPreview(unittest.TestCase):
    def test_full_sweep(self):
        p = Preview(DOC, *SIZE)
        copy = p.records.edit_copy()
        copy["environment"]["fog"] = None
        clear = Preview(copy, *SIZE)
        hashes = {k: sha256() for k in RESULT["sweep_sha256"]}
        for t in [i*1.5/120 for i in range(120)] + [1.5, 3, .375]:
            rgb, vis = p.frame_with_ids(time=t)
            hashes["rgb"].update(rgb)
            hashes["clear"].update(clear.frame(time=t))
            hashes["depth"].update(p.depth.astype("<f4", copy=False))
            hashes["faces"].update(vis.faces.astype("<i4", copy=False))
        self.assertEqual({k: h.hexdigest() for k, h in hashes.items()}, RESULT["sweep_sha256"])

    def test_removal_masks(self):
        p = Preview(DOC, *SIZE)
        for step in STEPS:
            rgb, vis = p.frame_with_ids(time=step["time"])
            before = vis.object_ids()
            report = vis.report()
            for key, count in step["pixels"].items():
                self.assertEqual(report[key]["pixels"], count)
            for key in FLAGS:
                edit = vis.records.edit_copy()
                next(o for o in edit["objects"] if o["id"] == key)["visible"] = False
                hidden = cpu3d.prepare(edit, previous=vis.records)
                new, ids = Preview(hidden, *SIZE).frame_with_ids()
                np.testing.assert_array_equal(before == key, before != ids.object_ids())
                np.testing.assert_array_equal(before == key, np.any(rgb != new, axis=2))

    def test_seek_is_atomic_and_retains_old_visibility(self):
        p = Preview(DOC, 384, 216, time=.375)
        rgb, vis = p.frame_with_ids()
        saved = rgb.copy(), vis.faces.copy(), vis.records.vertices.copy()
        p.seek(3.)
        p.frame()
        with self.assertRaises(ValueError):
            p.seek(np.nan)
        self.assertEqual(p.records.time, 3.)
        p.seek(.375)
        np.testing.assert_array_equal(p.frame(), saved[0])
        np.testing.assert_array_equal(vis.faces, saved[1])
        np.testing.assert_array_equal(vis.records.vertices, saved[2])
        self.assertEqual(vis.records.time, .375)

    def test_flat_and_smooth_blocks_match_fresh_clipped_draws(self):
        for flat in (True, False):
            obj = swing(axis=[1, 2, 3], amplitude=75, period=1.1)
            obj.update(scale=[.7, 2, 3], material=dict(flat=flat, doubleSided=True))
            camera = dict(yaw=15, pitch=30, distance=.8, target=[0, 0, 0])
            doc = dict(camera=camera, objects=[dict(shape=dict(type="box"), position=[1, 0, -2]),
                                                obj, dict(shape=dict(type="box"), position=[-1, 0, -2])])
            p = Preview(doc, 128, 96)
            for t in (.275, -.05, .16, 0):
                actual, vis = p.frame_with_ids(time=t)
                fresh = Preview(doc, 128, 96, time=t)
                expected, ids = fresh.frame_with_ids()
                self.assertGreater(vis.report()["test"]["pixels"], 0)
                np.testing.assert_array_equal(actual, expected)
                np.testing.assert_array_equal(p.depth, fresh.depth)
                np.testing.assert_array_equal(vis.faces, ids.faces)

    def test_fresh_shadow_maps_and_shaded_frames(self):
        state = cpu3d.prepare(DOC)
        for step in STEPS:
            state = cpu3d.prepare(state, time=step["time"])
            old = cpu3d.StaticView(state, *SIZE, backend="native")
            fresh = cpu3d.StaticView(DOC, *SIZE, backend="native", time=step["time"])
            np.testing.assert_array_equal(old._shadow[3], fresh._shadow[3])
            image, vis = old.frame_with_ids()
            self.assertEqual(sha256(image.tobytes()).hexdigest(), step["shaded_sha256"])
            self.assertEqual(sha256(vis.faces.astype("<i4").tobytes()).hexdigest(),
                             step["sha256"]["faces"])


if __name__ == "__main__":
    unittest.main()
