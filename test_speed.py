"""Step 09. Exercise the shortcuts against independent full calculations."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import numpy as np

import clipping
import cpu3d as c
from preview import Preview
from scene_records import TWO_SIDED

HERE = Path(__file__).resolve().parent/'tests/speed'
sys.path.insert(0, str(HERE))
try:
    import speed_report as report
finally:
    sys.path.pop(0)


def plant(flat=False, **motion):
    shape = dict(type='scatter', shape=dict(type='blade', segments=5, height=1, width=.28),
                 count=80, seed=17, width=2, depth=2)
    return dict(objects=[dict(id='reed', shape=shape, animation=dict(wind={}, **motion),
                              material=dict(flat=flat, doubleSided=True, color='#03bda1'))],
                environment=dict(ground=False))


class Geometry(unittest.TestCase):
    def test_bounds_after_repeated_wind_seeks(self):
        base = c.prepare(plant())
        self.assertGreater(len(base.vertices), 512)
        prior = base
        for time in (2, .37, 11, 0):
            now = c.prepare(prior, time=time)
            obj = now.instances[0]
            self.assertEqual(obj.previous_bounds, prior.instances[0].bounds)
            np.testing.assert_array_equal(obj.bounds, (now.vertices.min(0), now.vertices.max(0)))
            prior = now

    def test_fit_has_same_center_scale_and_projection(self):
        rng = np.random.default_rng(907)
        direction = c.unit(np.array([.21, .82, -.56]))
        for v in (rng.standard_normal((1103, 3))[::2], np.zeros((5, 3))):
            matrix, center, scale, xy, z = c._shadow_projection(v, direction, 1024)
            world = v @ c.basis(direction)
            lo, hi = world.min(0)[:2], world.max(0)[:2]
            extent = (hi-lo).max()
            self.assertEqual(scale, 1016/extent if extent else 1.)
            np.testing.assert_array_equal(center, lo*.5+hi*.5)
            np.testing.assert_array_equal(z, world[:, 2])
            np.testing.assert_array_equal(xy, (world[:, :2]-center)*[scale, -scale]+512)

    def test_mixed_clipped_fans_keep_submission_order(self):
        # First and last triangles are direct. The other three produce a
        # quadrilateral, no pieces, and a pentagon across two depth planes.
        z = np.array([2, 2, 2, .5, 2, 2, 6, 6, 6, .5, 2, 6, 3, 3, 3])
        faces = np.arange(len(z)).reshape(-1, 3)
        x = np.arange(len(z), dtype=float)
        codes = (z < 1).astype('u1') + 2*(z > 5).astype('u1')
        data, triangles, source = clipping._clip(
            x, x**2, z, faces, codes, [(2, 1, 1), (2, 5, -1)], (x[:, None]*3,))
        np.testing.assert_array_equal(source, [0, 1, 1, 3, 3, 3, 4])
        np.testing.assert_array_equal(data[triangles[[0, -1]], 0], faces[[0, -1]])
        np.testing.assert_allclose(data[:, 3], data[:, 0]*3)
        self.assertTrue(np.all((data[:, 2] >= 1) & (data[:, 2] <= 5)))
        for t, i in zip(triangles, source):
            self.assertTrue(np.all((data[t, 0] >= 3*i) & (data[t, 0] <= 3*i+2)))

    def test_all_faces_outside_or_unused_vertex(self):
        p = np.arange(4, dtype=float)
        for codes in ([0, 0, 0, 1], [1]*4):
            v, faces, sources = clipping._clip(p, p, p, np.array([[0, 1, 2]]),
                                               np.array(codes, 'u1'), (), ())
            self.assertEqual(faces.shape, (int(not codes[0]), 3))
            self.assertEqual(len(sources), len(faces))
            self.assertEqual(v.shape, (3*len(faces), 3))


@unittest.skipUnless(c.native.threads(), 'Native playback required')
class Playback(unittest.TestCase):
    def compare(self, doc, *, player_type=Preview):
        base = c.prepare(doc)
        view = player_type(base, 152, 108)
        first = view.frame_with_buffers(time=0)
        saved = first[0].copy()
        for t in (.7, .41, 2., 0., .41, .41):
            a, obj, d = view.frame_with_buffers(time=t)
            fresh = player_type(base, 152, 108, time=t)
            b, ref, z = fresh.frame_with_buffers()
            for lhs, rhs in [(a, b), (obj.faces, ref.faces), (d, z),
                             (view._vertices, fresh._vertices), (view._attrs, fresh._attrs)]:
                np.testing.assert_array_equal(lhs, rhs)
        np.testing.assert_array_equal(saved, first[0])

    def test_wind_changes_points_only(self):
        doc = plant(bob={})
        p = Preview(doc, 80, 64)
        original = p._attrs.copy()
        with patch.object(p, '_block', side_effect=AssertionError('relit smooth wind')):
            p.frame(time=.41)
        self.assertFalse(np.array_equal(original[:, :3], p._attrs[:, :3]))
        np.testing.assert_array_equal(original[:, 3:], p._attrs[:, 3:])
        self.compare(doc)

    def test_relight_for_deformation_or_material_change(self):
        for doc in (plant(flat=True), plant(pulse={}), plant(orbit=dict(speed=60)),
                    plant(keys=[dict(t=0, scale=1), dict(t=2, scale=[2, 1, 1])])):
            self.compare(doc)

    def test_custom_lighting_gets_the_updated_points(self):
        class Height(Preview):
            def _block(self, records, obj):
                v, faces, a = super()._block(records, obj)
                a[:, 6] = np.abs(v[:, 1])
                return v, faces, a
        self.compare(plant(), player_type=Height)

    def test_wind_receiver_and_moving_caster(self):
        scene = plant()
        scene['objects'][0]['material']['castShadow'] = False
        scene['objects'].append(dict(id=7, shape=dict(type='box'), position=[0, 1, 0],
                                     animation=dict(bob=dict(amplitude=.7))))
        base = c.prepare(scene)
        view = c.AnimatedView(base, 128, 96)
        depths = []
        for t in (0., .5, .25, 2., 0.):
            im, seen, inv = view.frame_with_buffers(t)
            fresh = c.StaticView(base, 128, 96, time=t)
            other, ref, z = fresh.frame_with_buffers()
            self.assertEqual(im.tobytes(), other.tobytes())
            np.testing.assert_array_equal(inv, z)
            np.testing.assert_array_equal(seen.object_ids(), ref.object_ids())
            depths.append(fresh._shadow[3])
        self.assertFalse(np.array_equal(depths[0], depths[1]))
        np.testing.assert_array_equal(depths[0], depths[-1])

    def test_fused_winding_matches_explicit_swaps(self):
        rng = np.random.default_rng(917)
        xy = rng.integers(-200, 700, (95, 2), dtype=np.int64)
        faces = rng.integers(0, len(xy), (460, 3), dtype=np.int64)
        faces[-3:] = [faces[0], faces[0, ::-1], [0, 0, 0]]
        original = faces.copy()
        modes = rng.integers(0, 8, len(faces), dtype='u1')
        modes[-3:] = TWO_SIDED
        z = rng.uniform(.1, 3, len(xy))
        explicit = c.native.orient(xy, faces, False, modes)
        self.assertFalse(np.array_equal(explicit, faces))
        self.assertTrue(hasattr(c.native._LIB, 'raster_modes_v1'))
        for ortho in (False, True):
            ref = c.native.raster(xy, z, explicit, 34, 28, ortho=ortho)
            with patch.object(c.native, 'orient', side_effect=AssertionError('extra copy')):
                result = c.native.raster(xy, z, faces, 34, 28, ortho=ortho, modes=modes)
            for x, y in zip(result, ref):
                np.testing.assert_array_equal(x, y)
        np.testing.assert_array_equal(faces, original)

    def test_older_library_uses_orientation_fallback(self):
        class Legacy:
            raster_camera = c.native._LIB.raster_camera
        grid = np.array([[0, 0], [0, 512], [512, 0]])
        faces = np.array([[0, 2, 1]])
        modes = np.array([TWO_SIDED], dtype='u1')
        expected = c.native.raster(grid, np.ones(3), faces, 32, 32, modes=modes)
        with patch.object(c.native, '_LIB', Legacy()):
            got = c.native.raster(grid, np.ones(3), faces, 32, 32, modes=modes)
        self.assertTrue(np.any(expected[-1] == 0))
        np.testing.assert_array_equal(expected[-1], got[-1])


class Evidence(unittest.TestCase):
    def test_trial_order_and_tail(self):
        rows = []
        for i, duration in enumerate((4, 24, 7)):
            rows.append(dict(trial=i, slots=list(range(120)), warmup=list(range(120)),
                             passes=3, peak_kib=512, player_ns=9, load_prepare_ns=22,
                             samples_ns=[[duration*10**6, 1, 2, 3, 4, 5, 6]]*360))
        result = report.summary(rows, 'preview')
        self.assertEqual(result['middle_trial'], 2)
        self.assertEqual(result['median_ms'], 7)
        self.assertEqual(result['slowest_p95_ms'], 24)
        self.assertFalse(result['passed'])
        self.assertEqual(result['over_budget'], 360)
        self.assertTrue(report.summary(rows, 'shaded')['passed'])
        rows[2]['warmup'] = []
        with self.assertRaisesRegex(ValueError, 'Warm-up'):
            report.summary(rows, 'preview')

    def test_overlapping_costs_and_missing_samples_fail(self):
        with self.assertRaisesRegex(ValueError, 'Invalid timing'):
            report.validate([[10, 6, 3, 2, 0, 0, 0]], 1)
        with self.assertRaisesRegex(ValueError, 'Wrong timing grid'):
            report.validate([[1, 0, 0, 0, 0, 0, 0]], 360)
        with self.assertRaisesRegex(ValueError, 'Invalid timing'):
            report.validate([[10, 1, -1, 1, 1, 0, 0]], 1)

    def test_all_buffers_and_seek_controls(self):
        import copy
        ref = dict(buffers=list(report.METRICS), times=list(range(120)), duration=120,
                   extra=list(report.EXTRA), digests=[['ff'*32 for _ in range(5)] for _ in range(126)])
        self.assertEqual(set(report.check_frames(ref, ref)), set(report.METRICS))
        for index in range(5):
            changed = copy.deepcopy(ref)
            changed['digests'][120][index] = 'ee'*32
            with self.assertRaisesRegex(ValueError, 'Frame mismatch'):
                report.check_frames(ref, changed)
            with self.assertRaisesRegex(ValueError, 'Seek mismatch'):
                report.check_frames(changed, changed)

    def test_recalculate_published_measurements(self):
        import gzip
        from json import loads
        p = HERE/'results'
        raw = loads(gzip.decompress((p/'samples.json.gz').read_bytes()))
        summary = report.summarize(raw)
        self.assertEqual(summary, report.load(p/'summary.json'))
        verified = report.load(p/'verified.json')
        self.assertEqual(set(verified), set(summary))
        paths = report.load(p/'paths.json')
        self.assertEqual(set(paths), {'kai', 'castle', 'chess', 'fair', 'seagrass'})
        for k, v in summary.items():
            self.assertEqual(set(verified[k]), set(report.METRICS))
            self.assertEqual(v['repeated']['frames'], 1080)
            self.assertEqual(v['paired']['frames'], 120)
        for path in paths.values():
            self.assertEqual(len(path['times']), 120)
            self.assertEqual(len(path['cameras']), 120)
            self.assertEqual(path['times'][-1], path['duration']*119/120)
