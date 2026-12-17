"""Step 08E. Independent camera, raster, color and 16-bit depth controls."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import cpu3d as c
from dataset import Dataset, export_dataset
from framing import Framer
import kit_render as kit
from preview import Preview

ROOT = Path(__file__).parent
CAM = dict(projection="orthographic", ortho_height=2, position=[0, 0, 2], target=[0, 0, 0],
           near=.25, far=4)
CAL = dict(origin=[0, 0, 0], right=[1, 0, 0], down=[0, -1, 0], toward_camera=[0, 0, 1],
           pixels_per_unit=50, centre_px=[75, 40])
TRI = dict(type="mesh", positions=[-.75, -.75, .4, .75, -.75, -.4, -.75, .75, 0],
           indices=[0, 1, 2], colors=[1, 0, 0, 0, 1, 0, 0, 0, 1])
DOC = dict(camera=CAM, environment=dict(ground=False, fog=None),
           objects=[dict(id="cut", shape=TRI, material=dict(color="#ffffff", doubleSided=True))])


def draw(scene=DOC, cam=CAM, backend="numpy", unlit=True):
    player = c.StaticView(scene, 96, 64, False, backend, unlit=unlit)
    image, ids, inv = player.frame_with_buffers(cam)
    return np.asarray(image), ids.faces, inv


def project(m, xyz, w, h):
    v, p = [np.array(m[k]).reshape(4, 4, order="F") for k in ("view", "projection")]
    x, y, z, t = p @ v @ np.r_[xyz, 1.]
    return np.array([(x/t+1)*w/2, (1-y/t)*h/2, z/t])


class Camera(unittest.TestCase):
    def test_constant_scale_and_distance(self):
        near = draw()
        far = draw(cam=dict(CAM, position=[0, 0, 3]))
        np.testing.assert_array_equal(near[0], far[0])
        np.testing.assert_array_equal(near[1], far[1])
        mask = near[1] >= 0
        self.assertTrue(mask.any())
        np.testing.assert_allclose(1/far[2][mask]-1/near[2][mask], 1, atol=5e-7)
        self.assertGreater(np.count_nonzero(draw(cam=dict(CAM, ortho_height=1))[2]), mask.sum())

    def test_affine_triangle(self):
        rgb, ids, inv = draw()
        # Projected corners at (24,56), (72,56), (24,8). Distances 1.6, 2.4, 2.
        y, x = np.nonzero(ids >= 0)
        b, d = (x+.5-24)/48, (56-y-.5)/48
        weights = np.column_stack((1-b-d, b, d))
        np.testing.assert_array_equal(rgb[y, x], np.rint(255*weights.clip(0, 1)**(1/2.2)))
        np.testing.assert_allclose(inv[y, x], 1/(weights @ [1.6, 2.4, 2.]), atol=1e-7)

    def test_crossing_surfaces(self):
        doc = deepcopy(DOC)
        other = deepcopy(doc["objects"][0])
        other["id"] = 7
        other["shape"]["positions"][2::3] = [0, 0, 0]
        doc["objects"].append(other)
        _, ids, inv = draw(doc)
        self.assertEqual((ids[52, 27], ids[52, 66]), (0, 1))
        self.assertEqual(inv[52, 66], .5)

    def test_clipping(self):
        for cam in (dict(CAM, near=1.85), dict(CAM, far=2.13), dict(CAM, ortho_height=.1)):
            _, ids, inv = draw(cam=cam)
            z = 1/inv[inv > 0]
            self.assertTrue(len(z) and np.all((z >= cam["near"]-1e-5) & (z <= cam["far"]+1e-5)))
            self.assertTrue(np.all(ids[inv > 0] == 0))
        self.assertFalse(draw(cam=dict(CAM, near=3))[2].any())

    def test_calibration_and_ndc(self):
        cam = c.calibrated_camera(CAL, 160, 80)
        m = kit.matrices(cam, 160, 80)
        for z in (-.3, .4):
            np.testing.assert_allclose(project(m, [.1, .25, z], 160, 80)[:2], [80, 27.5])
        for dist, expected in ((cam["near"], -1), (cam["far"], 1)):
            self.assertAlmostEqual(project(m, [0, 0, 1-dist], 160, 80)[2], expected)
        top = c.calibrated_camera(dict(CAL, down=[0, 0, 1], toward_camera=[0, 1, 0]), 160, 80)
        np.testing.assert_allclose(project(kit.matrices(top, 160, 80), [.1, 0, .2], 160, 80)[:2], [80, 50])

    def test_invalid_settings(self):
        for bad in (dict(ortho_height=0), dict(ortho_height=True), dict(ortho_height=None),
                    dict(projection="fish"), dict(projection="orthographic"),
                    dict(CAM, fov=40), dict(CAM, projection="perspective")):
            with self.assertRaises(ValueError):
                c.camera_view(bad, 80)
        for bad in (dict(pixels_per_unit=-1), dict(toward_camera=[0, 0, -1]),
                    dict(down=[0, 0, 1]), dict(right=[2, 0, 0]), dict(centre_px=[1])):
            with self.assertRaises(ValueError):
                c.calibrated_camera(dict(CAL, **bad), 80, 80)

    def test_all_depth_codes(self):
        q = np.arange(65536, dtype=np.uint16).reshape(256, 256)
        d = c.decode_reference_depth(q)
        self.assertTrue(np.isnan(d[0, 0]))
        self.assertEqual(d[128, 0], 0)
        inv = np.nan_to_num(1/(1-d)).astype("f4")
        np.testing.assert_array_equal(c.reference_depth(inv, c.calibrated_camera(CAL, 160, 80)), q)

    def test_depth_limits(self):
        for bad in ([[np.nan]], [[-.2]], [[.25]], [[1]], [1, 2]):
            with self.assertRaises(ValueError):
                c.reference_depth(bad, CAM)
        with self.assertRaises(ValueError):
            c.reference_depth([[.5]], dict(fov=30))
        for bad in ([[65536]], [[-1]], [[.5]]):
            with self.assertRaises(ValueError):
                c.decode_reference_depth(bad)
        cam = dict(distance=2, ortho_height=3)
        self.assertEqual(c.reference_depth([[0, .5, 1/1.5]], cam).tolist(), [[0, 32768, 60018]])

    def test_unlit_color(self):
        doc = deepcopy(DOC)
        obj = doc["objects"][0]
        obj["shape"].pop("colors")
        obj["material"].update(color="#3174fe", emissive=5, specular=1)
        doc["environment"].update(fog=dict(near=0, far=1), reflections="studio")
        with patch.object(c, "_shadow_for", side_effect=AssertionError("unlit shadow")):
            for camera in (CAM, dict(position=[0, 0, 2], target=[0, 0, 0], fov=55)):
                im, vis, inv = c.AnimatedView(doc, 96, 64, unlit=True).frame_with_buffers(0, camera)
                self.assertTrue(np.all(np.asarray(im)[inv > 0] == [49, 116, 254]))
                self.assertTrue((vis.faces >= 0).any())
            with self.assertRaises(ValueError):
                c.StaticView(doc, 96, 64, unlit=True, atmosphere="high").frame()

    def test_orthographic_framing(self):
        framer = Framer(DOC, 96, 64, backend="numpy")
        result = framer.frame(["cut"], camera=CAM, margin=4, search=False)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["camera"]["projection"], "orthographic")
        self.assertGreaterEqual(result["margin"], 4)
        self.assertTrue(framer.inspect(CAM, ["cut"])["ok"])
        self.assertFalse(framer.inspect(dict(CAM, ortho_height=.3), ["cut"])["ok"])

    def test_dataset(self):
        with TemporaryDirectory() as tmp:
            doc = deepcopy(DOC)
            doc["objects"][0]["scale"] = [.5, 1, 1]  # Keep all orbit depths in the PNG range.
            d = export_dataset(doc, Path(tmp)/"one", width=96, height=64, views=3,
                               seed=123, backend="numpy", renderer="unlit", depth_png=True)
            self.assertEqual(d.manifest["format"], "cpu3d-dataset-v2")
            self.assertEqual(d.verify(redraw=True)["frames"], 3)
            other = d.replay(Path(tmp)/"copy")
            self.assertEqual(d.manifest, other.manifest)
            frame = other[0]
            self.assertIsNone(frame.world_at(0, 0))
            p = frame.world_at(39, 49)
            np.testing.assert_allclose(p[:2], [(39.5-48)/32, (32-49.5)/32])
            np.testing.assert_allclose(project(frame.metadata, p, 96, 64)[:2], [39.5, 49.5])
            with Image.open(d.path/"frames/000000/depth.png") as im:
                np.testing.assert_array_equal(np.asarray(im), c.reference_depth(frame.inverse_depth, CAM))
            self.assertEqual(Dataset(other.path)[1].metadata["pixels_per_unit"], 32)

    def test_reject_wrong_depth(self):
        with TemporaryDirectory() as tmp:
            for kwargs in (dict(camera=dict(fov=55)), dict(camera=dict(CAM, target=[0,0,-1]))):
                dest = Path(tmp)/"bad"
                with self.assertRaises(ValueError):
                    export_dataset(DOC, dest, width=48, height=32, shadows=False, depth_png=True, **kwargs)
                self.assertFalse(dest.exists())

    def test_cli(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path/"scene.json").write_text(json.dumps(dict(DOC, camera=dict(position=[0, 0, 2]))))
            cmd = [sys.executable, str(ROOT/"cpu3d.py"), "scene.json", "--width", "96",
                   "--height", "64", "--ortho-height", "2", "--unlit", "--backend", "numpy",
                   "--depth-png", "depth.png", "-o", "rgb.png"]
            subprocess.run(cmd, cwd=tmp, capture_output=True, check=True)
            rgb, _, inv = draw()
            for name, expected in [("depth", c.reference_depth(inv, CAM)), ("rgb", rgb)]:
                with Image.open(path/(name+".png")) as im:
                    np.testing.assert_array_equal(np.asarray(im), expected)
            self.assertNotEqual(subprocess.run(cmd+["--supersample"], cwd=tmp, capture_output=True).returncode, 0)

    def test_round2_job(self):
        job = dict(model="mesh.json", out="out", W=160, H=80, depth_png=True, unlit=True,
                   shots=[dict(name="top", calibration=CAL)])
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/"job.json"
            path.write_text(json.dumps(job))
            self.assertEqual(kit.round2_job(path)[-1][0][1], c.calibrated_camera(CAL, 160, 80))
            for updates in (dict(unlit="false"), dict(shots=[dict(name="top", calibration=CAL, fov=32)])):
                path.write_text(json.dumps(dict(job, **updates)))
                with self.assertRaises(ValueError):
                    kit.round2_job(path)


@unittest.skipUnless(c.native.threads(), "Native library required")
class Native(unittest.TestCase):
    def test_preview_seeks(self):
        player = Preview(DOC, 96, 64)
        for cam in (CAM, dict(CAM, near=1.85), dict(CAM, ortho_height=.1),
                    dict(position=[0, 0, 2]), CAM):
            _, ids, inv = player.frame_with_buffers(cam)
            a = draw(cam=cam)
            b = draw(cam=cam, backend="native")
            for x, y in zip(a, b):
                np.testing.assert_array_equal(x, y)
            np.testing.assert_array_equal(ids.faces, a[1])
            np.testing.assert_array_equal(inv, a[2])

    def test_textures_ground_and_lighting(self):
        doc = json.loads((ROOT/"examples/painted.json").read_bytes())
        doc["environment"].update(ground=True, fog=dict(near=3, far=9))
        cam = dict(doc["camera"], ortho_height=4)
        cam.pop("fov")
        samples = []
        for backend in ("numpy", "native"):
            for unlit in (False, True):
                player = c.StaticView(doc, 160, 120, False, backend, unlit=unlit, texture_root=ROOT/"examples")
                im, vis, inv = player.frame_with_buffers(cam)
                self.assertTrue(np.any((vis.faces < 0) & (inv > 0)))
                samples.append((np.array(im), vis.faces, inv))
        for a, b in zip(samples[:2], samples[2:]):
            for x, y in zip(a, b):
                np.testing.assert_array_equal(x, y)
        self.assertFalse(np.array_equal(samples[0][0], samples[1][0]))
        preview = Preview(doc, 160, 120, texture_root=ROOT/"examples")
        _, ids, depth = preview.frame_with_buffers(cam)
        np.testing.assert_array_equal(depth, samples[0][2])
        np.testing.assert_array_equal(ids.faces, samples[0][1])


if __name__ == "__main__":
    unittest.main()
