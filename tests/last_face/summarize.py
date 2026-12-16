"""Summarize the two paired series with assertions enabled."""
import json
import statistics
import sys
from pathlib import Path

if not __debug__:
    raise SystemExit("Enable assertions to check the results.")
root = Path(sys.argv[1])
def get(name):
    return json.loads((root / (name+'.json')).read_text())
out = {}
for n in (1, 8):
    laps = []
    for name in ('bench','reverse'):
        trial = get(f'{name}-{n}')
        assert trial['workers_limit'] == n
        assert trial['changed_rgb_frames'] == 0
        assert len(trial['laps']) == 8
        laps.extend(trial['laps'])
    row = {}
    for variant in ('stock','cache'):
        frames = sorted(t for lap in laps for t in lap[variant]['frames_ms'])
        assert len(frames) == 576
        row[variant] = dict(frames=len(frames),median_ms=round(statistics.median(frames),5),
                            p95_ms=frames[(len(frames)*95+99)//100-1])
    row['faster_laps_out_of_16'] = sum(r['stock']['median_ms']>r['cache']['median_ms'] for r in laps)
    row['median_paired_lap_time_reduction_pct'] = round(statistics.median(
        100*(1-r['cache']['median_ms']/r['stock']['median_ms']) for r in laps),3)
    out[str(n)] = row
print(json.dumps(out, indent=2))
