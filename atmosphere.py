"""Water and haze after shading. Adapted from alparn/cpu3d lighting.js (LICENSE-cpu3d)."""
import ctypes as ct
import math

import numpy as np

if __package__:
    from . import native_backend as native
    from . import validation
else:
    import native_backend as native
    import validation

MODES = ("off", "economy", "balanced", "high", "reference")
_angle = np.arange(512)*math.tau/512
_TABLES = np.r_[np.sin(_angle), np.cos(_angle), np.exp(-np.arange(1024)/64)]
_TABLES.flags.writeable = False
if hasattr(native._LIB, "atmosphere_v1"):
    _f = native.pointer(np.float32)
    native._LIB.atmosphere_v1.argtypes = [ct.c_int]*5 + [
        native._D, _f, _f, _f, native._D, native._D, native.pointer(np.uint8)]
    native._LIB.atmosphere_v1.restype = ct.c_int


def quality(mode):
    if not isinstance(mode, str) or mode not in MODES:
        raise ValueError("atmosphere must be one of " + ", ".join(MODES))
    return mode


def apply(image, depth, view, env, shadow, time, mode, backend):
    """Use the same perspective and shadow buffers as the shaded draw."""
    env = validation.environment(env)
    a = env.get("atmosphere")
    if quality(mode) == "off" or a is None or a["density"] == 0:
        return image
    h, w = image.shape[:2]
    eye, right, up, back = view[:12].reshape(4, 3)
    tangent = h*8/view[12]
    col = (((np.arange(w)+.5)/w*2-1)*(tangent*(w/h))).astype("f4")
    row = ((1-(np.arange(h)+.5)/h*2)*tangent).astype("f4")
    light = env["light"]["direction"]
    light = np.array(light, float)/(math.hypot(*light) or 1.)
    projection = np.zeros(9)
    sm = None
    if shadow is not None and mode != "economy" and a["rays"]:
        matrix, center, scale, buf, size = getattr(shadow, "projection", shadow)
        # The raster's screen Y axis points down. The shadow map's second
        # basis vector points up. Reflect both axis and origin together.
        half = size/(2*scale)
        projection = np.r_[matrix[:, 0], -matrix[:, 1], center[0]-half, -center[1]-half, scale]
        sm = buf.reshape(size, size)
    colors = [int(c[i:i+2], 16)/255 for c in (a["color"], a["rayColor"]) for i in (1, 3, 5)]
    params = np.r_[eye, right, up, -back, light, projection, colors, a["density"],
                   a["rays"], a["scale"], a["speed"], a["far"], time, 0.]
    return composite(image, depth.reshape(h, w), col, row, sm, params, mode, backend)


def composite(rgb, depth, col, row, shadow, params, mode, backend, *, steps=10):
    """Checked buffer interface. The six-step path is for temporal reference probes."""
    mode = quality(mode)
    backend = native.resolve(backend)
    if type(steps) is not int or steps not in (6, 10):
        raise ValueError("expected six or ten steps")
    h, w = len(row), len(col)
    native.validate_size(w, h)
    out = native._array(rgb, (h, w, 3), np.uint8).copy()
    if mode == "off":
        return out
    z = native._array(depth, (h, w), np.float32)
    col = native._array(col, (w,), np.float32)
    row = native._array(row, (h,), np.float32)
    p = native._array(params, (37,))
    # See atmosphere.c for the shared parameter layout.
    if not (np.isfinite(p).all() and np.isfinite(col).all() and np.isfinite(row).all()
            and np.isfinite(z).all() and z.min() >= 0 and abs(p[:3]).max() <= 1e12
            and abs(p[3:15]).max() <= 1.01 and p[24:30].min() >= 0 and p[24:30].max() <= 1
            and 0 <= p[30] <= 20 and 0 <= p[31] <= 4 and .01 <= p[32] <= 1e4
            and abs(p[33]) <= 100 and .1 <= p[34] <= 1e5 and 0 <= p[36] <= 63
            and abs(float(p[33])*float(p[35])) <= 1e12):
        raise ValueError("invalid atmosphere buffers or extreme eye position or phase")
    size = 0
    sm = np.empty(0)
    if shadow is not None:
        size = len(shadow)
        native.validate_size(size, size)
        sm = native._array(shadow, (size, size))
        if p[23] <= 0 or np.isnan(sm).any() or np.isposinf(sm).any():
            raise ValueError("invalid shadow projection")
    if backend == "native" and hasattr(native._LIB, "atmosphere_v1"):
        if native._LIB.atmosphere_v1(MODES.index(mode), w, h, size, steps,
                                     p, col, row, z, sm, _TABLES, out):
            raise ValueError("invalid atmosphere inputs")
    else:
        _numpy(out, z, col.astype(float), row.astype(float), sm, p, mode, steps)
    return out


def _lattice(x, y, z):
    # Multiplication on uint32 arrays reproduces JS Math.imul wraparound.
    h = (x.astype("u4")*73856093 ^ y.astype("u4")*19349663 ^ ((int(z)*83492791) & 0xffffffff))
    h = (h ^ (h >> 15))*2246822519
    return (h ^ (h >> 13)).astype(float)/2147483648-1


def _mix(a, b, t):
    return a+(b-a)*t


def _smooth(x):
    return x*x*(3-2*x)


