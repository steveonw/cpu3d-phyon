"""Compare five independent outputs at every time, outside the timed runs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from workload import CASES, COUNT, EXTRA, ROOT, Workload


def hashes(frame):
    image, vis, depth = frame
    faces = vis.faces
    mask = faces >= 0
    # Lossless ID plane: one-based instance codes and the typed ID table.
    ids = [obj.object_id for obj in vis.records.instances]
    table = json.dumps(ids, separators=(',', ':')).encode()
    codes = np.zeros_like(faces, dtype='<i4')
    codes[mask] = vis.records.face_instance[faces[mask]] + 1
    return [sha256(np.ascontiguousarray(a)).hexdigest() for a in
            (np.asarray(image), depth, faces, mask)] + [sha256(table+codes.tobytes()).hexdigest()]


def run(args, scene, mode):
    job = Workload(args.engine, args.kit, scene, mode)
    key = scene+'-'+mode+'.json'
    ref = json.loads((args.compare/key).read_bytes()) if args.compare else None
    data = job.manifest()
    data.update(extra=[job.time(i) for i in EXTRA], buffers=['rgb', 'inverse', 'face', 'mask', 'id'])
    if ref and any(ref[k] != v for k, v in json.loads(json.dumps(data)).items()):
        raise ValueError('Inputs changed')
    # The static Kai views have no time-varying geometry or light.
    # Both processes build a new static view and redraw every camera from scratch.
    player = job.player() if ref or job.static else None
    rows = []
    for n, i in enumerate((*range(COUNT), *EXTRA)):
        t = job.time(i)
        fresh = player is None
        frame = job.draw(job.player(t) if fresh else player, t, buffers=True, fresh=fresh)
        row = hashes(frame)
        if ref and row != ref['digests'][n]:
            names = [k for k, a, b in zip(data['buffers'], row, ref['digests'][n]) if a != b]
            raise AssertionError((key, n, t, names))
        rows.append(row)
        del frame
    data['digests'] = rows
    with (args.output/key).open('x') as f:
        json.dump(data, f, separators=(',', ':'), allow_nan=False)
        f.write('\n')
    print(key, len(rows), 'matched' if ref else 'recorded', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kit', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--engine', type=Path, default=ROOT)
    parser.add_argument('--compare', type=Path)
    parser.add_argument('--case', type=int, required=True, choices=range(len(CASES)))
    args = parser.parse_args()
    run(args, *CASES[args.case])
