# Step 06 · Animated Chess and Castle

[Chess video](../../docs/chess-orbit.mp4) · [Python tests](../../test_scene_orbit.py) · [Live comparison](check_motion_scenes.py) · [Timing summary](results/summary.json) · [Raw trials](results/) · [Test matrix](results/suite.json)

![Rendered Chess at 0, 7.5 and 15 seconds](../../docs/chess-motion.png)

The camera and table stay put. The board and pieces turn 45° between these images. The shaded video shows the 60-second orbit in eight seconds at 30 fps. It uses a fresh shadow map at each sample. Playback speed is independent of rendering speed.

[Step 06B](../playback/README.md) extends the live checker. Each new shaded snapshot must match a fresh build of the same prepared scene, including face order, vertex and face normals, material assignments, flags, bounds and revision history. The cache checks now consume the retained mesh. At six checkpoints the public animated draw must also match a fresh full render and face map. The Step 06 evidence below remains the original baseline.

## What passed

We checked both scenes at 960 × 540 with the original camera, materials and fog. Each sweep has 120 evenly spaced times, the endpoint and a jump back to the first quarter. The one-worker and eight-worker checks compare against the same saved results.

| Scene | Motion | Checkpoints in seconds | Exact RGB, depth and face positions |
|---|---|---|---:|
| [Chess](results/chess-checks.json) | 108 of 109 objects, 6°/s around Y | 0, 15, 30, 45, 60, 15 | 63,244,800 |
| [Castle](results/castle-checks.json) | 4 flags, 8 swing periods | 0, 3, 6, 9, 12, 3 | 63,244,800 |

The [reference runner](reference_run.py) verifies the source and example hashes for [alparn/cpu3d at 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). The [Node bridge](../castle/reference.mjs) captures normal fast-mode buffers, a separately tagged face draw, ordered local geometry and object matrices. The checker compares world vertices and bounds within 1e-12 and normals within 1e-10, with zero relative tolerance. It uses the inverse transpose for smooth normals and original float32 corners for flat faces. Submission order and object IDs must match before resolving source faces to stable IDs.

