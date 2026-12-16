"""Write three measured camera views after matching them to native full redraws."""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image

from verify import SIZE
import cpu3d
from regional import ShadowCache
from robot_scene import MOVING, scene


def render_walk():
    frames = []
    cache = ShadowCache(MOVING)
    for i in (0, 4, 8):
        doc = scene(i)
        mesh = cpu3d.build(doc)
        camera, env = doc["camera"], doc["environment"]
        depth = cache.update(mesh, env)
        image = cpu3d._draw(mesh, camera, env, *SIZE, "native", depth)
        expected = cpu3d.render(mesh, camera, env, *SIZE, backend="native")
        np.testing.assert_array_equal(np.asarray(image), np.asarray(expected))
        if cache.path != "region":
            raise AssertionError(cache.path)
        frames.append(np.asarray(image))
    return Image.fromarray(np.concatenate(frames, axis=1))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    render_walk().save(parser.parse_args().output, "PNG")
