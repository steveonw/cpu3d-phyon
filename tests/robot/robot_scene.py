"""Twelve recorded walking poses in the synthetic room used for Step 03A."""
from copy import deepcopy
import json
from pathlib import Path

DATA = json.loads(Path(__file__).with_name("walk.json").read_text())
PARTS = {part["id"]: part for part in DATA["parts"]}
MOVING = frozenset(PARTS)
CAMERA = dict(yaw=0, pitch=16, distance=6.25, target=[0, -.75, .2])
ENV = dict(light=dict(direction=[-.5, .9, .6], intensity=1.05, color="#fff0dc"),
           lights=[dict(direction=[.35, .45, -.9], color="#cfe0ff", intensity=.55)],
           reflections="studio", ground=False, fog=None)


def block(key, position, size, color, angle=0):
    w, h, d = size
    return dict(id=key, position=position, rotation=[0, angle, 0],
                shape=dict(type="box", width=w, height=h, depth=d),
                material=dict(color=color, specular=.35, shininess=32))


def room():
    return [block("wall", [0, 1, -3], [13, 8, .2], "#80b8c2"),
            block("floor", [0, -1.6, 1], [13, .2, 9], "#447363"),
            block("pillar", [3.55, 0, -.7], [1.6, 3, 1.2], "#d5a445", 25)]


def robot(index):
    parts = []
    for key, position, rotation, height in DATA["poses"][index]:
        part = deepcopy(PARTS[key])
        part.update(position=position.copy(), rotation=rotation.copy())
        if height is not None:
            part["shape"]["height"] = height
        parts.append(part)
    return parts


def scene(index):
    return dict(camera=deepcopy(CAMERA), environment=deepcopy(ENV),
                objects=room() + robot(index))
