# Step 03A · Astra’s shader experiments

[Run the tests](../tests/astra/README.md) · [First series](../tests/astra/results/summary.json) · [Reverse series](../tests/astra/reverse/summary.json) · [Plan](ROADMAP.md#first-work-queue) · [Handoff](../AI_HANDOFF.md)

**Decision for the renderer.** Keep the default shaded path unchanged. Astra’s last-face cache saved 0.91% to 2.67% on Chess in these trials. On the 57,600-triangle scene, the same cache ranged from a 1.71% slowdown to a 0.09% gain. The average run there was just 1.07 pixels. Revisit this after clipping, using Castle as a second full gallery scene.

The strongest result came from a different strategy in the same trials. Reusing shaded pixels saved 72.33% to 87.19% on a moving box with a fixed camera, fixed lighting and shadows turned off. That result applies to prepared frames of this scene. It does not predict animation or preview speed.

## Why Astra’s idea helps

A shader can reuse triangle indices, edge coefficients, vertex inverse depths and the material pointer when consecutive pixels are on one triangle. It still computes shading for each pixel. On Chess the last-face build won 13 of 14 paired laps at one worker and 14 of 14 at eight. The [earlier Step 02 experiment](../tests/last_face/README.md) used a different baseline and timing protocol.

The room has a floor, wall and column. The dense scene has 450 cylinders with 32 segments each. The overlap scene has 35 pairs of coincident boxes and 17 foreground slats. A run means uninterrupted pixels on the same winning face within one row. Counts below cover one lap. The last column gives the fraction of foreground pixels that can be processed in same-face pairs.

| Workload | Triangles | Foreground pixels | Mean pixels per run | Pixels in SIMD pairs |
|---|---:|---:|---:|---:|
| Chess | 40,224 | 9,375,790 | 7.70 | 90.7% |
| Room | 36 | 987,502 | 91.10 | 99.5% |
| Small triangles | 57,600 | 616,944 | 1.07 | 10.6% |
| Overlap | 1,044 | 738,779 | 2.18 | 70.7% |
| Moving box, shadows off | 48 | 981,792 | 71.94 | 99.3% |
| Moving box, shadows on | 48 | 981,792 | 71.94 | 99.3% |

## Measured change in shaded frame time

Each cell gives **first series / reversed order**, in percent. Positive means faster. Each value is the median of seven paired lap reductions against the same stock renderer. Small changes can reflect timing variation. The six strategies are alternatives. Their percentages cannot be added.

### One worker

| Workload | Last face | Material | Table | Runs | SIMD | Frame reuse |
|---|---:|---:|---:|---:|---:|---:|
| Chess | +2.67 / +1.98 | +0.02 / +1.04 | -0.22 / -1.55 | +2.43 / +2.11 | +4.06 / +3.18 | +1.08 / +1.12 |
| Room | +1.22 / +2.63 | -0.82 / -2.04 | +0.26 / +1.25 | +3.33 / +2.46 | +3.76 / +3.22 | -2.07 / -1.65 |
| Small triangles | +0.09 / -0.76 | -0.38 / -1.03 | -5.15 / -9.05 | -0.77 / -3.25 | -2.24 / +0.52 | +0.51 / -0.51 |
| Overlap | +0.67 / -0.12 | -0.20 / -0.61 | +2.64 / -3.50 | +1.38 / -1.62 | +1.14 / -1.84 | -0.09 / -4.02 |
| Moving box, shadows off | +3.43 / +3.06 | -1.60 / +0.83 | +0.80 / -0.39 | +1.32 / +3.24 | +5.28 / +6.89 | +86.84 / +87.19 |
| Moving box, shadows on | +3.57 / -0.19 | +0.07 / -0.33 | +1.47 / -0.86 | +2.74 / +1.00 | +5.15 / +3.95 | +0.93 / +0.14 |

### Eight workers

| Workload | Last face | Material | Table | Runs | SIMD | Frame reuse |
|---|---:|---:|---:|---:|---:|---:|
| Chess | +1.31 / +0.91 | +1.32 / -0.78 | -1.02 / -2.51 | +2.35 / +0.73 | +2.61 / +0.73 | +0.77 / -0.98 |
| Room | +1.37 / +0.75 | -0.62 / -0.36 | +0.57 / +0.66 | +2.18 / +1.77 | +2.24 / +1.22 | -0.41 / -1.25 |
| Small triangles | +0.01 / -1.71 | -0.14 / -3.13 | -3.62 / -6.11 | -1.05 / -1.57 | -0.94 / -0.24 | +0.29 / +0.41 |
| Overlap | +0.86 / +1.03 | +0.87 / -0.13 | +1.29 / -0.13 | +0.37 / -2.24 | +0.71 / -0.08 | +0.24 / -0.50 |
| Moving box, shadows off | +1.58 / +1.74 | -0.36 / -0.63 | +0.34 / +1.01 | +1.66 / +2.89 | +3.05 / +3.76 | +72.67 / +72.33 |
| Moving box, shadows on | +1.26 / +1.04 | +1.20 / -0.38 | +1.77 / -0.25 | +4.14 / +1.67 | +3.41 / +1.54 | +0.66 / -1.98 |

### Absolute times

Each pair is the pooled frame **median / p95**, in milliseconds. See the linked summaries for every mode and the [runner guide](../tests/astra/README.md) for raw times. Ratios of pooled medians can differ from the paired lap metric. The first pose starts without a previous frame on every lap, which affects high percentiles in short motion sequences.

| Scene | Workers | Series | Stock | Last face | SIMD | Frame reuse |
|---|---:|---|---:|---:|---:|---:|
| Chess | 1 | First | 54.20 / 68.56 | 52.78 / 65.66 | 52.17 / 68.47 | 53.57 / 65.62 |
| Chess | 1 | Reverse | 53.38 / 65.51 | 52.17 / 62.37 | 51.48 / 63.02 | 53.01 / 68.90 |
| Chess | 8 | First | 10.89 / 13.67 | 10.72 / 13.11 | 10.56 / 13.19 | 10.78 / 15.01 |
| Chess | 8 | Reverse | 10.81 / 12.06 | 10.73 / 11.81 | 10.74 / 12.88 | 10.90 / 13.23 |
| Moving box, shadows off | 1 | First | 14.14 / 18.28 | 13.67 / 18.17 | 13.47 / 18.24 | 1.82 / 14.45 |
| Moving box, shadows off | 1 | Reverse | 14.06 / 16.00 | 13.56 / 15.48 | 13.09 / 16.05 | 1.81 / 13.76 |
| Moving box, shadows off | 8 | First | 2.67 / 3.58 | 2.63 / 3.05 | 2.61 / 4.47 | 0.73 / 2.67 |
| Moving box, shadows off | 8 | Reverse | 2.69 / 5.10 | 2.64 / 3.96 | 2.60 / 3.48 | 0.75 / 2.73 |
| Moving box, shadows on | 1 | First | 14.92 / 17.93 | 14.49 / 18.27 | 14.07 / 18.42 | 14.73 / 16.95 |
| Moving box, shadows on | 1 | Reverse | 14.88 / 18.26 | 15.04 / 18.64 | 14.40 / 16.75 | 15.00 / 19.12 |
| Moving box, shadows on | 8 | First | 2.91 / 5.23 | 2.86 / 4.84 | 2.82 / 3.53 | 2.91 / 6.34 |
| Moving box, shadows on | 8 | Reverse | 2.86 / 4.42 | 2.84 / 5.03 | 2.81 / 3.76 | 2.91 / 5.20 |

## When reuse is safe

Both motion tests used the same 12 poses of a translating, rotating box. The camera always runs a fresh depth test. The cache retains a previous RGB image and face map. It checks scene and camera compatibility, unchanged instance records, and the exact face that wins the pixel.

- **Shadows off.** A lap reused 844,939 of 981,792 foreground pixel observations, including a cold first frame in the total. A moving object uncovered 19,921 pixels across the sequence. The renderer shaded the newly exposed surfaces.
- **Shadows on.** A lap had 3,478 color changes on stationary surfaces where the same face kept winning. The experiment rejected previous colors between different shadowed snapshots. No pixels were reused. A future method must account for shadow receivers.
- **Camera changes.** All four camera sweeps discarded prior colors. Small timing differences in that column measure the fallback path.

## Scope and cost

The [test harness](../tests/astra/bench.py) swapped only the shaded native function. The stock and six trial builds drew 96 poses with one and eight workers. One verification lap and seven timed laps ran in each of two series. Reversing the timed order used the same binaries. Across 18,816 timed draws and 2,688 verification draws, all 18,432 candidate comparisons matched the stock RGB, inverse depth and winning faces. Verification also compared ID maps. Timed comparisons required the identical scene record mapping. One- and eight-worker fingerprints agreed.

The [build](../tests/astra/results/build.json) used Linux x86-64, an AMD EPYC 9V74 and GCC 14.2. Each timing includes the camera pass, shader, ID capture and Pillow image. It excludes preparation, building shadow maps, comparing outputs and encoding files. Motion uses separately prepared snapshots. The project still needs timeline evaluation and an end-to-end animation benchmark.

The triangle table used 112 bytes per face, about 4.30 MiB on Chess and 6.15 MiB on the cylinders. Frame history retained 7 bytes per pixel for RGB and face buffers, 2.625 MiB on Chess, plus a reference to the previous prepared view and any eligibility mask. Peak process RSS ranged from 133.7 to 141.3 MiB across the four worker processes. This includes the harness, libraries and scenes and cannot isolate memory by variant.

## What to try after clipping

1. Measure last-face reuse and paired interpolation on Castle with thin flags and clipped faces. Retain scalar handling for short runs and shared-edge tests. The SIMD trial vectorizes interpolation only.
2. Keep the material and triangle-table builds experimental. The table fills a record for every submitted triangle, even when the triangle never reaches the screen.
3. Time preparation, moving shadows, cache validation and rendering together. Test backward seeks, a moving light, camera cuts and edits. Keep full rendering as the reference for every case.
