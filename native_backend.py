"""Typed NumPy interface to the optional C backend."""
import ctypes as ct
import os
from pathlib import Path
import sys

import numpy as np

if __package__:
    from .scene_records import FLAT, TWO_SIDED
else:
    from scene_records import FLAT, TWO_SIDED


_EXT = ".dll" if os.name == "nt" else ".dylib" if sys.platform == "darwin" else ".so"
_PATH = Path(__file__).resolve().with_name("_cpu3d" + _EXT)
_LIB = None
_ERROR = "Run python build_native.py first."
try:
    if _PATH.is_file():
        _LIB = ct.CDLL(str(_PATH))
except OSError as exc:
    _ERROR = f"Could not load {_PATH.name}. Try rebuilding. {exc}"
if _LIB and not (hasattr(_LIB, "raster_camera") and hasattr(_LIB, "preview_v6")
                 and hasattr(_LIB, "preview_projected_v5")):
    _LIB = None
    _ERROR = "Outdated native renderer. Run python build_native.py and restart Python."


def pointer(dtype):
    return np.ctypeslib.ndpointer(dtype=dtype, flags=("C_CONTIGUOUS", "ALIGNED"))


_D, _I, _J = pointer(np.float64), pointer(np.int64), pointer(np.int32)
if _LIB:
    _LIB.thread_count.argtypes = []
    _LIB.thread_count.restype = ct.c_int
    _LIB.raster.argtypes = [ct.c_int] * 3 + [_I, _I, _D, _D, _J]
    _LIB.raster.restype = None
    _LIB.raster_camera.argtypes = [ct.c_int] * 3 + [_I, _I, _D, pointer(np.float32), _J]
    _LIB.raster_camera.restype = None
    if hasattr(_LIB, "raster_modes_v1"):
        _LIB.raster_modes_v1.argtypes = _LIB.raster_camera.argtypes + [pointer(np.uint8), ct.c_int]
        _LIB.raster_modes_v1.restype = None
    if hasattr(_LIB, "raster_ortho_v1"):
        _LIB.raster_ortho_v1.argtypes = _LIB.raster_camera.argtypes
        _LIB.raster_ortho_v1.restype = None


def threads():
    return _LIB.thread_count() if _LIB else 0


def resolve(backend):
    if backend == "auto":
        return "native" if _LIB else "numpy"
    if backend not in ("native", "hybrid", "numpy"):
        raise ValueError(f"Unknown backend {backend}")
    if backend != "numpy" and not _LIB:
        raise RuntimeError(_ERROR)
    return backend


def _array(a, shape, dtype=np.float64):
    a = np.require(a, dtype=dtype, requirements=["C", "A"])
    if a.shape != shape:
        raise ValueError(f"Expected array of shape {shape}, got {a.shape}")
    return a


def _indices(a, shape, upper, dtype=np.int64):
    arr = _array(a, shape, dtype)
    if arr.size and (arr.min() < 0 or arr.max() >= upper):
        raise ValueError("Out-of-range mesh index")
    return arr


def validate_size(w, h):
    if not all(isinstance(v, (int, np.integer)) and 1 <= v <= 16384 for v in (w, h)):
        raise ValueError("Raster dimensions must be integers in 1..16384")


def orient(grid, faces, shadow, modes):
    """Normalize marked triangles after snapping, without changing winner indices.

    Both low-level depth kernels accept clockwise input. Keep corner zero fixed
    and preserve the submitted order, including degenerate and clipped pieces.
    """
    if shadow:
        selected = slice(None)
    elif modes is not None and np.any(modes & TWO_SIDED):
        selected = np.flatnonzero(modes & TWO_SIDED)
    else:
        return faces
    a, b, c = grid[faces[selected]].transpose(1, 0, 2)
    u, v = b-a, c-a
    back = u[:, 0]*v[:, 1] > u[:, 1]*v[:, 0]
    if not back.any():
        return faces
    flip = back if shadow else selected[back]
    out = faces.copy()
    out[flip, 1:] = faces[flip, 1:][:, ::-1]
    return out


def raster(grid, z, faces, w, h, *, shadow=False, modes=None, ortho=False):
    validate_size(w, h)
    if len(faces) >= 2**29:
        raise ValueError("Invalid face count")
    grid = _array(grid, (len(z), 2), np.int64)
    if grid.size and (grid.min() < -10**8 or grid.max() > 10**8):
        raise ValueError("Projected coordinates out of range")
    faces = _indices(faces, (len(faces), 3), len(z))
    if modes is not None:
        modes = _array(modes, (len(faces),), np.uint8)
    fused = not shadow and modes is not None and hasattr(_LIB, "raster_modes_v1")
    if not shadow and not fused:
        faces = orient(grid, faces, shadow, modes)
    z = _array(z, (len(grid),))
    depth = np.empty(w*h, dtype=np.float64 if shadow else np.float32)
    winner = np.empty(w*h, dtype=np.int32)
    draw = _LIB.raster if shadow else _LIB.raster_camera
    if ortho:
        if shadow:
            raise ValueError("Orthographic camera and shadow passes are distinct")
        if not hasattr(_LIB, "raster_ortho_v1"):
            raise RuntimeError("Rebuild the native library for orthographic rendering")
        draw = _LIB.raster_ortho_v1
    if fused:
        _LIB.raster_modes_v1(w, h, len(faces), faces, grid, z, depth, winner, modes, int(ortho))
    else:
        draw(w, h, len(faces), faces, grid, z, depth, winner)
    return grid, depth, winner


