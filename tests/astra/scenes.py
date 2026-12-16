"""Deterministic geometry and explicit pose sequences. No timeline evaluator."""
from copy import deepcopy
import json
import math
from pathlib import Path

COLORS = ("#bb553a", "#80b8c2", "#d5a445", "#447363")
CAMERA = dict(yaw=0, pitch=16, distance=9., target=[0, 0, 0])
ENV = dict(light=dict(direction=[-.5, .9, .6], intensity=1.05, color="#fff0dc"),
           lights=[dict(direction=[.35, .45, -.9], color="#cfe0ff", intensity=.55)],
           reflections="studio", ground=False, fog=None)


def box(key, xyz, size, color=0, angle=0):
    w, h, d = size
    return dict(id=key, position=list(xyz), rotation=[0, angle, 0],
                shape=dict(type="box", width=w, height=h, depth=d),
                material=dict(color=COLORS[color % 4], specular=.35, shininess=32))


def room():
    return [box("wall", [0, 1, -3], [13, 8, .2], 1),
            box("floor", [0, -1.6, 1], [13, .2, 9], 3),
            box("pillar", [2, 0, -.7], [1.6, 3, 1.2], 2, 25)]


def objects(name, i=0):
    if name == "room":
        return room()
    if name == "fine":
        result = []
        for row in range(18):
            for col in range(25):
                p = [(.48*col-5.76), 0, .43*row-3.65]
                item = box(row*25+col, p, [1]*3, row+col)
                item["shape"] = dict(type="cylinder", radiusTop=.155, radiusBottom=.19,
                                     height=1.2+.55*math.sin(row+col), segments=32)
                result.append(item)
        return result
    if name == "overlap":
        # Two coincident layers in every cell, then slats in front.
        result = []
        for i in range(35):
            xyz = [(i%7-3)*1.4, (i//7-2)*1.25, (i%3)*.3]
            for layer in (0, 1):
                result.append(box(1000-2*i-layer, xyz, [1.6, 1.5, .5], i+layer, 20))
        for i in range(17):
            result.append(box("slat"+str(i), [(i-8)*.56, 0, 2], [.18, 6, .24], i))
        return result
    if name in ("motion", "shadow_motion"):
        t = i*math.pi/6
        return room() + [box("slider", [2.9*math.sin(t), -.55, .8],
                             [1.5, 1.9, 1.1], 0, 30*i)]
    raise ValueError(name)


NAMES = ("chess", "room", "fine", "overlap", "motion", "shadow_motion")


def poses(name, root, smoke=False):
    import cpu3d
    w, h = (129, 87) if smoke else ((768, 512) if name == "chess" else (384, 256))
    moving = name in ("motion", "shadow_motion")
    count = 3 if smoke else (36 if name == "chess" else 12)
    doc = (json.loads((Path(root)/"chess.json").read_text()) if name == "chess" else
           dict(camera=dict(CAMERA), environment=deepcopy(ENV), objects=objects(name)))
    if name == "fine":
        doc["camera"].update(pitch=46, distance=10)
    snapshots = []
    for i in range(count):
        if moving:
            doc["objects"] = objects(name, i)
        if moving or i == 0:
            view = cpu3d.StaticView(doc, w, h, shadows=name != "motion", backend="native")
        cam = dict(doc["camera"])
        if name == "chess":
            cam["yaw"] += 10*i
        elif not moving:
            cam["yaw"] += (i-5.5)*3
        snapshots.append((view, cam))
    return snapshots
