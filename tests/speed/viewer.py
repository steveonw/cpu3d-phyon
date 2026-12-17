"""Generate a portable, offline Step 09 timing viewer from the checked measurements."""
import argparse
import gzip
import json
from pathlib import Path

from speed_report import load, summarize, equal


def build(folder, dest):
    samples = json.loads(gzip.decompress((folder/'samples.json.gz').read_bytes()))
    summary = summarize(samples)
    equal(summary, load(folder/'summary.json'), 'Saved summaries no longer agree')
    paths = load(folder/'paths.json')
    for k, v in summary.items():
        scene = k.rsplit('-', 1)[0]
        v['duration'] = paths['kai' if scene.startswith('kai-') else scene]['duration']
        for key in ('pairs', 'control'):
            slots = [None]*120
            for trial in samples[k][key]:
                for i, values in zip(trial['slots'], trial['samples_ns'], strict=True):
                    slots[i] = round(values[0]/1e6, 4)
            if None in slots:
                raise ValueError('Missing comparison')
            v[key] = slots
        v['runs'] = [[round(row[0]/1e6, 4) for row in trial['samples_ns']]
                     for trial in samples[k]['measure']]
    template = Path(__file__).with_name('viewer.html').read_text(encoding='utf-8')
    with dest.open('x', encoding='utf-8') as f:
        f.write(template.replace('__RESULTS__', json.dumps(summary, allow_nan=False)))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    build(args.folder, args.output)
