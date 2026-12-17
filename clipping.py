"""Camera clipping shared by the shaded renderer and the native preview fallback.

Clip distances are linear in undivided camera coordinates. Only straddling
triangles enter the polygon loop. Their vertices remain grouped by source face.
"""
import numpy as np


def _cut(rows, owner, axis, bound, sign, ortho=False):
    """One Sutherland-Hodgman pass over a packed list of polygons.

    Each row starts with (right, up, depth) of eye minus world position.
    Perspective side bounds scale with depth. Orthographic bounds stay fixed. The rest of the row is
    a payload such as RGB or world position and normal.
    """
    plane = bound if axis == 2 or ortho else bound * rows[:, 2]
    dist = sign * (rows[:, axis] - plane)
    if np.all(dist >= 0):
        return rows, owner

    # Close each polygon independently, including any short degenerate rings.
    last = np.r_[np.flatnonzero(owner[1:] != owner[:-1]), len(owner)-1]
    following = np.arange(1, len(rows)+1)
    following[last] = np.r_[0, last[:-1]+1]
    other = dist[following]
    keep = dist >= 0
    # A point on the plane is emitted once, never again as an intersection.
    cross = ((dist < 0) & (other > 0)) | ((dist > 0) & (other < 0))
    counts = keep.astype(np.intp) + cross
    stop = counts.cumsum()
    out = np.empty((stop[-1], rows.shape[1]), dtype=np.float64)
    out[(stop-counts)[keep]] = rows[keep]

    # Start at the same endpoint for either winding of a shared edge. Choosing
    # the closer endpoint also reduces cancellation on long edges.
    i = np.flatnonzero(cross)
    j = following[i]
    swap = (np.abs(dist[i]) > np.abs(dist[j])) | (dist[i] == -dist[j]) & (dist[i] > 0)
    i, j = np.where(swap, j, i), np.where(swap, i, j)
    t = dist[i] / (dist[i] - dist[j])
    hit = rows[i] + (rows[j] - rows[i]) * t[:, None]
    hit[:, axis] = bound if axis == 2 or ortho else bound * hit[:, 2]
    out[stop[cross]-1] = hit
    return out, np.repeat(owner, counts)


def _clip(x, y, z, faces, codes, planes, attributes):
    if faces.size and (faces.min() < 0 or faces.max() >= len(z)):
        raise ValueError("Out-of-range mesh index")
    a, b, c = codes[faces].T
    accepted = (a | b | c) == 0
    # A common outside bit rejects the whole face, even behind the eye.
    crossing = np.flatnonzero(~accepted & ((a & b & c) == 0))
    indices = faces[crossing].ravel()
    owner = np.repeat(np.arange(len(crossing)), 3)
    inside = codes == 0
    values = np.column_stack((x, y, z, *attributes))
    rows = values[indices]
    for plane in planes:
        rows, owner = _cut(rows, owner, *plane)

    # Keep uncut vertices shared. Each surviving polygon adds n-2 consecutive
    # pieces at its original submission position, even across batch boundaries.
    lengths = np.bincount(owner, minlength=len(crossing))
    pieces = np.maximum(lengths-2, 0)
    counts = accepted.astype(np.intp)
    counts[crossing] = pieces
    sources = np.repeat(np.arange(len(faces)), counts)
    slots = inside.cumsum() - 1
    triangles = slots[faces.take(sources, axis=0)]
    retained = np.flatnonzero(inside)
    if len(crossing):
        offset = np.arange(pieces.sum()) - np.repeat(pieces.cumsum()-pieces, pieces)
        fan = np.repeat(counts.cumsum()[crossing]-pieces, pieces) + offset
        start = len(retained) + np.repeat(lengths.cumsum()-lengths, pieces)
        triangles[fan] = np.column_stack((start, start+1+offset, start+2+offset))
    vertices = np.concatenate((values.take(retained, axis=0), rows))
    return vertices, triangles, sources


def _coordinates(vertices, view):
    eye, right, up, back = view[:12].reshape(4, 3)
    rel = eye - vertices

    def component(axis):
        return rel[:, 0]*axis[0] + rel[:, 1]*axis[1] + rel[:, 2]*axis[2]

    x, y, z = component(right), component(up), component(back)
    if not (np.isfinite(x).all() and np.isfinite(y).all() and np.isfinite(z).all()):
        raise ValueError("Nonfinite camera coordinates")
    return x, y, z


def _planes(view, w, h, ortho=False):
    focal, near, far = view[12:]
    # The upstream guard extends to +/-8 in normalized device coordinates.
    # X and Y use eye minus vertex, so left and bottom have the positive sign.
    gx, gy = 64*w/focal, 64*h/focal
    planes = ((2, near, 1), (2, far, -1), (0, gx, -1), (0, -gx, 1),
              (1, gy, -1), (1, -gy, 1))
    return tuple((*p, True) for p in planes) if ortho else planes