The JavaScript comparison covers fast mode. Shaded RGB, shadow depth, camera inverse depth, original triangle and object IDs are checked against a fresh native Python render at every time. Each cache matched 127,926,272 signed shadow depths per scene, including empty samples. At the six checkpoints a new preview and a new shaded view must also agree. Earlier [static camera orbits](../../docs/IDENTITY.md) and [Castle flag close-ups](../castle/README.md#step-05d-flag-motion) remain separate checks.

Chess closes exactly, including the shadow map. Castle at 12 seconds has five shadow values up to 8.89e-16 away from time zero because the sine at eight periods rounds slightly away from zero. The comparison between those two Castle times alone allows 1e-12 absolute shadow error. Images, faces, camera depth, backward seeks and every same-time cache comparison require exact agreement.

## Using motion

Pass time in seconds to `cpu3d.prepare`, `cpu3d.build`, `cpu3d.StaticView` or `Preview`. A prepared snapshot keeps the authored position and local mesh. Read the sampled positions from `records.vertices` and the current world bounds from each instance. Reuse a preview with `frame(time=t)` or `frame_with_ids(time=t)`. Copy the returned RGB and depth before drawing again. A static view represents one time.

An object's `animation.orbit` uses a finite nonzero axis, center and signed speed in degrees per second. Defaults are Y, the origin and 30°/s. The supported speed range is −100,000 to 100,000. Apply local swing, scale, object rotation and translation, then rotate the result around the world center. Time is absolute and may run backward. Exact whole turns use the original pose. The table is `obj_69`. At 15 seconds the center of square `obj_1` moves from (−3.5, 0.1, 3.5) to (3.5, 0.1, 3.5).

Use `base.motion_slots` for the union of swinging and orbiting objects. The preview batches smooth rigid objects that share orbit and orientation. Flat, emissive and swinging objects use the individual update, as do scenes with two-sided materials. Both paths update lighting as well as positions.

## Timing results

Each timing pair is **median / highest trial p95**, in milliseconds per frame. For each metric, take the median of the three trial medians and the highest of the three nearest-rank p95 values. Each trial uses one warmup lap plus three measured laps of 120 poses. That gives 1,080 measured samples per row and mode.

| Scene / workers | JS fast | Python preview | Python / JS median | Full shade | Regional 25% | Regional 100% |
|---|---:|---:|---:|---:|---:|---:|
| Chess / 1 | 14.75 / 18.37 | 15.03 / 26.29 | 1.019 | 106.82 / 151.98 | 109.56 / 158.40 | 101.92 / 139.54 |
| Chess / 8 | 4.10 / 8.74 | 10.38 / 14.57 | 2.534 | 37.22 / 57.65 | 39.52 / 58.70 | 35.65 / 55.44 |
| Castle / 1 | 4.67 / 6.02 | 5.19 / 6.06 | 1.112 | 87.54 / 102.85 | 82.78 / 96.95 | — |
| Castle / 8 | 3.41 / 11.02 | 2.82 / 16.05 | 0.825 | 23.06 / 67.59 | 19.84 / 65.53 | — |

At eight workers both previews met the proposed 16.7 ms p95 target. Both shaded scenes missed 33.3 ms in this run. Castle's regional p95 ranged from 30.07 to 65.53 ms. The [earlier single-cycle experiment](../castle/README.md#shadow-timing-and-memory) used a different time grid and load. Repeat on an idle target host before adopting a threshold. Chess preview still took 2.53 times the JS median at eight workers. Castle had a lower preview median and a higher p95 than JS.

### Shadow work and memory

| Scene / workers | Full shadow | 25% shadow | 100% shadow | First full / 25% / 100% frame | Prepare / preview setup | Peak MiB |
|---|---:|---:|---:|---:|---:|---:|
| Chess / 1 | 15.02 / 28.59 | 18.15 / 28.46 | 9.75 / 15.25 | 99.09 / 109.41 / 110.69 | 22.31 / 23.07 | 113.13 |
| Chess / 8 | 7.06 / 10.72 | 9.59 / 14.26 | 5.61 / 8.83 | 33.10 / 38.28 / 45.56 | 23.67 / 21.41 | 114.61 |
| Castle / 1 | 4.79 / 6.50 | 0.45 / 0.66 | — | 88.81 / 84.04 / — | 25.44 / 23.52 | 88.70 |
| Castle / 8 | 2.63 / 15.55 | 0.43 / 3.93 | — | 23.17 / 29.75 / — | 14.95 / 20.47 | 83.50 |

The first frame is the median first call per mode across trials. Preparation is one document load into scene records after JSON parsing. Preview setup is the median constructor time from those records. Peak memory is Linux RSS for the whole Python benchmark process, which keeps the compared modes in memory together.

| Scene and cache | Patch draws per 120 | Area fallbacks per 120 | Static builds per trial | Max retained depth |
|---|---:|---:|---:|---:|
| Chess, 25% | 20 | 100 | 1 | 9.96 MiB |
| Chess, 100% | 120 | 0 | 1 | 11.10 MiB |
| Castle, 25% | 120 | 0 | 1 | 8.07 MiB |

Chess regions cover 217,830 to 406,560 of 1,048,576 texels. The standard guard often pays for a bounds check and a full redraw. The endpoint and seek add two more fallbacks to the verification count. With `max_fraction=1`, only the area guard relaxes. Projection and invalidation rules still apply. Castle never exceeded 9,401 texels, so the wider setting would select the same path. Full redraw remains the default. Keep [shadow reuse](../../shadow_cache.py) opt-in.

### Timing method

[Python](benchmark_motion.py) times a retained preview including pose update. Each shaded mode builds the current mesh from prepared records, updates or draws the shadow map and renders the entire camera image. Mode order rotates per pose. Compare each cached map and RGB to the full draw outside the timed calls. [Node](time_reference.mjs) times animation update and fast rendering with an existing scene, using the upstream pool at eight workers. Every warmup RGBA and depth digest must match the verified reference lap. Both exclude encoding, disk output and initial scene construction.

This is a single Linux host with an AMD EPYC 9V74, Python 3.12.16, NumPy 2.3.5 and Node 24.24.0. OpenBLAS used one thread. Separate jobs shared the machine during some trials on different logical CPUs. Python and JavaScript runs were timed separately. CPU load and scheduling can affect the tails, so these results do not establish parity on other machines. The [report](report.py) validates common settings, source hashes across trials, sample counts, paths, checkpoints and matching reference hashes before reporting times.

## Reproduce

Run from the repository root on Linux. For a quick offline check of the saved measurements, run `python tests/motion/report.py tests/motion/results --check`. The live runner requires Node and about 1 GiB of temporary space. Use a fresh output directory. The two timing programs refuse to overwrite trials.

```sh
set -eu
python -m pip install -r requirements.txt
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/upstream"
git -C "$work/upstream" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
for n in 1 8
do
    export OMP_NUM_THREADS=$n
    python tests/motion/check_motion_scenes.py "$work/upstream" --workers "$n"
    for scene in chess castle
    do
        python tests/motion/benchmark_motion.py "$scene" "$work/$scene-$n.json" --workers "$n"
        node tests/motion/time_reference.mjs "$work/upstream" "$scene" "$n" "$work/js-$scene-$n.json"
    done
done
cp tests/motion/results/*-checks.json "$work/"
python tests/motion/report.py "$work"
python tests/motion/report.py "$work" --check
```

Use `--output NEW_DIRECTORY` on the live checker to inspect a changed sweep separately. To regenerate the eight-second clip and comparison strip, install FFmpeg with libx264 and run the command below.

```sh
OMP_NUM_THREADS=8 python tests/motion/animate.py chess-orbit.mp4 --strip chess-motion.png
```

## Follow-up

[Step 06A](../profile/README.md) completed the profile and added an optimized Chess preview. The timings above preserve the original Step 06 results.

The original request was to measure pose updates, lighting, projection, camera rasterization and shading separately on an idle host. First isolate the eight-worker Chess preview gap, then check which stage explains the slowest shaded frames. Keep the same poses, stable IDs, shadow checks and timing boundaries. Record each trial and peak memory before changing the default path.