class _Texture(ct.Structure):
    _fields_ = [("pixels", ct.c_void_p), ("width", ct.c_int), ("height", ct.c_int),
                ("mode", ct.c_int), ("thin", ct.c_int), ("ru", ct.c_double),
                ("rv", ct.c_double), ("big", ct.c_double), ("lo", ct.c_double*3),
                ("inverse", ct.c_double*3), ("center", ct.c_double*3),
                ("columns", ct.c_double*9)]


def _texture_table(count, maps):
    """The caller keeps the original arrays alive throughout the synchronous draw."""
    table = (_Texture*count)()
    for row, (mapping, model) in maps.items():
        pixels = mapping.image
        if (not 0 <= row < count or pixels.ndim != 3 or pixels.shape[2] != 3
                or pixels.dtype != np.uint8 or not pixels.flags.c_contiguous
                or not 0 < pixels.size <= 3*16_777_216):
            raise ValueError("Expected a packed RGB texture and valid material index")
        item = table[row]
        item.pixels = pixels.ctypes.data
        item.height, item.width = pixels.shape[:2]
        item.mode = ("planar", "box", "cylinder", "sphere").index(mapping.mode)
        item.thin, item.big = mapping.thin, mapping.big
        item.ru, item.rv = mapping.repeat
        item.lo[:], item.inverse[:], item.center[:] = mapping.minimum, mapping.inverse, mapping.center
        if model is not None:
            item.columns[:] = model.T.ravel()
    return table


if _LIB:
    _U = pointer(np.uint8)
    _LIB.shade.argtypes = [ct.c_int, ct.c_int, _I, _I, _D, _J, _D, _D, _I, _D, _D,
                           ct.c_int, _D, ct.c_int, ct.c_int, _D, _D, _U, _D, _D, _U, _U]
    _LIB.shade.restype = None
    if hasattr(_LIB, "shade_colors_v1"):
        _LIB.shade_colors_v1.argtypes = _LIB.shade.argtypes + [_D]
        _LIB.shade_colors_v1.restype = None
    if hasattr(_LIB, "shade_textures_v1"):
        _LIB.shade_textures_v1.argtypes = _LIB.shade.argtypes + [ct.c_void_p, _D, ct.POINTER(_Texture)]
        _LIB.shade_textures_v1.restype = None
    if hasattr(_LIB, "shade_camera_v2"):
        _LIB.shade_camera_v2.argtypes = _LIB.shade_textures_v1.argtypes + [ct.c_void_p, ct.c_int]
        _LIB.shade_camera_v2.restype = None


def shade(mesh, width, height, eye, inv, grid, winner, lights, studio, shadow, gradient, fog, textures=None,
          parallel=None, unlit=False):
    validate_size(width, height)
    v, faces, normals, ids, materials = mesh
    n, nf = len(v), len(faces)
    v = _array(v, (n, 3))
    normals = _array(normals, (n, 3))
    faces = _indices(faces, (nf, 3), n)
    ids = _indices(ids, (nf,), len(materials))
    modes = getattr(mesh, "modes", None)
    modes = np.zeros(nf, "u1") if modes is None else _array(modes, (nf,), "u1")
    flat = (_array(mesh.flat_normals, (nf, 3)) if np.any(modes & FLAT)
            else np.empty((0, 3)))
    m = _array(materials, (len(materials), 6)).copy()
    m[:, :3] **= 2.2
    eye = _array(eye, (3,))
    grid = _array(grid, (n, 2), np.int64)
    inv = _array(inv, (n,))
    winner = _array(winner, (width*height,), np.int32)
    if winner.min() < -1 or winner.max() >= nf:
        raise ValueError("Out-of-range face index")
    lights = _array(lights, (len(lights), 6))
    if shadow is None:
        size = 0
        params = depths = np.zeros(1)
    else:
        matrix, center, scale, depths, size = shadow
        params = _array(np.r_[matrix.T.ravel(), center, scale], (12,))
        depths = _array(depths, (size*size,))
    fog = _array(fog, (5,))
    sky = _array(np.rint(gradient*255), (height, 3), np.uint8)
    rgb = np.empty((height, width, 3), dtype=np.uint8)
    args = (width, height, faces, grid, inv, winner, v, normals, ids, m, eye,
            len(lights), lights, int(studio), size, params, depths, modes, flat, fog, sky, rgb)
    colors = getattr(mesh, "colors", None)
    if parallel is not None or unlit:
        back = None if parallel is None else _array(parallel, (3,))
        local, table = v, None
        if textures is not None:
            local = _array(textures[0], (n, 3))
            table = _texture_table(len(materials), textures[1])
        values = None if colors is None else _array(colors, (n, 3))
        _LIB.shade_camera_v2(*args, None if values is None else values.ctypes.data, local, table,
                             None if back is None else back.ctypes.data, int(unlit))
    elif textures is not None:
        local, maps = textures
        table = _texture_table(len(materials), maps)
        values = None if colors is None else _array(colors, (n, 3))
        _LIB.shade_textures_v1(*args, None if values is None else values.ctypes.data,
                               _array(local, (n, 3)), table)
    elif colors is None:
        _LIB.shade(*args)
    else:
        _LIB.shade_colors_v1(*args, _array(colors, (n, 3)))
    return rgb
