"""Run with python examples/two_objects.py to write two-objects.gif."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cpu3d


def main():
    scene = {
        "camera": {"target": [0, 0, 0], "yaw": 20, "pitch": 26, "distance": 6},
        "environment": {"ground": False, "fog": None,
                        "background": {"top": "#081529", "bottom": "#344e70"}},
        "objects": [
            {"id": "box", "position": [0, 0, 0],
             "shape": {"type": "box", "width": 1.2, "height": 1.2, "depth": 1.2},
             "material": {"color": "#45c7ce"}},
            {"id": "moon", "position": [1.6, 0, 0],
             "shape": {"type": "sphere", "radius": 0.33, "segments": 32, "rings": 16},
             "material": {"color": "#ffc259"},
             "animation": {"orbit": {"center": [0, 0, 0], "axis": [0, 1, 0], "speed": 90}}},
        ],
    }
    view = cpu3d.AnimatedView(scene, 384, 288, shadow_fit="live")
    frames = [view.frame(i / 20) for i in range(80)]
    frames[0].save("two-objects.gif", save_all=True, append_images=frames[1:],
                   duration=50, loop=0)


if __name__ == "__main__":
    main()
