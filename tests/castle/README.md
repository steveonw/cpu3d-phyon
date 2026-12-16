# Step 05A · Castle geometry

Python now loads the [unchanged Castle file](../../castle.json) from [alparn/cpu3d at 122de8a](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/examples/castle.json). It submits 156 instances, 5,538 vertices and 4,703 triangles from 22 unique recipes. The [live comparison](check_castle.py) verifies every instance, vertex, index and local face against JavaScript. See the [results and individual differences](results.json), [test matrix](suite.json) and [16-scene audit](gallery.json).

![Python Castle geometry preview at the saved camera](../../docs/castle-preview.png)

This is the Python preview at 960 × 540. Geometry and visibility are the acceptance checks. Lighting and fog remain open.

## What changed

- [Geometry](../../cpu3d.py) now includes the horizontal, upward-facing plane and capped cones. A cone with n segments has 2n wall faces and n base faces. Every second wall face has zero area at the tip. Those 455 entries across 41 cones keep all subsequent source numbers aligned.
- Cylinder caps start at the center, including the top cap. The center uses the rim mean in X and Z and the exact plane height. Extrusions submit the wall quads, front cap, then back cap. Old saved local face numbers for extrusions need to be regenerated. Use stable object IDs across revisions.
- [Scene preparation](../../scene_records.py) applies the starting phase of local swing to positions and [preview normals](../../preview.py) before object scale and rotation. It preserves the original recipe, rotation, animation data and object ID. Nonzero phases matter even at time zero. Playback and world-pivot swing are outside this step.
- The [unit tests](../../test_castle.py) check the upstream fixture hash, packed index order, cone winding, validation, edits, exact saved depth and source maps, and removal of each named object. The masks below are full-size grayscale PNGs. White means the object won that pixel.

## Saved camera at time zero

Yaw 32°, pitch 22°, distance 29. At all 518,400 pixels the preview and both camera backends matched the JavaScript fast camera depth and original submitted face. The renderer sees 96 objects. Bounding boxes exclude the right and bottom endpoints.

| Mask | Visible pixels | Bounds, left / top / right / bottom | Changed pixels when hidden |
|---|---:|---|---:|
| [Flag obj_61](masks/obj_61.png) | 23 | 455 / 125 / 461 / 132 | 23 |
| [Flag obj_66](masks/obj_66.png) | 57 | 608 / 136 / 620 / 145 | 57 |
| [Flag obj_71](masks/obj_71.png) | 20 | 336 / 145 / 341 / 155 | 20 |
| [Flag obj_76](masks/obj_76.png) | 50 | 521 / 166 / 529 / 178 | 50 |
| [Gate obj_82](masks/obj_82.png) | 960 | 402 / 320 / 428 / 366 | 960 |

Each removal changed exactly the expected RGB and object mask. Removing all four flags changed 150 pixels in eight 16 × 16 blocks. Peak block mean absolute RGB error was 19.289 out of 255. The largest whole-frame channel mean was only 0.0336. Keep these masks alongside image averages.

## Additional 108-view check

The [reference script](reference.mjs) draws the original JavaScript scene. A second render encodes the submitted face number as a constant color immediately before the original rasterizer tests depth. It keeps the original geometry buffers and associates each instance with its source offset, even if another object is culled. The script rejects any depth change from tagging. A separate control switches off two-sided drawing only for the four flags.

The test checks yaw in 10° increments at distances 29, 20 and 10. The saved camera is included once. In 55,987,200 positions all object IDs and all single-sided control face numbers agreed. The original two-sided reference chose a different face of the same flag at five pixels. Four other pixels differed by one representable float32 depth step. The results file lists every coordinate. A view name such as `29_1` means distance 29 and yaw 32° + 10°. The [earlier 04B test](../selective/README.md#castle-projection-check) compared two Python projection paths using imported meshes. This check also exercises the Python loader and independent JavaScript rasterizer.

**Remaining differences.** The saved Python preview differed from JavaScript fast RGB at 236,825 pixels. The largest channel difference was 76. Step 05B covers flat and two-sided lighting and shadow winding. Step 05C covers fog. Recheck the four small depth differences separately. There is no Castle playback or performance claim here.

## Reproduce

From the Python repo root, run the saved checks with or without C. The preview and the independent reference comparison require a native build.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE OPENBLAS_NUM_THREADS=1
python check_suite.py --workers 8
python preview.py castle.json --width 960 --height 540 -o preview-castle.png
```

For the independent comparison use Node and a clean checkout of the exact JavaScript revision. Allow about 650 MiB of temporary space per run. The test checks source and example hashes, then discards temporary buffers. Without `--output`, it compares the full JSON including the nine recorded differences and the gallery audit.

```sh
set -eu
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/upstream"
git -C "$work/upstream" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
for n in 1 8
do
    OMP_NUM_THREADS=$n python tests/castle/check_castle.py "$work/upstream" --workers "$n"
done
```

To inspect newly generated data, append `--output "$work/fresh"` to a single run. Choose a new directory each time. Compare its images and JSON before replacing any saved results. The scene and geometry adaptations are covered by [LICENSE-cpu3d](../../LICENSE-cpu3d).
