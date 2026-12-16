"""Time the ordinary and optional ID paths. Pass a built Step 02 checkout for comparison."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess
import sys
from time import perf_counter_ns


def worker(repo, capture):
    sys.path.insert(0, str(repo))
    import cpu3d
    from preview import Preview

    n = int(os.environ["OMP_NUM_THREADS"])
    if cpu3d.native.threads() != n:
        raise RuntimeError(f"Expected a native build with a worker limit of {n}")
    doc = json.loads((repo / "chess.json").read_text())
    cameras = [dict(doc["camera"], yaw=doc["camera"]["yaw"] + 10*i) for i in range(36)]
    views = {"preview": Preview(doc)}
    if n == 8:
        views["shaded"] = cpu3d.StaticView(doc, backend="native")
    result = {}
    for name, view in views.items():
        draw = view.frame_with_ids if capture else view.frame
        samples = []
        for lap in range(4):
            for cam in cameras:
                t = perf_counter_ns()
                draw(cam)
                if lap:
                    samples.append((perf_counter_ns()-t)/1e6)
        result[name] = [round(median(samples), 3), round(sorted(samples)[102], 3)]
    print(json.dumps(result))


def compare(baseline):
    current = Path(__file__).resolve().parents[1]
    runs = {}
    for n in (1, 8):
        env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_DYNAMIC="FALSE", OMP_NUM_THREADS=str(n))
        order = ["before", "after", "capture"]
        for i in range(3):
            for key in order[i:] + order[:i]:
                repo = baseline if key == "before" else current
                command = [sys.executable, __file__, str(repo), "--worker"]
                if key == "capture":
                    command.append("--capture")
                row = json.loads(subprocess.check_output(command, env=env, text=True))
                for mode, pair in row.items():
                    runs.setdefault(f"{mode}_{n}", {}).setdefault(key, []).append(pair)
    hashes = {}
    for label, path in (("before", baseline), ("after", current)):
        hashes[label] = {p.name: sha256(p.read_bytes()).hexdigest()
                         for p in sorted(path.glob("_cpu3d.*")) if p.suffix in (".so", ".dll", ".dylib")}
    return dict(system=f"{platform.system()} {platform.machine()}, Python {platform.python_version()}",
                binary_sha256=hashes, scene="Static Chess, 768x512, shaded reuses shadows",
                sample="One warmup lap, then 3 x 36 frames. Each pair is [median_ms, p95_ms].",
                order="Rotate before, after, capture left by one per run. Capture excludes report and ID expansion.",
                runs=runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checkout", type=Path, help="Path to the built baseline")
    parser.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--capture", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        worker(args.checkout.resolve(), args.capture)
    else:
        print(json.dumps(compare(args.checkout.resolve()), indent=2))
