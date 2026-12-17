"""Seeded terrain and displacement from alparn/cpu3d (MIT, see LICENSE-cpu3d)."""
import math
import numpy as np


_ONE = np.uint32(1)


def _lattice(x):
    base = np.floor(x)
    t = x-base
    # JS converts lattice coordinates to 32 bits only at Math.imul.
    return np.remainder(base, 4294967296.).astype("u4"), t*t*(3-2*t)


def _mix(h):
    h = (h ^ (h >> np.uint32(13))) * np.uint32(1274126177)
    return (h ^ (h >> np.uint32(16))).astype(float)


def _salt(seed, factor):
    return np.uint32((seed*factor) & 0xffffffff)


def _noise2(x, z, seed):
    i, u = _lattice(x)
    j, v = _lattice(z)

    def corner(a, b):
        h = a*np.uint32(374761393) + b*np.uint32(668265263) + _salt(seed, 1442695041)
        return _mix(h)/4294967296

    a, b = corner(i, j), corner(i+_ONE, j)
    c, d = corner(i, j+_ONE), corner(i+_ONE, j+_ONE)
    return a + (b-a)*u + (c-a)*v + (a-b-c+d)*u*v


def fbm(x, z, seed=1):
    """Five unnormalized octaves of unsigned, additive-hash value noise."""
    x, z = np.asarray(x, float), np.asarray(z, float)
    total, amp, freq = 0., .5, 1.
    with np.errstate(over="ignore"):  # intentional uint32 wrapping
        for _ in range(5):
            total = total + amp*_noise2(x*freq, z*freq, seed)
            freq *= 2.03
            amp *= .5
    return total


def noise3(x, y, z, seed=0):
    """Signed trilinear value noise. The XOR hash differs from terrain."""
    i, u = _lattice(np.asarray(x, float))
    j, v = _lattice(np.asarray(y, float))
    k, w = _lattice(np.asarray(z, float))

    def lerp(a, b, t):
        return a+(b-a)*t

    def corner(a, b, c):
        h = (a*np.uint32(374761393) ^ b*np.uint32(668265263)
             ^ c*np.uint32(1440662683) ^ _salt(seed, 2246822519))
        return _mix(h)/4294967295*2-1

    def layer(c):
        return lerp(lerp(corner(i, j, c), corner(i+_ONE, j, c), u),
                    lerp(corner(i, j+_ONE, c), corner(i+_ONE, j+_ONE, c), u), v)

    with np.errstate(over="ignore"):
        return lerp(layer(k), layer(k+_ONE), w)


def terrain(s):
    width = s.get("width", 20)
    res = s.get("resolution", 96)
    scale, water = s.get("scale", .08), s.get("waterLevel", .35)
    axis = np.arange(res+1)/res-.5
    x, z = np.meshgrid(axis*width, axis*s.get("depth", width))
    y = np.zeros_like(x)
    if water < 1:
        field = fbm(x*scale+10, z*scale+3, s.get("seed", 1))
        y = np.maximum(0, (field-water)/(1-water))*s.get("height", 4)
    vertices = np.stack((x, y, z), axis=-1).reshape(-1, 3).astype("f4").astype(float)
    a = (np.arange(res)[:, None]*(res+1)+np.arange(res)).reshape(-1, 1)
    faces = a + np.array([0, res+1, 1, 1, res+1, res+2])
    return vertices, faces.reshape(-1, 3)


def terrain_colors(v, faces, height):
    y = v[:, 1]
    t = y/height if height else np.zeros_like(y)
    ny = normals(v, faces)[:, 1]
    colors = np.column_stack((.28+.15*t, .48-.1*t, .2+.05*t))
    # Later assignments have priority, matching the reference's early returns.
    colors[ny < .72] = [.45, .42, .4]
    colors[(t > .75) & (ny > .6)] = [.94, .95, .97]
    colors[t < .06] = [.74, .68, .48]
    colors[y < .001] = [.15, .33, .52]
    return colors.astype("f4").astype(float)


def _unit(n):
    length = np.linalg.norm(n, axis=1, keepdims=True)
    return n/np.where(length == 0, 1., length)


def seam_groups(vertices):
    """Keep only duplicate positions. Don't merge or reorder vertices or faces."""
    keys = np.floor(vertices*1e5+.5)
    _, inverse, counts = np.unique(keys, axis=0, return_inverse=True, return_counts=True)
    inverse = inverse.reshape(-1)
    rows = np.flatnonzero(counts[inverse] > 1)
    _, group = np.unique(inverse[rows], return_inverse=True)
    rows.flags.writeable = group.flags.writeable = False
    return rows, group


def weld(n, groups):
    rows, group = groups
    if len(rows):
        sums = np.zeros((group.max()+1, 3))
        np.add.at(sums, group, n[rows])
        n[rows] = _unit(sums)[group]


def normals(v, faces, seams=None):
    """Smooth normals with float32 accumulation in face order, as in Geometry."""
    a, b, c = v[faces].transpose(1, 0, 2)
    n = np.zeros_like(v, dtype="f4")
    np.add.at(n, faces.ravel(), np.repeat(np.cross(b-a, c-a), 3, axis=0))
    n = _unit(n.astype(float)).astype("f4").astype(float)
    if seams is not None:
        weld(n, seams)
        n = n.astype("f4").astype(float)
    return n


