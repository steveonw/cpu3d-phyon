"""Build the CPU backend for a checkout or a platform wheel."""
import argparse
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
EXT = ".dll" if os.name == "nt" else ".dylib" if sys.platform == "darwin" else ".so"
SOURCES = ["render_cpu.c", "orbit_update.c", "atmosphere.c", "model_io.c"]


def compile_library(dest, *, cc=None, serial=False, dynamic=False, fallback=False):
    compiler = os.environ.get("CC")
    command = ([cc] if cc else shlex.split(compiler) if compiler else [shutil.which("gcc") or "cc"])
    flags = ["-std=c11", "-O3", "-ffp-contract=off", "-fno-math-errno", "-Wall", "-Wextra"]
    flags += ["-dynamiclib" if sys.platform == "darwin" else "-shared"]
    if os.name != "nt":
        flags.append("-fPIC")
    if dynamic:
        flags.append("-DCPU3D_DYNAMIC_SHADING")
    with TemporaryDirectory(dir=dest.parent) as tmp:
        out = Path(tmp)/dest.name
        args = [*(str(HERE/name) for name in SOURCES), "-lm", "-o", str(out)]
        try:
            omp = [] if serial else ["-fopenmp"]
            subprocess.run([*command, *flags, *omp, *args], check=True)
        except subprocess.CalledProcessError:
            if not fallback or serial or dynamic:
                raise
            print("OpenMP build failed. Trying the single-threaded CPU backend.", file=sys.stderr)
            subprocess.run([*command, *flags, *args], check=True)
            serial = True
        os.replace(out, dest)
    label = "one thread" if serial else "OpenMP"
    if dynamic:
        label += " and dynamic pixel shading"
    print("Built", dest.name, "with", label)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dynamic-shading", action="store_true",
                      help="Let OpenMP workers claim two shader rows at a time")
    mode.add_argument("--serial", action="store_true", help="Build without OpenMP")
    p.add_argument("--cc", help="Path to a GCC-compatible compiler")
    args = p.parse_args()
    try:
        compile_library(HERE/("_cpu3d"+EXT), cc=args.cc, serial=args.serial, dynamic=args.dynamic_shading)
    except FileNotFoundError:
        p.error("A C compiler is required for acceleration. Use GCC or run the NumPy version.")
    except subprocess.CalledProcessError:
        p.error("Build failed. Try --serial if this compiler lacks OpenMP.")


if __name__ == "__main__":
    main()
