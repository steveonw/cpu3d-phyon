# Step 07J · Underwater lighting and haze

[Step 08A.1](../stability/README.md#seagrass) compares the original stills with the optional live shadow grid at nine seconds.

[Renderer](../../cpu3d.py) · [C11 kernel](../../atmosphere.c) · [NumPy and validation](../../atmosphere.py) · [19 offline tests](../../test_atmosphere.py) · [Build results](results/suite.json) · [Step 08A framing](../framing/README.md)

Seagrass now uses its own camera, key light and atmosphere through the regular shaded renderer. The [07I demo](../seagrass/animate.py) is preserved for comparison. The [new film](animate.py) uses high mode for all 720 frames. It renders each frame at 1920 × 1080 and downsamples to 960 × 540 for playback at 30 fps. It has no movie-specific water pass.

| Off | Economy | High |
|---|---|---|
| ![Original shading](../../docs/atmosphere-off.png) | ![Distance tint](../../docs/atmosphere-economy.png) | ![Light shafts and water](../../docs/atmosphere-high.png) |

## Use it

From the project root, install the dependencies and build the optional native backend. The NumPy fallback works without a compiler.

```sh
python -m pip install -r requirements.txt
python build_native.py
OMP_NUM_THREADS=8 python cpu3d.py seagrass.json --camera-path --time 9 --atmosphere high --width 960 --height 540 --supersample -o water.png
```

```python
import json
from pathlib import Path
import cpu3d

scene = cpu3d.prepare(json.loads(Path("seagrass.json").read_bytes()))
view = cpu3d.AnimatedView(scene, 960, 540, atmosphere="high")
image, ids = view.frame_with_ids(9, cpu3d.camera_at(scene, 9))
image.save("water-with-ids.png")
print(ids.report()["obj_2"])
```

Set the same keyword on `render`, `StaticView`, or `ShadowCache.render`. The mesh snapshot supplies time. Add `"atmosphere": {}` inside the environment to use the standard haze on another scene. A missing or null medium, density zero or the default mode `off` leaves the shaded image unchanged. Fast preview always omits this pass. The visible face map describes geometry even if haze obscures it.

| Mode | Use | How it works |
|---|---|---|
| off | Existing renders | Bypass the pass. |
| economy | Distance and color only | Apply exponential extinction based on the distance along each pixel's view ray. |
| balanced | Approximate shafts | Interpolate a light pattern sampled at eight subdivisions per noise cell. The threshold, depth limit and shadow lookup remain live. |
| high | Recommended for shafts | Interpolate the time coordinate once per noise grid point. Reject dark samples early. Native code uses small sine, cosine and exponential tables with polynomial corrections. |
| reference | Check high mode | Evaluate the original noise and functions directly at every potentially lit sample. This setting only controls atmosphere. The 07I reference shadow rasterizer remains a separate test option. |

## What changed and what matched

The original [JavaScript atmosphere](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/lighting.js#L727-L831) marches one ray per 2 × 2 block. It accumulates scattered light at ten distances. Four pixels can each stop at a different distance, which helps preserve thin blades. Shadows can block the beam along the way. The effect runs after display-space shading and ordinary fog. An unoccupied pixel uses the configured far distance.

The noise field changes over time, but the time coordinate is constant throughout one frame. For Seagrass the per-frame grid uses 672 doubles (5.25 KiB) and the native math tables use 16 KiB. The cache is rebuilt at the requested absolute time. A far-to-scale ratio above 64 bypasses grid allocation and samples directly. A vertical light follows the upstream zero-axis behavior. NumPy evaluates high quality with direct math. Hybrid shading and compatible older native builds use this fallback too.

- [One worker](results/live-1.json) and [eight workers](results/live-8.json) matched JavaScript exactly in high and reference mode for 12,670,283 RGB positions per comparison. The 22 captures include eight path poses, two close-ups, a backward seek, an odd resolution, nine consecutive frames and one 1080p view. This tests the atmosphere pass with identical input colors, camera, depth and shadows. Python has its own surface shading and shadow fitting.
- Turning off just the shadow lookup inside the water changed 202,793 positions. Both modes matched the unshadowed results as well. Balanced mode differed by at most 5 levels per 8-bit channel on the shadowed comparisons. Observed exact agreement does not guarantee identical floating-point rounding on other scenes or platforms.
- Eight motion captures used the upstream six-step sequence with valid temporal history. The public Python path uses ten steps without frame history, so an arbitrary seek gives a fresh result. Temporal smoothing remains open. The high-mode demo is supersampled to reduce grain.
- The [offline probes](results/probes.json) cover irregular depth, a synthetic blocker, a vertical light, fine noise, negative time and temporal jitter. The tests check disabled and missing media, zero rays, shadow orientation, camera changes, independent ownership maps, old libraries and bounded grids.

## Full-frame measurements

The [benchmark](benchmark.py) times the public animated view at five authored camera poses, repeated five times after warm-up. Each mode gets its own prepared view. Mode order is shuffled with a fixed seed. Times include the pose, camera lookup, fresh shadows, rasterization, shading, atmosphere and Pillow image. Setup, hashing and encoding are outside the timer. The embedded effect timer includes validation and buffer handling. Separate medians need not add up. The p95 is the higher sample at the 95th percentile.

| Eight workers, ms | 540p effect | 540p frame | 540p frame p95 | 1080p effect | 1080p frame | 1080p frame p95 |
|---|---:|---:|---:|---:|---:|---:|
| Off | 0 | 153.59 | 169.27 | 0 | 190.21 | 254.77 |
| Economy | 3.37 | 157.39 | 173.93 | 12.22 | 203.18 | 241.67 |
| Balanced | 11.43 | 162.93 | 187.69 | 36.75 | 226.98 | 271.30 |
| High | 12.61 | 169.08 | 229.96 | 43.88 | 234.71 | 291.39 |
| Reference | 15.33 | 173.59 | 222.67 | 52.68 | 241.59 | 304.04 |

[Raw one-worker measurements](results/frames-1.json) · [Raw eight-worker measurements](results/frames-8.json)

These are local AMD EPYC 9V74 measurements. At eight workers the integrated high-mode effect saved 17.7% at 540p and 16.7% at 1080p against reference at the median. The original standalone C++ experiment saved 31.5% on different inputs with less setup. Use the integrated figures for planning. Full-frame differences are smaller and sensitive to system load. All modes missed the 33.3 ms p95 target. Profile pose preparation, shadow fitting and rasterization before cutting more lighting samples.

## Reproduce

The offline tests use the supplied probes. For the live check, use an unmodified [upstream checkout](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). The comparator verifies the source and example hashes, then invokes Node and uses about 550 MiB of temporary disk. The benchmark and movie commands expect fresh output paths. FFmpeg is only needed for the movie.

```sh
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
OMP_NUM_THREADS=8 python -m unittest test_atmosphere
node tests/atmosphere/probes.mjs /path/to/cpu3d > probes.json
cmp probes.json tests/atmosphere/results/probes.json
for n in 1 8; do
  OMP_NUM_THREADS=$n python tests/atmosphere/check_atmosphere.py /path/to/cpu3d --workers "$n" --output "live-$n.json"
  OMP_NUM_THREADS=$n python tests/atmosphere/benchmark.py --workers "$n" --output "frames-$n.json"
done
OMP_NUM_THREADS=8 python tests/atmosphere/animate.py cpu3d-07j.mp4
```

The scene and lighting algorithm come from alparn/cpu3d under the [MIT license](../../LICENSE-cpu3d). See also [lookup tables](https://developer.nvidia.com/gpugems/gpugems2/part-iv-general-purpose-computation-gpus-primer/chapter-35-gpu-program-optimization) and [limitations of screen-space light shafts](https://developer.nvidia.com/gpugems/gpugems3/part-ii-light-and-shadows/chapter-13-volumetric-light-scattering-post-process).
