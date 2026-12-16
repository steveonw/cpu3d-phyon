"""Off-screen geometry for fixed-image preview tests on Steps 04 and 04B."""
from unittest.mock import patch

import numpy as np

import cpu3d
from preview import Preview


def insert(doc, positions, faces, size=(768, 512)):
    # Inject the raw test mesh via a single marked box recipe. Keep both
    # checkouts unmodified and never add a test-only type to the public loader.
    field = "_geometry" if hasattr(cpu3d, "_geometry") else "geometry"
    generate = getattr(cpu3d, field)

    def geometry(shape):
        if shape.get("fixture"):
            return np.asarray(positions, float), np.asarray(faces, np.int64)
        return generate(shape)

    marker = dict(id="probe", shape=dict(type="box", fixture=True))
    with patch.object(cpu3d, field, geometry):
        return Preview(dict(doc, objects=doc["objects"]+[marker]), *size)


def offscreen(doc, mode, count=1, crossing=0):
    """One extra object. Only the z values change inside each group."""
    view = cpu3d.camera_view(doc["camera"], 512)
    eye, right, up, back = view[:12].reshape(4, 3)
    far = view[-1]
    if mode == "rejected":
        depth = np.array([far+2, far+2, far+1])
    else:
        depth = np.array([far-2, far-2, far-1])
    depth = np.tile(depth, count)
    depth[2:3*crossing:3] = far+1
    x, y = np.tile([[240, -1], [242, -1], [241, 1]], (count, 1)).T
    # Float32 local storage and normals are prepared as for real objects.
    v = eye - np.outer(depth, back) + np.outer(x, right) + np.outer(y, up)
    faces = np.arange(len(v)).reshape(-1, 3)
    if mode == "unused":
        v = np.vstack((v, eye + back))
    return insert(doc, v, faces)
