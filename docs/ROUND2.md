# CPU3D | Decisions after the second review

15 December 2026 · [Python 391c296](https://github.com/steveonw/cpu3d-phyon/tree/391c296e60079396b9d8d7b311362656769a55f9) · [JavaScript 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e)

[Plan v1.2](ROADMAP.md) · [Specification](SPECIFICATION.md) · [Test guide](../tests/round2/README.md) · [Raw JSON](../tests/round2/results/) · [AI handoff](../AI_HANDOFF.md)

**Plan v1.2 keeps the original work order.** Fix the comparison command and camera depth behavior. Retain stable instance IDs through the renderer. Then implement clipping and animated Castle, with animated Chess as the second test. Add timers as those stages become available. Decide on tile scheduling after timing real scenes.

The five follow-up reviews interpreted existing evidence. The results here come from new tests run against those two source revisions in a separate workspace. These experiments left both renderers unchanged.

## 1. A diagnostic can spot a failure and still pass

I ran the 36-view comparison with clean buffers, then changed one RGB channel and one depth value independently in temporary copies of view 7. All three runs exited 0. Both bad runs correctly identified the view and the kind of mismatch. A live regression test must check both the diagnostic and the process exit status.

The timing helper also hard-codes sample index 102. It is correct for the usual 108 timed draws. With four poses it raised an index error. With 120 poses and synthetic increasing sample durations it reported 223 ms instead of 462 ms. These synthetic durations test the calculation only. For nonempty samples, the nearest-rank p95 index is `ceil(0.95 * len(times)) - 1`. Give an empty workload a clear error.

Keep the historical JSON checks separate from tests that run changed code. Rechecking saved results cannot certify a new renderer build.

## 2. Which surface should win?

I rendered two overlapping boxes at 64 × 64 resolution, using six pairs of Z offsets and both draw orders. At the center pixel the original fast and high modes agreed in all cases. Python preview matched all 12. Native and NumPy shading each disagreed in six. The Python results were identical at worker limits of one and eight.

| Red Z, green Z | Reference winner for red then green | Reference winner for green then red |
|---|---|---|
| 0, 0 | Red | Green |
| −1e−9, −2e−9 | Red | Green |
| +1e−9, +2e−9 | Green | Red |
| +1e−9, +1e−9 | Green | Red |
| −1e−9, −1e−9 | Red | Green |
| 0, +5e−7 | Green | Green |

The four predicted near-tie outcomes held. The reference compares the unrounded inverse depth against a rounded float32 value and rounds again on each successful write. In the first five rows the final center depth is always 0.25. The identity of the winner still changes. Test owner IDs as well as depth, and obtain the owner from the pass that drew the image.

**Counterexample to the proposed static cache.** Draw dynamic red at +1e−9 first and static green at +2e−9 second. Both candidates exceed 0.25 and both round to 0.25. The original draws green last and shows green. Restoring green at 0.25 and then testing red with the proposed shortcut selects red. A cache needs a different merge rule to preserve this outcome.

**Candidate for a future experiment.** For finite positive camera depths that round above zero, select the greatest rounded depth. Among candidates rounding to that value, choose the last in original draw order whose unrounded depth exceeds it. If none do, choose the first at that rounded depth. The equivalent ordering key is `(stored, above, index if above else -index)`, where `stored = float32(z)` and `above = z > stored`. This matched sequential evaluation on 59,049 synthetic five-candidate sequences. A real implementation would also need identical candidate interpolation, coverage and global primitive order. Keep the sequential path as the reference.

## 3. Can we predict the changed region before drawing?

I projected the previous and current bounding boxes of every animated object, padded the boxes by one pixel and marked intersecting screen regions before each render. I checked the prediction against RGB and depth differences from full JavaScript fast frames. Each scene used its saved camera at 960 × 540 and 120 consecutive steps over two seconds.

| Scene | Median 16 × 16 tiles that changed | Median tiles selected in advance | Share of the image selected |
|---|---:|---:|---:|
| Castle | 9 | 12 | 0.59% |
| Lighthouse | 16 | 25 | 1.23% |
| Watch | 62 | 153 | 7.56% |
| Fair | 225 | 449 | 22.17% |
| Chess | 612 | 898 | 44.35% |
| Seagrass | 1,497 | 2,040 | 100% |

All five region sizes covered every changed pixel across 1,920 transitions. The method deliberately selected the full frame for Plush, Neon and Seagrass because wind or a near-plane crossing made simple projection unreliable. The other 13 scenes used projected bounds. Texture loaders were unavailable for Phone and Neon. This experiment measures prediction coverage. It does not measure drawing speed, moving cameras, complex shadows or the cost of redrawing a selected region.

**Movement alone misses visible changes.** Limiting the same 16 × 16 test to objects tagged as moving missed 1,497,704 changed pixel observations over six scenes, counting a pixel again whenever it changed in another frame. For example, Lighthouse has two moving objects and one object whose brightness pulses. Motion alone missed 22,984 changes there. Track changes in materials independently of geometry. Use depth and ownership for rendering correctness, and final RGB for deciding which display data needs transfer.

Retain separate geometry, material and instance IDs. The reference recorded 13 geometries for 109 Chess objects and 22 for 156 Castle objects. Reuse local geometry while keeping per-instance bounds, transformation and visibility. Three moving Seagrass shadow casters account for 22,682 triangles. Count their actual work before assigning a budget.

## 4. Fast lossless output is a separate opportunity

I used 36 Chess poses twice per path, rotating encoder order and checking every decoded image. Timings start with a contiguous RGB array. They exclude rendering, file I/O, transfer and decoding. The direct path writes filter byte zero for each row and uses zlib level 1. This small experiment supports 8-bit RGB only.

| Method | Preview median | Preview bytes | Shaded median | Shaded bytes |
|---|---:|---:|---:|---:|
| Pillow default | 22.28 ms | 81,178 | 26.84 ms | 123,037 |
| Pillow level 1 | 10.33 ms | 102,662 | 11.72 ms | 157,157 |
| Direct filter 0 | 3.17 ms | 101,482 | 4.06 ms | 145,026 |
| Direct Sub filter | 4.17 ms | 100,713 | 5.19 ms | 161,074 |

The filter-zero experiment beat Pillow level 1 on time and median size for these two workloads. Benchmark it as an optional output path alongside the existing raw preview array. Keep PNG compatibility checks before shipping it. Results are for this host only, an AMD EPYC 9V74 running Python 3.12.16, Pillow 13.0.0, zlib 1.4 and NumPy 2.3.5.

A [repeat run](../tests/round2/results/png-rerun.json) on a clean build measured 3.09 ms for preview and 4.12 ms for shading with filter 0. All eight median byte counts matched the [first run](../tests/round2/results/png.json). The comparison, depth, bounds and horizontal run probes reproduced their saved JSON byte for byte.

## 5. The average run length hides two workloads

Across 36 shaded Chess views, I counted 1,217,633 horizontal runs of one visible triangle. Single-pixel runs accounted for 54.37% of runs but only 7.06% of visible pixels. Runs of at least 33 pixels accounted for 7.74% of runs and 57.23% of pixels. Try amortizing setup on long runs while keeping the short path simple. Benchmark both before choosing a threshold.

## Handoff after the second review

Items 01 and 02 have since passed the [orbit](../tests/orbit-01.json) and [depth](../tests/depth-02.json) checks. Use the [current handoff](../AI_HANDOFF.md) for the next task. The prompt below records the original request.

> Read the [current AI handoff](../AI_HANDOFF.md) and check the latest code against [the tested revision](https://github.com/steveonw/cpu3d-phyon/tree/391c296e60079396b9d8d7b311362656769a55f9). Implement roadmap item 01 with live RGB and depth corruption tests plus dynamic p95 indexing for 4, 36 and 120 poses. Keep historical results unchanged. Then reproduce the 12 two-box cases from the second review before changing either shaded path. Report which object wins and the stored depth, for both draw orders, including cases spanning NumPy batches. Keep 36-view Chess parity with one and eight workers. Report any checks you cannot run.
