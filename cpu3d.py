"""A small CPU renderer for a subset of cpu3d v1 scene JSON. See README.md.

Geometry and rasterization adapted from alparn/cpu3d, MIT license (see LICENSE-cpu3d).
Optional native backend inspired by steveonw/map-on-video (LICENSE).
Run python cpu3d.py for a PNG of the bundled chess scene.
"""
import argparse
from copy import deepcopy
from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
import math
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image

if __package__:
    from . import native_backend as native
    from . import validation
    from . import procedural
    from . import atmosphere as medium
    from .textures import TexturePlan, modulate
    from .clipping import project
    from .shadow_tracking import LiveProjection, ShadowTracker, tracker
    from .scene_records import FLAT, NO_SHADOW, TWO_SIDED, Mesh, Visibility, prepare_scene
else:
    import native_backend as native
    import validation
    import procedural
    import atmosphere as medium
    from textures import TexturePlan, modulate
    from clipping import project
    from shadow_tracking import LiveProjection, ShadowTracker, tracker
    from scene_records import FLAT, NO_SHADOW, TWO_SIDED, Mesh, Visibility, prepare_scene


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-12)


def dot(a, b):
    return np.einsum("...i,...i->...", a, b)


def rgb(s):
    return np.array(list(bytes.fromhex(s.lstrip("#")))) / 255.


def turn(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _triangulate(points, partial, *, bridged=False):
    """Ear-clip a counterclockwise cap, retaining original vertex indices."""
    n = len(points)
    caps = []
    ids = list(range(n))
    cursor = 0
    while len(ids) >= 3:
        for step in range(len(ids)):
            i = (cursor + step) % len(ids)
            b = ids[i]
            a, c = ids[i - 1], ids[(i + 1) % len(ids)]
            if turn(points[a], points[b], points[c]) <= (1e-12 if partial or bridged else 0):
                continue
            if any(min(turn(points[u], points[v], points[p])
                       for u, v in ((a, b), (b, c), (c, a))) >= 0
                   for p in ids if p not in (a, b, c)
                   and not ((partial or bridged) and points[p] in (points[a], points[b], points[c]))):
                continue
            caps.append((a, b, c))
            ids.pop(i)
            cursor = i + 1 if i < len(ids) else 1
            break
        else:
            # Rounded capsules and rim-crossing cuts can exhaust all valid
            # ears. The reference retains the triangles already emitted.
            if partial:
                break
            raise ValueError("Cannot triangulate this polygon")
    return caps


def _inside(point, loop):
    x, y = point
    return sum((a[1] > y) != (b[1] > y) and
               a[0] + (y-a[1])*(b[0]-a[0])/(b[1]-a[1]) > x
               for a, b in zip(loop, loop[1:]+loop[:1])) % 2


def _check_loops(loops):
    """Check each contour and reject overlapping cuts. A cut may cross the rim."""
    edges = []
    for j, loop in enumerate(loops):
        if len(set(loop)) != len(loop):
            raise ValueError("Cannot triangulate shape or holes with repeated corners")
        for i, a in enumerate(loop):
            b = loop[i-1]
            edges.append((min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]),
                          max(a[1], b[1]), j, i, a, b))
    crosses = False
    active = []
    for edge in sorted(edges):
        x, _, low, high, j, i, a, b = edge
        active = [e for e in active if e[1] >= x]
        for _, _, bottom, top, k, h, c, d in active:
            if bottom > high or top < low:
                continue
            if j == k and abs(i-h) in (1, len(loops[j])-1):
                continue
            ab = turn(a, b, c)*turn(a, b, d)
            cd = turn(c, d, a)*turn(c, d, b)
            if ab < 0 and cd < 0 and (j == 0) != (k == 0):
                crosses = True
            elif ab <= 0 and cd <= 0:
                raise ValueError("Cannot triangulate intersecting shape or holes")
        active.append(edge)
    for j, hole in enumerate(loops[1:], 1):
        if not any(_inside(p, loops[0]) for p in hole) or any(
                k != j and _inside(hole[0], other) for k, other in enumerate(loops[1:], 1)):
            raise ValueError(f"holes[{j-1}]: expected a separate cut inside the outer profile")
    if crosses:
        # The reference permits cuts across the notches of a concave gear.
        # Keep every cut inside the convex extent of the outline.
        outer = sorted(loops[0])

        def hull(points):
            chain = []
            for p in points:
                while len(chain) >= 2 and turn(chain[-2], chain[-1], p) <= 0:
                    chain.pop()
                chain.append(p)
            return chain[:-1]

        boundary = hull(outer) + hull(reversed(outer))
        if any(not _inside(point, boundary) for loop in loops[1:] for point in loop):
            raise ValueError("holes: cut extends beyond the outer profile")
    return crosses


def _bridge(outer, holes):
    """Join each rightmost hole corner to a visible vertex, duplicating both ends."""
    poly = outer
    for hole in sorted(holes, key=lambda loop: max(p[0] for p in loop), reverse=True):
        start = max(range(len(hole)), key=lambda i: hole[i][0])
        mx, my = hole[start]
        best = math.inf
        for i, (a, b) in enumerate(zip(poly, poly[1:]+poly[:1])):
            if (a[1] > my) == (b[1] > my):
                continue
            distance = a[0] + (my-a[1])*(b[0]-a[0])/(b[1]-a[1]) - mx
            if 0 <= distance < best:
                best = distance
                end = i if a[0] > b[0] else (i+1) % len(poly)
        if not math.isfinite(best):
            # Watch's escape wheel has a cut that extends beyond the rim.
            # The JS renderer keeps its walls but omits the missing bridge.
            continue
        # A concave corner inside the ray triangle can hide the first endpoint.
        hit, target = (mx+best, my), poly[end]
        slope = math.inf
        for i, q in enumerate(poly):
            if i == end or q[0] < mx:
                continue
            turns = (turn(hole[start], hit, q), turn(hit, target, q), turn(target, hole[start], q))
            if min(turns) < 0 < max(turns):
                continue
            ratio = abs(q[1]-my) / (q[0]-mx or 1e-12)
            if ratio < slope:
                end, slope = i, ratio
        # A ray level with a previous cut can skip its horizontal top edge.
        # Stop at the first corner, rather than laying a bridge over that edge.
        if poly[end][1] == my:
            end = min((i for i, (x, y) in enumerate(poly) if y == my and mx < x < poly[end][0]),
                      key=lambda i: poly[i][0], default=end)
        poly = poly[:end+1] + hole[start:] + hole[:start+1] + poly[end:]
    return poly


def extrude(points, depth, *, rounded=False, holes=()):
    """Keep separate wall normals and the reference's wall, front, back order."""
    loops = []
    for i, profile in enumerate((points, *holes)):
        if not isinstance(profile, (list, tuple)) or len(profile) < 3:
            raise ValueError("extrude needs a simple list of [x, y] points")
        loop = list(map(tuple, profile))
        area = sum(turn((0, 0), a, b) for a, b in zip(loop, loop[1:]+loop[:1]))
        if not area:
            raise ValueError("Cannot triangulate a zero-area shape or holes")
        if (area < 0) != bool(i):
            loop.reverse()
        loops.append(loop)
    # Generated capsules can have repeated corners. Keep all their wall IDs.
    checked = loops
    if rounded and holes:
        checked = [[p for i, p in enumerate(loop) if p != loop[i-1]] for loop in loops]
    crosses = _check_loops(checked) if holes or not rounded else False
    cap = _bridge(loops[0], loops[1:])
    caps = _triangulate(cap, rounded or crosses, bridged=bool(holes))
    verts, faces = [], []
    z = depth / 2
    for loop in loops:
        for a, b in zip(loop, loop[1:]+loop[:1]):
            i = len(verts)
            verts.extend([(*a, -z), (*b, -z), (*b, z), (*a, z)])
            faces.extend([(i, i+1, i+2), (i, i+2, i+3)])
    base = len(verts)
    verts.extend((x, y, t) for t in (z, -z) for x, y in cap)
    faces.extend((base+a, base+b, base+c) for a, b, c in caps)
    base += len(cap)
    faces.extend((base+a, base+c, base+b) for a, b, c in caps)
    return np.array(verts, float), np.array(faces)


def geometry(s):
    validation.shape(s)
    return _recipe(s, None)


def _rim_faces(count, width, *, closed=False, wrap=True):
    """Connect each rim to its successor, wrapping the last column onto the first."""
    a = np.arange((count if closed else count-1) * width)
    if not wrap:
        a = a[a % width != width-1]
    b = a - a % width + (a + 1) % width
    c, d = (a + width) % (count*width), (b + width) % (count*width)
    return np.stack([a, c, b, b, c, d], axis=1).reshape(-1, 3)


