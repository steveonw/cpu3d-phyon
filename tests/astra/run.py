"""Run Step 03A in an isolated process with a private, pinned native build."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
BASE = "30e043a1d5d1c7ce833e5c359021a1539dc02296"
SOURCE = "0a03108311b427a730934eb51a62fc897c51764a398574a0874a017d60ab1095"
# The shader ABI and lighting segment are byte-identical to the Step 03 source.
CLIP_SOURCE = "8b3d995b09b1dee8c04013a19c6d3a1b19e2fe432593cd60855444319aaae5f6"
PREVIEW_SOURCE = "b4bba9422a63ea553353c02d4b4cbbacb5241a5e3efc4eb38221a06220b183c0"
# Step 05B adds face modes and source normals before the output arguments.
LIGHTING_SOURCE = "2f6111d766e7de07ca3edfde07822da2f86137d979ab6841462fde129fb5362b"
FOG_SOURCE = "ad49aeed1d41e689692cd453dbb24575777e01df1a8a3d3c34fd28227cbe4c93"
# The new optional row schedule leaves the stock shade ABI and arithmetic intact.
STATION_SOURCE = "8fcab6387eb5f274ef363a96ceffe7120454c07896c9d78a691c01beb081a932"
PLAYBACK_SOURCE = "6c6b910201af524a1395cfec6a418450318d184c27c1fe3764c570b554b62493"
MODES = ("stock", "last", "material", "table", "runs", "simd", "reuse")
FLAGS = ["-std=c11", "-O3", "-ffp-contract=off", "-fno-math-errno", "-Wall",
         "-Wextra", "-shared", "-fPIC", "-fopenmp"]


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def build(tmp):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise SystemExit("This experimental harness requires Linux x86-64 with GCC and SSE2.")
    sources = ["keyframes.py", "clipping.py", "render_cpu.c", "native_backend.py", "cpu3d.py", "scene_records.py", "validation.py", "chess.json"]
    if digest(ROOT / "render_cpu.c") != STATION_SOURCE:
        raise SystemExit("Native source changed. Review the Step 03A ABI and lighting extraction first.")
    for name in sources:
        shutil.copyfile(ROOT / name, tmp / name)
    shutil.copyfile(HERE / "kernels.c", tmp / "kernels.c")
    source = (tmp / "render_cpu.c").read_text()
    start = source.index("API void shade(")
    end = source.index(") {", start)
    signature = source[start:end].replace("API void shade(", "API int trial(")
    signature += """, int nf, const int32_t *previous,
                 const uint8_t *old_rgb, const uint8_t *keep)"""
    (tmp / "signature.inc").write_text(signature)
    # The material-only ABI wraps the color-capable kernel. The experiments
    # use no vertex colors, so retain their original material lookup.
    point = source.index("            Vec point = blend(", source.index("API void shade_colors_v1("))
    mat = source.index("            const double *m =", point)
    ambient = source.index("            double ambient =", mat)
    stop = source.index("\n        }\n    }\n}", ambient)
    (tmp / "lighting.inc").write_text(source[point:mat] + source[ambient:stop] + "\n")
    binaries = {}
    for mode in MODES:
        src = ["render_cpu.c"] if mode == "stock" else ["-D"+mode.upper(), "kernels.c"]
        out = "_cpu3d.so" if mode == "stock" else mode+".so"
        subprocess.run(["gcc", *FLAGS, *src, "-lm", "-o", out], cwd=tmp, check=True)
        binaries[mode] = digest(tmp / out)
    return dict(commit=None, renderer="step07a", source_sha256={f: digest(ROOT / f) for f in sources},
                binary_sha256=binaries, flags=FLAGS,
                gcc=subprocess.check_output(["gcc", "-dumpfullversion"], text=True).strip(),
                platform=platform.platform(), python=platform.python_version(),
                cpu=next((s.split(":", 1)[1].strip() for s in Path("/proc/cpuinfo").read_text().splitlines()
                          if s.startswith("model name")), "unknown"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New or empty results directory outside the source tree")
    parser.add_argument("--smoke", action="store_true", help="Quick correctness check without timing")
    parser.add_argument("--reverse", action="store_true", help="Reverse the timed order for an independent repeat")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        parser.error("Choose an empty output directory to preserve prior measurements")
    with TemporaryDirectory() as scratch:
        tmp = Path(scratch)
        metadata = build(tmp)
        metadata["smoke"] = args.smoke
        if args.reverse:
            metadata["reverse"] = True
        (out / "build.json").write_text(json.dumps(metadata, indent=2)+"\n")
        for workers in (1, 8):
            env = dict(os.environ, OMP_NUM_THREADS=str(workers), OMP_DYNAMIC="FALSE",
                       OPENBLAS_NUM_THREADS="1")
            subprocess.run([sys.executable, str(HERE / "bench.py"), str(tmp), str(out), str(workers)],
                           env=env, check=True)
    if not args.smoke:
        subprocess.run([sys.executable, str(HERE / "summarize.py"), str(out)], check=True)


if __name__ == "__main__":
    main()
