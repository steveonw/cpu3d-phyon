"""Scenes that leave fields out, as an agent might. Upstream fills them in (src/document.js)."""

SIZE = 160, 100

BOX = {"shape": {"type": "box", "width": 1, "height": 1, "depth": 1}, "position": [0, .5, 0],
       "material": {"color": "#c84"}}
MIX = [
    BOX,
    {"shape": {"type": "cylinder", "radiusTop": .3, "radiusBottom": .4, "height": 1.2},
     "position": [1.6, .6, -.5], "material": {"color": [.2, .5, .9], "flat": True}},
    {"shape": {"type": "plane", "width": 1.4, "depth": .8}, "position": [-1.5, .8, .3],
     "rotation": [70, 20, 0], "material": {"color": "#e0d040", "doubleSided": True}},
    {"shape": {"type": "cone", "radius": .4, "height": 1}, "position": [-.6, 0, 1.6],
     "material": {"color": [200, 60, 60]}},
]


def cases():
    return {
        "objects-only": {"objects": [BOX]},
        "mixed": {"objects": MIX},
        "extra-lights": {"environment": {"lights": [{"direction": [-1, .3, .2], "color": "#8af"},
                                                    {"direction": [0, .2, -1]}]}, "objects": MIX},
        "no-fog-key-far": {"camera": {"distance": 25}, "objects": MIX},
        "empty": {"objects": []},
        "no-material": {"objects": [{"shape": BOX["shape"], "position": BOX["position"]}]},
        "coplanar": {"objects": [{"id": "tile", "shape": {"type": "plane", "width": 1, "depth": 1},
                                   "position": [.5, 0, .5], "material": {"color": "#f00"}}]},
        "partial": {"camera": {"yaw": 100}, "objects": [BOX],
                    "environment": {"light": {"intensity": .8}, "lights": [{}],
                                    "background": {"bottom": "#765"}}},
    }


def cameras():
    """None keeps the scene's own (defaulted) camera. Includes views from below the floor."""
    views = [None]
    for yaw in (0, 130, 260):
        for pitch, distance in ((25, 7), (4, 5), (-10, 6), (60, 14), (2, 30)):
            views.append(dict(yaw=yaw, pitch=pitch, distance=distance, target=[0, .5, 0]))
    return views