def displace(vertices, faces, spec):
    v = vertices.astype("f4").astype(float)
    n = normals(v, faces, seam_groups(v))
    frequency, seed = spec.get("scale", 10), spec.get("seed", 1)
    total, weight, amplitude = np.zeros(len(v)), 0., 1.
    for octave in range(spec.get("octaves", 3)):
        total += amplitude*noise3(*(v.T*frequency), seed+7*octave)
        weight += amplitude
        amplitude *= .5
        frequency *= 2.03
    distance = total/weight*spec.get("amplitude", .02)
    return (v+n*distance[:, None]).astype("f4").astype(float)


def blade(shape):
    """A two-column ribbon terminated by one shared tip."""
    height, bend = shape.get("height", .6), shape.get("bend", .15)
    n = shape.get("segments", 4)
    t = np.arange(n)/n
    w = shape.get("width", .05)*.5*(1-shape.get("taper", 1)*t**1.2)
    v = np.empty((2*n+1, 3), dtype="f4")
    v[:-1:2, 0], v[1::2, 0] = -w, w
    v[:-1:2, 1:] = v[1::2, 1:] = np.column_stack((height*t, bend*height*t*t))
    v[-1] = 0, height, bend*height
    f = np.empty((2*n-1, 3), dtype=np.int64)
    f[:-1] = (2*np.arange(n-1)[:, None]+[0, 1, 3, 0, 3, 2]).reshape(-1, 3)
    f[-1] = 2*n-2, 2*n-1, 2*n
    return v.astype(float), f


def _random_stream(seed):
    """Mulberry32, with Math.imul's wrap after each multiplication."""
    mask = 0xffffffff
    while True:
        seed = (seed + 0x6d2b79f5) & mask
        t = ((seed ^ (seed >> 15)) * (1 | seed)) & mask
        t ^= (t + (t ^ (t >> 7)) * (61 | t)) & mask
        yield (t ^ (t >> 14)) / 4294967296


def _placements(s):
    """Keep the stream sequential. Rejected locations also consume draws."""
    stream = _random_stream(s.get("seed", 1))
    width = s.get("width", 10)
    depth = s.get("depth", width)
    cluster, disk = s.get("clump", 0), s.get("round", False)
    size = s.get("scale", [.75, 1.25])
    low, high = size if isinstance(size, list) else (size, size)
    height = s.get("height", 0)
    bottom, top = height if isinstance(height, list) else (0, height)
    tilt = s.get("tilt", 0)*(math.pi/180)
    for _ in range(s.get("count", 100)):
        tries = 0
        while True:
            x, z = (next(stream)-.5)*width, (next(stream)-.5)*depth
            if not disk or (x/(width/2))**2 + (z/(depth/2))**2 <= 1:
                if not cluster or tries > 20:
                    break
                patch = (.5 + .5*math.sin(.9*x+2*math.sin(.7*z))
                         * math.sin(.8*z+2*math.sin(.6*x)))
                if next(stream) < 1-cluster+cluster*patch:
                    break
            tries += 1
        scale = low + (high-low)*next(stream)
        yaw = next(stream)*math.tau if s.get("yaw", True) else 0.
        lean, axis = tilt*next(stream), next(stream)*math.tau
        y = bottom + (top-bottom)*next(stream)
        yield x, y, z, scale, yaw, lean, axis


def scatter(shape, vertices, indices, normals_in=None):
    """Tilt around a horizontal axis, then turn around Y. Rotate child normals directly."""
    places = np.asarray(list(_placements(shape)), float)
    count, nv = len(places), len(vertices)
    x, y, z, scale, yaw, lean, axis = places.T
    c, s = np.cos(yaw), np.sin(yaw)
    cl, sl = np.cos(lean), np.sin(lean)
    ax, az, t = np.cos(axis), np.sin(axis), 1-cl
    r00, r01, r02 = t*ax*ax+cl, -sl*az, t*ax*az
    r21, r22 = sl*ax, t*az*az+cl
    rows = ((c*r00+s*r02, c*r01+s*r21, c*r02+s*r22),
            (-r01, cl, -r21),
            (-s*r00+c*r02, -s*r01+c*r21, -s*r02+c*r22))

    def transform(values, translate):
        out = np.empty((count, nv, 3), dtype="f4")
        # Chunk the broadcast to bound scratch space for large clumps.
        step = max(1, 65536//nv)
        for start in range(0, count, step):
            block = slice(start, start+step)
            for i, (a, b, d) in enumerate(rows):
                v = (a[block, None]*values[:, 0] + b[block, None]*values[:, 1]
                     + d[block, None]*values[:, 2])
                if translate:
                    v = places[block, i, None]+scale[block, None]*v
                out[block, :, i] = v
        if not np.isfinite(out).all():
            raise ValueError("scatter: transformed attributes must fit float32")
        return out.reshape(-1, 3).astype(float)

    faces = indices + np.arange(count, dtype=np.int64)[:, None, None]*nv
    with np.errstate(invalid="ignore", over="ignore"):
        positions = transform(vertices, True)
        smooth = transform(normals_in, False) if normals_in is not None else None
    return positions, faces.reshape(-1, 3), smooth


def bend_wind(world, local, wind, time):
    """Apply upstream wind.js in world space using the original object-space height."""
    strength, wavelength, speed, dx, dz = wind
    h = local[:, 1]-local[:, 1].min()
    x, z = world[:, 0], world[:, 2]
    with np.errstate(invalid="ignore", over="ignore"):
        bend = strength*h*h
        phase = (time*speed - (x*dx+z*dz))*(math.tau/wavelength)
        wave = .35 + .65*np.sin(phase) + .25*np.sin(phase*1.9+x*.37-z*.53+time*.7)
        off = bend*wave
        world[:, 0] += dx*off
        world[:, 1] -= .3*bend*np.abs(wave)
        world[:, 2] += dz*off
