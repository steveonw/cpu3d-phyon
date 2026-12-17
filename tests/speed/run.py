"""Drive isolated Step 09 runs. Never run two timed processes together."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from workload import CASES

HERE = Path(__file__).resolve().parent


def run(args):
    env = dict(os.environ, OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='8',
               OMP_WAIT_POLICY='PASSIVE', OMP_DYNAMIC='FALSE')

    def child(script, case, out, *options):
        subprocess.run([sys.executable, HERE/script, args.kit, args.output/out, '--case',
                        str(case), *options], env=env, check=True)

    if args.phase in ('all', 'check'):
        for name, options in [('ref', ['--engine', args.baseline]),
                              ('after', ['--compare', args.output/'ref'])]:
            (args.output/name).mkdir(parents=True)
            for i in range(len(CASES)):
                child('check.py', i, name, *options)

    if args.phase in ('all', 'pairs'):
        for name in ('control', 'pairs'):
            (args.output/name).mkdir(parents=True)
        for i in (6, 7, 12, 4, 5, 0, 1, 2, 3, 8, 10, 9, 11):
            for trial in range(3):
                order = [('control', ['--engine', args.baseline]), ('pairs', [])]
                if (i+trial) % 2:
                    order.reverse()
                for name, extra in order:
                    print(name, end=' ', flush=True)
                    child('measure.py', i, name, '--trial', str(trial), '--paired', *extra)

    if args.phase in ('all', 'matrix'):
        (args.output/'measure').mkdir(parents=True)
        for trial in range(3):
            for i in (0, 1, 2, 3, 4, 5, 8, 10, 9, 11, 6, 7, 12):
                child('measure.py', i, 'measure', '--trial', str(trial))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kit', type=Path)
    p.add_argument('baseline', type=Path)
    p.add_argument('output', type=Path)
    p.add_argument('--phase', choices=['all', 'check', 'pairs', 'matrix'], default='all')
    run(p.parse_args())
