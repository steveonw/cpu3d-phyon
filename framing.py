"""Find and verify temporary perspective shots at the requested raster size."""
from copy import deepcopy
from itertools import product
import math

import numpy as np

if __package__:
    from . import cpu3d as c
    from . import validation
    from .clipping import project
else:
    import cpu3d as c
    import validation
    from clipping import project


def _pixels(value, field, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{field} must be an integer in {low}..{high}")
    return value


def _selection(records, ids, name):
    if (ids is None) == (name is None):
        raise ValueError("Pass either ids or name")
    if name is not None:
        if type(name) is not str or not name:
            raise ValueError("name must be a nonempty string")
        ids = [o["id"] for o in records._document["objects"] if o.get("name") == name]
        if len(ids) != 1:
            return None, dict(reason="ambiguous" if ids else "missing", name=name, matches=ids)
    if type(ids) in (str, int):
        ids = [ids]
    if not isinstance(ids, (list, tuple)) or not ids or any(type(i) not in (int, str) for i in ids):
        raise ValueError("Expected a stable integer or string ID or a nonempty list of IDs")
    # Keys retain their types, so 1 and "1" can be framed together.
    ids = list(dict.fromkeys(ids))
    lookup = {obj.object_id: obj for obj in records.instances}
    for key in ids:
        obj = lookup.get(key)
        if obj is None:
            return None, dict(reason="missing", id=key)
        if not obj.visible:
            return None, dict(reason="hidden", id=key)
        if obj.bounds is None or obj.face_range[0] == obj.face_range[1]:
            return None, dict(reason="empty", id=key)
    return ids, None


def _directions(cam, search):
    """Prefer the authored direction. Try alternatives relative to its local up."""
    _, right, up, back = np.array(c.camera_vectors(cam)[0]).reshape(4, 3)
    yield back, up
    if search:
        for angle in (30, -30, 60, -60, 90, -90, 135, -135, 180):
            theta = math.radians(angle)
            yield back*math.cos(theta)+right*math.sin(theta), up
        for angle in (30, -30, 60, -60):
            theta = math.radians(angle)
            yield (back*math.cos(theta)+up*math.sin(theta),
                   up*math.cos(theta)-back*math.sin(theta))


def _fit(objects, cam, w, h, margin, search):
    """Fit the group corners by perspective distance or orthographic span."""
    lo, hi = np.asarray([o.bounds for o in objects]).transpose(1, 0, 2)
    lo, hi = lo.min(axis=0), hi.max(axis=0)
    center = lo*.5+hi*.5
    corners = np.array(list(product(*zip(lo, hi))))-center
    ortho = validation.orthographic(cam)
    fov = cam.get("fov", 55)
    focal = h*.5/math.tan(math.radians(fov/2))
    # Leave room for the rasterizer's 1/16 pixel grid, even at zero margin.
    half = np.array([w, h])*.5-margin-1/16
    for back, up in _directions(cam, search):
        right = np.cross(up, back)
        spread = np.abs(corners @ np.stack([right, up], axis=1))
        z = corners @ back
        radius = max(float(np.max(hi-lo)), 1e-6)
        if ortho:
            lens = dict(projection="orthographic", ortho_height=max(1e-9, float((spread/half).max()*h)))
            distance = radius*2
        else:
            lens = dict(fov=fov)
            distance = max(float(np.max(spread*focal/half+z[:, None])), float(z.max())+.01*radius)
        # Do not inherit an orbit near plane that could cut through a close target.
        near = min(.01, (distance-float(z.max()))*.25)
        far = max(200., distance*2+radius, cam.get("far", 0))
        yield validation.camera(dict(position=(center+distance*back).tolist(),
                                     target=center.tolist(), up=up.tolist(), **lens,
                                     near=near, far=far))


def _planes(vertices, view, w, h, ortho=False):
    """Use the real viewport, not the wider clipping guard used by the rasterizer."""
    eye, right, up, back = view[:12].reshape(4, 3)
    rel = eye-vertices
    z = rel @ back
    f, near, far = view[12:]
    x, y = (rel @ right)*f, (rel @ up)*f
    extent = 1 if ortho else z
    crossed = []
    for key, outside in (("near", z < near), ("far", z > far),
                         ("left", x > 8*w*extent), ("right", -x > 8*w*extent),
                         ("top", -y > 8*h*extent), ("bottom", y > 8*h*extent)):
        if outside.all():
            return [key], True
        if outside.any():
            crossed.append(key)
    return crossed, False


def _box(rows, w, h):
    boxes = [r["bbox"] for r in rows if r["bbox"] is not None]
    if not boxes:
        return dict(bbox=None, margin=None)
    l, t, r, b = zip(*boxes)
    box = [int(min(l)), int(min(t)), int(max(r)), int(max(b))]
    return dict(bbox=box, margin=min(box[0], box[1], w-box[2], h-box[3]))


class Framer:
    """Reusable search for one scene snapshot and raster size. Results are JSON data.

    Calls with no time use the original snapshot time, even after a seek.
    Make a new Framer after editing the scene. Use a single caller per instance.
    """
    def __init__(self, scene, width=768, height=512, *, backend="auto", texture_root=None):
        self.width = _pixels(width, "width", 1, 8192)
        self.height = _pixels(height, "height", 1, 8192)
        self.base = c.prepare(scene)
        self.backend = c.native.resolve(backend)
        self._options = {} if texture_root is None else dict(texture_root=texture_root)
        self._player = None
        self._slots = {o.object_id: i for i, o in enumerate(self.base.instances)}
        self._modes = self.base.face_modes()

    def _pose(self, time):
        if self.backend == "native":
            if self._player is None:
                if __package__:
                    from .preview import Preview
                else:
                    from preview import Preview
                self._player = Preview(self.base, self.width, self.height, **self._options)
            self._player.seek(time)
        elif self._player is None or self._player.records.time != time:
            # The compiled preview is optional. Use the same face-ID interface.
            self._player = c.StaticView(self.base, self.width, self.height, False,
                                        self.backend, time=time)
        return self._player.records

    def _measure(self, obj, view, visible, report, margin, min_visible, min_pixels, ortho):
        records = visible.records
        w, h = self.width, self.height
        v0, v1 = obj.vertex_range
        faces = slice(*obj.face_range)
        # Reuse sampled vertices and actual face winding. Drawing just this
        # object leaves out the ground, every neighbor and all group mates.
        vertices = records.vertices[v0:v1]
        triangles = records.faces[faces]-v0
        xy, plane, pieces, sources, _ = project(vertices, triangles, (), view, w, h, ortho=ortho)
        modes = self._modes[faces]
        if sources is not None:
            modes = modes[sources]
        _, _, owner = c.rasterize(xy, plane, pieces, w, h, self.backend, modes=modes, ortho=ortho)
        alone = owner.reshape(h, w) >= 0
        isolated = int(alone.sum())
        planes, outside = _planes(vertices[np.unique(triangles)], view, w, h, ortho)
        won = report[obj.object_id]
        pixels = int(won["pixels"])
        fraction = pixels/isolated if isolated else 0.
        bounds = _box([won], w, h)
        blockers = []
        if pixels < isolated:
            hits = visible.faces[alone]
            slots = np.full(hits.shape, -1, dtype=int)
            present = hits >= 0
            slots[present] = records.face_instance[hits[present]]
            for slot, count in zip(*np.unique(slots, return_counts=True)):
                if slot != self._slots[obj.object_id]:
                    blockers.append(dict(id=records.instances[slot].object_id if slot >= 0 else None,
                                         pixels=int(count)))
        if not isolated:
            reason = "outside" if outside else "no_coverage"
        elif not pixels:
            reason = "occluded"
        elif planes:
            reason = "clipped"
        elif bounds["margin"] < margin:
            reason = "margin"
        elif pixels < min_pixels:
            reason = "too_small"
        elif fraction < min_visible:
            reason = "obstructed"
        else:
            reason = None
        return dict(id=obj.object_id, pixels=pixels, **bounds, isolated_pixels=isolated,
                    visible_fraction=fraction, blockers=blockers, planes=planes, reason=reason)

    def _run(self, ids, name, time, margin, min_visible, min_pixels, camera, search, inspect):
        w, h = self.width, self.height
        time = self.base.time if time is None else float(validation.number(time, "time"))
        margin = _pixels(margin, "margin", 0, (min(w, h)-1)//2)
        min_visible = validation.number(min_visible, "min_visible", 0, 1)
        min_pixels = _pixels(min_pixels, "min_pixels", 1, w*h)
        validation.boolean(search, "search")
        criteria = dict(time=time, width=w, height=h, requested_margin=margin,
                        min_visible=min_visible, min_pixels=min_pixels)
        ids, failure = _selection(self.base, ids, name)
        if failure:
            return dict(**criteria, ok=False, camera=None, attempts=0, subjects=[],
                        pixels=0, bbox=None, margin=None, **failure)
        records = self._pose(time)
        objects = [records.instances[self._slots[i]] for i in ids]
        start = c.camera_at(records, time) if camera is None else validation.camera(deepcopy(camera))
        candidates = [start] if inspect else _fit(objects, start, w, h, margin, search)
        best = score = None
        for attempt, cam in enumerate(candidates, 1):
            _, visible = self._player.frame_with_ids(cam)
            report = visible.report()
            view = c.camera_view(cam, h)
            rows = [self._measure(o, view, visible, report, margin, min_visible, min_pixels,
                                  validation.orthographic(cam))
                    for o in objects]
            failures = [row["reason"] for row in rows if row["reason"]]
            total = sum(r["pixels"] for r in rows)
            # Stop at the first passing direction. Otherwise report the best
            # failed shot, prioritizing the number of successful group members.
            rank = (-len(failures), min(r["visible_fraction"] for r in rows), total)
            if score is None or rank > score:
                score = rank
                best = dict(**criteria, ok=not failures, reason=failures[0] if failures else None,
                            camera=cam, subjects=rows, pixels=total, **_box(rows, w, h))
            if not failures:
                break
        best["attempts"] = attempt
        return best

    def frame(self, ids=None, *, name=None, time=None, margin=0, min_visible=.5,
              min_pixels=1, camera=None, search=True):
        """Fit the current subject bounds, then verify every selected object.

        camera supplies an optional direction, up and FOV. By default use the
        authored camera path. search=False keeps the preferred direction.
        """
        return self._run(ids, name, time, margin, min_visible, min_pixels, camera, search, False)

    def inspect(self, camera, ids=None, *, name=None, time=None, margin=0,
                min_visible=.5, min_pixels=1):
        """Measure an existing shot without refitting it. None uses the camera path."""
        return self._run(ids, name, time, margin, min_visible, min_pixels, camera, False, True)


def main(argv=None):
    """Print a JSON report. Exit 1 when no candidate passed the requested checks."""
    import argparse
    import json
    from pathlib import Path

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("--id", dest="ids", action="append", help="string ID, repeat for groups")
    parser.add_argument("--integer-id", dest="ids", action="append", type=int)
    parser.add_argument("--name", help="unique, case-sensitive object name")
    parser.add_argument("--width", default=768, type=int)
    parser.add_argument("--height", default=512, type=int)
    parser.add_argument("--time", default=0., type=float)
    parser.add_argument("--margin", default=0, type=int)
    parser.add_argument("--min-visible", default=.5, type=float)
    parser.add_argument("--min-pixels", default=1, type=int)
    parser.add_argument("--inspect", action="store_true", help="check the authored shot without moving")
    args = parser.parse_args(argv)
    try:
        f = Framer(json.loads(args.scene.read_bytes()), args.width, args.height)
        options = dict(ids=args.ids, name=args.name, time=args.time, margin=args.margin,
                       min_visible=args.min_visible, min_pixels=args.min_pixels)
        shot = f.inspect(None, **options) if args.inspect else f.frame(**options)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(json.dumps(shot, indent=2, allow_nan=False))
    return 0 if shot["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
