# Steps 05A–05C · Castle geometry, lighting and fog

Python loads the [unchanged scene](../../castle.json) from [alparn/cpu3d at 122de8a](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/examples/castle.json). The [live checker](check_castle.py) verifies 156 instances, 5,538 vertices and 4,703 ordered triangles. See [05A geometry and masks](results.json), [05B lighting and shadows](lighting.json), [05C fog](fog.json), [the test matrix](suite.json) and [the gallery audit](gallery.json).

| Fast preview, scene fog | Shaded view, per-pixel fog and shadows |
|---|---|
| ![Python Castle preview](../../docs/castle-fog.png) | ![Python shaded Castle](../../docs/castle-shaded-fog.png) |

Both images use the saved 960 × 540 camera at time zero. Compare preview to JavaScript fast. Compare the Python shaded renderer across native and NumPy, since its lighting model differs from JavaScript high quality.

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

The yaw advances by 10° through 36 angles at distances 29, 20 and 10. A name such as `29_1` means distance 29 and yaw 42°. Unlike the [04B projection test](../selective/README.md#castle-projection-check), this comparison uses the Python loader and independent JavaScript rasterization.

| Comparison over 55,987,200 samples | Step 05B result |
|---|---|
| Original JS faces and objects vs Python | No differences. The single-sided control still reproduces the five historical flag pixels in [05A](results.json). |
| Fast RGB with fog off | Exact in all 108 views. All 36 flat objects appeared across 1,687,200 pixels. Every local face on every flag contributed pixels. |
| JS depth vs preview | Four one-step float32 differences. The saved camera matches exactly. [The trace](lighting.json) records coordinates, object, local face and signed step. |
| Python camera depth and faces | Native and preview agree throughout. NumPy also matches at the saved view and every camera that caught a flag issue. |
| Saved 05B clear preview vs JS with fog | 236,825 color differences with a peak channel difference of 76. Step 05C removed all of them. |

## Step 05B controls

The [lighting tests](../../test_lighting.py) cover flat and smooth shading, shared recipes, clipped back faces, winding, ties and disabled shadow casting. The new native interface uses a byte per original face. Its bits 1, 2 and 4 select two-sided camera coverage, flat shading and disabled shadow casting. Clipped fans inherit the original byte. Preview stores reverse lighting only in scenes with two-sided materials. Shaded faces retain their original plane normal through clipping.

- **Open triangle.** The JS probe renders two windings, two eye positions and two shading modes. Python matches every RGB and depth in all eight draws. Both light-space windings cover the same 384 texels and match the JS float32 map. The test flips the map vertically to align coordinates. Its edges avoid pixel centers.
- **Castle shadows.** The full Python 1024 × 1024 map exactly matches the reversed draw and the maximum of separate flag and remaining-caster maps with the same projection. Removing the flag casters changes ten texels. The native and NumPy shaded images match. These checks measure static redraws. Moving shadow reuse belongs to 05E.
- **Off-camera panel.** The camera sees zero panel pixels. Flipping the panel keeps its shadow. Setting `castShadow` to false changes 324 pixels on the visible receiver.
## Step 05C fog

The [reference runner](reference.mjs) now records fast RGB with fog both enabled and disabled at every camera. It checks that disabling fog preserves depth. The [Python comparison](check_castle.py) first repeats 05B on a separate clear copy, then renders the unchanged Castle document. It compares every RGB channel and checks that fog preserves sky, depth and source faces. The [saved results](fog.json) include SHA-256 hashes of the ordered buffers, changed pixel counts in camera order and the four signed depth exceptions. [Local tests](../../test_fog.py) replay the hashes without Node.

| Measurement | Outcome |
|---|---|
| Fast vs JavaScript, fog on | 55,987,200 of 55,987,200 RGB pixels matched. All source faces matched. |
| Fast vs JavaScript, fog off | Same counts and clear hash as [Step 05B](lighting.json). |
| Fog on vs off | 15,998,689 color changes across 108 views, 236,825 at the saved camera. Zero changes to sky, depth or face selection. |
| Python shaded view | Native, hybrid and NumPy images matched at 960 × 540. Turning on per-pixel fog changed 49,114 pixels at this camera. |
| Small scenes | All 11 probes matched JS RGB and depth. They cover the limits, halfway distance, off-axis points, flat and smooth clipped triangles, equal endpoints and reversed limits. |

The original scene uses `environment.fog` with `near` 45 and `far` 140. Fog blends toward the lower sky color `#e8e2d6`. Missing, null and false disable fog. The validator accepts finite endpoint distances from 0 through 100,000. Equal endpoints produce a step strictly beyond the limit. Reversed limits reverse the gradient, as in the fast reference.

Fast preview measures eye distance at the original vertex or flat centroid. After tone mapping, it blends in display units and then clips the triangle. Smooth colors pass through float32 storage. Flat colors retain their precision until display conversion. A large meadow triangle may therefore carry fog into its foreground. The shaded renderer computes distance at each visible surface point. Compare [clear preview](../../docs/castle-preview.png) and [clear shading](../../docs/castle-shaded.png) with the images above.

The next check is [Step 05D](../../docs/ROADMAP.md#a-motion-test-with-a-known-answer). Use the same saved camera at the four quarter-cycle poses, verify one and two complete cycles, then seek back to 0.375 s.

## Reproduce

From the Python repo root, run the saved checks with or without C. The preview and the independent reference comparison require a native build.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE OPENBLAS_NUM_THREADS=1
python check_suite.py --workers 8
python preview.py castle.json --width 960 --height 540 -o preview-castle.png
python cpu3d.py castle.json --width 960 --height 540 -o shaded-castle.png
python preview.py castle.json --width 960 --height 540 --no-fog -o preview-clear.png
python cpu3d.py castle.json --width 960 --height 540 --no-fog -o shaded-clear.png
```

For the independent comparison use Node and a clean checkout of the exact JavaScript revision. Allow about 1.2 GiB of temporary space per run. The test checks source and example hashes, then discards temporary buffers. Without `--output`, it compares the 05C JSON, historical 05B JSON and gallery audit. It also checks all five 05A control differences and the four depth exceptions.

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
