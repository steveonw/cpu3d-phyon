"""Time complete fresh-process Kai jobs. Run with the installed package's Python."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
from statistics import median
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image

HERE = Path(__file__).resolve().parent


def timed(cmd, env, cwd, target, expected):
    target.unlink(missing_ok=True)
    start = perf_counter()
    subprocess.run(cmd, env=env, cwd=cwd, check=True, stdout=subprocess.DEVNULL)
    elapsed = perf_counter()-start
    with Image.open(target) as im:
        if im.mode != "RGBA" or im.size != (640, 640) or sha256(im.tobytes()).hexdigest() != expected:
            raise AssertionError(f"Image mismatch in {cmd}")
    return elapsed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("old_engine", "old_kit", "kit", "upstream"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    kit = args.kit.resolve()
    model = kit/"results/round2/kai_r2_final.obj.gz"
    node = shutil.which("node")
    if not node:
        parser.error("The optional Node reference is needed for this comparison")
    python = sys.executable
    result = dict(python=platform.python_version(), node=subprocess.check_output(
        [node, "-v"], text=True).strip(), shot="R2-10", size=[640, 640], workers=8,
        rgba_sha256="7c959a9630294f80fc233b39e27610458a0ca645dee30d6fc5a7489af4d2ec13",
        trials={}, median_seconds={})
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        common = dict(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="8", OMP_DYNAMIC="FALSE",
                      OMP_WAIT_POLICY="PASSIVE", PATH=str(work))
        old_env = dict(common, CPU3D_PYTHON=str(args.old_engine.resolve()))
        ref_env = dict(common, CPU3D=str(args.upstream.resolve()), PATH=str(Path(node).parent))
        # Use one identical JSON file for all three fresh-process renderers.
        replay = work/"replay"
        archive = work/"archive"
        generate = [python, str(kit/"kit/r2_shots.py"), str(model), str(archive), "10"]
        timed(generate, common, work, archive/"R2-10.png", result["rgba_sha256"])
        shutil.copytree(archive, replay)
        job = replay/"job.json"
        details = json.loads(job.read_text())
        details.update(out=str(replay), model=str(replay/"model.json"))
        job.write_text(json.dumps(details))
        def run_job(base):
            return [python, str(base.resolve()/"kit/render.py"), "round2", str(job)]
        old_generate = generate.copy()
        old_generate[1] = str(args.old_kit.resolve()/"kit/r2_shots.py")
        cases = {
            "json": [("previous", run_job(args.old_kit)+["--renderer", "python"], old_env),
                     ("installed", run_job(kit), common),
                     ("node", run_job(kit)+["--renderer", "node"], ref_env)],
            "archive": [("previous", old_generate+["--renderer", "python"], old_env),
                        ("installed", generate, common)]}
        for mode, commands in cases.items():
            output = (replay if mode == "json" else archive)/"R2-10.png"
            samples = result["trials"][mode] = {key: [] for key, _, _ in commands}
            for i in range(-1, 6):
                order = commands if i % 2 == 0 else list(reversed(commands))
                for key, cmd, env in order:
                    elapsed = timed(cmd, env, work, output, result["rgba_sha256"])
                    if i >= 0:
                        samples[key].append(elapsed)
            result["median_seconds"][mode] = {key: median(vals) for key, vals in samples.items()}
            print(mode, result["median_seconds"][mode], flush=True)
    args.output.write_text(json.dumps(result, indent=2)+"\n")


if __name__ == "__main__":
    main()
