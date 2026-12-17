# Step 07I · Seagrass

[Step 08A.1](../stability/README.md#seagrass) adds an optional live-shadow still. These fast previews and reference shadow maps stay unchanged.

[Scene](../../seagrass.json) · [Geometry and wind](../../procedural.py) · [18 tests](../../test_seagrass.py) · [Fast frames](results/seagrass.json) · [Shadow maps](results/shadows.json) · [Builds](results/suite.json) · [Step 07J lighting](../atmosphere/README.md)

**All 16 original scenes now load.** Seagrass has 55 objects, 269,223 vertices, 204,162 triangles and 53 moving objects. Every object won pixels in at least 15 tested views. The seafloor and two fish schools are joined by 52 scatter objects.

| Geometry | Copies | Motion and lighting |
|---|---:|---|
| 48 patches of short grass | 35,200 | Wind moves each vertex. These patches receive shadows but do not cast them. |
| Tall kelp | 22 | A 12-segment ribbon casts a moving shadow. |
| Rocks | 36 | Scatter rotates the noise-displaced sphere and its welded normals. |
| Two plankton groups | 1,400 | Box copies follow the authored flow tracks. |

| Original fast camera | Tall kelp | Close to the seabed |
|---|---|---|
| ![Seagrass preview](../../docs/seagrass.png) | ![Kelp preview](../../docs/seagrass-kelp.png) | ![Blade detail](../../docs/seagrass-bed.png) |

## What passed

- The [live check](check_seagrass.py) uses the unmodified gallery JSON and upstream `SceneDocument`. It checks 36 yaw angles, two detail views, 120 camera-path poses, the 24-second endpoint, a backward seek and eight fixed-camera samples. **All 168 views matched** fast RGB, float32 inverse depth and source face IDs, covering 87,091,200 pixel positions per worker configuration. The one-worker and eight-worker reports and stills are identical.
- [Wind positions](wind.mjs) come from the upstream vertex formula and its own `windAt` function. The live run compares 208,550 deformed vertices per view, or 35,036,400 comparisons per configuration, at absolute tolerance 1e-12. It checks transformed normals at 1e-10 and each object's new bounds at 1e-12. Six shaded frames match fresh Python draws. The fast path uses transformed original normals. Python shading recomputes normals on the bent surface.
- The [offline audit](../gallery/README.md) checks the original geometry and 26 motion samples per track. In addition to the matrix and brightness it compares four real vertices per wind patch at each sample, including a base, middle and two tips. The corruption test changes one tip during a backward seek.
- On Linux the full live frame verifier peaked at 376,276 KiB with one worker and 374,188 KiB with eight. Its Node child peaked separately at 484,864 and 529,676 KiB. These are process peaks from `resource.getrusage` during verification, including test buffers. They do not measure standalone playback speed or memory.
- [Kai orbit hashes](results/kai/) match the earlier 36 views for both models at both worker counts. The 34 camera views per model, Fair, Step 07G and Step 07H comparisons remain in the regression set. Retain the documented [07G differences](../profiles/results/differences.json).

## What the shadow comparison means

[The control](controls.mjs) gives both renderers the same 1024 × 1024 light projection. It checks the whole caster set and the tall kelp alone at 0, 0.375, 1.37, 6.9, 12 and 24 seconds, then seeks back to 1.37. All snapped light coordinates and float32 vertex depths agree. The two shadow rasterization settings differ.

| Setting | Result |
|---|---|
| `shadow_pass(..., reference=True)` | The NumPy depth calculation includes all triangle edges, steps the depth plane across each row and stores float32 depth. All 14 maps matched JavaScript exactly on the shared projection. The returned native shading buffer is promoted to float64. |
| Default | The existing renderer uses top-left coverage and float64 barycentric interpolation. In each full-scene comparison one texel changed coverage and 15–20 mutually covered texels differed by more than 0.00001 in depth. The isolated kelp has 1–5 coverage differences. The [report](results/shadows.json) records the counts, maximum differences and hashes. |

A separate 320 × 180 JavaScript control toggles the authored atmosphere with shadows disabled. Zero fast RGB pixels changed, while all 57,600 high-quality RGB pixels changed. Depth stayed fixed in both cases. The tests make no claim of full high-quality JavaScript lighting parity.

## Reproduce

From the repository root, install the [dependencies](../../requirements.txt). The offline audit needs no Node installation. Three drawing tests skip without native code.

```sh
python tests/gallery/audit.py
python -m unittest test_seagrass test_gallery
python build_native.py
export OPENBLAS_NUM_THREADS=1 OMP_DYNAMIC=FALSE OMP_WAIT_POLICY=PASSIVE
OMP_NUM_THREADS=8 python check_suite.py --workers 8
```

For new JavaScript references, use Node and the exact revision below. The live frame check uses about 1.7 GiB of temporary files per run. Use `--output` with a new directory for the frame check or a new JSON file for the shadow check to inspect results independently.

```sh
work=$(mktemp -d)
git clone https://github.com/alparn/cpu3d.git "$work/js"
git -C "$work/js" checkout --detach 122de8a48c802065fd8a606f075f2939429d155e
python tests/gallery/audit.py --upstream "$work/js"
for n in 1 8
do
  OMP_NUM_THREADS=$n python tests/seagrass/check_seagrass.py "$work/js" --workers "$n"
  OMP_NUM_THREADS=$n python tests/seagrass/check_shadows.py "$work/js" --workers "$n"
done
```

## Movie

The [07J movie](../atmosphere/animate.py) now uses the built-in atmosphere and original camera. The earlier comparison below is preserved.

![Python shaded water experiment](../../docs/seagrass-water.png)

The [demo generator](animate.py) renders the complete 24-second motion at 1920 × 1080 and downsamples to 960 × 540 at 30 fps. It raises the target 0.9 units, reduces pitch by 4°, increases distance 16% and sets the key light intensity to 1.45. An experimental pass uses camera depth for color absorption and moving shafts of light. These choices are confined to the movie. Comparison stills use the original camera and environment.

```sh
OMP_NUM_THREADS=8 python tests/seagrass/animate.py cpu3d-07i.mp4
```

FFmpeg and a new output filename are required. The original example and adapted algorithms come from [alparn/cpu3d](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e) under the [MIT license](../../LICENSE-cpu3d).
