"""Independent Linux process per scene / mode / trial. Rendering only, no encoding."""
import argparse
import json
import os
from pathlib import Path
import platform
import resource
import subprocess
from time import perf_counter_ns as clock

import numpy as np

from workload import CASES, COUNT, ROOT, Workload, sha

STAGES = ('frame', 'pose', 'shadow_fit', 'shadow_other', 'camera', 'color', 'atmosphere')


class Timers:
    """Non-overlapping times for the engine's own public frame path."""
    def __init__(self, job):
        self.counts = {}
        self.wrapped = []
        if job.mode == 'preview':
            self.wrap(job.preview.Preview, 'seek', 'pose')
            self.wrap(job.preview.Preview, '_frame', 'camera')
        else:
            self.wrap(job.c.AnimatedView, 'mesh_at', 'pose')
            self.wrap(job.c, '_shadow_for', 'shadow_other')
            self.wrap(job.c, '_shadow_projection', 'shadow_fit')
            self.wrap(job.c, 'camera_pass', 'camera')
            self.wrap(job.c, '_shade_rgb', 'color')
            self.wrap(job.c.medium, 'apply', 'atmosphere')

    def wrap(self, obj, name, key):
        orig = getattr(obj, name)

        def timed(*a, **kw):
            begin = clock()
            out = orig(*a, **kw)
            self.counts[key] = clock() - begin
            return out

        self.wrapped.append((obj, name, orig))
        setattr(obj, name, timed)

    def close(self):
        for obj, name, orig in self.wrapped:
            setattr(obj, name, orig)

    def row(self, elapsed):
        self.counts['frame'] = elapsed
        if 'shadow_fit' in self.counts:
            self.counts['shadow_other'] -= self.counts['shadow_fit']
        return [self.counts.get(s, 0) for s in STAGES]


def run(args):
    start = clock()
    job = Workload(args.engine, args.kit, *CASES[args.case])
    prepared = clock()
    view = job.player()
    ready = clock()
    result = job.manifest()
    result.update(trial=args.trial, load_prepare_ns=prepared-start, player_ns=ready-prepared,
                  stages=STAGES, native_sha256=sha(job.c.native._PATH),
                  engine_files={p.name: sha(p) for p in sorted(args.engine.iterdir())
                                if p.suffix in ('.c', '.py') and not p.name.startswith('test_')},
                  python=platform.python_version(), numpy=np.__version__, os=platform.platform(),
                  cpu=next(s.split(':')[-1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines()
                           if s.startswith('model name')), affinity=sorted(os.sched_getaffinity(0)),
                  env={s: os.environ.get(s) for s in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS',
                                                     'OMP_WAIT_POLICY', 'OMP_DYNAMIC')},
                  compiler=subprocess.check_output(['gcc', '--version'], text=True).splitlines()[0])
    if args.paired:
        # Three disjoint blocks of 40 interleaved poses cover the entire timeline once.
        slots = list(range(args.trial, COUNT, 3))
        warm = slots[:8]
        passes = 1
    else:
        slots = list(range(COUNT))
        warm = slots
        passes = 3
    timers = Timers(job)
    out = []
    try:
        for i in warm:
            job.draw(view, job.time(i))
        for _ in range(passes):
            for i in slots:
                t = job.time(i)
                timers.counts.clear()
                start = clock()
                job.draw(view, t)
                out.append(timers.row(clock()-start))
    finally:
        timers.close()
    result.update(peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  slots=slots, warmup=warm, passes=passes, samples_ns=out)
    key = f'{job.scene}-{job.mode}-{args.trial}'
    with (args.output/(key+'.json')).open('x') as f:
        json.dump(result, f, separators=(',', ':'), allow_nan=False)
        f.write('\n')
    ms = np.array(out)/1e6
    print(key, len(ms), np.median(ms, axis=0).round(2), 'p95',
          round(np.percentile(ms[:, 0], 95, method='higher'), 2), flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kit', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--case', type=int, required=True, choices=range(len(CASES)))
    p.add_argument('--trial', type=int, required=True, choices=range(3))
    p.add_argument('--engine', type=Path, default=ROOT)
    p.add_argument('--paired', action='store_true')
    run(p.parse_args())
