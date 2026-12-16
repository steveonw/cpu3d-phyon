"""Compare only the shade symbol so everything else is identical across A/B."""
import ctypes as ct
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import statistics
import subprocess
import sys
from time import perf_counter_ns

import numpy as np

stock, variant = map(lambda p: Path(p).resolve(), sys.argv[1:3])
reverse = sys.argv[3:] == ['reverse']
sys.path.insert(0, str(stock))
import cpu3d
import native_backend as nb

doc = json.loads((stock / 'chess.json').read_text())
view = cpu3d.StaticView(doc, 768, 512, shadows=True, backend='native')
cams = [dict(doc['camera'], yaw=doc['camera']['yaw'] + i*10) for i in range(36)]
lib = ct.CDLL(str(variant / nb._PATH.name))
lib.shade.argtypes = nb._LIB.shade.argtypes
lib.shade.restype = None
symbols = {'stock': nb._LIB.shade, 'cache': lib.shade}
n = int(os.environ['OMP_NUM_THREADS'])
if n != nb.threads():
    raise RuntimeError(f'Requested {n}, detected limit {nb.threads()}')
def digest(file):
    return sha256(file.read_bytes()).hexdigest()
def summary(times):
    ordered = sorted(times)
    return {'median_ms': round(statistics.median(times), 5),
            'p95_ms': round(ordered[(95*len(times)+99)//100-1], 5)}
def paired_summary(name):
    values = [r[name]['median_ms'] for r in runs]
    return {'median_of_laps_ms':round(statistics.median(values),5),
            'pooled':summary([v for r in runs for v in r[name]['frames_ms']])}
runs = []
for lap in range(-1, 8):
    times = {name: [] for name in symbols}
    for i, cam in enumerate(cams):
        images = []
        for name in (('stock','cache') if (lap+i+int(reverse))%2 == 0 else ('cache','stock')):
            nb._LIB.shade = symbols[name]
            t = perf_counter_ns()
            frame = view.frame(cam)
            times[name].append((perf_counter_ns()-t)/1e6)
            images.append(frame.tobytes())
        if images[0] != images[1]:
            raise RuntimeError(f'Changed RGB on lap {lap}, view {i}')
    if lap >= 0:
        runs.append({key:dict(**summary(vals),frames_ms=vals) for key,vals in times.items()})
        print(lap, runs[-1]['stock']['median_ms'],runs[-1]['cache']['median_ms'],file=sys.stderr,flush=True)
report = {'source':'16b745eebc93b6066a2a15cc8fc8daf006a4550f',
          'workers_configured':n, 'workers_limit':nb.threads(), 'python':platform.python_version(),
          'gcc':subprocess.check_output(['gcc','-dumpfullversion'],text=True).strip(), 'numpy':np.__version__,
          'cpu': next((s.split(':')[-1].strip() for s in Path('/proc/cpuinfo').read_text().splitlines() if s.startswith('model name')), 'unknown'),
          'sha256':{k:{f:digest(d/f) for f in ('render_cpu.c',nb._PATH.name,'build_native.py')}
                    for k,d in [('stock',stock),('cache',variant)]},
          'scene':'Chess static shaded, shadows reused, 768 x 512, 36 poses',
          'measured_pairs':288, 'warmup_pairs':36, 'changed_rgb_frames':0,
          'stock':paired_summary('stock'),'cache':paired_summary('cache'),
          'cache_faster_laps':sum(r['stock']['median_ms']>r['cache']['median_ms'] for r in runs),
          'laps':runs}
report['reverse_pair_order'] = reverse
print(json.dumps(report,indent=2))
