# Step 08A.1 · Stable shadows

[27 tests](../../test_stability.py) · [Four builds](results/suite.json) · [195 samples](results/shots.json) · [Live tracker](../../shadow_tracking.py) · [Cache](../../shadow_cache.py) · [Movie generator](animate.py)

An agent built a [161-part orrery](orrery.json) to find planetary transits. Shadows on the base flickered. A smaller [two-sphere scene](globe.json) isolates the cause. An object with `material.castShadow=false` moved outside the view, changing the extent of the original shadow map. This moved the light's sampling grid across a stationary sphere.

![Changes on a stationary sphere after a move of 0.01 units outside the shot](../../docs/stability-demo.png)

## Choose a fit

The original per-frame fit remains the default for older shaded images. The new options change where shadows are sampled. The camera, geometry, fast preview and object IDs keep their existing behavior.

```python
import json
from pathlib import Path
import cpu3d

scene = cpu3d.prepare(json.loads(Path("tests/stability/orrery.json").read_text()))
live = cpu3d.AnimatedView(scene, 960, 660, shadow_fit="live")
live.frame(0)
live.frame(1.5).save("live.png")

times = [i / 24 for i in range(97)]
fit = cpu3d.fit_shadow(scene, times)
planned = cpu3d.AnimatedView(scene, 960, 660, shadow_fit=fit)
planned.frame(4).save("end.png")
planned.frame(1.5).save("earlier.png")
```

**Interactive playback.** Reuse a view or a `ShadowCache(moving_ids, shadow_fit="live")`. Each gets its own history. For repeated standalone calls, pass the same `cpu3d.ShadowTracker()` as `shadow_fit`. Use `reset()` at a cut. A single CLI still starts with empty history. An earlier large pose can affect a later map size, so live results can depend on seek order.

**Planned shots.** Supply every output time in absolute seconds. A rotating arm can reach its greatest extent between endpoints. The fixed fit covers all posed vertices, including receivers and any ground plane. It costs one preparation pass over the sample list. The optional `padding` adds world units along each light-plane axis. Use `fit_shadow_scenes(poses)` for separate scene edits. A changed light direction or a pose outside the fit raises `ValueError`. This fit works across seeks, views and caches.

```sh
python cpu3d.py tests/stability/globe.json --time 1 --live-shadows --width 384 --height 384 -o live.png
python cpu3d.py tests/stability/globe.json --time 1 --shadow-times 0 1 2 --width 384 --height 384 -o fixed.png
```

## Live fitting rules

The [JavaScript main map](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/renderer.js#L417-L447) and [light-space snap](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/lighting.js#L58-L70) supplied three rules.

1. Fit visible shadow casters, including those outside the camera frustum. Ignore receivers that cast no shadow. Measure posed vertices to include wind. An enabled floor can cast. With no casters, skip the map.
2. Round the required radius up to a power of 1.25. Grow immediately. Keep the previous radius until the requirement falls to or below the previous radius divided by 1.6.
3. Snap the world center to a grid with spacing radius / 16, then align the light-plane origin to a whole texel.

[30 controlled inputs](results/upstream.json) matched the pinned renderer's decisions with camera cropping disabled. Python uses one map covering the complete caster set. A two-texel guard can grow it another step for edge casters. JavaScript also has a near-camera cascade. This test covers fitting decisions only. A moving caster can still cross a grid or size boundary. Fine self-shadow lines on a still sphere need a separate bias and filtering test.

## Results

The table records native playback at both one and eight workers. The frame hashes match across worker counts. At each sample the full and cached shadow passes matched for each new mode. All three modes preserved camera face IDs.

| Scene | Samples | Projections, original / live / fixed | Distinct depth maps, live / fixed |
|---|---:|---:|---:|
| [Still globe](globe.json), 384 × 384 | 49 | 25 / 1 / 1 | 1 / 1 |
| [Moving panel](panel.json), 96 × 96 | 49 | 1 / 1 / 1 | 28 / 28 |
| [Orrery](orrery.json), 480 × 330 | 97 | 43 / 1 / 1 | 96 / 96 |

- At one second the unseen sphere moved 0.01 units. Of 12,222 changed pixels, 1,422 changed by at least eight channel values. The largest change was 25. Native and NumPy both produced zero changes under either new mode.
- The moving panel never entered the view. Its shadow changed 504 pixels under the original and fixed fits and 570 with the live fit. Disabling shadows gave zero in both controls.
- The 18 moving parts returned to their starting pose after 24 seconds. The fixed render matched the first frame at the end and matched fresh views at 0, 12 and 24 seconds. [Unit tests](../../test_stability.py) cover backward seeks, wind, light shafts and cache fallbacks.

## Seagrass

The new fit deliberately changes shaded RGB. At nine seconds the original 07I scene with atmosphere off and the 07J high-quality view still reproduce the saved controls exactly. The additional live captures use the same camera, geometry, lighting and 1920 × 1080 render downsampled to 960 × 540. Face IDs matched before resizing. [RGB hashes and differences](results/seagrass.json) are recorded separately. The [07I fast previews](../seagrass/README.md) have no shaded shadow pass.

| Atmosphere | Original | Live fit | Changed output pixels |
|---|---|---|---:|
| Off | ![Original, off](../../docs/atmosphere-off.png) | ![Live, off](../../docs/stability-off.png) | 76,627 |
| High | ![Original, high](../../docs/atmosphere-high.png) | ![Live, high](../../docs/stability-high.png) | 118,122 |

## Visibility

The original orrery experiment found that Mars completely hides Pearl at three seconds. The [camera report](../framing/README.md) assigns each pixel to its nearest visible owner. A second object behind Mars gets no credit there. To test a deeper overlap, hide the front object in a copy and inspect the same camera and time. Keep this separate from the original counts. A direct query for deeper layers remains future work.

## Reproduce

From the renderer root, install the [dependencies](../../requirements.txt) and build the native library. The offline suite uses the committed JavaScript observations. Use a checkout of [alparn/cpu3d at 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) and Node to refresh them. The 20-second film requires FFmpeg with libx264 and DejaVu Sans.

```sh
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
python -m unittest -v test_stability
for n in 1 8
do
  OMP_NUM_THREADS=$n python tests/stability/check_stability.py --workers "$n" --output "shots-$n.json"
  cmp "shots-$n.json" tests/stability/results/shots.json
  OMP_NUM_THREADS=$n python tests/stability/seagrass.py "water-$n"
  cmp "water-$n/seagrass.json" tests/stability/results/seagrass.json
done
python tests/stability/check_reference.py ../upstream --output decisions.json
cmp decisions.json tests/stability/results/upstream.json
python tests/stability/animate.py cpu3d-08a1.mp4 --stills stills
```

[Build checks](../safeguards/README.md) · [Kai comparisons](results/kai) · [Plan and spec](../../docs/cpu3d-plan-and-spec.pdf) · [AI handoff](../../AI_HANDOFF.md)
