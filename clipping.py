"""Camera clipping shared by the shaded renderer and the native preview fallback.

Clip distances are linear in undivided camera coordinates. Only straddling
triangles enter the polygon loop. Their vertices remain grouped by source face.
"""
import numpy as np


def _cut(rows, owner, axis, bound, sign):
    """One Sutherland-Hodgman pass over a packed list of polygons.

    Each row starts with (right, up, depth) of eye minus world position.
    For side planes the bound is a slope times depth. The rest of the row is
    a payload such as RGB or world position and normal.
    """
    plane = bound if axis == 2 else bound * rows[:, 2]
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
    hit[:, axis] = bound if axis == 2 else bound * hit[:, 2]
    out[stop[cross]-1] = hit
    return out, np.repeat(owner, counts)


def _clip(x, y, z, faces, codes, planes, attributes):
    if faces.size and (faces.min() < 0 or faces.max() >= len(z)):
        raise ValueError("Out-of-range mesh index")
    flags = codes[faces]
    accepted = ~np.any(flags, axis=1)
    # A common outside bit rejects the whole face, even behind the eye.
    crossing = np.flatnonzero(~accepted & (np.bitwise_and.reduce(flags, axis=1) == 0))
    indices = faces[crossing].ravel()
    owner = np.repeat(crossing, 3)
    inside = codes == 0
    values = np.column_stack((x, y, z, *attributes))
    rows = values[indices]
    for plane in planes:
        rows, owner = _cut(rows, owner, *plane)

    # Keep uncut vertices shared. Each surviving polygon adds n-2 consecutive
    # pieces at its original submission position, even across batch boundaries.
    lengths = np.bincount(owner, minlength=len(faces))
    counts = np.maximum(lengths-2, 0) + accepted
    sources = np.repeat(np.arange(len(faces)), counts)
    direct = accepted[sources]
    triangles = np.empty((len(sources), 3), np.int64)
    slots = inside.cumsum() - 1
    triangles[direct] = slots[faces[accepted]]
    fan = sources[~direct]
    start = (lengths.cumsum()-lengths)[fan] + inside.sum()
    offset = np.flatnonzero(~direct) - (counts.cumsum()-counts)[fan]
    triangles[~direct] = np.column_stack((start, start+1+offset, start+2+offset))
    vertices = np.concatenate((values[inside], rows))
    return vertices, triangles, sources


def project(vertices, faces, attributes, view, w, h):
    """Return pre-snap pixel coordinates, inverse depths, faces, sources, payload.

    With no clipping, sources and payload are None and the caller reuses its
    original arrays. Clipping occurs before the perspective divide and snap.
    """
    eye, right, up, back = view[:12].reshape(4, 3)
    focal, near, far = view[12:]
    rel = eye - vertices

    def component(axis):
        return rel[:, 0]*axis[0] + rel[:, 1]*axis[1] + rel[:, 2]*axis[2]

    x, y, z = component(right), component(up), component(back)
    if not (np.isfinite(x).all() and np.isfinite(y).all() and np.isfinite(z).all()):
        raise ValueError("Nonfinite camera coordinates")
    # The upstream guard extends to +/-8 in normalized device coordinates.
    # X and Y use eye minus vertex, so left and bottom have the positive sign.
    gx, gy = 64*w/focal, 64*h/focal
    planes = ((2, near, 1), (2, far, -1), (0, gx, -1), (0, -gx, 1),
              (1, gy, -1), (1, -gy, 1))
    codes = ((z < near).astype(np.uint8) | ((z > far).astype(np.uint8) << 1)
             | ((x > gx*z).astype(np.uint8) << 2) | ((x < -gx*z).astype(np.uint8) << 3)
             | ((y > gy*z).astype(np.uint8) << 4) | ((y < -gy*z).astype(np.uint8) << 5))
    sources = payload = None
    if codes.any():
        data, faces, sources = _clip(x, y, z, faces, codes, planes, attributes)
        x, y, z = data[:, :3].T
        if not np.isfinite(data).all() or np.any(z <= 0):
            raise ValueError("Invalid clipping result")
        payload = data[:, 3:]
    inv = 1 / z
    scale = focal * inv
    xy = np.column_stack((w*8 - scale*x, h*8 + scale*y)) / 16
    return xy, inv, faces, sources, payload
