# CPU3D Python handoff

**Plan v1.2 · 15 December 2026** · [One-page PDF](docs/cpu3d-ai-handoff.pdf) · [Roadmap](docs/ROADMAP.md#first-work-queue) · [Specification](docs/SPECIFICATION.md#comparison-and-depth-tests) · [Plan and spec PDF](docs/cpu3d-plan-and-spec.pdf)

**Next is item 03, stable object identity.** Preserve scene IDs through [mesh construction](cpu3d.py). Keep geometry, material and instance IDs distinct. Record face and vertex ranges, transforms and bounds for each instance. Map visible faces back to scene objects. Test the 109 Chess objects, hiding instances and sharing a material. Preserve existing callers.

**Item 02 is complete.** C and NumPy shading match all 12 box winners and stored depths. Both camera passes matched JavaScript fast depth at all 14,155,776 Chess pixel positions. The two Python paths also agreed on every winning triangle. See the [depth tests](test_depth.py), [new results](tests/depth-02.json) and [timings](tests/timing-02.json).

**Item 01 is complete.** The [orbit command](orbit.py) now rejects a bad comparison and computes p95 from the actual sample count. See [the tests](test_orbit.py), [before](tests/round2/results/compare.json) and [after](tests/orbit-01.json).

**Goal.** Render animated Castle correctly from Python, then test motion on Chess. The Python API, NumPy fallback and C/OpenMP renderer already exist. Static Chess is the regression baseline. Its fast preview matched the JavaScript RGB and float32 inverse depth at 36 angles, 768 × 512. Only Chess builds completely out of 16 gallery examples. The measurements do not establish animated or full-quality speed parity.

## Prompt to paste into another AI

> Read https://github.com/steveonw/cpu3d-phyon/blob/main/AI_HANDOFF.md and its linked tests. Check the latest code against the recorded findings. Start with the first unresolved roadmap item. Give a focused patch and live regression tests. If you only have read access, give a proposed diff and the exact commands to validate it. Preserve the historical results. Say which tests you ran and which you could not run.

## What to preserve and what to fix

| Item | Result | Required behavior |
|---|---|---|
| 01 · Comparison complete | Clean orbits matched all 14,155,776 pixels at one and eight workers. Each separate corruption of view 7 returned 1. | Keep 0 for success, 1 for mismatches and 2 for missing or malformed files. Preserve per-view diagnostics. |
| 01 · Timing complete | Synthetic runs with 4, 36 and 120 poses gave p95 values of 16, 139 and 462 ms. | Exclude warmup. Select rank `ceil(0.95 * n)` after sorting. Reject empty input. |
| 02 · Depth complete | The [old one-worker](tests/round2/results/depth-1.json) and [eight-worker](tests/round2/results/depth-8.json) results had six wrong winners per shaded path. The corrected code has zero. | Keep both draw orders, the 1,024-face batch boundary, preclipped fans and signed shadow depth covered. |
| 03 · Identity open | The current camera pass reports triangle indices. A per-face material slot can change when an object is hidden. | Preserve IDs across visibility changes and shared geometry. Distinguish hidden objects from background pixels. |

The [upstream rasterizer](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/raster.js) compares the unrounded candidate to the stored float32 inverse depth using strict `>`. It rounds on a successful write. Equal stored depths can hide different winners. Preserve draw order.

## Check the code or read the evidence

From the project root on Linux, use Python 3.12 and a compiler with OpenMP.

```sh
python -m pip install -r requirements.txt
python build_native.py
python -m unittest -v
python tests/round2/verify.py
```

The first three commands build and test your checkout. All 25 unit tests passed with serial and OpenMP builds. Rebuild the native library and restart Python after upgrading. The last command checks saved JSON and **expects the original defects**, including the old comparison and depth behavior. Use [fresh comparisons](tests/round2/README.md#testing-a-fix) for changes to the renderer.

- **GitHub access only.** Read the [second review](docs/ROUND2.md) and [raw results](tests/round2/results/). The [first review](docs/REVIEW.md) and [original experiments](tests/review/README.md) explain the gallery and performance baseline.
- **Reproduce the review.** Use the [round two guide](tests/round2/README.md) with [Python project 391c296](https://github.com/steveonw/cpu3d-phyon/tree/391c296e60079396b9d8d7b311362656769a55f9) and [JavaScript 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). Work on the latest branch for fixes.

## After correctness

Retain distinct instance, geometry and material IDs. Clip near and far crossings. Build Castle with 156 objects, 4,703 triangles and four swinging flags. Check flag angles, shadows and seeking backward, then animate Chess. Compare every reused frame to a full draw. Stationary objects may change brightness. The [redraw and PNG experiments](docs/SPECIFICATION.md#redraw-and-output-experiments) identify work to measure before adopting optimizations.