def project(vertices, faces, attributes, view, w, h, *, ortho=False):
    """Return pixels, depth planes, faces, sources and clipped attributes.

    Interpolate axial depth for parallel rays and reciprocal depth for perspective.

    With no clipping, sources and payload are None and the caller reuses its
    original arrays. Clipping occurs before the perspective divide and snap.
    """
    x, y, z = _coordinates(vertices, view)
    focal, near, far = view[12:]
    planes = _planes(view, w, h, ortho)
    gx, gy = planes[2][1], planes[4][1]
    extent = 1 if ortho else z
    codes = ((z < near).astype(np.uint8) | ((z > far).astype(np.uint8) << 1)
             | ((x > gx*extent).astype(np.uint8) << 2) | ((x < -gx*extent).astype(np.uint8) << 3)
             | ((y > gy*extent).astype(np.uint8) << 4) | ((y < -gy*extent).astype(np.uint8) << 5))
    sources = payload = None
    if codes.any():
        data, faces, sources = _clip(x, y, z, faces, codes, planes, attributes)
        x, y, z = data[:, :3].T
        if not np.isfinite(data).all() or np.any(z <= 0):
            raise ValueError("Invalid clipping result")
        payload = data[:, 3:]
    plane = z if ortho else 1 / z
    scale = focal if ortho else focal * plane
    xy = np.column_stack((w*8 - scale*x, h*8 + scale*y)) / 16
    return xy, plane, faces, sources, payload


class PreviewBuffer:
    """Native projection slots followed by reusable space for crossing polygons.

    The prepared preview owns the validated topology. Each range is a vertex
    start and a half-open face interval, including flat-expanded vertices.
    """
    def __init__(self, n, nf, ranges):
        self.starts = np.array([r[0] for r in ranges], dtype=np.intp)
        self.ranges = ranges
        self.codes = np.empty(n, np.uint8)
        self.grid = np.empty((n, 2), np.int64)
        self.inv = np.empty(n)
        self.colors = np.empty((n, 3))
        self.source = np.arange(nf, dtype=np.int64)

    def _append(self, rows, focal, w, h, ortho):
        n = len(self.codes)
        size = n + len(rows)
        if size > len(self.grid):
            # A close-up may need many more pieces than the previous frame.
            # Keep exactly the largest request, without reserving worst-case space.
            for attr in ("grid", "inv", "colors"):
                old = getattr(self, attr)
                new = np.empty((size, *old.shape[1:]), dtype=old.dtype)
                new[:n] = old[:n]
                setattr(self, attr, new)
        x, y, z = rows[:, :3].T
        if not np.isfinite(rows).all() or np.any(z <= 0):
            raise ValueError("Invalid clipping result")
        self.inv[n:size] = z if ortho else 1 / z
        scale = focal if ortho else focal * self.inv[n:size]
        self.grid[n:size, 0] = np.floor(w*8 - scale*x + .5)
        self.grid[n:size, 1] = np.floor(h*8 + scale*y + .5)
        self.colors[n:size] = rows[:, 3:]

    def clip(self, vertices, faces, view, w, h, *, ortho=False):
        """Reuse the native projection. Only mixed ranges need face tests."""
        affected = np.bitwise_or.reduceat(self.codes, self.starts)
        common = np.bitwise_and.reduceat(self.codes, self.starts)
        counts = np.ones(len(faces), dtype=np.intp)
        mixed = []
        for slot in np.flatnonzero(affected):
            _, first, stop = self.ranges[slot]
            if common[slot]:
                counts[first:stop] = 0
                continue
            a, b, c = self.codes[faces[first:stop]].T
            counts[first:stop] = (a | b | c) == 0
            cross = np.flatnonzero(((a | b | c) != 0) & ((a & b & c) == 0))
            if len(cross):
                mixed.append(first + cross)

        if not mixed:
            if counts.all():  # An unused vertex was outside the guard.
                return faces, self.source
            sources = np.flatnonzero(counts).astype(np.int64, copy=False)
            return faces.take(sources, axis=0), sources

        crossing = np.concatenate(mixed)
        indices = faces[crossing].ravel()
        rows = np.column_stack((*_coordinates(vertices[indices], view), self.colors[indices]))
        owner = np.repeat(np.arange(len(crossing)), 3)
        for plane in _planes(view, w, h, ortho):
            rows, owner = _cut(rows, owner, *plane)
        self._append(rows, view[12], w, h, ortho)

        # Expand in submission order, then overwrite only the slots for fans.
        lengths = np.bincount(owner, minlength=len(crossing))
        pieces = np.maximum(lengths-2, 0)
        counts[crossing] = pieces
        sources = np.repeat(self.source, counts)
        triangles = faces.take(sources, axis=0)
        offsets = np.arange(pieces.sum()) - np.repeat(pieces.cumsum()-pieces, pieces)
        slots = np.repeat(counts.cumsum()[crossing]-pieces, pieces) + offsets
        roots = len(vertices) + np.repeat(lengths.cumsum()-lengths, pieces)
        triangles[slots] = np.column_stack((roots, roots+1+offsets, roots+2+offsets))
        return triangles, sources
