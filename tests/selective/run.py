"""Compare separate OpenMP builds in fresh, alternating processes."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "4256c28789d0bc97b0a31a1aee24156a5493e85c"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step04", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new results file")
    cpu = next((s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                if s.startswith("model name")), "unknown")
    data = dict(baseline=BASE, cpu=cpu, platform=platform.platform(),
                gcc=subprocess.check_output(["gcc", "-dumpfullversion"], text=True).strip(),
                builds={}, cases={}, trials=[])
    baseline = (args.step04 / "render_cpu.c").read_bytes()
    if sha256(baseline).hexdigest() != "8b3d995b09b1dee8c04013a19c6d3a1b19e2fe432593cd60855444319aaae5f6":
        parser.error("Use an unmodified Step 04 build")
    for trial in range(4):
        pair = [("step04", args.step04), ("step04b", ROOT)]
        if trial % 2:
            pair.reverse()
        for workers in (1, 8):
            env = dict(os.environ, OMP_NUM_THREADS=str(workers), OMP_DYNAMIC="FALSE",
                       OPENBLAS_NUM_THREADS="1")
            env.pop("OMP_WAIT_POLICY", None)
            for name, checkout in pair:
                print(trial+1, workers, name, flush=True)
                raw = subprocess.check_output([sys.executable, HERE/"measure.py", checkout,
                                               str(workers)], env=env)
                run = json.loads(raw)
                rows = run.pop("rows")
                if data["builds"].setdefault(name, run) != run:
                    raise ValueError("Build changed during comparison")
                for key, row in rows.items():
                    state = {k: row.pop(k) for k in ("faces", "vertices", "checks")}
                    if data["cases"].setdefault(key, state) != state:
                        raise ValueError(f"Changed geometry, RGB, depth or IDs in {key}")
                data["trials"].append(dict(trial=trial+1, workers=workers, build=name, rows=rows))
    args.output.write_text(json.dumps(data, indent=2)+"\n")


if __name__ == "__main__":
    main()
