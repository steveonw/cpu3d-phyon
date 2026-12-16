"""Exercise the orbit command without a native build or a JavaScript checkout."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

import orbit


class TestTiming(unittest.TestCase):
    def test_nearest_rank_after_warmup(self):
        # Each draw lasts one millisecond longer than the previous draw.
        for poses, expected in [(4, 16), (36, 139), (120, 462)]:
            with self.subTest(poses=poses):
                ticks = (t for i in range(4 * poses) for t in (0, (i + 1) / 1000))
                with patch.object(orbit, "perf_counter", side_effect=ticks):
                    report = orbit.time_orbit(range(poses), lambda camera: None)
                self.assertTrue(report.endswith(f", {expected:.2f} ms p95"), report)

    def test_unsorted_samples(self):
        ticks = (t for ms in (100, 1, 3, 2) for t in (0, ms / 1000))
        with patch.object(orbit, "perf_counter", side_effect=ticks):
            report = orbit.time_orbit([0], lambda camera: None)
        self.assertEqual(report, "2.00 ms median, 3.00 ms p95")

    def test_empty_orbit(self):
        with self.assertRaisesRegex(ValueError, "at least one camera"):
            orbit.time_orbit([], lambda camera: None)


class TestReferenceCommand(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        # Tiny frames keep all 36 views and the real file reads in this test.
        self.rgba = np.full((2, 3, 4), [10, 20, 30, 255], dtype=np.uint8)
        self.depth = np.full((2, 3), 0.25, dtype=np.float32)
        for i in range(36):
            self.rgba.tofile(self.root / f"{i}.rgba")
            self.depth.tofile(self.root / f"{i}.depth")

    def command(self):
        args = ["orbit.py", "--preview-only", "--reference", str(self.root)]
        self.stdout, self.stderr = StringIO(), StringIO()
        with patch.object(sys, "argv", args), patch.object(orbit, "Preview") as preview:
            preview.return_value.frame.return_value = self.rgba[:, :, :3]
            preview.return_value.depth = self.depth
            with redirect_stdout(self.stdout), redirect_stderr(self.stderr):
                return orbit.main()

    def test_clean(self):
        self.assertEqual(self.command(), 0)
        self.assertIn("36 views, 0 RGB mismatches, 0 depth mismatches", self.stdout.getvalue())

    def test_single_rgb_error(self):
        changed = self.rgba.copy()
        changed[0, 0, 1] += 1
        changed.tofile(self.root / "7.rgba")
        self.assertEqual(self.command(), 1)
        self.assertIn("View 7: 1 RGB differences, 0 depth differences", self.stdout.getvalue())
        self.assertIn("36 views, 1 RGB mismatches, 0 depth mismatches", self.stdout.getvalue())

    def test_single_depth_error(self):
        changed = self.depth.copy()
        changed[1, 2] += np.float32(0.01)
        changed.tofile(self.root / "7.depth")
        self.assertEqual(self.command(), 1)
        self.assertIn("View 7: 0 RGB differences, 1 depth differences", self.stdout.getvalue())
        self.assertIn("36 views, 0 RGB mismatches, 1 depth mismatches", self.stdout.getvalue())

    def test_missing_or_wrong_size(self):
        # Include a partial float at the end, which np.fromfile can silently drop.
        for name, data in [("7.rgba", b""), ("7.depth", self.depth.tobytes() + b"x"),
                           ("7.depth", None)]:
            with self.subTest(name=name, size=None if data is None else len(data)):
                path = self.root / name
                original = path.read_bytes()
                if data is None:
                    path.unlink()
                else:
                    path.write_bytes(data)
                try:
                    with self.assertRaises(SystemExit) as error:
                        self.command()
                    self.assertEqual(error.exception.code, 2)
                    self.assertIn(name, self.stderr.getvalue())
                finally:
                    path.write_bytes(original)


if __name__ == "__main__":
    unittest.main()
