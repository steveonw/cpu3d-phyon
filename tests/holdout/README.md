# Step 08F · Scoring Kai from unseen angles

**Use triangle rendering to score each new reconstruction.** On the same mesh it took about a quarter of the time and tracked the historical judge closely. Keep the point sampler for comparison. It covered more pixels and scored slightly higher on outline overlap. This experiment changed the measurement method. It left the reconstructed shape unchanged.

![Side-by-side signed error maps from the first held-out view](../../docs/holdout.png)

## Reproduce the comparison

Use the [kit at 503d0aa](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/tree/503d0aad87015ce20ef8103277bd969cb577e44a) and [CPU3D 0.8.4](https://github.com/steveonw/cpu3d-phyon/tree/dac133ff3d441ddcc42c6b0c0632ef7d42eccf0c). The kit pins this renderer. Use Python 3.10 or newer and a GCC-compatible compiler. The original inputs, sampler and earlier judge come from [kit f2edc91](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/tree/f2edc91065710a836f12d1aeac0819447bf60f3a). Run from the kit root.

```sh
python3 -m pip install -r requirements-render.txt scipy
python3 -m unittest discover -s tests -v
OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 OMP_WAIT_POLICY=PASSIVE OMP_DYNAMIC=FALSE python3 kit/r2_score.py out/bench-8 --repeat 5 --backend native
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 OMP_WAIT_POLICY=PASSIVE OMP_DYNAMIC=FALSE python3 kit/r2_score.py out/bench-1 --repeat 5 --backend native
cmp out/bench-8/scores.json out/bench-1/scores.json
python3 kit/r2_score.py out/numpy --method triangles --backend numpy
```

Open `out/bench-8/report.html` offline. Click a panel to zoom all three images. The two modes show signed depth and coverage. Full-resolution PNGs are in `maps/`. The NPZ for each angle stores signed depth in scene units as `reference`, `points` and `triangles`. Background is NaN. Summary scores and timings are separate JSON files. Each run needs a new folder.

The triangle-only path works with the installed renderer without SciPy, Node, reconstruction networks or a GPU. For another kit reconstruction use `--model MODEL.npz` or a colored `.obj.gz` and label the inputs with `--inputs color-only`, `--inputs paired-clay` or `--inputs true-depth`. Preserve Kai coordinates and scale. The command never aligns the model.

For an independent check from the renderer root with the kit at `../kai`, use the following commands. The live audit expects the published model and full comparison in the first folder. It reads the raw arrays, recomputes the metrics, verifies maps and compares depth against a full unlit render. Later folders can contain just triangles.

```sh
python3 build_native.py
python3 -m unittest -v test_holdout
OMP_NUM_THREADS=8 OPENBLAS_NUM_THREADS=1 python3 tests/holdout/check_scores.py ../kai ../kai/out/bench-8 ../kai/out/bench-1 ../kai/out/numpy --output ../audit.json
cmp ../audit.json tests/holdout/results/audit.json
```

## What changed in the measurements

| Across eight held-out views | Original points | CPU3D triangles |
|---|---:|---:|
| Mean outline IoU | 96.3527% | 96.2411% |
| Reference pixels | 1,692,662 | 1,692,662 |
| Missing / excess pixels | 25,120 / 38,286 | 35,595 / 29,356 |
| Foreground in both prediction and reference | 1,667,542 | 1,657,067 |
| Mean absolute error, % height | 0.49676 | 0.43915 |
| Median absolute error, % height | 0.17883 | 0.18160 |
| 90th percentile absolute error, % height | 0.91806 | 0.86879 |
| Mean signed bias, % height | +0.01613 | +0.02594 |
| Median signed bias, % height | −0.02730 | −0.04864 |
| Mean absolute error on identical foreground, % height | 0.49311 | 0.43914 |

Counts are sums. Every other summary averages eight per-view values without intermediate rounding. IoU is intersection divided by union. Depth errors use **only shared foreground**. Signed error is predicted minus measured depth, positive toward the camera. An empty union gives null IoU. Zero shared pixels give null depth scores with an explicit status. Undefined values are excluded from their respective means, with valid counts recorded.

**The tradeoff.** The sampler covered 19,409 pixels the triangle pass missed. The triangle pass covered four the sampler missed. The extra coverage both filled gaps and spilled outside the reference. Points scored higher on IoU in every view. Triangles had lower mean absolute depth error in every view, despite slightly higher median absolute error overall. This held on the 1,657,063 pixels shared by all three images. The difference in mean depth error therefore survives a fixed set of rays.

**Earlier scores.** The [historical judge](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/f2edc91065710a836f12d1aeac0819447bf60f3a/results/round2/scores/holdout_same_18_pictures.json) recorded 96.2439% IoU and 0.43913% mean absolute depth error for its final OBJ. The new triangle results differ by about 0.0028 percentage points of IoU and 0.00002 percentage points of height. The recorded scores do not prove the old OBJ, precision or rasterization was identical. The kit’s 0.14% 3D surface result measures a separate nearest-point statistic.

## Per-view inspection

Each pair below lists point samples first and triangles second. Pink indicates missing pixels, yellow indicates excess. Shared pixels are slate on outline maps. On depth maps blue lies farther away and orange lies nearer the camera. Only the display saturates at ±1% of height. Inspect 292.5° for the largest mean depth error and 202.5° for the smallest.

| Camera | Outline IoU | Mean abs. depth, % height | Missing | Extra | Outline maps | Depth maps |
|---|---|---|---|---|---|---|
| 22.5° | 96.06% / 95.94% | 0.459 / 0.393 | 3,022 / 4,568 | 6,215 / 4,904 | [P](maps/holdout-1.points.outline.png) / [T](maps/holdout-1.triangles.outline.png) | [P](maps/holdout-1.points.depth.png) / [T](maps/holdout-1.triangles.depth.png) |
| 67.5° | 96.39% / 96.24% | 0.618 / 0.565 | 3,749 / 4,848 | 3,407 / 2,558 | [P](maps/holdout-2.points.outline.png) / [T](maps/holdout-2.triangles.outline.png) | [P](maps/holdout-2.points.depth.png) / [T](maps/holdout-2.triangles.depth.png) |
| 112.5° | 96.69% / 96.53% | 0.510 / 0.453 | 3,398 / 4,536 | 3,152 / 2,293 | [P](maps/holdout-3.points.outline.png) / [T](maps/holdout-3.triangles.outline.png) | [P](maps/holdout-3.points.depth.png) / [T](maps/holdout-3.triangles.depth.png) |
| 157.5° | 96.27% / 96.21% | 0.392 / 0.355 | 2,391 / 3,839 | 6,369 / 5,000 | [P](maps/holdout-4.points.outline.png) / [T](maps/holdout-4.triangles.outline.png) | [P](maps/holdout-4.points.depth.png) / [T](maps/holdout-4.triangles.depth.png) |
| 202.5° | 96.06% / 95.96% | 0.384 / 0.340 | 3,022 / 4,567 | 6,215 / 4,852 | [P](maps/holdout-5.points.outline.png) / [T](maps/holdout-5.triangles.outline.png) | [P](maps/holdout-5.points.depth.png) / [T](maps/holdout-5.triangles.depth.png) |
| 247.5° | 96.39% / 96.25% | 0.499 / 0.426 | 3,749 / 4,859 | 3,407 / 2,531 | [P](maps/holdout-6.points.outline.png) / [T](maps/holdout-6.triangles.outline.png) | [P](maps/holdout-6.points.depth.png) / [T](maps/holdout-6.triangles.depth.png) |
| 292.5° | 96.69% / 96.54% | 0.642 / 0.576 | 3,398 / 4,545 | 3,152 / 2,264 | [P](maps/holdout-7.points.outline.png) / [T](maps/holdout-7.triangles.outline.png) | [P](maps/holdout-7.points.depth.png) / [T](maps/holdout-7.triangles.depth.png) |
| 337.5° | 96.27% / 96.24% | 0.470 / 0.405 | 2,391 / 3,833 | 6,369 / 4,954 | [P](maps/holdout-8.points.outline.png) / [T](maps/holdout-8.triangles.outline.png) | [P](maps/holdout-8.points.depth.png) / [T](maps/holdout-8.triangles.depth.png) |

## Controls

- **Fixed data.** The [published final mesh](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/f2edc91065710a836f12d1aeac0819447bf60f3a/results/round2/kai_r2_final.obj.gz) contains 334,644 vertices and 668,896 triangles. Both methods receive the same float32 positions promoted to float64. The [build notes](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/f2edc91065710a836f12d1aeac0819447bf60f3a/docs/round2/RESULTS_R2.md) describe 18 color views and eight paired clay images used for estimated body depth. Keep this distinct from color-only and true-depth inputs. No held-out data were used for carving, selection or alignment in this run.
- **Cameras.** The new command checks IDs, azimuths and scale in the short manifest against [full records](results/cameras.json) from the archived judge. These include axes, center and origin. It verifies the bounds of all eight registered depth PNGs. Each is 1280 × 1280 at 1090 pixels per unit. Pixel centers are at half steps. A zero depth code is background. Decode nonzero values with `(float(q)-32768)/54500`. RGB is for display only.
- **Points.** The [old per-camera loop](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/f2edc91065710a836f12d1aeac0819447bf60f3a/kit/r2_eval.py) fixes training angles 1–8. The [new command](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/503d0aad87015ce20ef8103277bd969cb577e44a/kit/r2_score.py) uses the original first-edge sampling rule in carving order, three subdivisions and 5,016,916 samples. It calls the unchanged `r2_zbuf.zbuffer`, including its nearest point per pixel and one closing pass for pinholes.
- **Triangles.** Use the kit’s two-sided scene, no ground, lighting, shadows or fog. OBJ faces already have render winding. Kit NPZ faces need one swap. The geometry-only camera pass returns reciprocal view depth. Subtract its reciprocal from the eye-to-target distance for signed depth. Keep the floating values for scoring. No extra PNG rounding.
- **Verification.** [Raw scores and input hashes](results/scores.json) matched at one and eight workers. The [independent replay](results/audit.json) matched both runs, NumPy and both installs. Rechecked [18 camera controls](../ortho/README.md), [469 dataset files](../dataset/README.md) and [290 kit perspectives](../kit/README.md). [Six offline tests](../../test_holdout.py) run in the engine matrix. The [kit tests](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/503d0aad87015ce20ef8103277bd969cb577e44a/tests/test_score.py) cover units, missing data, masks, crops, winding, camera selection and depth order.

## Timing

Measured on one AMD EPYC 9V74 host with Python 3.12.16 and OpenBLAS limited to one thread. Each method warmed up once. Five predictions per angle alternated method order, with exact repeat checks. Each median and p95 covers 40 timed predictions. Times include depth and coverage generation, excluding one-time mesh loading and preparation, evaluation, compression, rendering the report and disk writes. Point sampling uses NumPy and SciPy. Worker settings control the OpenMP renderer. The measurements do not imply the same ratios on other scenes.

| Run | Point median / p95 | Triangle median / p95 | Median ratio |
|---|---:|---:|---:|
| [One worker](results/timings-1.json) | 374.7 / 409.4 ms | 94.2 / 108.5 ms | 3.98× |
| [Eight workers](results/timings-8.json) | 377.4 / 436.5 ms | 81.4 / 105.3 ms | 4.64× |

[Builds](results/suite.json) · [Installed OpenMP](results/openmp.json) · [Installed serial](results/fallback.json) · [Plan](../../docs/ROADMAP.md#after-step-08f) · [Specification](../../docs/SPECIFICATION.md#step-08f-holdout-scoring) · [Step 08G](../../AI_HANDOFF.md#step-08g-checks)