def _torus(radius, tube, segments, sides):
    # A horizontal circular path keeps its transported normal at +Y. Use the
    # neighboring chord for the binormal, as in the reference sweep.
    angle = math.tau * np.arange(segments) / segments
    path = radius * np.column_stack((np.cos(angle), np.zeros(segments), np.sin(angle)))
    tangent = unit(np.roll(path, -1, axis=0) - np.roll(path, 1, axis=0))
    inward = np.cross(tangent, [0., 1., 0.])
    phi = math.tau * np.arange(sides) / sides
    v = path[:, None, :] + inward[:, None, :] * (tube * np.sin(phi))[:, None]
    v[:, :, 1] = tube * np.cos(phi)
    return v.reshape(-1, 3), _rim_faces(segments, sides, closed=True)[:, [0, 2, 1]]


def _corner_curve(n, smooth):
    """Four CCW quarter arcs, retaining both endpoints of every arc."""
    angles = (np.arange(-90, 270, 90)[:, None] + 90*np.arange(n+1)/n) * np.pi / 180
    curve = np.stack((np.cos(angles), np.sin(angles)), axis=2)
    return np.sign(curve)*np.sqrt(np.abs(curve)) if smooth else curve


def _rounded_rect(half_w, half_h, radius, curve):
    radius = max(1e-5, min(radius, half_w, half_h))
    signs = np.array([[1, -1], [1, 1], [-1, 1], [-1, -1]])
    centers = signs * [half_w-radius, half_h-radius]
    return (centers[:, None, :] + radius*curve).reshape(-1, 2)


def _profile(profile):
    if not isinstance(profile, dict):
        return np.asarray(profile, dtype=float)
    if profile["type"] == "roundedRect":
        curve = _corner_curve(profile.get("segments", 6), profile.get("smooth", False))
        return _rounded_rect(profile.get("width", 1)/2, profile.get("height", 1)/2,
                             profile.get("radius", .1), curve)
    if profile["type"] == "rect":
        w, h = profile.get("width", 1)/2, profile.get("height", 1)/2
        return np.array([[-w, -h], [w, -h], [w, h], [-w, h]])
    if profile["type"] in ("circle", "polygon"):
        n = profile.get("points", 32) if profile["type"] == "circle" else profile.get("sides", 6)
        angles = math.tau*np.arange(n)/n
        radius = profile.get("radius", .5)
    else:
        n = profile.get("points", 5)
        angles = math.pi*np.arange(2*n)/n + math.pi/2
        radius = np.tile([profile.get("outer", 1), profile.get("inner", .5)], n)[:, None]
    return radius * np.column_stack((np.cos(angles), np.sin(angles)))


def _path_points(path):
    if not isinstance(path, dict):
        return np.asarray(path, dtype=float)
    kind = path["type"]
    if kind == "line":
        start = np.asarray(path.get("from", [0, 0, 0]), dtype=float)
        steps = path.get("steps", 1)
        return start + (path.get("to", [0, 1, 0])-start) * (np.arange(steps+1)/steps)[:, None]
    if kind == "helix":
        steps = path.get("steps", 200)
        t = np.arange(steps+1)/steps
        angle = t*path.get("turns", 3)*math.tau
        radius, y = path.get("radius", .5), t*path.get("height", 2)
    elif kind == "circle":
        steps = path.get("steps", 64)
        angle = math.tau*np.arange(steps)/steps
        radius, y = path.get("radius", 1), np.zeros(steps)
    else:  # torusKnot
        steps, size = path.get("steps", 256), path.get("size", 1)
        t = math.tau*np.arange(steps)/steps
        angle, minor = path.get("p", 2)*t, path.get("q", 3)*t
        radius, y = (np.cos(minor)+2)*size/3, -np.sin(minor)*size/3
    return np.column_stack((radius*np.cos(angle), y, radius*np.sin(angle)))


def _sweep(s):
    """Transport the section around the path, correcting roll on closed loops."""
    path = _path_points(s["path"])
    closed = validation.closed_path(s)
    section = _profile(dict(type="circle", points=s.get("sides", 12), radius=s.get("radius", .1))
                       if s["type"] == "tube" else s["shape"])
    count, width = len(path), len(section)
    if closed:
        chords = np.roll(path, -1, axis=0) - np.roll(path, 1, axis=0)
    else:
        chords = np.vstack((path[1]-path[0], path[2:]-path[:-2], path[-1]-path[-2]))
    lengths = np.linalg.norm(chords, axis=1)
    if np.any(lengths == 0):
        raise ValueError("path: zero tangent at a reversal")
    tangent = chords / lengths[:, None]
    normal = np.empty_like(tangent)
    prev = np.array([0., 1., 0.] if abs(tangent[0, 1]) < .9 else [1., 0., 0.])
    for i, axis in enumerate(tangent):
        projected = prev - axis*np.dot(axis, prev)
        length = math.hypot(*projected)
        if length < 1e-12:
            raise ValueError(f"path[{i}]: degenerate sweep frame")
        prev = normal[i] = projected/length
    side = np.cross(tangent, normal)
    t = np.arange(count)[:, None] / (count if closed else count-1)
    if closed:
        first = tangent[0]
        end = prev - first*np.dot(first, prev)
        length = math.hypot(*end)
        if length < 1e-12:
            raise ValueError("path: degenerate sweep seam")
        end /= length
        roll = math.atan2(np.dot(np.cross(end, normal[0]), first), np.dot(end, normal[0]))
        normal = normal*np.cos(t*roll) + side*np.sin(t*roll)
        side = np.cross(tangent, normal)
    angle = math.radians(s.get("twist", 0))*t
    scale = 1 + (s.get("scaleEnd", 1)-1)*t
    co, si = np.cos(angle), np.sin(angle)
    x, y = section.T
    u, v = (x*co-y*si)*scale, (x*si+y*co)*scale
    rims = path[:, None] + normal[:, None]*u[:, :, None] + side[:, None]*v[:, :, None]
    if np.max(np.abs(rims)) > validation.MAX_FLOAT32:
        raise ValueError("sweep: vertices must fit float32")
    vertices = rims.reshape(-1, 3)
    faces = _rim_faces(count, width, closed=closed)
    caps = s.get("caps", not closed)
    if caps:
        # Duplicate the rims to keep the cap normals independent of the walls.
        j = np.arange(width)
        fan = np.column_stack((np.full(width, width), j, (j+1) % width))
        base = len(vertices)
        vertices = np.vstack((vertices, rims[0], rims[0].mean(0), rims[-1], rims[-1].mean(0)))
        faces = np.vstack((faces, base+fan, base+width+1+fan[:, [0, 2, 1]]))
    if closed or caps:
        # As in Geometry.orientOutward, use the stored float32 corners.
        stored = vertices.astype("f4").astype(float)
        volume = 0.
        for start in range(0, len(faces), 32768):
            a, b, c = stored[faces[start:start+32768]].transpose(1, 0, 2)
            volume += (a*np.cross(b, c)).sum()
        if volume < 0:
            faces = faces[:, [0, 2, 1]]
    return vertices, faces


def _rounded_box(s):
    """Stack XY rims from back to front, then duplicate both cap rims."""
    w, h, d = (s.get(k, 1)/2 for k in ("width", "height", "depth"))
    n = s.get("segments", 6)
    radius = s.get("radius", .05)
    edge = max(1e-5, min(radius, w, h, d))
    corner = max(edge, min(s.get("cornerRadius", radius), w, h))
    curve = _corner_curve(n, s.get("smooth", False))
    width = 4*(n+1)
    rims = []
    for side in (-1, 1):
        for k in range(n+1):
            phi = (k/n)*(math.pi/2) - (math.pi/2 if side < 0 else 0)
            inset = edge * (1-math.cos(phi))
            rim = np.empty((width, 3))
            rim[:, :2] = _rounded_rect(w-inset, h-inset, corner-inset, curve)
            rim[:, 2] = side*(d-edge) + edge*math.sin(phi)
            rims.append(rim)
    vertices = list(rims)
    # Counterclockwise XY rims advance along +Z, reversing the lathe winding.
    faces = [_rim_faces(len(rims), width)[:, [0, 2, 1]]]
    start = len(rims)*width
    idx = np.arange(width)
    for front, rim in enumerate((rims[0], rims[-1])):
        vertices.extend((rim, rim.mean(axis=0)))
        fan = np.column_stack((np.full(width, width), idx, (idx+1) % width))
        faces.append(start + (fan if front else fan[:, [0, 2, 1]]))
        start += width+1
    return np.vstack(vertices), np.vstack(faces)


