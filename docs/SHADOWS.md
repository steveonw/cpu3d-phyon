# Step 03B · Dynamic shadows on a walking robot

**Keep the regional update as an experiment.** With an eight-worker limit, updating only the robot’s part of the light’s depth map reduced median shadow time by 69.71%. Building the scene and rendering a shaded image took 8.29% less time at the median. The worst trial p95 for that larger task rose from 14.28 to 15.52 ms. The default renderer stays unchanged.

![Three native frames of the robot moving left across a green floor, with its shadow following it](robot-shadow.png)

Recorded poses 0, 4 and 8. Each 384 × 256 view uses the regional update and matches a fresh native render. [Reproduce the images and timing runs](../tests/robot/README.md) or [read the summary](../tests/robot/results/summary.json).

## Follow-up on Castle

[Step 05E](../tests/castle/README.md#step-05e-moving-shadows) handles interleaved objects, restores a saved patch and tests non-casting receivers. At eight workers, median shaded Castle time fell from 21.14 to 19.09 ms. The [regional cache](../shadow_cache.py) remains opt-in. The original robot code and measurements below are unchanged.

## What the robot tests

The walking routine from the supplied LiDAR demo gives us motion with a known set of parts. We took 12 snapshots at half-second intervals and added three fixed objects from the Astra room. Each snapshot has 22 moving parts with stable IDs. We use the renderer’s own geometry, light and camera. These measurements cover the recorded poses only. Sensor simulation, animation evaluation and interpolation are outside the test.

The [Astra experiments](ASTRA.md) found that a stationary face can change color when a moving object casts a shadow on it. This time we reuse only depth information from the light’s point of view. Every method still shades the entire camera image.

| Method | Work per pose after warmup |
|---|---|
| Full | Fit the light projection to all geometry and draw every caster into a new 1024 × 1024 map. This is the reference. |
| Split | Keep the room map. Draw the moving parts into a full-size second map. Merge the nearer signed depth at every texel. |
| Regional | Restore the previous robot rectangle from the room map. Draw the new padded rectangle and merge only that area. |

The new rectangle covered **0.232% to 0.418%** of the map, with a median of 0.299%. That excludes restoring the previous rectangle. At eight workers the full-size split took 17.31% longer than full redraw on prepared frames. In this scene the win came from reducing the area processed.

## Measurements

Times in milliseconds. Each method shows the **median of three trial medians / highest trial p95**. Savings compare regional and full medians. Each trial has 72 recorded poses per method and a separate warmup. The worker column gives the OpenMP limit.

| Workers | Timed work | Full | Split | Regional | Saved |
|---:|---|---:|---:|---:|---:|
| 1 | Shadow only | 3.182 / 4.557 | 2.132 / 3.409 | 0.521 / 1.415 | 83.62% |
| 1 | Prepared mesh to RGB | 20.698 / 31.117 | 19.823 / 24.986 | 18.007 / 22.945 | 13.00% |
| 1 | Build mesh through RGB | 27.718 / 33.814 | 27.649 / 32.158 | 25.158 / 32.299 | 9.24% |
| 8 | Shadow only | 2.337 / 4.190 | 2.296 / 4.019 | 0.708 / 1.022 | 69.71% |
| 8 | Prepared mesh to RGB | 4.874 / 7.846 | 5.718 / 9.535 | 4.022 / 5.152 | 17.49% |
| 8 | Build mesh through RGB | 11.319 / 14.277 | 11.847 / 16.460 | 10.381 / 15.524 | 8.29% |

The two frame scopes include shadow work. The last scope builds a mesh for each pose from an in-memory document. None includes reading files, writing PNGs, cold cache creation or pose evaluation. These results compare Python paths on one host. They do not measure speed against JavaScript or the full animation budget.

Each cache keeps two 8 MiB float64 maps, plus temporary raster buffers. The full redraw needs no persistent shadow cache. Peak Linux process RSS was 108,996 KiB at one worker and 110,504 KiB at eight. Each process ran all methods, checks and scenes, so RSS cannot isolate the memory cost of one method.

## What could go wrong

- **Stale shadows.** Across the first 11 transitions, 3,646 stationary pixel observations changed color on the same room face. Deliberately shading the current pose with the previous shadow map gave 7,794 wrong RGB pixels in total. The two counts answer different questions.
- **Leftover footprints.** A seek can move the robot far from its old position. The cache restores the old footprint even when the robot disappears. Multiple movers share a single rectangle so overlap is resolved in one draw.
- **Changed light projection.** A different light direction, map resolution or fixed caster rebuilds the room map. A mover outside the room’s light-space bounds changes the fit, so the experiment falls back to a full redraw. Interleaved caster order, no fixed casters and large regions also use the full path. Empty scenes have no map.
- **False confidence from a small robot.** A 25% area cutoff is a trial setting. The walk never approaches that size. Before choosing a default, vary coverage, separation and worker count, measure cold starts and repeated edits, and repeat on thin two-sided Castle flags and animated Chess. Require exact images and depth, stable IDs and acceptable p95 across representative workloads.

## Evidence

For the 12 poses and four out-of-order seeks, both candidates matched the reference projection, every signed shadow depth, RGB, camera inverse depth, winning face and object ID. A separate sequence of 21 edits checked the regional path, rebuilds, fallbacks and recovery. All tests used the [Step 03A renderer](https://github.com/steveonw/cpu3d-phyon/tree/6412974b026300c414cd91c6b69541237f6e2657).

The [verifier](../tests/robot/verify.py) checks each frame independently against a fresh map. The [benchmark](../tests/robot/benchmark.py) additionally checks shadow depth or RGB after every timed group. See [one-worker data](../tests/robot/results/workers-1.json), [eight-worker data](../tests/robot/results/workers-8.json) and the [regression tests](../test_robot.py). [Step 04](CLIPPING.md) added camera clipping and preserved the full light pass.