def _pattern(x, y, t):
    a, b, c = np.floor(x).astype("i8"), np.floor(y).astype("i8"), math.floor(t*.4)
    u, v = _smooth(x-a), _smooth(y-b)

    def plane(z):
        lo = _mix(_lattice(a, b, z), _lattice(a+1, b, z), u)
        hi = _mix(_lattice(a, b+1, z), _lattice(a+1, b+1, z), u)
        return _mix(lo, hi, v)

    noise = _mix(plane(c), plane(c+1), _smooth(t*.4-c))
    return noise*.8+np.sin((x-t)*2.3-t*1.3+(y/.6)*.7)*.1


def _numpy(out, z, col, row, sm, p, mode, steps):
    """Bound temporary memory by processing an even number of rows per batch."""
    h, w = z.shape
    eye, right, up, forward, light, sr, su = p[:21].reshape(7, 3)
    lx, ly, lz = light
    norm = math.hypot(lx, lz) or 1
    bx, bz = -lz/norm, lx/norm
    cx, cy, cz = ly*bz, lz*bx-lx*bz, -ly*bx
    dens, inv, far, t = p[30]/10, 1/p[32], p[34], p[33]*p[35]
    k = 0 if mode == "economy" else p[31]*dens*1.4
    shift = p[36]*5.588238
    # Balanced uses eight sample points per cell. At extreme scales use the
    # direct function instead of allocating an unbounded light texture.
    pattern = None
    r = far*inv
    if mode == "balanced" and k and r <= 64:
        x0 = math.floor((eye[0]*bx+eye[2]*bz)*inv+t-r)-1
        y0 = math.floor((eye[0]*cx+eye[1]*cy+eye[2]*cz)*inv*.6-.6*r)-1
        xg = x0+np.arange((math.ceil(2*r)+4)*8)/8
        yg = y0+np.arange((math.ceil(1.2*r)+4)*8)/8
        pattern = _pattern(xg[None, :], yg[:, None], t).astype("f4").astype(float)

    def beam(x, y):
        if pattern is None:
            return _pattern(x, y, t)
        x, y = (x-x0)*8, (y-y0)*8
        if x.min() < 0 or y.min() < 0 or x.max() >= len(xg)-1 or y.max() >= len(yg)-1:
            return _pattern(x/8+x0, y/8+y0, t)
        i, j = x.astype(int), y.astype(int)
        return _mix(_mix(pattern[j, i], pattern[j, i+1], x-i),
                    _mix(pattern[j+1, i], pattern[j+1, i+1], x-i), y-j)

    def pairs(a):
        return (a[::2]+a[np.minimum(np.arange(0, len(a), 2)+1, len(a)-1)])*.5

    stride = max(2, 2*(32768//w))
    for start in range(0, h, stride):
        end = min(start+stride, h)
        rows = row[start:end]
        depth = z[start:end]
        dist = np.full(depth.shape, far)
        np.divide(np.sqrt(col**2+rows[:, None]**2+1), depth, out=dist, where=depth>0)
        np.minimum(dist, far, out=dist)
        color = _mix(out[start:end].astype(float), p[24:27]*255,
                     (1-np.exp(-dens*dist))[:, :, None])
        if k:
            rx, ry = pairs(col), pairs(rows)[:, None]
            vl = 1/np.sqrt(rx*rx+ry*ry+1)
            direction = [(f+a*rx+b*ry)*vl for f, a, b in zip(forward, right, up)]
            dm = np.maximum.reduceat(np.maximum.reduceat(dist, np.arange(0, w, 2), axis=1),
                                     np.arange(0, end-start, 2), axis=0)
            frac = .06711056*(np.arange(dm.shape[1])+shift)
            frac = frac+.00583715*(np.arange(start, end, 2)[:, None]//2+shift)
            jitter = (52.9829189*(frac % 1)) % 1
            acc = np.zeros((steps+1, *dm.shape))
            for s in range(steps):
                us = (s+jitter)/steps
                d = dm*us*us
                x, y, zz = [a+b*d for a, b in zip(eye, direction)]
                n = beam((x*bx+zz*bz)*inv+t, (x*cx+y*cy+zz*cz)*inv*.6)
                n = np.maximum(n-.08, 0)*2.2
                if sm.size:
                    def dot(v):
                        return v[0]*x+v[1]*y+v[2]*zz
                    i = (dot(sr)-p[21])*p[23]
                    j = (dot(su)-p[22])*p[23]
                    inside = (i>=0) & (i<len(sm)) & (j>=0) & (j<len(sm))
                    n[inside] *= dot(light)[inside] >= sm[j[inside].astype(int), i[inside].astype(int)]-.05
                length = dm*(((s+1)/steps)**2-(s/steps)**2)
                acc[s+1] = acc[s]+n*np.exp(-dens*d)*length
            j, i = np.arange(end-start)[:, None]//2, np.arange(w)//2
            idx = steps*np.sqrt(dist/dm[j, i])
            s = np.minimum(idx.astype(int), steps-1)
            shaft = _mix(acc[s, j, i], acc[s+1, j, i], idx-s)*k
            color = _mix(color, p[27:30]*255, (1-np.exp(-shaft))[:, :, None])
        out[start:end] = np.clip(color, 0, 255)
