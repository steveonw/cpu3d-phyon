"""Step 07C.1. Offline comparison against the pinned gallery, including failure controls."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "tests/gallery"))
import audit


def scene(**fields):
    return dict(objects=[dict(id="dial", shape=dict(type="box"), **fields)])


class SceneGuards(unittest.TestCase):
    def test_unavailable_motion(self):
        for name in ("winds", "unknown"):
            for visible in (True, False):
                with self.subTest(name=name, visible=visible), self.assertRaisesRegex(
                        ValueError, rf"dial\.animation\.{name}: unsupported"):
                    cpu3d.prepare(scene(animation={name: {}}, visible=visible))

    def test_mixed_motion_and_keys(self):
        for spec in (dict(orbit={}, spin={"step": -1}, wind={}), dict(pulse={}, flow={"distance": 0}),
                     dict(keys=[dict(t=0, rotation=[0, 30, 0])], wind={"wavelength": 0})):
            with self.assertRaisesRegex(ValueError, r"dial\.animation\.(spin|flow|wind)"):
                cpu3d.build(scene(animation=spec), time=2)

    def test_motion_typos(self):
        for spec in (dict(spni={}), dict(spin=dict(steps=2)), dict(bob=dict(amplitdue=1)), dict(pulse=dict(blnk=True)),
                     dict(swing=dict(pivto=[0, 0, 0])), dict(orbit=dict(step=2)),
                     dict(keys=[dict(t=1, position=[0, 1, 2], spin=90)])):
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, r"dial\.animation\."):
                cpu3d.prepare(scene(animation=spec))

    def test_camera_and_scene_typos(self):
        for spec in (dict(flow={}), dict(camear={}), dict(camera=dict(steps=[])),
                     dict(camera=dict(keys=[dict(t=0, yaw=1, fov=45)]))):
            with self.subTest(spec=spec), self.assertRaisesRegex(ValueError, r"animation\."):
                cpu3d.prepare(dict(scene(), animation=spec))

    def test_pattern_without_fallback(self):
        for value in ({}, False, dict(type="unknown", colors=["#000", "#fff"])):
            with self.assertRaisesRegex(ValueError, r"dial\.material\.pattern"):
                cpu3d.build(scene(material=dict(pattern=value), visible=False))
        cpu3d.build(scene(material=dict(pattern=None)))

    def test_valid_inputs_preserve_metadata(self):
        obj = dict(orbit=dict(speed=90), swing={}, bob={}, pulse={},
                   keys=[dict(t=0, scale=1)], ease="linear")
        doc = scene(animation=obj, name="Dial A", effect=True, note="inspected")
        doc["animation"] = dict(duration=60, camera=dict(keys=[dict(t=0, yaw=30)]))
        r = cpu3d.prepare(doc)
        self.assertEqual(r.document["objects"][0]["note"], "inspected")
        self.assertEqual(cpu3d.camera_at(r, 0)["yaw"], 30)

    def test_guard_precedes_mesh_allocation(self):
        with patch.object(cpu3d, "_geometry", side_effect=AssertionError("allocated")):
            with self.assertRaisesRegex(ValueError, r"dial\.animation\.spin"):
                cpu3d.prepare(scene(animation=dict(spin=dict(step=0))))

    def test_failed_edit_preserves_snapshot(self):
        r = cpu3d.prepare(scene(animation=dict(orbit=dict(speed=30))))
        before = r.vertices.copy()
        doc = r.document
        doc["objects"][0]["animation"]["flow"] = {"fade": .6}
        with self.assertRaisesRegex(ValueError, r"dial\.animation\.flow"):
            cpu3d.prepare(doc, previous=r, time=1)
        np.testing.assert_array_equal(before, r.vertices)
        self.assertNotIn("flow", r.document["objects"][0]["animation"])
        self.assertFalse(np.array_equal(before, cpu3d.prepare(r, time=1).vertices))

    def test_command_line_error_preserves_output(self):
        with TemporaryDirectory() as folder:
            src, dst = Path(folder)/"input.json", Path(folder)/"frame.png"
            src.write_text(json.dumps(scene(animation=dict(flow=dict(axis=[0, 0, 0])))))
            dst.write_bytes(b"previous")
            p = subprocess.run([sys.executable, ROOT/"cpu3d.py", src, "--backend", "numpy",
                                "--time", "2", "-o", dst], capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)
            self.assertIn("dial.animation.flow", p.stderr)
            self.assertEqual(dst.read_bytes(), b"previous")


class Gallery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = audit.load()

    def test_all_scenes_without_node(self):
        with patch.object(subprocess, "Popen", side_effect=AssertionError("external dependency")):
            report = audit.audit(self.data)
        self.assertEqual(report, json.loads((audit.RESULTS/"audit.json").read_text()))
        baseline = json.loads((ROOT/"tests/castle/gallery.json").read_text())
        totals = report["counts"]
        self.assertEqual(totals["objects"], 2126)
        self.assertEqual(totals["animated"], 846)
        self.assertEqual(totals["prepared"], 2126)
        self.assertEqual(totals["motion_checked"], 846)
        self.assertEqual(totals["wind_checked"], 49)
        self.assertEqual(totals["scenes_loaded"], 16)
        self.assertEqual(totals["camera_paths"], 10)
        self.assertEqual(totals["scenes_loaded"], baseline["complete"])
        self.assertEqual(report["scenes"].keys(), baseline["scenes"].keys())
        for name, counts in baseline["scenes"].items():
            row = report["scenes"][name]["counts"]
            self.assertEqual(row["objects"], counts["total"], name)
            self.assertEqual(row["geometry"], counts["recipes"], name)
            self.assertEqual(bool(row.get("scenes_loaded")), counts["built_faces"] is not None, name)

    def test_reject_missing_scene_or_wrong_pin(self):
        for data in (dict(self.data, upstream="wrong"), dict(self.data, scenes={}),
                     dict(self.data, times=audit.TIMES[:-1])):
            with self.assertRaises(AssertionError):
                audit.audit(data)

    def test_missing_or_duplicate_rows(self):
        s = deepcopy(self.data["scenes"]["phone"])
        s["rows"][1] = s["rows"][0]
        with self.assertRaisesRegex(AssertionError, "misaligned"):
            audit.check_scene("phone", s)
        s["rows"].clear()
        with self.assertRaises(ValueError):
            audit.check_scene("phone", s)

    def test_changed_geometry_and_source_order(self):
        s = self.data["scenes"]["desk"]
        raw = audit.as_mesh(s["meshes"][0])
        v, f = raw[:2]
        for i, label in enumerate(("vertex", "triangle", "normal")):
            ref = [a.copy() for a in raw]
            ref[i][0, 1] += 1
            with self.subTest(label=label), self.assertRaisesRegex(
                    AssertionError, rf"desk/obj_1 {label}\(0, 1\)"):
                audit.check_mesh("desk/obj_1", (v.astype(float), f.astype(int)), ref)

    def test_terrain_color_corruption(self):
        data = self.data["scenes"]["lighthouse"]
        v, f, normals, colors = audit.as_mesh(data["meshes"][data["rows"][0]["mesh"]])
        wrong = colors.copy()
        wrong[7, 2] += .01
        for values in (None, wrong):
            with self.assertRaisesRegex(AssertionError, "color"):
                audit.check_mesh("Island", (v, f), (v, f, normals, colors), normals, values)

    def test_seagrass_wind_reference(self):
        s = self.data["scenes"]["seagrass"]
        self.assertEqual(sum("wind" in r for r in s["rows"]), 49)
        wind = deepcopy(s["rows"][1]["wind"])
        wind["points"][-2][2][0] += .01
        with self.assertRaisesRegex(AssertionError, "t=1.4 wind"):
            audit.check_wind("seagrass", s["input"]["objects"][1], wind)

    def test_bad_shapes_and_nonfinite_values(self):
        for x, y in (([1], [[1]]), ([np.inf], [np.inf]), ([np.nan], [1]), ([1], [np.nan])):
            with self.assertRaises(AssertionError):
                audit.compare("control", x, y)
        self.assertTrue(audit.compare("signed zero", [0.], [-0.]))
        with self.assertRaises(AssertionError):
            audit.compare("absolute only", [1e6], [1e6+.01], 1e-12)

    def test_corrupt_motion_reports_object_and_time(self):
        s = self.data["scenes"]["phone"]
        i = next(i for i, row in enumerate(s["rows"]) if row["samples"])
        o = audit.probe(s["input"]["objects"][i])
        for channel in ("transform", "emissive"):
            samples = deepcopy(s["rows"][i]["samples"])
            if channel == "transform":
                samples[-2][0][12] += .01
            else:
                samples[-2][1] += .01
            with self.assertRaisesRegex(AssertionError, f"phone/{o['id']} t=1.4 {channel}"):
                audit.check_motion("phone", [o], [samples])

    def test_camera_mutation(self):
        s = deepcopy(self.data["scenes"]["city"])
        s["cameras"][0]["target"][1] += 1
        with self.assertRaisesRegex(AssertionError, r"city t=0 camera\.target"):
            audit.check_scene("city", s)

    def test_failed_for_wrong_reason(self):
        obj = dict(id="a", shape=dict(type="box"), animation=dict(wind={"strength": -1}))
        with self.assertRaisesRegex(AssertionError, "expected rejection"):
            audit.reject("fair/a", obj, "animation.spin")
        with patch.object(cpu3d, "prepare", return_value=None):
            with self.assertRaisesRegex(AssertionError, "silently accepted"):
                audit.reject("fair/a", obj, "animation.wind")

    def test_reject_unverified_checkout_before_node(self):
        with TemporaryDirectory() as folder, patch.object(subprocess, "check_output") as node:
            with self.assertRaisesRegex(ValueError, "unmodified"):
                audit.generate(Path(folder))
            node.assert_not_called()


if __name__ == "__main__":
    unittest.main()
