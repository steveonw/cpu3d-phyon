"""Step 08A. Geometry, independent visibility controls and authored animation."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest

import numpy as np

import cpu3d as c
from framing import Framer, main

ROOT = Path(__file__).resolve().parent
EYE = dict(position=[0, 0, 4], target=[0, 0, 0])
BACKENDS = ("numpy", "native") if c.native.threads() else ("numpy",)


def box(key, **options):
    return dict(id=key, shape=dict(type="box"), **options)


def scene(*others):
    return dict(camera=deepcopy(EYE), environment=dict(ground=False, fog=None),
                objects=[box(1, name="Cabin", material=dict(doubleSided=True)), *others])


def wall(x=0):
    return box("wall", position=[x, 0, 1], scale=[1.2, 1.2, .15])


class Framing(unittest.TestCase):
    def test_public_entry(self):
        for backend in BACKENDS:
            shot = c.frame_subject(scene(), name="Cabin", width=96, height=72, margin=5,
                                   backend=backend)
            self.assertTrue(shot["ok"])
            self.assertEqual(shot["attempts"], 1)
            self.assertEqual(shot["bbox"], [17, 5, 79, 67])
            self.assertEqual(shot["pixels"], 62*62)
            self.assertEqual(shot["subjects"][0]["visible_fraction"], 1)
            self.assertEqual(shot, json.loads(json.dumps(shot, allow_nan=False)))

    def test_group_aspect_and_id_types(self):
        d = scene(box("1", position=[2, .5, 0]))
        for w, h in ((97, 48), (50, 99), (87, 87)):
            f = Framer(d, w, h)
            a = f.frame([1, "1", 1], margin=4)
            self.assertTrue(a["ok"])
            self.assertEqual([r["id"] for r in a["subjects"]], [1, "1"])
            self.assertEqual(a["camera"]["target"], [1, .25, 0])
            self.assertEqual(a["margin"], 4)
            self.assertEqual(f.inspect(a["camera"], [1, "1"], margin=4), a)

    def test_name_and_missing(self):
        f = Framer(scene(box("1", name="Cabin", visible=False)), 96, 72)
        a = f.frame(name="Cabin")
        self.assertEqual(a["reason"], "ambiguous")
        self.assertEqual(a["matches"], [1, "1"])
        for r, why in ((f.frame(name="cabin"), "missing"), (f.frame([1, 2]), "missing"),
                       (f.frame("1"), "hidden")):
            self.assertFalse(r["ok"])
            self.assertIsNone(r["camera"])
            self.assertEqual(r["attempts"], 0)
            self.assertEqual(r["reason"], why)

    def test_bad_options(self):
        f = Framer(scene(), 96, 72)
        for key in (True, [], {}, [1, None], 1.5, False):
            with self.assertRaises(ValueError):
                f.frame(key)
        for kw in (dict(margin=-1), dict(margin=36), dict(margin=2.5), dict(min_pixels=False),
                   dict(min_pixels=0), dict(min_pixels=6913), dict(min_visible=1.1),
                   dict(min_visible=float("nan")), dict(search=1), dict(time=float("inf")),
                   dict(name="Cabin"), dict(camera=dict(position=[0, 0, 0]))):
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                f.frame(1, **kw)
        for size in ((False, 10), (1, 0), (8193, 1), (24, 3.5)):
            with self.assertRaises(ValueError):
                Framer(scene(), *size)
        with self.assertRaises(ValueError):
            f.frame()

    def test_orientation_and_close_fit(self):
        seed = dict(EYE, fov=40, near=3.9, up=[1, 0, 0])
        saved = deepcopy(seed)
        r = Framer(scene(), 65, 49).frame(1, camera=seed, margin=3)
        self.assertTrue(r["ok"])
        self.assertEqual(r["camera"]["up"], [1, 0, 0])
        self.assertEqual(r["camera"]["fov"], 40)
        self.assertLess(r["camera"]["near"], .1)
        self.assertEqual(seed, saved)

    def test_sample_path_and_default_time(self):
        d = scene()
        d["camera"] = dict(yaw=0, pitch=0, distance=6)
        d["animation"] = dict(camera=dict(keys=[dict(t=0, yaw=0), dict(t=2, yaw=90)]))
        original = deepcopy(d)
        base = c.prepare(d, time=2)
        f = Framer(base, 97, 53)
        first = f.frame(1)
        self.assertAlmostEqual(first["camera"]["position"][2], 0)
        self.assertAlmostEqual(f.frame(1, time=0)["camera"]["position"][0], 0)
        self.assertEqual(first, f.frame(1))
        self.assertEqual(f.inspect(None, 1)["camera"], c.camera_at(base, 2))
        first["camera"]["target"][0] = 99
        self.assertEqual(c.camera_at(base, 2)["target"][0], 0)
        self.assertEqual(d, original)

    def test_fixed_wall_and_recovery(self):
        for backend in BACKENDS:
            f = Framer(scene(wall()), 96, 72, backend=backend)
            r = f.frame(1, margin=5, search=False)
            self.assertEqual(r["reason"], "occluded")
            self.assertEqual((r["pixels"], r["bbox"], r["margin"]), (0, None, None))
            self.assertEqual(r["subjects"][0]["blockers"], [dict(id="wall", pixels=3844)])
            shot = f.frame(1, margin=5)
            self.assertTrue(shot["ok"])
            self.assertGreater(shot["attempts"], 1)
            self.assertTrue(f.inspect(shot["camera"], 1, margin=5)["ok"])

    def test_sealed(self):
        f = Framer(scene(box("shell", scale=[1.6]*3)), 64, 48)
        a = f.frame(1, margin=4, min_visible=0)
        self.assertEqual(a["attempts"], 14)
        self.assertEqual(a["reason"], "occluded")
        self.assertEqual(a["subjects"][0]["blockers"][0]["id"], "shell")
        self.assertEqual(a, f.frame(1, margin=4, min_visible=0))

    def test_group_mates_can_block(self):
        r = Framer(scene(wall()), 96, 72).frame([1, "wall"], search=False)
        self.assertGreater(r["pixels"], 0)
        self.assertFalse(r["ok"])
        self.assertEqual([a["reason"] for a in r["subjects"]], ["occluded", None])

    def test_partial_obstruction(self):
        f = Framer(scene(wall(.75)), 96, 72)
        r = f.frame(1, margin=5, min_visible=.8, search=False)
        self.assertEqual(r["reason"], "obstructed")
        row = r["subjects"][0]
        lost = sum(b["pixels"] for b in row["blockers"])
        self.assertEqual(r["pixels"]+lost, row["isolated_pixels"])
        self.assertAlmostEqual(row["visible_fraction"], 2852/3844)
        self.assertTrue(f.frame(1, margin=5, min_visible=.7, search=False)["ok"])

    def test_requested_minimums(self):
        f = Framer(scene(), 96, 72)
        shot = f.inspect(None, 1)
        self.assertEqual(f.inspect(None, 1, margin=shot["margin"]+1)["reason"], "margin")
        self.assertEqual(f.inspect(None, 1, min_pixels=shot["pixels"]+1)["reason"], "too_small")

    def test_clip_near_and_double_sided(self):
        for backend in BACKENDS:
            f = Framer(scene(), 96, 72, backend=backend)
            row = f.inspect(dict(EYE, near=4), 1)["subjects"][0]
            self.assertEqual(row["reason"], "clipped")
            self.assertEqual(row["planes"], ["near"])
            self.assertEqual(row["pixels"], 324)
            self.assertEqual(row["isolated_pixels"], row["pixels"])

    def test_clipped_viewport(self):
        f = Framer(scene(), 96, 72)
        for x, plane in ((2.3, "left"), (-2.3, "right")):
            r = f.inspect(dict(EYE, target=[x, 0, 0]), 1)
            self.assertEqual(r["reason"], "clipped")
            self.assertEqual(r["subjects"][0]["planes"], [plane])
            self.assertEqual(r["margin"], 0)
        r = f.inspect(dict(position=[0, 0, 1.1]), 1)
        self.assertEqual(r["pixels"], 96*72)
        self.assertFalse(r["ok"])

    def test_outside(self):
        for backend in BACKENDS:
            f = Framer(scene(), 96, 72, backend=backend)
            for cam in (dict(EYE, far=1), dict(EYE, target=[10, 0, 0]), dict(EYE, target=[0, 0, 5])):
                r = f.inspect(cam, 1)
                self.assertEqual(r["reason"], "outside")
                self.assertEqual(r["subjects"][0]["isolated_pixels"], 0)
                self.assertEqual(r["subjects"][0]["blockers"], [])

    def test_tiny_target(self):
        r = Framer(scene(), 96, 72).inspect(dict(position=[0, 0, 500], far=600), 1)
        self.assertEqual(r["reason"], "no_coverage")

    def test_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"scene.json"
            p.write_text(json.dumps(scene()))
            for key, code in (("--integer-id", 0), ("--id", 1)):
                out = io.StringIO()
                with redirect_stdout(out):
                    self.assertEqual(main([str(p), key, "1", "--width", "80", "--height", "48",
                                           "--inspect"]), code)
                self.assertEqual(json.loads(out.getvalue())["ok"], code == 0)


@unittest.skipUnless(c.native.threads(), "native gallery draws")
class GalleryFraming(unittest.TestCase):
    def test_fair_sweep(self):
        doc = json.loads((ROOT/"fair.json").read_bytes())
        ids = [o["id"] for o in doc["objects"] if o.get("name") == "Gondola"]
        self.assertEqual(len(ids), 16)
        for w, h in ((480, 270), (960, 540)):
            f = Framer(doc, w, h)
            self.assertEqual(f.frame(name="Gondola")["matches"], ids)
            for t in (0, 6, 12, 18):
                for key in ids:
                    r = f.frame(key, time=t, margin=h//10)
                    self.assertTrue(r["ok"], r)
                    self.assertGreaterEqual(r["margin"], h//10)
                    self.assertGreater(r["pixels"], 10_000)

    def test_fair_search_and_seek(self):
        d = json.loads((ROOT/"fair.json").read_bytes())
        f = Framer(d, 480, 270)
        pair = ["obj_29", "obj_61"]
        a = f.frame(pair, time=6, margin=27)
        self.assertTrue(a["ok"])
        self.assertGreater(a["attempts"], 1)
        self.assertNotEqual(a["camera"], f.frame(pair, time=18, margin=27)["camera"])
        self.assertEqual(f.frame(pair, time=6, margin=27), a)

    def test_kelp(self):
        scene = c.prepare(json.loads((ROOT/"seagrass.json").read_bytes()))
        f = Framer(scene, 480, 270)
        a = f.frame(name="Kelp", time=6, margin=27)
        b = f.frame("obj_50", time=12, margin=27)
        self.assertTrue(a["ok"] and b["ok"])
        self.assertNotEqual(a["camera"]["target"], b["camera"]["target"])
        self.assertEqual(f.frame("obj_50", time=6, margin=27), a)
        view = c.AnimatedView(scene, 480, 270, atmosphere="high")
        lit, ids = view.frame_with_ids(6, a["camera"])
        raw, other = c.AnimatedView(scene, 480, 270).frame_with_ids(6, a["camera"])
        self.assertEqual(ids.report()["obj_50"]["pixels"], a["pixels"])
        np.testing.assert_array_equal(ids.faces, other.faces)
        self.assertNotEqual(lit.tobytes(), raw.tobytes())


if __name__ == "__main__":
    unittest.main()
