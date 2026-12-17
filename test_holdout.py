"""Offline controls for the eight unseen Kai cameras and the saved comparison."""
import json
import math
from pathlib import Path
import unittest

import numpy as np

import cpu3d
from kit_render import kai_scene


HERE = Path(__file__).parent / "tests/holdout/results"


class Holdout(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cams = json.loads((HERE/"cameras.json").read_bytes())["views"]
        cls.data = json.loads((HERE/"scores.json").read_bytes())

    def test_unseen_angles(self):
        self.assertEqual(len(self.cams), 8)
        self.assertEqual(len(self.data["views"]), 8)
        for i, (cam, row) in enumerate(zip(self.cams, self.data["views"])):
            self.assertEqual(row["id"], f"holdout-{i+1}")
            self.assertEqual(cam["id"], row["id"])
            self.assertEqual(cam["azimuth_deg"], 22.5 + 45*i)
            self.assertEqual(cam["azimuth_deg"], row["azimuth_deg"])
            self.assertEqual(cam["pixels_per_unit"], 1090)
            self.assertEqual(cam["centre_px"], [640, 640])
            self.assertEqual(cam["origin"], [0, .5, 0])
            a = math.radians(cam["azimuth_deg"])
            view = cpu3d.camera_view(cpu3d.calibrated_camera(cam, 1280, 1280), 1280)
            np.testing.assert_allclose(view[3:12].reshape(3, 3), [
                [math.cos(a), 0, math.sin(a)], [0, 1, 0], [-math.sin(a), 0, math.cos(a)]], atol=1e-7)

    def test_signed_plane_and_crop(self):
        # A 6 by 4 pixel rectangle at z=+0.125 with a principal point off center.
        record = dict(self.cams[0], centre_px=[9, 7], pixels_per_unit=16)
        cam = cpu3d.calibrated_camera(record, 24, 20)
        basis = np.array([record[k] for k in ("right", "down", "toward_camera")])
        offsets = np.array([[-3,-2,2], [3,-2,2], [3,2,2], [-3,2,2]]) / 16
        v = record["origin"] + offsets @ basis
        mask = np.zeros((20, 24), bool)
        mask[5:9, 6:12] = True
        # Avoid the half-code boundary in the PNG, check the actual depth instead.
        for faces in (np.array([[0,1,2], [2,3,0]]), np.array([[0,2,1], [2,0,3]])):
            scene = kai_scene(None, arrays=(v, faces, np.zeros_like(v)))
            mesh = cpu3d.build(scene)
            for backend in ("auto", "numpy"):
                z, ids = cpu3d.camera_pass(mesh, cam, 24, 20, backend=backend)[3:]
                np.testing.assert_array_equal(ids.reshape(mask.shape) >= 0, mask)
                np.testing.assert_allclose(1-1./z.reshape(mask.shape)[mask], .125, atol=2e-7)
                self.assertTrue(np.all(z.reshape(mask.shape)[~mask] == 0))

    def test_input_identity(self):
        self.assertEqual(self.data["sha256"], "7b8f4d4a338fa5243b42a83cd93a63eef62310b8ef5f791d4bc060da3532498a")
        self.assertEqual(self.data["inputs"], "paired-clay")
        self.assertEqual((self.data["vertices"], self.data["triangles"]), (334644, 668896))
        fingerprints = self.data["input_sha256"]
        for cam in self.cams:
            for kind in ("rgb", "depth"):
                self.assertRegex(fingerprints[f"{kind}/{cam['id']}.png"], r"^[0-9a-f]{64}$")

    def test_overlap_accounting(self):
        for row in self.data["views"]:
            p, t, pair = row["points"], row["triangles"], row["paired"]
            self.assertEqual(p["reference"], t["reference"])
            self.assertLessEqual(pair["common_pixels"], min(p["shared"], t["shared"]))
            cross = pair["triangles_vs_points"]
            self.assertEqual((cross["reference"], cross["predicted"]), (p["predicted"], t["predicted"]))
            for m in (p,t,cross):
                self.assertEqual(m["status"], "ok")
                self.assertEqual(m["missing"] + m["shared"], m["reference"])
                self.assertEqual(m["excess"] + m["shared"], m["predicted"])
                self.assertAlmostEqual(m["iou"], m["shared"] / (m["reference"]+m["excess"]))
                self.assertLessEqual(abs(m["mean_bias_pct"]), m["mae_pct"])
                self.assertLessEqual(m["median_abs_pct"], m["p90_abs_pct"])

    def test_view_weights_and_comparison(self):
        rows = self.data["views"]
        for key in ("points","triangles"):
            totals = self.data["mean_over_views"][key]
            self.assertEqual(totals["reference"], 1692662)
            for k in ("missing","excess","shared","predicted"):
                self.assertEqual(totals[k], sum(r[key][k] for r in rows))
            for k in ("iou","mae_pct","median_abs_pct","p90_abs_pct","mean_bias_pct","median_bias_pct"):
                self.assertAlmostEqual(totals[k], sum(r[key][k] for r in rows)/8)
        pm = self.data["paired_mean"]
        self.assertEqual(pm["common_pixels"], sum(r["paired"]["common_pixels"] for r in rows))
        for k in ("points","triangles"):
            self.assertAlmostEqual(pm[k]["mae_pct"], np.mean([v["paired"][k]["mae_pct"] for v in rows]))
        self.assertAlmostEqual(pm["triangles"]["mae_pct"], .439144, places=6)
        self.assertAlmostEqual(pm["points"]["mae_pct"], .493105, places=6)

    def test_timings(self):
        for n in (1,8):
            results = json.loads((HERE/f"timings-{n}.json").read_bytes())
            self.assertEqual(results["triangles"]["workers"], n)
            self.assertEqual(results["points"]["samples"], 5016916)
            for m in ("points","triangles"):
                stats = results[m]
                samples = np.array([stats["samples_ms"][c["id"]] for c in self.cams])
                self.assertEqual(samples.shape, (8,5))
                self.assertTrue((samples > 0).all())
                self.assertAlmostEqual(stats["median_ms"], np.median(samples))
                self.assertAlmostEqual(stats["p95_ms"], np.percentile(samples,95))