def _radial(s, attributes):
    """Transform one child per spoke. The merged mesh keeps one top-level ID."""
    vertices, faces = _recipe(s["shape"], attributes)
    # Geometry stores float32 both before and after each nested transform.
    vertices = vertices.astype("f4").astype(float)
    count = s.get("count", 8)
    axis = "xyz".index(s.get("axis", "y"))
    offset = np.array(s.get("offset", (0, 0, 0)), dtype=float)
    offset[1 if axis == 0 else 0] += s.get("radius", 0)
    local = rotation(np.asarray(s.get("rotation", (0, 0, 0)), dtype=float))
    angle = s.get("angle", 360)
    step = angle / (count if angle % 360 == 0 else max(1, count-1))
    copies = np.empty((count, len(vertices), 3), dtype="f4")
    with np.errstate(over="ignore", invalid="ignore"):
        for i in range(count):
            turn = [0., 0., 0.]
            turn[axis] = s.get("startAngle", 0) + i*step
            spin = rotation(turn)
            copies[i] = vertices @ (spin @ local).T + spin @ offset
    if not np.isfinite(copies).all():
        raise ValueError("radial: transformed vertices must fit float32")
    indices = faces + np.arange(count)[:, None, None] * len(vertices)
    if attributes is not None:
        # Each spoke recomputes normals after applying its own transform.
        attributes.pop("seams", None)
        attributes.pop("normals", None)
        if "colors" in attributes:
            attributes["colors"] = np.tile(attributes["colors"], (count, 1))
    return copies.reshape(-1, 3).astype(float), indices.reshape(-1, 3)


def _lathe_arc(profile, segments, start, length):
    """Offset or partial revolution. The two radial cuts have independent normals."""
    full = length == 360
    loop = tuple(profile[0]) == tuple(profile[-1])
    closed = loop or profile[0][0] == profile[-1][0] == 0
    poly = profile[:-1] if loop else profile
    if closed and sum(turn((0, 0), a, b) for a, b in zip(poly, poly[1:]+poly[:1])) < 0:
        poly = poly[::-1]
        profile = poly+poly[:1] if loop else poly
    width = segments if full else segments+1
    a0, span = start*math.pi/180, length*math.pi/180
    angles = a0 + span*np.arange(width)/segments
    ring = np.column_stack((np.cos(angles), np.zeros(width), np.sin(angles)))
    vertices = np.vstack([ring*r + [0, y, 0] for r, y in profile])
    faces = _rim_faces(len(profile), width, wrap=full)
    if full or not closed:
        return vertices, faces
    triangles = np.asarray(_triangulate(poly, True), dtype=np.int64).reshape(-1, 3)
    cuts = [(r*math.cos(a), y, r*math.sin(a)) for a in (a0, a0+span) for r, y in poly]
    faces = np.vstack((faces, len(vertices)+triangles[:, [0, 2, 1]],
                       len(vertices)+len(poly)+triangles))
    return np.vstack((vertices, cuts)), faces


def _recipe(s, attributes):
    """Build a checked recipe. Scene preparation also keeps vertex attributes."""
    if "noise" in s:
        # JS displaceNoise creates new geometry with positions and indices only.
        vertices, faces = _base_geometry(s, None)
        vertices = procedural.displace(vertices, faces, s["noise"])
        if attributes is not None:
            attributes["seams"] = procedural.seam_groups(vertices)
        return vertices, faces
    return _base_geometry(s, attributes)


def _base_geometry(s, attributes):
    kind = s["type"]
    if kind == "blade":
        return procedural.blade(s)
    if kind == "scatter":
        child = {} if attributes is not None else None
        v, f = _recipe(s["shape"], child)
        v = v.astype("f4").astype(float)
        normal = None
        if child is not None:
            normal = child.get("normals")
            if normal is None:
                normal = procedural.normals(v, f, child.get("seams"))
        v, f, normal = procedural.scatter(s, v, f, normal)
        if attributes is not None:
            # Upstream scatter rotates the child normals and discards vertex colors.
            attributes["normals"] = normal
        return v, f
    if kind == "terrain":
        vertices, faces = procedural.terrain(s)
        if attributes is not None and s.get("colorize", True):
            attributes["colors"] = procedural.terrain_colors(vertices, faces, s.get("height", 4))
        return vertices, faces
    if kind in ("sweep", "tube"):
        return _sweep(s)
    if kind == "roundedBox":
        return _rounded_box(s)
    if kind == "radial":
        return _radial(s, attributes)
    if kind == "mesh":
        if attributes is not None and "colors" in s:
            attributes["colors"] = np.asarray(s["colors"], dtype="f4").reshape(-1, 3).astype(float)
        return (np.asarray(s["positions"], dtype=float).reshape(-1, 3),
                np.asarray(s["indices"], dtype=np.int64).reshape(-1, 3))
    if kind == "torus":
        return _torus(s.get("radius", .5), s.get("tube", .15),
                      s.get("segments", 48), s.get("sides", 16))
    if kind == "plane":
        x, z = s.get("width", 1)/2, s.get("depth", 1)/2
        return (np.array([[-x, 0, -z], [x, 0, -z], [-x, 0, z], [x, 0, z]]),
                np.array([[0, 2, 1], [1, 2, 3]]))
    if kind == "cone":
        # Retain both wall triangles per segment, including the zero-area
        # apex triangle. Removing it would renumber every subsequent face.
        return _base_geometry(dict(type="cylinder", radiusTop=0, radiusBottom=s.get("radius", .5),
                              height=s.get("height", 1), segments=s.get("segments", 32)), attributes)
    if kind == "box":
        half = np.array([s.get(key, 1) for key in ("width", "height", "depth")]) / 2
        verts, faces = [], []
        # Cyclic axes preserve winding. Keep cpu3d's diagonal on each quad.
        for axis in range(3):
            n, u, v = np.roll(np.eye(3), -axis, axis=0)
            for normal, a, b in [(n, u, v), (-n, v, u)]:
                i = len(verts)
                verts.extend((normal + sx * a + sy * b) * half
                             for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
                faces.extend([(i, i + 1, i + 2), (i, i + 2, i + 3)])
        return np.array(verts), np.array(faces)
    if kind == "extrude":
        profile = s["shape"]
        holes = s.get("holes", [])
        rounded = any(isinstance(p, dict) and p["type"] == "roundedRect" for p in (profile, *holes))
        return extrude(_profile(profile).tolist(), s.get("depth", .2), rounded=rounded,
                       holes=[_profile(h).tolist() for h in holes])
    if kind == "sphere":
        # Keep a full rim at both poles. Welding it would change normals and IDs.
        rings, radius = s.get("rings", 16), s.get("radius", .5)
        latitudes = math.pi * (np.arange(rings+1) / rings - .5)
        profile = list(zip(radius * np.cos(latitudes), radius * np.sin(latitudes)))
    elif kind == "lathe":
        profile = s["profile"]
        start, length = s.get("phiStart", 0), s.get("phiLength", 360)
        if start != 0 or length < 360:
            return _lathe_arc(profile, s.get("segments", 48), start, length)
    elif kind == "cylinder":
        h = s.get("height", 1) / 2
        profile = [(s.get("radiusBottom", .5), -h), (s.get("radiusTop", .5), h)]
    else:
        raise ValueError(f"Unsupported shape {kind!r}")
    n = s.get("segments", 48 if kind == "lathe" else 32)
    angles = (2 * np.pi * np.arange(n)) / n
    ring = np.stack([np.cos(angles), np.zeros(n), np.sin(angles)], axis=1)
    verts = np.vstack([ring * r + [0, y, 0] for r, y in profile])
    faces = _rim_faces(len(profile), n)
    if kind == "cylinder" and s.get("caps", True):
        for top, (r, y) in enumerate(profile):
            if r <= 0:
                continue
            start = len(verts)
            rim = verts[top*n:(top+1)*n]
            center = rim.mean(axis=0)
            center[1] = y  # Keep the cap exactly planar before float32 storage.
            verts = np.vstack([verts, rim, center])
            tri = np.column_stack([np.full(n, n), np.arange(n), (np.arange(n) + 1) % n])
            faces = np.vstack([faces, start + (tri[:, [0, 2, 1]] if top else tri)])
    return verts, faces


GROUND_DARK = np.float32([.33, .33, .35]).astype(float)
GROUND_LIGHT = np.float32([.42, .42, .44]).astype(float)


@lru_cache(maxsize=1)
def ground_mesh():
    """Upstream's floor: grid(40, 40, 40, 40), unwelded, with checkerboard face colors.

    Matches alparn/cpu3d src/scene.js ground() and src/geometry.js grid(),
    unweld() and setFaceColors(). Returns float32-rounded vertices, faces and
    per-vertex colors. Drawn when environment.ground is not false.
    """
    n, size = 40, 40
    steps = np.arange(n + 1)
    coords = (steps / n - .5) * size
    x, z = np.meshgrid(coords, coords)  # Row-major: z outer, x inner, as upstream.
    welded = np.column_stack((x.ravel(), np.zeros(x.size), z.ravel())).astype(np.float32)
    a = (np.arange(n)[:, None] * (n + 1) + np.arange(n)).ravel()
    b, c = a + 1, a + n + 1
    order = np.column_stack((a, c, b, b, c, c + 1)).ravel()
    vertices = welded[order].astype(float)
    faces = np.arange(len(order)).reshape(-1, 3)
    # Face color from the float32 centroid, like setFaceColors.
    centroid = vertices[faces].sum(axis=1) / 3
    odd = (np.floor(centroid[:, 0]) + np.floor(centroid[:, 2])).astype(np.int64) & 1
    colors = np.repeat(np.where(odd[:, None] == 1, GROUND_LIGHT, GROUND_DARK), 3, axis=0)
    for array in (vertices, faces, colors):
        array.flags.writeable = False
    return vertices, faces, colors


def rotation(angles):
    x, y, z = np.deg2rad(angles)
    cx, cy, cz = np.cos([x, y, z])
    sx, sy, sz = np.sin([x, y, z])
    return (np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]) @
            np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]) @
            np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]]))


