"""Offline Step 08D. Check geometry, calibration and files independently of encoder hashes."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image

import cpu3d as c
from dataset import Dataset, export_dataset
from preview import Preview

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT/"tests/dataset"
BLOCK = json.loads((FIXTURES/"occlusion.json").read_bytes())
CUT = json.loads((FIXTURES/"clipped.json").read_bytes())
PILOT = json.loads((ROOT/"examples/painted.json").read_bytes())


def hashes(folder):
    return {p.relative_to(folder): sha256(p.read_bytes()).digest()
            for p in folder.rglob("*") if p.is_file()}


def project(frame, x, y):
    m = frame.metadata
    w, h = frame.ids.shape[::-1]
    view, projection = (np.reshape(m[k], (4, 4), order="F") for k in ("view", "projection"))
    eye_space = view @ np.r_[frame.world_at(x, y), 1]
    clip = projection @ eye_space
    return np.array([(clip[0]/clip[3]+1)*w/2, (1-clip[1]/clip[3])*h/2, -eye_space[2]])


class Workspace(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def save(self, doc=BLOCK, path="out", **opts):
        params = dict(width=96, height=64, backend="numpy", shadows=False)
        return export_dataset(doc, self.root/path, **{**params, **opts})


class DatasetChecks(Workspace):
    def test_one_camera_pass_per_frame(self):
        with patch.object(c, "camera_pass", wraps=c.camera_pass) as draw:
            d = self.save(times=[1, 0], views=2, instance_masks=True)
            self.assertEqual(draw.call_count, 4)
            self.assertEqual(d.verify()["frames"], 4)
            self.assertEqual(draw.call_count, 4)
            d.verify(redraw=True)
            self.assertEqual(draw.call_count, 8)

    def test_typed_ids_ground_and_occlusion(self):
        d = self.save(times=[0, 1, 0], instance_masks=True)
        self.assertEqual([o["id"] for o in d.objects], [7, "hidden", "7"])
        a, b, back = d
        self.assertFalse(a.mask_for(7).any())
        self.assertTrue(b.mask_for(7).any())
        self.assertEqual(a.object_at(48, 32), "7")
        self.assertEqual(b.object_at(48, 32), 7)
        self.assertFalse(b.mask_for("hidden").any())
        self.assertFalse(d.objects[1]["enabled"])
        with self.assertRaises(KeyError):
            a.mask_for("unknown")
        self.assertTrue((a.coverage & ~a.mask).any())
        self.assertTrue((~a.coverage).any())
        self.assertFalse(a.coverage[0, 0])
        self.assertTrue(a.coverage[-1, 0])
        self.assertIsNone(a.object_at(0, 63))
        self.assertIsNone(a.world_at(0, 0))
        with self.assertRaises(IndexError):
            a.world_at(-1, 0)
        np.testing.assert_array_equal(a.rgb, back.rgb)
        for i, frame in enumerate((a, b, back)):
            paths = list((d.path/f"frames/{i:06d}/masks").glob("*.png"))
            self.assertEqual(len(paths), len(frame.metadata["visible"]))
            for file in paths:
                with Image.open(file) as im:
                    np.testing.assert_array_equal(np.asarray(im) > 0, frame.ids == int(file.stem))

    def test_depth_and_projection(self):
        frame = self.save()[0]
        self.assertAlmostEqual(float(frame.depth[32, 48]), 5-1-.15/2, places=5)
        self.assertEqual(frame.inverse_depth.dtype, np.dtype("<f4"))
        self.assertEqual(frame.faces.dtype, np.dtype("<i4"))
        self.assertEqual(frame.ids.dtype, np.dtype("<u4"))
        self.assertTrue(np.all(frame.depth[~frame.coverage] == 0))
        for x, y in ((48, 32), (45, 37), (0, 63)):
            np.testing.assert_allclose(project(frame, x, y), [x+.5, y+.5, frame.depth[y, x]], atol=1e-10)
        np.testing.assert_allclose(frame.world_at(48, 32)[2], 1.075, atol=1e-6)

    def test_position_camera_and_clipped_source(self):
        shot = self.save(CUT, views=3, seed=15)
        a = shot[0]
        self.assertEqual(a.metadata["near"], .55)
        self.assertEqual(a.metadata["far"], 5)
        self.assertEqual(a.metadata["eye"], [0, 0, 1])
        self.assertNotEqual(shot[1].metadata["eye"], a.metadata["eye"])
        self.assertTrue(a.mask.any())
        np.testing.assert_array_equal(a.faces[a.mask], 0)
        np.testing.assert_array_equal(a.ids[a.mask], 1)
        np.testing.assert_array_equal(a.coverage, a.mask)
        result = c.camera_pass(c.build(CUT), CUT["camera"], 96, 64, "numpy")
        np.testing.assert_array_equal(result.sources, [0, 0])
        np.testing.assert_array_equal(a.faces, result[4].reshape(64, 96))

    def test_seeded_replay(self):
        original = deepcopy(BLOCK)
        a = self.save(original, views=3, seed=-47, times=[0, 1, 0])
        b = a.replay(self.root/"copy")
        self.assertEqual(hashes(a.path), hashes(b.path))
        self.assertEqual(original, BLOCK)
        d = self.save(path="other", views=3, seed=47)
        self.assertEqual(a[0].metadata, d[0].metadata)
        self.assertNotEqual(a[1].metadata["camera"], d[1].metadata["camera"])
        self.assertEqual(a[1].metadata["orbit_degrees"], a[4].metadata["orbit_degrees"])

    def test_keyed_camera_and_override(self):
        doc = dict(BLOCK, animation=dict(camera=dict(keys=[dict(t=0, yaw=0), dict(t=2, yaw=60)])))
        d = self.save(doc, times=[2, 0, 1])
        self.assertEqual([f.metadata["camera"]["yaw"] for f in d], [60, 0, 30])
        camera = dict(pos=[2, 3, 4], target=[0, 1, 0], up=[0, 1, .1], fov=37)
        other = self.save(doc, "override", times=[1, 2], camera=camera)
        for f in other:
            self.assertEqual(f.metadata["eye"], [2, 3, 4])
            self.assertEqual(f.metadata["fov"], 37)
            y, x = np.argwhere(f.mask)[0]
            np.testing.assert_allclose(project(f, x, y)[:2], [x+.5, y+.5], atol=1e-10)

    def test_empty_and_hidden(self):
        d = self.save(dict(objects=[], environment=dict(ground=False)))
        self.assertEqual(d.verify(redraw=True)["object_pixels"], 0)
        self.assertFalse(d[0].coverage.any())
        with self.assertRaises(IndexError):
            d[1]
        hidden = dict(shape=dict(type="box"), visible=False,
                      material=dict(texture="missing.png"))
        self.assertFalse(self.save(dict(objects=[hidden]), "hidden")[0].mask.any())

    def test_textures_survive_move(self):
        source = self.root/"original"
        shutil.copytree(ROOT/"examples/textures", source/"textures")
        d = self.save(PILOT, texture_root=source)
        self.assertEqual(len(d.manifest["source"]), 4)
        ref = c.StaticView(PILOT, 96, 64, False, "numpy", texture_root=source).frame()
        np.testing.assert_array_equal(d[0].rgb, np.asarray(ref))
        shutil.rmtree(source)
        other = d.path.rename(self.root/"moved")
        self.assertEqual(hashes(other), hashes(Dataset(other).replay(self.root/"again").path))

    def test_non_destructive_and_atomic(self):
        dest = self.root/"out"
        dest.mkdir()
        (dest/"keep").write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            self.save()
        self.assertEqual((dest/"keep").read_bytes(), b"keep")
        with patch("dataset._save_frame", side_effect=OSError("write failed")):
            with self.assertRaisesRegex(OSError, "write failed"):
                self.save(path="broken")
        self.assertEqual(list(self.root.iterdir()), [dest])

    def test_invalid_inputs(self):
        for opts in (dict(width=True), dict(height=0), dict(views=0), dict(seed=True),
                     dict(times=[]), dict(times=[float("nan")]), dict(renderer="gpu"),
                     dict(renderer="preview", backend="numpy"), dict(camera={"fov": 0}),
                     dict(renderer="preview", backend="auto", atmosphere="high")):
            with self.subTest(opts=opts), self.assertRaises(ValueError):
                self.save(**opts)
        self.assertFalse(list(self.root.iterdir()))

    def test_wrong_source_and_metadata(self):
        d = self.save()
        source = d.path/"source/scene.json"
        source.write_bytes(source.read_bytes()+b" ")
        with self.assertRaisesRegex(ValueError, "Checksum"):
            Dataset(d.path)
        d = self.save(path="meta")
        file = d.path/"frames/000000/frame.json"
        meta = json.loads(file.read_bytes())
        meta["projection"][0] *= 2
        file.write_text(json.dumps(meta))
        d.manifest["frames"][0] = sha256(file.read_bytes()).hexdigest()
        with self.assertRaisesRegex(ValueError, "Camera"):
            d.verify()

    def test_corrupt_depth_mask_rgb_and_owner(self):
        for name, msg in (("depth.npy", "Depth"), ("mask.png", "Object mask"),
                          ("ids.npy", "Face and object"), ("rgb.png", "Checksum"),
                          ("masks/000003.png", "Instance mask")):
            d = self.save(path=name.replace("/", "-"), instance_masks=True)
            path = d.path/"frames/000000"/name
            if name.endswith(".png"):
                with Image.open(path) as im:
                    a = np.array(im)
                a[32, 48] = 255-a[32, 48]
                Image.fromarray(a).save(path)
            else:
                a = np.load(path, allow_pickle=False)
                a[32, 48] = 1
                np.save(path, a)
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, msg):
                d.verify()

    def test_cli_numpy(self):
        base = [sys.executable, str(ROOT/"dataset.py")]
        subprocess.run(base+["export", FIXTURES/"clipped.json", self.root/"cli",
                              "--width", "48", "--height", "32", "--no-shadows",
                              "--backend", "numpy"], check=True, capture_output=True)
        result = subprocess.check_output(base+["verify", self.root/"cli", "--redraw"])
        self.assertEqual(json.loads(result)["pixels"], 48*32)


@unittest.skipUnless(c.native.threads(), "native renderer required")
class Native(Workspace):
    def test_preview_retains_buffers(self):
        player = Preview(BLOCK, 96, 64)
        rgb, vis, inv = player.frame_with_buffers(time=0)
        orig = (rgb.copy(), vis.faces.copy(), inv.copy())
        player.frame(time=1)
        for a, b in zip(orig, (rgb, vis.faces, inv)):
            np.testing.assert_array_equal(a, b)
        d = self.save(backend="native", renderer="preview", times=[0, 1])
        np.testing.assert_array_equal(d[0].rgb, rgb)
        np.testing.assert_array_equal(d[0].inverse_depth, inv)
        self.assertFalse(d.options["shadows"])

    def test_shaded_preview_and_numpy_ownership(self):
        for i, doc in enumerate((CUT, BLOCK, PILOT)):
            opts = dict(views=2, texture_root=ROOT/"examples", seed=314)
            a, b, p = [self.save(doc, f"{i}-{k}", backend=backend, renderer=render, **opts)
                       for k, (backend, render) in enumerate([("numpy", "shaded"),
                           ("native", "shaded"), ("native", "preview")])]
            for x, y, z in zip(a, b, p):
                np.testing.assert_array_equal(x.rgb, y.rgb)
                for key in ("depth", "inverse_depth", "ids", "faces", "coverage", "mask"):
                    np.testing.assert_array_equal(getattr(x, key), getattr(y, key))
                    np.testing.assert_array_equal(getattr(x, key), getattr(z, key))

    def test_atmosphere_keeps_geometry(self):
        doc = deepcopy(BLOCK)
        doc["environment"]["atmosphere"] = dict(density=.5, color="#005544")
        a = self.save(doc, backend="native")[0]
        b = self.save(doc, "water", backend="native", atmosphere="balanced")[0]
        np.testing.assert_array_equal(a.ids, b.ids)
        np.testing.assert_array_equal(a.depth, b.depth)
        self.assertFalse(np.array_equal(a.rgb, b.rgb))
