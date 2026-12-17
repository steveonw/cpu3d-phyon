"""Offline checks of the package build, numeric loader and in-memory kit path."""
import io
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

import build_native
import cpu3d
import kit_render as kit
import procedural

ROOT = Path(__file__).resolve().parent


class Install(unittest.TestCase):
    def test_package_imports(self):
        # Exercise package-relative imports without also importing any flat modules.
        src = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location('cpu3d', sys.argv[1])
package = importlib.util.module_from_spec(spec)
sys.modules['cpu3d'] = package
spec.loader.exec_module(package)
from cpu3d import AnimatedView, Framer, Preview, ShadowCache, StaticView, fit_shadow
from cpu3d.kit_render import render_kit
assert not {'validation', 'preview', 'scene_records', 'procedural'} & set(sys.modules)
"""
        subprocess.run([sys.executable, "-I", "-c", src, ROOT/"__init__.py"], check=True)

    def test_optional_openmp(self):
        calls = []

        def compiler(args, check):
            calls.append(args)
            if "-fopenmp" in args:
                raise subprocess.CalledProcessError(1, args)
            Path(args[-1]).write_bytes(b"serial")

        with TemporaryDirectory() as folder, patch.object(subprocess, "run", compiler), \
                patch("sys.stdout", io.StringIO()), patch("sys.stderr", io.StringIO()):
            dest = Path(folder)/"lib"
            build_native.compile_library(dest, fallback=True)
            self.assertEqual(dest.read_bytes(), b"serial")
            self.assertEqual(len(calls), 2)
            self.assertNotIn("-fopenmp", calls[1])
            with self.assertRaises(subprocess.CalledProcessError):
                build_native.compile_library(dest)
            self.assertEqual(dest.read_bytes(), b"serial")

    def test_direct_arrays(self):
        v = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0.]])
        f = np.array([[0, 2, 1]])
        c = np.eye(3)
        with patch.object(kit, "load_model", side_effect=AssertionError("extra JSON read")):
            scene = kit.kai_scene("absent.json", arrays=(v, f, c))
        np.testing.assert_array_equal(scene.faces, f)
        np.testing.assert_array_equal(scene.vertices, v)
        self.assertTrue(f.flags.writeable and c.flags.writeable and v.flags.writeable)

    def test_array_validation(self):
        v, f, c = np.eye(3), np.array([[0, 1, 2]]), np.eye(3)
        for case in ((v, f.T, c), (v, f-1, c), (v, f+1, c), (v, f, c[:2]),
                     (v, f.astype(float), c), (v, f, c+1), (v, f, c.ravel()),
                     (v, f, None), (v*1e50, f, c), (v, f[:0], c)):
            with self.assertRaises(ValueError):
                kit._model_arrays(*case)

    def test_general_json_fallback(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"model.json"
            path.write_text(json.dumps(dict(colors=[0, 0, 1], indices=[0, 0, 0],
                                            positions=[0, 0, 0], meta="test"), indent=2))
            v, f, c = kit.load_model(path)
            np.testing.assert_array_equal(v, [[0, 0, 0]])
            np.testing.assert_array_equal(f, [[0, 0, 0]])
            np.testing.assert_array_equal(c["colors"], [[0, 0, 1]])

    def test_bad_json(self):
        with TemporaryDirectory() as folder:
            path = Path(folder)/"model.json"
            for x in ("00", "-", "0.", ".1", "0x1", "1e", "1e+", "3 4", "1,", "NaN",
                      "1e400", "1\x00", "1/*abc*/", "1e-"):
                path.write_text('{"positions":[0,0,'+x+'],"indices":[0,0,0],"colors":[0,0,1]}')
                with self.assertRaises(ValueError, msg=x):
                    kit.load_model(path)


@unittest.skipUnless(cpu3d.native.threads(), "native model loader")
class Native(unittest.TestCase):
    def test_canonical_numbers(self):
        data = b'{"positions":[0.0, -1.5, 2E-7],"indices":[0,0,0],"colors":[1,\t0.125,1e+0]}'
        parsed = kit._flat_model(data)
        for a, b in zip(parsed, json.loads(data).values()):
            np.testing.assert_array_equal(a, b)

    def test_unsupported_numbers(self):
        for data in (b'0.1', b'0e1', b'1,', b'-1', b'000', b'1000000000', b''):
            raw = b'{"positions":[0,0,0],"indices":[0,0,'+data+b'],"colors":[1,0,0]}'
            self.assertIsNone(kit._flat_model(raw))

    def test_face_order(self):
        rng = np.random.default_rng(430)
        for n in (1, 7, 300):
            v = rng.normal(size=(n+1, 3)).astype("f4")
            f = rng.integers(n, size=(n*30, 3), dtype="i8")
            expected = procedural.normals(v.astype(float), f)
            np.testing.assert_array_equal(kit._normals(v, f), expected)
            f[-1, 2] = n+10
            with self.assertRaises(ValueError):
                kit._normals(v, f)

    def test_replay_and_memory(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            arrays = (np.eye(3), np.array([[1, 0, 2]]), np.eye(3))
            model = dict(zip(("positions", "indices", "colors"), [a.ravel().tolist() for a in arrays]))
            (root/"m.json").write_text(json.dumps(model))
            shot = dict(name="a", pos=[.1, .2, 3], target=[0, 0, 0], fov=45)
            for name, data in (("direct", arrays), ("replay", None)):
                job = root/"job.json"
                job.write_text(json.dumps(dict(W=80, H=80, shots=[shot], out=str(root/name),
                                               model=str(root/"m.json"))))
                kit.render_kit("round2", [job], buffers=True, arrays=data)
            for name in ("a.png", "a.depth", "a.mask.png", "matrices.json"):
                self.assertEqual((root/"direct"/name).read_bytes(), (root/"replay"/name).read_bytes())


if __name__ == "__main__":
    unittest.main()
