"""Check live shadow decisions against the pinned upstream main cascade."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"castle"))
from check_castle import pinned, cpu3d as c


def cases():
    # Include both hysteresis boundaries, snapped translations, a second
    # caster, a noncaster moving in isolation, and the no-casters case.
    for radius in (1, 1.10, 1.14, 1.10, 1., .95, .88, .85, .89, .94, 1):
        yield [dict(r=radius, x=0., cast=True, visible=True)]
    for x in (.01, .05, .08, .11, .13, .14, .15, -.15, -.31, -.52, -1.35, 3.7):
        yield [dict(r=1., x=x, cast=True, visible=True)]
    for x, visible, cast in ((4, True, False), (4.01, True, False), (5, False, True),
                             (2, True, True), (4, True, True), (5, True, True)):
        yield [dict(r=1., x=0., cast=True, visible=True), dict(r=.5, x=x, cast=cast, visible=visible)]
    yield [dict(r=.5, x=0., cast=False, visible=True)]


def compare(rows):
    tracker = c.ShadowTracker()
    for row in rows:
        parts = [dict(id=i, shape=dict(type="sphere", radius=o["r"], segments=8, rings=4),
                      material=dict(castShadow=o["cast"]), visible=o["visible"],
                      position=[o["x"], 0, 0]) for i, o in enumerate(row["objects"])]
        mesh = c.build(dict(environment=dict(ground=False), objects=parts))
        fit = tracker.update(mesh, [.6, 0, .8])
        ref = row["upstream"]
        if ref is None:
            if fit is not None:
                raise AssertionError("Expected no active casters")
            continue
        _, uv, scale = fit.parameters(1024)
        values = [*fit.center, fit.radius, *(uv-fit.radius), scale]
        expected = [*ref["center"], ref["radius"], ref["ox"], ref["oy"], ref["scale"]]
        np.testing.assert_allclose(values, expected, rtol=1e-12, atol=1e-12)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    pinned(args.upstream)
    inputs = list(cases())
    raw = subprocess.check_output(["node", HERE/"reference.mjs", args.upstream],
                                  input=json.dumps(inputs), text=True)
    rows = [dict(objects=o, upstream=a) for o, a in zip(inputs, json.loads(raw), strict=True)]
    compare(rows)
    args.output.write_text(json.dumps(rows, indent=2)+"\n")
    print(len(rows), "upstream shadow decisions matched")
