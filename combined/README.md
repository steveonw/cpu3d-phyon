# CPU3D Combined Renderer 1.0 (2026-12-27)

One CPU-only entry point for direct GLB rendering, camera flights, and a native
animation API with selective shadow updates. The modeling skill remains frozen
at Hybrid 1.9.4; this release does not modify its four construction methods,
original Studio renderer, or generated assets. The original CPU3D API and
renderer defaults remain available. See the repository licenses and credits
for the original CPU3D and its Python/C development.

## Install and render

Run from this repository root on Linux. Supply the `scripts/stable` directory
from the unchanged [CPU3D Hybrid v1.9.4 modeling skill](https://github.com/steveonw/cpu3d-ai-skill-and-workflow).
Python dependencies: numpy, scipy, Pillow; the Studio helper imports may also
require the skill's ordinary dependencies. Install those using its own guide.
A GCC-compatible compiler and FFmpeg (for MP4) are needed. The optional
accelerated rasterizer requires AVX2/FMA and OpenMP; do not build/run it on
unsupported CPUs. No GPU needed.

```bash
export CPU3D_STABLE=/path/to/skill/scripts/stable
python build_native.py
# On AVX2/FMA hardware only:
g++ -O3 -mavx2 -mfma -ffp-contract=off -std=c++17 -fopenmp -shared -fPIC combined/perspective.cpp -o combined/perspective.so

python combined/render.py forest.glb --out forest.png --workers 8
python combined/render.py bar.glb --environment bar --out bar.png --workers 8
python combined/render.py forest.glb --camera-path cameras.json --out flight.mp4 --size 1280 720 --fps 24 --workers 8
python combined/test_selective.py
```

The camera file is JSON, with rows `[seconds, eyeXYZ, targetXYZ, verticalFOVDegrees]`.
Times increase, positions use glTF Y-up world coordinates. For example:
```json
[[0,[4,3,6],[0,1,0],45],[3,[6,2,2],[0,1,0],45]]
```
For a still, `--camera EX EY EZ TX TY TZ VFOV` overrides automatic framing.
Archived normalized Z-up forest flight paths use `--archived-flight --scale 24
--z-offset -0.72` (only when the original path and model use that normalization).
Ordinary cameras have no fog by default; archived flights retain their fog.
Video uses up to eight CPU frame workers with independent camera renders and
segmented FFmpeg encoding, not interpolation of old frames.

## Modes and shadows

| Mode | Purpose |
|---|---|
| auto (default) | Shadowed exact SIMD for compatible color-only outdoor GLBs with low metalness; otherwise native material rendering. |
| quality | Full 16-tap vectorized PCF on a 2048 directional shadow map; supported opaque GLBs only. |
| materials | Authored normals, perspective-correct base-color UVs, approximate roughness/metal/specular/emission, nearest transparent layer and 2048 directional shadows; conservative bounds culling by default. Choose for metallic or textured subjects and indoor scenes. |
| adaptive | Same SIMD path, but optional distance-based 16-to-4 shadow filter sampling. |
| fast | Original unshadowed vertex shading for rapid preview. |

`--no-shadows` is an explicit quality tradeoff. `--no-cull` is for diagnosing
material-path culling. Quality replaces scalar shadow filter work with
vectorized arithmetic, not lower shadow resolution. It is the selected
default for compatible forest-style models; adaptive is deliberately opt-in.

For JSON-scene object animation, use the existing native engine, now with
a selectable exact regional shadow cache integrated in AnimatedView:

```python
import cpu3d
times = [i / 24 for i in range(240)]
fit = cpu3d.fit_shadow(scene, times, padding=.1)  # existing scene document
view = cpu3d.AnimatedView(scene, width=1280, height=720, backend="auto",
                         shadow_fit=fit, shadow_updates="selective",
                         shadow_resolution=2048)
for i, t in enumerate(times):
    view.frame(t).save(f"frame_{i:04d}.png")
```

The static caster map is reused, the old moving footprint restored, and
current movable casters redrawn only within the affected region. A large
affected area or incompatible projection can trigger a full/split fallback.
The fixed light fit should encompass the intended motion. NumPy uses full
updates. Historical callers keep full updates and 1024 resolution unless they
explicitly request the new options. GLB camera flights are static geometry;
this does not import GLB skeletons or animate arbitrary GLB nodes.

## Evidence and limitations

Prior matched experiments, with eight CPU workers:

- 96-frame 720p camera pilot, no MP4: previous combined 6.921 s vs exact
  SIMD 5.671 s. Single pass; timings vary.
- 60 s / 1440 frame 720p forest flight including encode: previous combined
  63.811 s vs conservative adaptive 62.658 s (1.8% less elapsed time).
  The exact SIMD mode did not receive a matched full-length timing in that
  experiment. Adaptive slightly changes pixels; no depth change at eight
  inspected frames. This is why adaptive is not the quality default.
- One moving fox, 64 frames at 720p, no encode, fixed light: full shadow
  rebuild 6.818 s vs regional 3.730 s (45.3% less elapsed time),
  with all 64 RGB/depth/whole-shadow hashes matching. Static cache setup
  was excluded. This is NOT a universal animation speedup.

Release smoke tests (8 workers): 2,450,320-triangle forest still, 622,380-
triangle bar still, 48-frame 1280x720 forest camera flight at 24 fps (2.46 s
setup and 4.92 s render/encode in one run); separate synthetic test of two
moving objects at 640x360 with 2048 shadows matched RGB, depth, entire shadow
map on ten samples including out-of-order times. NumPy fallback and invalid
option tests passed. No new full-length benchmark is claimed by this release.
No private scene assets are distributed.

Both paths are rasterizers, not path tracers. SIMD is a simple directional
outdoor color shader, not a general PBR engine. For ordinary metallic models,
prefer materials mode. Material rendering approximates glass compositing;
it does not simulate refraction or transmission shadows. Known optional
clearcoat/IOR/transmission extensions are listed in the report but their exact
effects are not implemented. Historical bar glass can be inferred only with
the explicit `--infer-old-bar-glass` flag. Embedded base-color RGB textures are
supported; texture alpha, alpha masking, advanced material maps, morphs,
skins and arbitrary required extensions are not supported. Use a dedicated
renderer for those cases. Static GLB inputs are never modified.
