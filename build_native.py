"""Build the optional CPU backend once. Run from a trusted source directory."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


def main():
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--dynamic-shading", action="store_true",
                      help="Let OpenMP workers claim two shader rows at a time")
    mode.add_argument("--serial", action="store_true", help="Build without OpenMP")
    p.add_argument("--cc", default=os.getenv("CC") or shutil.which("gcc") or "cc")
    args = p.parse_args()
    here = Path(__file__).resolve().parent
    ext = ".dll" if os.name == "nt" else ".dylib" if sys.platform == "darwin" else ".so"
    dst = here / ("_cpu3d" + ext)
    flags = ["-std=c11", "-O3", "-ffp-contract=off", "-fno-math-errno", "-Wall", "-Wextra"]
    flags += ["-dynamiclib" if sys.platform == "darwin" else "-shared"]
    if os.name != "nt":
        flags.append("-fPIC")
    if not args.serial:
        flags.append("-fopenmp")
    if args.dynamic_shading:
        flags.append("-DCPU3D_DYNAMIC_SHADING")
    with TemporaryDirectory(dir=here) as tmp:
        out = Path(tmp) / dst.name
        try:
            subprocess.run([args.cc, *flags, str(here / "render_cpu.c"),
                            str(here / "orbit_update.c"), str(here / "atmosphere.c"), "-lm", "-o", str(out)],
                           check=True)
        except FileNotFoundError:
            p.error("A C compiler is required for acceleration. Use GCC or run the NumPy version.")
        except subprocess.CalledProcessError:
            p.error("Build failed. Try --serial if this compiler lacks OpenMP.")
        os.replace(out, dst)
    label = "one thread" if args.serial else "OpenMP"
    if args.dynamic_shading:
        label += " and dynamic pixel shading"
    print("Built", dst.name, "with", label)


if __name__ == "__main__":
    main()
