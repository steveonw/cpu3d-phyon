# CPU3D Python handoff

**Plan v1.2 · 15 December 2026** · [One-page PDF](docs/cpu3d-ai-handoff.pdf) · [Roadmap](docs/ROADMAP.md#first-work-queue) · [Specification](docs/SPECIFICATION.md#comparison-and-depth-tests) · [Plan and spec PDF](docs/cpu3d-plan-and-spec.pdf)

**Start with item 01 in [orbit.py](orbit.py).** A bad comparison prints an error and exits successfully. The timing helper assumes exactly 36 camera poses. This update documents the defects and adds probes. Both issues and the shaded depth bug remain open.

**Goal.** Render animated Castle correctly from Python, then test motion on Chess. The Python API, NumPy fallback and C/OpenMP renderer already exist. Static Chess is the regression baseline. Its fast preview matched the JavaScript RGB and float32 inverse depth at 36 angles, 768 × 512. Only Chess builds completely out of 16 gallery examples. The measurements do not establish animated or full-quality speed parity.

## Prompt to paste into another AI

> Read https://github.com/steveonw/cpu3d-phyon/blob/main/AI_HANDOFF.md and its linked tests. Check the latest code against the recorded findings. Start with the first unresolved roadmap item. Give a focused patch and live regression tests. If you only have read access, give a proposed diff and the exact commands to validate it. Preserve the historical results. Say which tests you ran and which you could not run.

## First two changes

| Work | Observed in the reviewed code | Acceptance |
|---|---|---|
| 01 · Comparison | [View 7](tests/round2/results/compare.json) had a single altered RGB channel or depth value in separate runs. Both returned 0. | Make `compare` report failure to `main`. Print the affected view and channel and exit nonzero. Preserve clean 36-view runs on one and eight workers. |
| 01 · Timing | `time_orbit` indexes sample 102. Four poses raise an error. For 120 poses it reports 223 ms instead of 462 ms on [synthetic samples](tests/round2/compare.py). | Sort measured samples after warmup. Use `ceil(0.95 * n) - 1` for positive n. Reject empty runs. Expect 16, 139 and 462 ms for the 4, 36 and 120 pose fixtures. |
| 02 · Depth | In [12 two-box cases](tests/round2/depth.py), preview matched both JavaScript modes. [C](render_cpu.c) and [NumPy](cpu3d.py) shading each chose the wrong surface six times. | Match center-pixel owner and stored depth for both orders at [one](tests/round2/results/depth-1.json) and [eight](tests/round2/results/depth-8.json) workers. Test across NumPy batches too. |

The [upstream rasterizer](https://github.com/alparn/cpu3d/blob/122de8a48c802065fd8a606f075f2939429d155e/src/raster.js) compares the unrounded candidate to the stored float32 inverse depth using strict `>`. It rounds on a successful write. Equal stored depths can hide different winners. Preserve draw order.

## Check the code or read the evidence

From the project root on Linux, use Python 3.12 and a compiler with OpenMP.

```sh
python -m pip install -r requirements.txt
python build_native.py
python -m unittest -v
python tests/round2/verify.py
```

The first three commands build and test your checkout. All 11 unit tests passed on the reviewed code. The last command checks saved JSON and **expects the recorded defects**. Use [fresh comparisons](tests/round2/README.md#testing-a-fix) for changes to the renderer.

- **GitHub access only.** Read the [second review](docs/ROUND2.md) and [raw results](tests/round2/results/). The [first review](docs/REVIEW.md) and [original experiments](tests/review/README.md) explain the gallery and performance baseline.
- **Reproduce the review.** Use the [round two guide](tests/round2/README.md) with [Python project 391c296](https://github.com/steveonw/cpu3d-phyon/tree/391c296e60079396b9d8d7b311362656769a55f9) and [JavaScript 122de8a](https://github.com/alparn/cpu3d/tree/122de8a48c802065fd8a606f075f2939429d155e). Work on the latest branch for fixes.

## After correctness

Retain distinct instance, geometry and material IDs. Clip near and far crossings. Build Castle with 156 objects, 4,703 triangles and four swinging flags. Check flag angles, shadows and seeking backward, then animate Chess. Compare every reused frame to a full draw. Stationary objects may change brightness. The [redraw and PNG experiments](docs/SPECIFICATION.md#redraw-and-output-experiments) identify work to measure before adopting optimizations.
