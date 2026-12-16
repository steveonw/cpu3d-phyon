# CPU3D Python | What to build after the five AI reviews

15 December 2026 · [Python project 5b76f47](https://github.com/steveonw/cpu3d-phyon/tree/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37) · [JavaScript reference 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e)

**Keep the Python and C architecture. Make the tests reliably catch missing objects, then keep object identities through rendering.** Use Castle for small changes and animated Chess for widespread movement. This pair can tell us when reusing the previous frame is worth the complexity.

The OpenRouter export contains five reviews and five follow-up surveys. Several repeat the same benchmark from the README. Their agreement does not count as independent timing evidence. The results below come from new local tests. The [roadmap](ROADMAP.md) and [specification](SPECIFICATION.md) incorporate these findings. The renderer is unchanged. See the [reproduction guide](../tests/review/README.md) and [raw results](../tests/review/results/).

## What to take from each review

| Review | Idea worth keeping | How I would evaluate it |
|---|---|---|
| Gemini | Reuse triangle calculations when neighboring pixels see the same face. Reduce PNG compression for previews. | On shaded Chess, the median across views of the mean horizontal run length was 7.86 visible pixels. Measure the cost of detecting those runs on other scenes. Encoding results below put a limit on the PNG claim. |
| Claude | Preserve triangle order and check rounding when splitting spans. Give AI tools visible-object counts. | Use overlapping faces, thin triangles, one and eight workers, and a deliberately hidden flag. Keep the existing reference build available. |
| Grok | Preserve scene records. Prioritize clipping and object-level rejection. | A triangle crossing the near plane must still leave its visible portion on screen. Test both paths and motion near the camera. |
| GPT | Use shape recipes and dependency tracking to avoid work when only a few objects change. | Compare full and incremental renders on the Castle and animated Chess. Include the time needed to decide which regions to update. |
| Muse | Measure workload distribution before picking tile sizes or adding SIMD. | Track triangle size, worker time and region occupancy. Compare direct drawing and ordered band lists. The suggested random-triangle coverage test already exists. |

The strongest cross-domain idea is how a browser tracks what must be repainted. For a fixed camera, keep old and new bounds of the changed objects. Re-render all geometry affecting those regions in the same order, including anything newly exposed. Start in fast mode. Moving shadows, reflections, camera changes and temporal effects can invalidate a wider region. Keep full-frame rendering as a verified fallback.

## Three problems I reproduced

| Test | Observed result | Next change |
|---|---|---|
| Corrupt one red channel in a temporary copy of view 0 | The comparison printed one RGB mismatch and returned exit code 0. All 11 existing unit tests passed on the clean checkout. | Make [orbit.py](https://github.com/steveonw/cpu3d-phyon/blob/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37/orbit.py) fail on any RGB or depth mismatch. Independently corrupt color and depth, then require the correct view and a nonzero exit for each. |
| Draw a red box followed by an identical green box | At center depth 0.25, both upstream modes and Python preview showed red. Python native shading showed green. | Add a same-depth test with both submission orders. Preserve reference draw order, depth precision and comparison behavior in C and NumPy. |
| Hide all four Castle flags in a copy of the JavaScript scene | At time zero, 351 pixels changed in the eight-sample high-quality render. The worst pixel channel changed by 190 levels. The largest whole-image mean absolute error across the three channels was only 0.037 on a 0–255 scale. | Keep the global quality check. Add required-object visibility, per-object transforms, local image differences and a deliberate missing-flag test. |

The current quality target of 3 per channel is one part of a wider review. Applying that number alone to Castle would have accepted the missing flags at all four test times. At time zero, one 16 × 16 region had a mean error of 19.38. In fast mode, removing the four flags individually changed 23, 57, 20 and 50 pixels respectively. For a fixed reference view, small features need a test of their own.

[Native rasterization](https://github.com/steveonw/cpu3d-phyon/blob/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37/render_cpu.c) uses `>=` for shaded depth and `>` for preview. [Upstream](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/raster.js) uses `>` with float32 depth storage. A one-character patch leaves differences in precision, interpolation and the NumPy fallback unresolved. Include nearly equal depths and ties across batch boundaries.

## What should move up the roadmap

1. **Make failures observable.** Implement the exit-status check first. Add the two overlapping boxes, a flag-removal control, a near-plane crossing and a shared edge across workers. Keep the existing [1,500-triangle coverage test](https://github.com/steveonw/cpu3d-phyon/blob/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37/test_cpu3d.py). Extend coverage to the native preview and new clipping code.
2. **Keep a record per object before adding more shapes.** Store the stable scene ID, local mesh, transform, bounds, material, vertex and triangle ranges, and which values changed. Both [build](https://github.com/steveonw/cpu3d-phyon/blob/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37/cpu3d.py) and [preview preparation](https://github.com/steveonw/cpu3d-phyon/blob/5b76f47bd354f9335be9fa53a1feabf5a1d7fc37/preview.py) currently flatten objects. Retain the flat arrays for the C loops.
3. **Expose visibility to the user and the next AI.** The shaded camera pass already records the winning triangle per pixel. Ignoring background entries, the face-to-material array currently maps to visible-object slots because the builder creates one material row per visible object. I recovered 109 distinct slots in each of 36 Chess views. Add an explicit slot-to-scene-ID map before sharing materials. Return visible pixel counts and bounding boxes. A zero count can also mean a valid occlusion or an off-camera object, so compare against the expected view.
4. **Prove motion before expanding to every shape.** Implement clipping, plane, cone, double-sided flags, fog and swing. Castle has 156 objects and 4,703 triangles. Check the four flag transforms at 0, 0.375, 0.75 and 1.125 seconds. Compare a fully rebuilt render to each reused frame, including after seeking backward. Pair it with Chess orbit animation, which moves 108 objects.
5. **Profile across scenes.** Keep a direct path for small jobs. Compare it against triangle lists for horizontal bands that preserve draw order. Record time spent building those lists, row imbalance, spans, covered pixels, memory and total frame time. Defer thread-pool rewrites, approximate shading and occlusion structures until measurements justify them.

## How much of each frame changes?

I ran the pinned **JavaScript fast renderer** at 960 × 540 with each scene's saved camera held fixed. I measured 120 consecutive transitions at 60 steps per second over the first two seconds of object animation. A changed pixel has different RGB, float32 inverse depth, or both. Rows and 16 × 16 tiles count regions containing at least one such pixel. Columns report independent medians. The engine flagged dynamic meshes using its own motion rules.

| Scene | Dynamic objects / total | Dynamic triangles / total | Pixels changed | Rows / 540 | Tiles / 2,040 |
|---|---:|---:|---:|---:|---:|
| Desk | 2 / 49 | 268 / 28,308 | 0.000% | 0 | 0 |
| Castle | 4 / 156 | 32 / 4,703 | 0.032% | 38 | 9 |
| Lighthouse | 2 / 11 | 140 / 52,246 | 0.249% | 67 | 16 |
| City | 4 / 319 | 5,280 / 17,694 | 0.482% | 51 | 20.5 |
| Watch | 19 / 170 | 6,890 / 32,758 | 0.769% | 102 | 62 |
| Neon | 79 / 462 | 18,416 / 29,082 | 0.996% | 428 | 349 |
| Garage | 12 / 131 | 9,888 / 60,220 | 1.117% | 126 | 52 |
| Station | 13 / 37 | 10,348 / 18,876 | 3.724% | 138 | 133 |
| Fair | 195 / 339 | 65,296 / 98,046 | 4.221% | 310 | 225 |
| Garden | 30 / 83 | 15,000 / 73,316 | 4.417% | 316 | 342 |
| Showcase | 6 / 9 | 16,800 / 20,844 | 4.640% | 250 | 156.5 |
| Plush | 25 / 62 | 51,932 / 76,990 | 8.769% | 331 | 324 |
| Engine | 38 / 69 | 89,764 / 143,338 | 11.878% | 374 | 616.5 |
| Chess | 108 / 109 | 39,968 / 40,224 | 26.761% | 359 | 612 |
| Phone | 64 / 65 | 25,060 / 25,188 | 31.342% | 427.5 | 701 |
| Seagrass | 53 / 55 | 177,082 / 204,162 | 48.035% | 535 | 1497 |

**Castle** touched a median of nine tiles. **Seagrass** touched 1,497. **Fair** changed 4.22% of pixels spread over 310 rows. Distribution matters when choosing how to divide the work. **Desk** had a median of zero changed pixels and a maximum of 13. Different frames can have different needs even in one scene.

These are measured output differences after two full draws. An implementation must predict affected regions before drawing, include old and new bounds, account for shadows and occlusion, and fall back to full rendering when necessary. Changed pixel percentages cannot be translated directly into speedups. The test held the camera fixed and excluded high-quality effects. The Node run reported unavailable texture loaders for Phone and Neon. Treat their results as fast-mode observations only. All 16 fast scenes returned to identical RGB and depth when seeking back to zero.

## Performance claims checked

Three timing runs per configuration on Linux x86-64, AMD EPYC 9V74, GCC 14.2, Python 3.12.16, NumPy 2.3.5 and Pillow 13.0.0. The static Chess scene uses 768 × 512, 36 camera poses and 108 timed draws per run after warmup. Each value below is the median of the three run medians. Fixed-order runs on one shared machine are indicative. Repeat on the target hardware before changing defaults.

| Chess preview | Standard build | With `-march=native` | Time reduction |
|---|---:|---:|---:|
| One worker | 3.481 ms | 3.006 ms | 13.6% |
| Eight workers | 1.175 ms | 1.024 ms | 12.9% |

Both builds matched all 14,155,776 RGB and depth positions per orbit at both worker limits. Keep the standard build portable. Offer `-march=native` as an opt-in for the local machine, preserve `-ffp-contract=off` and run the reference check. A separate experiment restarting interpolation every 32 columns also matched Chess. General equivalence remains unproven.

**PNG output was a larger cost than drawing this preview.** Using the same 36 images in alternating order, the default Pillow PNG encoder took a median 22.46 ms and produced 81,178 bytes. Compression level 1 took 10.98 ms and produced 102,662 bytes. All decoded pixels matched. That is roughly twice as fast for encoding and 26% more data. This measurement excludes network transfer, disk and model processing. Use a fast PNG option for interactive requests where bandwidth permits. We have no evidence of a 10–15× end-to-end gain.

At eight workers the current preview loops over 40,224 triangle entries eight times, or 321,792 row-range checks. It rejects unrelated rows before drawing. That count alone does not prove a bottleneck. Similarly, shadow generation currently allocates a face-ID buffer that the shadow pass discards. A depth-only path could avoid 4 MiB of output at 1024² when rebuilding shadows. It would not change a frame that already reuses a cached shadow map.

### Independent rerun from a clean source copy

The [repeat measurements](../tests/review/results/checks-rerun.json) preserved the 36-view match and reproduced both defects. Preview time with one worker went from 3.324 to 3.150 ms. With eight workers it went from 1.091 to 1.042 ms. These reductions of 5.2% and 4.6% are smaller than in the initial run. The PNG medians were 19.69 and 10.66 ms. The visibility, tie, flag and gallery findings were unchanged.

## Handoff after the first review

The [second review](ROUND2.md) adds 12 depth cases, timing fixtures, a region prediction survey and a lossless PNG comparison. Follow the [updated handoff](../AI_HANDOFF.md) for current priorities.

> Read the [current handoff](../AI_HANDOFF.md) and compare the project with [upstream 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). Start with the comparison in orbit.py. Make one corrupted RGB value and one corrupted depth value in separate temporary references fail with a nonzero exit status and the affected view. Verify a clean 36-view run with one and eight workers. Add a separate test for two coincident boxes so the depth-tie discrepancy is visible. Preserve the existing random coverage test. Return the patch, commands, measurements and anything you could not run. Keep the original references unchanged.

## Reproducing the review

The [test directory](../tests/review/README.md) contains the five probes, a runner, a verifier and the measured JSON outputs. Use the pinned sources in the guide. The private chat export is excluded.
