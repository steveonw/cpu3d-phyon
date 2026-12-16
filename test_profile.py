"""Step 06A. Compare retained orbit updates with the original full-precision path."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

import cpu3d
from preview import Preview

ROOT = Path(__file__).resolve().parent
LAB = ROOT/"tests/profile"
sys.path.insert(0, str(LAB))
try:
    from profile_report import preview, shaded, stages, stats, summary
finally:
    sys.path.pop(0)


def read(name):
    return json.loads((LAB/"results"/(name+".json")).read_text())


def mixed():
    orbit = dict(axis=[1.5, -2, 1], speed=-17, center=[.4, .25, -.1])
    boxes = []
    for i in range(9):
        obj = dict(id=i, shape=dict(type="box"), position=[i%3-1, .6, i//3-1],
                   scale=[.4, .5+i/20, .65], rotation=[17, 45*(i//5), 9],
                   material=dict(flat=i in (2, 7), specular=i%2, color=[.6, .25, .03*i],
                                 emissive=.4 if i == 8 else 0))
        if i != 3:
            obj["animation"] = {"orbit": deepcopy(orbit)}
        boxes.append(obj)
    return dict(objects=boxes, environment=dict(fog=dict(near=1, far=16), ground=True))


@unittest.skipUnless(cpu3d.native.threads(), "Native preview required")
class SharedOrbit(unittest.TestCase):
    def pair(self, doc, initial=0):
        base = cpu3d.prepare(doc, time=initial)
        players = [Preview(base, 192, 108, optimize_orbit=b) for b in (True, False)]
        self.assertIsNotNone(players[0]._plan, "Rebuild the optional orbit kernels")
        self.assertIsNone(players[1]._plan)
        return players

    def compare(self, players, t, camera=None):
        new, old = players
        rgb, ids = new.frame_with_ids(camera, time=t)
        reference, expected = old.frame_with_ids(camera, time=t)
        self.assertEqual(new.records.instances, old.records.instances)
        self.assertFalse(new.records.vertices.flags.writeable)
        for x, y in ((new.records.vertices, old.records.vertices), (new._vertices, old._vertices),
                     (new._attrs, old._attrs), (rgb, reference), (new.depth, old.depth),
                     (ids.faces, expected.faces)):
            np.testing.assert_array_equal(x, y)

    def test_entire_chess_orbit_and_seek(self):
        pair = self.pair(json.loads((ROOT/"chess.json").read_text()))
        self.assertIsNotNone(pair[0]._flat)
        self.assertEqual(len(pair[0]._smooth), 1)
        for t in [i/2 for i in range(121)]+[15]:
            self.compare(pair, t)

    def test_nonuniform_rotations_ground_and_clipping(self):
        pair = self.pair(mixed(), initial=2)
        self.assertEqual(len(pair[0]._smooth), 2)
        self.assertIsNotNone(pair[0]._flat)
        for t in (-3, 4, 0, 2, 1.2, 1.2, 9):
            self.compare(pair, t, dict(pitch=15, yaw=30, target=[0, .5, 0], distance=.8))
            self.compare(pair, t)

    def test_old_snapshot_and_failure_atomicity(self):
        pair = self.pair(mixed())
        self.compare(pair, 1)
        player = pair[0]
        rgb, old = player.frame_with_ids()
        saved = [a.copy() for a in (rgb, old.faces, old.records.vertices, player._attrs, player._vertices)]
        for t in [True, "2", np.nan, 1e308]:
            with self.assertRaises(ValueError):
                player.seek(t)
        # Reject even a late failure after earlier batches have been staged.
        with patch.object(player._smooth[-1], "stage", side_effect=ValueError("interrupted")):
            with self.assertRaisesRegex(ValueError, "interrupted"):
                player.seek(4)
        self.assertIs(player.records, old.records)
        for actual, prior in zip((player.frame(), old.faces, old.records.vertices,
                                  player._attrs, player._vertices), saved, strict=True):
            np.testing.assert_array_equal(actual, prior)
        self.compare(pair, 4)
        np.testing.assert_array_equal(old.records.vertices, saved[2])
        np.testing.assert_array_equal(old.faces, saved[1])

    def test_zero_speed_and_complete_turns(self):
        for speed in (0, 90):
            doc = mixed()
            for obj in doc["objects"]:
                if "animation" in obj:
                    obj["animation"]["orbit"]["speed"] = speed
            players = self.pair(doc)
            for t in (4, 8, .5, 0, -4):
                self.compare(players, t)

    def test_fallbacks(self):
        for kind in ("hidden", "swing", "different", "two"):
            doc = mixed()
            obj = doc["objects"][0]
            if kind == "hidden":
                obj["visible"] = False
            elif kind == "swing":
                obj["animation"]["swing"] = {}
            elif kind == "different":
                obj["animation"]["orbit"]["speed"] = -40
            else:
                obj["material"]["doubleSided"] = True
            players = [Preview(doc, 160, 90, optimize_orbit=b) for b in (True, False)]
            self.assertIsNone(players[0]._plan, kind)
            self.compare(players, 1.5)

    def test_missing_optional_library_symbols(self):
        with patch("orbit_update.available", return_value=False):
            player = Preview(mixed(), 160, 90)
        self.assertIsNone(player._plan)
        self.compare((player, Preview(mixed(), 160, 90, optimize_orbit=False)), .5)


class ProfileEvidence(unittest.TestCase):
    def test_summary_and_common_digests(self):
        self.assertEqual(summary(LAB/"results"), read("summary"))

    def test_reject_missing_or_inconsistent_timing(self):
        with self.assertRaises(ValueError):
            stats([[1]*120, [2]*119, [3]*120], 120)
        with self.assertRaisesRegex(ValueError, "boundaries"):
            stages([[[11, 4, 6]]*120]*3, ["total", "a", "b"], 120)
        self.assertEqual(stats([[v*1000000 for v in range(1, 361)]]*3, 360)["worst_p95_ms"], 342)

    def test_reject_wrong_image_and_silent_fallback(self):
        data = read("combined-chess-8")
        js = read("js-chess-8")
        data["trials"][0]["pose_plan"] = False
        with self.assertRaisesRegex(ValueError, "implementation"):
            preview(data, "combined", js)
        data["trials"][0]["pose_plan"] = True
        js["warmup_rgba_depth_sha256"] = "bad"
        with self.assertRaisesRegex(ValueError, "digest"):
            preview(data, "combined", js)

    def test_reject_mislabeled_shadow_control(self):
        d = read("shade-chess-1")
        checks = json.loads((ROOT/"tests/motion/results/chess-checks.json").read_text())
        d["trials"][0]["modes"]["wide"]["rows_ns"][0].extend([1, 2, 3, 4])
        with self.assertRaisesRegex(ValueError, "timer coverage"):
            shaded(d, checks)
