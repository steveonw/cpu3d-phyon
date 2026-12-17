# Step 09 · Playback performance

**Seagrass preview took 59.9% less time in the paired test.** Shaded Seagrass took 38.4% less time. The largest gain came on the original Kai mesh. Its 668,896 triangles stayed unchanged while the median shaded frame fell from 88.13 to 20.64 ms. The compact 50,000-triangle version took 4.83 ms in the new build.

[Engine changes](#what-changed) · [Target results](#playback-targets) · [Reproduce](#reproduce) · [Measurements](results/summary.json) · [Tests](../../test_speed.py) · [Plan](../../docs/ROADMAP.md#after-step-09)

![Interactive playback report showing the same 120 Seagrass poses on the previous and current renderer](../../docs/speed.png)

Generate the interactive version with `python3 tests/speed/viewer.py tests/speed/results step09.html`. Open the local file, select a scene and move the slider to inspect a frame.

## What changed

- **Smooth preview lighting.** [Preview](../../preview.py) updates position and lighting point together for translation or wind when the original local normal, orientation, scale and emission are unchanged. Keep the existing diffuse and specular inputs. Recompute flat normals, changed transforms, pulses and custom lighting. A new view still rebuilds the full scene.
- **Bounds and shadows.** [World bounds](../../scene_records.py) reduce each long coordinate column separately. [Shadow projection](../../cpu3d.py) computes light-plane extrema on just X and Y. The default still fits all vertices, including non-casters. Each animated shadow map is redrawn in full.
- **Clipping.** [The camera clipper](../../clipping.py) classifies the three corners directly and packs crossing faces densely for polygon cuts. Preserve the original submission order, cut interpolation, fan roots, payload and source IDs.
- **Two-sided geometry.** [The C rasterizer](../../render_cpu.c) swaps the last two corners after rejecting faces outside the worker’s rows. It keeps corner zero fixed. The [Python wrapper](../../native_backend.py) validates indices, coordinates and mode lengths before dispatch. NumPy and older native libraries retain the explicit winding path. Rebuild the native library to use the new kernel.

An initial 12-pose profile pointed to repeated wind lighting, small-axis reductions, clipping and a separate back-face orientation pass. The changes retain full camera and shadow draws. They do not rely on the previous image or trade away pixels for frame time.

## Matched comparison

Compare the [original engine](https://github.com/steveonw/cpu3d-phyon/tree/d87ef764dccf952f5c1304dd78a147e614c5d5af) and the new build on the same machine, poses, cameras and geometry. Each build visits three interleaved groups of 40 poses. Each group has eight warm-up frames. Alternate build order by group and case. The table reports the median of each set of 120 frames. Negative changes mean less time. The final column counts paired poses where the new version was faster.

| Scene | 0.8.4 ms | 0.8.5 ms | Time change | Faster poses |
|---|---:|---:|---:|---:|
| Castle · preview | 2.22 | 2.28 | +2.4% | 40/120 |
| Castle · shaded | 21.83 | 19.69 | -9.8% | 97/120 |
| Chess · preview | 3.81 | 3.61 | -5.1% | 78/120 |
| Chess · shaded | 23.76 | 21.73 | -8.6% | 110/120 |
| Fair · preview | 36.43 | 37.25 | +2.2% | 58/120 |
| Fair · shaded | 61.90 | 51.10 | -17.4% | 107/120 |
| Seagrass · preview | 107.77 | 43.24 | -59.9% | 119/120 |
| Seagrass · shaded | 145.40 | 89.63 | -38.4% | 115/120 |
| Seagrass · high atmosphere | 162.84 | 99.05 | -39.2% | 120/120 |
| Kai original · preview | 9.83 | 9.79 | -0.4% | 62/120 |
| Kai original · shaded | 88.13 | 20.64 | -76.6% | 120/120 |
| Kai compact · preview | 1.50 | 1.50 | -0.2% | 66/120 |
| Kai compact · shaded | 9.45 | 4.83 | -48.9% | 120/120 |

Castle and Fair previews took 0.054 and 0.815 ms longer respectively. Small differences on this shared host are noisy. The largest gains held across most individual poses. The two Kai rows measure different geometry. For the renderer comparison, read across each row.

## Playback targets

**7 of 13 workloads met their targets** at 960 × 540 with eight native workers. Each row covers 1,080 timed frames across three trials. A workload passes if at least 95% of frames in every trial stay within the time budget, using the percentile rule below. The misses column counts individual frames over budget. Original Kai shaded exceeded its p95 goal by 0.51 ms. Fair and Seagrass missed both goals.

| Scene | Median ms | Worst p95 ms | Goal ms | Misses | Peak MiB | Goal met |
|---|---:|---:|---:|---:|---:|---:|
| Castle · preview | 2.35 | 6.63 | 16.7 | 0 | 35.4 | Yes |
| Castle · shaded | 19.46 | 28.38 | 33.3 | 20 | 48.6 | Yes |
| Chess · preview | 3.36 | 5.91 | 16.7 | 3 | 46.1 | Yes |
| Chess · shaded | 21.73 | 31.51 | 33.3 | 35 | 52.8 | Yes |
| Fair · preview | 35.38 | 52.85 | 16.7 | 1,080 | 74.4 | No |
| Fair · shaded | 50.36 | 80.47 | 33.3 | 1,076 | 86.5 | No |
| Seagrass · preview | 40.80 | 56.54 | 16.7 | 1,080 | 156.8 | No |
| Seagrass · shaded | 87.41 | 128.06 | 33.3 | 1,080 | 176.6 | No |
| Seagrass · high atmosphere | 95.89 | 141.43 | 33.3 | 1,080 | 176.8 | No |
| Kai original · preview | 9.74 | 13.17 | 16.7 | 19 | 222.6 | Yes |
| Kai original · shaded | 20.50 | 33.81 | 33.3 | 35 | 252.9 | No |
| Kai compact · preview | 1.49 | 2.27 | 16.7 | 0 | 45.4 | Yes |
| Kai compact · shaded | 4.93 | 10.71 | 33.3 | 4 | 52.2 | Yes |

## Where the time goes

On Fair, updating the pose takes 30.93 ms in preview. That alone exceeds the whole frame budget. On shaded Seagrass the camera and depth pass takes 40.54 ms. The high setting adds a separate atmospheric pass of 13.05 ms. Profile those first before changing rendering quality.

All values are milliseconds. The first two columns after the scene name are one-time setup costs. The remaining columns show the median time per frame in each stage.

| Scene | Load + prepare | Player | Pose | Shadow fit | Other shadow | Camera | Color | Atmosphere |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Castle · preview | 59.73 | 22.35 | 0.80 | 0.00 | 0.00 | 1.49 | 0.00 | 0.00 |
| Castle · shaded | 38.77 | 4.53 | 1.25 | 0.23 | 1.78 | 3.13 | 11.34 | 0.00 |
| Chess · preview | 43.94 | 26.50 | 1.90 | 0.00 | 0.00 | 1.44 | 0.00 | 0.00 |
| Chess · shaded | 41.92 | 33.13 | 2.31 | 0.46 | 4.18 | 1.83 | 11.25 | 0.00 |
| Fair · preview | 127.77 | 132.00 | 30.93 | 0.00 | 0.00 | 4.17 | 0.00 | 0.00 |
| Fair · shaded | 120.66 | 57.94 | 14.59 | 1.35 | 3.97 | 13.16 | 13.79 | 0.00 |
| Seagrass · preview | 290.90 | 125.98 | 22.50 | 0.00 | 0.00 | 18.04 | 0.00 | 0.00 |
| Seagrass · shaded | 342.21 | 96.23 | 20.69 | 2.66 | 5.31 | 40.54 | 15.40 | 0.00 |
| Seagrass · high atmosphere | 277.67 | 68.66 | 19.79 | 2.53 | 4.77 | 38.50 | 15.39 | 13.05 |
| Kai original · preview | 1171.69 | 248.01 | 0.00 | 0.00 | 0.00 | 9.73 | 0.00 | 0.00 |
| Kai original · shaded | 941.80 | 225.33 | 0.00 | 0.00 | 0.00 | 15.93 | 4.12 | 0.00 |
| Kai compact · preview | 93.78 | 23.83 | 0.00 | 0.00 | 0.00 | 1.49 | 0.00 | 0.00 |
| Kai compact · shaded | 107.80 | 18.32 | 0.00 | 0.00 | 0.00 | 2.10 | 1.77 | 0.00 |

## How to interpret the numbers

- **Inputs.** [Durations, cameras and times](results/paths.json) cover 120 evenly spaced poses, excluding the repeated endpoint. Castle and Chess keep their fixed views. Fair and Seagrass use the authored camera tracks. Each Kai mesh follows the same 12-second orbit at 3° pitch. The old model and compact export differ in shape and topology.
- **Timing.** [Each process](measure.py) loads the scene and creates a player. Warm up for a full loop, then record three 120-frame loops. Repeat in three fresh processes. Report the middle trial median and the maximum trial p95, using NumPy’s higher percentile. Frame time includes camera evaluation, pose updates, projection, drawing and the normal in-memory return. Encoding, disk writes and validation stay outside the timer. The paired comparison and the repeated measurements are separate runs.
- **Limits.** Preview has a 16.7 ms p95 goal. Shaded uses 33.3 ms. The high-atmosphere row shows the same 33.3 ms reference separately. The misses column counts individual frames above the threshold out of 1,080. The pass decision uses the slowest p95. Process high-water memory includes loading, preparation and temporary arrays.
- **Stage times.** In preview, pose includes lighting updates and camera includes the complete drawing kernel. Shaded rendering measures mesh sampling, shadow projection, other shadow work, camera and depth, pixel shading and atmosphere. The static Kai models prepare shadows once. Stage medians come from the middle trial. Medians do not add to the median total. Small overheads such as camera evaluation, packing the result and timer calls stay in the total.
- **Platform.** [Machine and source hashes](results/host.json). Linux, AMD EPYC 9V74, GCC 14.2, Python 3.12, eight OpenMP workers, OpenBLAS limited to one thread, passive waiting and dynamic teams disabled. There is no Node work in these timings. This compares two Python renderer versions. A direct speed comparison with upstream JavaScript requires a separate matched run.

## Correctness

The [frame check](check.py) compared 13 workloads × 126 samples = 1,638 render pairs. Each comparison covers 518,400 pixel positions. A reference process built a fresh player per animated pose from the pinned engine. For static geometry each build prepared an independent view and redrew the whole camera path. The new build reused one player across normal playback, a backward seek, the loop endpoint, a reset, a long seek and a repeated fractional pose.

All five [output digests](results/verified.json) matched per frame. The checks include RGB, float32 inverse depth, source face IDs, foreground masks and instance codes with a typed ID table. Ground and sky share the background ID. Depth still distinguishes them. These tests compare each scene with its own reference. Keep the existing 08G reconstruction errors separate.

The [geometry check](compare_geometry.py) used 500 perspective and 500 orthographic cases. It compared clipped positions, depth, triangles, source IDs and attributes against 0.8.4, then compared native two-sided drawing with explicit winding correction. [All arrays matched](results/geometry.json) for 81,164 input faces and 140,132 output pieces.

Both clean installs rendered with Node absent from the executable search path. The 08D replay matched all 469 files between one and eight workers. All 18 calibrated views matched the 08E record. Step 08F reproduced the point and triangle scores and audit across eight held-out views. Step 08G re-rendered 112 views of 14 existing reconstructions. Every depth array and score matched. This replay reused the existing geometry.

[Four test configurations](results/suite.json) · [OpenMP install](results/openmp.json) · [Serial fallback install](results/fallback.json) · [Carving replay](results/carving.json)

## Reproduce

Use Linux, Python 3.12, GCC with OpenMP and the [pinned kit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/tree/97a2337d616110e811cca40d281febf1a3227795). Run from the engine checkout. Use a fresh output path and leave the machine idle during timing.

```sh
python3 -m pip install numpy==2.3.5 Pillow==13.0.0
python3 build_native.py
python3 -m unittest test_speed
work=$(mktemp -d)
git worktree add --detach "$work/base" d87ef764dccf952f5c1304dd78a147e614c5d5af
python3 "$work/base/build_native.py"
OMP_NUM_THREADS=8 python3 tests/speed/compare_geometry.py "$work/base"
git clone https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model "$work/kit"
git -C "$work/kit" checkout --detach 97a2337d616110e811cca40d281febf1a3227795
python3 tests/speed/run.py "$work/kit" "$work/base" "$work/run"
python3 tests/speed/speed_report.py "$work/run" "$work/report"
python3 tests/speed/viewer.py "$work/report" "$work/step09.html"
```

The [compressed samples](results/samples.json.gz) contain all stage times in nanoseconds. The offline tests recompute the complete summary. Avoid checking in frame buffers.

The [08G replay](replay_carving.py) also accepts the original trial folders saved when running the [kit recipes](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/docs/round2/STEP_08G.md). Use `OMP_NUM_THREADS=8 python3 tests/speed/replay_carving.py KIT TRIALS carving.json`. The command requires the exact model hashes and the per-view NPZ depth arrays in the trial folders. The summary archive alone is insufficient. See [dataset replay](../dataset/README.md), [orthographic checks](../ortho/README.md) and [the original holdout checks](../holdout/README.md).