def _geometry(shape):
    """Scene builder callback, with an optional third result for mesh attributes."""
    attributes = {}
    vertices, faces = _recipe(shape, attributes)
    if attributes:
        return vertices, faces, attributes
    return vertices, faces


def prepare(scene, *, previous=None, time=None):
    """Sample object animation in seconds. Omit time to keep a snapshot or edit at its current pose."""
    return prepare_scene(scene, previous, _geometry, rotation, time)


def camera_at(scene, time):
    """Return an independent camera at absolute seconds. Fixed views remain the default."""
    time = float(validation.number(time, "time"))
    records = prepare(scene)
    camera = deepcopy(records._document["camera"])
    if records.camera_track is not None:
        camera.update(records.camera_track.at(time))
        camera = validation.camera(camera)
    return camera


def frame_subject(scene, ids=None, *, name=None, time=None, width=768, height=512,
                  margin=0, min_visible=.5, min_pixels=1, camera=None, search=True,
                  backend="auto", texture_root=None):
    """Fit stable IDs or a unique name and return a verified, temporary camera report.

    Use framing.Framer for repeated shots or to inspect an existing camera.
    The minimum visible fraction compares each object to its isolated silhouette.
    """
    if __package__:
        from .framing import Framer
    else:
        from framing import Framer
    framer = Framer(scene, width, height, backend=backend, texture_root=texture_root)
    return framer.frame(ids, name=name, time=time, margin=margin, min_visible=min_visible,
                        min_pixels=min_pixels, camera=camera, search=search)


def pattern_color(spec):
    """CPU3D fast mode replaces the base color with the mean of two sRGB colors."""
    a, b = (rgb(validation.color(c, "pattern.colors")) for c in spec["colors"][:2])
    return "#" + np.floor(((a+b)/2)*255 + .5).astype("u1").tobytes().hex()


def build(scene, *, time=None):
    """Return the five legacy arrays, with full identity metadata on mesh.records."""
    records = prepare(scene, time=time)
    v, f = records.vertices, records.faces
    # Preserve the legacy material-per-visible-instance ABI, even for shared materials.
    materials, indices = [], np.full(len(records.instances), -1, dtype=np.int64)
    by_id = records.materials
    for slot, instance in enumerate(records.instances):
        if instance.visible:
            m = by_id[instance.material_id]
            indices[slot] = len(materials)
            tint = pattern_color(m["pattern"]) if m.get("pattern") else m["color"]
            materials.append([*rgb(tint), m.get("specular", .25),
                              m.get("shininess", 24),
                              instance.pulse if instance.pulse is not None else m.get("emissive", 0)])
    ids = indices[records.face_instance]
    modes = records.face_modes()
    colors = None
    if records.vertex_colors:
        # Use a single linear-light payload for the colored draw, including
        # neighboring material-only objects. The usual path allocates nothing.
        colors = np.empty_like(v)
        for slot, obj in enumerate(records.instances):
            if obj.visible:
                values = records.vertex_colors.get(obj.geometry_id)
                if values is None:
                    values = np.array(materials[indices[slot]][:3])
                colors[slice(*obj.vertex_range)] = values**2.2
    if records._document["environment"]["ground"]:
        # Keep the authored ranges and static shadow indices intact. camera_pass
        # submits the floor first, just like the preview and upstream renderer.
        gv, gf, gc = ground_mesh()
        light = (gc[gf[:, 0]] == GROUND_LIGHT).all(axis=1)
        ids = np.r_[ids, len(materials) + light]
        materials += [[*GROUND_DARK, 0, 24, 0], [*GROUND_LIGHT, 0, 24, 0]]
        f = np.vstack((f, gf + len(v)))
        v = np.vstack((v, gv))
        if colors is not None:
            colors = np.vstack((colors, gc**2.2))
        modes = np.r_[modes, np.zeros(len(gf), modes.dtype)]
    a, b, c = v[f].transpose(1, 0, 2)
    normals = np.zeros_like(v)
    face_n = np.cross(b - a, c - a)
    for column in f.T:
        np.add.at(normals, column, face_n)
    # Preserve each original plane normal through clipping, even for tiny cut fans.
    flat = unit(face_n) if np.any(modes & FLAT) else None
    if colors is not None:
        colors.flags.writeable = False
    normals = unit(normals)
    records.weld_normals(normals)
    return Mesh((v, f, normals, ids,
                 np.asarray(materials, dtype=float).reshape(-1, 6)), records, modes, flat, colors)


def fog_params(env):
    """Native layout: near, far, bottom sky RGB in display units. Negative near disables fog."""
    spec = validation.fog(env)
    if spec is None:
        return np.array([-1., 0., 0., 0., 0.])
    near, far, color = spec
    return np.array([near, far, *bytes.fromhex(color.lstrip("#"))], dtype=float)


def _fog_fraction(relative, fog):
    distance = np.sqrt(dot(relative, relative))
    distance[distance == 0] = 1  # Reference fallback for a sample at the eye.
    near, far = fog[:2]
    if near == far:
        return (distance > near).astype(float)
    with np.errstate(over="ignore"):
        return np.clip((distance-near)/(far-near), 0, 1)


def sky_rows(env, height):
    """Use the reference's truncating display conversion, including height one."""
    bg = env.get("background", {})
    top, bottom = rgb(bg.get("top", "#171a21")), rgb(bg.get("bottom", "#545a66"))
    t = np.arange(height)[:, None] / max(height - 1, 1)
    return (255 * (top + (bottom - top) * t)).astype(np.uint8)


def _orbit_vectors(camera):
    """Preserve the original orbit arithmetic and pitch limit."""
    yaw = math.radians(camera["yaw"])
    pitch = math.radians(min(max(camera["pitch"], -89), 89))
    sy, cy, sp, cp = math.sin(yaw), math.cos(yaw), math.sin(pitch), math.cos(pitch)
    x, y, z = camera["target"]
    d = float(camera["distance"])
    return (x+d*cp*sy, y+d*sp, z+d*cp*cy,
            cy, 0, -sy, -sp*sy, cp, -sp*cy, cp*sy, sp, cp*cy)


def camera_vectors(camera):
    """Return eye, right, up, back and the near distance for either camera."""
    cam, basis, near, _ = validation.camera_frame(camera)
    return basis or _orbit_vectors(cam), near


def calibrated_camera(record, width, height):
    """Convert one orthographic calibration at its native resolution (Kai Round 2)."""
    native.validate_size(width, height)
    if not isinstance(record, dict):
        raise ValueError("Expected a calibration record")
    def values(name, n):
        v = record.get(name)
        if not isinstance(v, (tuple, list)) or len(v) != n:
            raise ValueError(f"Expected {n} components in {name}")
        return np.array([validation.number(x, name) for x in v], float)
    right, down, toward = [values(name, 3) for name in ("right", "down", "toward_camera")]
    axes = np.array([right, -down, toward])
    if not np.allclose(axes @ axes.T, np.eye(3), atol=1e-6, rtol=0) or np.linalg.det(axes) < 0:
        raise ValueError("Expected orthonormal right, down and toward_camera vectors")
    scale = validation.number(record.get("pixels_per_unit"), "pixels_per_unit", 1e-12)
    dx, dy = (np.array([width, height])*.5-values("centre_px", 2))/scale
    center = values("origin", 3) + right*dx + down*dy
    # The offset stays in the image plane, preserving the signed depth origin.
    # Keep the eye close for accurate float32 reciprocals over the PNG interval.
    return validation.camera(dict(projection="orthographic", ortho_height=height/scale,
                                  position=(center+toward).tolist(), target=center.tolist(),
                                  up=(-down).tolist(), near=.01, far=200.))


def reference_depth(inverse_depth, camera):
    """Encode Kai's unsigned PNG codes. Zero is reserved for pixels with no hit."""
    cam, axes, _, _ = validation.camera_frame(camera)
    if not validation.orthographic(cam):
        raise ValueError("Reference depth requires an orthographic camera")
    distance = math.dist(axes[:3], cam["target"]) if axes else cam["distance"]
    inv = np.asarray(inverse_depth, dtype=float)
    if inv.ndim != 2 or not np.isfinite(inv).all() or np.any(inv < 0):
        raise ValueError("Expected nonnegative finite H x W inverse depths")
    hits = inv > 0
    codes = np.rint((distance-1./inv[hits])*54500+32768)
    if np.any((codes < 1) | (codes > 65535)):
        raise ValueError("Depth outside the signed 16-bit Kai range relative to target")
    result = np.zeros(inv.shape, np.uint16)
    result[hits] = codes.astype(np.uint16)
    return result


