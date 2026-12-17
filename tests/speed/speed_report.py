"""Rebuild the Step 09 report from recorded nanosecond samples, without a renderer."""
import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import shutil

import numpy as np

from workload import CASES, COUNT, EXTRA, SIZE
from measure import STAGES

BASE = 'd87ef764dccf952f5c1304dd78a147e614c5d5af'
KIT = '97a2337d616110e811cca40d281febf1a3227795'
FLAGS = '-std=c11 -O3 -ffp-contract=off -fno-math-errno -Wall -Wextra -shared -fPIC -fopenmp'
FIELDS = ('cpu', 'os', 'python', 'numpy', 'compiler', 'env', 'affinity', 'workers', 'size')
METRICS = ('rgb', 'inverse', 'face', 'mask', 'id')


def load(path):
    return json.loads(path.read_bytes())


def equal(a, b, msg):
    if a != b:
        raise ValueError(msg)


def check_frames(ref, result):
    equal(ref, result, 'Frame mismatch')
    equal(ref['buffers'], list(METRICS), 'Incomplete buffers')
    equal(ref['times'], [ref['duration']*i/COUNT for i in range(COUNT)], 'Timeline')
    equal(ref['extra'], [ref['duration']*i/COUNT for i in EXTRA], 'Seek list')
    rows = ref['digests']
    if len(rows) != COUNT+len(EXTRA) or any(len(r) != len(METRICS) for r in rows):
        raise ValueError('Missing frames')
    for i, slot in enumerate(EXTRA, COUNT):
        if slot < COUNT and int(slot) == slot:
            equal(rows[i], rows[slot], 'Seek mismatch')
    equal(rows[-1], rows[-2], 'Repeated pose')
    if any(len(s) != 64 for row in rows for s in row):
        raise ValueError('Digest length')
    return {k: sha256(b''.join(bytes.fromhex(r[j]) for r in rows)).hexdigest()
            for j, k in enumerate(METRICS)}


def validate(samples, n):
    data = np.asarray(samples)
    if data.shape != (n, len(STAGES)) or data.dtype.kind not in 'iu':
        raise ValueError('Wrong timing grid')
    if (data < 0).any() or (data[:, 0] <= 0).any() or (data[:, 1:].sum(1) > data[:, 0]).any():
        raise ValueError('Invalid timing')
    return data/1e6


def aggregate(rows, paired=False):
    if len(rows) != 3:
        raise ValueError('Three trials required')
    times = []
    for i, row in enumerate(rows):
        slots = list(range(i, COUNT, 3)) if paired else list(range(COUNT))
        equal(row['trial'], i, 'Trial')
        equal(row['slots'], slots, 'Slots')
        equal(row['warmup'], slots[:8] if paired else slots, 'Warm-up')
        equal(row['passes'], 1 if paired else 3, 'Pass count')
        times.append(validate(row['samples_ns'], len(slots)*row['passes']))
    return np.stack(times)


def summary(rows, mode):
    ms = aggregate(rows)
    target = 16.7 if mode == 'preview' else 33.3
    frame = ms[:, :, 0]
    p95 = np.percentile(frame, 95, axis=1, method='higher')
    medians = np.median(frame, axis=1)
    i = int(np.argsort(medians, kind='stable')[1])
    return dict(median_ms=round(float(medians[i]), 3), slowest_p95_ms=round(float(max(p95)), 3),
                goal_ms=target, passed=bool(max(p95) <= target),
                over_budget=int((frame > target).sum()), frames=int(frame.size), middle_trial=i,
                trial_medians_ms=medians.round(3).tolist(), trial_p95_ms=p95.round(3).tolist(),
                peak_mib=round(max(r['peak_kib'] for r in rows)/1024, 2),
                load_prepare_ms=round(rows[i]['load_prepare_ns']/1e6, 3),
                player_ms=round(rows[i]['player_ns']/1e6, 3),
                stage_medians_ms=dict(zip(STAGES, np.median(ms[i], axis=0).round(3).tolist())))


def pair(before, after):
    times = [aggregate(r, True) for r in (before, after)]
    a, b = [s[:, :, 0] for s in times]
    m, n = np.median(a), np.median(b)
    return dict(before_ms=round(float(m), 3), after_ms=round(float(n), 3),
                change_pct=round(float(100*(n/m-1)), 2),
                faster_frames=int(np.sum(b < a)), frames=int(a.size),
                median_difference_ms=round(float(np.median(b-a)), 3),
                stages_ms={k: dict(zip(STAGES, np.median(v, axis=(0, 1)).round(3).tolist()))
                           for k, v in zip(('before', 'after'), times)})


def collect(root):
    env, binaries, paths, checks, raw = {}, {}, {}, {}, {}
    for scene, mode in CASES:
        key = scene+'-'+mode
        ref = load(root/'ref'/(key+'.json'))
        checks[key] = check_frames(ref, load(root/'after'/(key+'.json')))
        equal(ref['size'], list(SIZE), key)
        equal((ref['scene'], ref['mode'], ref['workers']), (scene, mode, 8), key)
        path = {k: ref[k] for k in ('times', 'duration', 'extra', 'cameras')}
        target = 'kai' if scene.startswith('kai-') else scene
        equal(paths.setdefault(target, path), path, 'Camera path')
        entry = raw[key] = {}
        for group in ('control', 'pairs', 'measure'):
            rows = entry[group] = []
            for trial in range(3):
                data = load(root/group/f'{key}-{trial}.json')
                for name in ('scene', 'mode', 'times', 'duration', 'triangles', 'size',
                             'workers', 'input_sha256', 'cameras'):
                    equal(ref[name], data[name], name)
                equal(data['stages'], list(STAGES), 'Stage labels')
                for k in FIELDS:
                    equal(env.setdefault(k, data[k]), data[k], k)
                hashes = {k: v for k, v in data['engine_files'].items()
                          if k not in ('check_suite.py', 'setup.py', 'benchmark.py')}
                build = dict(binary=data['native_sha256'], files=hashes)
                name = 'before' if group == 'control' else 'after'
                equal(binaries.setdefault(name, build), build, 'Engine changed')
                rows.append({k: data[k] for k in ('trial', 'slots', 'warmup', 'passes', 'peak_kib',
                                                  'player_ns', 'load_prepare_ns', 'samples_ns')})
        entry.update(triangles=ref['triangles'], input_sha256=ref['input_sha256'])
    env.update(flags=FLAGS, engine_base=BASE, kit=KIT, stages=list(STAGES), builds=binaries,
               node=subprocess.check_output(['node', '--version'], text=True).strip()
               if shutil.which('node') else None)
    return env, paths, checks, raw


def summarize(raw):
    output = {}
    for scene, mode in CASES:
        k = scene+'-'+mode
        r = raw[k]
        output[k] = dict(triangles=r['triangles'], input_sha256=r['input_sha256'],
                         repeated=summary(r['measure'], mode), paired=pair(r['control'], r['pairs']))
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    env, paths, checks, raw = collect(args.root)
    overall = summarize(raw)
    args.out.mkdir(parents=True, exist_ok=True)
    for k, v in [('host', env), ('paths', paths), ('verified', checks), ('summary', overall)]:
        with (args.out/(k+'.json')).open('x') as f:
            json.dump(v, f, indent=2, allow_nan=False)
            f.write('\n')
    blob = json.dumps(raw, separators=(',', ':'), allow_nan=False).encode()
    with (args.out/'samples.json.gz').open('xb') as f:
        f.write(gzip.compress(blob, mtime=0))


if __name__ == '__main__':
    main()
