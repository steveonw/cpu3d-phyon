"""Phone-only planar sampling experiment for the white, fully emissive display."""
from pathlib import Path

import numpy as np
from PIL import Image

import cpu3d as c
from clipping import project

SCREEN = "examples/textures/screen.png"


def load_screen(root=Path(__file__).resolve().parents[2]):
    with Image.open(root/SCREEN) as image:
        return np.asarray(image.convert("RGB"))


def bilinear(image, uv):
    """Clamp at the edges. Coordinates address texel centers, with V down."""
    h, w = image.shape[:2]
    xy = uv * [w, h] - .5
    corner = np.floor(xy).astype(np.int64)
    ax, ay = np.split(xy-corner, 2, axis=1)
    x0, y0 = np.clip(corner, 0, [w-1, h-1]).T
    x1, y1 = np.clip(corner+1, 0, [w-1, h-1]).T
    # Differences preserve constant colors exactly before truncation to bytes.
    left = image[y0, x0].astype(float)
    top = left + ax*(image[y0, x1]-left)
    left = image[y1, x0].astype(float)
    bottom = left + ax*(image[y1, x1]-left)
    return top + ay*(bottom-top)


def map_screen(image, visibility, camera, texture):
    """Write only display pixels, using original winning triangles and current pose."""
    records = visibility.records
    display = records.instances[25]
    if display.object_id != "obj_26":
        raise ValueError("Expected the unchanged Phone example")
    start, end = display.face_range
    y, x = np.nonzero((visibility.faces >= start) & (visibility.faces < end))
    if not len(x):
        return
    h, w = visibility.faces.shape
    local, faces = records.geometries[display.geometry_id]
    world = records.vertices[slice(*display.vertex_range)]
    uv = (local[:, :2] - local[:, :2].min(0)) / np.ptp(local[:, :2], axis=0)
    uv[:, 1] = 1 - uv[:, 1]
    xy, inv, triangles, sources, payload = project(world, faces, (uv,), c.camera_view(camera, h), w, h)
    winners = visibility.faces[y, x] - start
    if sources is None:
        grid = np.floor(xy*16+.5).astype(np.int64)
    else:
        # A clipped source face may have several pieces with distinct UVs.
        grid, _, pieces = c.rasterize(xy, inv, triangles, w, h)
        piece = pieces.reshape(h, w)[y, x]
        if np.any(piece < 0) or not np.array_equal(sources[piece], winners):
            raise ValueError("Display clipping changed the visible surface")
        winners = piece
        if payload is not None:
            uv = payload
    for lo in range(0, len(x), 65536):
        section = slice(lo, lo+65536)
        xs, ys = x[section], y[section]
        tri = triangles[winners[section]]
        weights = c.barycentric(grid[tri], xs, ys) * inv[tri]
        weights /= weights.sum(axis=1, keepdims=True)
        samples = np.einsum("ij,ijk->ik", weights, uv[tri])
        image[ys, xs] = bilinear(texture, samples).astype("u1")
