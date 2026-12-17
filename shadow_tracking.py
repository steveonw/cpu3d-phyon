"""Live directional shadow fitting, adapted from alparn/cpu3d (LICENSE-cpu3d).

Use the upstream main map's quantization, hysteresis and both snap steps.
The Python renderer has one map. Keep the whole caster set in it, including
off-camera objects. Measure the posed vertices so wind also fits.
"""
from dataclasses import dataclass
import math

import numpy as np

if __package__:
    from .scene_records import Mesh, NO_SHADOW
else:
    from scene_records import Mesh, NO_SHADOW


def _sphere(vertices):
    center = (vertices.max(0) + vertices.min(0)) * .5
    offset = vertices - center
    radius = math.sqrt(np.einsum("ij,ij->i", offset, offset).max())
    return center, radius


def _casters(mesh):
    v, faces = mesh[:2]
    if not isinstance(mesh, Mesh):
        if len(faces):
            yield v
        return
    for obj in mesh.records.instances:
        first, end = obj.face_range
        if first < end and not (mesh.modes[first] & NO_SHADOW):
            yield v[slice(*obj.vertex_range)]
    if len(faces) > len(mesh.records.faces):
        yield v[len(mesh.records.vertices):]  # renderer's appended floor


def _radius(required, previous):
    # Grow immediately, shrink only after crossing the lower threshold.
    if previous and previous/1.6 < required <= previous:
        return previous
    return 1.25 ** math.ceil(math.log(required)/math.log(1.25))


@dataclass(frozen=True)
class LiveProjection:
    direction: tuple
    center: tuple
    radius: float

    def parameters(self, resolution):
        light = np.asarray(self.direction)
        up = [0, 1, 0] if abs(light[1]) < .95 else [1, 0, 0]
        right = np.cross(up, light)
        right /= math.hypot(*right)
        matrix = np.stack((right, np.cross(light, right), light), axis=1)
        scale = resolution / (2*self.radius)
        # Snap the light-plane origin to a whole texel after snapping the
        # world center. Python projects relative to the middle of the map.
        uv = np.asarray(self.center) @ matrix[:, :2]
        origin = np.floor((uv-self.radius)*scale) / scale
        return matrix, origin+self.radius, scale


class ShadowTracker:
    """One history per stream. Pass to shadow_fit and reset at a shot boundary.

    Replaying frames in a different order can select a different size inside
    the hysteresis band. Use fit_shadow for order-independent playback.
    """
    def __init__(self):
        self.reset()

    def reset(self):
        self.current = None

    def update(self, mesh, direction, resolution=1024):
        if not math.isclose(math.hypot(*direction), 1., rel_tol=1e-12):
            raise ValueError("Live shadows require a unit light direction")
        if resolution <= 8:
            raise ValueError("Live shadows require a resolution above 8")
        low, high = np.full(3, np.inf), np.full(3, -np.inf)
        spheres = []
        for vertices in _casters(mesh):
            center, radius = _sphere(vertices)
            spheres.append((*center, radius))
            low = np.minimum(low, center-radius)
            high = np.maximum(high, center+radius)
        if not spheres:
            self.reset()
            return None
        light = tuple(float(x) for x in direction)
        prior = self.current
        last = prior.radius if prior and prior.direction == light else None
        required = max(math.hypot(*(high-low))*.5, 1e-9)
        if not math.isfinite(required):
            raise ValueError("Invalid caster extent")
        radius = _radius(required, last)
        spheres = np.asarray(spheres)
        # In a wide single map, snapping can push an extreme caster over
        # the edge. Grow one step if a bounding disc reaches the PCF border.
        while True:
            step = radius/16
            center = np.floor(((low+high)*.5)/step+.5)*step
            layout = LiveProjection(light, tuple(center.tolist()), radius)
            basis, uv, scale = layout.parameters(resolution)
            spans = np.abs(spheres[:, :3] @ basis[:, :2] - uv) + spheres[:, 3:4]
            if np.max(spans) <= radius - 2/scale:
                self.current = layout
                return layout
            radius *= 1.25


def tracker(option):
    if isinstance(option, str):
        if option != "live":
            raise ValueError("Expected shadow_fit='live', ShadowTracker, ShadowFit or None")
        return ShadowTracker()
    return option
