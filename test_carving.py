"""Offline 08G evidence controls. Heavy reconstruction dependencies stay in the kit."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).parent/"tests/carving/results"


def load(group, name):
    return json.loads((ROOT/(group+"-"+name+".json")).read_bytes())


class Carving(unittest.TestCase):
    def test_input_separation(self):
        for group, n in (("eight",8), ("paired",26)):
            inputs = load(group,"build")["inputs"]
            self.assertEqual(sorted(k for k in inputs if k.endswith(".png")),
                             [f"data/round2/images/R2-{i:02d}.png" for i in range(1,n+1)])
            self.assertFalse(any("/depth/" in k or "holdout" in k for k in inputs))
            self.assertEqual(any(k.endswith(".onnx") for k in inputs),group=="paired")

    def test_matched_grid_and_rules(self):
        for group, parts in (("eight",["eight"]),("paired",["body","head"])):
            runs = load(group,"build")["runs"]
            self.assertEqual(len(runs),4*len(parts))
            for part in parts:
                for option,tol in (("slack","1.5"), ("zero","0")):
                    a,b = (runs[f"{part}-{m}-{option}"] for m in ("voxel","signed"))
                    self.assertEqual(a["args"][:2],["--method","voxel"])
                    self.assertEqual(b["args"][:2],["--method","signed"])
                    self.assertEqual(a["args"][2:],b["args"][2:])
                    self.assertEqual(a["args"][2:6],["--tol",tol,"--miss","0"])
                    self.assertEqual("--depth" in a["args"],part=="body")
                    for result in [a,b]:
                        self.assertGreater(result["wall_seconds"],0)
                        self.assertGreater(result["peak_rss_mib"],0)

    def test_fixed_cameras_and_metrics(self):
        old = json.loads((ROOT.parents[1]/"holdout/results/scores.json").read_bytes())
        count = 0
        for group in ("eight","paired"):
            scores = load(group,"scores")
            audits = load(group,"surfaces")["models"]
            for name,run in scores.items():
                self.assertEqual(run["input_sha256"],old["input_sha256"])
                self.assertEqual(run["sha256"],audits[name]["sha256"])
                self.assertEqual(run["triangles"],audits[name]["topology"]["triangles"])
                self.assertEqual(run["inputs"],"color-only" if group=="eight" else "paired-clay")
                self.assertEqual(list(run["mean_over_views"]),["triangles"])
                rows = run["views"]
                self.assertEqual([r["azimuth_deg"] for r in rows],[22.5+i*45 for i in range(8)])
                for r in rows:
                    q = r["triangles"]
                    self.assertEqual(q["reference"],q["missing"]+q["shared"])
                    self.assertEqual(q["predicted"],q["excess"]+q["shared"])
                    self.assertAlmostEqual(q["iou"],q["shared"]/(q["reference"]+q["excess"]))
                summary = run["mean_over_views"]["triangles"]
                for metric in ("mae_pct","iou","mean_bias_pct","p90_abs_pct"):
                    self.assertAlmostEqual(summary[metric],sum(r["triangles"][metric] for r in rows)/8)
                count += 1
        self.assertEqual(count,14)

    def test_sampling_and_regions(self):
        for group in ("eight","paired"):
            data = load(group,"surfaces")
            self.assertEqual(data["sample_stride"],8)
            for model in data["models"].values():
                stats = model["reference_to_mesh"]
                self.assertEqual(stats["all_views"]["n"],102405)
                for key in ("head","nose","hands","collar","backpack"):
                    self.assertGreater(stats[key]["n"],100)
                    self.assertLessEqual(stats[key]["median_pct"],stats[key]["p90_pct"])
            for pair in data["surface_deltas"].values():
                for side in ("a_to_b","b_to_a"):
                    self.assertEqual(pair[side]["n"],50000)

    def test_seam_and_compact_mesh(self):
        data = load("paired","surfaces")
        self.assertEqual(data["models"]["signed-zero"]["topology"]["open_edges"],360)
        for key in ("sealed","compact"):
            exported = data["exports"][key]
            self.assertEqual(exported["components"],1)
            for label in ("open_edges","nonmanifold_edges","degenerate_faces","winding_conflicts",
                          "split_fans","self_intersecting_faces","duplicate_positions"):
                self.assertEqual(exported[label],0)
            self.assertEqual(exported["triangles"],data["models"][key]["topology"]["triangles"])
            self.assertEqual(len(exported["files"]),2)
        self.assertEqual(data["exports"]["compact"]["triangles"],50000)
        drift = data["surface_deltas"]["sealed / compact"]
        for direction in drift.values():
            self.assertLess(direction["p90_pct"],.01)