def decode_reference_depth(codes):
    """Return float64 depth toward the camera from the target plane, NaN for sky."""
    q = np.asarray(codes)
    if q.ndim != 2 or q.dtype.kind not in "iu" or np.any((q < 0) | (q > 65535)):
        raise ValueError("Expected an H x W array of unsigned 16-bit codes")
    return np.where(q == 0, np.nan, (q.astype(float)-32768)/54500)


def expand(first, stop):
    """Expand parallel half-open integer ranges, retaining the source row."""
    counts = np.maximum(0, stop - first)
    index = np.repeat(np.arange(len(counts)), counts)
    values = np.arange(len(index)) + (first + counts - counts.cumsum())[index]
    return index, values


def spans(tri, w, h, *, inclusive=False):
    """Positive-area triangles in 1/16-pixel units. Solve three edge inequalities per row."""
    lo = np.maximum(0, (tri[:, :, 1].min(1) + 7) // 16)
    hi = np.minimum(h, (tri[:, :, 1].max(1) - 8) // 16 + 1)
    t, y = expand(lo, hi)
    left, right = np.zeros_like(t), np.full_like(t, w)
    for i in range(3):
        ax, ay = tri[t, i].T
        bx, by = tri[t, (i + 1) % 3].T
        dx, dy = bx - ax, by - ay
        e = dx * (16 * y + 8 - ay) - dy * (8 - ax)
        if not inclusive:
            # The camera uses top-left coverage. JS light-space edges are all inclusive.
            e -= (dy > 0) | ((dy == 0) & (dx < 0))
        bound = e // np.maximum(16 * np.abs(dy), 1)
        left = np.where(dy < 0, np.maximum(left, -bound), left)
        right = np.where(dy > 0, np.minimum(right, bound + 1), right)
        right[(dy == 0) & (e < 0)] = 0
    row, x = expand(left, right)
    return t[row], x, y[row]


def barycentric(tri, x, y):
    a, b, c = tri.transpose(1, 0, 2)
    u, v = b - a, c - a
    dx, dy = 16 * x + 8 - a[:, 0], 16 * y + 8 - a[:, 1]
    area = u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]
    b1 = (dx * v[:, 1] - dy * v[:, 0]) / area
    b2 = (dy * u[:, 0] - dx * u[:, 1]) / area
    return np.column_stack((1 - b1 - b2, b1, b2))


def _camera_samples(tri, values, t, x, y):
    """Evaluate the reference depth plane in float64, stepping from each span's start."""
    a, b, c = tri.transpose(1, 0, 2)
    ux, uy = (b - a).T
    vx, vy = (c - a).T
    za, zb, zc = values.T
    scale = 16. / (ux * vy - vx * uy)
    dx = ((zb - za) * vy - (zc - za) * uy) * scale
    dy = ((zc - za) * ux - (zb - za) * vx) * scale
    base = za + dx * (.5 - a[:, 0] / 16) + dy * (.5 - a[:, 1] / 16)

    # Group spans by length so each row uses exactly the same repeated additions
    # as the scalar loop. Re-evaluating the plane at each x can change a near tie.
    starts = np.r_[0, 1 + np.flatnonzero((t[1:] != t[:-1]) | (y[1:] != y[:-1]))]
    lengths = np.diff(np.r_[starts, len(t)])
    d = dx[t]
    first = t[starts]
    d[starts] = base[first] + dx[first] * x[starts] + dy[first] * y[starts]
    for length in np.unique(lengths[lengths > 1]):
        indices = starts[lengths == length, None] + np.arange(length)
        d[indices] = np.add.accumulate(d[indices], axis=1)
    return d


def _camera_winners(depth, winner, p, face, d):
    """Reduce one batch exactly as sequential strict tests against float32 storage."""
    # face is the emitted triangle rank. Never substitute an instance or material ID.
    # Discard candidates that cannot beat the depth left by earlier batches.
    eligible = d > depth[p]
    p, face, d = p[eligible], face[eligible], d[eligible]
    rounded = d.astype(np.float32)
    np.maximum.at(depth, p, rounded)

    # At the greatest stored depth, the first face wins unless another candidate
    # exceeds that stored value before rounding. The last such candidate wins.
    best = rounded == depth[p]
    above = best & (d > rounded)
    winner[p] = np.iinfo(np.int32).max
    np.minimum.at(winner, p[best], face[best])
    np.maximum.at(winner, p[above], face[above])


def rasterize(xy, z, faces, w, h, backend="auto", *, shadow=False, modes=None, ortho=False):
    """Rasterize reciprocal perspective depth, axial ortho depth or signed shadow depth."""
    if ortho and shadow:
        raise ValueError("Choose either a camera or shadow pass")
    native.validate_size(w, h)
    grid = np.floor(xy * 16 + .5).astype(np.int64)
    if native.resolve(backend) != "numpy":
        return native.raster(grid, z, faces, w, h, shadow=shadow, modes=modes, ortho=ortho)
    faces = native.orient(grid, faces, shadow, modes)
    z = np.asarray(z, dtype=np.float64)
    depth = np.full(w * h, -np.inf) if shadow else np.zeros(w * h, dtype=np.float32)
    winner = np.full(w * h, -1, dtype=np.int32)
    # Batching bounds temporary arrays for typical scenes with many small faces.
    for start in range(0, len(faces), 1024):
        batch = faces[start:start + 1024]
        # Keep the original first vertex as the camera plane origin.
        batch = batch[:, ::-1] if shadow else batch[:, [0, 2, 1]]
        tri = grid[batch]
        a, b, c = tri.transpose(1, 0, 2)
        area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        front = np.flatnonzero(area > 0)
        visible = tri[front]
        t, x, y = spans(visible, w, h)
        if not len(t):
            continue
        p = y * w + x
        if shadow:
            t = front[t]
            d = dot(barycentric(tri[t], x, y), z[batch[t]])
            np.maximum.at(depth, p, d)
            keep = d == depth[p]
            winner[p[keep]] = start + t[keep]
        else:
            d = _camera_samples(visible, z[batch[front]], t, x, y)
            _camera_winners(depth, winner, p, start + front[t], 1 / d if ortho else d)
    return grid, depth, winner


def basis(back):
    axis = [0, 1, 0] if abs(back[1]) < .9999 else [0, 0, 1]
    right = unit(np.cross(axis, back))
    return np.stack([right, np.cross(back, right), back], axis=1)


def camera_view(camera, height):
    """Eye, right/up/back, scale in subpixels, near and far. Ortho scale is per scene unit."""
    cam, basis, near, far = validation.camera_frame(camera)
    vectors = basis or _orbit_vectors(cam)
    # One focal length in sixteenths of a pixel. Width sets the horizontal extent.
    focal = (16*height/cam["ortho_height"] if validation.orthographic(cam) else
             height*8/math.tan(math.radians(cam.get("fov", 55)/2)))
    view = np.array((*vectors, focal, near, far), dtype=np.float64)
    if not np.isfinite(view).all():
        raise ValueError("Nonfinite camera")
    return view


class CameraPass(tuple):
    """Keep the five camera outputs. Shading uses piece indices, picking uses source faces."""
    def __new__(cls, eye, inv, grid, depth, pieces, draw_mesh, sources, scene_faces=None):
        face = pieces
        if sources is not None:
            # The final slot handles the -1 background, even if the entire scene vanished.
            lookup = np.r_[sources.astype(np.int32), np.int32(-1)]
            if scene_faces is not None:
                # Only the public picking map treats the floor like the sky.
                lookup[lookup >= scene_faces] = -1
            face = lookup[pieces]
        result = super().__new__(cls, (eye, inv, grid, depth, face))
        result.draw_mesh = draw_mesh
        result.pieces = pieces
        result.sources = sources
        return result


def camera_pass(mesh, camera, w, h, backend="auto", *, local=None):
    """Project and rasterize with source IDs in the fifth output, as before."""
    native.validate_size(w, h)
    view = camera_view(camera, h)
    v, faces = mesh[:2]
    attributes = (v, mesh[2]) if len(mesh) == 5 else (v,)
    colors = getattr(mesh, "colors", None)
    if colors is not None:
        attributes += (colors,)
    if local is not None:
        attributes += (local,)
    scene_faces = order = None
    if isinstance(mesh, Mesh) and len(faces) > len(mesh.records.faces):
        # Ground geometry is stored last. Submit it first for exact depth ties,
        # then map clipped (or direct) triangles back to the storage indices.
        scene_faces = len(mesh.records.faces)
        order = np.r_[scene_faces:len(faces), :scene_faces]
        faces = faces[order]
    ortho = validation.orthographic(camera)
    xy, plane, triangles, sources, payload = project(v, faces, attributes, view, w, h, ortho=ortho)
    if order is not None:
        sources = order if sources is None else order[sources]
    draw_mesh = mesh
    if sources is not None:
        draw_mesh = (v if payload is None else payload[:, :3], triangles)
        if len(mesh) == 5:
            # Normalize the interpolated normals only after the perspective
            # correction in the pixel shader. Look up materials by source.
            normals = mesh[2] if payload is None else payload[:, 3:6]
            draw_mesh += (normals, mesh[3][sources], mesh[4])
            if isinstance(mesh, Mesh):
                flat = mesh.flat_normals
                if colors is not None and payload is not None:
                    colors = payload[:, 6:9]
                draw_mesh = Mesh(draw_mesh, mesh.records, mesh.modes[sources],
                                 None if flat is None else flat[sources], colors)
    grid, depth, pieces = rasterize(xy, plane, triangles, w, h, backend, ortho=ortho,
                                    modes=getattr(draw_mesh, "modes", None))
    inv = 1 / plane if ortho else plane
    result = CameraPass(view[:3], inv, grid, depth, pieces, draw_mesh, sources, scene_faces)
    result.parallel = view[9:12] if ortho else None
    result.local = payload[:, -3:] if local is not None and payload is not None else local
    return result


@dataclass(frozen=True)
class ShadowFit:
    """Immutable light-space bounds for a shot. Use fit_shadow or fit_shadow_scenes."""
    direction: tuple
    low: tuple
    high: tuple

    def __post_init__(self):
        for field, length in (("direction", 3), ("low", 2), ("high", 2)):
            values = getattr(self, field)
            if not isinstance(values, tuple) or len(values) != length:
                raise ValueError(f"ShadowFit.{field} requires a {length}-tuple")
            for x in values:
                validation.number(x, "ShadowFit."+field)
        if not math.isclose(math.hypot(*self.direction), 1., rel_tol=1e-12):
            raise ValueError("ShadowFit requires a unit light direction")
        if any(a > b or not math.isfinite(b-a) for a, b in zip(self.low, self.high)):
            raise ValueError("Invalid shadow bounds")

    def _check_bounds(self, points):
        """Reject unplanned poses, allowing for roundoff in the motion kernels."""
        if len(points):
            lo, hi = np.asarray(self.low), np.asarray(self.high)
            tol = 1e-12 * np.maximum(1., np.maximum(np.abs(lo), np.abs(hi)))
            if not (np.all(points >= lo-tol) and np.all(points <= hi+tol)):
                raise ValueError("Pose exceeds shadow fit. Include this pose or increase padding.")


def _fit_basis(direction, shadow_fit):
    if shadow_fit is None:
        return basis(direction)
    if not isinstance(shadow_fit, ShadowFit):
        raise ValueError("Expected a ShadowFit from fit_shadow or fit_shadow_scenes")
    if not np.allclose(direction, shadow_fit.direction, rtol=0., atol=1e-12):
        raise ValueError("Light direction changed. Recompute the shadow fit.")
    return basis(np.asarray(shadow_fit.direction))


def fit_shadow_scenes(scenes, *, padding=0.):
    """Union the bounds of scene documents or prepared poses, including the floor.

    The main directional light must stay fixed. Padding is in world units
    along both light-plane axes. Only one pose at a time needs to be resident.
    """
    padding = validation.number(padding, "padding", 0)
    if isinstance(scenes, (str, bytes, dict)) or not hasattr(scenes, "__iter__"):
        raise ValueError("Expected an iterable of shadow poses")
    direction = None
    lo, hi = np.full(2, np.inf), np.full(2, -np.inf)
    floor = False
    for scene in scenes:
        pose = prepare(scene)
        env = pose._document["environment"]
        light = unit(np.asarray(env["light"]["direction"], float))
        if direction is None:
            if not math.isclose(math.hypot(*light), 1., rel_tol=1e-12):
                raise ValueError("Shadow fit requires a nonzero directional light")
            direction = light
            matrix = basis(direction)
        elif not np.allclose(light, direction, rtol=0., atol=1e-12):
            raise ValueError("Light direction changed between shadow poses")
        floor |= env["ground"]
        if len(pose.vertices):
            projected = (pose.vertices @ matrix)[:, :2]
            lo = np.minimum(lo, projected.min(0))
            hi = np.maximum(hi, projected.max(0))
    if floor:
        projected = (ground_mesh()[0] @ matrix)[:, :2]
        lo = np.minimum(lo, projected.min(0))
        hi = np.maximum(hi, projected.max(0))
    if direction is None or not np.isfinite(lo).all():
        raise ValueError("Shadow fit needs at least one nonempty pose")
    return ShadowFit(tuple(direction.tolist()), tuple((lo-padding).tolist()), tuple((hi+padding).tolist()))


def fit_shadow(scene, times, *, padding=0.):
    """Fit a shared shadow projection to exact output times in absolute seconds."""
    if isinstance(times, (str, bytes, dict)) or not hasattr(times, "__iter__"):
        raise ValueError("Expected an iterable of sample times")
    base = prepare(scene)
    poses = (prepare(base, time=validation.number(t, "time")) for t in times)
    return fit_shadow_scenes(poses, padding=padding)


def _shadow_projection(v, direction, resolution, shadow_fit=None):
    """Fit all enabled vertices or use one validated projection across a shot."""
    if isinstance(shadow_fit, LiveProjection):
        matrix, center, scale = shadow_fit.parameters(resolution)
        world = v @ matrix
        xy = (world[:, :2] - center) * [scale, -scale] + resolution / 2
        # Only unreferenced noncasters can lie outside this guarded map.
        # Keep their unused coordinates inside the native integer range.
        np.clip(xy, -resolution, 2*resolution, out=xy)
        return matrix, center, scale, xy, world[:, 2]
    matrix = _fit_basis(direction, shadow_fit)
    world = v @ matrix
    if shadow_fit is not None:
        shadow_fit._check_bounds(world[:, :2])
        if resolution <= 8:
            raise ValueError("A fixed shadow fit needs a resolution above 8")
        lo, hi = np.asarray(shadow_fit.low), np.asarray(shadow_fit.high)
    elif len(world):
        # Only light-plane coordinates affect the fit. Reduce each long
        # column directly, including non-casters for the historical default.
        x, y = world[:, 0], world[:, 1]
        lo, hi = np.array([x.min(), y.min()]), np.array([x.max(), y.max()])
    else:
        lo = hi = np.zeros(2)
    center = lo*.5 + hi*.5
    extent = (hi-lo).max()
    scale = (resolution - 8) / extent if extent > 0 and resolution > 8 else 1.
    if not np.isfinite(scale):
        raise ValueError("Invalid shadow scale")
    xy = np.empty((len(world), 2), dtype=world.dtype)
    for i, factor in enumerate((scale, -scale)):
        xy[:, i] = (world[:, i] - center[i]) * factor + resolution / 2
    return matrix, center, scale, xy, world[:, 2]


def reference_shadow_depth(xy, z, faces, resolution):
    """Match JS lighting.js depth on an explicitly shared projection.

    Keep corner zero, include every edge and use float32 for both vertex
    and stored depths. Signed light-space depth starts at minus infinity.
    """
    native.validate_size(resolution, resolution)
    grid = np.floor(xy*16+.5).astype(np.int64)
    z = np.asarray(z, dtype="f4").astype(float)
    oriented = native.orient(grid, faces, True, None)[:, [0, 2, 1]]
    depth = np.full(resolution**2, -np.inf, dtype="f4")
    for start in range(0, len(faces), 1024):
        batch = oriented[start:start+1024]
        tri = grid[batch]
        a, b, c = tri.transpose(1, 0, 2)
        u, v = b-a, c-a
        valid = u[:, 0]*v[:, 1] > u[:, 1]*v[:, 0]
        tri = tri[valid]
        t, x, y = spans(tri, resolution, resolution, inclusive=True)
        if len(t):
            d = _camera_samples(tri, z[batch[valid]], t, x, y)
            np.maximum.at(depth, y*resolution+x, d.astype("f4"))
    return depth


def shadow_pass(mesh, direction, resolution, backend="numpy", *, reference=False, shadow_fit=None):
    """Rasterize current depths, optionally using a shared ShadowFit.

    Pass the normalized light direction. reference=True uses JS edge coverage.
    """
    v, faces, *_ = mesh
    shadow_fit = tracker(shadow_fit)
    if isinstance(shadow_fit, ShadowTracker):
        shadow_fit = shadow_fit.update(mesh, direction, resolution)
        if shadow_fit is None:
            return None
    # Keep the same projection for receivers and casters. Camera culling and
    # doubleSided never decide which winding casts a shadow.
    if isinstance(mesh, Mesh) and np.any(mesh.modes & NO_SHADOW):
        faces = faces[(mesh.modes & NO_SHADOW) == 0]
    matrix, center, scale, xy, z = _shadow_projection(v, direction, resolution, shadow_fit)
    if reference:
        depth = reference_shadow_depth(xy, z, faces, resolution).astype(float)
    else:
        _, depth, _ = rasterize(xy, z, faces, resolution, resolution, backend, shadow=True)

    if native.resolve(backend) == "native":
        return matrix, center, scale, depth, resolution

    def visibility(points, normals):
        local = (points + normals * (1.1 / scale)) @ matrix
        uv = (local[:, :2] - center) * [scale, -scale] + resolution / 2
        inside = np.all((uv >= 1) & (uv < resolution - 1), axis=1)
        x, y = uv[inside].astype(int).T
        lit = np.full(len(uv), 9.)
        lit[inside] = 0
        d = local[inside, 2] + .55 / scale
        for dx, dy in product((-1, 0, 1), repeat=2):
            lit[inside] += d >= depth[(y + dy) * resolution + (x + dx)]
        return lit / 9
    visibility.projection = (matrix, center, scale, depth, resolution)
    return visibility


def render(mesh, camera, env, width=768, height=512, shadows=True, backend="auto", *,
           atmosphere="off", shadow_fit=None, texture_root=None, unlit=False):
    """Render one static RGB frame. The shading model is specific to this demo."""
    native.validate_size(width, height)
    env = validation.environment(env)  # Missing lights and fog get upstream defaults.
    backend = native.resolve(backend)
    shadow = _shadow_for(mesh, env, backend, shadow_fit) if shadows and not unlit else None
    return _draw(mesh, camera, env, width, height, backend, shadow, atmosphere=atmosphere,
                 texture_root=texture_root, unlit=unlit)


def _shadow_for(mesh, env, backend, shadow_fit=None, resolution=1024):
    if not len(mesh[1]):
        return None
    direction = validation.environment(env)["light"]["direction"]
    return shadow_pass(mesh, unit(np.asarray(direction)), resolution, backend, shadow_fit=shadow_fit)


class AnimatedView:
    """Shaded playback in absolute seconds. Construct again after document edits.

    Mesh snapshots share read-only geometry and materials. Every frame performs
    a fresh camera pass and, by default, a full shadow pass. Reuse one view
    for sequential calls. NumPy and older libraries use the original builder.
    Pass shadow_fit=fit_shadow(scene, times) to hold the light projection fixed.
    Set shadow_updates="selective" for exact native regional updates; full is
    the compatibility default. Moving IDs are discovered from prepared records.
    A NumPy backend uses a full draw; unsupported regions fall back safely.
    """

    def __init__(self, scene, width=768, height=512, shadows=True, backend="auto", *,
                 atmosphere="off", shadow_fit=None, texture_root=None, unlit=False,
                 shadow_updates="full", shadow_resolution=1024):
        native.validate_size(width, height)
        self._backend = native.resolve(backend)
        self._unlit = validation.boolean(unlit, "unlit")
        self._atmosphere = medium.quality(atmosphere)
        self._shadow_fit = tracker(shadow_fit)
        self._base = prepare(scene)
        if shadow_updates not in ("full", "selective"):
            raise ValueError("shadow_updates must be full or selective")
        native.validate_size(shadow_resolution, shadow_resolution)
        self._shadow_resolution = shadow_resolution
        self._shadow_cache = None
        if shadow_updates == "selective" and self._backend == "native" and shadows and not unlit:
            if __package__:
                from .shadow_cache import ShadowCache
            else:
                from shadow_cache import ShadowCache
            ids = [self._base.instances[i].object_id for i in self._base.motion_slots]
            self._shadow_cache = ShadowCache(ids, shadow_fit=self._shadow_fit)
        self._textures = TexturePlan(self._base, texture_root)
        doc = self._base.document
        self._camera, self._env = doc["camera"], doc["environment"]
        self._width, self._height, self._shadows = width, height, shadows and not unlit
        self._plan = None
        if self._backend == "native" and hasattr(native._LIB, "motion_normals_v1"):
            if __package__:
                from .animated_mesh import MeshPlan
            else:
                from animated_mesh import MeshPlan
            self._plan = MeshPlan(build(self._base), rotation)

    def mesh_at(self, time):
        """Return a snapshot suitable for render() or a separate ShadowCache."""
        if self._plan is None:
            return build(self._base, time=time)
        return self._plan.sample(time, prepare)

    def _frame(self, time, camera, capture):
        mesh = self.mesh_at(time)
        cam = self._camera if camera is None else camera
        shadow = None
        if self._shadows:
            if self._shadow_cache is not None:
                shadow = self._shadow_cache.update(mesh, self._env, self._shadow_resolution)
            else:
                shadow = _shadow_for(mesh, self._env, self._backend, self._shadow_fit, self._shadow_resolution)
        return _draw(mesh, cam, self._env, self._width, self._height, self._backend,
                     shadow, capture=capture, atmosphere=self._atmosphere, plan=self._textures, unlit=self._unlit)

    def frame(self, time, camera=None):
        """Return an independent Pillow image."""
        return self._frame(time, camera, False)

    def frame_with_ids(self, time, camera=None):
        """Return the image and original-face visibility from the same pass."""
        return self._frame(time, camera, True)

    def frame_with_buffers(self, time, camera=None):
        """Return owned RGB, Visibility and float32 inverse depth from one camera pass."""
        return self._frame(time, camera, "buffers")


class StaticView:
    """Prepare geometry and a shadow map once. Construct again after scene or light edits."""

    def __init__(self, scene, width=768, height=512, shadows=True, backend="auto", *, time=None, atmosphere="off",
                 shadow_fit=None, texture_root=None, unlit=False):
        native.validate_size(width, height)
        self._mesh = build(scene, time=time)
        self.records = self._mesh.records
        self._textures = TexturePlan(self.records, texture_root)
        scene = self.records.document
        self._env = deepcopy(scene.get("environment", {}))
        self._camera = deepcopy(scene["camera"])
        self._backend = native.resolve(backend)
        self._unlit = validation.boolean(unlit, "unlit")
        self._atmosphere = medium.quality(atmosphere)
        self._width, self._height = width, height
        self._shadow = (_shadow_for(self._mesh, self._env, self._backend, shadow_fit)
                        if shadows and not unlit else None)

    def frame(self, camera=None):
        """Return an independent Pillow RGB image."""
        cam = self._camera if camera is None else camera
        return _draw(self._mesh, cam, self._env, self._width, self._height,
                     self._backend, self._shadow, atmosphere=self._atmosphere, plan=self._textures, unlit=self._unlit)

    def frame_with_ids(self, camera=None):
        """Return (image, visibility) using the very same camera pass."""
        cam = self._camera if camera is None else camera
        return _draw(self._mesh, cam, self._env, self._width, self._height,
                     self._backend, self._shadow, capture=True, atmosphere=self._atmosphere, plan=self._textures, unlit=self._unlit)

    def frame_with_buffers(self, camera=None):
        """Return owned RGB, Visibility and float32 inverse depth from one camera pass."""
        cam = self._camera if camera is None else camera
        return _draw(self._mesh, cam, self._env, self._width, self._height,
                     self._backend, self._shadow, capture="buffers",
                     atmosphere=self._atmosphere, plan=self._textures, unlit=self._unlit)


def _draw(mesh, camera, env, width, height, backend, shadow, *, capture=False, atmosphere="off",
          plan=None, texture_root=None, unlit=False):
    mode = medium.quality(atmosphere)
    validation.boolean(unlit, "unlit")
    if mode != "off" and (unlit or validation.orthographic(camera)):
        raise ValueError("Atmosphere requires lit perspective rendering")
    if plan is None and isinstance(mesh, Mesh):
        plan = TexturePlan(mesh.records, texture_root)
    textures = plan.bind(mesh, rotation) if plan is not None else None
    result = camera_pass(mesh, camera, width, height, backend,
                         local=None if textures is None else textures[0])
    if textures is not None:
        textures = (result.local, textures[1])
    eye, inv, grid, _, face = result
    pixels = _shade_rgb(result.draw_mesh, env, width, height, backend, shadow,
                        eye, inv, grid, result.pieces, textures, result.parallel, unlit)
    if mode != "off" and env.get("atmosphere") is not None:
        time = mesh.records.time if isinstance(mesh, Mesh) else 0.
        pixels = medium.apply(pixels, result[3], camera_view(camera, height), env,
                              shadow, time, mode, backend)
    image = Image.fromarray(pixels)
    if capture:
        visible = Visibility(mesh.records, face.reshape(height, width))
        if capture == "buffers":
            return image, visible, result[3].reshape(height, width)
        return image, visible
    return image


def _shade(mesh, env, width, height, backend, shadow, eye, inv, grid, face):
    return Image.fromarray(_shade_rgb(mesh, env, width, height, backend, shadow, eye, inv, grid, face))


def _shade_rgb(mesh, env, width, height, backend, shadow, eye, inv, grid, face, textures=None,
               parallel=None, unlit=False):
    v, faces, normals, ids, materials = mesh
    env = validation.environment(env)
    fog = fog_params(env)
    grad = sky_rows(env, height).astype(float) / 255
    key = env["light"]
    lights = [key] + env.get("lights", [])
    colors = getattr(mesh, "colors", None)
    if (backend == "native" and (parallel is None and not unlit or hasattr(native._LIB, "shade_camera_v2"))
            and (colors is None or hasattr(native._LIB, "shade_colors_v1"))
            and (textures is None or hasattr(native._LIB, "shade_textures_v1"))):
        packed = [np.r_[unit(np.array(light["direction"])),
                        light.get("intensity", 1) * rgb(light.get("color", "#ffffff"))**2.2]
                  for light in lights]
        frame = native.shade(mesh, width, height, eye, inv, grid, face, packed,
                             env.get("reflections") == "studio", shadow, grad, fog, textures,
                             parallel, unlit)
        return frame
    out = np.repeat(grad, width, axis=0)
    hits = np.flatnonzero(face >= 0)
    for i in range(0, len(hits), 65536):
        p = hits[i:i + 65536]
        idx = faces[face[p]]
        weights = barycentric(grid[idx], p % width, p // width)
        if parallel is None:
            weights *= inv[idx]
        weights /= weights.sum(axis=1, keepdims=True)
        point = np.einsum("ij,ijk->ik", weights, v[idx])
        normal = unit(np.einsum("ij,ijk->ik", weights, normals[idx]))
        view = unit(eye - point) if parallel is None else np.broadcast_to(parallel, point.shape)
        if isinstance(mesh, Mesh):
            modes = mesh.modes[face[p]]
            if mesh.flat_normals is not None:
                flat = (modes & FLAT) != 0
                normal[flat] = mesh.flat_normals[face[p[flat]]]
            flip = ((modes & TWO_SIDED) != 0) & (dot(normal, view) < 0)
            normal[flip] *= -1
        m = materials[ids[face[p]]]
        albedo = (m[:, :3]**2.2 if colors is None else
                  np.einsum("ij,ijk->ik", weights, colors[idx]))
        if textures is not None:
            modulate(textures, ids[face[p]], idx, weights, normal, albedo)
        if unlit:
            out[p] = np.clip(albedo, 0, 1)**(1 / 2.2)
            continue
        linear = albedo * (.10 + .18 * np.clip(normal[:, 1:2] * .5 + .5, 0, 1) + m[:, 5:6])
        for j, light in enumerate(lights):
            light_dir = unit(np.array(light["direction"]))
            diffuse = np.maximum(0, dot(normal, light_dir))
            gloss = np.maximum(0, dot(normal, unit(view + light_dir)))**m[:, 4]
            spec = m[:, 3] * gloss * (diffuse > 0)
            visibility = shadow(point, normal) if j == 0 and shadow else 1.
            energy = light.get("intensity", 1) * rgb(light.get("color", "#ffffff"))**2.2
            linear += ((albedo * diffuse[:, None] + spec[:, None]) * energy *
                       np.asarray(visibility)[..., None])
        fresnel = (1 - np.clip(dot(normal, view), 0, 1))**4
        linear += (.13 * fresnel * m[:, 3])[:, None] * [.76, .86, 1.]
        if env.get("reflections") == "studio":
            # A broad strip light in the reflection helps dark curved surfaces read.
            reflected = 2 * dot(view, normal)[:, None] * normal - view
            panel = np.exp(-((reflected[:, 0] + .67) / .13)**2)
            panel *= np.clip((reflected[:, 1] - .02) * 4, 0, 1)
            panel *= np.clip((reflected[:, 2] + .1) * 4, 0, 1)
            linear += (.22 * panel * m[:, 3])[:, None] * [.88, .95, 1.]
        # Roll off highlights gradually to keep shape detail in light materials.
        excess = np.maximum(0, linear - .62)
        tone = np.minimum(.62, linear) + .38 * excess / (.38 + excess)
        display = np.clip(tone, 0, 1)**(1 / 2.2)
        if fog[0] >= 0:
            relative = eye-point
            if parallel is not None:
                relative = view * dot(relative, view)[:, None]
            fraction = _fog_fraction(relative, fog)[:, None]
            display += (fog[2:]/255 - display)*fraction
        out[p] = display
    return np.rint(out.reshape(height, width, 3) * 255).astype(np.uint8)


def camera_options(parser):
    """Use the same view overrides for shaded stills and fast preview."""
    parser.add_argument("--camera-path", action="store_true", help="Sample camera keys at --time")
    for key in ("yaw", "pitch", "distance", "near", "far"):
        parser.add_argument("--"+key, type=float)
    lens = parser.add_mutually_exclusive_group()
    lens.add_argument("--fov", type=float, help="Perspective vertical field of view in degrees")
    lens.add_argument("--ortho-height", type=float, help="Orthographic vertical span in scene units")
    parser.add_argument("--position", type=float, nargs=3, help="Replace the scene camera (looks at origin by default)")
    parser.add_argument("--target", type=float, nargs=3)
    parser.add_argument("--up", type=float, nargs=3, help="Up direction for a position camera")


def camera_override(records, args):
    if args.position is not None:
        if args.camera_path:
            raise ValueError("--position conflicts with --camera-path")
        camera = {"position": args.position}
    else:
        camera = camera_at(records, args.time) if args.camera_path else records.document["camera"]
    if getattr(args, "ortho_height", None) is not None:
        camera.pop("fov", None)
        camera.update(projection="orthographic", ortho_height=args.ortho_height)
    elif args.fov is not None:
        camera.pop("projection", None)
        camera.pop("ortho_height", None)
    for key in ("target", "up", "yaw", "pitch", "distance", "fov", "near", "far"):
        value = getattr(args, key)
        if value is not None:
            camera[key] = value
    return validation.camera(camera)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path, nargs="?", default=Path(__file__).with_name("chess.json"))
    parser.add_argument("-o", "--output", type=Path, default=Path("render.png"))
    parser.add_argument("--width", type=int, default=768)
    parser.add_argument("--height", type=int, default=512)
    parser.add_argument("--time", type=float, default=0., help="Object animation time in seconds")
    camera_options(parser)
    parser.add_argument("--no-fog", action="store_true", help="Disable scene fog for this render")
    parser.add_argument("--depth-png", type=Path, help="Signed orthographic depth relative to target")
    shadows = parser.add_mutually_exclusive_group()
    shadows.add_argument("--unlit", action="store_true", help="Base color only, including PNGs and vertex colors")
    shadows.add_argument("--no-shadows", action="store_true")
    shadows.add_argument("--live-shadows", action="store_true",
                         help="Use a snapped, caster-only fit for this view")
    shadows.add_argument("--shadow-times", nargs="+", type=float, metavar="T",
                         help="Fit shadows to these absolute seconds. Use the same list for each still.")
    parser.add_argument("--atmosphere", choices=medium.MODES, default="off",
                        help="Apply the scene's water or haze after shading (default off)")
    parser.add_argument("--supersample", action="store_true",
                        help="Render at double resolution then filter for smoother edges")
    parser.add_argument("--backend", choices=("auto", "numpy", "hybrid", "native"), default="auto")
    opts = parser.parse_args()
    try:
        backend = native.resolve(opts.backend)
    except RuntimeError as exc:
        parser.error(str(exc))
    k = 2 if opts.supersample else 1
    if not (1 <= k * opts.width <= 2048 and 1 <= k * opts.height <= 2048):
        parser.error("Internal render size must be between 1 and 2048 pixels per axis")
    scene = json.loads(opts.scene.read_text(encoding="utf-8"))
    if opts.no_fog:
        # A missing fog key now means upstream's default fog, so set it to null.
        if scene.get("environment") is None:
            scene["environment"] = {}
        scene["environment"]["fog"] = None
    start = perf_counter()
    try:
        mesh = build(scene, time=opts.time)
    except ValueError as exc:
        parser.error(str(exc))
    ready = perf_counter()
    doc = mesh.records.document
    try:
        camera = camera_override(mesh.records, opts)
    except ValueError as exc:
        parser.error(str(exc))
    try:
        fit = "live" if opts.live_shadows else None
        if opts.shadow_times:
            fit = fit_shadow(mesh.records, opts.shadow_times)
        if opts.depth_png and (opts.supersample or opts.depth_png.resolve() == opts.output.resolve()):
            raise ValueError("Depth PNG needs a separate file and single-sample RGB")
        shadow = None if opts.no_shadows or opts.unlit else _shadow_for(mesh, doc["environment"], backend, fit)
        image = _draw(mesh, camera, doc["environment"], opts.width*k, opts.height*k, backend,
                      shadow, atmosphere=opts.atmosphere, texture_root=opts.scene.resolve().parent,
                      unlit=opts.unlit, capture="buffers" if opts.depth_png else False)
        if opts.depth_png:
            image, _, inv = image
            Image.fromarray(reference_depth(inv, camera)).save(opts.depth_png, format="PNG")
    except ValueError as exc:
        parser.error(str(exc))
    if opts.supersample:
        image = image.resize((opts.width, opts.height), Image.Resampling.LANCZOS)
    end = perf_counter()
    image.save(opts.output, format="PNG")
    visible = sum(obj.visible for obj in mesh.records.instances)
    noun = "object" if visible == 1 else "objects"
    print(f"{backend} backend, {visible} {noun}, {len(mesh[1]):,} triangles. "
          f"Build {ready - start:.3f}s, render {end - ready:.3f}s. Saved {opts.output}")


if __name__ == "__main__":
    main()
