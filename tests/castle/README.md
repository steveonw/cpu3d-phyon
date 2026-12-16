# Steps 05A–05E · Castle geometry, lighting, fog, motion and shadows

Python loads the [unchanged scene](../../castle.json) from [alparn/cpu3d at 122de8a](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/examples/castle.json). The [live checker](check_castle.py) verifies 156 instances, 5,538 vertices and 4,703 ordered triangles. See [05A geometry and masks](results.json), [05B lighting and shadows](lighting.json), [05C fog](fog.json), [05D motion](motion.json), [05E shadows](shadows/summary.json), [the test matrix](suite.json) and [the gallery audit](gallery.json).

| Fast preview, scene fog | Shaded view, per-pixel fog and shadows |
|---|---|
| ![Python Castle preview](../../docs/castle-fog.png) | ![Python shaded Castle](../../docs/castle-shaded-fog.png) |

Both images use the saved 960 × 540 camera at time zero. Compare preview to JavaScript fast. Compare the Python shaded renderer across native and NumPy, since its lighting model differs from JavaScript high quality.

## What changed

- [Geometry](../../cpu3d.py) now includes the horizontal, upward-facing plane and capped cones. A cone with n segments has 2n wall faces and n base faces. Every second wall face has zero area at the tip. Those 455 entries across 41 cones keep all subsequent source numbers aligned.
- Cylinder caps start at the center, including the top cap. The center uses the rim mean in X and Z and the exact plane height. Extrusions submit the wall quads, front cap, then back cap. Old saved local face numbers for extrusions need to be regenerated. Use stable object IDs across revisions.
- [Scene preparation](../../scene_records.py) applies the starting phase of local swing to positions and [preview normals](../../preview.py) before object scale and rotation. It preserves the original recipe, rotation, animation data and object ID. Nonzero phases matter even at time zero. Step 05D extends local swing to other times. World pivots remain unsupported.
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
- **Castle shadows.** The full Python 1024 × 1024 map exactly matches the reversed draw and the maximum of separate flag and remaining-caster maps with the same projection. Removing the flag casters changes ten texels. The native and NumPy shaded images match. These checks measure static redraws. See [Step 05E](#step-05e-moving-shadows) for moving shadows.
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

## Step 05D flag motion

[The live runner](check_motion.py) calls the original JavaScript animation evaluator on both the ordinary and face-tagged scenes. Each flag vertex must match its transformed local mesh within 1e-12 world units. The [local tests](../../test_motion.py) replay the [recorded hashes](motion.json) without Node. Use the [reference angles](../../docs/ROADMAP.md#a-motion-test-with-a-known-answer) for a manual check.

The saved camera stays at 960 × 540. Sample 120 evenly spaced times from 0 up to 1.5 s, excluding the endpoint. Append 1.5, 3 and 0.375 s. Across 123 frames, all 63,763,200 pixels per fog setting matched JavaScript fast in RGB, depth and submitted face. The separate 108-camera sweep above retains its four historical depth differences.

| Seconds | Flag 61 | Flag 66 | Flag 71 | Flag 76 | Gate 82 |
|---:|---:|---:|---:|---:|---:|
| 0 | 23 | 57 | 20 | 50 | 960 |
| 0.375 | 34 | 47 | 6 | 81 | 960 |
| 0.750 | 23 | 37 | 29 | 92 | 960 |
| 1.125 | 13 | 49 | 42 | 65 | 960 |
| 1.500 | 23 | 57 | 20 | 50 | 960 |
| 3.000 | 23 | 57 | 20 | 50 | 960 |
| 0.375 after seek | 34 | 47 | 6 | 81 | 960 |

Each entry counts visible pixels. At each checkpoint, hide every flag separately. Exactly those pixels changed object and RGB in all 28 tests. Fresh and resampled geometry, depth, submitted faces, RGB and full 1024 × 1024 shadow maps agreed. Shaded RGB matched across Python native, hybrid and NumPy at each checkpoint. Step 05E compares these full redraws with both cached paths.

The [close-up animation](../../docs/castle-flags.gif) uses a different, fixed camera. To recreate it with the native build and FFmpeg, run `python tests/castle/animate.py flags.gif --still flags.png` with a fresh output name. Each of the 75 frames uses a complete shadow redraw. FFmpeg scales the 1280 × 720 render to 640 × 360 and encodes a 1.5 s loop. Compare raw frames before GIF palette conversion.

### Preview timing

[Timing script](time_motion.py) · [Raw nanoseconds](timing-05d.json). Run `OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE python tests/castle/time_motion.py > timing.json`. The recorded run used an AMD EPYC 9V74, Python 3.12.16 and NumPy 2.3.5 with OpenMP. Both paths start with a prepared scene, the saved camera and fog on. The script checks RGB and depth equality before timing. It alternates call order, warms up for one cycle per trial, then times three 120-frame cycles. Repeat for three trials.

| Python fast preview | Median of trial medians | Slowest trial p95 |
|---|---:|---:|
| Update the moving positions and lighting, then draw | 2.41 ms | 8.00 ms |
| Construct a fresh preview from prepared records, then draw | 19.69 ms | 33.96 ms |

The 8.16× ratio measures two Python paths on this machine. Both include sampling and rasterization. Neither includes file loading, optional identity capture, shadow rendering, encoding or display. Comparing against JavaScript speed and the broader motion budget requires separate runs.

## Step 05E moving shadows

[Cache implementation](../../shadow_cache.py) · [Independent checks](check_shadows.py) · [Recorded comparisons](shadows/checks.json) · [Regression tests](../../test_shadow_cache.py) · [Summary](shadows/summary.json)

The [robot trial](../../docs/SHADOWS.md) required all movers to follow the static objects. Castle interleaves four flags with towers. Both new candidates select moving faces by stable object ID, keep camera submission order intact and shade every pixel anew. Use unmodified meshes built from scene snapshots. Each caller owns its own cache. The map from `update` is borrowed until the next update. The [render example](../../README.md#reuse-castle-shadows) returns an independent image.

- **Full.** Fit the light to all visible geometry, including non-casting receivers. Draw every eligible caster into a new 1024 × 1024 map. This remains the default.
- **Split.** Keep a static depth map. Draw all moving casters to a temporary map of the same size. Take the larger signed depth at each texel. Negative infinity denotes no caster.
- **Regional.** Restore the old rectangle from its backup. Save the static part of the next rectangle and merge its temporary depths. The region covers the union of moving geometry with a one-texel border. Snap to the global 1/16 grid before translating. Restoring before saving handles overlap and backward seeks.
- **Invalidation.** Rebuild on a new light direction, resolution or fixed layout, including cast changes. A mover outside the fixed light bounds changes the fit, even when it only receives shadows. Use a full draw on that frame, when there is no fixed caster or when the regional rectangle exceeds 25% of the map. The 25% setting is experimental. Returning to a valid fit restores the last patch. Empty scenes have no shadow map.

### Correctness

Both candidates at one and eight workers matched all projection parameters, 128,974,848 signed depth samples and 63,763,200 camera pixels per method in the 123-frame sweep. Camera comparisons include shaded RGB, inverse depth, original face and stable object ID. Seven checkpoint hashes also match [05D](motion.json). Each candidate built the static map once for the sweep.

All 28 individual removals, 23 edit and fallback cases and an off-camera panel test passed. Moving the panel changed 504 receiver pixels while the panel itself occupied zero camera pixels. Disabling its shadow changed 324 pixels. Using the previous map instead of updating it caused 3,290 RGB errors across 115 of 122 Castle transitions. Compare maps directly even if the camera image happens to agree.

![Two Castle cameras and a deliberately stale shadow](../../docs/castle-shadows.gif)

The wall camera never sees flag 76. The right panel holds the map at 0.75 s. For this demonstration only, the [loop generator](animate_shadows.py) uses a 4096² light map to make the flag’s silhouette easier to see. It checks five complete maps before palette conversion. Recreate the 75-frame loop with a native build and FFmpeg with drawtext support using `python tests/castle/animate_shadows.py shadows.gif`.

### Shadow timing and memory

[Benchmark](time_shadows.py) · [One worker](shadows/workers-1.json) · [Eight workers](shadows/workers-8.json) · [Recompute](report_shadows.py)

Each cell gives milliseconds for **median / worst p95 / first update**. The first two numbers are the median of three trial medians and highest nearest-rank trial p95. The last number is the median of the three first samples with empty caches. Savings compare the regional and full steady-state medians.

| Workers | Timed work | Full redraw | Full split | Regional | Saved |
|---:|---|---:|---:|---:|---:|
| 1 | Shadow only | 3.32 / 5.64 / 4.78 | 1.36 / 4.21 / 6.82 | 0.42 / 0.82 / 6.79 | 87.31% |
| 1 | Shaded frame | 77.26 / 100.16 / 78.86 | 74.42 / 98.18 / 85.99 | 73.52 / 96.20 / 87.92 | 4.83% |
| 8 | Shadow only | 2.22 / 3.78 / 4.89 | 2.01 / 4.07 / 9.11 | 0.46 / 1.27 / 5.95 | 79.26% |
| 8 | Shaded frame | 21.14 / 31.34 / 25.93 | 20.68 / 30.31 / 26.48 | 19.09 / 29.20 / 24.45 | 9.68% |

The saved 960 × 540 view uses 120 times per 1.5-second cycle, excluding the duplicate endpoint. Each of three trials starts with new caches and one warmup cycle, then records three cycles. Rotate all six method orders. Each method has 1,080 measured frames per worker setting. Shadow timing is nested inside frame timing. Each frame includes sampling prepared scene records, mesh construction, shadow work, camera rasterization and shading. Every timed group checks full shadow depth and RGB after stopping the timers. Loading, optional ID capture, encoding and display are excluded.

The regional patch covered 0.874% to 0.897% of the map, median 0.885%, plus restoration of the previous patch. Full redraw retains no depth buffers. Split holds 8 MiB between frames. Regional holds up to 8,463,816 bytes (8.07 MiB), including a backup of at most 9,401 texels. Temporary raster outputs and Python metadata are extra. Peak process RSS across methods was 91,860 KiB at one worker and 90,956 KiB at eight.

The native build used Linux x86-64 on an AMD EPYC 9V74 with Python 3.12.16, NumPy 2.3.5 and GCC 14.2. Other verification tasks shared this host during parts of the run. These measurements compare native Python paths on this scene. At eight workers both full and regional Castle frames met the 33.3 ms p95 target after warmup. Test the much larger moving set in Chess before changing defaults.

### Reproduce shadow checks

Run in a clean native build from the repository root. Verification and summary checks use saved files. New timings go in a fresh directory. The timing script records Linux peak RSS and needs no JavaScript checkout.

```sh
set -eu
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
python tests/castle/report_shadows.py tests/castle/shadows --check
work=$(mktemp -d)
for n in 1 8
do
    OMP_NUM_THREADS=$n python tests/castle/check_shadows.py --workers "$n"
    OMP_NUM_THREADS=$n python tests/castle/time_shadows.py "$work/workers-$n.json" --workers "$n"
done
cp tests/castle/shadows/checks.json "$work/"
python tests/castle/report_shadows.py "$work"
```

## Reproduce

From the Python repo root, run the saved checks with or without C. The preview and the independent reference comparison require a native build.

```sh
python -m pip install -r requirements.txt
python build_native.py
export OMP_NUM_THREADS=8 OMP_DYNAMIC=FALSE OPENBLAS_NUM_THREADS=1
python check_suite.py --workers 8
python preview.py castle.json --width 960 --height 540 -o preview-castle.png
python preview.py castle.json --width 960 --height 540 --time 0.375 -o flags.png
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
    OMP_NUM_THREADS=$n python tests/castle/check_motion.py "$work/upstream" --workers "$n"
done
```

To inspect newly generated data, append `--output "$work/fresh"` to the static checker or `--output "$work/motion.json"` to the motion checker. Choose new paths each time. Compare its images and JSON before replacing any saved results. The scene and geometry adaptations are covered by [LICENSE-cpu3d](../../LICENSE-cpu3d).
