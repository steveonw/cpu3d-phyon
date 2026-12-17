"""Step 08B. Kit file contracts, calibrated poses and offline comparison results."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

import kit_render as kit

ROOT = Path(__file__).resolve().parent
HERE = ROOT/"tests/kit"
sys.path.insert(0, str(HERE))
from check_kit import decode_reference, image

MODEL = dict(positions=[-.8, -.6, 0, .8, -.6, 0, 0, .6, 0],
             indices=[0, 2, 1], colors=[1, 0, 0, 0, 1, 0, 0, 0, 1])
SHOT = dict(name="R2-01", pos=[0, 0, 3], target=[0, 0, 0], fov=40)
JOB = dict(model="model.json", out="images", W=80, H=48, shots=[SHOT])


class Files(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name)
        self.model = self.tmp/"model.json"
        self.job = self.tmp/"job.json"
        self.model.write_text(json.dumps(MODEL))
        self.job.write_text(json.dumps(JOB))

    def test_winding_and_colors(self):
        v, f, attrs = kit.load_model(self.model)
        self.assertEqual(v.dtype, np.float32)
        np.testing.assert_array_equal(f, [[0, 2, 1]])
        np.testing.assert_array_equal(attrs["colors"], np.eye(3))

    def test_bad_indices(self):
        for indices in ([], [0, 2], [0, -1, 2], [3, 2, 0], [1., 2., 0.], [[0, 1, 2]]):
            self.model.write_text(json.dumps(dict(MODEL, indices=indices)))
            with self.assertRaises(ValueError):
                kit.load_model(self.model)

    def test_bad_channels(self):
        for change in (dict(positions=[1]*8), dict(colors=None), dict(colors=[.5]*6),
                       dict(positions=[1e60]*9), dict(colors=[-1]*9), dict(colors=[1.1]*9),
                       dict(positions=[float("nan")]*9), dict(colors=[float("inf")]*9)):
            self.model.write_text(json.dumps(dict(MODEL, **change)))
            with self.assertRaises(ValueError):
                kit.load_model(self.model)

    def test_round2_job(self):
        model, out, w, h, shots = kit.round2_job(self.job)
        self.assertEqual((model, out, w, h), (Path("model.json"), Path("images"), 80, 48))
        self.assertEqual(shots, [("R2-01", dict(target=[0]*3, position=[0, 0, 3],
                                                fov=40, near=1, far=200))])

    def test_bad_dimensions_and_paths(self):
        for item in (dict(W=True), dict(W=8193), dict(H=0), dict(W=2.5), dict(out=""),
                     dict(model=None), dict(shots=[]), dict(shots=[{}])):
            self.job.write_text(json.dumps(dict(JOB, **item)))
            with self.assertRaises(ValueError):
                kit.round2_job(self.job)

    def test_shot_names(self):
        for name in ("", None, "a/b", "..", "../x", "/tmp/x", r"a\b"):
            self.job.write_text(json.dumps(dict(JOB, shots=[dict(SHOT, name=name)])))
            with self.assertRaises(ValueError):
                kit.round2_job(self.job)

    def test_preserve_near_vertical(self):
        top = dict(SHOT, name="R2-18", pos=[0, 30.5, 1.84e-15], target=[0, .5, 0])
        self.job.write_text(json.dumps(dict(JOB, shots=[top])))
        _, cam = kit.round2_job(self.job)[-1][0]
        self.assertEqual(cam["position"], top["pos"])
        self.assertGreater(kit.matrices(cam, 640, 640)["view"][0], .99)
        top["pos"][2] = 0
        self.job.write_text(json.dumps(dict(JOB, shots=[top])))
        with self.assertRaises(ValueError):
            kit.round2_job(self.job)

    def test_round1_path(self):
        shots = dict(kit.round1_shots())
        self.assertEqual(len(shots), 82)
        self.assertEqual(list(shots)[:8], [f"view_{k*45}" for k in range(8)])
        self.assertEqual(list(shots)[8:10], ["new_high", "new_back"])
        self.assertEqual(list(shots)[-1], "turn_071")
        np.testing.assert_allclose(shots["view_90"]["position"], [-9, .5, 0], atol=1e-14)
        self.assertTrue(all((s["near"], s["far"], s["fov"]) == (1, 30, 7.4) for s in shots.values()))

    def test_matrices(self):
        cam = dict(position=SHOT["pos"], target=SHOT["target"], near=1, far=3, fov=90)
        m = kit.matrices(cam, 80, 40)
        np.testing.assert_allclose(np.reshape(m["view"], (4, 4)).T[:3, 3], [0, 0, -3])
        np.testing.assert_allclose(np.reshape(m["projection"], (4, 4)).T,
                                   [[.5, 0, 0, 0], [0, 1, 0, 0], [0, 0, -2, -3], [0, 0, -1, 0]])

    def test_mug_positions(self):
        cams = list(kit.mug_cameras())
        self.assertEqual([c["el"] for c in cams], [25]*8+[60]*4)
        self.assertEqual([c["az"] for c in cams[8:]], [22.5, 112.5, 202.5, 292.5])
        for c in cams:
            self.assertAlmostEqual(np.linalg.norm(np.subtract(c["position"], c["target"])), 3.2)

    def test_mug_geometry(self):
        mug = kit.mug_scene()
        self.assertEqual([o.object_id for o in mug.instances], ["body", "handle"])
        self.assertEqual(mug.vertices.shape, (32820, 3))
        np.testing.assert_array_equal(mug.faces, np.arange(32820).reshape(-1, 3))
        body = mug.vertex_colors[mug.instances[0].geometry_id].reshape(-1, 3, 3)
        np.testing.assert_array_equal(body[:, 0], body[:, 2])
        self.assertEqual(len(np.unique(body[:, 0], axis=0)), 3)

    def test_depth_units(self):
        d = decode_reference(np.array([0, 5518, 32768, 60018], dtype="u2"))
        self.assertTrue(np.isnan(d[0]))
        np.testing.assert_array_equal(d[1:], [-.5, 0, .5])
        with self.assertRaises(ValueError):
            decode_reference(np.array([0, 1], dtype="f4"))

    def test_saved_cases(self):
        report = json.loads((HERE/"results/views.json").read_bytes())
        self.assertEqual(report["reference_png"]["roundtrip_errors"], 0)
        expected = {"round1": (82, 99124), "small": (98, 111084),
                    "full": (98, 668896), "mug": (12, 10940)}
        self.assertEqual({k: (len(v["views"]), v["triangles"]) for k, v in report["cases"].items()},
                         expected)

    def test_saved_buffers(self):
        report = json.loads((HERE/"results/views.json").read_bytes())
        for item in report["cases"].values():
            w, h = item["size"]
            self.assertEqual(item["pixels"], w*h*len(item["views"]))
            for row in item["views"].values():
                self.assertTrue(0 < row["covered"] < w*h)
                self.assertEqual(row["color_pixels"]+row["mask_pixels"]+row["depth_pixels"], 0)
                self.assertLessEqual(max(row["matrix_max_error"].values()), 1e-13)
                self.assertRegex(row["rgba_depth_sha256"], r"^[0-9a-f]{64}$")


@unittest.skipUnless(kit.cpu3d.native.threads(), "native kit preview")
class Native(unittest.TestCase):
    def test_round2_relative_cli(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"model.json").write_text(json.dumps(MODEL))
            (root/"jobs").mkdir()
            (root/"jobs/input.json").write_text(json.dumps(JOB))
            subprocess.run([sys.executable, ROOT/"kit_render.py", "round2", "jobs/input.json",
                            "--buffers"], cwd=root, check=True)
            out = root/"images"
            rgba = image(out/"R2-01.png")
            self.assertEqual(rgba.shape, (48, 80, 4))
            np.testing.assert_array_equal(rgba[0, 0], [230, 230, 230, 255])
            z = np.fromfile(out/"R2-01.depth", "<f4").reshape(48, 80)
            self.assertAlmostEqual(float(z[24, 40]), 1/3)
            np.testing.assert_array_equal(image(out/"R2-01.mask.png"), (z > 0)*255)
            self.assertIn("R2-01", json.loads((out/"matrices.json").read_bytes()))

    def test_buffers_preserve_rgb(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root/"model.json").write_text(json.dumps(MODEL))
            player = kit.KitPreview(kit.kai_scene(root/"model.json", first=True), 96, 120, .75, .55)
            for buffers in (False, True):
                kit.render_shots(player, list(kit.round1_shots())[:2], root/str(buffers), buffers=buffers)
            self.assertEqual(sorted(p.name for p in (root/"False").iterdir()), ["view_0.png", "view_45.png"])
            for name in ("view_0.png", "view_45.png"):
                a, b = [image(root/str(v)/name) for v in (False, True)]
                np.testing.assert_array_equal(a, b)
                np.testing.assert_array_equal(a[0, 0], [229, 229, 229, 255])

    def test_mug_exports(self):
        recorded = json.loads((HERE/"results/views.json").read_bytes())["cases"]["mug"]["views"]
        with TemporaryDirectory() as folder:
            root = Path(folder)
            kit.render_mug(root)
            self.assertEqual(len(json.loads((root/"cameras.json").read_text())), 12)
            self.assertEqual(len(list((root/"views").iterdir())), 24)
            self.assertEqual(len((root/"mug.obj").read_text().splitlines()), 32820+10940)
            for name, result in recorded.items():
                rgba = image(root/"views"/(name+".png"))
                z = (root/"views"/(name+".depth")).read_bytes()
                self.assertEqual(sha256(rgba.tobytes()+z).hexdigest(), result["rgba_depth_sha256"])


if __name__ == "__main__":
    unittest.main()
