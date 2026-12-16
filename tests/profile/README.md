# Step 06A · Animated frame profile

[Summary](results/summary.json) · [All raw trials](results/) · [Regression tests](../../test_profile.py) · [Backend matrix](results/suite.json) · [Original Step 06 checks](../motion/README.md)

At 960 × 540 with eight workers, grouping the 108 moving Chess objects cut median frame time **61.0%**, from **12.32 to 4.81 ms**. JavaScript fast took **4.69 ms**. Castle uses swing and stays on the existing path. The figures describe this host and these two scenes.

[Step 06B](../playback/README.md) tested the shaded mesh and worker schedule separately. The following tables preserve the Step 06A baseline.

## Complete preview frames

The pairs are **median / worst trial p95** in milliseconds. The ratio compares the current Python median with JS fast. Lower is better. “Original” runs the prior update algorithm in the same build with `optimize_orbit=False`. The [earlier Step 06 numbers](../motion/README.md#timing-results) came from a different run.

| Scene / workers | JS fast | Original | Current | Current / JS |
|---|---|---|---|---|
| Chess / 1 | 12.52 / 20.55 | 13.84 / 22.11 | 5.83 / 7.94 | 0.47× |
| Chess / 8 | 4.69 / 9.33 | 12.32 / 21.45 | 4.81 / 10.71 | 1.03× |
| Castle / 1 | 3.76 / 6.92 | — | 3.74 / 5.41 | 1.00× |
| Castle / 8 | 3.50 / 7.93 | — | 2.30 / 4.15 | 0.66× |

At eight workers the remaining Chess median gap was 0.12 ms (2.6%). Python’s worst trial p95 was 10.71 ms versus 9.33 ms for JS. One worker gave a different result. The Python median was 5.83 ms against 12.52 ms for JS, and its 7.94 ms worst p95 was lower than the eight-worker Python result. Extra workers improved the median while the slower frames took longer in this run.

## Where the preview time went

Each row includes the normal complete frame and separate diagnostic stage medians. Pose includes world vertices, bounds and revisions. Lighting includes staging attributes. Write commits them to the retained buffers. Project includes camera setup and native projection. Raster covers the remaining native draw and return to Python. The stage medians need not sum to the frame median.

| Scene / workers / change | Frame | Pose | Lighting | Write | Project | Raster |
|---|---|---|---|---|---|---|
| Chess / 1 reference | 13.84 / 22.11 | 5.08 | 4.42 | 0.65 | 1.26 | 2.80 |
| Chess / 1 pose | 10.90 / 15.37 | 1.39 | 4.63 | 0.69 | 1.36 | 2.96 |
| Chess / 1 lighting | 10.74 / 15.19 | 5.20 | 0.82 | 0.43 | 1.24 | 2.81 |
| Chess / 1 combined | 5.83 / 7.94 | 1.17 | 0.73 | 0.40 | 1.14 | 2.60 |
| Chess / 8 reference | 12.32 / 21.45 | 4.86 | 3.90 | 0.59 | 0.42 | 1.09 |
| Chess / 8 pose | 8.25 / 13.25 | 1.37 | 3.87 | 0.59 | 0.39 | 1.10 |
| Chess / 8 lighting | 8.02 / 10.56 | 4.90 | 0.75 | 0.44 | 0.46 | 1.11 |
| Chess / 8 combined | 4.81 / 10.71 | 1.37 | 0.88 | 0.54 | 0.48 | 1.18 |
| Castle / 1 swing | 3.74 / 5.41 | 0.47 | 0.53 | 0.01 | 0.39 | 2.58 |
| Castle / 8 swing | 2.30 / 4.15 | 0.43 | 0.56 | 0.01 | 0.15 | 1.27 |

The [pose update](../../orbit_update.py) keeps pre-scaled local coordinates, combines consecutive equal rotations in source order, then translates vertices and computes bounds in [C](../../orbit_update.c). The [lighting update](../../preview.py) batches smooth normals and lighting for 104 objects and handles four flat pieces together with separate corner positions. At eight workers, changing only the pose update gave 8.25 ms per frame and changing only lighting gave 8.02 ms. Together they gave 4.81 ms. “Combined” is the new default on eligible previews. Keep the same `Preview` instance between frames.

A shared visible orbit and at least one compatible smooth group are required. Swing, hidden movers, different orbits, two-sided scenes and older compatible libraries use the original update. Emissive and other ungrouped pieces still use the per-object lighting code. The update stages results before changing any live buffers. No changes to clipping, camera rasterization or shaded output are required.

### Startup and storage

Times are in ms. Prepare builds the scene once. Setup constructs a player from it. First is the first call at time zero, which can reuse an existing pose. Extra counts unique retained array buffers for the optimization. Peak is process high-water RSS including imports, buffers and profiling. Peak differences do not isolate allocator costs.

| Scene / workers / change | Prepare | Setup | First | Extra MiB | Peak MiB |
|---|---|---|---|---|---|
| Chess / 1 reference | 15.04 | 27.11 | 7.38 | 0.00 | 55.86 |
| Chess / 1 combined | 17.10 | 24.37 | 4.87 | 2.75 | 54.13 |
| Chess / 8 reference | 18.09 | 21.70 | 1.73 | 0.00 | 55.66 |
| Chess / 8 combined | 20.10 | 26.66 | 4.40 | 2.75 | 54.17 |
| Castle / 1 swing | 17.21 | 21.19 | 4.07 | 0.00 | 43.68 |
| Castle / 8 swing | 16.72 | 17.65 | 3.69 | 0.00 | 43.43 |

## Shaded frames

Compare native shaded modes with one another. JS fast uses a different lighting model. Full redraw is still the default. Region limits the patch to 25% of a 1024 × 1024 shadow map. The limit caused 100 full fallbacks per 120 Chess poses and zero on Castle. Wide allows a patch up to the whole map. All cached shadow depths and RGB frames matched fresh draws at the same times.

| Scene / workers / shadow | Frame | Control only | Mesh | Shadow | Camera | Shade |
|---|---|---|---|---|---|---|
| Chess / 1 full | 97.31 / 139.14 | 96.81 / 126.18 | 15.06 | 14.30 | 3.21 | 64.22 |
| Chess / 1 region | 99.10 / 141.34 | 97.83 / 122.28 | 15.02 | 17.12 | 3.19 | 63.54 |
| Chess / 1 wide | 91.37 / 133.15 | 91.68 / 124.64 | 15.09 | 8.69 | 3.07 | 63.90 |
| Chess / 8 full | 37.56 / 60.97 | 38.02 / 68.68 | 15.11 | 7.22 | 2.13 | 12.08 |
| Chess / 8 region | 39.58 / 67.18 | 40.16 / 73.69 | 15.08 | 9.83 | 2.06 | 12.06 |
| Chess / 8 wide | 35.58 / 56.30 | 36.64 / 60.46 | 15.13 | 5.55 | 2.03 | 12.16 |
| Castle / 1 full | 85.22 / 109.71 | 83.85 / 115.67 | 3.58 | 5.17 | 5.13 | 71.43 |
| Castle / 1 region | 79.74 / 103.54 | 80.14 / 103.72 | 3.54 | 0.48 | 5.32 | 70.99 |
| Castle / 8 full | 23.11 / 41.17 | 22.93 / 46.65 | 3.69 | 2.59 | 4.00 | 12.20 |
| Castle / 8 region | 20.38 / 39.04 | 20.37 / 45.56 | 3.85 | 0.52 | 3.94 | 11.80 |

### Why some frames take longer

Select the slowest 5% of **whole** instrumented frames within each trial, then subtract the mean of all instrumented frames from that subset’s mean for each stage. Values below are extra milliseconds. Each row adds up to the extra time in those slow frames within rounding. This measures where time accumulated. Scheduling delays can affect any stage.

| Eight workers | Extra time | Mesh | Shadow | Camera | Shade |
|---|---|---|---|---|---|
| Chess / 8 full | 24.94 | 3.66 | 5.75 | 2.32 | 13.20 |
| Chess / 8 region | 28.05 | 4.01 | 5.53 | 2.98 | 15.53 |
| Chess / 8 wide | 22.02 | 3.51 | 2.13 | 2.36 | 14.02 |
| Castle / 8 full | 18.13 | 0.80 | 2.32 | 2.68 | 12.33 |
| Castle / 8 region | 16.65 | 1.03 | 0.46 | 3.71 | 11.46 |

Neither scene met 33.3 ms worst p95 at eight workers. In wide Chess, mesh preparation was the largest median cost. Pixel shading accounted for most extra time on slow frames in both scenes. For Step 06B, time the pixel shader by workload and test retaining static mesh data separately. Confirm full-frame gains on a quiet machine before changing any shadow defaults.

### Shaded startup and storage

Prepare and peak RSS apply to the entire comparison process for a scene and worker count. The first sample includes any cache initialization. Depth is maximum retained cache depth storage, separate from the transient draw buffers.

| Scene / workers / shadow | Prepare ms | First ms | Depth MiB | Peak MiB |
|---|---|---|---|---|
| Chess / 1 full | 17.98 | 97.70 | 0.00 | 97.06 |
| Chess / 1 region | 17.98 | 111.41 | 9.96 | 97.06 |
| Chess / 1 wide | 17.98 | 104.85 | 11.10 | 97.06 |
| Chess / 8 full | 35.45 | 38.10 | 0.00 | 97.58 |
| Chess / 8 region | 35.45 | 42.18 | 9.96 | 97.58 |
| Chess / 8 wide | 35.45 | 41.02 | 11.10 | 97.58 |
| Castle / 1 full | 14.96 | 82.40 | 0.00 | 67.35 |
| Castle / 1 region | 14.96 | 82.10 | 8.07 | 67.35 |
| Castle / 8 full | 14.88 | 23.80 | 0.00 | 67.18 |
| Castle / 8 region | 14.88 | 24.15 | 8.07 | 67.18 |

## Method

- This shared Linux host reported AMD EPYC 9V74, Python 3.12.16, NumPy 2.3.5 and Node 24.24.0. Timed jobs ran one at a time with CPU affinity and single-threaded BLAS. A few development checks ran on a separate logical CPU. Affinity cannot exclude other host activity. Use repeated measurements on your target CPU.
- Each trial samples the original camera at 120 times `duration * i / 120`. After warming up for one lap, time three laps, or 360 frames. Report the median of three trial medians and the largest nearest-rank p95 across those trials. Exclude setup, hashing, disk I/O and image checks. Raw timings use nanoseconds.
- [JS fast](../motion/time_reference.mjs) times animation and rendering. [Preview](time_preview.py) times `frame(time=t)` on the ordinary library. A separate diagnostic lap uses a temporary build with one timestamp after native projection. The warmup and diagnostic RGBA plus camera depth hashes must both match the pinned reference. These poses use direct projection. Use the clipping suite for cut triangles.
- [Shading](time_shaded.py) uses the [patched Step 06 build](https://github.com/steveonw/cpu3d-phyon/tree/8774b8dd5a7540f3b26877b2a3b74ae7d0fc494e) with the timing script added. The shaded kernels are unchanged in 06A. Mode order rotates by pose. One timed lap in each trial calls the usual draw with no internal timers, rotating the control lap across trials. Two laps record stages. The control column uses just 120 frames per trial and is sensitive to outliers.
- [The report](profile_report.py) checks sample counts, digests, build consistency, cache paths and stage sums. The independent [122-pose comparison](../motion/check_motion_scenes.py) includes face IDs, the endpoint and a backward seek. The [new tests](../../test_profile.py) also compare exact vertices, bounds, attributes and revisions with the original path and exercise mixed scales, clipping and failure recovery.

## Reproduce

For the stored numbers, run `python tests/profile/profile_report.py tests/profile/results --check`. For fresh results use a new directory on Linux with GCC, OpenMP, Node and logical CPUs 0–7 available. Run from the project root. Rebuild and restart any existing Python session to load the optional new native functions. To reproduce the historical shaded build exactly, copy `time_shaded.py` to `tests/profile/` in a checkout of `8774b8d`, build there and run just the shaded commands there. The commands below use the current build throughout.

```sh
set -eu
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
for n in 8 1
do
    export OMP_NUM_THREADS=$n
    cores=0
    if [ "$n" = 8 ]; then cores=0-7; fi
    python tests/motion/check_motion_scenes.py "$work/js" --workers "$n"
    for scene in chess castle
    do
        taskset -c "$cores" node tests/motion/time_reference.mjs "$work/js" "$scene" "$n" "$work/js-$scene-$n.json"
        taskset -c "$cores" python tests/profile/time_shaded.py "$scene" "$n" "$work/shade-$scene-$n.json"
        modes=combined
        if [ "$scene" = chess ]; then
            modes="combined reference pose lighting"
            if [ "$n" = 1 ]; then modes="reference combined lighting pose"; fi
        fi
        for mode in $modes
        do
            taskset -c "$cores" python tests/profile/time_preview.py "$scene" "$n" "$mode" "$work/$mode-$scene-$n.json"
        done
    done
done
python tests/profile/profile_report.py "$work"
python tests/profile/profile_report.py "$work" --check
```
