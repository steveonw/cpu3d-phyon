# Step 07G · Profiles and pivots

[Watch scene](../../watch.json) · [Live comparison](check_profiles.py) · [20 tests](../../test_profiles.py) · [Per-pixel differences](results/differences.json) · [Build results](results/suite.json) · [Movie generator](animate.py)

![The original Watch in Python preview](../../docs/watch.png)

| Watch balance | Escape wheel | Gear train |
|---|---|---|
| ![Balance](../../docs/watch-balance.png) | ![Escape wheel](../../docs/watch-escape.png) | ![Gears](../../docs/watch-gears.png) |

## Results

The one-worker and eight-worker runs produced the same results. Each compared 847 views at 960 × 540 with JavaScript fast at [122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). **All 439,084,800 source-face comparisons passed per run.** This includes sky and ground, which have no selectable object. In 840 views all three buffers matched exactly.

| Scene and inputs | Objects | Triangles | Views | RGB differences | Depth differences |
|---|---:|---:|---:|---:|---:|
| [Watch](../../watch.json) · [results](results/watch.json) | 170 | 32,758 | 171 | 0 | 1 |
| [Showcase](../../showcase.json) · [results](results/showcase.json) | 9 | 20,844 | 169 | 0 | 0 |
| [Garage](../../garage.json) · [results](results/garage.json) | 131 | 60,220 | 169 | 0 | 2 |
| [Neon](../../neon.json) · [results](results/neon.json) | 462 | 29,082 | 169 | 85 | 0 |
| [Engine](../../engine.json) · [results](results/engine.json) | 69 | 143,338 | 169 | 0 | 0 |

| Showcase | Garage |
|---|---|
| ![Star and twisted column](../../docs/showcase.png) | ![Motorcycle](../../docs/garage.png) |
| **Engine** | **Neon** |
| ![Fan and compressor](../../docs/engine.png) | ![Rain and lanterns](../../docs/neon.png) |

- **Depth.** One float32 step on Watch’s train bridge at 39.5 seconds and two single-step differences on Garage’s floor, in yaw14 and pose81. The depths are inverse camera distances.
- **Color.** Neon’s road has 28 different pixels in each of three matching opening views, including the loop endpoint. At 22.6 seconds one sidewalk pixel differs. Each affected channel differs by one 8-bit level. All ten PNG means matched the upstream PNG decoder. Fast mode uses those averages on 85 objects.
- **Regression rule.** [Every exception](results/differences.json) records view, coordinates, object, local face, both RGB values, both depths and signed step. Adding, moving or removing a difference fails the comparison. Review any improvement before replacing these measurements. The report hashes distinguish Python RGB and depth from JS RGB and depth. Source face hashes are shared.
- **Views.** Each run includes 36 orbit views, a detail shot, 120 times, the duration endpoint, a seek to one quarter of the duration and ten fixed-camera views including a second seek. Watch adds two detail shots. Its half-second timeline alone samples every balance swing at the center. The fixed view includes both extremes at 0.25 and 0.75 seconds.
- **Shading.** All 660 timed samples compare retained meshes with fresh Python builds. Six samples per scene also compare native shaded playback with fresh Python draws and verify picking against preview. [Step 08C](../textures/README.md) refreshed the Neon shaded checkpoints with PNG sampling. Fast results are unchanged. JavaScript high-quality lighting remains a separate target. The 24-second movie uses Python shading for Watch, Showcase, Garage and Engine, then fast preview for Neon.

## What the new code does

[Profiles](../../cpu3d.py) accept a point list, rect, roundedRect, star, circle or polygon. Extrusions keep the outer wall counterclockwise and inner walls clockwise. Cap triangulation joins a cut to the boundary with two repeated corners. Each bridge adds four cap vertices across both faces and no wall. A horizontal bridge stops at the nearest aligned corner so two side-by-side square holes retain the correct open area. This handles an aligned example where upstream ear clipping stops early.

The nine Watch cutouts are nine separate recipes with 25 inner contours. The escape wheel’s three cuts cross the outline between teeth. As in JavaScript, a missing bridge retains its walls and the cap keeps the triangles emitted before ear clipping stops. Preserve all 640 vertices and 326 triangles. This particular mesh has an incomplete cap. Use simple, separate interior holes for new models.

[Validation](../../validation.py) limits a recipe to 256 holes and 20,000 cap points including bridge duplicates. Check the worst-case face and vertex counts before radial expansion. Reject repeated corners, self-intersections, nested holes, invalid dimensions and unsupported shape fields.

[Pose sampling](../../scene_records.py) handles local spin and swing on the right of the object matrix, with pivot turns on the left, spin then swing. Orbit, bob and flow follow. A stepped spin leaves swing time continuous. The preview rotates smooth normals with both pivot turns. The [gallery comparison](../gallery/README.md) checks all 30 pivot tracks, including three in Plush and two in Lighthouse whose scenes still need geometry.

## Reproduce

Use a clean checkout with the [Python dependencies](../../requirements.txt) and a C compiler. The offline tests use the saved evidence. FFmpeg is needed only for the movie.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
python -m unittest test_profiles test_gallery
python tests/gallery/audit.py
python preview.py watch.json --camera-path --time 0.25 --width 960 --height 540 -o preview-watch.png
python tests/profiles/animate.py cpu3d-07g.mp4
```

To compare the original frames, install Node and allow about 1.5 GiB of temporary space per run. The script verifies the pinned checkout and processes one scene at a time. Use `--scene watch` to isolate a scene or `--output` with a new directory for a separate copy. The five JSON inputs and ten Neon textures come from the pinned [MIT-licensed project](../../LICENSE-cpu3d).

```sh
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
for n in 1 8; do
  OMP_NUM_THREADS="$n" python tests/profiles/check_profiles.py "$work/js" --workers "$n"
done
```
