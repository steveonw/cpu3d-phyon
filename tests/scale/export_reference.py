"""Write tests/scale/reference.json: SHA-256 of upstream fast RGB and depth for zero, flat and mirrored scales.

Usage: python3 tests/scale/export_reference.py PATH_TO_UPSTREAM_CPU3D   (Node 18+, upstream at 122de8a)
"""
import json, copy, subprocess, hashlib, sys, tempfile, os
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
CPU3D = sys.argv[1]
TMP = tempfile.mkdtemp()
base = dict(camera=dict(target=[0, 0, 0], yaw=25, pitch=20, distance=6), environment=dict(fog=None),
            objects=[dict(id="b", shape=dict(type="sphere", radius=.6), position=[1.3, 0, 0])])
def case(scale, rot=(0, 0, 0), anim=None, shape=dict(type="torus", radius=.6, tube=.2)):
    s = copy.deepcopy(base); o = dict(id="a", shape=shape, position=[-.5, 0, 0], rotation=list(rot), scale=scale, material=dict(color="#c84", specular=.5))
    if anim: o["animation"] = anim
    s["objects"].append(o); return s
grow = copy.deepcopy(base); grow["objects"].append(dict(id="pop", shape=dict(type="box", size=[1, 1, 1]),
    animation=dict(keys=[dict(t=0, scale=[0, 0, 0]), dict(t=1, scale=[1, 1, 1])])))
cases = {"zero": (case([0, 0, 0]), .7), "flat": (case([1, 0, 1], (20, 35, -10)), .7),
         "mirror x": (case([-1, 1, 1], (20, 35, -10)), .7), "mirror all spinning": (case([-1, -1, -1], anim=dict(spin=dict(axis=[1, 1, 0], speed=1.3))), .7),
         "mirror stretched box": (case([-1, .5, 2], shape=dict(type="box", size=[1, 1, 1])), .7),
         "grow t=0": (grow, 0), "grow t=0.5": (grow, .5), "grow t=1": (grow, 1)}
out = {}
for name, (s, t) in cases.items():
    scene, prefix = os.path.join(TMP, "r.json"), os.path.join(TMP, "r")
    json.dump(s, open(scene, "w"))
    assert subprocess.run(["node", str(HERE/"reference.mjs"), CPU3D, scene, prefix, str(t)], capture_output=True, text=True).stdout.strip() == "ok"
    rgb = np.fromfile(prefix+".rgba", np.uint8).reshape(100, 160, 4)[:, :, :3]; depth = np.fromfile(prefix+".depth", np.float32).reshape(100, 160)
    out[name] = dict(scene=s, time=t, rgb=hashlib.sha256(np.ascontiguousarray(rgb).tobytes()).hexdigest(),
                     depth=hashlib.sha256(np.ascontiguousarray(depth).tobytes()).hexdigest())
json.dump(dict(upstream="alparn/cpu3d 122de8a fast mode via SceneDocument", width=160, height=100, cases=out), open(HERE/"reference.json", "w"), indent=1)
print(len(out), "references written")
