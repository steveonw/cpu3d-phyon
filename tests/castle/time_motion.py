"""Step 05D. Compare refreshing moving preview blocks with repacking the scene."""
import json
import os
import platform
from time import perf_counter_ns

import numpy as np

from check_motion import HERE, SIZE, TIMES, Preview, cpu3d


def summary(trials):
    result = {}
    for mode in ("seek", "repack"):
        rows = [np.asarray(trial[mode])/1e6 for trial in trials]
        result[mode] = dict(median_ms=round(float(np.median([np.median(r) for r in rows])), 4),
                            worst_p95_ms=round(max(float(np.percentile(r, 95)) for r in rows), 4))
    return result


def main():
    base = cpu3d.prepare(json.loads((HERE.parents[1]/"castle.json").read_text()))
    player = Preview(base, *SIZE)
    for t in TIMES[:120]:
        fresh = Preview(base, *SIZE, time=t)
        np.testing.assert_array_equal(player.frame(time=t), fresh.frame())
        np.testing.assert_array_equal(player.depth, fresh.depth)
    trials = []
    for trial in range(3):
        row = dict(seek=[], repack=[])
        for lap in range(4):
            for i, t in enumerate(TIMES[:120]):
                order = ("seek", "repack") if (i + trial + lap) % 2 else ("repack", "seek")
                for mode in order:
                    start = perf_counter_ns()
                    if mode == "seek":
                        player.frame(time=t)
                    else:
                        Preview(base, *SIZE, time=t).frame()
                    elapsed = perf_counter_ns()-start
                    if lap:
                        row[mode].append(elapsed)
        trials.append(row)
    print(json.dumps(dict(python=platform.python_version(), numpy=np.__version__,
                          platform=platform.machine(), workers=cpu3d.native.threads(),
                          openblas_threads=os.environ.get("OPENBLAS_NUM_THREADS"),
                          size=list(SIZE), warmup_cycles=1, measured_cycles=3,
                          samples_per_cycle=120, summary=summary(trials), ns=trials), indent=2))


if __name__ == "__main__":
    main()
