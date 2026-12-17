# Step 08G · Carving Kai

**Keep voxel carving as the default.** Signed outline distances improved both overlap and depth in two of six matched comparisons. The strongest result used the existing inward correction and the detailed head. That mesh has 378 open edges. The separate sealed mesh is available in two sizes.

[Reproduce the experiment](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/docs/round2/STEP_08G.md) · [Offline viewer](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/results/round2/08g/study.html) · [Compact GLB](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/results/round2/08g/kai-compact.glb) · [Compressed OBJ](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/results/round2/08g/kai-compact.obj.gz) · [Step 09](../../AI_HANDOFF.md#step-09-findings)

![Kai’s reference head and both corrected reconstructions in the offline viewer](../../docs/carving.png)

Download the HTML and open it in a browser. Choose an input group, padding and detail. The depth and outline controls switch between all eight angles. The two mesh exports have their own comparison. Maps in the viewer are compressed previews. Rebuilding produces lossless PNGs and numeric data.

## What changed

The [kit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/kit/r2_field.py) combines two pixel-center distance transforms with a half-pixel edge. It interpolates in camera space and converts the signed result to scene units before intersecting views. The field approximates the visual hull. It cannot see hidden cavities. The voxel code still uses rounded samples. Out-of-frame cameras abstain. Signed mode requires enough observations to retain a vote after outlier removal. The trial grids have covering cameras and allow zero misses.

The [recipes](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/kit/r2_trials.py) pin the images, boxes, scales, masks, depth rules, smoothing and component selection. All trials used CPU3D 0.8.4 and the unchanged [08F triangle scorer](../holdout/README.md) on eight 1280 × 1280 views, starting at 22.5° and stepping by 45°. Ground truth and these eight test views stayed out of fitting and tuning. Preserve the benchmark and use a separate validation set for any new parameters.

**Reading the tables.** Zero means no padding. Slack adds 1.5 pixels. Slack-bias also applies the original inward offset to the padded mesh. IoU is silhouette intersection divided by union. MAE and p90 are mean and 90th-percentile absolute axial depth error as percentages of height. Bias is positive toward the viewer. Average each metric equally across views. Depth uses each reconstruction’s shared foreground. Missing and extra pixels are totals across all eight cameras.

## Eight colors only

Cameras 1–8 share a 0.0025 grid. There is no learned depth or separate head. At zero padding, signed carving gained 0.36 percentage points of overlap and slightly reduced depth error. With the original correction, voxels won both measures. [Inputs and costs](results/eight-build.json) · [Scores](results/eight-scores.json) · [Surfaces](results/eight-surfaces.json)

| Method | IoU % | MAE | p90 | Bias | Missing | Extra | Triangles | Parts | Open edges |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| voxel-zero | 91.486 | 1.0542 | 2.602 | +0.917 | 14,342 | 142,121 | 370,016 | 4 | 0 |
| signed-zero | 91.850 | 1.0483 | 2.611 | +0.917 | 11,296 | 138,221 | 363,854 | 6 | 0 |
| voxel-slack | 90.031 | 1.2416 | 2.891 | +1.220 | 401 | 187,839 | 375,868 | 8 | 0 |
| signed-slack | 89.630 | 1.2944 | 2.974 | +1.274 | 592 | 196,068 | 373,256 | 1 | 0 |
| voxel-slack-bias | 93.427 | 0.8899 | 2.256 | +0.698 | 11,669 | 106,630 | 375,868 | 8 | 0 |
| signed-slack-bias | 93.255 | 0.8932 | 2.307 | +0.761 | 8,549 | 113,240 | 373,256 | 1 | 0 |

## Detailed head and paired clay

The body uses 13 color masks and estimated depths from eight clay pictures. The head uses all 18 color cameras at 0.000833 spacing, without depth cuts. The freshly rebuilt corrected voxel control has the same triangle count as the archived model. Their scores differ slightly. The [original 08F results](../holdout/results/scores.json) remain separate. [Inputs and costs](results/paired-build.json) · [Scores](results/paired-scores.json) · [Surfaces and hashes](results/paired-surfaces.json)

| Method | IoU % | MAE | p90 | Bias | Missing | Extra | Triangles | Parts | Open edges |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| voxel-zero | 94.589 | 0.4821 | 0.953 | +0.205 | 48,151 | 46,275 | 640,367 | 8 | 383 |
| signed-zero | 94.854 | 0.4879 | 0.986 | +0.284 | 40,663 | 49,439 | 638,012 | 5 | 360 |
| voxel-slack | 94.891 | 0.5951 | 1.130 | +0.492 | 6,839 | 85,701 | 668,896 | 23 | 378 |
| signed-slack | 94.355 | 0.6781 | 1.237 | +0.623 | 2,937 | 99,918 | 664,776 | 8 | 378 |
| voxel-slack-bias | 96.241 | 0.4392 | 0.869 | +0.026 | 35,594 | 29,365 | 668,896 | 23 | 378 |
| signed-slack-bias | 96.481 | 0.4140 | 0.838 | +0.162 | 24,389 | 36,890 | 664,776 | 8 | 378 |
| sealed | 94.852 | 0.4887 | 0.986 | +0.283 | 40,722 | 49,418 | 438,352 | 1 | 0 |
| compact | 94.846 | 0.4881 | 0.986 | +0.283 | 40,690 | 49,567 | 50,000 | 1 | 0 |

With correction, signed carving missed 11,205 fewer foreground pixels but added 7,525 more extra pixels. Its mean signed depth bias increased from +0.026% to +0.162%. This matters when the cost of adding volume is high. Neither technique consistently wins across settings.

## Where the surface moved

The [audit](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/kit/r2_audit.py) back-projects foreground pixels sampled every eighth row and column from 18 calibrated depth maps. These cameras include construction views. The measurements diagnose local shape and are separate from the eight test views. Each number is a p90 distance from reference points to the nearest triangle as a percentage of height. Regions overlap. The nose measurement is a front-camera patch.

| Region | Points | Voxel corrected | Signed corrected | Signed zero | Sealed | Compact |
|---|---:|---:|---:|---:|---:|---:|
| All | 102,405 | 0.461 | 0.461 | 0.532 | 0.533 | 0.532 |
| Head | 43,351 | 0.483 | 0.501 | 0.498 | 0.498 | 0.497 |
| Nose patch | 156 | 0.546 | 0.589 | 0.505 | 0.505 | 0.504 |
| Hands | 1,855 | 0.511 | 0.338 | 0.335 | 0.335 | 0.337 |
| Collar | 3,939 | 0.334 | 0.352 | 0.389 | 0.420 | 0.416 |
| Backpack | 408 | 0.394 | 0.253 | 0.103 | 0.103 | 0.103 |

Hand and backpack errors fell in the corrected signed version. The nose patch, head and collar got worse. The profile still shows a nose. The glove has touching fingers, color blurs around the zipper and the surface under the chin is uneven. Unlit rendering preserves shading already painted into the vertex colors.

## Separate seam and reduction tests

The [exporter](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/kit/r2_export.py) starts with intact, unpadded signed solids to avoid pushing vertices through one another. It overlaps the parts from y = 0.842 to 0.852, unions them, removes isolated fragments and checks the shell. This exchange of starting geometry accounts for most of the score difference from the 96.48% trial.

- The sealed master has 438,352 triangles. The compact version removes 88.6% of them. It has 24,970 vertices and 50,000 triangles. Overlap changed by 0.006 percentage points.
- The first reduction had three intersecting faces. Protecting the nearby vertices and starting again from the master cleared the intersections. Both exports passed component, edge, fan, winding, duplicate, degeneracy, volume, self-intersection and file reload checks. Each has one closed component.
- Sample 50,000 points by face area in each direction with seed 807. Master-to-compact p90 distance was 0.00600% of height. The reverse was 0.00605%. Both p99 distances were about 0.012%. Sampling can miss isolated defects.
- The GLB includes normals and linear vertex colors. The OBJ uses sRGB vertex colors. Neither carries a skeleton or UV texture. Keep the original OBJ and the two-part score leader as independent comparisons.

## Time and memory

Each cell gives seconds and peak resident MiB for one fresh carver subprocess, including mesh extraction and coloring. The head and body ran separately. These are observations on one host with other verification work in progress. They exclude scoring, assembly and export. Repeat under isolated conditions before making speed claims.

| Input | Voxel zero | Signed zero | Voxel 1.5 px | Signed 1.5 px |
|---|---:|---:|---:|---:|
| Eight colors | 7.15 / 589 | 9.24 / 424 | 7.98 / 589 | 9.98 / 425 |
| Paired body | 37.10 / 1,230 | 40.97 / 1,230 | 34.55 / 1,249 | 37.10 / 1,237 |
| Detailed head | 20.53 / 830 | 26.65 / 582 | 19.64 / 795 | 27.98 / 527 |

The separate export took 24.15 seconds, including 3.39 seconds for joining and 14.07 for reduction and retry. Rendering performance is the subject of Step 09.

## Checks

Run `python3 -m unittest test_carving` from the engine root. [Five offline checks](../../test_carving.py) verify the stored input split, matched arguments, all 112 view records, sampling and export results. [Twelve new kit controls](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/tests/test_field.py) exercise field sampling and reconstruction rules. The kit passed 35 tests. For a fresh build, use the [commands](https://github.com/steveonw/text-and-jpeg-reffence-to-3d-model/blob/97a2337d616110e811cca40d281febf1a3227795/docs/round2/STEP_08G.md#reproduce-on-linux). They also verify the 224 lossless error maps before generating the report.

[Three native builds](results/suite.json) each passed 521 tests. NumPy passed 412 with 109 named native skips. The [OpenMP](results/openmp.json) and [serial fallback](results/fallback.json) installs worked without Node. Replaying [08D](../dataset/README.md) reproduced 469 files across one and eight workers. [08E](../ortho/README.md) matched the saved camera checks and the NumPy comparison. Both [08F](../holdout/README.md) methods reproduced the saved scores and audit exactly.
