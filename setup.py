"""Build a platform wheel with the same ctypes library as build_native.py."""
from pathlib import Path
import runpy

from setuptools import Extension, setup
from setuptools.command.build_ext import build_ext
from setuptools.command.build_py import build_py

native = runpy.run_path(str(Path(__file__).with_name("build_native.py")))
MODULES = set("""
__init__ __main__ animated_mesh atmosphere clipping cpu3d dataset framing keyframes kit_render
native_backend orbit_update preview procedural scene_records shadow_cache shadow_tracking textures validation
""".split())


class EngineModules(build_py):
    def find_package_modules(self, package, package_dir):
        return [row for row in super().find_package_modules(package, package_dir)
                if row[1] in MODULES]


class NativeLibrary(build_ext):
    def get_ext_filename(self, fullname):
        # ctypes loads a plain shared library, without CPython's extension suffix.
        return str(Path(*fullname.split("."))) + native["EXT"]

    def build_extension(self, ext):
        dest = Path(self.get_ext_fullpath(ext.name)).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        native["compile_library"](dest, fallback=True)


setup(cmdclass={"build_py": EngineModules, "build_ext": NativeLibrary},
      ext_modules=[Extension("cpu3d._cpu3d", native["SOURCES"])])
