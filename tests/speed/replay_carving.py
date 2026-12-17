"""Repeat the camera pass on saved 08G geometry. No model fitting or depth network."""
import argparse
import json
import os
from pathlib import Path
import sys

import numpy as np

from workload import ROOT, sha


def replay(kit, trials):
    os.environ['CPU3D_PYTHON'] = str(ROOT)
    sys.path.insert(0, str((kit/'kit').resolve()))
    import r2_score as score
    records = score.cameras()
    outcome = {}
    for group in ('eight', 'paired'):
        root = trials/group
        scores = ROOT/'tests/carving/results'/(group+'-scores.json')
        measurements = json.loads(scores.read_bytes())
        for key, data in measurements.items():
            source = root/(key+'.npz')
            if sha(source) != data['sha256']:
                raise ValueError(f'Use the archived {group} {key} geometry')
            draw, params = score.triangles(score.load_geometry(source), 'native')
            if params['workers'] != 8:
                raise ValueError('Use an eight-worker native build')
            for cam, old in zip(records, data['views'], strict=True):
                name = cam['id']
                if name != old['id']:
                    raise ValueError('Camera mismatch')
                with np.load(root/('score-'+key)/(name+'.npz')) as arrays:
                    ref = score.truth(score.PACK/'depth'/(name+'.png'), cam)
                    np.testing.assert_array_equal(ref, arrays['reference'])
                    depth = draw(cam)
                    np.testing.assert_array_equal(depth, arrays['triangles'])
                    if score.measure(ref, depth) != old['triangles']:
                        raise ValueError(f'Scores changed for {key} at {name}')
            print(group, key, len(records), 'verified', flush=True)
        outcome[group] = dict(models=len(measurements), views=len(records)*len(measurements),
                              scores_sha256=sha(scores), changed_depth_pixels=0)
    return outcome


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kit', type=Path)
    p.add_argument('trials', type=Path)
    p.add_argument('output', type=Path)
    args = p.parse_args()
    result = replay(args.kit, args.trials)
    with args.output.open('x') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
